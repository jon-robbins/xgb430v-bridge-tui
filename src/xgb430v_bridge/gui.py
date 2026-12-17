"""PyWebView desktop launcher for RouterReclaim."""

from __future__ import annotations

import argparse
import ctypes
import logging
import os
import sys
from contextlib import suppress
from importlib import resources
from pathlib import Path
from typing import Any

from xgb430v_bridge.gui_api import GuiController
from xgb430v_bridge.gui_mock import MOCK_STATES, create_mock_client_factory
from xgb430v_bridge.i18n import SUPPORTED_LANGS

WEBVIEW2_URL = "https://developer.microsoft.com/en-us/microsoft-edge/webview2/"
_TRUTHY_ENV = frozenset({"1", "true", "yes", "on"})
logger = logging.getLogger(__name__)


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


def build_html_document(
    assets_dir: Path | None = None,
    *,
    platform: str | None = None,
) -> str:
    """Assemble the self-contained RouterReclaim HTML document with inline CSS and JS."""
    root = assets_dir if assets_dir is not None else resolve_assets_dir()
    html = (root / "index.html").read_text(encoding="utf-8")
    target_platform = platform if platform is not None else sys.platform
    if target_platform == "darwin":
        html = html.replace('<html lang="en">', '<html lang="en" class="platform-darwin">', 1)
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


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for the `routerreclaim` GUI entrypoint."""
    parser = argparse.ArgumentParser(
        prog="routerreclaim",
        description="RouterReclaim desktop GUI for DIGI TP-Link XGB430v Pro routers.",
    )
    parser.add_argument(
        "-d",
        "--debug",
        action="store_true",
        help="Enable WebView DevTools and verbose debug logging to stderr (or set ROUTERRECLAIM_DEBUG=1).",
    )
    parser.add_argument(
        "--devtools",
        action="store_true",
        help="Enable PyWebView DevTools / Web Inspector without verbose Python logging.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose Python debug logging to stderr without opening DevTools.",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Use an in-memory simulated XGB430v Pro router instead of real hardware.",
    )
    parser.add_argument(
        "--mock-state",
        choices=MOCK_STATES,
        default=None,
        help="Initial simulated router state (implies --mock).",
    )
    parser.add_argument(
        "--host",
        default=None,
        help="Pre-fill and override the discovered router IP on startup.",
    )
    parser.add_argument(
        "--lang",
        choices=SUPPORTED_LANGS,
        default=None,
        help="Start the GUI with the specified language.",
    )
    parser.add_argument(
        "--dump-html",
        nargs="?",
        const="-",
        default=None,
        metavar="PATH",
        help="Write the self-contained HTML bundle to PATH (or stdout) and exit.",
    )
    return parser


def _configure_debug_logging() -> None:
    """Attach a formatted stderr StreamHandler to `xgb430v_bridge` at DEBUG level."""
    pkg_logger = logging.getLogger("xgb430v_bridge")
    pkg_logger.setLevel(logging.DEBUG)
    if not any(getattr(h, "_routerreclaim_debug", False) for h in pkg_logger.handlers):
        handler = logging.StreamHandler(sys.stderr)
        handler.setLevel(logging.DEBUG)
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        handler._routerreclaim_debug = True  # type: ignore[attr-defined]
        pkg_logger.addHandler(handler)


def _configure_macos_unified_titlebar(window: Any) -> None:
    """Extend WebView content behind a transparent full-height macOS titlebar."""
    if sys.platform != "darwin":
        return
    ns_window = getattr(window, "native", None)
    if ns_window is None:
        return
    try:
        import AppKit
    except ImportError:
        return

    full_size_mask = getattr(AppKit, "NSWindowStyleMaskFullSizeContentView", 1 << 15)
    title_hidden = getattr(AppKit, "NSWindowTitleHidden", 1)
    ns_window.setStyleMask_(ns_window.styleMask() | full_size_mask)
    ns_window.setTitlebarAppearsTransparent_(True)
    ns_window.setTitleVisibility_(title_hidden)
    with suppress(Exception):
        titlebar_container = ns_window.contentView().superview().subviews().lastObject()
        if hasattr(titlebar_container, "setBackgroundColor_"):
            titlebar_container.setBackgroundColor_(AppKit.NSColor.clearColor())


def _window_title(*, use_mock: bool, is_debug: bool) -> str:
    tags: list[str] = []
    if use_mock:
        tags.append("MOCK")
    if is_debug:
        tags.append("DEBUG")
    return f"RouterReclaim [{' · '.join(tags)}]" if tags else "RouterReclaim"


def main(argv: list[str] | None = None) -> int:
    """Launch the RouterReclaim desktop GUI window."""
    parser = build_parser()
    if getattr(sys, "frozen", False):
        args, _unknown = parser.parse_known_args(argv)
    else:
        args = parser.parse_args(argv)

    html_doc = build_html_document()
    if args.dump_html is not None:
        if args.dump_html == "-":
            sys.stdout.write(html_doc)
        else:
            Path(args.dump_html).write_text(html_doc, encoding="utf-8")
        return 0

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

    env_debug = os.environ.get("ROUTERRECLAIM_DEBUG", "").strip().lower() in _TRUTHY_ENV
    enable_devtools = bool(args.debug or args.devtools or env_debug)
    enable_logging = bool(args.debug or args.verbose or env_debug)
    use_mock = bool(args.mock or args.mock_state is not None)
    mock_state = args.mock_state or "exposed"

    if enable_logging:
        _configure_debug_logging()
        logger.debug(
            "Starting RouterReclaim (devtools=%s mock=%s state=%s host=%s lang=%s)",
            enable_devtools,
            use_mock,
            mock_state if use_mock else "-",
            args.host or "auto",
            args.lang or "auto",
        )

    client_factory: Any = None
    discover_fn: Any = None
    resolved_host: str | None = args.host
    if use_mock:
        client_factory, mock_host = create_mock_client_factory(mock_state)
        resolved_host = args.host or mock_host
    if resolved_host:
        fixed_host = resolved_host

        def _discover_override() -> str:
            return fixed_host

        discover_fn = _discover_override

    dialogs = PyWebViewDialogProvider(webview)
    controller = GuiController(
        client_factory=client_factory,
        discover_fn=discover_fn,
        dialog_provider=dialogs,
        initial_lang=args.lang,
    )

    title = _window_title(use_mock=use_mock, is_debug=(enable_devtools or enable_logging))

    try:
        window = webview.create_window(
            title=title,
            html=html_doc,
            js_api=controller,
            width=960,
            height=640,
            min_size=(860, 580),
            resizable=True,
            text_select=True,
        )
        dialogs.window = window
        if sys.platform == "darwin":
            events = getattr(window, "events", None)
            before_show = getattr(events, "before_show", None)
            if before_show is not None:
                before_show += _configure_macos_unified_titlebar
        webview.start(debug=enable_devtools)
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
