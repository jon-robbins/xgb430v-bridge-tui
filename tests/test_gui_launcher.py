"""Tests for RouterReclaim GUI launcher HTML assembly, resource lookup, and dialog helpers."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from xgb430v_bridge.gui import (
    WEBVIEW2_URL,
    PyWebViewDialogProvider,
    _show_windows_error,
    build_html_document,
    main,
    normalize_dialog_result,
    resolve_assets_dir,
)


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
