"""Unit tests for GPON Bridge Mode, hardening, revert, and password validation."""

from __future__ import annotations

from typing import Any

import pytest

from xgb430v_bridge.backup import BackupError
from xgb430v_bridge.client import AuthError, LoginLockedError
from xgb430v_bridge.operations import (
    RouterStatus,
    active_mgmt_lan_ports,
    detect_pon_internet_vlan,
    download_and_decrypt_backup,
    enable_bridge,
    eth_port_speed_mbps,
    eth_port_status,
    fetch_status,
    generate_strong_password,
    harden_router,
    parse_eth_port_map,
    revert_bridge,
    set_cwmp_enabled,
    set_remote_web_enabled,
    set_ssh_enabled,
    set_telnet_enabled,
    set_wifi_enabled,
    smart_login,
    validate_router_password,
)


class FakeClient:
    def __init__(self, wans: list[dict[str, Any]] | None = None) -> None:
        self.calls: list[tuple[str, str, Any]] = []
        self.wans = wans if wans is not None else [
            {
                "stack": "3,0,0,0,0,0",
                "name": "ipoe_gpon_2_0_s",
                "accessMode": "PON",
                "connType": "StaticIP",
                "serviceType": "VOIP,TR069",
                "vlanID": "2",
                "enable": "1",
            },
            {
                "stack": "4,0,0,0,0,0",
                "name": "pppoe_gpon_20_1",
                "accessMode": "PON",
                "connType": "PPPoE",
                "serviceType": "Internet",
                "vlanID": "20",
                "enable": "1",
            },
        ]
        self.wifis = [
            {"stack": "1,0,0,0,0,0", "band": "2.4GHz", "primaryEnable": "1"},
            {"stack": "2,0,0,0,0,0", "band": "5GHz", "primaryEnable": "1"},
        ]

    def dm_get_list(self, oid: str, data: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        _ = data
        if oid == "DEV2_ADT_WAN":
            return list(self.wans)
        if oid == "DEV2_ADT_WIFI_COMMON":
            return list(self.wifis)
        return []

    def dm_set(self, oid: str, data: dict[str, Any]) -> None:
        self.calls.append(("set", oid, data))

    def dm_add(self, oid: str, data: dict[str, Any]) -> None:
        self.calls.append(("add", oid, data))

    def dm_del(self, oid: str, stack: str) -> None:
        self.calls.append(("del", oid, stack))


def test_enable_bridge_dry_run_makes_no_writes() -> None:
    client = FakeClient()
    actions = enable_bridge(client, dry_run=True)  # type: ignore[arg-type]
    assert len(actions) == 3
    assert client.calls == []


def test_enable_bridge_sends_exact_verified_payload() -> None:
    client = FakeClient()
    enable_bridge(client, dry_run=False)  # type: ignore[arg-type]

    assert client.calls[0] == ("set", "DEV2_MANAGEMENT_SERVER", {"enableCWMP": "0"})
    assert client.calls[1] == ("set", "DEV2_ADT_WAN", {"stack": "4,0,0,0,0,0", "enable": "0"})

    op, oid, payload = client.calls[2]
    assert (op, oid) == ("add", "DEV2_ADT_WAN")
    assert payload["accessMode"] == "PON"
    assert payload["connType"] == "Bridge"
    assert payload["serviceType"] == "Others"
    assert payload["vlanEnabled"] == "1"
    assert payload["vlanMode"] == "2"
    assert payload["vlanID"] == "20"
    assert payload["vlanPr"] == "0"
    assert payload["vlanMcast"] == "0"
    assert payload["maxMTUSize"] == "1500"
    assert payload["boundTSEthList"] == "ETH__4"
    assert payload["disableDHCP"] == "1"


def test_harden_router_disables_remote_and_wifi() -> None:
    client = FakeClient()
    harden_router(client, disable_wifi=True, dry_run=False)  # type: ignore[arg-type]
    oids = [c[1] for c in client.calls]
    assert oids == [
        "DEV2_HTTP_CFG",
        "DEV2_TELNET_CFG",
        "DEV2_SSH_CFG",
        "DEV2_ADT_WIFI_COMMON",
        "DEV2_ADT_WIFI_COMMON",
    ]


def test_revert_bridge_deletes_bridge_and_reenables_pppoe() -> None:
    client = FakeClient(
        wans=[
            {
                "stack": "4,0,0,0,0,0",
                "name": "pppoe_gpon_20_1",
                "accessMode": "PON",
                "connType": "PPPoE",
                "vlanID": "20",
                "enable": "0",
            },
            {
                "stack": "5,0,0,0,0,0",
                "name": "br_gpon_20_2",
                "accessMode": "PON",
                "connType": "Bridge",
                "vlanID": "20",
                "enable": "1",
            },
        ]
    )
    revert_bridge(client, dry_run=False)  # type: ignore[arg-type]
    assert client.calls == [
        ("del", "DEV2_ADT_WAN", "5,0,0,0,0,0"),
        ("set", "DEV2_ADT_WAN", {"stack": "4,0,0,0,0,0", "enable": "1"}),
    ]


def test_validate_router_password() -> None:
    validate_router_password("StrongPass123!", "OldPass123!")
    with pytest.raises(ValueError):
        validate_router_password("short", "old")
    with pytest.raises(ValueError):
        validate_router_password("has space 123", "old")
    with pytest.raises(ValueError):
        validate_router_password("onlylowercase", "old")
    with pytest.raises(ValueError):
        validate_router_password("SamePass1!", "SamePass1!")


def test_eth_port_status_and_mgmt_detection() -> None:
    st = RouterStatus(
        eth_ports=[
            {"alias": "LAN1", "status": "Down"},
            {"alias": "LAN3", "status": "Up"},
            {"alias": "LAN5", "status": "Up"},
        ]
    )
    assert eth_port_status(st, "ETH__4") == "Up"
    assert eth_port_status(st, "ETH__0") == "Down"
    assert active_mgmt_lan_ports(st, exclude_eth="ETH__4") == ["LAN3"]


def test_parse_eth_port_map_pro_and_sibling() -> None:
    labels, aliases, default_eth = parse_eth_port_map("LAN1_LAN2_LAN3_LAN4_WAN/LAN5")
    assert default_eth == "ETH__4"
    assert aliases["ETH__4"] == "LAN5"
    assert "WAN/LAN5" in labels["ETH__4"]

    labels2, aliases2, default_eth2 = parse_eth_port_map("LAN1_LAN2_LAN3_WAN/LAN4")
    assert default_eth2 == "ETH__3"
    assert aliases2["ETH__3"] == "LAN4"
    assert len(labels2) == 4


def test_download_backup_rejects_aes_encrypted_firmware() -> None:
    class AesClient:
        def dm_get(self, oid: str) -> dict[str, str]:
            _ = oid
            return {"modelName": "XGB430v Pro"}

        def fetch_oid_flags(self) -> dict[str, str]:
            return {"INCLUDE_AES_ENCRYPT_CONFIGFILE": "1"}

    with pytest.raises(BackupError, match="AES-encrypted"):
        download_and_decrypt_backup(AesClient())  # type: ignore[arg-type]


def test_smart_login_falls_back_to_admin_and_respects_lockout() -> None:
    class AdminOnlyClient:
        def __init__(self) -> None:
            self.attempts: list[str] = []

        def login(self, user: str, pwd: str) -> None:
            _ = pwd
            self.attempts.append(user)
            if user == "user":
                raise AuthError("Incorrect username or password (error 71233)")

    c = AdminOnlyClient()
    pwd, creds = smart_login(c, "my-admin-pwd")  # type: ignore[arg-type]
    assert pwd == "my-admin-pwd"
    assert creds is None
    assert c.attempts == ["user", "admin"]

    class LockedClient:
        def __init__(self) -> None:
            self.attempts: list[str] = []

        def login(self, user: str, pwd: str) -> None:
            _ = pwd
            self.attempts.append(user)
            raise LoginLockedError("locked")

    lc = LockedClient()
    with pytest.raises(LoginLockedError):
        smart_login(lc, "any")  # type: ignore[arg-type]
    assert lc.attempts == ["user"]


def test_set_cwmp_enabled_toggles_flag_and_supports_dry_run() -> None:
    client = FakeClient()
    dry = set_cwmp_enabled(client, enabled=False, dry_run=True)  # type: ignore[arg-type]
    assert len(dry) == 1
    assert client.calls == []

    set_cwmp_enabled(client, enabled=False, dry_run=False)  # type: ignore[arg-type]
    set_cwmp_enabled(client, enabled=True, dry_run=False)  # type: ignore[arg-type]
    assert client.calls == [
        ("set", "DEV2_MANAGEMENT_SERVER", {"enableCWMP": "0"}),
        ("set", "DEV2_MANAGEMENT_SERVER", {"enableCWMP": "1"}),
    ]


def test_set_wifi_enabled_turns_radios_off_and_on() -> None:
    client = FakeClient()
    dry_off = set_wifi_enabled(client, enabled=False, dry_run=True)  # type: ignore[arg-type]
    assert len(dry_off) == 2
    assert client.calls == []

    # Already enabled -> no-op when enabling
    assert set_wifi_enabled(client, enabled=True, dry_run=False) == []  # type: ignore[arg-type]
    assert client.calls == []

    actions_off = set_wifi_enabled(client, enabled=False, dry_run=False)  # type: ignore[arg-type]
    assert len(actions_off) == 2
    assert client.calls == [
        ("set", "DEV2_ADT_WIFI_COMMON", {"stack": "1,0,0,0,0,0", "primaryEnable": "0"}),
        ("set", "DEV2_ADT_WIFI_COMMON", {"stack": "2,0,0,0,0,0", "primaryEnable": "0"}),
    ]

    client.calls.clear()
    for wf in client.wifis:
        wf["primaryEnable"] = "0"
    actions_on = set_wifi_enabled(client, enabled=True, dry_run=False)  # type: ignore[arg-type]
    assert len(actions_on) == 2
    assert client.calls == [
        ("set", "DEV2_ADT_WIFI_COMMON", {"stack": "1,0,0,0,0,0", "primaryEnable": "1"}),
        ("set", "DEV2_ADT_WIFI_COMMON", {"stack": "2,0,0,0,0,0", "primaryEnable": "1"}),
    ]


def test_harden_router_optional_disable_cwmp() -> None:
    client = FakeClient()
    harden_router(client, disable_cwmp=True, dry_run=False)  # type: ignore[arg-type]
    assert client.calls[0] == ("set", "DEV2_MANAGEMENT_SERVER", {"enableCWMP": "0"})
    assert [c[1] for c in client.calls] == [
        "DEV2_MANAGEMENT_SERVER",
        "DEV2_HTTP_CFG",
        "DEV2_TELNET_CFG",
        "DEV2_SSH_CFG",
    ]


def test_detect_pon_internet_vlan_and_password_generator() -> None:
    st = RouterStatus(
        wans=[
            {"accessMode": "PON", "connType": "StaticIP", "serviceType": "VOIP", "vlanID": "2", "enable": "1"},
            {"accessMode": "PON", "connType": "PPPoE", "serviceType": "Internet", "vlanID": "20", "vlanPr": "0", "enable": "1"},
        ]
    )
    assert detect_pon_internet_vlan(st) == ("20", "0")
    st_bridge = RouterStatus(
        wans=[
            {"accessMode": "PON", "connType": "Bridge", "serviceType": "Others", "vlanID": "35", "vlanPr": "1", "enable": "1"},
        ]
    )
    assert detect_pon_internet_vlan(st_bridge) == ("35", "1")
    assert detect_pon_internet_vlan(RouterStatus()) == ("20", "0")

    pwd = generate_strong_password(18)
    assert len(pwd) == 18
    validate_router_password(pwd, "old-password-1")

    with pytest.raises(ValueError):
        generate_strong_password(5)
    with pytest.raises(ValueError):
        generate_strong_password(33)


def test_fetch_status_resolves_xtp_ifname_alias_and_max_bitrate_links() -> None:
    class RealEthClient:
        def fetch_oid_flags(self) -> dict[str, str]:
            return {"INCLUDE_WPB_ETH_PORT_MAP": "LAN1_LAN2_LAN3_LAN4_WAN/LAN5"}

        def dm_get(self, oid: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
            _ = (oid, data)
            return {}

        def dm_get_list(self, oid: str, data: dict[str, Any] | None = None) -> list[dict[str, Any]]:
            _ = data
            if oid != "DEV2_ETH_INTF":
                return []
            return [
                {"alias": "cpe-ethintf", "X_TP_IfNameAlias": "LAN1", "status": "Up", "maxBitRate": "-1"},
                {"alias": "cpe-ethintf", "X_TP_IfNameAlias": "LAN2", "status": "Up", "maxBitRate": "-1"},
                {"alias": "cpe-ethintf", "X_TP_IfNameAlias": "LAN3", "status": "Up", "maxBitRate": "100"},
                {"alias": "cpe-ethintf", "X_TP_IfNameAlias": "LAN4", "status": "Up", "maxBitRate": "-1"},
                {"alias": "cpe-ethintf", "X_TP_IfNameAlias": "LAN5", "status": "Up", "maxBitRate": "2500"},
            ]

    st = fetch_status(RealEthClient())  # type: ignore[arg-type]
    assert eth_port_status(st, "ETH__0") == "Down"
    assert eth_port_status(st, "ETH__1") == "Down"
    assert eth_port_status(st, "ETH__2") == "Up"
    assert eth_port_status(st, "ETH__3") == "Down"
    assert eth_port_status(st, "ETH__4") == "Up"
    assert eth_port_speed_mbps(st, "ETH__0") is None
    assert eth_port_speed_mbps(st, "ETH__2") == 100
    assert eth_port_speed_mbps(st, "ETH__4") == 2500
    assert active_mgmt_lan_ports(st, exclude_eth="ETH__4") == ["LAN3"]


def test_set_remote_services_toggle_safely_and_support_dry_run() -> None:
    client = FakeClient()

    assert len(set_remote_web_enabled(client, enabled=False, dry_run=True)) == 1  # type: ignore[arg-type]
    assert len(set_telnet_enabled(client, enabled=True, dry_run=True)) == 1  # type: ignore[arg-type]
    assert len(set_ssh_enabled(client, enabled=True, dry_run=True)) == 1  # type: ignore[arg-type]
    assert client.calls == []

    set_remote_web_enabled(client, enabled=False, dry_run=False)  # type: ignore[arg-type]
    set_remote_web_enabled(client, enabled=True, dry_run=False)  # type: ignore[arg-type]
    set_telnet_enabled(client, enabled=False, dry_run=False)  # type: ignore[arg-type]
    set_telnet_enabled(client, enabled=True, dry_run=False)  # type: ignore[arg-type]
    set_ssh_enabled(client, enabled=False, dry_run=False)  # type: ignore[arg-type]
    set_ssh_enabled(client, enabled=True, dry_run=False)  # type: ignore[arg-type]

    assert client.calls == [
        ("set", "DEV2_HTTP_CFG", {"httpRemoteEnabled": "0", "httpsRemoteEnabled": "0", "httpRefererCheckEnabled": "1"}),
        ("set", "DEV2_HTTP_CFG", {"httpRemoteEnabled": "0", "httpsRemoteEnabled": "1", "httpRefererCheckEnabled": "1"}),
        ("set", "DEV2_TELNET_CFG", {"telnetLocalEnabled": "0", "telnetRemoteEnabled": "0"}),
        ("set", "DEV2_TELNET_CFG", {"telnetLocalEnabled": "1", "telnetRemoteEnabled": "0"}),
        ("set", "DEV2_SSH_CFG", {"localEnabled": "0", "remoteEnabled": "0"}),
        ("set", "DEV2_SSH_CFG", {"localEnabled": "1", "remoteEnabled": "0"}),
    ]
