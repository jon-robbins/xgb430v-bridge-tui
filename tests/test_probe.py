"""Tests for read-only router compatibility probe, privacy redaction, CLI, and Probe GUI."""

from __future__ import annotations

import inspect
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from xgb430v_bridge import cli, probe_gui
from xgb430v_bridge.client import RouterError
from xgb430v_bridge.gui_mock import build_mock_backup_bytes, create_mock_client_factory
from xgb430v_bridge.probe import FEATURE_LABELS, render_markdown_report, run_compatibility_probe
from xgb430v_bridge.probe_gui import (
    ProbeGuiController,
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
    assert boot == {"ok": True, "discovered_host": "192.168.1.1", "mock_mode": True}
    assert ctrl.discover()["discovered_host"] == "192.168.1.1"
    assert ctrl.save_report("markdown")["ok"] is False

    res = ctrl.run_probe("", "auto", "any-pw")
    assert res["ok"] is True
    assert res["report"]["feasibility"]["overall"] == "verified_exact"

    save_target["path"] = None
    assert ctrl.save_report("markdown") == {"ok": True, "cancelled": True}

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
