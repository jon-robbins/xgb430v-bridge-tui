"""Read-only, privacy-safe router compatibility probe and feasibility report generator."""

from __future__ import annotations

import hashlib
import io
import ipaddress
import json
import logging
import math
import os
import re
import zipfile
from collections import Counter
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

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
    "X_TP_DevModelVersion",
    "X_TP_BuildDate",
    "X_TP_BuildTime",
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

MAX_WEB_ASSETS = 40
MAX_WEB_BYTES = 4 * 1024 * 1024

_KNOWN_WEB_ASSET_PATHS: tuple[str, ...] = (
    "/js/oid_str.js",
    "/js/proxy.js",
    "/js/gdprProxy.js",
    "/js/tpEncrypt.js",
    "/js/encrypt.js",
    "/js/su.js",
    "/js/lib.js",
    "/js/common.js",
    "/main/wan.htm",
    "/main/div.htm",
    "/main/vlanCfg.htm",
    "/main/cwmp.htm",
    "/main/sysManage.htm",
    "/main/manageControl.htm",
    "/main/lan.htm",
    "/main/ethWan.htm",
    "/main/pon.htm",
)

_RE_IPV6_CANDIDATE = re.compile(
    r"(?<![A-Za-z0-9:])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?:%[A-Za-z0-9_.-]+)?(?![A-Za-z0-9:])"
)
_RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_RE_USER_TOKEN = re.compile(
    r"\b(?:user|username)\s*=\s*(?:'[^']*'|\"[^\"]*\"|[^\s,;\)]+)",
    re.IGNORECASE,
)
_RE_XML_VAL_ATTR = re.compile(r'(\bval=)(?:"([^"]*)"|\'([^\']*)\'|([^\s<>]*))', re.IGNORECASE)
_RE_XML_INT = re.compile(r"^-?\d{1,5}$")
_RE_XML_PORT_TOKEN = re.compile(
    r"^(?:ETH__\d+|LAN\d+|WAN(?:/LAN\d+)?|LAN\d+(?:_LAN\d+|_WAN(?:/LAN\d+)?)*)$"
)
_SAFE_XML_ENUM_VALUES = frozenset(
    {
        "pppoe",
        "bridge",
        "ipoe",
        "dhcp",
        "static",
        "pon",
        "gpon",
        "xgspon",
        "epon",
        "ethernet",
        "dsl",
        "up",
        "down",
        "auto",
        "full",
        "half",
        "internet",
        "voip",
        "tr069",
        "iptv",
        "others",
        "default",
        "2.4ghz",
        "5ghz",
        "6ghz",
        "true",
        "false",
        "yes",
        "no",
        "on",
        "off",
        "enabled",
        "disabled",
        "normal",
        "none",
        "manual",
        "open",
        "shared",
        "wpa2",
        "wpa3",
        "aes",
        "tkip",
    }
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


def _redact_ipv6_match(match: re.Match[str]) -> str:
    raw = match.group(0)
    addr = raw.split("%", 1)[0]
    try:
        ipaddress.IPv6Address(addr)
    except ValueError:
        return raw
    return "[IPV6]"


def _redact_text(text: str) -> str:
    """Scrub IPs, IPv6, MACs, emails, and username tokens from diagnostic strings."""
    cleaned = _RE_MAC.sub("[MAC]", text)
    cleaned = _RE_IPV4.sub("[IP]", cleaned)
    cleaned = _RE_IPV6_CANDIDATE.sub(_redact_ipv6_match, cleaned)
    cleaned = _RE_EMAIL.sub("[EMAIL]", cleaned)
    cleaned = _RE_USER_TOKEN.sub("user=[REDACTED]", cleaned)
    return cleaned


def _is_safe_xml_val(val: str) -> bool:
    stripped = val.strip()
    if not stripped:
        return True
    if _RE_XML_INT.fullmatch(stripped):
        return True
    if _RE_XML_PORT_TOKEN.fullmatch(stripped):
        return True
    return stripped.lower() in _SAFE_XML_ENUM_VALUES


def _redact_xml_val_match(match: re.Match[str]) -> str:
    prefix = match.group(1)
    val = match.group(2) if match.group(2) is not None else (
        match.group(3) if match.group(3) is not None else (match.group(4) or "")
    )
    if _is_safe_xml_val(val):
        return f'{prefix}"{val.strip()}"'
    return f'{prefix}"[REDACTED]"'


def redact_backup_xml(xml_text: str) -> str:
    """Allowlist-sanitize backup XML, replacing non-structural values with [REDACTED]."""
    redacted = _RE_XML_VAL_ATTR.sub(_redact_xml_val_match, xml_text)
    redacted = _redact_text(redacted)
    return redacted


def _compute_backup_meta(raw: bytes, filename: str, *, decrypt_ok: bool) -> dict[str, Any]:
    """Compute structural metadata for a router config backup without exposing contents."""

    size = len(raw)
    entropy = 0.0
    if size > 0:
        counts = Counter(raw)
        entropy = round(
            -sum((c / size) * math.log2(c / size) for c in counts.values()),
            3,
        )
    return {
        "filename": filename,
        "size_bytes": size,
        "sha256_prefix": hashlib.sha256(raw).hexdigest()[:12],
        "shannon_entropy": entropy,
        "header_hex_32": raw[:32].hex(),
        "decrypt_ok": decrypt_ok,
    }


def _safe_web_relpath(url_path: str) -> str | None:
    """Normalise an HTTP asset path into a traversal-free ZIP relative path."""
    path = urlsplit(url_path.strip()).path
    if not path or path == "/":
        return "index.html"
    parts = [p for p in path.lstrip("/").split("/") if p and p != "."]
    if not parts or any(p == ".." for p in parts):
        return None
    return "/".join(parts)


def _store_web_asset(
    assets: dict[str, bytes],
    url_path: str,
    content: bytes,
    total_bytes: list[int],
) -> None:
    """Add a downloaded HTML/JS asset respecting total file-count and byte caps."""
    if len(assets) >= MAX_WEB_ASSETS or not content:
        return
    rel = _safe_web_relpath(url_path)
    if not rel or rel in assets:
        return
    if total_bytes[0] + len(content) > MAX_WEB_BYTES:
        return
    assets[rel] = content
    total_bytes[0] += len(content)


class _ProbeLogCollector(logging.Handler):
    """Capture redacted `xgb430v_bridge` debug/info records for the diagnostic ZIP."""

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.lines: list[str] = []
        self.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            formatted = self.format(record)
        except Exception:  # noqa: BLE001
            return
        self.lines.append(_redact_text(formatted))


@dataclass
class ProbeBundle:
    """Complete read-only diagnostic bundle generated by `run_compatibility_probe_bundle`."""

    report: dict[str, Any]
    markdown: str
    logs: list[str] = field(default_factory=list)
    web_assets: dict[str, bytes] = field(default_factory=dict)
    backup_meta: dict[str, Any] = field(default_factory=dict)
    backup_redacted_xml: str = ""
    raw_backup_bytes: bytes | None = None
    raw_backup_filename: str = ""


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
        raw = src.strip()
        parsed = urlsplit(raw)
        if not raw or parsed.netloc or parsed.scheme:
            continue
        resolved = urljoin("http://router/", raw)
        path = urlsplit(resolved).path.strip()
        if path and not path.startswith("/"):
            path = f"/{path}"
        if path and path not in names:
            names.append(path)
        if len(names) >= 25:
            break
    return names


def _detect_vendor_hints(blobs: list[str]) -> list[str]:
    joined = "\n".join(blobs).lower()
    return [kw for kw in _VENDOR_KEYWORDS if kw in joined]


def _inspect_http_root_and_gdpr(
    http: Any,
    base_url: str,
    collected_assets: dict[str, bytes] | None = None,
) -> dict[str, Any]:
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
    total_bytes = [sum(len(v) for v in collected_assets.values())] if collected_assets is not None else [0]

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

    if collected_assets is not None and resp.status_code == 200 and body:
        _store_web_asset(collected_assets, "/", body.encode("utf-8", errors="replace"), total_bytes)
        for src in scripts:
            if len(collected_assets) >= MAX_WEB_ASSETS or total_bytes[0] >= MAX_WEB_BYTES:
                break
            req_path = src if src.startswith("/") else f"/{src}"
            with suppress(httpx.HTTPError, OSError):
                js_resp = http.get(req_path)
                if js_resp.status_code == 200:
                    raw_js = (
                        js_resp.content
                        if hasattr(js_resp, "content") and isinstance(js_resp.content, (bytes, bytearray))
                        else str(getattr(js_resp, "text", "")).encode("utf-8", errors="replace")
                    )
                    _store_web_asset(collected_assets, req_path, bytes(raw_js), total_bytes)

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
            if collected_assets is not None:
                raw_oid = (
                    oid_resp.content
                    if hasattr(oid_resp, "content") and isinstance(oid_resp.content, (bytes, bytearray))
                    else str(getattr(oid_resp, "text", "")).encode("utf-8", errors="replace")
                )
                _store_web_asset(collected_assets, "/js/oid_str.js", bytes(raw_oid), total_bytes)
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
    collected_assets: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    """Fingerprint router HTTP root and TP-Link GDPR endpoints without logging in."""
    if http_client is not None:
        base_url = _normalize_base_url(host)
        try:
            return _inspect_http_root_and_gdpr(
                http_client, base_url, collected_assets=collected_assets
            )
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
                return _inspect_http_root_and_gdpr(
                    client, base_url, collected_assets=collected_assets
                )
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


def _safe_dm_get(
    client: Any, oid: str, data: dict[str, Any] | None = None
) -> tuple[dict[str, Any] | None, str]:
    try:
        res = client.dm_get(oid, data) if data is not None else client.dm_get(oid)
        return (res if isinstance(res, dict) else {}), ""
    except TypeError as exc:
        if data is not None:
            try:
                res = client.dm_get(oid)
                return (res if isinstance(res, dict) else {}), ""
            except (
                RouterError,
                RuntimeError,
                httpx.HTTPError,
                OSError,
                KeyError,
                ValueError,
                TypeError,
            ) as inner_exc:
                return None, _redact_text(str(inner_exc))
        return None, _redact_text(str(exc))
    except (
        RouterError,
        RuntimeError,
        httpx.HTTPError,
        OSError,
        KeyError,
        ValueError,
    ) as exc:
        return None, _redact_text(str(exc))


def _safe_dm_get_list(client: Any, oid: str) -> tuple[list[dict[str, Any]] | None, str]:
    try:
        res = client.dm_get_list(oid)
        return (res if isinstance(res, list) else []), ""
    except (RouterError, RuntimeError, httpx.HTTPError, OSError, KeyError, ValueError, TypeError) as exc:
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
    artifacts_out: dict[str, Any] | None = None,
    user_password: str = "",
    sys_cfg: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], bool | None, str]:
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
    elevation_error = ""

    url_path = build_backup_url(dev_info or {}, sys_cfg=sys_cfg, oid_flags=flags)
    raw_filename = Path(urlsplit(url_path).path).name or "_backupcfg.bin"
    raw_bytes: bytes | None = None
    redacted_xml = ""

    try:
        raw = client.download_raw(url_path)
        raw_bytes = raw
        backup_info["download_ok"] = True
        backup_info["size_bytes"] = len(raw)
        xml_text = decrypt_backup(raw)
        redacted_xml = redact_backup_xml(xml_text)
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

    if artifacts_out is not None and raw_bytes is not None:
        artifacts_out["raw_backup_bytes"] = raw_bytes
        artifacts_out["raw_backup_filename"] = raw_filename
        artifacts_out["backup_meta"] = _compute_backup_meta(
            raw_bytes, raw_filename, decrypt_ok=bool(backup_info["decrypt_ok"])
        )
        artifacts_out["backup_redacted_xml"] = redacted_xml

    if logged_in_as.lower() != "admin" and try_elevation and admin_pwd:
        logout_fn = getattr(client, "logout", None)
        if callable(logout_fn):
            with suppress(RouterError, httpx.HTTPError, OSError):
                logout_fn()
        try:
            client.login("admin", admin_pwd)
            admin_elevation_ok = True
        except (
            LoginLockedError,
            SessionBusyError,
            AuthError,
            RouterError,
            RuntimeError,
            httpx.HTTPError,
            OSError,
        ) as exc:
            admin_elevation_ok = False
            elevation_error = _redact_text(str(exc))
            if not isinstance(exc, LoginLockedError) and user_password:
                with suppress(
                    LoginLockedError,
                    SessionBusyError,
                    AuthError,
                    RouterError,
                    RuntimeError,
                    httpx.HTTPError,
                    OSError,
                ):
                    client.login(logged_in_as, user_password)

    return backup_info, admin_elevation_ok, elevation_error


def _collect_authenticated_web_assets(
    client: Any,
    extra_paths: list[str],
    existing: dict[str, bytes],
    raw_backup_bytes: bytes | None = None,
) -> None:
    """Download read-only diagnostic JS/HTML assets from an authenticated router session."""
    total_bytes = [sum(len(v) for v in existing.values())]
    ordered_paths: list[str] = []
    for raw_path in (*_KNOWN_WEB_ASSET_PATHS, *extra_paths):
        norm = raw_path if raw_path.startswith("/") else f"/{raw_path}"
        if norm not in ordered_paths:
            ordered_paths.append(norm)

    for path in ordered_paths:
        if len(existing) >= MAX_WEB_ASSETS or total_bytes[0] >= MAX_WEB_BYTES:
            break
        if path.endswith("_backupcfg.bin"):
            continue
        rel = _safe_web_relpath(path)
        if not rel or rel in existing:
            continue
        with suppress(Exception):
            content = client.download_raw(path)
            if isinstance(content, (bytes, bytearray)):
                blob = bytes(content)
                if raw_backup_bytes is not None and blob == raw_backup_bytes:
                    continue
                _store_web_asset(existing, path, blob, total_bytes)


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

    sys_cfg, err = _safe_dm_get(client, "DEV2_SYS_CFG")
    oids["DEV2_SYS_CFG"] = (
        {"error": err}
        if sys_cfg is None
        else {
            "keys": sorted(str(k) for k in sys_cfg),
            "fields": (
                {"signStatus": str(sys_cfg["signStatus"])}
                if sys_cfg.get("signStatus") not in (None, "")
                else {}
            ),
        }
    )

    gpon, err = _safe_dm_get(client, "DEV2_GPON_AUTH", {"stack": "1,0,0,0,0,0"})
    if gpon is None:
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
    artifacts_out: dict[str, Any] | None = None,
    extra_web_paths: list[str] | None = None,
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
            auth_info["login_user_used"] = (
                cand.lower() if cand.lower() in {"user", "admin"} else "custom"
            )
            break
        except (LoginLockedError, SessionBusyError) as exc:
            auth_info["error"] = _redact_text(str(exc))
            return {"auth": auth_info, "oid_flags": {}, "backup": {}, "oids": {}}
        except AuthError as exc:
            auth_info["error"] = _redact_text(str(exc))
            continue
        except (RouterError, RuntimeError, httpx.HTTPError, OSError) as exc:
            auth_info["error"] = _redact_text(str(exc))
            return {"auth": auth_info, "oid_flags": {}, "backup": {}, "oids": {}}

    if not auth_info["login_ok"]:
        return {"auth": auth_info, "oid_flags": {}, "backup": {}, "oids": {}}

    try:
        flags = client.fetch_oid_flags()
    except (RouterError, httpx.HTTPError, OSError):
        flags = {}

    dev_info, _ = _safe_dm_get(client, "DEV2_DEV_INFO")
    sys_cfg, _ = _safe_dm_get(client, "DEV2_SYS_CFG")

    backup_info, elevation_ok, elevation_error = _probe_backup_and_elevation(
        client,
        flags=flags,
        dev_info=dev_info,
        logged_in_as=logged_in_user,
        try_elevation=try_elevation,
        artifacts_out=artifacts_out,
        user_password=password,
        sys_cfg=sys_cfg,
    )
    auth_info["admin_elevation_ok"] = elevation_ok
    if elevation_error:
        auth_info["elevation_error"] = elevation_error

    if artifacts_out is not None:
        web_assets = artifacts_out.setdefault("web_assets", {})
        _collect_authenticated_web_assets(
            client,
            extra_web_paths or [],
            web_assets,
            raw_backup_bytes=artifacts_out.get("raw_backup_bytes"),
        )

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
        overall = "needs_auth" if gdpr_ok else "unsupported_platform"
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
        overall = "auth_failed" if gdpr_ok else "unsupported_platform"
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


def run_compatibility_probe_bundle(
    host: str,
    *,
    username: str = "auto",
    password: str | None = None,
    timeout: float = 5.0,
    try_elevation: bool = True,
    client_factory: Callable[[str, float], Any] | None = None,
    http_client: Any = None,
) -> ProbeBundle:
    """Run read-only compatibility probes and collect web assets, logs, and backup data."""
    pkg_logger = logging.getLogger("xgb430v_bridge")
    prev_level = pkg_logger.level
    collector = _ProbeLogCollector()
    if prev_level == logging.NOTSET or prev_level > logging.DEBUG:
        pkg_logger.setLevel(logging.DEBUG)
    pkg_logger.addHandler(collector)

    web_assets: dict[str, bytes] = {}
    artifacts: dict[str, Any] = {
        "web_assets": web_assets,
        "backup_meta": {},
        "backup_redacted_xml": "",
        "raw_backup_bytes": None,
        "raw_backup_filename": "",
    }

    try:
        pkg_logger.debug(
            "Starting compatibility probe (mode=%s auth=%s)",
            "mock" if client_factory is not None and http_client is None else "live",
            bool(password),
        )
        if client_factory is not None and http_client is None:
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
            unauth = probe_unauthenticated(
                host,
                timeout=timeout,
                http_client=http_client,
                collected_assets=web_assets,
            )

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
                discovered_scripts = list((unauth.get("root") or {}).get("scripts") or [])
                auth_block = probe_authenticated(
                    client,
                    username=username,
                    password=password,
                    try_elevation=try_elevation,
                    artifacts_out=artifacts,
                    extra_web_paths=discovered_scripts,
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
        pkg_logger.debug(
            "Probe finished (overall=%s web_assets=%s backup_captured=%s)",
            report["feasibility"]["overall"],
            len(web_assets),
            artifacts["raw_backup_bytes"] is not None,
        )
    finally:
        pkg_logger.removeHandler(collector)
        pkg_logger.setLevel(prev_level)

    logs = list(collector.lines)
    report["bundle_summary"] = {
        "web_asset_count": len(web_assets),
        "web_asset_paths": sorted(web_assets),
        "log_line_count": len(logs),
        "backup_captured": artifacts["raw_backup_bytes"] is not None,
        "backup_redacted_xml_ready": bool(artifacts["backup_redacted_xml"]),
    }

    return ProbeBundle(
        report=report,
        markdown=render_markdown_report(report),
        logs=logs,
        web_assets=web_assets,
        backup_meta=artifacts["backup_meta"],
        backup_redacted_xml=artifacts["backup_redacted_xml"],
        raw_backup_bytes=artifacts["raw_backup_bytes"],
        raw_backup_filename=artifacts["raw_backup_filename"],
    )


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
    return run_compatibility_probe_bundle(
        host,
        username=username,
        password=password,
        timeout=timeout,
        try_elevation=try_elevation,
        client_factory=client_factory,
        http_client=http_client,
    ).report


def render_markdown_report(report: dict[str, Any]) -> str:
    """Format a privacy-safe compatibility probe report ready to paste into a GitHub issue."""
    feasibility = report.get("feasibility", {})
    overall = feasibility.get("overall", "unknown")
    features = feasibility.get("features", {})
    auth = report.get("authenticated", {}).get("auth", {})
    dev_fields = report.get("authenticated", {}).get("oids", {}).get("DEV2_DEV_INFO", {}).get(
        "fields", {}
    )
    root = report.get("unauthenticated", {}).get("root", {})

    fallback_model = "Unknown" if auth.get("login_ok") else "Login required"
    model = dev_fields.get("modelName") or root.get("title") or fallback_model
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
    auth = report.get("authenticated", {}).get("auth", {})
    dev_fields = report.get("authenticated", {}).get("oids", {}).get("DEV2_DEV_INFO", {}).get(
        "fields", {}
    )

    fallback_model = "Unknown" if auth.get("login_ok") else "Login required"
    model = dev_fields.get("modelName") or fallback_model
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


def build_probe_zip_bytes(
    bundle: ProbeBundle,
    *,
    include_raw_backup: bool = False,
) -> tuple[bytes, list[str], bool]:
    """Build a probe ZIP archive in memory and return `(zip_bytes, members, included_raw)`."""
    written: list[str] = []
    included_raw = bool(include_raw_backup and bundle.raw_backup_bytes)
    buf = io.BytesIO()

    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("report.md", bundle.markdown)
        written.append("report.md")

        zf.writestr("report.json", json.dumps(bundle.report, indent=2) + "\n")
        written.append("report.json")

        log_text = "\n".join(bundle.logs) + ("\n" if bundle.logs else "")
        zf.writestr("probe.log", log_text)
        written.append("probe.log")

        if bundle.backup_meta:
            zf.writestr("backup_meta.json", json.dumps(bundle.backup_meta, indent=2) + "\n")
            written.append("backup_meta.json")

        if bundle.backup_redacted_xml:
            zf.writestr("backup_redacted.xml", bundle.backup_redacted_xml)
            written.append("backup_redacted.xml")

        for rel in sorted(bundle.web_assets):
            member = f"web_assets/{rel}"
            zf.writestr(member, bundle.web_assets[rel])
            written.append(member)

        if included_raw and bundle.raw_backup_bytes is not None:
            raw_name = Path(bundle.raw_backup_filename or "_backupcfg.bin").name
            raw_member = f"raw/{raw_name}"
            zf.writestr(raw_member, bundle.raw_backup_bytes)
            written.append(raw_member)

    return buf.getvalue(), written, included_raw


def write_probe_zip(
    bundle: ProbeBundle,
    path: Path,
    *,
    include_raw_backup: bool = False,
) -> dict[str, Any]:
    """Package reports, logs, web assets, and backup artifacts into a ZIP archive."""
    zip_bytes, written, included_raw = build_probe_zip_bytes(
        bundle, include_raw_backup=include_raw_backup
    )
    path.write_bytes(zip_bytes)

    if included_raw and os.name == "posix":
        os.chmod(path, 0o600)

    return {
        "path": str(path),
        "files": written,
        "included_raw_backup": included_raw,
    }


def upload_probe_bundle(
    bundle: ProbeBundle,
    upload_url: str,
    *,
    timeout: float = 15.0,
    http_client: Any = None,
) -> dict[str, Any]:
    """Upload a strictly redacted probe ZIP bundle (never includes raw `_backupcfg.bin`)."""
    zip_bytes, written, included_raw = build_probe_zip_bytes(
        bundle, include_raw_backup=False
    )
    if included_raw or any(
        name.startswith("raw/") or name.endswith("_backupcfg.bin") for name in written
    ):
        raise RuntimeError("Refusing to upload raw router backup")

    headers = {
        "Content-Type": "application/zip",
        "X-Probe-Client": "routerreclaim-probe",
        "User-Agent": f"RouterReclaim-Probe/{__version__}",
    }

    try:
        if http_client is not None:
            resp = http_client.post(upload_url, content=zip_bytes, headers=headers)
        else:
            with httpx.Client(timeout=timeout, follow_redirects=False) as client:
                resp = client.post(upload_url, content=zip_bytes, headers=headers)
    except (httpx.HTTPError, OSError) as exc:
        raise RuntimeError(_redact_text(f"Upload failed: {exc}")) from exc

    if not (200 <= resp.status_code < 300):
        raise RuntimeError(_redact_text(f"Upload failed (HTTP {resp.status_code})"))

    try:
        data = resp.json()
    except ValueError as exc:
        raise RuntimeError("Upload server returned an invalid response") from exc

    if not isinstance(data, dict) or not str(data.get("report_id", "")).strip():
        raise RuntimeError("Upload server response is missing report_id")

    return {"ok": True, "report_id": str(data["report_id"]).strip()}
