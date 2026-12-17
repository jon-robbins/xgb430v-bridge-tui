"""PyWebView desktop launcher for RouterReclaim."""

from __future__ import annotations

import ctypes
import sys
from importlib import resources
from pathlib import Path
from typing import Any

from xgb430v_bridge.gui_api import GuiController

WEBVIEW2_URL = "https://developer.microsoft.com/en-us/microsoft-edge/webview2/"


def resolve_assets_dir() -> Path:
    """Locate the bundled RouterReclaim HTML/CSS/JS assets directory."""
    local_dir = Path(__file__).resolve().parent / "gui_assets"
    if local_dir.is_dir():
        return local_dir

    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        frozen_dir = Path(meipass) / "xgb430v_bridge" / "gui_assets"
        if frozen_dir.is_dir():
            return frozen_dir

    pkg_dir = Path(str(resources.files("xgb430v_bridge").joinpath("gui_assets")))
    if pkg_dir.is_dir():
        return pkg_dir

    raise FileNotFoundError(f"RouterReclaim GUI assets directory not found (checked {local_dir})")


def build_html_document(assets_dir: Path | None = None) -> str:
    """Assemble the self-contained RouterReclaim HTML document with inline CSS and JS."""
    root = assets_dir if assets_dir is not None else resolve_assets_dir()
    html = (root / "index.html").read_text(encoding="utf-8")
    css = (root / "styles.css").read_text(encoding="utf-8")
    js = (root / "app.js").read_text(encoding="utf-8")
    return html.replace("/*__INLINE_CSS__*/", css, 1).replace("/*__INLINE_JS__*/", js, 1)


def normalize_dialog_result(result: Any) -> Path | None:
    """Normalise PyWebView file dialog return values across macOS, Windows, and Linux."""
    if not result:
        return None
    selected = result[0] if isinstance(result, (list, tuple)) else result
    if not selected:
        return None
    return Path(selected)


class PyWebViewDialogProvider:
    """Native OS file dialog adapter backed by a PyWebView window."""

    def __init__(self, webview_module: Any) -> None:
        self._webview = webview_module
        self.window: Any = None

    def _dialog_type(self, kind: str) -> Any:
        file_dialog = getattr(self._webview, "FileDialog", None)
        if file_dialog is not None and hasattr(file_dialog, kind):
            return getattr(file_dialog, kind)
        legacy_attr = f"{kind}_DIALOG"
        if hasattr(self._webview, legacy_attr):
            return getattr(self._webview, legacy_attr)
        raise AttributeError(f"PyWebView module has neither FileDialog.{kind} nor {legacy_attr}")

    def open_file(self, title: str, file_types: tuple[str, ...]) -> Path | None:
        """Open a single-file selection dialog and return the chosen path or None."""
        _ = title
        if self.window is None:
            return None
        result = self.window.create_file_dialog(
            self._dialog_type("OPEN"),
            allow_multiple=False,
            file_types=file_types,
        )
        return normalize_dialog_result(result)

    def save_file(
        self,
        title: str,
        default_name: str,
        file_types: tuple[str, ...],
    ) -> Path | None:
        """Open a save-file dialog with a default filename and return the path or None."""
        _ = title
        if self.window is None:
            return None
        result = self.window.create_file_dialog(
            self._dialog_type("SAVE"),
            save_filename=default_name,
            file_types=file_types,
        )
        return normalize_dialog_result(result)


def _show_windows_error(title: str, message: str) -> None:
    """Display a native Windows error dialog via MessageBoxW when available."""
    windll = getattr(ctypes, "windll", None)
    if windll is None:
        return
    windll.user32.MessageBoxW(0, message, title, 0x10)


def main(argv: list[str] | None = None) -> int:
    """Launch the RouterReclaim desktop GUI window."""
    _ = argv
    try:
        import webview
    except ImportError as exc:
        message = (
            "RouterReclaim GUI requires pywebview. "
            "Install the optional GUI extra with: pip install 'xgb430v-bridge-tui[gui]'"
        )
        print(f"{message} ({exc})", file=sys.stderr)
        if sys.platform == "win32":
            _show_windows_error("RouterReclaim — Missing Dependency", message)
        return 1

    html_doc = build_html_document()
    dialogs = PyWebViewDialogProvider(webview)
    controller = GuiController(dialog_provider=dialogs)

    try:
        window = webview.create_window(
            title="RouterReclaim",
            html=html_doc,
            js_api=controller,
            width=960,
            height=640,
            min_size=(860, 580),
            resizable=True,
            text_select=True,
        )
        dialogs.window = window
        webview.start(debug=False)
    except Exception as exc:  # noqa: BLE001 - top-level GUI boundary catches WebView backend errors
        if sys.platform == "win32":
            _show_windows_error(
                "RouterReclaim — WebView2 Runtime Required",
                (
                    "RouterReclaim could not start the desktop window.\n\n"
                    "On Windows, Microsoft Edge WebView2 Runtime is required.\n"
                    f"Download it from:\n{WEBVIEW2_URL}\n\n"
                    f"Details: {exc}"
                ),
            )
        else:
            print(f"RouterReclaim failed to start: {exc}", file=sys.stderr)
        return 1
    finally:
        controller.disconnect()

    return 0


if __name__ == "__main__":
    sys.exit(main())
