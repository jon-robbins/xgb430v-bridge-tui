"""HTTP GDPR / TR-181 data-model client for the TP-Link XGB430v Pro."""

from __future__ import annotations

import base64
import json
import logging
import re
import time
from contextlib import suppress
from typing import Any, Self

import httpx

from xgb430v_bridge.crypto import GdprEncryptor

logger = logging.getLogger(__name__)

_SECRET_KEY_TOKENS = ("pwd", "pass", "secret", "key", "token", "cookie", "auth")


def _redact_payload(data: dict[str, Any] | None) -> dict[str, Any]:
    """Return a shallow copy of payload data with credential-like fields masked."""
    if not data:
        return {}
    redacted: dict[str, Any] = {}
    for key, val in data.items():
        lowered = str(key).lower()
        if any(tok in lowered for tok in _SECRET_KEY_TOKENS):
            redacted[key] = "***"
        else:
            redacted[key] = val
    return redacted


class RouterError(RuntimeError):
    """Raised when the router rejects a request or returns an unexpected response."""


class AuthError(RouterError):
    """Raised when authentication fails or the router reports an invalid login."""


class SessionBusyError(AuthError):
    """Raised when another web session is active on the router."""


class LoginLockedError(AuthError):
    """Raised when the router temporarily locks logins due to failed attempts."""


_RE_VAR = re.compile(r'var\s+(\w+)\s*=\s*"([^"]*)"')
_RE_NUM_VAR = re.compile(r"var\s+(\w+)\s*=\s*(-?\d+)\s*;")
_RE_RET = re.compile(r"\$\.ret\s*=\s*(-?\d+)")
_RE_TOKEN = re.compile(r'var\s+token\s*=\s*"([^"]+)"')
_RE_INCLUDE = re.compile(r'(?:window\.)?(INCLUDE_[A-Z0-9_]+)\s*=\s*(?:"([^"]*)"|(\d+))')


def _stringify_values(data: dict[str, Any]) -> dict[str, Any]:
    """Mirror `dutPrefilter` in proxy.js: coerce numbers to strings and default stacks."""
    out: dict[str, Any] = {}
    for k, v in data.items():
        if isinstance(v, bool):
            out[k] = "1" if v else "0"
        elif isinstance(v, (int, float)):
            out[k] = str(v)
        else:
            out[k] = v
    if not out.get("stack"):
        out["stack"] = "0,0,0,0,0,0"
    if not out.get("pstack"):
        out["pstack"] = "0,0,0,0,0,0"
    return out


def discover_router_ip(
    candidates: tuple[str, ...] = ("192.168.1.1", "192.168.200.1"),
    *,
    timeout: float = 1.2,
) -> str | None:
    """Probe candidate IPs for TP-Link's `/cgi/getGDPRParm` endpoint and return the first match."""
    for ip in candidates:
        base = f"http://{ip}"
        logger.debug("Probing router discovery endpoint %s/cgi/getGDPRParm", base)
        try:
            with httpx.Client(
                base_url=base,
                timeout=timeout,
                follow_redirects=False,
                headers={"Referer": f"{base}/"},
            ) as probe:
                resp = probe.post("/cgi/getGDPRParm", content=b"")
                if resp.status_code == 200 and 'var nn="' in resp.text and 'var ee="' in resp.text:
                    logger.debug("Discovered TP-Link router at %s", ip)
                    return ip
        except (httpx.HTTPError, OSError) as exc:
            logger.debug("Probe %s failed: %s", ip, exc)
            continue
    logger.debug("Router discovery found no match in %s", candidates)
    return None


class XGB430vClient:
    """Pure-Python HTTP client speaking TP-Link XGB430v Pro's `/cgi_gdpr?9` protocol."""

    def __init__(
        self,
        host: str = "192.168.200.1",
        *,
        scheme: str = "http",
        timeout: float = 10.0,
    ) -> None:
        self.host = host.strip().rstrip("/")
        if self.host.startswith(("http://", "https://")):
            self.base_url = self.host
        else:
            self.base_url = f"{scheme}://{self.host}"
        self.timeout = timeout
        self._http = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            follow_redirects=False,
            headers={
                "Referer": f"{self.base_url}/",
                "User-Agent": "xgb430v-bridge-tui/0.1",
            },
        )
        self.encryptor = GdprEncryptor()
        self.token: str = ""
        self.username: str = ""
        self._logged_in: bool = False

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def close(self) -> None:
        try:
            if self._logged_in:
                with suppress(RouterError, httpx.HTTPError):
                    self.logout()
        finally:
            self._http.close()

    def _fetch_gdpr_params(self) -> dict[str, str]:
        resp = self._http.post("/cgi/getGDPRParm", content=b"")
        if resp.status_code != 200:
            raise RouterError(f"/cgi/getGDPRParm failed with HTTP {resp.status_code}")
        params: dict[str, str] = {}
        for k, v in _RE_VAR.findall(resp.text):
            params[k] = v
        for k, v in _RE_NUM_VAR.findall(resp.text):
            params[k] = v
        if "nn" not in params or "ee" not in params or "seq" not in params:
            raise RouterError("Missing nn/ee/seq in /cgi/getGDPRParm response")
        return params

    def _check_busy(self) -> tuple[bool, bool]:
        resp = self._http.post("/cgi/getBusy", content=b"")
        if resp.status_code != 200:
            return False, False
        vals = dict(_RE_NUM_VAR.findall(resp.text))
        return vals.get("isLogined") == "1", vals.get("isBusy") == "1"

    def login(self, username: str, password: str, *, force_takeover: bool = True) -> None:
        """Authenticate via `/cgi/getGDPRParm` -> `/cgi_gdpr?9` (`/cgi/login`) -> `GET /`."""
        logger.debug("Logging in to %s as user=%r (force_takeover=%s)", self.base_url, username, force_takeover)
        encryptor = GdprEncryptor()
        params = self._fetch_gdpr_params()
        encryptor.set_rsa_key(params["nn"], params["ee"])
        encryptor.set_seq(params["seq"])
        encryptor.set_hash(username, password)

        is_logined, is_busy = self._check_busy()
        if is_busy and not force_takeover:
            logger.debug("Login aborted for %s: router session busy", self.base_url)
            raise SessionBusyError("Another admin/user session is currently active on the router")
        _ = is_logined

        b64_user = base64.b64encode(username.encode("utf-8")).decode("ascii")
        b64_pass = base64.b64encode(password.encode("utf-8")).decode("ascii")
        payload = {
            "data": _stringify_values(
                {
                    "UserName": b64_user,
                    "Passwd": b64_pass,
                    "Action": "1",
                }
            ),
            "operation": "cgi",
            "oid": "/cgi/login",
        }
        plain = json.dumps(payload, separators=(",", ":")) + "\r\n"
        enc = encryptor.encrypt_request(plain, is_login=True)
        resp = self._http.post(
            "/cgi_gdpr?9",
            content=enc.to_wire().encode("ascii"),
            headers={"Content-Type": "text/plain"},
        )
        if resp.status_code != 200:
            logger.debug("Login HTTP error for %s: status=%s", self.base_url, resp.status_code)
            raise AuthError(f"Login HTTP error {resp.status_code}")

        decrypted = encryptor.aes_decrypt_raw(resp.text)
        ret_match = _RE_RET.search(decrypted)
        ret_code = int(ret_match.group(1)) if ret_match else -1
        if ret_code != 0:
            logger.debug("Login rejected by %s for user=%r: $.ret=%s", self.base_url, username, ret_code)
            if ret_code == 71233:
                raise AuthError("Incorrect username or password (error 71233)")
            if ret_code == 71234:
                raise LoginLockedError(
                    "Too many failed login attempts; router temporarily locked logins"
                )
            raise AuthError(f"Router rejected login ($.ret={ret_code})")

        # Fetch authenticated root page to obtain session TokenID
        root = self._http.get("/")
        if root.status_code != 200:
            raise AuthError(f"Failed to fetch authenticated root page (HTTP {root.status_code})")
        tok_match = _RE_TOKEN.search(root.text)
        if not tok_match:
            raise AuthError("Login succeeded but TokenID was not found in root HTML")
        self.encryptor = encryptor
        self.token = tok_match.group(1)
        self.username = username
        self._logged_in = True
        logger.debug("Authenticated to %s as user=%r", self.base_url, username)

    def logout(self) -> None:
        """Terminate the active router web session cleanly."""
        if not self._logged_in:
            return
        logger.debug("Logging out from %s (user=%r)", self.base_url, self.username)
        try:
            self.dm_cgi("/cgi/logout")
        finally:
            self._logged_in = False
            self.token = ""
            self._http.cookies.clear()

    def _dm_request(
        self,
        operation: str,
        oid: str,
        data: dict[str, Any] | None = None,
    ) -> Any:
        if not self._logged_in:
            raise RouterError("Not logged in")
        started = time.monotonic()
        envelope = {
            "data": _stringify_values(data or {}),
            "operation": operation,
            "oid": oid,
        }
        plain = json.dumps(envelope, separators=(",", ":")) + "\r\n"
        enc = self.encryptor.encrypt_request(plain, is_login=False)
        headers = {
            "Content-Type": "text/plain",
            "TokenID": self.token,
        }
        resp = self._http.post(
            "/cgi_gdpr?9",
            content=enc.to_wire().encode("ascii"),
            headers=headers,
        )
        elapsed_ms = (time.monotonic() - started) * 1000.0
        logger.debug(
            "DM %s %s payload=%s status=%s (%.1f ms)",
            operation,
            oid,
            _redact_payload(data),
            resp.status_code,
            elapsed_ms,
        )
        if resp.status_code != 200:
            raise RouterError(f"{operation} {oid} failed with HTTP {resp.status_code}")

        decrypted = self.encryptor.aes_decrypt_raw(resp.text)
        if operation == "cgi":
            ret_match = _RE_RET.search(decrypted)
            ret_code = int(ret_match.group(1)) if ret_match else 0
            if ret_code != 0:
                raise RouterError(f"CGI {oid} returned error {ret_code}")
            return decrypted

        try:
            parsed = json.loads(decrypted, strict=False)
        except json.JSONDecodeError as exc:
            raise RouterError(f"Non-JSON response for {operation} {oid}") from exc

        if not parsed.get("success", False):
            err = parsed.get("errorcode", "unknown")
            raise RouterError(f"DM {operation} {oid} failed (errorcode={err})")
        return parsed.get("data")

    def dm_get(self, oid: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        result = self._dm_request("go", oid, data or {})
        return result if isinstance(result, dict) else {}

    def dm_get_list(self, oid: str, data: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        result = self._dm_request("gl", oid, data or {})
        return result if isinstance(result, list) else []

    def dm_set(self, oid: str, data: dict[str, Any]) -> Any:
        return self._dm_request("so", oid, data)

    def dm_add(self, oid: str, data: dict[str, Any]) -> Any:
        return self._dm_request("ao", oid, data)

    def dm_del(self, oid: str, stack: str) -> Any:
        return self._dm_request("do", oid, {"stack": stack})

    def dm_cgi(self, path: str, data: dict[str, Any] | None = None) -> str:
        return str(self._dm_request("cgi", path, data or {}))

    def fetch_oid_flags(self) -> dict[str, str]:
        """Read compile-time INCLUDE_* flags from /js/oid_str.js."""
        resp = self._http.get("/js/oid_str.js")
        logger.debug("GET /js/oid_str.js status=%s size=%s", resp.status_code, len(resp.content))
        if resp.status_code != 200:
            return {}
        flags: dict[str, str] = {}
        for name, str_val, num_val in _RE_INCLUDE.findall(resp.text):
            flags[name] = str_val if str_val != "" else num_val
        return flags

    def download_raw(self, path: str) -> bytes:
        """Download a binary file (such as `_backupcfg.bin`) with the active session cookie."""
        if not self._logged_in:
            raise RouterError("Not logged in")
        resp = self._http.get(path)
        logger.debug("GET %s status=%s bytes=%s", path, resp.status_code, len(resp.content))
        if resp.status_code != 200:
            raise RouterError(f"GET {path} failed with HTTP {resp.status_code}")
        return resp.content
