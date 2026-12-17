"""Standalone PyWebView desktop launcher and bridge API for RouterReclaim Probe."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
from collections.abc import Callable
from contextlib import suppress
from importlib import resources
from pathlib import Path
from typing import Any

import httpx

from xgb430v_bridge.client import discover_router_ip
from xgb430v_bridge.gui import (
    _TRUTHY_ENV,
    WEBVIEW2_URL,
    PyWebViewDialogProvider,
    _configure_debug_logging,
    _configure_macos_unified_titlebar,
    _show_windows_error,
)
from xgb430v_bridge.gui_api import DialogProvider
from xgb430v_bridge.gui_mock import MOCK_STATES, create_mock_client_factory
from xgb430v_bridge.probe import (
    FEATURE_LABELS,
    render_markdown_report,
    run_compatibility_probe,
    write_probe_report,
)

logger = logging.getLogger(__name__)


def resolve_probe_assets_dir() -> Path:
    """Locate the bundled RouterReclaim Probe HTML/CSS/JS assets directory."""
    local_dir = Path(__file__).resolve().parent / "probe_assets"
    if local_dir.is_dir():
        return local_dir

    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        frozen_dir = Path(meipass) / "xgb430v_bridge" / "probe_assets"
        if frozen_dir.is_dir():
            return frozen_dir

    pkg_dir = Path(str(resources.files("xgb430v_bridge").joinpath("probe_assets")))
    if pkg_dir.is_dir():
        return pkg_dir

    raise FileNotFoundError(
        f"RouterReclaim Probe GUI assets directory not found (checked {local_dir})"
    )


def build_probe_html_document(
    assets_dir: Path | None = None,
    *,
    platform: str | None = None,
) -> str:
    """Assemble the self-contained RouterReclaim Probe HTML document with inline CSS and JS."""
    root = assets_dir if assets_dir is not None else resolve_probe_assets_dir()
    html = (root / "index.html").read_text(encoding="utf-8")
    target_platform = platform if platform is not None else sys.platform
    if target_platform == "darwin":
        html = html.replace('<html lang="en">', '<html lang="en" class="platform-darwin">', 1)
    css = (root / "styles.css").read_text(encoding="utf-8")
    js = (root / "app.js").read_text(encoding="utf-8")
    return html.replace("/*__INLINE_CSS__*/", css, 1).replace("/*__INLINE_JS__*/", js, 1)


class ProbeGuiController:
    """Thread-safe JS bridge for the standalone RouterReclaim Probe app."""

    def __init__(
        self,
        *,
        client_factory: Callable[[str, float], Any] | None = None,
        discover_fn: Callable[[], str | None] | None = None,
        dialog_provider: DialogProvider | None = None,
        mock_mode: bool = False,
    ) -> None:
        self._lock = threading.Lock()
        self._client_factory = client_factory
        self._discover_fn = discover_fn or discover_router_ip
        self._dialogs = dialog_provider
        self._mock_mode = mock_mode
        self._last_report: dict[str, Any] | None = None
        self._last_markdown: str = ""

    def bootstrap(self) -> dict[str, Any]:
        """Return auto-discovered router IP and mock mode state on launch."""
        discovered = None
        with suppress(httpx.HTTPError, OSError):
            discovered = self._discover_fn()
        logger.debug("Probe bootstrap complete: discovered_host=%s mock=%s", discovered, self._mock_mode)
        return {
            "ok": True,
            "discovered_host": discovered,
            "mock_mode": self._mock_mode,
        }

    def discover(self) -> dict[str, Any]:
        """Probe candidate router IPs and return the first responsive host."""
        discovered = None
        with suppress(httpx.HTTPError, OSError):
            discovered = self._discover_fn()
        logger.debug("Probe discover result: %s", discovered)
        return {"ok": True, "discovered_host": discovered}

    def run_probe(
        self,
        host: str,
        username: str = "auto",
        password: str = "",
    ) -> dict[str, Any]:
        """Run the read-only compatibility probe and cache the redacted report."""
        target_host = (host or "").strip()
        if not target_host:
            with suppress(httpx.HTTPError, OSError):
                target_host = self._discover_fn() or ""
            if not target_host:
                target_host = "192.168.1.1"

        clean_user = (username or "").strip() or "auto"
        clean_pwd = password or None

        with self._lock:
            report = run_compatibility_probe(
                target_host,
                username=clean_user,
                password=clean_pwd,
                timeout=6.0,
                client_factory=self._client_factory,
            )
            markdown = render_markdown_report(report)
            self._last_report = report
            self._last_markdown = markdown

        overall = report.get("feasibility", {}).get("overall", "unknown")
        logger.debug(
            "Compatibility probe finished: host=%s user=%r auth=%s overall=%s",
            target_host,
            clean_user,
            bool(clean_pwd),
            overall,
        )
        return {
            "ok": True,
            "report": report,
            "markdown": markdown,
            "feature_labels": FEATURE_LABELS,
        }

    def save_report(self, fmt: str = "markdown") -> dict[str, Any]:
        """Save the latest cached compatibility report via native save dialog."""
        with self._lock:
            report = self._last_report
            dialogs = self._dialogs
        if report is None:
            return {"ok": False, "error": "Run a compatibility check before saving a report."}
        if dialogs is None:
            return {"ok": False, "error": "File dialog provider is not configured."}

        as_json = str(fmt or "").strip().lower() == "json"
        if as_json:
            path = dialogs.save_file(
                "Save Compatibility Report (JSON)",
                "routerreclaim-compat-report.json",
                ("JSON files (*.json)", "All files (*.*)"),
            )
        else:
            path = dialogs.save_file(
                "Save Compatibility Report (Markdown)",
                "routerreclaim-compat-report.md",
                ("Markdown files (*.md)", "All files (*.*)"),
            )

        if path is None:
            return {"ok": True, "cancelled": True}

        try:
            write_probe_report(report, path, as_json=as_json)
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
        logger.debug("Saved compatibility report to %s (json=%s)", path, as_json)
        return {"ok": True, "path": str(path)}


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for the `routerreclaim-probe` GUI entrypoint."""
    parser = argparse.ArgumentParser(
        prog="routerreclaim-probe",
        description="Standalone read-only router compatibility checker for RouterReclaim.",
    )
    parser.add_argument(
        "-d",
        "--debug",
        action="store_true",
        help="Enable WebView DevTools and verbose debug logging (or set ROUTERRECLAIM_DEBUG=1).",
    )
    parser.add_argument(
        "--devtools",
        action="store_true",
        help="Enable PyWebView DevTools without verbose Python logging.",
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
        help="Run against an in-memory simulated XGB430v Pro router.",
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
        "--dump-html",
        nargs="?",
        const="-",
        default=None,
        metavar="PATH",
        help="Write the self-contained HTML bundle to PATH (or stdout) and exit.",
    )
    return parser


def _probe_window_title(*, use_mock: bool, is_debug: bool) -> str:
    tags: list[str] = []
    if use_mock:
        tags.append("MOCK")
    if is_debug:
        tags.append("DEBUG")
    return f"RouterReclaim Probe [{' · '.join(tags)}]" if tags else "RouterReclaim Probe"


def main(argv: list[str] | None = None) -> int:
    """Launch the standalone RouterReclaim Probe desktop window."""
    parser = build_parser()
    if getattr(sys, "frozen", False):
        args, _unknown = parser.parse_known_args(argv)
    else:
        args = parser.parse_args(argv)

    html_doc = build_probe_html_document()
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
            "RouterReclaim Probe requires pywebview. "
            "Install the optional GUI extra with: pip install 'xgb430v-bridge-tui[gui]'"
        )
        print(f"{message} ({exc})", file=sys.stderr)
        if sys.platform == "win32":
            _show_windows_error("RouterReclaim Probe — Missing Dependency", message)
        return 1

    env_debug = os.environ.get("ROUTERRECLAIM_DEBUG", "").strip().lower() in _TRUTHY_ENV
    enable_devtools = bool(args.debug or args.devtools or env_debug)
    enable_logging = bool(args.debug or args.verbose or env_debug)
    use_mock = bool(args.mock or args.mock_state is not None)
    mock_state = args.mock_state or "exposed"

    if enable_logging:
        _configure_debug_logging()
        logger.debug(
            "Starting RouterReclaim Probe (devtools=%s mock=%s state=%s host=%s)",
            enable_devtools,
            use_mock,
            mock_state if use_mock else "-",
            args.host or "auto",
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
    controller = ProbeGuiController(
        client_factory=client_factory,
        discover_fn=discover_fn,
        dialog_provider=dialogs,
        mock_mode=use_mock,
    )

    title = _probe_window_title(use_mock=use_mock, is_debug=(enable_devtools or enable_logging))

    try:
        window = webview.create_window(
            title=title,
            html=html_doc,
            js_api=controller,
            width=720,
            height=640,
            min_size=(620, 520),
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
                "RouterReclaim Probe — WebView2 Runtime Required",
                (
                    "RouterReclaim Probe could not start the desktop window.\n\n"
                    "On Windows, Microsoft Edge WebView2 Runtime is required.\n"
                    f"Download it from:\n{WEBVIEW2_URL}\n\n"
                    f"Details: {exc}"
                ),
            )
        else:
            print(f"RouterReclaim Probe failed to start: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
