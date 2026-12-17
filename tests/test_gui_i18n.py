"""Tests for RouterReclaim GUI translations across English, Catalan, and Spanish."""

from __future__ import annotations

import re

from xgb430v_bridge.gui_i18n import GUI_TRANSLATIONS, get_gui_locale_payload
from xgb430v_bridge.i18n import SUPPORTED_LANGS

_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")

REQUIRED_SETTING_PREFIXES = (
    "sec_cwmp",
    "sec_remote_web",
    "sec_telnet",
    "sec_ssh",
    "sec_admin_pwd",
    "sec_wifi",
    "bridge_enable",
    "bridge_mgmt_ip",
    "bridge_revert",
    "bak_pppoe",
    "bak_gpon_sip",
    "bak_accounts",
    "bak_offline",
)


def test_gui_translations_cover_all_supported_languages_and_placeholders() -> None:
    en = GUI_TRANSLATIONS["en"]
    for lang in SUPPORTED_LANGS:
        cat = GUI_TRANSLATIONS[lang]
        assert set(cat.keys()) == set(en.keys()), f"Key mismatch for {lang}"
        for key, en_val in en.items():
            val = cat[key]
            assert val.strip(), f"Empty string for {lang}.{key}"
            assert set(_PLACEHOLDER_RE.findall(val)) == set(
                _PLACEHOLDER_RE.findall(en_val)
            ), f"Placeholder mismatch for {lang}.{key}"


def test_every_setting_has_title_overview_and_technical_copy() -> None:
    for lang in SUPPORTED_LANGS:
        cat = GUI_TRANSLATIONS[lang]
        for prefix in REQUIRED_SETTING_PREFIXES:
            assert f"{prefix}_title" in cat, f"Missing {lang}.{prefix}_title"
            assert f"{prefix}_overview" in cat, f"Missing {lang}.{prefix}_overview"
            assert f"{prefix}_tech" in cat, f"Missing {lang}.{prefix}_tech"


def test_get_gui_locale_payload_normalises_and_switches_language() -> None:
    payload = get_gui_locale_payload("ca")
    assert payload["lang"] == "ca"
    assert payload["supported"] == ["en", "ca", "es"]
    assert payload["labels"]["ca"] == "Català"
    assert payload["strings"]["app_name"] == "RouterReclaim"

    fallback = get_gui_locale_payload("xx")
    assert fallback["lang"] == "en"
