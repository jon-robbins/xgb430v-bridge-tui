"""High-level TP-Link XGB430v Pro operations (status, backup, GPON bridge, harden, revert)."""

from __future__ import annotations

import ipaddress
import os
import re
import secrets
import string
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from xgb430v_bridge.backup import (
    BackupCredentials,
    BackupError,
    build_backup_url,
    decrypt_backup,
    extract_credentials,
)
from xgb430v_bridge.client import AuthError, LoginLockedError, RouterError, XGB430vClient

DEFAULT_PORT_MAP = "LAN1_LAN2_LAN3_LAN4_WAN/LAN5"

# Fallback labels when INCLUDE_WPB_ETH_PORT_MAP is unavailable
ETH_PORT_LABELS: dict[str, str] = {
    "ETH__0": "LAN1 (1G)",
    "ETH__1": "LAN2 (1G)",
    "ETH__2": "LAN3 (1G)",
    "ETH__3": "LAN4 (1G)",
    "ETH__4": "Blue WAN/LAN5 port (10G)",
}

ETH_PORT_ALIASES: dict[str, str] = {
    "ETH__0": "LAN1",
    "ETH__1": "LAN2",
    "ETH__2": "LAN3",
    "ETH__3": "LAN4",
    "ETH__4": "LAN5",
}


def parse_eth_port_map(port_map: str) -> tuple[dict[str, str], dict[str, str], str]:
    """Parse `INCLUDE_WPB_ETH_PORT_MAP` into (labels, aliases, default_wan_eth_id).

    Example: "LAN1_LAN2_LAN3_LAN4_WAN/LAN5" -> ETH__0..ETH__4, default "ETH__4".
    Works across XGB430v Pro (10G WAN/LAN5) and sibling models with different port counts.
    """
    raw_ports = [p.strip() for p in (port_map or DEFAULT_PORT_MAP).split("_") if p.strip()]
    if not raw_ports:
        return dict(ETH_PORT_LABELS), dict(ETH_PORT_ALIASES), "ETH__4"

    labels: dict[str, str] = {}
    aliases: dict[str, str] = {}
    default_eth = f"ETH__{len(raw_ports) - 1}"

    for idx, token in enumerate(raw_ports):
        eth_id = f"ETH__{idx}"
        if "WAN" in token.upper():
            default_eth = eth_id
            # Extract trailing LANn alias if present (e.g. "WAN/LAN5" -> "LAN5")
            lan_part = token.split("/")[-1] if "/" in token else token
            aliases[eth_id] = lan_part
            labels[eth_id] = f"Blue {token} port (recommended)"
        else:
            aliases[eth_id] = token
            labels[eth_id] = token

    return labels, aliases, default_eth


def _eth_entry_link_status(entry: dict[str, Any]) -> str:
    """Resolve effective Ethernet link state ('Up'/'Down').

    DIGI XGB430v Pro firmware reports ``status='Up'`` with ``maxBitRate='-1'``
    on unplugged switch ports, so a non-positive integer ``maxBitRate`` means Down.
    """
    raw_status = str(entry.get("status", ""))
    if raw_status.lower() != "up":
        return raw_status or "Down"
    max_rate = entry.get("maxBitRate")
    if max_rate not in (None, ""):
        try:
            if int(str(max_rate).strip()) <= 0:
                return "Down"
        except ValueError:
            pass
    return "Up"


def eth_port_status(
    status: RouterStatus,
    eth_id: str,
    aliases: dict[str, str] | None = None,
) -> str | None:
    """Return live link status ('Up'/'Down') for an ETH__n port, or None if unknown."""
    alias_map = aliases or status.eth_port_aliases or ETH_PORT_ALIASES
    alias = alias_map.get(eth_id)
    if not alias:
        return None
    for p in status.eth_ports:
        if p.get("alias") == alias:
            return _eth_entry_link_status(p)
    return None


def eth_port_speed_mbps(
    status: RouterStatus,
    eth_id: str,
    aliases: dict[str, str] | None = None,
) -> int | None:
    """Return negotiated link speed in Mbps for an Up port, or None when unplugged/unknown."""
    alias_map = aliases or status.eth_port_aliases or ETH_PORT_ALIASES
    alias = alias_map.get(eth_id)
    if not alias:
        return None
    for p in status.eth_ports:
        if p.get("alias") == alias:
            if _eth_entry_link_status(p).lower() != "up":
                return None
            max_rate = p.get("maxBitRate")
            if max_rate not in (None, ""):
                try:
                    rate = int(str(max_rate).strip())
                    return rate if rate > 0 else None
                except ValueError:
                    return None
            return None
    return None


def active_mgmt_lan_ports(
    status: RouterStatus,
    *,
    exclude_eth: str = "",
) -> list[str]:
    """Return non-bridged LAN aliases that currently have physical link Up."""
    alias_map = status.eth_port_aliases or ETH_PORT_ALIASES
    excluded_alias = alias_map.get(exclude_eth, "")
    up_ports: list[str] = []
    for alias in alias_map.values():
        if alias == excluded_alias:
            continue
        for p in status.eth_ports:
            if p.get("alias") == alias and _eth_entry_link_status(p).lower() == "up":
                up_ports.append(alias)
                break
    return up_ports


@dataclass
class RouterStatus:
    model: str = ""
    hardware_version: str = ""
    firmware_version: str = ""
    lan_ip: str = ""
    lan_mask: str = ""
    cwmp_enabled: str = ""
    acs_url_set: bool = False
    http_remote_enabled: str = ""
    https_remote_enabled: str = ""
    telnet_local_enabled: str = ""
    telnet_remote_enabled: str = ""
    ssh_local_enabled: str = ""
    ssh_remote_enabled: str = ""
    gpon_sn: str = ""
    olt_mode: str = ""
    admin_default_pwd: str = ""
    default_bridge_eth: str = "ETH__4"
    eth_port_labels: dict[str, str] = field(default_factory=lambda: dict(ETH_PORT_LABELS))
    eth_port_aliases: dict[str, str] = field(default_factory=lambda: dict(ETH_PORT_ALIASES))
    wans: list[dict[str, Any]] = field(default_factory=list)
    eth_ports: list[dict[str, Any]] = field(default_factory=list)
    wifi_bands: list[dict[str, Any]] = field(default_factory=list)


def _safe_dm(fn: Any, *args: Any, default: Any = None) -> Any:
    try:
        return fn(*args)
    except RouterError:
        return default


def fetch_status(client: XGB430vClient) -> RouterStatus:
    """Collect a read-only, sanitised status snapshot from the router."""
    dev = _safe_dm(client.dm_get, "DEV2_DEV_INFO", default={}) or {}
    cwmp = _safe_dm(client.dm_get, "DEV2_MANAGEMENT_SERVER", default={}) or {}
    http_cfg = _safe_dm(client.dm_get, "DEV2_HTTP_CFG", default={}) or {}
    telnet_cfg = _safe_dm(client.dm_get, "DEV2_TELNET_CFG", default={}) or {}
    ssh_cfg = _safe_dm(client.dm_get, "DEV2_SSH_CFG", default={}) or {}
    user_cfg = _safe_dm(client.dm_get, "DEV2_USER_CFG", default={}) or {}
    gpon_auth = (
        _safe_dm(client.dm_get, "DEV2_GPON_AUTH", {"stack": "1,0,0,0,0,0"}, default={}) or {}
    )
    lans = _safe_dm(client.dm_get_list, "DEV2_ADT_LAN", default=[]) or []
    wans = _safe_dm(client.dm_get_list, "DEV2_ADT_WAN", default=[]) or []
    eths = _safe_dm(client.dm_get_list, "DEV2_ETH_INTF", default=[]) or []
    wifis = _safe_dm(client.dm_get_list, "DEV2_ADT_WIFI_COMMON", default=[]) or []
    flags = client.fetch_oid_flags() if hasattr(client, "fetch_oid_flags") else {}
    port_labels, port_aliases, default_bridge_eth = parse_eth_port_map(
        flags.get("INCLUDE_WPB_ETH_PORT_MAP", "")
    )

    default_lan = next((x for x in lans if x.get("groupName") == "Default"), lans[0] if lans else {})

    sanitised_wans = [
        {
            "stack": w.get("stack", ""),
            "name": w.get("name", ""),
            "accessMode": w.get("accessMode", ""),
            "connType": w.get("connType", ""),
            "serviceType": w.get("serviceType", ""),
            "vlanEnabled": w.get("vlanEnabled", ""),
            "vlanID": w.get("vlanID", ""),
            "vlanPr": w.get("vlanPr", ""),
            "enable": w.get("enable", ""),
            "connStatusV4": w.get("connStatusV4", ""),
            "ifName": w.get("ifName", ""),
            "boundTSEthList": w.get("boundTSEthList", ""),
            "disableDHCP": w.get("disableDHCP", ""),
        }
        for w in wans
    ]

    sanitised_eths = [
        {
            "alias": e.get("X_TP_IfNameAlias", "") or e.get("X_TP_Alias", "") or e.get("alias", ""),
            "name": e.get("name", ""),
            "status": e.get("status", ""),
            "maxBitRate": e.get("maxBitRate", ""),
            "duplexMode": e.get("duplexMode", ""),
        }
        for e in eths
    ]

    sanitised_wifi = [
        {
            "stack": wf.get("stack", ""),
            "band": wf.get("band", ""),
            "primaryEnable": wf.get("primaryEnable", ""),
            "guestEnable": wf.get("guestEnable", ""),
            "channel": wf.get("channel", ""),
        }
        for wf in wifis
    ]

    return RouterStatus(
        model=str(dev.get("modelName", "")),
        hardware_version=str(dev.get("hardwareVersion", "")),
        firmware_version=str(dev.get("softwareVersion", "")),
        lan_ip=str(default_lan.get("IPAddress", "")),
        lan_mask=str(default_lan.get("IPSubnetMask", "")),
        cwmp_enabled=str(cwmp.get("enableCWMP", "")),
        acs_url_set=bool(cwmp.get("URL")),
        http_remote_enabled=str(http_cfg.get("httpRemoteEnabled", "")),
        https_remote_enabled=str(http_cfg.get("httpsRemoteEnabled", "")),
        telnet_local_enabled=str(telnet_cfg.get("telnetLocalEnabled", "")),
        telnet_remote_enabled=str(telnet_cfg.get("telnetRemoteEnabled", "")),
        ssh_local_enabled=str(ssh_cfg.get("localEnabled", "")),
        ssh_remote_enabled=str(ssh_cfg.get("remoteEnabled", "")),
        gpon_sn=str(
            gpon_auth.get("gponSn", "")
            or gpon_auth.get("SN", "")
            or gpon_auth.get("X_TP_GPONSN", "")
        ),
        olt_mode=str(gpon_auth.get("oltMode", "")),
        admin_default_pwd=str(user_cfg.get("adminDefaultPwdSign", "")),
        default_bridge_eth=default_bridge_eth,
        eth_port_labels=port_labels,
        eth_port_aliases=port_aliases,
        wans=sanitised_wans,
        eth_ports=sanitised_eths,
        wifi_bands=sanitised_wifi,
    )


def download_and_decrypt_backup(
    client: XGB430vClient,
    *,
    save_path: Path | None = None,
) -> tuple[bytes, str, BackupCredentials]:
    """Download `_backupcfg.bin`, optionally save it with 0600 perms, and decrypt in memory."""
    dev_info = client.dm_get("DEV2_DEV_INFO")
    flags = client.fetch_oid_flags()
    if flags.get("INCLUDE_AES_ENCRYPT_CONFIGFILE") == "1":
        raise BackupError(
            "This firmware uses AES-encrypted config backups (INCLUDE_AES_ENCRYPT_CONFIGFILE=1), "
            "which is not yet supported by the DES-ECB backup decryptor."
        )
    sys_cfg: dict[str, Any] = {}
    if flags.get("INCLUDE_DIGITAL_SIGNATURE") == "1":
        sys_cfg = _safe_dm(client.dm_get, "DEV2_SYS_CFG", default={}) or {}
    backup_url = build_backup_url(dev_info, sys_cfg, flags)
    raw = client.download_raw(backup_url)
    if save_path is not None:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        save_path.write_bytes(raw)
        os.chmod(save_path, 0o600)
    xml_text = decrypt_backup(raw)
    creds = extract_credentials(xml_text)
    return raw, xml_text, creds


def smart_login(
    client: XGB430vClient,
    password: str,
    *,
    save_backup_path: Path | None = None,
) -> tuple[str, BackupCredentials | None]:
    """Authenticate with a single password: try `user` -> auto-elevate `admin`, else direct `admin`.

    Returns `(effective_admin_password, extracted_credentials_or_None)`.
    Never retries when the router reports a login lockout (error 71234).
    """
    try:
        creds = escalate_to_admin(client, password, user_name="user", save_backup_path=save_backup_path)
        return creds.admin_password() or password, creds
    except LoginLockedError:
        raise
    except AuthError:
        # Password was not `user` — try direct `admin` login
        client.login("admin", password)
        return password, None


def escalate_to_admin(
    client: XGB430vClient,
    user_password: str,
    *,
    user_name: str = "user",
    save_backup_path: Path | None = None,
) -> BackupCredentials:
    """Log in as `user`, extract the `admin` password from `_backupcfg.bin`, and re-login as `admin`."""
    client.login(user_name, user_password)
    _, _, creds = download_and_decrypt_backup(client, save_path=save_backup_path)
    admin_pwd = creds.admin_password()
    if not admin_pwd:
        raise AuthError("Could not locate `admin` password inside decrypted backup XML")
    client.logout()
    client.login("admin", admin_pwd)
    return creds


def enable_bridge(
    client: XGB430vClient,
    *,
    bridge_name: str = "gpon-bridge",
    vlan_id: str = "20",
    vlan_pr: str = "0",
    bound_eth: str = "ETH__4",
    service_type: str = "Others",
    disable_cwmp: bool = True,
    dry_run: bool = False,
) -> list[str]:
    """Configure native GPON Bridge Mode on the XGB430v Pro (matches verified setup-gpon-bridge.js)."""
    actions: list[str] = []

    if disable_cwmp:
        actions.append("Set DEV2_MANAGEMENT_SERVER.enableCWMP = '0' (prevent DIGI ACS revert)")
        if not dry_run:
            client.dm_set("DEV2_MANAGEMENT_SERVER", {"enableCWMP": "0"})

    wans = client.dm_get_list("DEV2_ADT_WAN")
    ppp = next(
        (
            w
            for w in wans
            if w.get("accessMode") == "PON"
            and w.get("connType") == "PPPoE"
            and str(w.get("vlanID")) == str(vlan_id)
        ),
        None,
    )
    if ppp and str(ppp.get("enable")) != "0":
        actions.append(f"Disable existing PON PPPoE WAN {ppp.get('name')} (stack {ppp.get('stack')})")
        if not dry_run:
            client.dm_set("DEV2_ADT_WAN", {"stack": ppp["stack"], "enable": "0"})
    else:
        actions.append(f"PON PPPoE WAN on VLAN {vlan_id} already disabled or absent")

    existing_bridge = next(
        (
            w
            for w in wans
            if w.get("accessMode") == "PON"
            and w.get("connType") == "Bridge"
            and str(w.get("vlanID")) == str(vlan_id)
        ),
        None,
    )
    if existing_bridge:
        if str(existing_bridge.get("enable")) != "1":
            actions.append(
                f"Re-enable existing GPON Bridge WAN {existing_bridge.get('name')} "
                f"(stack {existing_bridge.get('stack')})"
            )
            if not dry_run:
                client.dm_set("DEV2_ADT_WAN", {"stack": existing_bridge["stack"], "enable": "1"})
        else:
            actions.append(f"GPON Bridge WAN {existing_bridge.get('name')} already enabled")
    else:
        port_label = ETH_PORT_LABELS.get(bound_eth, bound_eth or "all LAN ports")
        actions.append(
            f"Add GPON Bridge WAN '{bridge_name}' (VLAN {vlan_id}, priority {vlan_pr}, "
            f"serviceType={service_type}, bound={port_label}, disableDHCP=1)"
        )
        if not dry_run:
            client.dm_add(
                "DEV2_ADT_WAN",
                {
                    "accessMode": "PON",
                    "connType": "Bridge",
                    "customConnName": bridge_name,
                    "serviceType": service_type,
                    "enable": "1",
                    "vlanEnabled": "1",
                    "vlanMode": "2",
                    "vlanID": str(vlan_id),
                    "vlanPr": str(vlan_pr),
                    "vlanMcast": "0",
                    "NATEnabled": "0",
                    "fullconeNATEnabled": "0",
                    "IGMPProxyEnabled": "0",
                    "maxMTUSize": "1500",
                    "X_TP_DefaultGw4Conn": "",
                    "X_TP_DefaultGw6Conn": "",
                    "boundLANIntfList": "",
                    "boundTSList": "",
                    "boundTSEthList": bound_eth,
                    "disableDHCP": "1",
                },
            )

    return actions


def detect_pon_internet_vlan(status: RouterStatus) -> tuple[str, str]:
    """Auto-detect the ISP's GPON Internet VLAN ID and 802.1p priority from live WANs."""
    for conn_type in ("PPPoE", "Bridge"):
        for w in status.wans:
            if w.get("accessMode") == "PON" and w.get("connType") == conn_type and w.get("vlanID"):
                return str(w["vlanID"]), str(w.get("vlanPr") or "0")
    return "20", "0"


def set_cwmp_enabled(
    client: XGB430vClient,
    *,
    enabled: bool,
    dry_run: bool = False,
) -> list[str]:
    """Enable or disable TR-069 / CWMP (ISP remote ACS management)."""
    val = "1" if enabled else "0"
    verb = "Enable" if enabled else "Disable"
    actions = [f"{verb} TR-069 / CWMP (DEV2_MANAGEMENT_SERVER.enableCWMP = '{val}')"]
    if not dry_run:
        client.dm_set("DEV2_MANAGEMENT_SERVER", {"enableCWMP": val})
    return actions


def set_wifi_enabled(
    client: XGB430vClient,
    *,
    enabled: bool,
    dry_run: bool = False,
) -> list[str]:
    """Enable or disable all Wi-Fi primary radios not already in the target state."""
    target = "1" if enabled else "0"
    verb = "Enable" if enabled else "Disable"
    actions: list[str] = []
    wifis = client.dm_get_list("DEV2_ADT_WIFI_COMMON")
    for wf in wifis:
        band = wf.get("band", wf.get("stack", ""))
        if str(wf.get("primaryEnable", "0")) != target:
            actions.append(f"{verb} Wi-Fi radio {band} (DEV2_ADT_WIFI_COMMON)")
            if not dry_run:
                client.dm_set(
                    "DEV2_ADT_WIFI_COMMON",
                    {"stack": wf["stack"], "primaryEnable": target},
                )
    return actions


def set_remote_web_enabled(
    client: XGB430vClient,
    *,
    enabled: bool,
    dry_run: bool = False,
) -> list[str]:
    """Enable HTTPS-only or disable remote HTTP/HTTPS web administration."""
    payload = (
        {"httpRemoteEnabled": "0", "httpsRemoteEnabled": "1", "httpRefererCheckEnabled": "1"}
        if enabled
        else {"httpRemoteEnabled": "0", "httpsRemoteEnabled": "0", "httpRefererCheckEnabled": "1"}
    )
    msg = (
        "Enable HTTPS remote web admin and keep Referer check enabled (DEV2_HTTP_CFG)"
        if enabled
        else "Disable remote HTTP/HTTPS and keep Referer check enabled (DEV2_HTTP_CFG)"
    )
    if not dry_run:
        client.dm_set("DEV2_HTTP_CFG", payload)
    return [msg]


def set_telnet_enabled(
    client: XGB430vClient,
    *,
    enabled: bool,
    dry_run: bool = False,
) -> list[str]:
    """Enable local LAN Telnet only or disable both local and remote Telnet."""
    payload = (
        {"telnetLocalEnabled": "1", "telnetRemoteEnabled": "0"}
        if enabled
        else {"telnetLocalEnabled": "0", "telnetRemoteEnabled": "0"}
    )
    msg = (
        "Enable local LAN Telnet only (DEV2_TELNET_CFG)"
        if enabled
        else "Disable local and remote Telnet (DEV2_TELNET_CFG)"
    )
    if not dry_run:
        client.dm_set("DEV2_TELNET_CFG", payload)
    return [msg]


def set_ssh_enabled(
    client: XGB430vClient,
    *,
    enabled: bool,
    dry_run: bool = False,
) -> list[str]:
    """Enable local LAN SSH only or disable both local and remote SSH."""
    payload = (
        {"localEnabled": "1", "remoteEnabled": "0"}
        if enabled
        else {"localEnabled": "0", "remoteEnabled": "0"}
    )
    msg = (
        "Enable local LAN SSH only (DEV2_SSH_CFG)"
        if enabled
        else "Disable local and remote SSH (DEV2_SSH_CFG)"
    )
    if not dry_run:
        client.dm_set("DEV2_SSH_CFG", payload)
    return [msg]


def harden_router(
    client: XGB430vClient,
    *,
    disable_cwmp: bool = False,
    disable_remote_http: bool = True,
    disable_telnet: bool = True,
    disable_ssh: bool = True,
    disable_wifi: bool = False,
    dry_run: bool = False,
) -> list[str]:
    """Disable remote HTTP/HTTPS, Telnet, SSH, and optionally CWMP and Wi-Fi radios."""
    actions: list[str] = []

    if disable_cwmp:
        actions.extend(set_cwmp_enabled(client, enabled=False, dry_run=dry_run))

    if disable_remote_http:
        actions.extend(set_remote_web_enabled(client, enabled=False, dry_run=dry_run))

    if disable_telnet:
        actions.extend(set_telnet_enabled(client, enabled=False, dry_run=dry_run))

    if disable_ssh:
        actions.extend(set_ssh_enabled(client, enabled=False, dry_run=dry_run))

    if disable_wifi:
        actions.extend(set_wifi_enabled(client, enabled=False, dry_run=dry_run))

    return actions


def revert_bridge(
    client: XGB430vClient,
    *,
    vlan_id: str = "20",
    dry_run: bool = False,
) -> list[str]:
    """Delete the GPON Bridge WAN on `vlan_id` and re-enable PON PPPoE."""
    actions: list[str] = []
    wans = client.dm_get_list("DEV2_ADT_WAN")

    bridges = [
        w
        for w in wans
        if w.get("accessMode") == "PON"
        and w.get("connType") == "Bridge"
        and str(w.get("vlanID")) == str(vlan_id)
    ]
    for br in bridges:
        actions.append(f"Delete GPON Bridge WAN {br.get('name')} (stack {br.get('stack')})")
        if not dry_run:
            client.dm_del("DEV2_ADT_WAN", br["stack"])

    ppp = next(
        (
            w
            for w in wans
            if w.get("accessMode") == "PON"
            and w.get("connType") == "PPPoE"
            and str(w.get("vlanID")) == str(vlan_id)
        ),
        None,
    )
    if ppp:
        actions.append(f"Re-enable PON PPPoE WAN {ppp.get('name')} (stack {ppp.get('stack')})")
        if not dry_run:
            client.dm_set("DEV2_ADT_WAN", {"stack": ppp["stack"], "enable": "1"})
    else:
        actions.append(f"Warning: no existing PON PPPoE WAN on VLAN {vlan_id} found to re-enable")

    return actions


def validate_router_password(new_password: str, old_password: str) -> None:
    """Enforce TP-Link XGB430v Pro web password rules (main_manageCtrl.htm:3084-3132)."""
    if not (6 <= len(new_password) <= 32):
        raise ValueError("Password must be between 6 and 32 characters")
    if " " in new_password:
        raise ValueError("Password must not contain spaces")
    if new_password == old_password:
        raise ValueError("New password must differ from current password")
    classes = sum(
        [
            bool(re.search(r"[A-Za-z]", new_password)),
            bool(re.search(r"\d", new_password)),
            bool(re.search(r"[~!@#$%^&*?_\-]", new_password)),
        ]
    )
    if classes < 2:
        raise ValueError("Password must include at least two character types (letters, digits, symbols)")


def generate_strong_password(length: int = 18) -> str:
    """Generate a cryptographically random password meeting router password rules."""
    if not (6 <= length <= 32):
        raise ValueError("Password length must be between 6 and 32 characters")
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*?"
    while True:
        pwd = "".join(secrets.choice(alphabet) for _ in range(length))
        try:
            validate_router_password(pwd, "")
            return pwd
        except ValueError:
            continue


def rotate_password(
    client: XGB430vClient,
    *,
    username: str,
    old_password: str,
    new_password: str,
) -> None:
    """Change a router account password via `/cgi/auth` and invalidate the current session."""
    validate_router_password(new_password, old_password)
    client.dm_cgi(
        "/cgi/auth",
        {
            "oldName": username,
            "newName": username,
            "oldPwd": old_password,
            "name": username,
            "pwd": new_password,
        },
    )
    # Router logs out on /cgi/auth success
    client.logout()


def change_lan_ip(
    client: XGB430vClient,
    *,
    new_ip: str = "192.168.200.1",
    netmask: str = "255.255.255.0",
    dry_run: bool = False,
) -> list[str]:
    """Update the Default LAN IP/subnet (and matching DHCP pool). Router may reboot."""
    iface = ipaddress.IPv4Interface(f"{new_ip}/{netmask}")
    net = iface.network
    hosts = list(net.hosts())
    if len(hosts) < 20:
        raise ValueError("Subnet too small for LAN + DHCP pool")

    actions: list[str] = []
    lans = client.dm_get_list("DEV2_ADT_LAN")
    default_lan = next((x for x in lans if x.get("groupName") == "Default"), None)
    if not default_lan:
        raise RouterError("Default LAN object not found in DEV2_ADT_LAN")

    pool_start = str(net.network_address + 100) if net.num_addresses >= 256 else str(hosts[1])
    pool_end = str(net.network_address + 199) if net.num_addresses >= 256 else str(hosts[-2])

    actions.append(
        f"Update Default LAN (stack {default_lan['stack']}): "
        f"{default_lan.get('IPAddress')} -> {new_ip}/{netmask}"
    )
    if not dry_run:
        client.dm_set(
            "DEV2_ADT_LAN",
            {
                "stack": default_lan["stack"],
                "IPAddress": new_ip,
                "IPSubnetMask": netmask,
            },
        )

    pools = _safe_dm(client.dm_get_list, "DEV2_DHCPV4_SERVER_POOL", default=[]) or []
    if pools:
        pool = pools[0]
        actions.append(
            f"Update DHCPv4 pool (stack {pool['stack']}): {pool_start} - {pool_end}, gw {new_ip}"
        )
        if not dry_run:
            client.dm_set(
                "DEV2_DHCPV4_SERVER_POOL",
                {
                    "stack": pool["stack"],
                    "minAddress": pool_start,
                    "maxAddress": pool_end,
                    "IPRouters": new_ip,
                    "DNSServers": new_ip,
                },
            )

    return actions
