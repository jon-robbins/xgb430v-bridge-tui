"""In-memory simulated TP-Link XGB430v Pro client for local GUI debugging."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from Crypto.Cipher import DES

from xgb430v_bridge.backup import BACKUP_KEY
from xgb430v_bridge.client import AuthError, RouterError, _redact_payload

logger = logging.getLogger(__name__)

MOCK_STATES: tuple[str, ...] = ("exposed", "reclaimed", "bridged")

_MOCK_BACKUP_XML = (
    '<?xml version="1.0"?>'
    "<DslCpeConfig>"
    "<Users>"
    "<User instance=1>"
    '<Username val="admin" /><Password val="mock-admin-9" />'
    "</User>"
    "<User instance=2>"
    '<Username val="user" /><Password val="mock-sticker-1" />'
    "</User>"
    "</Users>"
    '<WANPPPConnection><Username val="demo001@digi" /><Password val="mock-pppoe-7" /></WANPPPConnection>'
    '<X_TP_GponAuth><SN val="TPLG00000000" /><Password val="mock-gpon-1" /></X_TP_GponAuth>'
    '<Line><SIP><AuthUsername val="+34910000000" /><AuthPassword val="mock-sip-1" /></SIP></Line>'
    "</DslCpeConfig>"
)


def build_mock_backup_bytes(xml_text: str = _MOCK_BACKUP_XML) -> bytes:
    """Encrypt backup XML with TP-Link's DES-ECB + MD5 header format."""
    payload = xml_text.encode("utf-8")
    raw = hashlib.md5(payload).digest() + payload
    pad_len = (8 - (len(raw) % 8)) % 8
    return DES.new(BACKUP_KEY, DES.MODE_ECB).encrypt(raw + b"\x00" * pad_len)


@dataclass
class _MockRouterState:
    cwmp_enabled: str = "1"
    http_remote: str = "0"
    https_remote: str = "1"
    telnet_local: str = "1"
    telnet_remote: str = "0"
    ssh_local: str = "0"
    ssh_remote: str = "0"
    wifi_24: str = "1"
    wifi_5: str = "1"
    admin_default_pwd: str = "1"
    bridged: bool = False
    bridge_eth: str = "ETH__4"
    lan_ip: str = "192.168.1.1"
    model_name: str = "XGB430v Pro"
    hardware_version: str = "XGB430v Pro v1.0"
    software_version: str = "0.2.0 3.2.1 v60c3.0 Build 250808 Rel.43281n"
    backup_bytes: bytes = field(default_factory=build_mock_backup_bytes)

    @classmethod
    def from_preset(cls, preset: str) -> _MockRouterState:
        if preset == "exposed":
            return cls()
        if preset == "reclaimed":
            return cls(
                cwmp_enabled="0",
                http_remote="0",
                https_remote="0",
                telnet_local="0",
                telnet_remote="0",
                ssh_local="0",
                ssh_remote="0",
                admin_default_pwd="0",
            )
        if preset == "bridged":
            return cls(
                cwmp_enabled="0",
                http_remote="0",
                https_remote="0",
                telnet_local="0",
                telnet_remote="0",
                ssh_local="0",
                ssh_remote="0",
                wifi_24="0",
                wifi_5="0",
                admin_default_pwd="0",
                bridged=True,
                lan_ip="192.168.200.1",
            )
        raise ValueError(f"Unknown mock state {preset!r}; expected one of {MOCK_STATES}")


_MOCK_WEB_ASSETS: dict[str, bytes] = {
    "/js/oid_str.js": (
        b'var INCLUDE_WPB_ETH_PORT_MAP = "LAN1_LAN2_LAN3_LAN4_WAN/LAN5";\n'
        b"var INCLUDE_AES_ENCRYPT_CONFIGFILE = 0;\n"
        b"var INCLUDE_USER_RESTRICTION = 1;\n"
        b"var INCLUDE_SSH_ACCESS = 1;\n"
    ),
    "/js/proxy.js": b"// Mock TP-Link proxy.js stub (DEV2_ADT_WAN / DEV2_MANAGEMENT_SERVER)\n",
    "/main/wan.htm": b"<html><body><!-- Mock wan.htm --></body></html>\n",
    "/main/div.htm": b"<html><body><!-- Mock div.htm (GPON Bridge) --></body></html>\n",
}


class MockRouterClient:
    """In-memory XGB430vClient drop-in implementing the GDPR/TR-181 surface for debugging."""

    def __init__(
        self,
        host: str = "192.168.1.1",
        *,
        timeout: float = 10.0,
        state: _MockRouterState | None = None,
    ) -> None:
        self.host = host
        self.timeout = timeout
        self._state = state or _MockRouterState()
        self.username = ""

    def login(self, username: str, password: str, *, force_takeover: bool = True) -> None:
        _ = force_takeover
        if not password:
            raise AuthError("Empty password rejected by mock router")
        self.username = username
        logger.debug("Mock login on %s as user=%r", self.host, username)

    def logout(self) -> None:
        logger.debug("Mock logout on %s (user=%r)", self.host, self.username)

    def close(self) -> None:
        logger.debug("Mock client closed for %s", self.host)

    def fetch_oid_flags(self) -> dict[str, str]:
        return {"INCLUDE_WPB_ETH_PORT_MAP": "LAN1_LAN2_LAN3_LAN4_WAN/LAN5"}

    def download_raw(self, path: str) -> bytes:
        if path in _MOCK_WEB_ASSETS:
            data = _MOCK_WEB_ASSETS[path]
            logger.debug("Mock download_raw asset %s (%s bytes)", path, len(data))
            return data
        if path.endswith("_backupcfg.bin"):
            logger.debug("Mock download_raw %s (%s bytes)", path, len(self._state.backup_bytes))
            return self._state.backup_bytes
        raise RouterError(f"Mock HTTP 404 for {path}")

    def dm_get(self, oid: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        _ = data
        s = self._state
        logger.debug("Mock go %s", oid)
        if oid == "DEV2_DEV_INFO":
            return {
                "modelName": s.model_name,
                "hardwareVersion": s.hardware_version,
                "softwareVersion": s.software_version,
            }
        if oid == "DEV2_MANAGEMENT_SERVER":
            return {"enableCWMP": s.cwmp_enabled, "URL": "https://acs.digi.es"}
        if oid == "DEV2_HTTP_CFG":
            return {
                "httpRemoteEnabled": s.http_remote,
                "httpsRemoteEnabled": s.https_remote,
            }
        if oid == "DEV2_TELNET_CFG":
            return {
                "telnetLocalEnabled": s.telnet_local,
                "telnetRemoteEnabled": s.telnet_remote,
            }
        if oid == "DEV2_SSH_CFG":
            return {"localEnabled": s.ssh_local, "remoteEnabled": s.ssh_remote}
        if oid == "DEV2_USER_CFG":
            return {"adminDefaultPwdSign": s.admin_default_pwd}
        if oid == "DEV2_GPON_AUTH":
            return {"gponSn": "TPLG00000000", "oltMode": "GPON"}
        return {}

    def dm_get_list(self, oid: str, data: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        _ = data
        s = self._state
        logger.debug("Mock gl %s", oid)
        if oid == "DEV2_ADT_LAN":
            return [
                {
                    "stack": "1,0,0,0,0,0",
                    "groupName": "Default",
                    "IPAddress": s.lan_ip,
                    "IPSubnetMask": "255.255.255.0",
                }
            ]
        if oid == "DEV2_DHCPV4_SERVER_POOL":
            return [{"stack": "1,0,0,0,0,0"}]
        if oid == "DEV2_ADT_WAN":
            wans: list[dict[str, Any]] = [
                {
                    "stack": "3,0,0,0,0,0",
                    "name": "ipoe_voip",
                    "accessMode": "PON",
                    "connType": "StaticIP",
                    "serviceType": "VOIP,TR069",
                    "vlanID": "2",
                    "enable": "1",
                },
                {
                    "stack": "4,0,0,0,0,0",
                    "name": "pppoe_20",
                    "accessMode": "PON",
                    "connType": "PPPoE",
                    "serviceType": "Internet",
                    "vlanID": "20",
                    "vlanPr": "0",
                    "enable": "0" if s.bridged else "1",
                },
            ]
            if s.bridged:
                wans.append(
                    {
                        "stack": "5,0,0,0,0,0",
                        "name": "gpon-bridge",
                        "accessMode": "PON",
                        "connType": "Bridge",
                        "serviceType": "Others",
                        "vlanID": "20",
                        "vlanPr": "0",
                        "enable": "1",
                        "boundTSEthList": s.bridge_eth,
                    }
                )
            return wans
        if oid == "DEV2_ETH_INTF":
            return [
                {"alias": "cpe-ethintf", "X_TP_IfNameAlias": "LAN1", "status": "Up", "maxBitRate": "-1"},
                {"alias": "cpe-ethintf", "X_TP_IfNameAlias": "LAN2", "status": "Up", "maxBitRate": "-1"},
                {"alias": "cpe-ethintf", "X_TP_IfNameAlias": "LAN3", "status": "Up", "maxBitRate": "100"},
                {"alias": "cpe-ethintf", "X_TP_IfNameAlias": "LAN4", "status": "Up", "maxBitRate": "-1"},
                {"alias": "cpe-ethintf", "X_TP_IfNameAlias": "LAN5", "status": "Up", "maxBitRate": "2500"},
            ]
        if oid == "DEV2_ADT_WIFI_COMMON":
            return [
                {"stack": "1,0,0,0,0,0", "band": "2.4GHz", "primaryEnable": s.wifi_24},
                {"stack": "2,0,0,0,0,0", "band": "5GHz", "primaryEnable": s.wifi_5},
            ]
        return []

    def dm_set(self, oid: str, data: dict[str, Any]) -> None:
        s = self._state
        logger.debug("Mock so %s payload=%s", oid, _redact_payload(data))
        if oid == "DEV2_MANAGEMENT_SERVER":
            s.cwmp_enabled = str(data.get("enableCWMP", s.cwmp_enabled))
        elif oid == "DEV2_HTTP_CFG":
            s.http_remote = str(data.get("httpRemoteEnabled", s.http_remote))
            s.https_remote = str(data.get("httpsRemoteEnabled", s.https_remote))
        elif oid == "DEV2_TELNET_CFG":
            s.telnet_local = str(data.get("telnetLocalEnabled", s.telnet_local))
            s.telnet_remote = str(data.get("telnetRemoteEnabled", s.telnet_remote))
        elif oid == "DEV2_SSH_CFG":
            s.ssh_local = str(data.get("localEnabled", s.ssh_local))
            s.ssh_remote = str(data.get("remoteEnabled", s.ssh_remote))
        elif oid == "DEV2_ADT_WIFI_COMMON":
            val = str(data.get("primaryEnable", "0"))
            stack = str(data.get("stack", ""))
            if stack.startswith("1,"):
                s.wifi_24 = val
            elif stack.startswith("2,"):
                s.wifi_5 = val
            else:
                s.wifi_24 = val
                s.wifi_5 = val
        elif oid == "DEV2_ADT_LAN" and "IPAddress" in data:
            s.lan_ip = str(data["IPAddress"])
        elif oid == "DEV2_ADT_WAN" and data.get("stack") == "4,0,0,0,0,0":
            s.bridged = str(data.get("enable", "1")) == "0"

    def dm_add(self, oid: str, data: dict[str, Any]) -> None:
        s = self._state
        logger.debug("Mock ao %s payload=%s", oid, _redact_payload(data))
        if oid == "DEV2_ADT_WAN" and data.get("connType") == "Bridge":
            s.bridged = True
            if data.get("boundTSEthList"):
                s.bridge_eth = str(data["boundTSEthList"])

    def dm_del(self, oid: str, stack: str) -> None:
        s = self._state
        logger.debug("Mock do %s stack=%s", oid, stack)
        if oid == "DEV2_ADT_WAN" and stack == "5,0,0,0,0,0":
            s.bridged = False

    def dm_cgi(self, path: str, data: dict[str, Any] | None = None) -> str:
        logger.debug("Mock cgi %s payload=%s", path, _redact_payload(data))
        if path == "/cgi/auth" and data and data.get("name") == "admin":
            self._state.admin_default_pwd = "0"
        return ""


def create_mock_client_factory(
    state: str = "exposed",
) -> tuple[Callable[[str, float], MockRouterClient], str]:
    """Create a shared-state MockRouterClient factory and initial router host for a preset."""
    mock_state = _MockRouterState.from_preset(state)
    default_host = mock_state.lan_ip

    def _factory(host: str, timeout: float = 10.0) -> MockRouterClient:
        return MockRouterClient(host=host, timeout=timeout, state=mock_state)

    return _factory, default_host
