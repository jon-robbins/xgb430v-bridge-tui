"""Headless unit tests for GuiController (RouterReclaim Python bridge API)."""

from __future__ import annotations

import hashlib
import os
import sys
import threading
from pathlib import Path
from typing import Any

import httpx
from Crypto.Cipher import DES

from xgb430v_bridge.backup import BACKUP_KEY
from xgb430v_bridge.client import AuthError, LoginLockedError, RouterError, SessionBusyError
from xgb430v_bridge.gui_api import GuiController


def _encrypt_backup_xml(xml_text: str) -> bytes:
    payload = xml_text.encode("utf-8")
    raw = hashlib.md5(payload).digest() + payload
    pad = (8 - (len(raw) % 8)) % 8
    return DES.new(BACKUP_KEY, DES.MODE_ECB).encrypt(raw + b"\x00" * pad)


SAMPLE_BACKUP_XML = (
    '<?xml version="1.0"?>'
    "<DslCpeConfig>"
    "<Users>"
    "<User instance=1>"
    '<Username val="admin" /><Password val="secret-admin-9" />'
    "</User>"
    "<User instance=2>"
    '<Username val="user" /><Password val="sticker-1234" />'
    "</User>"
    "</Users>"
    '<WANPPPConnection><Username val="digi123@digi" /><Password val="pppoe-pass-7" /></WANPPPConnection>'
    '<X_TP_GponAuth><SN val="TPLG12345678" /><Password val="gpon-pw" /></X_TP_GponAuth>'
    '<Line><SIP><AuthUsername val="+34910000000" /><AuthPassword val="sip-pw" /></SIP></Line>'
    "</DslCpeConfig>"
)


class MockDialogProvider:
    def __init__(self, *, open_path: Path | None = None, save_path: Path | None = None) -> None:
        self.open_path = open_path
        self.save_path = save_path

    def open_file(self, title: str, file_types: tuple[str, ...]) -> Path | None:
        _ = (title, file_types)
        return self.open_path

    def save_file(self, title: str, default_name: str, file_types: tuple[str, ...]) -> Path | None:
        _ = (title, default_name, file_types)
        return self.save_path


class FakeRouterClient:
    def __init__(self, host: str, *, timeout: float = 10.0) -> None:
        self.host = host
        self.timeout = timeout
        self.username = ""
        self.logged_out = False
        self.closed = False
        self.login_attempts: list[str] = []
        self.cwmp_enabled = "1"
        self.http_remote = "1"
        self.https_remote = "0"
        self.telnet_local = "1"
        self.telnet_remote = "0"
        self.ssh_local = "0"
        self.ssh_remote = "0"
        self.wifi_enabled = "1"
        self.admin_pwd = "secret-admin-9"
        self.user_pwd = "sticker-1234"
        self.admin_default_pwd = "1"
        self.lan_ip = "192.168.1.1"
        self.bridged = False
        self.lan1_status = "Up"
        self.lan5_status = "Down"
        self.lockout = False
        self.session_busy = False
        self.aes_backup = False
        self.raise_on_fetch: Exception | None = None
        self.raise_on_write: Exception | None = None
        self.raise_on_relogin: Exception | None = None
        self.model_name = "XGB430v Pro"
        self.software_version = "0.2.0 Build 250808"
        self.backup_bytes = _encrypt_backup_xml(SAMPLE_BACKUP_XML)

    def login(self, username: str, password: str) -> None:
        self.login_attempts.append(username)
        if self.raise_on_relogin is not None and len(self.login_attempts) >= 2:
            raise self.raise_on_relogin
        if self.lockout:
            raise LoginLockedError("locked")
        if self.session_busy:
            raise SessionBusyError("busy")
        if username == "operator" and password == self.user_pwd:
            self.username = "operator"
            return
        if username == "user" and password == self.user_pwd:
            self.username = "user"
            return
        if username == "admin" and password == self.admin_pwd:
            self.username = "admin"
            return
        raise AuthError("bad credentials")

    def logout(self) -> None:
        self.logged_out = True

    def close(self) -> None:
        self.logged_out = True
        self.closed = True

    def fetch_oid_flags(self) -> dict[str, str]:
        flags = {"INCLUDE_WPB_ETH_PORT_MAP": "LAN1_LAN2_LAN3_LAN4_WAN/LAN5"}
        if self.aes_backup:
            flags["INCLUDE_AES_ENCRYPT_CONFIGFILE"] = "1"
        return flags

    def download_raw(self, path: str) -> bytes:
        _ = path
        return self.backup_bytes

    def dm_get(self, oid: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        _ = data
        if self.raise_on_fetch is not None:
            raise self.raise_on_fetch
        if oid == "DEV2_DEV_INFO":
            return {
                "modelName": self.model_name,
                "hardwareVersion": "XGB430v Pro v1.0",
                "softwareVersion": self.software_version,
            }
        if oid == "DEV2_MANAGEMENT_SERVER":
            return {"enableCWMP": self.cwmp_enabled, "URL": "https://acs.digi.es"}
        if oid == "DEV2_HTTP_CFG":
            return {
                "httpRemoteEnabled": self.http_remote,
                "httpsRemoteEnabled": self.https_remote,
            }
        if oid == "DEV2_TELNET_CFG":
            return {
                "telnetLocalEnabled": self.telnet_local,
                "telnetRemoteEnabled": self.telnet_remote,
            }
        if oid == "DEV2_SSH_CFG":
            return {"localEnabled": self.ssh_local, "remoteEnabled": self.ssh_remote}
        if oid == "DEV2_USER_CFG":
            return {"adminDefaultPwdSign": self.admin_default_pwd}
        if oid == "DEV2_GPON_AUTH":
            return {"gponSn": "TPLG12345678", "oltMode": "GPON"}
        return {}

    def dm_get_list(self, oid: str, data: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        _ = data
        if oid == "DEV2_ADT_LAN":
            return [
                {
                    "stack": "1,0,0,0,0,0",
                    "groupName": "Default",
                    "IPAddress": self.lan_ip,
                    "IPSubnetMask": "255.255.255.0",
                }
            ]
        if oid == "DEV2_DHCPV4_SERVER_POOL":
            return [{"stack": "1,0,0,0,0,0"}]
        if oid == "DEV2_ADT_WAN":
            wans = [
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
                    "enable": "0" if self.bridged else "1",
                },
            ]
            if self.bridged:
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
                        "boundTSEthList": "ETH__4",
                    }
                )
            return wans
        if oid == "DEV2_ETH_INTF":
            return [
                {"alias": "LAN1", "status": self.lan1_status, "enable": "1"},
                {"alias": "LAN2", "status": "Down", "enable": "1"},
                {"alias": "LAN3", "status": "Down", "enable": "1"},
                {"alias": "LAN4", "status": "Down", "enable": "1"},
                {"alias": "LAN5", "status": self.lan5_status, "enable": "1"},
            ]
        if oid == "DEV2_ADT_WIFI_COMMON":
            return [
                {"stack": "1,0,0,0,0,0", "band": "2.4GHz", "primaryEnable": self.wifi_enabled},
                {"stack": "2,0,0,0,0,0", "band": "5GHz", "primaryEnable": self.wifi_enabled},
            ]
        return []

    def dm_set(self, oid: str, data: dict[str, Any]) -> None:
        if self.raise_on_write is not None:
            raise self.raise_on_write
        if oid == "DEV2_MANAGEMENT_SERVER":
            self.cwmp_enabled = str(data["enableCWMP"])
        elif oid == "DEV2_HTTP_CFG":
            self.http_remote = str(data["httpRemoteEnabled"])
            self.https_remote = str(data["httpsRemoteEnabled"])
        elif oid == "DEV2_TELNET_CFG":
            self.telnet_local = str(data["telnetLocalEnabled"])
            self.telnet_remote = str(data["telnetRemoteEnabled"])
        elif oid == "DEV2_SSH_CFG":
            self.ssh_local = str(data["localEnabled"])
            self.ssh_remote = str(data["remoteEnabled"])
        elif oid == "DEV2_ADT_WIFI_COMMON":
            self.wifi_enabled = str(data["primaryEnable"])
        elif oid == "DEV2_ADT_LAN":
            self.lan_ip = str(data["IPAddress"])
        elif oid == "DEV2_ADT_WAN" and data.get("stack") == "4,0,0,0,0,0":
            self.bridged = str(data["enable"]) == "0"

    def dm_add(self, oid: str, data: dict[str, Any]) -> None:
        if oid == "DEV2_ADT_WAN" and data.get("connType") == "Bridge":
            self.bridged = True

    def dm_del(self, oid: str, stack: str) -> None:
        if oid == "DEV2_ADT_WAN" and stack == "5,0,0,0,0,0":
            self.bridged = False

    def dm_cgi(self, path: str, data: dict[str, Any]) -> None:
        if path == "/cgi/auth" and data.get("name") == "admin":
            self.admin_pwd = str(data["pwd"])
            self.admin_default_pwd = "0"


def test_gui_api_is_headless_without_webview_import() -> None:
    assert "webview" not in sys.modules


def test_bootstrap_set_language_and_discover() -> None:
    fake = FakeRouterClient("192.168.1.1")
    ctrl = GuiController(
        client_factory=lambda host, timeout: fake,
        discover_fn=lambda: "192.168.200.1",
    )
    boot = ctrl.bootstrap()
    assert boot["ok"] is True
    assert boot["discovered_host"] == "192.168.200.1"
    assert boot["locale"]["lang"] in ("en", "ca", "es")
    assert "app_name" in boot["locale"]["strings"]

    lang_res = ctrl.set_language("ca")
    assert lang_res["ok"] is True
    assert lang_res["locale"]["lang"] == "ca"
    assert lang_res["locale"]["labels"]["ca"] == "Català"

    disc = ctrl.discover()
    assert disc["ok"] is True
    assert disc["discovered_host"] == "192.168.200.1"


def test_connect_elevates_and_lands_on_reclaim_when_exposed() -> None:
    fake = FakeRouterClient("192.168.1.1")
    ctrl = GuiController(
        client_factory=lambda host, timeout: fake,
        discover_fn=lambda: "192.168.1.1",
    )
    boot = ctrl.bootstrap()
    assert boot["ok"] is True
    assert boot["discovered_host"] == "192.168.1.1"

    res = ctrl.connect("192.168.1.1", "sticker-1234")
    assert res["ok"] is True
    assert res["initial_tab"] == "reclaim"
    assert res["status"]["role"] == "admin"
    assert res["status"]["security"]["cwmp_enabled"] is True
    assert res["status"]["security"]["remote_open_count"] == 2
    assert res["status"]["security"]["is_reclaimed"] is False
    assert res["status"]["security"]["wired_mgmt_ports"] == ["LAN1"]
    assert len(res["status"]["ports"]) == 5


def test_connect_lands_on_overview_when_already_reclaimed() -> None:
    fake = FakeRouterClient("192.168.1.1")
    fake.cwmp_enabled = "0"
    fake.http_remote = "0"
    fake.telnet_local = "0"
    ctrl = GuiController(
        client_factory=lambda host, timeout: fake,
        discover_fn=lambda: "192.168.1.1",
    )
    res = ctrl.connect("", "secret-admin-9")
    assert res["ok"] is True
    assert res["initial_tab"] == "overview"
    assert res["status"]["host"] == "192.168.1.1"
    assert res["status"]["security"]["is_reclaimed"] is True
    assert res["status"]["security"]["remote_open_count"] == 0


def test_lock_down_all_cwmp_remote_access_and_wifi_toggles() -> None:
    fake = FakeRouterClient("192.168.1.1")
    ctrl = GuiController(client_factory=lambda host, timeout: fake, discover_fn=lambda: None)
    assert ctrl.connect("192.168.1.1", "sticker-1234")["ok"] is True

    cwmp_off = ctrl.set_cwmp(False)
    assert cwmp_off["ok"] is True
    assert cwmp_off["status"]["security"]["cwmp_enabled"] is False

    cwmp_on = ctrl.set_cwmp(True)
    assert cwmp_on["ok"] is True
    assert cwmp_on["status"]["security"]["cwmp_enabled"] is True

    bad_svc = ctrl.set_remote_service("ftp", False)
    assert bad_svc["ok"] is False
    assert bad_svc["error_code"] == "invalid_input"

    # Disable all individual services (starts with https_remote=1, telnet_local=1, ssh=0)
    assert ctrl.set_remote_service("remote_web", False)["status"]["security"]["remote_web_enabled"] is False
    assert ctrl.set_remote_service("telnet", False)["status"]["security"]["telnet_enabled"] is False
    ssh_on = ctrl.set_remote_service("ssh", True)
    assert ssh_on["ok"] is True
    assert ssh_on["status"]["security"]["ssh_enabled"] is True
    assert fake.ssh_local == "1"
    assert fake.ssh_remote == "0"

    # Turn them back on cleanly and back off safely
    web_on = ctrl.set_remote_service("remote_web", True)
    assert web_on["status"]["security"]["remote_web_enabled"] is True
    assert fake.http_remote == "0"
    assert fake.https_remote == "1"

    telnet_on = ctrl.set_remote_service("telnet", True)
    assert telnet_on["status"]["security"]["telnet_enabled"] is True
    assert fake.telnet_local == "1"
    assert fake.telnet_remote == "0"

    for svc in ("remote_web", "telnet", "ssh"):
        closed = ctrl.set_remote_service(svc, False)
        assert closed["ok"] is True
        assert closed["status"]["security"][f"{svc}_enabled"] is False
    assert closed["status"]["security"]["remote_open_count"] == 0
    assert closed["status"]["security"]["cwmp_enabled"] is True

    locked = ctrl.lock_down_all()
    assert locked["ok"] is True
    assert locked["status"]["security"]["cwmp_enabled"] is False
    assert locked["status"]["security"]["remote_open_count"] == 0
    assert locked["status"]["security"]["wifi_enabled"] is True
    assert locked["status"]["security"]["is_reclaimed"] is True
    assert locked["prompt_rotate_admin"] is True

    wifi_off = ctrl.set_wifi(False)
    assert wifi_off["ok"] is True
    assert wifi_off["status"]["security"]["wifi_enabled"] is False
    assert wifi_off["status"]["security"]["wifi_bands"] == []

    wifi_on = ctrl.set_wifi(True)
    assert wifi_on["ok"] is True
    assert wifi_on["status"]["security"]["wifi_enabled"] is True
    assert wifi_on["status"]["security"]["wifi_bands"] == ["2.4GHz", "5GHz"]


def test_password_generation_validation_rotation_and_disconnect() -> None:
    fake = FakeRouterClient("192.168.1.1")
    ctrl = GuiController(client_factory=lambda host, timeout: fake, discover_fn=lambda: None)

    gen = ctrl.generate_password()
    assert gen["ok"] is True
    assert 6 <= len(gen["password"]) <= 32

    assert ctrl.connect("192.168.1.1", "sticker-1234")["ok"] is True

    bad_val = ctrl.validate_new_password("short")
    assert bad_val["ok"] is False
    assert bad_val["valid"] is False
    assert bad_val["error_code"] == "invalid_input"

    same_val = ctrl.validate_new_password("secret-admin-9")
    assert same_val["ok"] is False
    assert same_val["error_code"] == "invalid_input"

    good_val = ctrl.validate_new_password("NewStrongPass99!")
    assert good_val["ok"] is True
    assert good_val["valid"] is True

    rot = ctrl.rotate_admin_password("NewStrongPass99!")
    assert rot["ok"] is True
    assert fake.admin_pwd == "NewStrongPass99!"
    assert fake.username == "admin"
    assert rot["status"]["security"]["admin_default_pwd"] is False

    disc = ctrl.disconnect()
    assert disc["ok"] is True
    assert fake.logged_out is True
    assert ctrl.refresh_status()["error_code"] == "not_connected"


def test_bridge_lifecycle_setup_summary_and_management_ip_change(tmp_path: Path) -> None:
    fake = FakeRouterClient("192.168.1.1")
    summary_path = tmp_path / "setup-summary.txt"
    dialogs = MockDialogProvider(save_path=summary_path)
    ctrl = GuiController(
        client_factory=lambda host, timeout: fake,
        discover_fn=lambda: None,
        dialog_provider=dialogs,
    )
    assert ctrl.connect("192.168.1.1", "sticker-1234")["ok"] is True

    pre = ctrl.bridge_preflight()
    assert pre["ok"] is True
    assert pre["vlan_id"] == "20"
    assert pre["default_port"] == "ETH__4"
    assert pre["pppoe"][0]["username"] == "digi123@digi"

    applied = ctrl.apply_bridge("ETH__4", "20", "0")
    assert applied["ok"] is True
    assert applied["status"]["mode"]["is_bridged"] is True
    assert applied["status"]["mode"]["bridge_eth"] == "ETH__4"

    summary = ctrl.save_setup_summary("Blue WAN/LAN5 port (recommended)", "192.168.200.1", "digi123@digi")
    assert summary["ok"] is True
    assert summary_path.exists()
    text = summary_path.read_text(encoding="utf-8")
    assert "digi123@digi" in text
    assert "192.168.200.1" in text
    if os.name == "posix":
        assert (summary_path.stat().st_mode & 0o777) == 0o600

    reverted = ctrl.revert_bridge_mode("")
    assert reverted["ok"] is True
    assert reverted["status"]["mode"]["is_bridged"] is False

    bad_ip = ctrl.change_management_ip("999.999.1.1", "255.255.255.0")
    assert bad_ip["ok"] is False
    assert bad_ip["error_code"] == "invalid_input"

    ip_res = ctrl.change_management_ip("192.168.200.1", "255.255.255.0")
    assert ip_res["ok"] is True
    assert ip_res["new_ip"] == "192.168.200.1"
    assert fake.lan_ip == "192.168.200.1"
    assert ctrl.refresh_status()["error_code"] == "not_connected"


def test_backup_save_get_credentials_and_offline_xml_export(tmp_path: Path) -> None:
    fake = FakeRouterClient("192.168.1.1")
    save_target = tmp_path / "router-backup.bin"
    dialogs = MockDialogProvider(open_path=save_target, save_path=save_target)
    ctrl = GuiController(
        client_factory=lambda host, timeout: fake,
        discover_fn=lambda: None,
        dialog_provider=dialogs,
    )
    assert ctrl.connect("192.168.1.1", "sticker-1234")["ok"] is True

    creds_res = ctrl.get_credentials()
    assert creds_res["ok"] is True
    assert creds_res["credentials"]["pppoe"][0]["username"] == "digi123@digi"
    assert creds_res["credentials"]["gpon_sn"] == "TPLG12345678"
    assert creds_res["credentials"]["gpon_password"] == "gpon-pw"
    assert creds_res["credentials"]["sip"][0]["username"] == "+34910000000"
    assert creds_res["vlan_id"] == "20"

    saved = ctrl.save_backup()
    assert saved["ok"] is True
    assert Path(saved["path"]).exists()
    if os.name == "posix":
        assert (Path(saved["path"]).stat().st_mode & 0o777) == 0o600

    ctrl.disconnect()
    offline = ctrl.open_offline_backup()
    assert offline["ok"] is True
    assert offline["credentials"]["pppoe"][0]["username"] == "digi123@digi"
    assert offline["credentials"]["gpon_sn"] == "TPLG12345678"

    xml_target = tmp_path / "decrypted.xml"
    dialogs.save_path = xml_target
    exported = ctrl.export_offline_xml()
    assert exported["ok"] is True
    assert xml_target.exists()
    assert "<DslCpeConfig>" in xml_target.read_text(encoding="utf-8")
    if os.name == "posix":
        assert (xml_target.stat().st_mode & 0o777) == 0o600


def test_cancelled_dialogs_return_cancelled_flag(tmp_path: Path) -> None:
    fake = FakeRouterClient("192.168.1.1")
    dialogs = MockDialogProvider(open_path=None, save_path=None)
    ctrl = GuiController(
        client_factory=lambda host, timeout: fake,
        discover_fn=lambda: None,
        dialog_provider=dialogs,
    )
    assert ctrl.connect("192.168.1.1", "sticker-1234")["ok"] is True
    assert ctrl.save_backup() == {"ok": True, "cancelled": True}
    assert ctrl.save_setup_summary("LAN5", "192.168.200.1", "u") == {"ok": True, "cancelled": True}
    assert ctrl.open_offline_backup() == {"ok": True, "cancelled": True}
    assert ctrl.export_offline_xml() == {"ok": True, "cancelled": True}

    bad_bin = tmp_path / "not-a-backup.bin"
    bad_bin.write_bytes(b"corrupt-bytes")
    dialogs.open_path = bad_bin
    bad_res = ctrl.open_offline_backup()
    assert bad_res["ok"] is False
    assert bad_res["error_code"] == "invalid_backup"


def test_error_mapping_and_lock_thread_safety(tmp_path: Path) -> None:
    fake = FakeRouterClient("192.168.1.1")
    fake.lockout = True
    ctrl = GuiController(client_factory=lambda host, timeout: fake, discover_fn=lambda: None)
    assert isinstance(ctrl._lock, type(threading.Lock()))

    res = ctrl.connect("192.168.1.1", "wrong")
    assert res["ok"] is False
    assert res["error_code"] == "login_locked"
    assert fake.login_attempts == ["user"]
    assert fake.closed is True

    fake2 = FakeRouterClient("192.168.1.1")
    fake2.session_busy = True
    ctrl2 = GuiController(client_factory=lambda host, timeout: fake2, discover_fn=lambda: None)
    assert ctrl2.connect("192.168.1.1", "sticker-1234")["error_code"] == "session_busy"

    fake3 = FakeRouterClient("192.168.1.1")
    ctrl3 = GuiController(client_factory=lambda host, timeout: fake3, discover_fn=lambda: None)
    assert ctrl3.connect("192.168.1.1", "bad-pass")["error_code"] == "auth_failed"

    fake4 = FakeRouterClient("192.168.1.1")
    fake4.raise_on_fetch = httpx.ConnectError("timed out")
    ctrl4 = GuiController(client_factory=lambda host, timeout: fake4, discover_fn=lambda: None)
    assert ctrl4.connect("192.168.1.1", "secret-admin-9")["error_code"] == "unreachable"

    fake5 = FakeRouterClient("192.168.1.1")
    fake5.aes_backup = True
    ctrl5 = GuiController(
        client_factory=lambda host, timeout: fake5,
        discover_fn=lambda: None,
        dialog_provider=MockDialogProvider(save_path=tmp_path / "aes.bin"),
    )
    assert ctrl5.connect("192.168.1.1", "secret-admin-9")["ok"] is True
    assert ctrl5.get_credentials()["error_code"] == "aes_unsupported"

    fake5.raise_on_write = RouterError("unexpected")
    assert ctrl5.set_cwmp(False)["error_code"] == "generic"


def test_connect_malformed_host_maps_invalid_url_without_network() -> None:
    res = GuiController(discover_fn=lambda: None).connect("192.168.1.1:abc", "pass")
    assert res["ok"] is False
    assert res["error_code"] == "invalid_input"


def test_rotate_admin_password_clears_session_when_reauth_fails() -> None:
    fake = FakeRouterClient("192.168.1.1")
    ctrl = GuiController(client_factory=lambda host, timeout: fake, discover_fn=lambda: None)
    assert ctrl.connect("192.168.1.1", "secret-admin-9")["ok"] is True

    fake.raise_on_relogin = httpx.ConnectError("router rebooting")
    res = ctrl.rotate_admin_password("NewStrongPass99!")
    assert res["ok"] is False
    assert res["error_code"] == "unreachable"
    assert fake.logged_out is True
    assert fake.closed is True
    assert ctrl.refresh_status()["error_code"] == "not_connected"


def test_connect_supports_explicit_admin_user_and_custom_username() -> None:
    fake_admin = FakeRouterClient("192.168.1.1")
    ctrl_admin = GuiController(
        client_factory=lambda host, timeout: fake_admin,
        discover_fn=lambda: None,
    )
    res_admin = ctrl_admin.connect("192.168.1.1", "secret-admin-9", "admin")
    assert res_admin["ok"] is True
    assert fake_admin.login_attempts == ["admin"]

    fake_user = FakeRouterClient("192.168.1.1")
    ctrl_user = GuiController(
        client_factory=lambda host, timeout: fake_user,
        discover_fn=lambda: None,
    )
    res_user = ctrl_user.connect("192.168.1.1", "sticker-1234", "user")
    assert res_user["ok"] is True
    assert fake_user.login_attempts == ["user", "admin"]

    fake_op = FakeRouterClient("192.168.1.1")
    ctrl_op = GuiController(
        client_factory=lambda host, timeout: fake_op,
        discover_fn=lambda: None,
    )
    res_op = ctrl_op.connect("192.168.1.1", "sticker-1234", "operator")
    assert res_op["ok"] is True
    assert fake_op.login_attempts == ["operator", "admin"]


def test_firmware_verified_flag_for_tested_and_untested_builds() -> None:
    fake_ok = FakeRouterClient("192.168.1.1")
    ctrl_ok = GuiController(client_factory=lambda host, timeout: fake_ok, discover_fn=lambda: None)
    assert ctrl_ok.connect("192.168.1.1", "secret-admin-9", "admin")["status"]["firmware_verified"] is True

    fake_new_fw = FakeRouterClient("192.168.1.1")
    fake_new_fw.software_version = "0.2.0 Build 260101"
    ctrl_new = GuiController(client_factory=lambda host, timeout: fake_new_fw, discover_fn=lambda: None)
    assert ctrl_new.connect("192.168.1.1", "secret-admin-9", "admin")["status"]["firmware_verified"] is False

    fake_non_pro = FakeRouterClient("192.168.1.1")
    fake_non_pro.model_name = "XGB430v"
    ctrl_non_pro = GuiController(client_factory=lambda host, timeout: fake_non_pro, discover_fn=lambda: None)
    assert ctrl_non_pro.connect("192.168.1.1", "secret-admin-9", "admin")["status"]["firmware_verified"] is False


def test_ports_include_live_speed_and_clean_labels_with_xtp_ifname_alias() -> None:
    fake = FakeRouterClient("192.168.1.1")

    def custom_eth_list(oid: str, data: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        if oid == "DEV2_ETH_INTF":
            return [
                {"alias": "cpe-ethintf", "X_TP_IfNameAlias": "LAN1", "status": "Up", "maxBitRate": "-1"},
                {"alias": "cpe-ethintf", "X_TP_IfNameAlias": "LAN2", "status": "Up", "maxBitRate": "-1"},
                {"alias": "cpe-ethintf", "X_TP_IfNameAlias": "LAN3", "status": "Up", "maxBitRate": "100"},
                {"alias": "cpe-ethintf", "X_TP_IfNameAlias": "LAN4", "status": "Up", "maxBitRate": "-1"},
                {"alias": "cpe-ethintf", "X_TP_IfNameAlias": "LAN5", "status": "Up", "maxBitRate": "2500"},
            ]
        return FakeRouterClient.dm_get_list(fake, oid, data)

    fake.dm_get_list = custom_eth_list  # type: ignore[method-assign]
    ctrl = GuiController(client_factory=lambda host, timeout: fake, discover_fn=lambda: None)
    res = ctrl.connect("192.168.1.1", "secret-admin-9", "admin")
    assert res["ok"] is True
    ports = res["status"]["ports"]
    assert ports[2]["name"] == "LAN 3"
    assert ports[2]["status"] == "Up"
    assert ports[2]["speed_mbps"] == 100
    assert ports[4]["name"] == "LAN 5"
    assert ports[4]["label"] == "LAN 5 · Blue WAN/LAN"
    assert "recommended" not in ports[4]["label"]
    assert ports[4]["status"] == "Up"
    assert ports[4]["speed_mbps"] == 2500
