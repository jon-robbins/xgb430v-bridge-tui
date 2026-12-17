"""Thread-safe GUI controller and Python bridge API for RouterReclaim."""

from __future__ import annotations

import logging
import os
import re
import threading
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar, Protocol

import httpx

from xgb430v_bridge.backup import (
    BackupCredentials,
    BackupError,
    decrypt_backup,
    extract_credentials,
)
from xgb430v_bridge.client import (
    AuthError,
    LoginLockedError,
    RouterError,
    SessionBusyError,
    XGB430vClient,
    discover_router_ip,
)
from xgb430v_bridge.gui_i18n import get_gui_locale_payload

logger = logging.getLogger(__name__)
from xgb430v_bridge.operations import (
    ETH_PORT_ALIASES,
    ETH_PORT_LABELS,
    RouterStatus,
    active_mgmt_lan_ports,
    change_lan_ip,
    detect_pon_internet_vlan,
    download_and_decrypt_backup,
    enable_bridge,
    escalate_to_admin,
    eth_port_speed_mbps,
    eth_port_status,
    fetch_status,
    generate_strong_password,
    harden_router,
    revert_bridge,
    rotate_password,
    set_cwmp_enabled,
    set_remote_web_enabled,
    set_ssh_enabled,
    set_telnet_enabled,
    set_wifi_enabled,
    smart_login,
    validate_router_password,
)


class DialogProvider(Protocol):
    """Protocol for native OS file open/save dialogs."""

    def open_file(self, title: str, file_types: tuple[str, ...]) -> Path | None: ...

    def save_file(
        self,
        title: str,
        default_name: str,
        file_types: tuple[str, ...],
    ) -> Path | None: ...


_HANDLED_ERRORS = (RouterError, BackupError, httpx.HTTPError, httpx.InvalidURL, OSError, ValueError)
_CLOSE_ERRORS = (RouterError, httpx.HTTPError, OSError)


def _error_payload(error_code: str, detail: str = "") -> dict[str, Any]:
    return {"ok": False, "error_code": error_code, "detail": detail}


def _map_exception(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, LoginLockedError):
        return _error_payload("login_locked", str(exc))
    if isinstance(exc, SessionBusyError):
        return _error_payload("session_busy", str(exc))
    if isinstance(exc, AuthError):
        return _error_payload("auth_failed", str(exc))
    if isinstance(exc, BackupError):
        code = "aes_unsupported" if "aes" in str(exc).lower() else "invalid_backup"
        return _error_payload(code, str(exc))
    if isinstance(exc, (httpx.HTTPError, OSError)):
        return _error_payload("unreachable", str(exc))
    if isinstance(exc, (httpx.InvalidURL, ValueError)):
        return _error_payload("invalid_input", str(exc))
    if isinstance(exc, RouterError):
        return _error_payload("generic", str(exc))
    return _error_payload("generic", str(exc))


def _write_secret_file(path: Path, content: str) -> None:
    """Write sensitive text with owner-only (0600) permissions on POSIX."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.chmod(path, 0o600)
    else:
        path.write_text(content, encoding="utf-8")


def _active_bridge_wan(status: RouterStatus) -> dict[str, Any] | None:
    for w in status.wans:
        if (
            w.get("accessMode") == "PON"
            and w.get("connType") == "Bridge"
            and str(w.get("enable")) == "1"
        ):
            return w
    return None


def _voip_wan(status: RouterStatus) -> dict[str, Any] | None:
    for w in status.wans:
        if w.get("accessMode") == "PON" and "VOIP" in str(w.get("serviceType", "")).upper():
            return w
    return None


def _is_verified_firmware(model: str, firmware_version: str) -> bool:
    return "xgb430v pro" in (model or "").lower() and "build 250808" in (
        firmware_version or ""
    ).lower()


def _clean_port_name(alias: str) -> str:
    return re.sub(r"^(LAN)(\d+)$", r"\1 \2", (alias or "").strip(), flags=re.IGNORECASE)


def _clean_port_label(alias: str, is_recommended: bool) -> str:
    name = _clean_port_name(alias)
    if is_recommended:
        return f"{name} · Blue WAN/LAN"
    return name


def _serialize_status(status: RouterStatus, role: str, host: str) -> dict[str, Any]:
    """Convert `RouterStatus` into a JSON-serialisable dictionary for the GUI."""
    labels = status.eth_port_labels or ETH_PORT_LABELS
    aliases = status.eth_port_aliases or ETH_PORT_ALIASES
    bridge_wan = _active_bridge_wan(status)
    is_bridged = bridge_wan is not None
    bridge_eth = str(bridge_wan.get("boundTSEthList", "")) if bridge_wan else ""
    bridge_alias = aliases.get(bridge_eth, bridge_eth) if bridge_eth else ""
    bridge_port_label = (
        _clean_port_label(bridge_alias, bridge_eth == status.default_bridge_eth)
        if bridge_eth
        else ""
    )

    if bridge_wan and bridge_wan.get("vlanID"):
        vlan_id = str(bridge_wan["vlanID"])
        vlan_pr = str(bridge_wan.get("vlanPr") or "0")
    else:
        vlan_id, vlan_pr = detect_pon_internet_vlan(status)

    cwmp_enabled = status.cwmp_enabled == "1"
    remote_flags = {
        "http_remote": status.http_remote_enabled == "1",
        "https_remote": status.https_remote_enabled == "1",
        "telnet_local": status.telnet_local_enabled == "1",
        "telnet_remote": status.telnet_remote_enabled == "1",
        "ssh_local": status.ssh_local_enabled == "1",
        "ssh_remote": status.ssh_remote_enabled == "1",
    }
    remote_open_count = sum(1 for enabled in remote_flags.values() if enabled)
    wifi_bands = [
        str(wf.get("band", ""))
        for wf in status.wifi_bands
        if str(wf.get("primaryEnable", "")) == "1"
    ]
    exclude_eth = bridge_eth if is_bridged else status.default_bridge_eth
    wired_mgmt_ports = active_mgmt_lan_ports(status, exclude_eth=exclude_eth)

    ports = []
    for eth_id in labels:
        alias = aliases.get(eth_id, eth_id)
        is_rec = eth_id == status.default_bridge_eth
        ports.append(
            {
                "eth_id": eth_id,
                "alias": alias,
                "name": _clean_port_name(alias),
                "label": _clean_port_label(alias, is_rec),
                "is_recommended": is_rec,
                "is_bridged": is_bridged and eth_id == bridge_eth,
                "status": eth_port_status(status, eth_id, aliases) or "Down",
                "speed_mbps": eth_port_speed_mbps(status, eth_id, aliases),
            }
        )

    return {
        "model": status.model,
        "hardware_version": status.hardware_version,
        "firmware_version": status.firmware_version,
        "firmware_verified": _is_verified_firmware(status.model, status.firmware_version),
        "host": host,
        "lan_ip": status.lan_ip,
        "lan_mask": status.lan_mask,
        "role": role,
        "default_bridge_eth": status.default_bridge_eth,
        "mode": {
            "is_bridged": is_bridged,
            "bridge_eth": bridge_eth,
            "bridge_port_label": bridge_port_label,
            "vlan_id": vlan_id,
            "vlan_pr": vlan_pr,
            "voip_configured": _voip_wan(status) is not None,
        },
        "security": {
            "cwmp_enabled": cwmp_enabled,
            "acs_url_set": bool(status.acs_url_set),
            "remote_web_enabled": remote_flags["http_remote"] or remote_flags["https_remote"],
            "telnet_enabled": remote_flags["telnet_local"] or remote_flags["telnet_remote"],
            "ssh_enabled": remote_flags["ssh_local"] or remote_flags["ssh_remote"],
            "remote_open_count": remote_open_count,
            "remote_flags": remote_flags,
            "admin_default_pwd": status.admin_default_pwd == "1",
            "wifi_enabled": bool(wifi_bands),
            "wifi_bands": wifi_bands,
            "wired_mgmt_ports": wired_mgmt_ports,
            "is_reclaimed": (not cwmp_enabled) and (remote_open_count == 0),
        },
        "ports": ports,
    }


def _serialize_credentials(creds: BackupCredentials | None) -> dict[str, Any]:
    if creds is None:
        return {
            "accounts": [],
            "pppoe": [],
            "sip": [],
            "gpon_sn": "",
            "gpon_password": "",
        }
    return {
        "accounts": [{"username": e.username, "password": e.password} for e in creds.accounts],
        "pppoe": [{"username": e.username, "password": e.password} for e in creds.pppoe],
        "sip": [{"username": e.username, "password": e.password} for e in creds.sip],
        "gpon_sn": creds.gpon_sn,
        "gpon_password": creds.gpon_password,
    }


class GuiController:
    """Thread-safe bridge API exposed to `window.pywebview.api`."""

    def __init__(
        self,
        *,
        client_factory: Callable[[str, float], XGB430vClient] | None = None,
        discover_fn: Callable[[], str | None] | None = None,
        dialog_provider: DialogProvider | None = None,
        initial_lang: str | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._client_factory = client_factory or (
            lambda host, timeout: XGB430vClient(host, timeout=timeout)
        )
        self._discover_fn = discover_fn or discover_router_ip
        self._dialogs = dialog_provider
        self._initial_lang = initial_lang
        self._client: Any = None
        self._active_password: str = ""
        self._cached_creds: BackupCredentials | None = None
        self._host: str = ""
        self._offline_xml: str = ""
        self._offline_creds: BackupCredentials | None = None
        self._offline_filename: str = ""

    def _clear_session_locked(self) -> None:
        if self._client is not None:
            with suppress(*_CLOSE_ERRORS):
                self._client.logout()
            with suppress(*_CLOSE_ERRORS):
                self._client.close()
        self._client = None
        self._active_password = ""
        self._cached_creds = None
        self._host = ""

    def _status_dict_locked(self, client: Any) -> dict[str, Any]:
        status = fetch_status(client)
        role = str(getattr(client, "username", "") or "admin")
        return _serialize_status(status, role=role, host=self._host)

    def _run_connected(self, fn: Callable[[Any], dict[str, Any]]) -> dict[str, Any]:
        with self._lock:
            if self._client is None:
                logger.debug("Operation rejected: not_connected")
                return _error_payload("not_connected", "Not connected to a router")
            try:
                return fn(self._client)
            except _HANDLED_ERRORS as exc:
                err = _map_exception(exc)
                logger.debug("Operation failed: error_code=%s (%s)", err.get("error_code"), exc)
                return err

    def bootstrap(self) -> dict[str, Any]:
        """Return initial locale catalogue and auto-discovered router IP."""
        locale = get_gui_locale_payload(self._initial_lang)
        discovered = None
        with suppress(httpx.HTTPError, OSError):
            discovered = self._discover_fn()
        logger.debug("Bootstrap complete: lang=%s discovered_host=%s", locale["lang"], discovered)
        return {
            "ok": True,
            "locale": locale,
            "discovered_host": discovered,
        }

    def set_language(self, lang: str) -> dict[str, Any]:
        """Switch active UI language and return updated translation catalogue."""
        locale = get_gui_locale_payload(lang)
        return {"ok": True, "locale": locale}

    def discover(self) -> dict[str, Any]:
        """Probe default router IPs and return the first responsive host."""
        discovered = None
        with suppress(httpx.HTTPError, OSError):
            discovered = self._discover_fn()
        return {"ok": True, "discovered_host": discovered}

    def connect(
        self,
        host: str,
        password: str,
        username: str = "user",
    ) -> dict[str, Any]:
        """Authenticate using the chosen username (auto-elevating when possible) and fetch status."""
        if not password:
            return _error_payload("invalid_input", "Password is required")

        target_host = (host or "").strip()
        if not target_host:
            with suppress(httpx.HTTPError, OSError):
                target_host = self._discover_fn() or ""
            if not target_host:
                target_host = "192.168.1.1"

        user_clean = (username or "").strip()

        with self._lock:
            self._clear_session_locked()
            self._offline_xml = ""
            self._offline_creds = None
            self._offline_filename = ""
            client: Any = None
            try:
                client = self._client_factory(target_host, 10.0)
                if user_clean.lower() == "admin":
                    client.login("admin", password)
                    effective_pwd = password
                    creds = None
                elif not user_clean or user_clean.lower() in ("auto", "user"):
                    effective_pwd, creds = smart_login(client, password)
                else:
                    creds = escalate_to_admin(client, password, user_name=user_clean)
                    effective_pwd = creds.admin_password() or password
                status = fetch_status(client)
                role = str(getattr(client, "username", "") or "admin")
                status_dict = _serialize_status(status, role=role, host=target_host)
            except _HANDLED_ERRORS as exc:
                if client is not None:
                    with suppress(*_CLOSE_ERRORS):
                        client.close()
                err = _map_exception(exc)
                logger.debug(
                    "Connect failed: host=%s user=%r error_code=%s",
                    target_host,
                    user_clean or "auto",
                    err.get("error_code"),
                )
                return err

            self._client = client
            self._active_password = effective_pwd
            self._cached_creds = creds
            self._host = target_host
            initial_tab = "overview" if status_dict["security"]["is_reclaimed"] else "reclaim"
            logger.debug(
                "Connected: host=%s role=%s model=%s firmware=%s initial_tab=%s",
                target_host,
                role,
                status.model,
                status.firmware_version,
                initial_tab,
            )
            return {
                "ok": True,
                "status": status_dict,
                "initial_tab": initial_tab,
            }

    def disconnect(self) -> dict[str, Any]:
        """Log out and clear all in-memory router session state."""
        with self._lock:
            host = self._host
            self._clear_session_locked()
        logger.debug("Disconnected session (host=%s)", host)
        return {"ok": True}

    def refresh_status(self) -> dict[str, Any]:
        """Fetch a fresh router status snapshot."""
        return self._run_connected(lambda c: {"ok": True, "status": self._status_dict_locked(c)})

    def set_cwmp(self, enabled: bool) -> dict[str, Any]:
        """Enable or disable TR-069 / CWMP remote operator management."""

        def _op(client: Any) -> dict[str, Any]:
            actions = set_cwmp_enabled(client, enabled=bool(enabled), dry_run=False)
            logger.debug("set_cwmp enabled=%s ok=True", bool(enabled))
            return {
                "ok": True,
                "actions": actions,
                "status": self._status_dict_locked(client),
            }

        return self._run_connected(_op)

    _REMOTE_SERVICE_SETTERS: ClassVar[dict[str, Callable[..., list[str]]]] = {
        "remote_web": set_remote_web_enabled,
        "telnet": set_telnet_enabled,
        "ssh": set_ssh_enabled,
    }

    def set_remote_service(self, service: str, enabled: bool) -> dict[str, Any]:
        """Enable (safely) or block an individual remote or debug management service."""
        setter = self._REMOTE_SERVICE_SETTERS.get(service)
        if setter is None:
            logger.debug("set_remote_service service=%r error_code=invalid_input", service)
            return _error_payload("invalid_input", f"Unknown remote service: {service}")

        def _op(client: Any) -> dict[str, Any]:
            actions = setter(client, enabled=bool(enabled), dry_run=False)
            status_dict = self._status_dict_locked(client)
            logger.debug("set_remote_service service=%s enabled=%s ok=True", service, bool(enabled))
            return {
                "ok": True,
                "actions": actions,
                "status": status_dict,
                "prompt_rotate_admin": (not enabled) and status_dict["security"]["admin_default_pwd"],
            }

        return self._run_connected(_op)

    def lock_down_all(self) -> dict[str, Any]:
        """Disable CWMP plus remote HTTP/HTTPS, Telnet, and SSH in one step."""

        def _op(client: Any) -> dict[str, Any]:
            actions = harden_router(
                client,
                disable_cwmp=True,
                disable_remote_http=True,
                disable_telnet=True,
                disable_ssh=True,
                disable_wifi=False,
                dry_run=False,
            )
            status_dict = self._status_dict_locked(client)
            logger.debug("lock_down_all ok=True is_reclaimed=%s", status_dict["security"]["is_reclaimed"])
            return {
                "ok": True,
                "actions": actions,
                "status": status_dict,
                "prompt_rotate_admin": status_dict["security"]["admin_default_pwd"],
            }

        return self._run_connected(_op)

    def set_wifi(self, enabled: bool) -> dict[str, Any]:
        """Enable or disable the router's primary Wi-Fi radios."""

        def _op(client: Any) -> dict[str, Any]:
            actions = set_wifi_enabled(client, enabled=bool(enabled), dry_run=False)
            logger.debug("set_wifi enabled=%s ok=True", bool(enabled))
            return {
                "ok": True,
                "actions": actions,
                "status": self._status_dict_locked(client),
            }

        return self._run_connected(_op)

    def generate_password(self) -> dict[str, Any]:
        """Generate a strong random password meeting router constraints."""
        return {"ok": True, "password": generate_strong_password()}

    def validate_new_password(self, new_password: str) -> dict[str, Any]:
        """Check whether `new_password` satisfies router password rules."""
        with self._lock:
            old_pwd = self._active_password
        try:
            validate_router_password(new_password, old_pwd)
        except ValueError as exc:
            err = _map_exception(exc)
            err["valid"] = False
            return err
        return {"ok": True, "valid": True}

    def rotate_admin_password(self, new_password: str) -> dict[str, Any]:
        """Rotate the verified `admin` account password and re-authenticate."""

        def _op(client: Any) -> dict[str, Any]:
            rotate_password(
                client,
                username="admin",
                old_password=self._active_password,
                new_password=new_password,
            )
            try:
                client.login("admin", new_password)
            except _HANDLED_ERRORS:
                self._clear_session_locked()
                raise
            self._active_password = new_password
            if self._cached_creds is not None:
                for entry in self._cached_creds.accounts:
                    if entry.username.lower() == "admin":
                        entry.password = new_password
            logger.debug("rotate_admin_password ok=True")
            return {
                "ok": True,
                "status": self._status_dict_locked(client),
            }

        return self._run_connected(_op)

    def bridge_preflight(self) -> dict[str, Any]:
        """Gather port map, detected PON VLAN, and PPPoE credentials before bridging."""

        def _op(client: Any) -> dict[str, Any]:
            status = fetch_status(client)
            role = str(getattr(client, "username", "") or "admin")
            status_dict = _serialize_status(status, role=role, host=self._host)
            vlan_id, vlan_pr = detect_pon_internet_vlan(status)

            backup_error = ""
            if self._cached_creds is None:
                try:
                    _, _, self._cached_creds = download_and_decrypt_backup(client)
                except BackupError as exc:
                    backup_error = _map_exception(exc)["error_code"]

            creds_dict = _serialize_credentials(self._cached_creds)
            result: dict[str, Any] = {
                "ok": True,
                "vlan_id": vlan_id,
                "vlan_pr": vlan_pr,
                "default_port": status.default_bridge_eth,
                "ports": status_dict["ports"],
                "pppoe": creds_dict["pppoe"],
                "voip_configured": status_dict["mode"]["voip_configured"],
                "is_bridged": status_dict["mode"]["is_bridged"],
                "status": status_dict,
            }
            if backup_error:
                result["backup_error"] = backup_error
            return result

        return self._run_connected(_op)

    def apply_bridge(
        self,
        bound_eth: str,
        vlan_id: str,
        vlan_pr: str = "0",
    ) -> dict[str, Any]:
        """Enable native GPON Bridge Mode on the selected LAN port and VLAN."""

        def _op(client: Any) -> dict[str, Any]:
            eth_clean = str(bound_eth or "").strip()
            if eth_clean and not re.fullmatch(r"ETH__\d+", eth_clean):
                raise ValueError("Invalid Ethernet port identifier")
            vlan_clean = str(vlan_id or "").strip()
            if not vlan_clean.isdigit() or not (1 <= int(vlan_clean) <= 4094):
                raise ValueError("VLAN ID must be between 1 and 4094")
            prio_clean = str(vlan_pr if vlan_pr != "" else "0").strip()
            if not prio_clean.isdigit() or not (0 <= int(prio_clean) <= 7):
                raise ValueError("VLAN priority must be between 0 and 7")

            actions = enable_bridge(
                client,
                vlan_id=vlan_clean,
                vlan_pr=prio_clean,
                bound_eth=eth_clean,
                service_type="Others" if eth_clean else "Internet",
                disable_cwmp=True,
                dry_run=False,
            )
            logger.debug("apply_bridge bound_eth=%s vlan_id=%s ok=True", eth_clean, vlan_clean)
            return {
                "ok": True,
                "actions": actions,
                "status": self._status_dict_locked(client),
            }

        return self._run_connected(_op)

    def revert_bridge_mode(self, vlan_id: str = "") -> dict[str, Any]:
        """Delete GPON Bridge WAN and re-enable stock PON PPPoE."""

        def _op(client: Any) -> dict[str, Any]:
            vlan_clean = str(vlan_id or "").strip()
            if vlan_clean:
                if not vlan_clean.isdigit() or not (1 <= int(vlan_clean) <= 4094):
                    raise ValueError("VLAN ID must be between 1 and 4094")
            else:
                status = fetch_status(client)
                bridge_wan = _active_bridge_wan(status)
                if bridge_wan and bridge_wan.get("vlanID"):
                    vlan_clean = str(bridge_wan["vlanID"])
                else:
                    vlan_clean = detect_pon_internet_vlan(status)[0]

            actions = revert_bridge(client, vlan_id=vlan_clean, dry_run=False)
            logger.debug("revert_bridge_mode vlan_id=%s ok=True", vlan_clean)
            return {
                "ok": True,
                "actions": actions,
                "status": self._status_dict_locked(client),
            }

        return self._run_connected(_op)

    def change_management_ip(
        self,
        new_ip: str,
        netmask: str = "255.255.255.0",
    ) -> dict[str, Any]:
        """Update the router's management LAN IP/subnet and end the active session."""

        def _op(client: Any) -> dict[str, Any]:
            ip_clean = str(new_ip or "").strip()
            mask_clean = str(netmask or "255.255.255.0").strip()
            actions = change_lan_ip(client, new_ip=ip_clean, netmask=mask_clean, dry_run=False)
            self._clear_session_locked()
            logger.debug("change_management_ip new_ip=%s netmask=%s ok=True", ip_clean, mask_clean)
            return {
                "ok": True,
                "new_ip": ip_clean,
                "netmask": mask_clean,
                "actions": actions,
            }

        return self._run_connected(_op)

    def save_backup(self) -> dict[str, Any]:
        """Download `_backupcfg.bin` and save it with 0600 permissions via OS dialog."""
        with self._lock:
            if self._client is None:
                return _error_payload("not_connected", "Not connected to a router")
            dialogs = self._dialogs
        if dialogs is None:
            return _error_payload("generic", "File dialog provider is not configured")

        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = dialogs.save_file(
            "Save Encrypted Router Backup",
            f"xgb430v-backup-{ts}.bin",
            ("Router Backup (*.bin)", "All files (*.*)"),
        )
        if path is None:
            return {"ok": True, "cancelled": True}

        def _op(client: Any) -> dict[str, Any]:
            raw, _, creds = download_and_decrypt_backup(client, save_path=path)
            if os.name == "posix":
                os.chmod(path, 0o600)
            self._cached_creds = creds
            logger.debug("save_backup path=%s bytes=%s ok=True", path, len(raw))
            return {
                "ok": True,
                "path": str(path),
                "bytes": len(raw),
            }

        return self._run_connected(_op)

    def save_setup_summary(
        self,
        port_desc: str,
        mgmt_ip: str,
        ppp_user: str,
    ) -> dict[str, Any]:
        """Save a plain-text Bridge Mode setup summary with 0600 permissions."""
        dialogs = self._dialogs
        if dialogs is None:
            return _error_payload("generic", "File dialog provider is not configured")

        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = dialogs.save_file(
            "Save Bridge Mode Setup Summary",
            f"xgb430v-setup-summary-{ts}.txt",
            ("Text files (*.txt)", "All files (*.*)"),
        )
        if path is None:
            return {"ok": True, "cancelled": True}

        content = (
            "DIGI TP-Link XGB430v Bridge Mode Summary\n"
            "========================================\n"
            f"WAN bridge port : {port_desc}\n"
            "Downstream WAN  : PPPoE (untagged — no VLAN tag), MTU 1492, IPv6 DHCPv6-PD (/56)\n"
            f"PPPoE username  : {ppp_user or '(see backup)'}\n"
            f"ONT mgmt URL    : http://{mgmt_ip}/ (via LAN1-LAN4 or DIGI Wi-Fi)\n"
            "Recovery        : Hold Reset pinhole 10s to restore factory DIGI defaults.\n"
        )
        try:
            _write_secret_file(path, content)
        except OSError as exc:
            return _map_exception(exc)
        return {"ok": True, "path": str(path)}

    def get_credentials(self) -> dict[str, Any]:
        """Return extracted PPPoE, GPON, SIP, and local router account credentials."""

        def _op(client: Any) -> dict[str, Any]:
            if self._cached_creds is None:
                _, _, self._cached_creds = download_and_decrypt_backup(client)
            status = fetch_status(client)
            creds_dict = _serialize_credentials(self._cached_creds)
            if not creds_dict["gpon_sn"] and status.gpon_sn:
                creds_dict["gpon_sn"] = status.gpon_sn
            vlan_id, vlan_pr = detect_pon_internet_vlan(status)
            return {
                "ok": True,
                "credentials": creds_dict,
                "vlan_id": vlan_id,
                "vlan_pr": vlan_pr,
                "olt_mode": status.olt_mode,
            }

        return self._run_connected(_op)

    def open_offline_backup(self) -> dict[str, Any]:
        """Open and decrypt a `_backupcfg.bin` file locally without a router connection."""
        dialogs = self._dialogs
        if dialogs is None:
            return _error_payload("generic", "File dialog provider is not configured")

        path = dialogs.open_file(
            "Open Encrypted Router Backup",
            ("Router Backup (*.bin)", "All files (*.*)"),
        )
        if path is None:
            return {"ok": True, "cancelled": True}

        try:
            raw = path.read_bytes()
            xml_text = decrypt_backup(raw)
            creds = extract_credentials(xml_text)
        except (BackupError, OSError, ValueError) as exc:
            err = _map_exception(exc)
            logger.debug("open_offline_backup path=%s error_code=%s", path, err.get("error_code"))
            return err

        with self._lock:
            self._offline_xml = xml_text
            self._offline_creds = creds
            self._offline_filename = path.name

        logger.debug("open_offline_backup path=%s ok=True", path)
        return {
            "ok": True,
            "filename": path.name,
            "path": str(path),
            "credentials": _serialize_credentials(creds),
        }

    def export_offline_xml(self) -> dict[str, Any]:
        """Export the decrypted XML from the loaded offline backup or active router."""
        with self._lock:
            xml_text = self._offline_xml
            offline_name = self._offline_filename
            client = self._client
        if not xml_text and client is None:
            return _error_payload("invalid_backup", "No backup file is loaded")

        dialogs = self._dialogs
        if dialogs is None:
            return _error_payload("generic", "File dialog provider is not configured")

        stem = Path(offline_name).stem if offline_name else "xgb430v-backup"
        path = dialogs.save_file(
            "Export Decrypted Configuration XML",
            f"{stem}-decrypted.xml",
            ("XML files (*.xml)", "All files (*.*)"),
        )
        if path is None:
            return {"ok": True, "cancelled": True}

        try:
            if not xml_text:
                with self._lock:
                    if self._client is None:
                        return _error_payload("not_connected", "Not connected to a router")
                    _, xml_text, creds = download_and_decrypt_backup(self._client)
                    self._cached_creds = creds
            _write_secret_file(path, xml_text)
        except _HANDLED_ERRORS as exc:
            return _map_exception(exc)

        return {"ok": True, "path": str(path)}
