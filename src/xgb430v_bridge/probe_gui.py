"""Standalone PyWebView desktop launcher and bridge API for RouterReclaim Probe."""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
import threading
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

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
    ProbeBundle,
    _redact_text,
    run_compatibility_probe_bundle,
    upload_probe_bundle,
    write_probe_report,
    write_probe_zip,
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


def _resolve_upload_url(
    explicit: str | None = None,
    assets_dir: Path | None = None,
) -> str:
    """Resolve optional HTTPS upload endpoint from explicit arg, env var, or build config."""
    candidates: list[str] = []
    if explicit is not None:
        candidates.append(explicit)
    env_url = os.environ.get("ROUTERRECLAIM_PROBE_UPLOAD_URL", "")
    if env_url:
        candidates.append(env_url)

    root = assets_dir
    if root is None:
        with suppress(FileNotFoundError):
            root = resolve_probe_assets_dir()
    if root is not None:
        cfg_path = root / "upload_config.json"
        if cfg_path.is_file():
            with suppress(OSError, json.JSONDecodeError):
                cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                if isinstance(cfg, dict) and isinstance(cfg.get("upload_url"), str):
                    candidates.append(cfg["upload_url"])

    for raw in candidates:
        url = raw.strip()
        if not url:
            continue
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme == "https" and host:
            return url
        if parsed.scheme == "http" and host in {"127.0.0.1", "localhost"}:
            return url
    return ""


class ProbeGuiController:
    """Thread-safe JS bridge for the standalone RouterReclaim Probe app."""

    def __init__(
        self,
        *,
        client_factory: Callable[[str, float], Any] | None = None,
        discover_fn: Callable[[], str | None] | None = None,
        dialog_provider: DialogProvider | None = None,
        mock_mode: bool = False,
        upload_url: str | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._client_factory = client_factory
        self._discover_fn = discover_fn or discover_router_ip
        self._dialogs = dialog_provider
        self._mock_mode = mock_mode
        self._upload_url = _resolve_upload_url(upload_url)
        self._last_bundle: ProbeBundle | None = None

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
            "upload_enabled": bool(self._upload_url),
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
            try:
                bundle = run_compatibility_probe_bundle(
                    target_host,
                    username=clean_user,
                    password=clean_pwd,
                    timeout=6.0,
                    client_factory=self._client_factory,
                )
            except Exception as exc:
                logger.exception("Compatibility probe raised unexpected error")
                msg = _redact_text(str(exc)).strip()
                return {
                    "ok": False,
                    "error": msg or "Compatibility probe failed.",
                }
            self._last_bundle = bundle

        overall = bundle.report.get("feasibility", {}).get("overall", "unknown")
        summary = bundle.report.get("bundle_summary", {})
        bundle_info = {
            "web_asset_count": int(summary.get("web_asset_count", 0)),
            "log_line_count": int(summary.get("log_line_count", 0)),
            "has_raw_backup": bundle.raw_backup_bytes is not None,
            "has_redacted_xml": bool(bundle.backup_redacted_xml),
        }
        logger.debug(
            "Compatibility probe finished: host=%s user=%r auth=%s overall=%s",
            target_host,
            clean_user,
            bool(clean_pwd),
            overall,
        )
        return {
            "ok": True,
            "report": bundle.report,
            "markdown": bundle.markdown,
            "feature_labels": FEATURE_LABELS,
            "bundle_info": bundle_info,
        }

    def save_report(
        self,
        fmt: str = "zip",
        include_raw_backup: bool = False,
    ) -> dict[str, Any]:
        """Save the latest cached probe ZIP archive, Markdown report, or JSON."""
        with self._lock:
            bundle = self._last_bundle
            dialogs = self._dialogs
        if bundle is None:
            return {"ok": False, "error": "Run a compatibility check before saving a report."}
        if dialogs is None:
            return {"ok": False, "error": "File dialog provider is not configured."}

        kind = str(fmt or "zip").strip().lower()
        dev_fields = (
            bundle.report.get("authenticated", {})
            .get("oids", {})
            .get("DEV2_DEV_INFO", {})
            .get("fields", {})
        )
        model_slug = re.sub(
            r"[^a-z0-9]+", "-", str(dev_fields.get("modelName", "router")).lower()
        ).strip("-") or "router"
        ts = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")

        if kind == "json":
            path = dialogs.save_file(
                "Save Compatibility Report (JSON)",
                f"routerreclaim-probe-{model_slug}-{ts}.json",
                ("JSON files (*.json)", "All files (*.*)"),
            )
        elif kind == "markdown":
            path = dialogs.save_file(
                "Save Compatibility Report (Markdown)",
                f"routerreclaim-probe-{model_slug}-{ts}.md",
                ("Markdown files (*.md)", "All files (*.*)"),
            )
        else:
            path = dialogs.save_file(
                "Save Diagnostic Bundle (ZIP)",
                f"routerreclaim-probe-{model_slug}-{ts}.zip",
                ("ZIP archives (*.zip)", "All files (*.*)"),
            )

        if path is None:
            return {"ok": True, "cancelled": True}

        try:
            if kind in ("json", "markdown"):
                write_probe_report(bundle.report, path, as_json=(kind == "json"))
            else:
                write_probe_zip(bundle, path, include_raw_backup=bool(include_raw_backup))
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
        logger.debug("Saved compatibility bundle to %s (fmt=%s)", path, kind)
        return {"ok": True, "path": str(path)}

    def upload_report(self) -> dict[str, Any]:
        """Optionally upload the strictly redacted bundle (never raw backup) to the configured inbox."""
        with self._lock:
            bundle = self._last_bundle
            target_url = self._upload_url
        if bundle is None:
            return {"ok": False, "error": "Run a compatibility check before sending a report."}
        if not target_url:
            return {
                "ok": False,
                "error": "Direct upload is not configured in this build; use Save Report ZIP instead.",
            }
        try:
            res = upload_probe_bundle(bundle, target_url)
        except (RuntimeError, httpx.HTTPError, OSError, ValueError) as exc:
            msg = _redact_text(str(exc)).strip()
            return {"ok": False, "error": msg or "Upload failed; use Save Report ZIP instead."}
        logger.debug("Uploaded redacted probe report: report_id=%s", res.get("report_id"))
        return {"ok": True, "report_id": res["report_id"]}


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
