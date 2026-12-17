"""Tests for RouterReclaim GUI launcher HTML assembly, resource lookup, and dialog helpers."""

from __future__ import annotations

import ctypes
import logging
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from xgb430v_bridge.backup import decrypt_backup, extract_credentials
from xgb430v_bridge.client import _redact_payload
from xgb430v_bridge.gui import (
    WEBVIEW2_URL,
    PyWebViewDialogProvider,
    _configure_macos_unified_titlebar,
    _show_windows_error,
    build_html_document,
    main,
    normalize_dialog_result,
    resolve_assets_dir,
)


@pytest.fixture(autouse=True)
def _clean_debug_env_and_logger(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Keep ROUTERRECLAIM_DEBUG and package logger state isolated across launcher tests."""
    monkeypatch.delenv("ROUTERRECLAIM_DEBUG", raising=False)
    pkg_logger = logging.getLogger("xgb430v_bridge")
    prev_level = pkg_logger.level
    prev_handlers = list(pkg_logger.handlers)
    yield
    pkg_logger.setLevel(prev_level)
    pkg_logger.handlers = prev_handlers


def test_gui_module_does_not_import_webview_at_import_time() -> None:
    assert "webview" not in sys.modules


def test_resolve_assets_dir_and_build_html_document() -> None:
    assets = resolve_assets_dir()
    assert (assets / "index.html").is_file()

    html = build_html_document(assets)
    assert "/*__INLINE_CSS__*/" not in html
    assert "/*__INLINE_JS__*/" not in html
    assert "RouterReclaim" in html
    assert "window.pywebview" in html
    assert build_html_document() == html


def test_normalize_dialog_result_handles_macos_and_windows_shapes() -> None:
    assert normalize_dialog_result(None) is None
    assert normalize_dialog_result("") is None
    assert normalize_dialog_result([]) is None
    assert normalize_dialog_result(()) is None
    assert normalize_dialog_result("/tmp/a.bin") == Path("/tmp/a.bin")
    assert normalize_dialog_result(["/tmp/b.bin"]) == Path("/tmp/b.bin")
    assert normalize_dialog_result(("/tmp/c.bin",)) == Path("/tmp/c.bin")


def test_pywebview_dialog_provider_supports_v6_and_v5_constants() -> None:
    class FakeWindow:
        def __init__(self, return_value: Any) -> None:
            self.return_value = return_value
            self.calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

        def create_file_dialog(self, *args: Any, **kwargs: Any) -> Any:
            self.calls.append((args, kwargs))
            return self.return_value

    # PyWebView v6 FileDialog enum
    v6_mod = SimpleNamespace(FileDialog=SimpleNamespace(OPEN="v6-open", SAVE="v6-save"))
    v6_provider = PyWebViewDialogProvider(v6_mod)
    assert v6_provider.open_file("Open", ("*.bin",)) is None

    v6_win = FakeWindow(["/tmp/backup.bin"])
    v6_provider.window = v6_win
    assert v6_provider.open_file("Open", ("Router Backup (*.bin)",)) == Path("/tmp/backup.bin")
    assert v6_win.calls[-1][0] == ("v6-open",)
    assert v6_win.calls[-1][1]["file_types"] == ("Router Backup (*.bin)",)

    v6_win.return_value = "/tmp/saved.xml"
    assert v6_provider.save_file("Save", "out.xml", ("XML (*.xml)",)) == Path("/tmp/saved.xml")
    assert v6_win.calls[-1][0] == ("v6-save",)
    assert v6_win.calls[-1][1]["save_filename"] == "out.xml"
    assert v6_win.calls[-1][1]["file_types"] == ("XML (*.xml)",)

    # PyWebView v5 legacy module constants
    v5_mod = SimpleNamespace(OPEN_DIALOG="v5-open", SAVE_DIALOG="v5-save")
    v5_provider = PyWebViewDialogProvider(v5_mod)
    v5_win = FakeWindow(("/tmp/v5.bin",))
    v5_provider.window = v5_win
    assert v5_provider.open_file("Open", ("*.bin",)) == Path("/tmp/v5.bin")
    assert v5_win.calls[-1][0] == ("v5-open",)

    v5_win.return_value = ()
    assert v5_provider.save_file("Save", "out.bin", ("*.bin",)) is None
    assert v5_win.calls[-1][0] == ("v5-save",)


def test_main_returns_1_when_webview_is_missing(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setitem(sys.modules, "webview", None)
    monkeypatch.setattr(sys, "platform", "linux")

    rc = main([])
    captured = capsys.readouterr()
    assert rc == 1
    assert "pywebview" in captured.err.lower()


def test_main_launches_window_sets_dialogs_and_disconnects_on_exit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    created_kwargs: dict[str, Any] = {}
    start_kwargs: dict[str, Any] = {}
    fake_window = object()

    def fake_create_window(**kwargs: Any) -> Any:
        created_kwargs.update(kwargs)
        events.append("create_window")
        return fake_window

    def fake_start(**kwargs: Any) -> None:
        start_kwargs.update(kwargs)
        ctrl = created_kwargs["js_api"]
        assert ctrl._dialogs is not None
        assert ctrl._dialogs.window is fake_window
        events.append("start")

    fake_webview = SimpleNamespace(
        FileDialog=SimpleNamespace(OPEN=10, SAVE=20),
        create_window=fake_create_window,
        start=fake_start,
    )
    monkeypatch.setitem(sys.modules, "webview", fake_webview)

    disconnected: list[bool] = []
    from xgb430v_bridge.gui_api import GuiController

    orig_disconnect = GuiController.disconnect

    def spy_disconnect(self: GuiController) -> dict[str, Any]:
        disconnected.append(True)
        events.append("disconnect")
        return orig_disconnect(self)

    monkeypatch.setattr(GuiController, "disconnect", spy_disconnect)

    rc = main([])
    assert rc == 0
    assert events == ["create_window", "start", "disconnect"]
    assert disconnected == [True]
    assert created_kwargs["title"] == "RouterReclaim"
    assert created_kwargs["width"] == 960
    assert created_kwargs["height"] == 640
    assert created_kwargs["min_size"] == (860, 580)
    assert created_kwargs["resizable"] is True
    assert created_kwargs["text_select"] is True
    assert "/*__INLINE_CSS__*/" not in created_kwargs["html"]
    assert start_kwargs == {"debug": False}


def test_main_win32_exception_shows_webview2_messagebox_and_disconnects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    msgbox_calls: list[tuple[int, str, str, int]] = []

    def fake_message_box(hwnd: int, text: str, caption: str, flags: int) -> int:
        msgbox_calls.append((hwnd, text, caption, flags))
        return 1

    fake_windll = SimpleNamespace(user32=SimpleNamespace(MessageBoxW=fake_message_box))
    monkeypatch.setattr(ctypes, "windll", fake_windll, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")

    def failing_start(**_kwargs: Any) -> None:
        raise RuntimeError("WebView2 runtime missing")

    fake_webview = SimpleNamespace(
        FileDialog=SimpleNamespace(OPEN=10, SAVE=20),
        create_window=lambda **_kwargs: object(),
        start=failing_start,
    )
    monkeypatch.setitem(sys.modules, "webview", fake_webview)

    disconnected: list[bool] = []
    from xgb430v_bridge.gui_api import GuiController

    orig_disconnect = GuiController.disconnect

    def spy_disconnect(self: GuiController) -> dict[str, Any]:
        disconnected.append(True)
        return orig_disconnect(self)

    monkeypatch.setattr(GuiController, "disconnect", spy_disconnect)

    rc = main([])
    assert rc == 1
    assert disconnected == [True]
    assert len(msgbox_calls) == 1
    _hwnd, text, caption, flags = msgbox_calls[0]
    assert WEBVIEW2_URL in text
    assert "RouterReclaim" in caption
    assert flags == 0x10

    # Also exercise _show_windows_error directly
    _show_windows_error("Title", "Body")
    assert len(msgbox_calls) == 2


def _patch_fake_webview(monkeypatch: pytest.MonkeyPatch) -> tuple[dict[str, Any], dict[str, Any]]:
    created_kwargs: dict[str, Any] = {}
    start_kwargs: dict[str, Any] = {}

    def fake_create_window(**kwargs: Any) -> Any:
        created_kwargs.update(kwargs)
        return object()

    def fake_start(**kwargs: Any) -> None:
        start_kwargs.update(kwargs)

    fake_webview = SimpleNamespace(
        FileDialog=SimpleNamespace(OPEN=10, SAVE=20),
        create_window=fake_create_window,
        start=fake_start,
    )
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    return created_kwargs, start_kwargs


def test_debug_devtools_verbose_and_env_var_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    pkg_logger = logging.getLogger("xgb430v_bridge")

    # --debug enables both DevTools and DEBUG logging
    created, started = _patch_fake_webview(monkeypatch)
    assert main(["--debug"]) == 0
    assert started == {"debug": True}
    assert pkg_logger.level == logging.DEBUG
    assert "[DEBUG]" in created["title"]

    # Reset logger and test ROUTERRECLAIM_DEBUG=1
    pkg_logger.setLevel(logging.NOTSET)
    monkeypatch.setenv("ROUTERRECLAIM_DEBUG", "1")
    created, started = _patch_fake_webview(monkeypatch)
    assert main([]) == 0
    assert started == {"debug": True}
    assert pkg_logger.level == logging.DEBUG
    assert "[DEBUG]" in created["title"]

    # --devtools enables DevTools without DEBUG python logging
    monkeypatch.delenv("ROUTERRECLAIM_DEBUG", raising=False)
    pkg_logger.setLevel(logging.NOTSET)
    created, started = _patch_fake_webview(monkeypatch)
    assert main(["--devtools"]) == 0
    assert started == {"debug": True}
    assert pkg_logger.level != logging.DEBUG
    assert "[DEBUG]" in created["title"]

    # --verbose sets DEBUG python logging without opening DevTools
    pkg_logger.setLevel(logging.NOTSET)
    created, started = _patch_fake_webview(monkeypatch)
    assert main(["--verbose"]) == 0
    assert started == {"debug": False}
    assert pkg_logger.level == logging.DEBUG
    assert "[DEBUG]" in created["title"]


def test_host_and_lang_overrides_in_bootstrap(monkeypatch: pytest.MonkeyPatch) -> None:
    created, _started = _patch_fake_webview(monkeypatch)
    assert main(["--host", "192.168.200.1", "--lang", "es"]) == 0
    ctrl = created["js_api"]
    boot = ctrl.bootstrap()
    assert boot["ok"] is True
    assert boot["discovered_host"] == "192.168.200.1"
    assert boot["locale"]["lang"] == "es"


def test_mock_and_mock_state_end_to_end_controller(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    created, _started = _patch_fake_webview(monkeypatch)
    assert main(["--mock"]) == 0
    assert created["title"] == "RouterReclaim [MOCK]"

    ctrl = created["js_api"]
    boot = ctrl.bootstrap()
    assert boot["discovered_host"] == "192.168.1.1"

    conn = ctrl.connect("", "any-test-pw")
    assert conn["ok"] is True
    assert conn["initial_tab"] == "reclaim"
    assert conn["status"]["security"]["cwmp_enabled"] is True

    assert ctrl.set_cwmp(False)["status"]["security"]["cwmp_enabled"] is False
    assert ctrl.set_remote_service("remote_web", False)["status"]["security"]["remote_web_enabled"] is False
    assert ctrl.set_remote_service("telnet", False)["status"]["security"]["telnet_enabled"] is False
    assert ctrl.set_remote_service("ssh", True)["status"]["security"]["ssh_enabled"] is True

    bridged_res = ctrl.apply_bridge("ETH__4", "20", "0")
    assert bridged_res["ok"] is True
    assert bridged_res["status"]["mode"]["is_bridged"] is True

    reverted_res = ctrl.revert_bridge_mode("")
    assert reverted_res["ok"] is True
    assert reverted_res["status"]["mode"]["is_bridged"] is False

    rot = ctrl.rotate_admin_password("NewMockPass123!")
    assert rot["ok"] is True
    assert rot["status"]["security"]["admin_default_pwd"] is False

    # Test backup download + decrypt roundtrip via mock dialog save path
    save_file = tmp_path / "mock-backup.bin"
    ctrl._dialogs = SimpleNamespace(
        open_file=lambda *_a, **_kw: None,
        save_file=lambda *_a, **_kw: save_file,
    )
    saved = ctrl.save_backup()
    assert saved["ok"] is True
    creds = extract_credentials(decrypt_backup(save_file.read_bytes()))
    assert creds.pppoe[0].username == "demo001@digi"

    # Also test --mock-state bridged + --debug title tag
    created2, started2 = _patch_fake_webview(monkeypatch)
    assert main(["--mock-state", "bridged", "--debug"]) == 0
    assert created2["title"] == "RouterReclaim [MOCK · DEBUG]"
    assert started2 == {"debug": True}
    ctrl2 = created2["js_api"]
    assert ctrl2.bootstrap()["discovered_host"] == "192.168.200.1"
    conn2 = ctrl2.connect("", "any-pw")
    assert conn2["initial_tab"] == "overview"
    assert conn2["status"]["mode"]["is_bridged"] is True


def test_dump_html_to_stdout_and_file_without_webview(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.setitem(sys.modules, "webview", None)

    assert main(["--dump-html"]) == 0
    stdout_html = capsys.readouterr().out
    assert "RouterReclaim" in stdout_html
    assert "/*__INLINE_CSS__*/" not in stdout_html

    out_path = tmp_path / "bundle.html"
    assert main(["--dump-html", str(out_path)]) == 0
    assert out_path.read_text(encoding="utf-8") == stdout_html


def test_redact_payload_masks_secrets_only() -> None:
    redacted = _redact_payload(
        {
            "Passwd": "topsecret",
            "pwd": "123",
            "password": "abc",
            "TokenID": "tok-xyz",
            "secretKey": "k",
            "enableCWMP": "0",
            "vlanID": "20",
            "alias": "LAN5",
        }
    )
    assert redacted["Passwd"] == "***"
    assert redacted["pwd"] == "***"
    assert redacted["password"] == "***"
    assert redacted["TokenID"] == "***"
    assert redacted["secretKey"] == "***"
    assert redacted["enableCWMP"] == "0"
    assert redacted["vlanID"] == "20"
    assert redacted["alias"] == "LAN5"


def test_build_html_document_marks_darwin_only() -> None:
    assets = resolve_assets_dir()
    mac_html = build_html_document(assets, platform="darwin")
    win_html = build_html_document(assets, platform="win32")
    assert '<html lang="en" class="platform-darwin">' in mac_html
    assert 'class="platform-darwin"' not in win_html


def test_configure_macos_unified_titlebar_sets_transparent_full_size_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeContainer:
        def __init__(self) -> None:
            self.bg = None

        def setBackgroundColor_(self, color: Any) -> None:
            self.bg = color

    container = FakeContainer()

    class FakeNSWindow:
        def __init__(self) -> None:
            self.mask = 7
            self.transparent: bool | None = None
            self.title_visibility: int | None = None

        def styleMask(self) -> int:
            return self.mask

        def setStyleMask_(self, val: int) -> None:
            self.mask = val

        def setTitlebarAppearsTransparent_(self, flag: bool) -> None:
            self.transparent = flag

        def setTitleVisibility_(self, vis: int) -> None:
            self.title_visibility = vis

        def contentView(self) -> Any:
            return SimpleNamespace(
                superview=lambda: SimpleNamespace(
                    subviews=lambda: SimpleNamespace(lastObject=lambda: container)
                )
            )

    ns_win = FakeNSWindow()
    win = SimpleNamespace(native=ns_win)
    fake_appkit = SimpleNamespace(
        NSWindowStyleMaskFullSizeContentView=32768,
        NSWindowTitleHidden=1,
        NSColor=SimpleNamespace(clearColor=lambda: "CLEAR"),
    )
    monkeypatch.setitem(sys.modules, "AppKit", fake_appkit)

    monkeypatch.setattr(sys, "platform", "win32")
    _configure_macos_unified_titlebar(win)
    assert ns_win.transparent is None

    monkeypatch.setattr(sys, "platform", "darwin")
    _configure_macos_unified_titlebar(SimpleNamespace(native=None))
    _configure_macos_unified_titlebar(win)
    assert ns_win.mask == (7 | 32768)
    assert ns_win.transparent is True
    assert ns_win.title_visibility == 1
    assert container.bg == "CLEAR"
