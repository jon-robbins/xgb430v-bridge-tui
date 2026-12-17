"""Read-only, privacy-safe router compatibility probe and feasibility report generator."""

from __future__ import annotations

import ipaddress
import json
import re
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from rich.console import Console
from rich.table import Table

from xgb430v_bridge import __version__
from xgb430v_bridge.backup import BackupError, build_backup_url, decrypt_backup, extract_credentials
from xgb430v_bridge.client import (
    _RE_INCLUDE,
    _RE_VAR,
    AuthError,
    LoginLockedError,
    RouterError,
    SessionBusyError,
    XGB430vClient,
)
from xgb430v_bridge.operations import parse_eth_port_map

_RE_HTML_TITLE = re.compile(r"<title[^>]*>([\s\S]*?)</title>", re.IGNORECASE)
_RE_SCRIPT_SRC = re.compile(r'<script[^>]+src=["\']([^"\']+)["\']', re.IGNORECASE)
_RE_ETH_TOKEN = re.compile(r"ETH__\d+")
_RE_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_RE_MAC = re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b")

_SAFE_FLAG_KEYS = frozenset(
    {
        "INCLUDE_WPB_ETH_PORT_MAP",
        "INCLUDE_AES_ENCRYPT_CONFIGFILE",
        "INCLUDE_USER_RESTRICTION",
    }
)
_SAFE_FLAG_PREFIXES = (
    "INCLUDE_PON",
    "INCLUDE_GPON",
    "INCLUDE_VOIP",
    "INCLUDE_TR069",
    "INCLUDE_CWMP",
    "INCLUDE_HTTP",
    "INCLUDE_TELNET",
    "INCLUDE_SSH",
    "INCLUDE_WIFI",
    "INCLUDE_SPEC_",
)

_DEV_INFO_ALLOWLIST = (
    "modelName",
    "hardwareVersion",
    "softwareVersion",
    "productClass",
    "X_TP_ProductID",
    "description",
)

_VENDOR_KEYWORDS = (
    "tp-link",
    "gdpr",
    "zte",
    "huawei",
    "zyxel",
    "sagemcom",
    "sercomm",
    "openwrt",
    "luci",
)

FEATURE_LABELS: dict[str, str] = {
    "gdpr_api": "TP-Link GDPR API",
    "auth_and_elevation": "Login & admin elevation",
    "backup_decrypt": "Config backup decrypt",
    "cwmp_toggle": "ISP remote control (CWMP/TR-069)",
    "remote_access_toggles": "Web / Telnet / SSH toggles",
    "admin_password_rotation": "Admin password change",
    "wifi_toggle": "Wi-Fi radio toggle",
    "bridge_mode": "GPON Bridge Mode & port map",
    "management_ip_change": "Management LAN IP change",
}


def _redact_text(text: str) -> str:
    """Scrub accidental IPs or MAC addresses from short diagnostic strings."""
    cleaned = _RE_MAC.sub("[MAC]", text)
    cleaned = _RE_IPV4.sub("[IP]", cleaned)
    return cleaned


def _filter_oid_flags(flags: dict[str, str]) -> dict[str, Any]:
    """Return total flag count plus allowlisted hardware/capability INCLUDE_* flags."""
    relevant: dict[str, str] = {}
    for key in sorted(flags):
        if key in _SAFE_FLAG_KEYS or key.startswith(_SAFE_FLAG_PREFIXES):
            relevant[key] = _redact_text(str(flags[key]))
    return {
        "total_count": len(flags),
        "relevant": relevant,
    }


def _normalize_base_url(host: str, scheme: str = "http") -> str:
    raw = host.strip().rstrip("/")
    if raw.startswith(("http://", "https://")):
        return raw
    return f"{scheme}://{raw}"


def _extract_script_names(html_text: str) -> list[str]:
    names: list[str] = []
    for src in _RE_SCRIPT_SRC.findall(html_text):
        path = urlsplit(src).path.strip()
        if path and path not in names:
            names.append(path)
        if len(names) >= 25:
            break
    return names


def _detect_vendor_hints(blobs: list[str]) -> list[str]:
    joined = "\n".join(blobs).lower()
    return [kw for kw in _VENDOR_KEYWORDS if kw in joined]


def _inspect_http_root_and_gdpr(http: Any, base_url: str) -> dict[str, Any]:
    out: dict[str, Any] = {
        "base_url_scheme": urlsplit(base_url).scheme,
        "reachable": False,
        "root": {},
        "gdpr_supported": False,
        "gdpr_nn_hex_len": 0,
        "get_busy_supported": False,
        "oid_flags_preauth": {"total_count": 0, "relevant": {}},
    }
    headers = {"Referer": f"{base_url}/"}
    hints_blobs: list[str] = []

    resp = http.get("/")
    out["reachable"] = True
    server = str(resp.headers.get("server", ""))
    location = str(resp.headers.get("location", ""))
    loc_path = urlsplit(location).path if location else ""
    body = resp.text if isinstance(resp.text, str) else ""
    title_m = _RE_HTML_TITLE.search(body)
    title = re.sub(r"\s+", " ", title_m.group(1)).strip()[:120] if title_m else ""
    scripts = _extract_script_names(body)
    hints_blobs.extend([server, title, loc_path, " ".join(scripts), body[:8192]])

    out["root"] = {
        "status_code": resp.status_code,
        "server_header": _redact_text(server),
        "location_path": _redact_text(loc_path),
        "title": _redact_text(title),
        "scripts": scripts,
    }

    with suppress(httpx.HTTPError, OSError):
        gdpr_resp = http.post("/cgi/getGDPRParm", content=b"", headers=headers)
        out["gdpr_status_code"] = gdpr_resp.status_code
        if gdpr_resp.status_code == 200:
            vars_map = dict(_RE_VAR.findall(gdpr_resp.text))
            has_nn = "nn" in vars_map
            has_ee = "ee" in vars_map
            if has_nn and has_ee and "seq=" in gdpr_resp.text.replace(" ", ""):
                out["gdpr_supported"] = True
                out["gdpr_nn_hex_len"] = len(vars_map["nn"])
                hints_blobs.append("gdpr")

    with suppress(httpx.HTTPError, OSError):
        busy_resp = http.post("/cgi/getBusy", content=b"", headers=headers)
        out["get_busy_supported"] = busy_resp.status_code == 200

    with suppress(httpx.HTTPError, OSError):
        oid_resp = http.get("/js/oid_str.js")
        if oid_resp.status_code == 200:
            parsed_flags: dict[str, str] = {}
            for name, str_val, num_val in _RE_INCLUDE.findall(oid_resp.text):
                parsed_flags[name] = str_val if str_val != "" else num_val
            out["oid_flags_preauth"] = _filter_oid_flags(parsed_flags)

    out["vendor_hints"] = _detect_vendor_hints(hints_blobs)
    return out


def probe_unauthenticated(
    host: str,
    *,
    timeout: float = 5.0,
    http_client: Any = None,
) -> dict[str, Any]:
    """Fingerprint router HTTP root and TP-Link GDPR endpoints without logging in."""
    if http_client is not None:
        base_url = _normalize_base_url(host)
        try:
            return _inspect_http_root_and_gdpr(http_client, base_url)
        except (httpx.HTTPError, OSError) as exc:
            return {
                "base_url_scheme": urlsplit(base_url).scheme,
                "reachable": False,
                "error": _redact_text(str(exc)),
                "gdpr_supported": False,
                "get_busy_supported": False,
                "oid_flags_preauth": {"total_count": 0, "relevant": {}},
                "vendor_hints": [],
            }

    explicit_scheme = host.strip().startswith(("http://", "https://"))
    schemes = [urlsplit(_normalize_base_url(host)).scheme]
    if not explicit_scheme:
        schemes.append("https")

    last_err = ""
    for scheme in schemes:
        base_url = _normalize_base_url(host, scheme=scheme)
        try:
            with httpx.Client(
                base_url=base_url,
                timeout=timeout,
                follow_redirects=False,
                verify=(scheme != "https"),
                headers={"Referer": f"{base_url}/"},
            ) as client:
                return _inspect_http_root_and_gdpr(client, base_url)
        except (httpx.HTTPError, OSError) as exc:
            last_err = _redact_text(str(exc))

    return {
        "base_url_scheme": schemes[0],
        "reachable": False,
        "error": last_err,
        "gdpr_supported": False,
        "get_busy_supported": False,
        "oid_flags_preauth": {"total_count": 0, "relevant": {}},
        "vendor_hints": [],
    }


def _safe_dm_get(client: Any, oid: str) -> tuple[dict[str, Any] | None, str]:
    try:
        res = client.dm_get(oid)
        return (res if isinstance(res, dict) else {}), ""
    except (RouterError, httpx.HTTPError, OSError, KeyError, ValueError, TypeError) as exc:
        return None, _redact_text(str(exc))


def _safe_dm_get_list(client: Any, oid: str) -> tuple[list[dict[str, Any]] | None, str]:
    try:
        res = client.dm_get_list(oid)
        return (res if isinstance(res, list) else []), ""
    except (RouterError, httpx.HTTPError, OSError, KeyError, ValueError, TypeError) as exc:
        return None, _redact_text(str(exc))


def _is_private_ip(val: Any) -> bool:
    try:
        return bool(ipaddress.ip_address(str(val).strip()).is_private)
    except ValueError:
        return False


def _probe_backup_and_elevation(
    client: Any,
    flags: dict[str, str],
    dev_info: dict[str, Any] | None,
    logged_in_as: str,
    try_elevation: bool,
) -> tuple[dict[str, Any], bool | None]:
    """Read backup config, test decryption, and optionally probe admin elevation."""
    backup_info: dict[str, Any] = {
        "download_ok": False,
        "size_bytes": 0,
        "aes_encrypted_flag": flags.get("INCLUDE_AES_ENCRYPT_CONFIGFILE") == "1",
        "decrypt_ok": False,
        "decrypt_error": "",
        "found_admin_account": False,
        "found_user_account": False,
        "pppoe_count": 0,
        "sip_count": 0,
        "gpon_sn_found": False,
    }
    admin_elevation_ok: bool | None = None
    admin_pwd: str | None = None

    url_path = build_backup_url(dev_info or {}, oid_flags=flags)
    try:
        raw = client.download_raw(url_path)
        backup_info["download_ok"] = True
        backup_info["size_bytes"] = len(raw)
        xml_text = decrypt_backup(raw)
        creds = extract_credentials(xml_text)
        backup_info["decrypt_ok"] = True
        usernames = {e.username.lower() for e in creds.accounts}
        backup_info["found_admin_account"] = "admin" in usernames
        backup_info["found_user_account"] = "user" in usernames
        backup_info["pppoe_count"] = len(creds.pppoe)
        backup_info["sip_count"] = len(creds.sip)
        backup_info["gpon_sn_found"] = bool(creds.gpon_sn)
        admin_pwd = creds.admin_password()
    except BackupError as exc:
        backup_info["decrypt_error"] = _redact_text(str(exc))
    except (RouterError, httpx.HTTPError, OSError, ValueError) as exc:
        backup_info["decrypt_error"] = _redact_text(str(exc))

    if logged_in_as.lower() != "admin" and try_elevation and admin_pwd:
        try:
            client.login("admin", admin_pwd)
            admin_elevation_ok = True
        except (LoginLockedError, SessionBusyError, AuthError, RouterError):
            admin_elevation_ok = False

    return backup_info, admin_elevation_ok


def _probe_oid_schemas(client: Any, flags: dict[str, str]) -> dict[str, Any]:
    """Read and allowlist-sanitize every TP-Link TR-181 OID needed by RouterReclaim."""
    oids: dict[str, Any] = {}

    dev_info, err = _safe_dm_get(client, "DEV2_DEV_INFO")
    oids["DEV2_DEV_INFO"] = (
        {"error": err}
        if dev_info is None
        else {
            "keys": sorted(str(k) for k in dev_info),
            "fields": {
                k: str(dev_info[k]) for k in _DEV_INFO_ALLOWLIST if dev_info.get(k) not in (None, "")
            },
        }
    )

    mgmt, err = _safe_dm_get(client, "DEV2_MANAGEMENT_SERVER")
    oids["DEV2_MANAGEMENT_SERVER"] = (
        {"error": err}
        if mgmt is None
        else {
            "keys": sorted(str(k) for k in mgmt),
            "has_enable_cwmp": "enableCWMP" in mgmt,
            "cwmp_enabled_value": (
                str(mgmt.get("enableCWMP")) if str(mgmt.get("enableCWMP")) in {"0", "1"} else ""
            ),
            "acs_url_set": bool(mgmt.get("URL")),
        }
    )

    http_cfg, err = _safe_dm_get(client, "DEV2_HTTP_CFG")
    oids["DEV2_HTTP_CFG"] = (
        {"error": err}
        if http_cfg is None
        else {
            "keys": sorted(str(k) for k in http_cfg),
            "has_http_remote": "httpRemoteEnabled" in http_cfg,
            "has_https_remote": "httpsRemoteEnabled" in http_cfg,
            "has_referer_check": "httpRefererCheckEnabled" in http_cfg,
            "http_remote_value": str(http_cfg.get("httpRemoteEnabled", "")),
            "https_remote_value": str(http_cfg.get("httpsRemoteEnabled", "")),
        }
    )

    telnet_cfg, err = _safe_dm_get(client, "DEV2_TELNET_CFG")
    oids["DEV2_TELNET_CFG"] = (
        {"error": err}
        if telnet_cfg is None
        else {
            "keys": sorted(str(k) for k in telnet_cfg),
            "has_telnet_local": "telnetLocalEnabled" in telnet_cfg,
            "has_telnet_remote": "telnetRemoteEnabled" in telnet_cfg,
            "telnet_local_value": str(telnet_cfg.get("telnetLocalEnabled", "")),
            "telnet_remote_value": str(telnet_cfg.get("telnetRemoteEnabled", "")),
        }
    )

    ssh_cfg, err = _safe_dm_get(client, "DEV2_SSH_CFG")
    oids["DEV2_SSH_CFG"] = (
        {"error": err}
        if ssh_cfg is None
        else {
            "keys": sorted(str(k) for k in ssh_cfg),
            "has_ssh_local": "localEnabled" in ssh_cfg,
            "has_ssh_remote": "remoteEnabled" in ssh_cfg,
            "ssh_local_value": str(ssh_cfg.get("localEnabled", "")),
            "ssh_remote_value": str(ssh_cfg.get("remoteEnabled", "")),
        }
    )

    user_cfg, err = _safe_dm_get(client, "DEV2_USER_CFG")
    oids["DEV2_USER_CFG"] = (
        {"error": err}
        if user_cfg is None
        else {
            "keys": sorted(str(k) for k in user_cfg),
            "has_admin_default_pwd_sign": "adminDefaultPwdSign" in user_cfg,
            "admin_default_pwd_sign": str(user_cfg.get("adminDefaultPwdSign", "")),
        }
    )

    wifis, err = _safe_dm_get_list(client, "DEV2_ADT_WIFI_COMMON")
    oids["DEV2_ADT_WIFI_COMMON"] = (
        {"error": err}
        if wifis is None
        else {
            "count": len(wifis),
            "keys": sorted({str(k) for row in wifis for k in row}),
            "radios": [
                {
                    "band": str(row.get("band", "")),
                    "has_primary_enable": "primaryEnable" in row,
                    "has_stack": bool(row.get("stack")),
                }
                for row in wifis
            ],
        }
    )

    wans, err = _safe_dm_get_list(client, "DEV2_ADT_WAN")
    oids["DEV2_ADT_WAN"] = (
        {"error": err}
        if wans is None
        else {
            "count": len(wans),
            "keys": sorted({str(k) for row in wans for k in row}),
            "entries": [
                {
                    "accessMode": str(row.get("accessMode", "")),
                    "connType": str(row.get("connType", "")),
                    "serviceType": str(row.get("serviceType", "")),
                    "vlanID": str(row.get("vlanID", "")),
                    "vlanPr": str(row.get("vlanPr", "")),
                    "enable": str(row.get("enable", "")),
                    "has_bound_eth": "boundTSEthList" in row,
                    "bound_eth_tokens": _RE_ETH_TOKEN.findall(str(row.get("boundTSEthList", ""))),
                }
                for row in wans
            ],
        }
    )

    eths, err = _safe_dm_get_list(client, "DEV2_ETH_INTF")
    if eths is None:
        oids["DEV2_ETH_INTF"] = {"error": err}
    else:
        port_map_str = flags.get("INCLUDE_WPB_ETH_PORT_MAP", "")
        _, aliases_map, _ = parse_eth_port_map(port_map_str)
        expected_aliases = set(aliases_map.values())
        found_aliases = {
            str(row.get("X_TP_IfNameAlias") or row.get("alias") or "") for row in eths
        }
        oids["DEV2_ETH_INTF"] = {
            "count": len(eths),
            "keys": sorted({str(k) for row in eths for k in row}),
            "port_map_flag": port_map_str,
            "mapped_port_count": len(expected_aliases & found_aliases),
            "ports": [
                {
                    "alias": str(row.get("alias", "")),
                    "X_TP_IfNameAlias": str(row.get("X_TP_IfNameAlias", "")),
                    "status": str(row.get("status", "")),
                    "maxBitRate": str(row.get("maxBitRate", "")),
                    "enable": str(row.get("enable", "")),
                }
                for row in eths
            ],
        }

    lans, err = _safe_dm_get_list(client, "DEV2_ADT_LAN")
    oids["DEV2_ADT_LAN"] = (
        {"error": err}
        if lans is None
        else {
            "count": len(lans),
            "keys": sorted({str(k) for row in lans for k in row}),
            "has_default_group": any(row.get("groupName") == "Default" for row in lans)
            or bool(lans),
            "lan_ip_is_private": any(_is_private_ip(row.get("IPAddress", "")) for row in lans),
        }
    )

    dhcp, err = _safe_dm_get_list(client, "DEV2_DHCPV4_SERVER_POOL")
    oids["DEV2_DHCPV4_SERVER_POOL"] = (
        {"error": err}
        if dhcp is None
        else {
            "count": len(dhcp),
            "keys": sorted({str(k) for row in dhcp for k in row}),
        }
    )

    gpon, err = _safe_dm_get(client, "DEV2_GPON_AUTH")
    oids["DEV2_GPON_AUTH"] = (
        {"error": err}
        if gpon is None
        else {
            "keys": sorted(str(k) for k in gpon),
            "oltMode": str(gpon.get("oltMode", "")),
            "gpon_sn_present": bool(gpon.get("gponSn")),
        }
    )

    return oids


def probe_authenticated(
    client: Any,
    *,
    username: str = "auto",
    password: str,
    try_elevation: bool = True,
) -> dict[str, Any]:
    """Log in read-only and inspect backup decryption, elevation, and TR-181 OID schemas."""
    auth_info: dict[str, Any] = {
        "attempted": True,
        "login_ok": False,
        "login_user_used": "",
        "admin_elevation_ok": None,
        "error": "",
    }
    candidates = ["user", "admin"] if username == "auto" else [username]
    logged_in_user = ""

    for cand in candidates:
        try:
            client.login(cand, password)
            logged_in_user = cand
            auth_info["login_ok"] = True
            auth_info["login_user_used"] = cand
            break
        except (LoginLockedError, SessionBusyError) as exc:
            auth_info["error"] = _redact_text(str(exc))
            return {"auth": auth_info, "oid_flags": {}, "backup": {}, "oids": {}}
        except AuthError as exc:
            auth_info["error"] = _redact_text(str(exc))
            continue
        except (RouterError, httpx.HTTPError, OSError) as exc:
            auth_info["error"] = _redact_text(str(exc))
            return {"auth": auth_info, "oid_flags": {}, "backup": {}, "oids": {}}

    if not auth_info["login_ok"]:
        return {"auth": auth_info, "oid_flags": {}, "backup": {}, "oids": {}}

    try:
        flags = client.fetch_oid_flags()
    except (RouterError, httpx.HTTPError, OSError):
        flags = {}

    dev_info, _ = _safe_dm_get(client, "DEV2_DEV_INFO")

    backup_info, elevation_ok = _probe_backup_and_elevation(
        client,
        flags=flags,
        dev_info=dev_info,
        logged_in_as=logged_in_user,
        try_elevation=try_elevation,
    )
    auth_info["admin_elevation_ok"] = elevation_ok

    oids = _probe_oid_schemas(client, flags=flags)
    return {
        "auth": auth_info,
        "oid_flags": _filter_oid_flags(flags),
        "backup": backup_info,
        "oids": oids,
    }


def _feat(status: str, reason: str) -> dict[str, str]:
    return {"status": status, "reason": reason}


def evaluate_feasibility(report: dict[str, Any]) -> dict[str, Any]:
    """Derive per-feature compatibility verdicts and an overall suitability classification."""
    unauth = report.get("unauthenticated", {})
    auth_block = report.get("authenticated", {})
    auth = auth_block.get("auth", {})
    backup = auth_block.get("backup", {})
    oids = auth_block.get("oids", {})

    gdpr_ok = bool(unauth.get("gdpr_supported"))
    features: dict[str, dict[str, str]] = {}

    if gdpr_ok:
        features["gdpr_api"] = _feat("supported", "TP-Link /cgi/getGDPRParm responded cleanly.")
    elif not unauth.get("reachable"):
        features["gdpr_api"] = _feat("unsupported", "Router was unreachable during probe.")
    else:
        hints = unauth.get("vendor_hints") or []
        hint_note = f" (vendor hints: {', '.join(hints)})" if hints else ""
        features["gdpr_api"] = _feat(
            "unsupported",
            f"Endpoint /cgi/getGDPRParm is missing; router does not appear to use TP-Link GDPR{hint_note}.",
        )

    if not auth.get("attempted"):
        for key in (
            "auth_and_elevation",
            "backup_decrypt",
            "cwmp_toggle",
            "remote_access_toggles",
            "admin_password_rotation",
            "wifi_toggle",
            "bridge_mode",
            "management_ip_change",
        ):
            features[key] = _feat("untested", "Run probe with router credentials to test this feature.")
        overall = "partial_support" if gdpr_ok else "unsupported_platform"
        return {"overall": overall, "features": features}

    if not auth.get("login_ok"):
        features["auth_and_elevation"] = _feat("unsupported", auth.get("error") or "Login failed.")
        for key in (
            "backup_decrypt",
            "cwmp_toggle",
            "remote_access_toggles",
            "admin_password_rotation",
            "wifi_toggle",
            "bridge_mode",
            "management_ip_change",
        ):
            features[key] = _feat("untested", "Requires a valid login session to inspect.")
        overall = "partial_support" if gdpr_ok else "unsupported_platform"
        return {"overall": overall, "features": features}

    login_user = str(auth.get("login_user_used", ""))
    elev_ok = auth.get("admin_elevation_ok")
    if login_user.lower() == "admin":
        features["auth_and_elevation"] = _feat("supported", "Authenticated directly as 'admin'.")
    elif elev_ok is True:
        features["auth_and_elevation"] = _feat(
            "supported", f"Authenticated as '{login_user}' and elevated to 'admin' via backup."
        )
    else:
        features["auth_and_elevation"] = _feat(
            "partial",
            f"Logged in as '{login_user}', but admin elevation did not succeed.",
        )

    # Backup decrypt
    if backup.get("decrypt_ok"):
        features["backup_decrypt"] = _feat(
            "supported",
            f"Downloaded {backup.get('size_bytes', 0)} bytes and decrypted with DES-ECB + LZSS.",
        )
    elif backup.get("aes_encrypted_flag"):
        features["backup_decrypt"] = _feat(
            "unsupported",
            "Firmware uses INCLUDE_AES_ENCRYPT_CONFIGFILE (AES key not yet supported).",
        )
    elif backup.get("download_ok"):
        features["backup_decrypt"] = _feat(
            "unsupported",
            f"Backup downloaded, but decryption failed: {backup.get('decrypt_error', 'unknown error')}.",
        )
    else:
        features["backup_decrypt"] = _feat(
            "unsupported",
            f"Could not download backup binary: {backup.get('decrypt_error', 'HTTP failure')}.",
        )

    # CWMP toggle
    mgmt = oids.get("DEV2_MANAGEMENT_SERVER", {})
    if "error" in mgmt:
        features["cwmp_toggle"] = _feat("unsupported", f"DEV2_MANAGEMENT_SERVER unreadable: {mgmt['error']}")
    elif mgmt.get("has_enable_cwmp"):
        features["cwmp_toggle"] = _feat("supported", "DEV2_MANAGEMENT_SERVER.enableCWMP field present.")
    else:
        features["cwmp_toggle"] = _feat("partial", "DEV2_MANAGEMENT_SERVER readable, but enableCWMP key missing.")

    # Remote web / Telnet / SSH toggles
    http_cfg = oids.get("DEV2_HTTP_CFG", {})
    telnet_cfg = oids.get("DEV2_TELNET_CFG", {})
    ssh_cfg = oids.get("DEV2_SSH_CFG", {})
    http_ok = (
        "error" not in http_cfg
        and bool(http_cfg.get("has_http_remote"))
        and bool(http_cfg.get("has_https_remote"))
    )
    telnet_ok = (
        "error" not in telnet_cfg
        and bool(telnet_cfg.get("has_telnet_local"))
        and bool(telnet_cfg.get("has_telnet_remote"))
    )
    ssh_ok = (
        "error" not in ssh_cfg
        and bool(ssh_cfg.get("has_ssh_local"))
        and bool(ssh_cfg.get("has_ssh_remote"))
    )
    remote_ok_count = sum((http_ok, telnet_ok, ssh_ok))
    if remote_ok_count == 3:
        features["remote_access_toggles"] = _feat(
            "supported", "DEV2_HTTP_CFG, DEV2_TELNET_CFG, and DEV2_SSH_CFG schemas match."
        )
    elif remote_ok_count > 0:
        missing = [
            name
            for name, ok in (("HTTP/S", http_ok), ("Telnet", telnet_ok), ("SSH", ssh_ok))
            if not ok
        ]
        features["remote_access_toggles"] = _feat(
            "partial", f"Supported partially; missing or mismatched schema for: {', '.join(missing)}."
        )
    else:
        features["remote_access_toggles"] = _feat(
            "unsupported", "None of DEV2_HTTP_CFG, DEV2_TELNET_CFG, DEV2_SSH_CFG matched expected fields."
        )

    # Admin password rotation
    user_cfg = oids.get("DEV2_USER_CFG", {})
    has_admin_session = login_user.lower() == "admin" or elev_ok is True
    if has_admin_session and "error" not in user_cfg:
        features["admin_password_rotation"] = _feat(
            "supported", "Admin session active and DEV2_USER_CFG accessible."
        )
    elif has_admin_session:
        features["admin_password_rotation"] = _feat(
            "partial", "Admin session active, though DEV2_USER_CFG did not respond."
        )
    else:
        features["admin_password_rotation"] = _feat(
            "partial", "Requires elevated 'admin' session to rotate /cgi/auth admin password."
        )

    # Wi-Fi toggle
    wifi = oids.get("DEV2_ADT_WIFI_COMMON", {})
    radios = wifi.get("radios") or []
    if "error" not in wifi and radios and all(
        r.get("has_primary_enable") and r.get("has_stack") for r in radios
    ):
        features["wifi_toggle"] = _feat("supported", f"Found {len(radios)} controllable Wi-Fi radio(s).")
    elif "error" not in wifi and radios:
        features["wifi_toggle"] = _feat("partial", "Wi-Fi objects found without primaryEnable/stack.")
    else:
        features["wifi_toggle"] = _feat("unsupported", wifi.get("error") or "No Wi-Fi objects returned.")

    # Bridge Mode & port map
    wan = oids.get("DEV2_ADT_WAN", {})
    eth = oids.get("DEV2_ETH_INTF", {})
    wan_ok = "error" not in wan and int(wan.get("count", 0)) > 0 and {
        "accessMode",
        "connType",
        "vlanID",
    }.issubset(set(wan.get("keys") or []))
    eth_ok = "error" not in eth and int(eth.get("mapped_port_count", 0)) > 0
    if wan_ok and eth_ok:
        features["bridge_mode"] = _feat(
            "supported",
            f"WAN table ({wan.get('count', 0)} entries) and {eth.get('mapped_port_count', 0)} mapped Ethernet ports match.",
        )
    elif wan_ok or eth_ok:
        features["bridge_mode"] = _feat(
            "partial",
            "Only one of DEV2_ADT_WAN or INCLUDE_WPB_ETH_PORT_MAP/DEV2_ETH_INTF matched.",
        )
    else:
        features["bridge_mode"] = _feat(
            "unsupported", "WAN table or Ethernet port mapping unavailable."
        )

    # Management LAN IP change
    lan = oids.get("DEV2_ADT_LAN", {})
    dhcp = oids.get("DEV2_DHCPV4_SERVER_POOL", {})
    lan_ok = "error" not in lan and bool(lan.get("has_default_group"))
    dhcp_ok = "error" not in dhcp and int(dhcp.get("count", 0)) > 0
    if lan_ok and dhcp_ok:
        features["management_ip_change"] = _feat(
            "supported", "DEV2_ADT_LAN and DEV2_DHCPV4_SERVER_POOL both present."
        )
    elif lan_ok or dhcp_ok:
        features["management_ip_change"] = _feat(
            "partial", "Either DEV2_ADT_LAN or DEV2_DHCPV4_SERVER_POOL is missing."
        )
    else:
        features["management_ip_change"] = _feat(
            "unsupported", "Neither DEV2_ADT_LAN nor DEV2_DHCPV4_SERVER_POOL is readable."
        )

    dev_fields = oids.get("DEV2_DEV_INFO", {}).get("fields", {})
    model = str(dev_fields.get("modelName", ""))
    fw = str(dev_fields.get("softwareVersion", ""))
    is_verified = "xgb430v pro" in model.lower() and "build 250808" in fw.lower()
    statuses = {f["status"] for f in features.values()}
    if not gdpr_ok:
        overall = "unsupported_platform"
    elif statuses == {"supported"}:
        overall = "verified_exact" if is_verified else "likely_compatible"
    else:
        overall = "partial_support"

    return {"overall": overall, "features": features}


def run_compatibility_probe(
    host: str,
    *,
    username: str = "auto",
    password: str | None = None,
    timeout: float = 5.0,
    try_elevation: bool = True,
    client_factory: Callable[[str, float], Any] | None = None,
    http_client: Any = None,
) -> dict[str, Any]:
    """Run unauthenticated and (optional) authenticated read-only probes and build report dict."""
    if client_factory is not None and http_client is None:
        # Mock / custom client mode assumes GDPR-compatible transport
        unauth: dict[str, Any] = {
            "base_url_scheme": "http",
            "reachable": True,
            "root": {"status_code": 200, "title": "RouterReclaim Mock"},
            "gdpr_supported": True,
            "gdpr_nn_hex_len": 128,
            "get_busy_supported": True,
            "oid_flags_preauth": {"total_count": 0, "relevant": {}},
            "vendor_hints": ["tp-link", "gdpr"],
        }
    else:
        unauth = probe_unauthenticated(host, timeout=timeout, http_client=http_client)

    auth_block: dict[str, Any] = {
        "auth": {
            "attempted": False,
            "login_ok": False,
            "login_user_used": "",
            "admin_elevation_ok": None,
            "error": "",
        },
        "oid_flags": {"total_count": 0, "relevant": {}},
        "backup": {},
        "oids": {},
    }

    if password and unauth.get("gdpr_supported"):
        factory = client_factory or (lambda h, t: XGB430vClient(h, timeout=t))
        client = factory(host, timeout)
        try:
            auth_block = probe_authenticated(
                client,
                username=username,
                password=password,
                try_elevation=try_elevation,
            )
        finally:
            close_fn = getattr(client, "close", None)
            if callable(close_fn):
                with suppress(Exception):
                    close_fn()

    report: dict[str, Any] = {
        "schema_version": 1,
        "tool_version": __version__,
        "timestamp_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "redacted": True,
        "unauthenticated": unauth,
        "authenticated": auth_block,
    }
    report["feasibility"] = evaluate_feasibility(report)
    return report


def render_markdown_report(report: dict[str, Any]) -> str:
    """Format a privacy-safe compatibility probe report ready to paste into a GitHub issue."""
    feasibility = report.get("feasibility", {})
    overall = feasibility.get("overall", "unknown")
    features = feasibility.get("features", {})
    dev_fields = report.get("authenticated", {}).get("oids", {}).get("DEV2_DEV_INFO", {}).get(
        "fields", {}
    )
    root = report.get("unauthenticated", {}).get("root", {})

    model = dev_fields.get("modelName") or root.get("title") or "Unknown"
    hw = dev_fields.get("hardwareVersion", "—")
    fw = dev_fields.get("softwareVersion", "—")
    prod_id = dev_fields.get("X_TP_ProductID", "—")

    lines = [
        "# RouterReclaim Compatibility Report",
        "",
        (
            "> Read-only compatibility report — no router settings were modified and no passwords, "
            "serials, MACs, or personal identifiers are included."
        ),
        "",
        "## Summary",
        f"- **Overall verdict:** `{overall}`",
        f"- **Model / Title:** {model}",
        f"- **Hardware:** {hw}",
        f"- **Firmware:** {fw}",
        f"- **TP-Link Product ID:** {prod_id}",
        f"- **Tool version:** {report.get('tool_version', '?')}",
        f"- **Timestamp (UTC):** {report.get('timestamp_utc', '?')}",
        "",
        "## Feature Feasibility",
        "| Feature | Status | Details |",
        "|---|---|---|",
    ]
    for key, label in FEATURE_LABELS.items():
        entry = features.get(key, {"status": "untested", "reason": ""})
        reason = str(entry.get("reason", "")).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {label} | `{entry.get('status', 'untested')}` | {reason} |")

    lines.extend(
        [
            "",
            "<details>",
            "<summary>Raw JSON probe data</summary>",
            "",
            "```json",
            json.dumps(report, indent=2),
            "```",
            "",
            "</details>",
            "",
        ]
    )
    return "\n".join(lines)


def render_probe_summary(report: dict[str, Any], console: Console) -> None:
    """Display a concise Rich table of compatibility verdicts in the terminal."""
    feasibility = report.get("feasibility", {})
    overall = str(feasibility.get("overall", "unknown"))
    features = feasibility.get("features", {})
    dev_fields = report.get("authenticated", {}).get("oids", {}).get("DEV2_DEV_INFO", {}).get(
        "fields", {}
    )

    model = dev_fields.get("modelName") or "Unknown"
    fw = dev_fields.get("softwareVersion") or "—"
    console.print(f"\n[bold]Overall verdict:[/bold] {overall}")
    console.print(f"[dim]Model: {model} · Firmware: {fw}[/dim]\n")

    table = Table(show_header=True, header_style="bold")
    table.add_column("Feature")
    table.add_column("Status")
    table.add_column("Details")

    style_map = {
        "supported": "green",
        "partial": "yellow",
        "unsupported": "red",
        "untested": "dim",
    }
    for key, label in FEATURE_LABELS.items():
        entry = features.get(key, {"status": "untested", "reason": ""})
        status = str(entry.get("status", "untested"))
        color = style_map.get(status, "white")
        table.add_row(label, f"[{color}]{status}[/{color}]", str(entry.get("reason", "")))

    console.print(table)


def write_probe_report(report: dict[str, Any], path: Path, *, as_json: bool = False) -> None:
    """Write compatibility report as Markdown or JSON to `path`."""
    use_json = as_json or path.suffix.lower() == ".json"
    content = (
        json.dumps(report, indent=2) + "\n" if use_json else render_markdown_report(report)
    )
    path.write_text(content, encoding="utf-8")
