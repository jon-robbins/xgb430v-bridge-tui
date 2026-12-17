"""Tests for read-only router compatibility probe, privacy redaction, CLI, and Probe GUI."""

from __future__ import annotations

import inspect
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from xgb430v_bridge import cli, probe_gui
from xgb430v_bridge.client import AuthError, RouterError, XGB430vClient
from xgb430v_bridge.gui_mock import build_mock_backup_bytes, create_mock_client_factory
from xgb430v_bridge.probe import (
    FEATURE_LABELS,
    _redact_text,
    probe_authenticated,
    redact_backup_xml,
    render_markdown_report,
    run_compatibility_probe,
    run_compatibility_probe_bundle,
    upload_probe_bundle,
    write_probe_zip,
)
from xgb430v_bridge.probe_gui import (
    ProbeGuiController,
    _resolve_upload_url,
    build_probe_html_document,
    resolve_probe_assets_dir,
)

PROBE_ASSETS_DIR = (
    Path(__file__).resolve().parents[1] / "src" / "xgb430v_bridge" / "probe_assets"
)


def test_probe_compatible_xgb430v_pro_is_read_only_and_verified() -> None:
    base_factory, _ = create_mock_client_factory("exposed")

    class ReadOnlyGuardClient:
        def __init__(self, inner: Any) -> None:
            self._inner = inner

        def __getattr__(self, name: str) -> Any:
            if name in {"dm_set", "dm_add", "dm_del", "dm_cgi"}:
                raise AssertionError(f"Probe must not call write method {name}")
            return getattr(self._inner, name)

    report = run_compatibility_probe(
        "192.168.1.1",
        username="auto",
        password="any-password",
        client_factory=lambda h, t: ReadOnlyGuardClient(base_factory(h, t)),
    )
    assert report["redacted"] is True
    assert report["feasibility"]["overall"] == "verified_exact"
    features = report["feasibility"]["features"]
    assert set(features.keys()) == set(FEATURE_LABELS.keys())
    assert all(entry["status"] == "supported" for entry in features.values())
    assert report["authenticated"]["backup"]["decrypt_ok"] is True


def test_probe_sibling_partial_tplink_router() -> None:
    class PartialTpLinkClient:
        def __init__(self, host: str, timeout: float) -> None:
            _ = (host, timeout)
            self.username = ""

        def login(self, username: str, password: str) -> None:
            _ = password
            self.username = username

        def close(self) -> None:
            return None

        def fetch_oid_flags(self) -> dict[str, str]:
            return {
                "INCLUDE_WPB_ETH_PORT_MAP": "LAN1_LAN2_LAN3_WAN/LAN4",
                "INCLUDE_AES_ENCRYPT_CONFIGFILE": "1",
            }

        def download_raw(self, path: str) -> bytes:
            _ = path
            return b"aes-encrypted-payload"

        def dm_get(self, oid: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
            _ = data
            if oid == "DEV2_DEV_INFO":
                return {
                    "modelName": "EX511",
                    "hardwareVersion": "EX511 v1",
                    "softwareVersion": "1.0.0 Build 240101",
                    "X_TP_ProductID": "0x40981e99",
                }
            if oid == "DEV2_MANAGEMENT_SERVER":
                return {"enableCWMP": "1", "URL": "https://acs.example"}
            if oid == "DEV2_HTTP_CFG":
                return {"httpRemoteEnabled": "0", "httpsRemoteEnabled": "0"}
            if oid == "DEV2_TELNET_CFG":
                return {"telnetLocalEnabled": "0", "telnetRemoteEnabled": "0"}
            if oid == "DEV2_SSH_CFG":
                raise RouterError("Unknown OID DEV2_SSH_CFG")
            if oid == "DEV2_USER_CFG":
                return {"adminDefaultPwdSign": "0"}
            return {}

        def dm_get_list(self, oid: str, data: dict[str, Any] | None = None) -> list[dict[str, Any]]:
            _ = data
            if oid == "DEV2_ADT_WIFI_COMMON":
                return [{"stack": "1,0,0,0,0,0", "band": "2.4GHz", "primaryEnable": "1"}]
            if oid == "DEV2_ADT_WAN":
                return [
                    {
                        "accessMode": "PON",
                        "connType": "PPPoE",
                        "serviceType": "Internet",
                        "vlanID": "20",
                        "enable": "1",
                    }
                ]
            if oid == "DEV2_ETH_INTF":
                return [
                    {"X_TP_IfNameAlias": "LAN1", "status": "Up", "maxBitRate": "-1"},
                    {"X_TP_IfNameAlias": "LAN4", "status": "Up", "maxBitRate": "1000"},
                ]
            if oid == "DEV2_ADT_LAN":
                return [{"groupName": "Default", "IPAddress": "192.168.1.1"}]
            if oid == "DEV2_DHCPV4_SERVER_POOL":
                return [{"stack": "1,0,0,0,0,0"}]
            return []

    report = run_compatibility_probe(
        "192.168.1.1",
        username="admin",
        password="pw",
        client_factory=PartialTpLinkClient,
    )
    feas = report["feasibility"]
    assert feas["overall"] == "partial_support"
    assert feas["features"]["backup_decrypt"]["status"] == "unsupported"
    assert feas["features"]["remote_access_toggles"]["status"] == "partial"
    assert (
        report["authenticated"]["oids"]["DEV2_DEV_INFO"]["fields"]["X_TP_ProductID"]
        == "0x40981e99"
    )


def test_probe_non_tplink_router_unauthenticated() -> None:
    class FakeNonTpHttp:
        def get(self, path: str) -> Any:
            if path == "/":
                return SimpleNamespace(
                    status_code=200,
                    headers={"server": "ZTE-Web", "location": ""},
                    text="<html><head><title>ZTE F6600P</title></head><body></body></html>",
                )
            return SimpleNamespace(status_code=404, headers={}, text="")

        def post(self, path: str, content: bytes = b"", headers: Any = None) -> Any:
            _ = (path, content, headers)
            return SimpleNamespace(status_code=404, headers={}, text="Not Found")

    report = run_compatibility_probe("192.168.1.1", http_client=FakeNonTpHttp())
    assert report["feasibility"]["overall"] == "unsupported_platform"
    assert report["feasibility"]["features"]["gdpr_api"]["status"] == "unsupported"
    assert "zte" in report["unauthenticated"]["vendor_hints"]


def test_probe_redacts_all_canary_secrets_and_identifiers() -> None:
    canary_xml = (
        '<?xml version="1.0"?>'
        "<DslCpeConfig>"
        "<Users>"
        '<User instance=1><Username val="admin" /><Password val="CANARY_ADMIN_PW" /></User>'
        '<User instance=2><Username val="user" /><Password val="CANARY_USER_PW" /></User>'
        "</Users>"
        '<WANPPPConnection><Username val="CANARY_PPPOE_USER" /><Password val="CANARY_PPPOE_PW" /></WANPPPConnection>'
        '<X_TP_GponAuth><SN val="CANARY_GPON_SN" /><Password val="CANARY_GPON_PW" /></X_TP_GponAuth>'
        '<Line><SIP><AuthUsername val="CANARY_SIP_PHONE" /><AuthPassword val="CANARY_SIP_PW" /></SIP></Line>'
        "</DslCpeConfig>"
    )
    backup_bytes = build_mock_backup_bytes(canary_xml)

    class CanaryClient:
        def __init__(self, host: str, timeout: float) -> None:
            _ = (host, timeout)
            self.username = ""

        def login(self, username: str, password: str) -> None:
            _ = password
            self.username = username

        def close(self) -> None:
            return None

        def fetch_oid_flags(self) -> dict[str, str]:
            return {
                "INCLUDE_WPB_ETH_PORT_MAP": "LAN1_LAN2_LAN3_LAN4_WAN/LAN5",
                "SECRET_VENDOR_TOKEN": "CANARY_SECRET_FLAG",
            }

        def download_raw(self, path: str) -> bytes:
            _ = path
            return backup_bytes

        def dm_get(self, oid: str) -> dict[str, Any]:
            if oid == "DEV2_DEV_INFO":
                return {
                    "modelName": "XGB430v Pro",
                    "softwareVersion": "0.2.0 3.2.1 Build 250808",
                    "serialNumber": "CANARY_GPON_SN",
                    "macAddress": "AA:BB:CC:DD:EE:FF",
                }
            if oid == "DEV2_MANAGEMENT_SERVER":
                return {"enableCWMP": "1", "URL": "https://203.0.113.42/acs"}
            if oid == "DEV2_GPON_AUTH":
                return {"oltMode": "GPON", "gponSn": "CANARY_GPON_SN"}
            return {}

        def dm_get_list(self, oid: str) -> list[dict[str, Any]]:
            if oid == "DEV2_ADT_WAN":
                return [
                    {
                        "accessMode": "PON",
                        "connType": "PPPoE",
                        "serviceType": "Internet",
                        "vlanID": "20",
                        "PPPUsername": "CANARY_PPPOE_USER",
                        "PPPPassword": "CANARY_PPPOE_PW",
                        "externalIPAddress": "203.0.113.42",
                        "MACAddress": "AA:BB:CC:DD:EE:FF",
                    }
                ]
            if oid == "DEV2_ADT_LAN":
                return [{"groupName": "Default", "IPAddress": "192.168.1.1"}]
            return []

    report = run_compatibility_probe(
        "192.168.1.1",
        username="user",
        password="CANARY_USER_PW",
        client_factory=CanaryClient,
    )
    json_blob = json.dumps(report)
    md_blob = render_markdown_report(report)
    for secret in (
        "CANARY_ADMIN_PW",
        "CANARY_USER_PW",
        "CANARY_PPPOE_USER",
        "CANARY_PPPOE_PW",
        "CANARY_SIP_PHONE",
        "CANARY_SIP_PW",
        "CANARY_GPON_SN",
        "CANARY_GPON_PW",
        "CANARY_SECRET_FLAG",
        "AA:BB:CC:DD:EE:FF",
        "203.0.113.42",
    ):
        assert secret not in json_blob
        assert secret not in md_blob


def test_cli_probe_mock_json_and_markdown_out(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    rc_json = cli.main(["probe", "--mock", "--json"])
    assert rc_json == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["feasibility"]["overall"] == "verified_exact"

    out_md = tmp_path / "probe-report.md"
    rc_md = cli.main(["probe", "--mock", "--out", str(out_md)])
    assert rc_md == 0
    capsys.readouterr()
    text = out_md.read_text(encoding="utf-8")
    assert "# RouterReclaim Compatibility Report" in text
    assert "`verified_exact`" in text


def test_probe_gui_assets_controller_and_launcher(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    assert "webview" not in sys.modules

    assets = resolve_probe_assets_dir()
    css = (assets / "styles.css").read_text(encoding="utf-8")
    js = (assets / "app.js").read_text(encoding="utf-8")
    assert "border-radius: 999px" not in css
    assert "innerHTML" not in js

    mac_html = build_probe_html_document(assets, platform="darwin")
    win_html = build_probe_html_document(assets, platform="win32")
    assert '<html lang="en" class="platform-darwin">' in mac_html
    assert 'class="platform-darwin"' not in win_html

    # Controller API parity with probe_assets/app.js
    api_calls = set(re.findall(r'callApi\(\s*["\']([a-zA-Z0-9_]+)["\']', js))
    controller_methods = {
        name
        for name, _ in inspect.getmembers(ProbeGuiController, predicate=inspect.isfunction)
        if not name.startswith("_")
    }
    assert api_calls == controller_methods

    node = shutil.which("node")
    if node:
        proc = subprocess.run(
            [node, "--check", str(PROBE_ASSETS_DIR / "app.js")],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr

    # Controller end-to-end with mock router + save dialogs
    factory, mock_host = create_mock_client_factory("exposed")
    save_target: dict[str, Path | None] = {"path": None}
    dialogs = SimpleNamespace(
        open_file=lambda *_a, **_kw: None,
        save_file=lambda *_a, **_kw: save_target["path"],
    )
    ctrl = ProbeGuiController(
        client_factory=factory,
        discover_fn=lambda: mock_host,
        dialog_provider=dialogs,
        mock_mode=True,
    )
    boot = ctrl.bootstrap()
    assert boot == {
        "ok": True,
        "discovered_host": "192.168.1.1",
        "mock_mode": True,
        "upload_enabled": False,
    }
    assert ctrl.discover()["discovered_host"] == "192.168.1.1"
    assert ctrl.save_report("markdown")["ok"] is False

    res = ctrl.run_probe("", "auto", "any-pw")
    assert res["ok"] is True
    assert res["report"]["feasibility"]["overall"] == "verified_exact"
    assert res["bundle_info"]["web_asset_count"] == 4
    assert res["bundle_info"]["has_raw_backup"] is True
    assert res["bundle_info"]["has_redacted_xml"] is True

    save_target["path"] = None
    assert ctrl.save_report("zip", False) == {"ok": True, "cancelled": True}

    zip_path = tmp_path / "ui-bundle.zip"
    save_target["path"] = zip_path
    assert ctrl.save_report("zip", False) == {"ok": True, "path": str(zip_path)}
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        assert "report.md" in names
        assert "report.json" in names
        assert "probe.log" in names
        assert "backup_meta.json" in names
        assert "backup_redacted.xml" in names
        assert "web_assets/js/oid_str.js" in names
        assert not any(n.startswith("raw/") for n in names)

    zip_raw_path = tmp_path / "ui-bundle-raw.zip"
    save_target["path"] = zip_raw_path
    assert ctrl.save_report("zip", True) == {"ok": True, "path": str(zip_raw_path)}
    with zipfile.ZipFile(zip_raw_path) as zf:
        assert any(n.startswith("raw/") and n.endswith("_backupcfg.bin") for n in zf.namelist())
    if os.name == "posix":
        assert (zip_raw_path.stat().st_mode & 0o777) == 0o600

    md_path = tmp_path / "ui-report.md"
    save_target["path"] = md_path
    assert ctrl.save_report("markdown") == {"ok": True, "path": str(md_path)}
    assert "# RouterReclaim Compatibility Report" in md_path.read_text(encoding="utf-8")

    json_path = tmp_path / "ui-report.json"
    save_target["path"] = json_path
    assert ctrl.save_report("json") == {"ok": True, "path": str(json_path)}
    assert json.loads(json_path.read_text(encoding="utf-8"))["feasibility"]["overall"] == "verified_exact"

    # --dump-html works without pywebview
    monkeypatch.setitem(sys.modules, "webview", None)
    assert probe_gui.main(["--dump-html"]) == 0
    assert "RouterReclaim Probe" in capsys.readouterr().out

    # --mock launches window cleanly with fake pywebview
    created: dict[str, Any] = {}
    fake_webview = SimpleNamespace(
        FileDialog=SimpleNamespace(OPEN=10, SAVE=20),
        create_window=lambda **kw: created.update(kw) or SimpleNamespace(native=None),
        start=lambda **_kw: None,
    )
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    monkeypatch.delenv("ROUTERRECLAIM_DEBUG", raising=False)
    assert probe_gui.main(["--mock"]) == 0
    assert created["title"] == "RouterReclaim Probe [MOCK]"


def test_redact_backup_xml_and_zip_bundle_scrubs_secrets(tmp_path: Path) -> None:
    canary_xml = (
        '<?xml version="1.0"?>'
        "<DslCpeConfig>"
        '<LANIPv4 val="192.168.1.1" />'
        '<ExternalIP val="203.0.113.42" />'
        '<IPv6Addr val="2001:db8::42" />'
        '<Contact val="owner@example.com" />'
        '<WLAN><SSID val="HomeWiFi-Private" /></WLAN>'
        "<Users>"
        '<User instance=1><Username val="admin" /><Password val="CANARY_ADMIN_PW" /></User>'
        '<User instance=2><Username val="user" /><Password val="CANARY_USER_PW" /></User>'
        "</Users>"
        '<WANPPPConnection><ConnectionType val="PPPoE" /><VLANID val="20" /><Enable val="1" /><Username val="CANARY_PPPOE_USER" /><Password val="CANARY_PPPOE_PW" /></WANPPPConnection>'
        '<X_TP_GponAuth><SN val="CANARY_GPON_SN" /><Password val="CANARY_GPON_PW" /></X_TP_GponAuth>'
        '<Line><SIP><AuthUsername val="CANARY_SIP_PHONE" /><AuthPassword val="CANARY_SIP_PW" /></SIP></Line>'
        '<MACAddress val="AA:BB:CC:DD:EE:FF" />'
        "</DslCpeConfig>"
    )
    redacted_xml = redact_backup_xml(canary_xml)
    assert "<DslCpeConfig>" in redacted_xml
    assert "<WANPPPConnection>" in redacted_xml
    assert "<X_TP_GponAuth>" in redacted_xml
    assert 'val="PPPoE"' in redacted_xml
    assert 'val="20"' in redacted_xml
    assert 'val="1"' in redacted_xml
    for secret in (
        "192.168.1.1",
        "203.0.113.42",
        "2001:db8::42",
        "owner@example.com",
        "HomeWiFi-Private",
        '"admin"',
        '"user"',
        "CANARY_ADMIN_PW",
        "CANARY_USER_PW",
        "CANARY_PPPOE_USER",
        "CANARY_PPPOE_PW",
        "CANARY_GPON_SN",
        "CANARY_GPON_PW",
        "CANARY_SIP_PHONE",
        "CANARY_SIP_PW",
        "AA:BB:CC:DD:EE:FF",
    ):
        assert secret not in redacted_xml

    assert _redact_text("connect user='alice' from 192.168.1.9 / 2001:db8::1 / me@example.org") == (
        "connect user=[REDACTED] from [IP] / [IPV6] / [EMAIL]"
    )

    backup_bytes = build_mock_backup_bytes(canary_xml)

    class CanaryBundleClient:
        def __init__(self, host: str, timeout: float) -> None:
            _ = (host, timeout)
            self.username = ""

        def login(self, username: str, password: str) -> None:
            _ = password
            self.username = username

        def close(self) -> None:
            return None

        def fetch_oid_flags(self) -> dict[str, str]:
            return {"INCLUDE_WPB_ETH_PORT_MAP": "LAN1_LAN2_LAN3_LAN4_WAN/LAN5"}

        def download_raw(self, path: str) -> bytes:
            if path.endswith("_backupcfg.bin"):
                return backup_bytes
            if path == "/js/oid_str.js":
                return b'var INCLUDE_WPB_ETH_PORT_MAP = "LAN1_LAN2_LAN3_LAN4_WAN/LAN5";'
            raise RouterError("404")

        def dm_get(self, oid: str) -> dict[str, Any]:
            if oid == "DEV2_DEV_INFO":
                return {"modelName": "XGB430v Pro", "softwareVersion": "0.2.0 Build 250808"}
            return {}

        def dm_get_list(self, oid: str) -> list[dict[str, Any]]:
            _ = oid
            return []

    bundle = run_compatibility_probe_bundle(
        "192.168.1.1",
        username="alice",
        password="CANARY_USER_PW",
        client_factory=CanaryBundleClient,
    )
    assert bundle.report["authenticated"]["auth"]["login_user_used"] == "custom"
    default_zip = tmp_path / "safe.zip"
    write_probe_zip(bundle, default_zip, include_raw_backup=False)
    with zipfile.ZipFile(default_zip) as zf:
        names = set(zf.namelist())
        assert {"report.md", "report.json", "probe.log", "backup_meta.json", "backup_redacted.xml", "web_assets/js/oid_str.js"} <= names
        assert not any(n.startswith("raw/") for n in names)
        for member in names:
            blob = zf.read(member).decode("utf-8", errors="ignore")
            for secret in (
                "alice",
                "192.168.1.1",
                "CANARY_ADMIN_PW",
                "CANARY_USER_PW",
                "CANARY_PPPOE_USER",
                "CANARY_PPPOE_PW",
                "CANARY_GPON_SN",
                "CANARY_GPON_PW",
                "CANARY_SIP_PHONE",
                "CANARY_SIP_PW",
                "AA:BB:CC:DD:EE:FF",
                "203.0.113.42",
            ):
                assert secret not in blob

    raw_zip = tmp_path / "with-raw.zip"
    write_probe_zip(bundle, raw_zip, include_raw_backup=True)
    with zipfile.ZipFile(raw_zip) as zf:
        raw_members = [n for n in zf.namelist() if n.startswith("raw/")]
        assert len(raw_members) == 1
        assert zf.read(raw_members[0]) == backup_bytes
    if os.name == "posix":
        assert (raw_zip.stat().st_mode & 0o777) == 0o600


def test_cli_probe_zip_bundle_with_and_without_raw_backup(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    safe_zip = tmp_path / "bundle.zip"
    assert cli.main(["probe", "--mock", "--out", str(safe_zip)]) == 0
    capsys.readouterr()
    with zipfile.ZipFile(safe_zip) as zf:
        names = set(zf.namelist())
        assert "report.md" in names
        assert "web_assets/js/proxy.js" in names
        assert not any(n.startswith("raw/") for n in names)

    raw_zip = tmp_path / "bundle-raw.zip"
    assert cli.main(["probe", "--mock", "--out", str(raw_zip), "--include-raw-backup"]) == 0
    capsys.readouterr()
    with zipfile.ZipFile(raw_zip) as zf:
        assert any(n.startswith("raw/") and n.endswith("_backupcfg.bin") for n in zf.namelist())


def test_client_login_failure_preserves_encryptor_and_logout_clears_cookies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = XGB430vClient("192.168.1.1", timeout=2.0)
    try:
        client.encryptor.set_rsa_key("BEEA" * 32, "010001")
        client.encryptor.set_seq("42")
        client.encryptor.set_hash("user", "pw")
        orig_enc = client.encryptor
        orig_nn = orig_enc.nn
        orig_ee = orig_enc.ee
        orig_hash = orig_enc.hash_hex

        client._logged_in = True
        client.token = "tok-1"
        client._http.cookies.set("JSESSIONID", "abc123")

        def _failing_params() -> dict[str, str]:
            raise RouterError("busy")

        monkeypatch.setattr(client, "_fetch_gdpr_params", _failing_params)
        with pytest.raises(RouterError, match="busy"):
            client.login("admin", "other")

        assert client.encryptor is orig_enc
        assert client.encryptor.nn == orig_nn
        assert client.encryptor.ee == orig_ee
        assert client.encryptor.hash_hex == orig_hash
        assert client._logged_in is True

        monkeypatch.setattr(client, "dm_cgi", lambda _path, data=None: "$.ret=0;")
        client.logout()
        assert client._logged_in is False
        assert client.token == ""
        assert len(client._http.cookies) == 0
    finally:
        client._logged_in = False
        client.close()


def test_probe_elevation_logs_out_first_and_recovers_user_session_on_failure() -> None:
    backup_xml = (
        '<?xml version="1.0"?><DslCpeConfig><Users>'
        '<User instance=1><Username val="admin" /><Password val="adm-pw" /></User>'
        "</Users></DslCpeConfig>"
    )
    backup_bytes = build_mock_backup_bytes(backup_xml)
    events: list[str] = []

    class ElevationRecoveryClient:
        def __init__(self) -> None:
            self.logged_in_user = ""

        def login(self, username: str, password: str) -> None:
            _ = password
            events.append(f"login:{username}")
            if username == "admin":
                raise AuthError("Admin elevation rejected")
            self.logged_in_user = username

        def logout(self) -> None:
            events.append(f"logout:{self.logged_in_user}")
            self.logged_in_user = ""

        def fetch_oid_flags(self) -> dict[str, str]:
            return {}

        def download_raw(self, path: str) -> bytes:
            if path.endswith("_backupcfg.bin"):
                return backup_bytes
            raise RouterError("404")

        def dm_get(self, oid: str) -> dict[str, Any]:
            if not self.logged_in_user:
                raise RuntimeError("RSA public key (nn/ee) not set")
            if oid == "DEV2_DEV_INFO":
                return {"modelName": "XGB430v Pro"}
            return {}

        def dm_get_list(self, oid: str) -> list[dict[str, Any]]:
            _ = oid
            if not self.logged_in_user:
                raise RuntimeError("RSA public key (nn/ee) not set")
            return []

    client = ElevationRecoveryClient()
    result = probe_authenticated(client, username="user", password="user-pw")
    assert events == ["login:user", "logout:user", "login:admin", "login:user"]
    assert result["auth"]["login_ok"] is True
    assert result["auth"]["admin_elevation_ok"] is False
    assert "Admin elevation rejected" in result["auth"]["elevation_error"]
    assert result["oids"]["DEV2_DEV_INFO"]["fields"]["modelName"] == "XGB430v Pro"


def test_probe_verdict_needs_auth_and_auth_failed() -> None:
    class FakeGdprHttp:
        def get(self, path: str) -> Any:
            if path == "/":
                return SimpleNamespace(
                    status_code=200,
                    headers={"server": "", "location": ""},
                    text="<html><head><title></title></head><body></body></html>",
                )
            return SimpleNamespace(status_code=404, headers={}, text="")

        def post(self, path: str, content: bytes = b"", headers: Any = None) -> Any:
            _ = (content, headers)
            if path == "/cgi/getGDPRParm":
                return SimpleNamespace(
                    status_code=200,
                    headers={},
                    text='var ee="010001";\nvar nn="' + ("AA" * 64) + '";\nvar seq="123";\n$.ret=0;',
                )
            if path == "/cgi/getBusy":
                return SimpleNamespace(status_code=200, headers={}, text="var isBusy=0;")
            return SimpleNamespace(status_code=404, headers={}, text="")

    no_auth = run_compatibility_probe("192.168.1.1", http_client=FakeGdprHttp())
    assert no_auth["feasibility"]["overall"] == "needs_auth"
    assert "Login required" in render_markdown_report(no_auth)

    class FailingLoginClient:
        def __init__(self, host: str, timeout: float) -> None:
            _ = (host, timeout)

        def login(self, username: str, password: str) -> None:
            _ = (username, password)
            raise AuthError("Incorrect username or password (error 71233)")

        def close(self) -> None:
            return None

    bad_auth = run_compatibility_probe(
        "192.168.1.1",
        username="user",
        password="wrong",
        http_client=FakeGdprHttp(),
        client_factory=FailingLoginClient,
    )
    assert bad_auth["feasibility"]["overall"] == "auth_failed"


def test_probe_normalizes_relative_script_paths_and_captures_web_assets() -> None:
    class RelativeScriptsHttp:
        def get(self, path: str) -> Any:
            if path == "/":
                return SimpleNamespace(
                    status_code=200,
                    headers={"server": "", "location": ""},
                    text=(
                        "<html><head>"
                        '<script src="../js/tpEncrypt.js"></script>'
                        '<script src="../js/gdprProxy.js"></script>'
                        '<script src="https://evil.example/external.js"></script>'
                        "</head><body></body></html>"
                    ),
                )
            if path == "/js/tpEncrypt.js":
                return SimpleNamespace(status_code=200, headers={}, content=b"// tpEncrypt", text="// tpEncrypt")
            if path == "/js/gdprProxy.js":
                return SimpleNamespace(status_code=200, headers={}, content=b"// gdprProxy", text="// gdprProxy")
            return SimpleNamespace(status_code=404, headers={}, text="")

        def post(self, path: str, content: bytes = b"", headers: Any = None) -> Any:
            _ = (content, headers)
            if path == "/cgi/getGDPRParm":
                return SimpleNamespace(
                    status_code=200,
                    headers={},
                    text='var ee="010001";\nvar nn="' + ("AA" * 64) + '";\nvar seq="123";',
                )
            return SimpleNamespace(status_code=404, headers={}, text="")

    bundle = run_compatibility_probe_bundle("192.168.1.1", http_client=RelativeScriptsHttp())
    assert bundle.report["unauthenticated"]["root"]["scripts"] == [
        "/js/tpEncrypt.js",
        "/js/gdprProxy.js",
    ]
    assert {"index.html", "js/tpEncrypt.js", "js/gdprProxy.js"} <= set(bundle.web_assets.keys())


def test_probe_ui_assets_copy_fallback_and_webkit_user_select() -> None:
    js = (PROBE_ASSETS_DIR / "app.js").read_text(encoding="utf-8")
    css = (PROBE_ASSETS_DIR / "styles.css").read_text(encoding="utf-8")
    assert 'execCommand("copy")' in js
    assert "Save Markdown" not in js
    assert "-webkit-user-select: none;" in css


def test_upload_probe_bundle_strips_raw_backup_and_validates_response() -> None:
    factory, _ = create_mock_client_factory("exposed")
    bundle = run_compatibility_probe_bundle(
        "192.168.1.1",
        username="user",
        password="pw",
        client_factory=factory,
    )
    assert bundle.raw_backup_bytes is not None

    captured: dict[str, Any] = {}

    class FakeUploadHttp:
        def post(self, url: str, content: bytes, headers: dict[str, str]) -> Any:
            captured["url"] = url
            captured["content"] = content
            captured["headers"] = headers
            return SimpleNamespace(
                status_code=201,
                json=lambda: {"ok": True, "report_id": "PRB-9F2A11C0"},
            )

    res = upload_probe_bundle(
        bundle,
        "https://probe.example/v1/submit",
        http_client=FakeUploadHttp(),
    )
    assert res == {"ok": True, "report_id": "PRB-9F2A11C0"}
    assert captured["url"] == "https://probe.example/v1/submit"
    assert captured["headers"]["X-Probe-Client"] == "routerreclaim-probe"
    with zipfile.ZipFile(io.BytesIO(captured["content"])) as zf:
        names = set(zf.namelist())
        assert "report.json" in names
        assert not any(n.startswith("raw/") or n.endswith("_backupcfg.bin") for n in names)

    class FailingUploadHttp:
        def post(self, url: str, content: bytes, headers: dict[str, str]) -> Any:
            _ = (url, content, headers)
            return SimpleNamespace(status_code=503, json=dict)

    with pytest.raises(RuntimeError, match="HTTP 503"):
        upload_probe_bundle(
            bundle,
            "https://probe.example/v1/submit",
            http_client=FailingUploadHttp(),
        )


def test_probe_controller_upload_resolution_and_upload_report(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    cfg_dir = tmp_path / "assets"
    cfg_dir.mkdir()
    (cfg_dir / "upload_config.json").write_text(
        json.dumps({"upload_url": "https://probe.example/v1/submit"}),
        encoding="utf-8",
    )
    monkeypatch.delenv("ROUTERRECLAIM_PROBE_UPLOAD_URL", raising=False)
    assert _resolve_upload_url(assets_dir=cfg_dir) == "https://probe.example/v1/submit"
    assert _resolve_upload_url("http://insecure.example/v1/submit", assets_dir=cfg_dir) == (
        "https://probe.example/v1/submit"
    )
    assert _resolve_upload_url("http://127.0.0.1:8096/v1/submit") == (
        "http://127.0.0.1:8096/v1/submit"
    )

    factory, mock_host = create_mock_client_factory("exposed")
    ctrl_disabled = ProbeGuiController(
        client_factory=factory,
        discover_fn=lambda: mock_host,
        mock_mode=True,
        upload_url="",
    )
    assert ctrl_disabled.bootstrap()["upload_enabled"] is False
    ctrl_disabled.run_probe("", "auto", "any-pw")
    assert ctrl_disabled.upload_report()["ok"] is False

    ctrl_enabled = ProbeGuiController(
        client_factory=factory,
        discover_fn=lambda: mock_host,
        mock_mode=True,
        upload_url="https://probe.example/v1/submit",
    )
    assert ctrl_enabled.bootstrap()["upload_enabled"] is True
    assert ctrl_enabled.upload_report()["ok"] is False  # no probe run yet
    ctrl_enabled.run_probe("", "auto", "any-pw")
    monkeypatch.setattr(
        "xgb430v_bridge.probe_gui.upload_probe_bundle",
        lambda _bundle, url: {"ok": True, "report_id": "PRB-1234ABCD", "url": url},
    )
    assert ctrl_enabled.upload_report() == {"ok": True, "report_id": "PRB-1234ABCD"}
