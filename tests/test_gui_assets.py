"""Static structural and design-constraint checks for RouterReclaim GUI assets."""

from __future__ import annotations

import inspect
import re
import shutil
import subprocess
from pathlib import Path

from xgb430v_bridge.gui_api import GuiController
from xgb430v_bridge.gui_i18n import GUI_TRANSLATIONS

ASSETS_DIR = Path(__file__).resolve().parents[1] / "src" / "xgb430v_bridge" / "gui_assets"


def test_gui_assets_exist_and_have_placeholders() -> None:
    html = (ASSETS_DIR / "index.html").read_text(encoding="utf-8")
    css = (ASSETS_DIR / "styles.css").read_text(encoding="utf-8")
    js = (ASSETS_DIR / "app.js").read_text(encoding="utf-8")

    assert "/*__INLINE_CSS__*/" in html
    assert "/*__INLINE_JS__*/" in html
    assert "prefers-color-scheme: dark" in css
    assert "window.pywebview" in js


def test_no_pill_badge_antipattern_in_styles_or_markup() -> None:
    html = (ASSETS_DIR / "index.html").read_text(encoding="utf-8")
    css = (ASSETS_DIR / "styles.css").read_text(encoding="utf-8")
    assert "border-radius: 999px" not in css
    assert 'class="pill' not in html


def test_all_data_i18n_keys_exist_in_translation_catalogue() -> None:
    html = (ASSETS_DIR / "index.html").read_text(encoding="utf-8")
    js = (ASSETS_DIR / "app.js").read_text(encoding="utf-8")
    en_keys = set(GUI_TRANSLATIONS["en"].keys())

    html_keys = set(re.findall(r'data-i18n="([a-z0-9_]+)"', html))
    html_help_overview_keys = set(re.findall(r'data-help-overview="([a-z0-9_]+)"', html))
    html_help_tech_keys = set(re.findall(r'data-help-tech="([a-z0-9_]+)"', html))
    html_placeholder_keys = set(re.findall(r'data-i18n-placeholder="([a-z0-9_]+)"', html))
    js_keys = set(re.findall(r'\bt\(\s*["\']([a-z0-9_]+)["\']', js))
    assert html_keys, "Expected data-i18n keys in index.html"
    assert html_help_overview_keys, "Expected data-help-overview attributes in index.html"
    assert html_help_tech_keys, "Expected data-help-tech attributes in index.html"
    assert js_keys, "Expected t(...) calls in app.js"

    missing = (
        html_keys
        | html_help_overview_keys
        | html_help_tech_keys
        | html_placeholder_keys
        | js_keys
    ) - en_keys
    assert not missing, f"Missing translation keys: {sorted(missing)}"


def test_all_pywebview_api_calls_exist_on_gui_controller() -> None:
    js = (ASSETS_DIR / "app.js").read_text(encoding="utf-8")
    direct_calls = set(re.findall(r"window\.pywebview(?:\?\.)?\.api\.([a-zA-Z0-9_]+)\s*\(", js))
    helper_calls = set(re.findall(r'callApi\(\s*["\']([a-zA-Z0-9_]+)["\']', js))
    api_calls = direct_calls | helper_calls
    assert api_calls, "Expected GuiController API calls in app.js"

    controller_methods = {
        name
        for name, _ in inspect.getmembers(GuiController, predicate=inspect.isfunction)
        if not name.startswith("_")
    }
    unknown = api_calls - controller_methods
    assert not unknown, f"Unknown GuiController methods referenced in app.js: {sorted(unknown)}"

    uncalled = controller_methods - api_calls
    assert not uncalled, f"GuiController methods not wired in app.js: {sorted(uncalled)}"


def test_app_js_does_not_assign_inner_html() -> None:
    js = (ASSETS_DIR / "app.js").read_text(encoding="utf-8")
    assert "innerHTML" not in js


def test_app_js_passes_node_syntax_check_if_available() -> None:
    node = shutil.which("node")
    if not node:
        return
    proc = subprocess.run(
        [node, "--check", str(ASSETS_DIR / "app.js")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
