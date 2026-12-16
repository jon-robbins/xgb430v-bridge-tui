"""Tests for system-locale i18n detection and translation catalog parity."""

from __future__ import annotations

import string

from xgb430v_bridge.i18n import STRINGS, detect_language, get_language, set_language, t


def _format_fields(text: str) -> set[str]:
    return {fname for _, fname, _, _ in string.Formatter().parse(text) if fname is not None}


def test_detect_language_from_env() -> None:
    assert detect_language({"XGB430V_LANG": "ca"}, platform="linux") == "ca"
    assert detect_language({"LANG": "es_ES.UTF-8"}, platform="linux") == "es"
    assert detect_language({"LANG": "ca_ES.UTF-8"}, platform="linux") == "ca"
    assert detect_language({"LANG": "ca_AD.UTF-8"}, platform="linux") == "ca"
    assert detect_language({"LC_ALL": "es_MX.UTF-8", "LANG": "en_US.UTF-8"}, platform="linux") == "es"
    assert detect_language({"LANGUAGE": "ca:es:en", "LANG": "en_US.UTF-8"}, platform="linux") == "ca"
    assert detect_language({"LANG": "en_NZ.UTF-8"}, platform="linux") == "en"
    assert detect_language({"LANG": "fr_FR.UTF-8"}, platform="linux") == "en"
    assert detect_language({"LANG": "C.UTF-8"}, platform="linux") == "en"


def test_translation_keys_and_placeholders_match_english() -> None:
    en_keys = set(STRINGS["en"])
    for lang in ("ca", "es"):
        assert set(STRINGS[lang]) == en_keys, f"Key mismatch for {lang}"
        for key in en_keys:
            assert _format_fields(STRINGS[lang][key]) == _format_fields(STRINGS["en"][key]), (
                f"Placeholder mismatch for {lang}.{key}"
            )


def test_set_language_and_lookup() -> None:
    set_language("ca")
    assert get_language() == "ca"
    assert "mode Bridge" in t("menu_wizard")

    set_language("es")
    assert get_language() == "es"
    assert "Modo Bridge" in t("mode_bridge_active")

    set_language("en")
    assert get_language() == "en"
    assert "Bridge Mode" in t("menu_wizard")
