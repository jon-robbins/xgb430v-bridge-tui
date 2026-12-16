# RouterReclaim Desktop GUI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build **RouterReclaim**, a native-feeling desktop GUI for macOS (`.dmg`) and Windows (`.exe`) on top of the existing `xgb430v-bridge-tui` Python engine, separating ISP security lockdown from optional Bridge Mode while keeping Linux on the TUI and preserving all CLI commands.

**Architecture:** Extend `operations.py` with standalone CWMP and bidirectional Wi-Fi helpers, add a dedicated EN/CA/ES GUI translation catalogue (`gui_i18n.py`) enforcing the **Title → Plain-English Overview → Technical Line** copy hierarchy, and expose all router and offline-backup workflows through a thread-safe, framework-independent `GuiController` (`gui_api.py`). A lightweight `pywebview` launcher (`gui.py`) assembles self-contained local HTML/CSS/JS assets (`gui_assets/`) in memory with zero localhost HTTP server and binds `GuiController` via `window.pywebview.api`, packaged into a signed/notarised macOS `RouterReclaim.app` `.dmg` and a single-file Windows `RouterReclaim-windows-x86_64.exe` while Linux remains pure TUI/CLI.

**Architecture Diagram:**

```mermaid
graph TD
    subgraph "Desktop Shell (macOS WKWebView / Windows WebView2)"
        UI["gui_assets/ (index.html + styles.css + app.js)"]
        Launcher["gui.py (pywebview window, file dialogs, WebView2 check)"]
    end

    subgraph "GUI Backend (Headless-Testable Python)"
        API["gui_api.py (GuiController + threading.Lock)"]
        GI18N["gui_i18n.py (EN / CA / ES Title -> Overview -> Tech)"]
    end

    subgraph "Existing Verified Core"
        OPS["operations.py (+ set_cwmp_enabled, set_wifi_enabled)"]
        CLI["client.py (XGB430vClient, discover_router_ip)"]
        BAK["backup.py (decrypt_backup, extract_credentials)"]
        I18N["i18n.py (detect_language)"]
    end

    Launcher --> UI
    UI <-->|"window.pywebview.api"| API
    API --> GI18N
    GI18N --> I18N
    API --> OPS
    API --> CLI
    API --> BAK
    OPS --> CLI
    OPS --> BAK
```

**Tech Stack:** Python 3.11+, `pywebview>=5.0` (optional `gui` extra), `httpx`, `pycryptodome`, vanilla HTML/CSS/JS (zero Node build step), `PyInstaller`, `pytest`, `ruff`.

## Global Constraints

- App display name is **RouterReclaim** (`com.jonrobbins.routerreclaim` on macOS); repository slug, Python package name (`xgb430v-bridge-tui`), and `xgb430v-bridge` CLI/TUI entry point stay intact and backward-compatible.
- Platform split: macOS ships `RouterReclaim-macos-arm64.dmg` (`RouterReclaim.app`), Windows ships `RouterReclaim-windows-x86_64.exe`, Linux ships `xgb430v-bridge-linux-x86_64` (TUI/CLI only, no `pywebview` dependency).
- Visual rules: native desktop aesthetic (hairline grouped inset lists, native toggle switches, crisp native-style buttons, plain status words with 7px solid dots, OS light/dark mode); **zero coloured pill/bubble badges**.
- Copy hierarchy on every setting and card: **Plain-English Title → Plain-language Overview → Muted Technical Line** in English, Catalan (`Català`), and Spanish (`Español`).
- Security rules: Remote HTTP/HTTPS + Telnet + SSH control is combined and **lock-only**; password rotation is scoped to the verified **`admin`** account in v1; no localhost HTTP server port opened; no credentials logged; saved `.bin` / summary files use `0o600` permissions on POSIX; never retry on `LoginLockedError`.
- All automated tests must pass in headless Linux CI (`uv run ruff check src tests && uv run pytest -v`) without `pywebview` or a display server.

---

### Task 1: Core Engine Security, Wi-Fi, VLAN & Password Helpers

**Files:**
- Modify: `src/xgb430v_bridge/operations.py:1-15` and `src/xgb430v_bridge/operations.py:390-530`
- Modify: `src/xgb430v_bridge/tui.py:1-35`, `src/xgb430v_bridge/tui.py:69-77`, and `src/xgb430v_bridge/tui.py:273-282`
- Test: `tests/test_operations.py`

**Interfaces:**
- Consumes: `XGB430vClient.dm_set`, `XGB430vClient.dm_get_list`, `RouterStatus`, `validate_router_password` from [operations.py](file:///Users/jon.robbins/GitHub/xgb430v-bridge-tui/src/xgb430v_bridge/operations.py)
- Produces:
  - `set_cwmp_enabled(client: XGB430vClient, *, enabled: bool, dry_run: bool = False) -> list[str]`
  - `set_wifi_enabled(client: XGB430vClient, *, enabled: bool, dry_run: bool = False) -> list[str]`
  - `harden_router(..., disable_cwmp: bool = False, disable_remote_http: bool = True, disable_telnet: bool = True, disable_ssh: bool = True, disable_wifi: bool = False, dry_run: bool = False) -> list[str]`
  - `detect_pon_internet_vlan(status: RouterStatus) -> tuple[str, str]`
  - `generate_strong_password(length: int = 18) -> str`

- [ ] **Step 1: Write failing unit tests in `tests/test_operations.py`**

Append these tests to [tests/test_operations.py](file:///Users/jon.robbins/GitHub/xgb430v-bridge-tui/tests/test_operations.py) (and import `detect_pon_internet_vlan`, `generate_strong_password`, `set_cwmp_enabled`, `set_wifi_enabled`):

```python
def test_set_cwmp_enabled_toggles_flag_and_supports_dry_run() -> None:
    client = FakeClient()
    dry = set_cwmp_enabled(client, enabled=False, dry_run=True)  # type: ignore[arg-type]
    assert len(dry) == 1
    assert client.calls == []

    set_cwmp_enabled(client, enabled=False, dry_run=False)  # type: ignore[arg-type]
    set_cwmp_enabled(client, enabled=True, dry_run=False)  # type: ignore[arg-type]
    assert client.calls == [
        ("set", "DEV2_MANAGEMENT_SERVER", {"enableCWMP": "0"}),
        ("set", "DEV2_MANAGEMENT_SERVER", {"enableCWMP": "1"}),
    ]


def test_set_wifi_enabled_turns_radios_off_and_on() -> None:
    client = FakeClient()
    actions_off = set_wifi_enabled(client, enabled=False, dry_run=False)  # type: ignore[arg-type]
    assert len(actions_off) == 2
    assert client.calls == [
        ("set", "DEV2_ADT_WIFI_COMMON", {"stack": "1,0,0,0,0,0", "primaryEnable": "0"}),
        ("set", "DEV2_ADT_WIFI_COMMON", {"stack": "2,0,0,0,0,0", "primaryEnable": "0"}),
    ]

    client.calls.clear()
    for wf in client.wifis:
        wf["primaryEnable"] = "0"
    actions_on = set_wifi_enabled(client, enabled=True, dry_run=False)  # type: ignore[arg-type]
    assert len(actions_on) == 2
    assert client.calls == [
        ("set", "DEV2_ADT_WIFI_COMMON", {"stack": "1,0,0,0,0,0", "primaryEnable": "1"}),
        ("set", "DEV2_ADT_WIFI_COMMON", {"stack": "2,0,0,0,0,0", "primaryEnable": "1"}),
    ]


def test_harden_router_optional_disable_cwmp() -> None:
    client = FakeClient()
    harden_router(client, disable_cwmp=True, dry_run=False)  # type: ignore[arg-type]
    assert client.calls[0] == ("set", "DEV2_MANAGEMENT_SERVER", {"enableCWMP": "0"})
    assert [c[1] for c in client.calls] == [
        "DEV2_MANAGEMENT_SERVER",
        "DEV2_HTTP_CFG",
        "DEV2_TELNET_CFG",
        "DEV2_SSH_CFG",
    ]


def test_detect_pon_internet_vlan_and_password_generator() -> None:
    st = RouterStatus(
        wans=[
            {"accessMode": "PON", "connType": "StaticIP", "serviceType": "VOIP", "vlanID": "2", "enable": "1"},
            {"accessMode": "PON", "connType": "PPPoE", "serviceType": "Internet", "vlanID": "20", "vlanPr": "0", "enable": "1"},
        ]
    )
    assert detect_pon_internet_vlan(st) == ("20", "0")
    assert detect_pon_internet_vlan(RouterStatus()) == ("20", "0")

    pwd = generate_strong_password(18)
    assert len(pwd) == 18
    validate_router_password(pwd, "old-password-1")
```

- [ ] **Step 2: Run the new tests to verify they fail**

Run: `uv run pytest tests/test_operations.py -v`
Expected: FAIL with `ImportError` for `set_cwmp_enabled`, `set_wifi_enabled`, `detect_pon_internet_vlan`, `generate_strong_password`.

- [ ] **Step 3: Implement helpers in `src/xgb430v_bridge/operations.py` and deduplicate in `tui.py`**

In [src/xgb430v_bridge/operations.py](file:///Users/jon.robbins/GitHub/xgb430v-bridge-tui/src/xgb430v_bridge/operations.py):
1. Add `import secrets` and `import string` at top.
2. Add `detect_pon_internet_vlan(status: RouterStatus) -> tuple[str, str]`:

```python
def detect_pon_internet_vlan(status: RouterStatus) -> tuple[str, str]:
    """Detect the PON Internet VLAN ID and 802.1p priority (defaults to VLAN 20, priority 0)."""
    for w in status.wans:
        if w.get("accessMode") == "PON" and w.get("connType") in ("PPPoE", "Bridge"):
            vlan = str(w.get("vlanID") or "").strip()
            prio = str(w.get("vlanPr") or "0").strip()
            if vlan and vlan != "2":
                return vlan, prio or "0"
    return "20", "0"
```

3. Add `set_cwmp_enabled` and `set_wifi_enabled`, and extend `harden_router`:

```python
def set_cwmp_enabled(
    client: XGB430vClient,
    *,
    enabled: bool,
    dry_run: bool = False,
) -> list[str]:
    """Enable or disable TR-069 / CWMP remote operator management."""
    val = "1" if enabled else "0"
    verb = "Enable" if enabled else "Disable"
    actions = [f"{verb} TR-069 / CWMP (DEV2_MANAGEMENT_SERVER.enableCWMP = '{val}')"]
    if not dry_run:
        client.dm_set("DEV2_MANAGEMENT_SERVER", {"enableCWMP": val})
    return actions


def set_wifi_enabled(
    client: XGB430vClient,
    *,
    enabled: bool,
    dry_run: bool = False,
) -> list[str]:
    """Enable or disable all primary Wi-Fi radios on the router."""
    target = "1" if enabled else "0"
    verb = "Enable" if enabled else "Disable"
    actions: list[str] = []
    wifis = client.dm_get_list("DEV2_ADT_WIFI_COMMON")
    for wf in wifis:
        band = wf.get("band", wf.get("stack", ""))
        if str(wf.get("primaryEnable", "0")) != target:
            actions.append(f"{verb} Wi-Fi radio {band} (DEV2_ADT_WIFI_COMMON)")
            if not dry_run:
                client.dm_set(
                    "DEV2_ADT_WIFI_COMMON",
                    {"stack": wf["stack"], "primaryEnable": target},
                )
    return actions


def harden_router(
    client: XGB430vClient,
    *,
    disable_cwmp: bool = False,
    disable_remote_http: bool = True,
    disable_telnet: bool = True,
    disable_ssh: bool = True,
    disable_wifi: bool = False,
    dry_run: bool = False,
) -> list[str]:
    """Disable optional CWMP, remote HTTP/HTTPS, Telnet, SSH, and optionally Wi-Fi radios."""
    actions: list[str] = []

    if disable_cwmp:
        actions.extend(set_cwmp_enabled(client, enabled=False, dry_run=dry_run))

    if disable_remote_http:
        actions.append("Disable remote HTTP/HTTPS and keep Referer check enabled (DEV2_HTTP_CFG)")
        if not dry_run:
            client.dm_set(
                "DEV2_HTTP_CFG",
                {
                    "httpRemoteEnabled": "0",
                    "httpsRemoteEnabled": "0",
                    "httpRefererCheckEnabled": "1",
                },
            )

    if disable_telnet:
        actions.append("Disable local and remote Telnet (DEV2_TELNET_CFG)")
        if not dry_run:
            client.dm_set(
                "DEV2_TELNET_CFG",
                {"telnetLocalEnabled": "0", "telnetRemoteEnabled": "0"},
            )

    if disable_ssh:
        actions.append("Disable local and remote SSH (DEV2_SSH_CFG)")
        if not dry_run:
            client.dm_set("DEV2_SSH_CFG", {"localEnabled": "0", "remoteEnabled": "0"})

    if disable_wifi:
        actions.extend(set_wifi_enabled(client, enabled=False, dry_run=dry_run))

    return actions
```

4. Add `generate_strong_password(length: int = 18) -> str` right after `validate_router_password`:

```python
def generate_strong_password(length: int = 18) -> str:
    """Generate a strong router password obeying XGB430v Pro web rules."""
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*_-"
    while True:
        pwd = "".join(secrets.choice(alphabet) for _ in range(length))
        try:
            validate_router_password(pwd, "")
            return pwd
        except ValueError:
            continue
```

5. In [src/xgb430v_bridge/tui.py](file:///Users/jon.robbins/GitHub/xgb430v-bridge-tui/src/xgb430v_bridge/tui.py), replace `_detect_pon_internet_vlan` and `_generate_strong_password` wrappers to delegate to `detect_pon_internet_vlan` and `generate_strong_password` from `operations.py`.

- [ ] **Step 4: Run tests and lint**

Run: `uv run ruff check src tests && uv run pytest -v`
Expected: PASS (all existing 19 tests + 4 new tests = 23 passed).

- [ ] **Step 5: Commit**

```bash
git add src/xgb430v_bridge/operations.py src/xgb430v_bridge/tui.py tests/test_operations.py
git commit -m "feat: add standalone CWMP, bidirectional Wi-Fi, VLAN and password helpers"
```

---

### Task 2: GUI Translation Catalogue (`gui_i18n.py`)

**Files:**
- Create: `src/xgb430v_bridge/gui_i18n.py`
- Test: `tests/test_gui_i18n.py`

**Interfaces:**
- Consumes: `LANG_LABELS`, `SUPPORTED_LANGS`, `detect_language`, `set_language` from [i18n.py](file:///Users/jon.robbins/GitHub/xgb430v-bridge-tui/src/xgb430v_bridge/i18n.py)
- Produces:
  - `GUI_TRANSLATIONS: dict[str, dict[str, str]]` (keys for `"en"`, `"ca"`, `"es"`)
  - `get_gui_locale_payload(lang: str | None = None) -> dict[str, Any]` returning `{"lang": str, "supported": list[str], "labels": dict[str, str], "strings": dict[str, str]}`

- [ ] **Step 1: Write failing parity and hierarchy tests in `tests/test_gui_i18n.py`**

```python
"""Tests for RouterReclaim GUI translations across English, Catalan, and Spanish."""

from __future__ import annotations

import re

from xgb430v_bridge.gui_i18n import GUI_TRANSLATIONS, get_gui_locale_payload
from xgb430v_bridge.i18n import SUPPORTED_LANGS

_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")

REQUIRED_SETTING_PREFIXES = (
    "sec_cwmp",
    "sec_remote",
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_gui_i18n.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'xgb430v_bridge.gui_i18n'`.

- [ ] **Step 3: Implement `src/xgb430v_bridge/gui_i18n.py`**

Create `src/xgb430v_bridge/gui_i18n.py` containing complete, natural English (`en`), Catalan (`ca`), and Spanish (`es`) strings for:
- Window / branding: `app_name` (`"RouterReclaim"`), `app_tagline`, `recovery_footer`
- Connect screen: `connect_title`, `connect_subtitle`, `connect_host_label`, `connect_host_detecting`, `connect_host_detected`, `connect_host_not_found`, `connect_password_label`, `connect_password_help`, `connect_password_placeholder`, `connect_button`, `connect_busy_connecting`, `connect_busy_elevating`, `connect_offline_button`, `connect_redetect_button`
- Sidebar & common buttons: `nav_overview`, `nav_reclaim`, `nav_bridge`, `nav_bridge_optional`, `nav_backups`, `status_connected`, `status_admin_role`, `status_user_role`, `firmware_label`, `btn_disconnect`, `btn_refresh`, `btn_cancel`, `btn_confirm`, `btn_apply`, `btn_close`, `btn_copy`, `btn_copied`, `btn_reveal`, `btn_hide`
- Overview pane: `overview_title`, `overview_lead`, `overview_group_summary`, `overview_group_ports`, `overview_mode_label`, `overview_mode_routed`, `overview_mode_bridge`, `overview_isp_label`, `overview_isp_active`, `overview_isp_blocked`, `overview_voip_label`, `overview_voip_active`, `overview_voip_none`, `overview_mgmt_ip_label`, `port_up`, `port_empty`, `port_recommended`
- Reclaim & Security pane: `reclaim_title`, `reclaim_lead`, `reclaim_lock_all_btn`, `reclaim_all_locked_btn`, `reclaim_group_operator`, `reclaim_group_accounts`, `sec_cwmp_title`, `sec_cwmp_overview`, `sec_cwmp_tech`, `state_allowed`, `state_blocked`, `sec_remote_title`, `sec_remote_overview`, `sec_remote_tech`, `state_open_count` (`"{count} open"`), `state_closed`, `btn_close_all`, `sec_admin_pwd_title`, `sec_admin_pwd_overview`, `sec_admin_pwd_tech`, `btn_change_password`, `sec_wifi_title`, `sec_wifi_overview`, `sec_wifi_tech`, `state_on`, `state_off`
- Bridge Mode pane: `bridge_title`, `bridge_lead`, `bridge_group_main`, `bridge_enable_title`, `bridge_enable_overview`, `bridge_enable_tech`, `btn_setup_bridge`, `bridge_active_label`, `bridge_mgmt_ip_title`, `bridge_mgmt_ip_overview`, `bridge_mgmt_ip_tech`, `btn_change_ip`, `bridge_revert_title`, `bridge_revert_overview`, `bridge_revert_tech`, `btn_revert_bridge`
- Backups & Details pane: `backups_title`, `backups_lead`, `btn_save_backup`, `backups_group_details`, `bak_pppoe_title`, `bak_pppoe_overview`, `bak_pppoe_tech`, `bak_gpon_sip_title`, `bak_gpon_sip_overview`, `bak_gpon_sip_tech`, `bak_accounts_title`, `bak_accounts_overview`, `bak_accounts_tech`, `bak_offline_title`, `bak_offline_overview`, `bak_offline_tech`, `btn_open_backup`, `btn_export_xml`, `field_username`, `field_password`, `field_vlan`, `field_gpon_sn`, `field_gpon_pwd`, `field_none_found`, `backup_saved_notice` (`"Saved backup to {path}"`), `xml_saved_notice` (`"Saved decrypted XML to {path}"`), `offline_title`, `offline_subtitle` (`"File: {filename}"`), `offline_back_btn`
- Modals & guardrails:
  - Lock Down All / CWMP / Close Remote confirmations: `modal_lock_all_title`, `modal_lock_all_body`, `modal_cwmp_disable_title`, `modal_cwmp_disable_body`, `modal_cwmp_enable_title`, `modal_cwmp_enable_body`, `modal_close_remote_title`, `modal_close_remote_body`, `modal_default_pwd_prompt_title`, `modal_default_pwd_prompt_body`, `modal_default_pwd_prompt_cta`
  - Wi-Fi off lockout warning: `modal_wifi_off_title`, `modal_wifi_off_wired_body`, `modal_wifi_off_lockout_body`, `modal_wifi_on_title`, `modal_wifi_on_body`
  - Admin password modal: `modal_pwd_title`, `modal_pwd_lead`, `modal_pwd_generate_btn`, `modal_pwd_input_label`, `modal_pwd_confirm_label`, `modal_pwd_rules`, `modal_pwd_saved_check`, `modal_pwd_mismatch`, `modal_pwd_success`
  - Bridge setup modal: `modal_bridge_title`, `modal_bridge_step1_title`, `modal_bridge_port_label`, `modal_bridge_vlan_label`, `modal_bridge_backup_hint`, `modal_bridge_pppoe_heading`, `modal_bridge_apply_btn`, `modal_bridge_done_title`, `modal_bridge_done_lead`, `modal_bridge_check_links_btn`, `modal_bridge_save_summary_btn`, `modal_bridge_link_bridged`, `modal_bridge_link_mgmt`, `summary_saved_notice` (`"Saved setup summary to {path}"`)
  - Management IP modal: `modal_ip_title`, `modal_ip_lead`, `modal_ip_field_label`, `modal_ip_mask_label`, `modal_ip_warning`, `modal_ip_applied` (`"Management address updated to {ip}. Reconnect using the new address."`)
  - Revert Bridge modal: `modal_revert_title`, `modal_revert_body`
- Structured error messages: `err_unreachable`, `err_auth_failed`, `err_login_locked`, `err_session_busy`, `err_aes_unsupported`, `err_invalid_backup`, `err_generic` (`"{detail}"`), `err_not_connected`, `err_invalid_input`

Helper function:

```python
def get_gui_locale_payload(lang: str | None = None) -> dict[str, Any]:
    """Return active language code, labels, and complete GUI string catalogue."""
    chosen = (lang or detect_language()).strip().lower()
    if chosen not in SUPPORTED_LANGS:
        chosen = "en"
    set_language(chosen)
    return {
        "lang": chosen,
        "supported": list(SUPPORTED_LANGS),
        "labels": dict(LANG_LABELS),
        "strings": dict(GUI_TRANSLATIONS[chosen]),
    }
```

- [ ] **Step 4: Run tests and lint**

Run: `uv run ruff check src tests && uv run pytest tests/test_gui_i18n.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/xgb430v_bridge/gui_i18n.py tests/test_gui_i18n.py
git commit -m "feat: add EN/CA/ES RouterReclaim GUI translation catalogue"
```

---

### Task 3: Thread-Safe GUI Controller & Python Bridge API (`gui_api.py`)

**Files:**
- Create: `src/xgb430v_bridge/gui_api.py`
- Test: `tests/test_gui_api.py`

**Interfaces:**
- Consumes:
  - `XGB430vClient`, `AuthError`, `LoginLockedError`, `RouterError`, `SessionBusyError`, `discover_router_ip` from [client.py](file:///Users/jon.robbins/GitHub/xgb430v-bridge-tui/src/xgb430v_bridge/client.py)
  - `BackupCredentials`, `BackupError`, `decrypt_backup`, `extract_credentials` from [backup.py](file:///Users/jon.robbins/GitHub/xgb430v-bridge-tui/src/xgb430v_bridge/backup.py)
  - `RouterStatus`, `active_mgmt_lan_ports`, `change_lan_ip`, `detect_pon_internet_vlan`, `download_and_decrypt_backup`, `enable_bridge`, `eth_port_status`, `fetch_status`, `generate_strong_password`, `harden_router`, `revert_bridge`, `rotate_password`, `set_cwmp_enabled`, `set_wifi_enabled`, `smart_login`, `validate_router_password` from [operations.py](file:///Users/jon.robbins/GitHub/xgb430v-bridge-tui/src/xgb430v_bridge/operations.py)
  - `get_gui_locale_payload` from [gui_i18n.py](file:///Users/jon.robbins/GitHub/xgb430v-bridge-tui/src/xgb430v_bridge/gui_i18n.py)
- Produces:
  - `DialogProvider` protocol (`open_file(title, file_types) -> Path | None`, `save_file(title, default_name, file_types) -> Path | None`)
  - `GuiController` class exposing JSON-serialisable methods bound to `window.pywebview.api`:
    - `bootstrap()`, `set_language(lang)`, `discover()`
    - `connect(host, password)`, `disconnect()`, `refresh_status()`
    - `set_cwmp(enabled)`, `close_remote_access()`, `lock_down_all()`, `set_wifi(enabled)`
    - `generate_password()`, `validate_new_password(new_password)`, `rotate_admin_password(new_password)`
    - `bridge_preflight()`, `apply_bridge(bound_eth, vlan_id, vlan_pr="0")`, `revert_bridge_mode(vlan_id="")`, `change_management_ip(new_ip, netmask="255.255.255.0")`
    - `save_backup()`, `save_setup_summary(port_desc, mgmt_ip, ppp_user)`, `get_credentials()`, `open_offline_backup()`, `export_offline_xml()`

- [ ] **Step 1: Write failing unit tests in `tests/test_gui_api.py`**

Create `tests/test_gui_api.py` covering every controller flow using a deterministic mock client and mock `DialogProvider` (zero network, zero display server):

```python
"""Headless unit tests for GuiController (RouterReclaim Python bridge API)."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

from Crypto.Cipher import DES

from xgb430v_bridge.backup import BACKUP_KEY
from xgb430v_bridge.client import AuthError, LoginLockedError
from xgb430v_bridge.gui_api import GuiController


def _encrypt_backup_xml(xml_text: str) -> bytes:
    payload = xml_text.encode("utf-8")
    raw = hashlib.md5(payload).digest() + payload
    pad = (8 - (len(raw) % 8)) % 8
    return DES.new(BACKUP_KEY, DES.MODE_ECB).encrypt(raw + b"\x00" * pad)


SAMPLE_BACKUP_XML = (
    '<?xml version="1.0"?>'
    "<DslCpeConfig>"
    '<UserCfg><adminName val="admin" /><adminPwd val="secret-admin-9" />'
    '<userName val="user" /><userPwd val="sticker-1234" /></UserCfg>'
    '<WANPPPConnection><Username val="digi123@digi" /><Password val="pppoe-pass-7" /></WANPPPConnection>'
    '<X_TP_GPON><SerialNumber val="TPLG12345678" /><Password val="gpon-pw" /></X_TP_GPON>'
    '<Line><SIP><AuthUserName val="+34910000000" /><AuthPassword val="sip-pw" /></SIP></Line>'
    "</DslCpeConfig>"
)


class MockDialogProvider:
    def __init__(self, *, open_path: Path | None = None, save_path: Path | None = None) -> None:
        self.open_path = open_path
        self.save_path = save_path

    def open_file(self, title: str, file_types: tuple[str, ...]) -> Path | None:
        _ = (title, file_types)
        return self.open_path

    def save_file(self, title: str, default_name: str, file_types: tuple[str, ...]) -> Path | None:
        _ = (title, default_name, file_types)
        return self.save_path


class FakeRouterClient:
    def __init__(self, host: str, *, timeout: float = 10.0) -> None:
        self.host = host
        self.timeout = timeout
        self.username = ""
        self.logged_out = False
        self.cwmp_enabled = "1"
        self.http_remote = "1"
        self.https_remote = "0"
        self.telnet_local = "1"
        self.telnet_remote = "0"
        self.ssh_local = "0"
        self.ssh_remote = "0"
        self.wifi_enabled = "1"
        self.admin_pwd = "secret-admin-9"
        self.user_pwd = "sticker-1234"
        self.admin_default_pwd = "1"
        self.lan_ip = "192.168.1.1"
        self.bridged = False
        self.lan1_status = "Up"
        self.lan5_status = "Down"
        self.lockout = False
        self.backup_bytes = _encrypt_backup_xml(SAMPLE_BACKUP_XML)

    def login(self, username: str, password: str) -> None:
        if self.lockout:
            raise LoginLockedError("locked")
        if username == "user" and password == self.user_pwd:
            self.username = "user"
            return
        if username == "admin" and password == self.admin_pwd:
            self.username = "admin"
            return
        raise AuthError("bad credentials")

    def logout(self) -> None:
        self.logged_out = True

    def close(self) -> None:
        self.logged_out = True

    def fetch_oid_flags(self) -> dict[str, str]:
        return {"INCLUDE_WPB_ETH_PORT_MAP": "LAN1_LAN2_LAN3_LAN4_WAN/LAN5"}

    def download_raw(self, path: str) -> bytes:
        _ = path
        return self.backup_bytes

    def dm_get(self, oid: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        _ = data
        if oid == "DEV2_DEV_INFO":
            return {
                "modelName": "XGB430v Pro",
                "hardwareVersion": "XGB430v Pro v1.0",
                "softwareVersion": "0.2.0 Build 250808",
            }
        if oid == "DEV2_MANAGEMENT_SERVER":
            return {"enableCWMP": self.cwmp_enabled, "URL": "https://acs.digi.es"}
        if oid == "DEV2_HTTP_CFG":
            return {
                "httpRemoteEnabled": self.http_remote,
                "httpsRemoteEnabled": self.https_remote,
            }
        if oid == "DEV2_TELNET_CFG":
            return {
                "telnetLocalEnabled": self.telnet_local,
                "telnetRemoteEnabled": self.telnet_remote,
            }
        if oid == "DEV2_SSH_CFG":
            return {"localEnabled": self.ssh_local, "remoteEnabled": self.ssh_remote}
        if oid == "DEV2_USER_CFG":
            return {"adminDefaultPwd": self.admin_default_pwd}
        if oid == "DEV2_GPON_AUTH":
            return {"serialNumber": "TPLG12345678", "oltMode": "GPON"}
        return {}

    def dm_get_list(self, oid: str, data: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        _ = data
        if oid == "DEV2_ADT_LAN":
            return [{"stack": "1,0,0,0,0,0", "groupName": "Default", "IPAddress": self.lan_ip, "IPSubnetMask": "255.255.255.0"}]
        if oid == "DEV2_DHCPV4_SERVER_POOL":
            return [{"stack": "1,0,0,0,0,0"}]
        if oid == "DEV2_ADT_WAN":
            wans = [
                {"stack": "3,0,0,0,0,0", "name": "ipoe_voip", "accessMode": "PON", "connType": "StaticIP", "serviceType": "VOIP,TR069", "vlanID": "2", "enable": "1"},
                {"stack": "4,0,0,0,0,0", "name": "pppoe_20", "accessMode": "PON", "connType": "PPPoE", "serviceType": "Internet", "vlanID": "20", "vlanPr": "0", "enable": "0" if self.bridged else "1"},
            ]
            if self.bridged:
                wans.append({"stack": "5,0,0,0,0,0", "name": "gpon-bridge", "accessMode": "PON", "connType": "Bridge", "serviceType": "Others", "vlanID": "20", "vlanPr": "0", "enable": "1", "boundTSEthList": "ETH__4"})
            return wans
        if oid == "DEV2_ETH_INTF":
            return [
                {"alias": "LAN1", "status": self.lan1_status, "enable": "1"},
                {"alias": "LAN2", "status": "Down", "enable": "1"},
                {"alias": "LAN3", "status": "Down", "enable": "1"},
                {"alias": "LAN4", "status": "Down", "enable": "1"},
                {"alias": "LAN5", "status": self.lan5_status, "enable": "1"},
            ]
        if oid == "DEV2_ADT_WIFI_COMMON":
            return [
                {"stack": "1,0,0,0,0,0", "band": "2.4GHz", "primaryEnable": self.wifi_enabled},
                {"stack": "2,0,0,0,0,0", "band": "5GHz", "primaryEnable": self.wifi_enabled},
            ]
        return []

    def dm_set(self, oid: str, data: dict[str, Any]) -> None:
        if oid == "DEV2_MANAGEMENT_SERVER":
            self.cwmp_enabled = str(data["enableCWMP"])
        elif oid == "DEV2_HTTP_CFG":
            self.http_remote = str(data["httpRemoteEnabled"])
            self.https_remote = str(data["httpsRemoteEnabled"])
        elif oid == "DEV2_TELNET_CFG":
            self.telnet_local = str(data["telnetLocalEnabled"])
            self.telnet_remote = str(data["telnetRemoteEnabled"])
        elif oid == "DEV2_SSH_CFG":
            self.ssh_local = str(data["localEnabled"])
            self.ssh_remote = str(data["remoteEnabled"])
        elif oid == "DEV2_ADT_WIFI_COMMON":
            self.wifi_enabled = str(data["primaryEnable"])
        elif oid == "DEV2_ADT_LAN":
            self.lan_ip = str(data["IPAddress"])
        elif oid == "DEV2_ADT_WAN" and data.get("stack") == "4,0,0,0,0,0":
            self.bridged = str(data["enable"]) == "0"

    def dm_add(self, oid: str, data: dict[str, Any]) -> None:
        if oid == "DEV2_ADT_WAN" and data.get("connType") == "Bridge":
            self.bridged = True

    def dm_del(self, oid: str, stack: str) -> None:
        if oid == "DEV2_ADT_WAN" and stack == "5,0,0,0,0,0":
            self.bridged = False

    def dm_cgi(self, path: str, data: dict[str, Any]) -> None:
        if path == "/cgi/auth" and data.get("name") == "admin":
            self.admin_pwd = str(data["pwd"])
            self.admin_default_pwd = "0"


def test_connect_elevates_and_lands_on_reclaim_when_exposed() -> None:
    fake = FakeRouterClient("192.168.1.1")
    ctrl = GuiController(
        client_factory=lambda host, timeout: fake,
        discover_fn=lambda: "192.168.1.1",
    )
    boot = ctrl.bootstrap()
    assert boot["ok"] is True
    assert boot["discovered_host"] == "192.168.1.1"

    res = ctrl.connect("192.168.1.1", "sticker-1234")
    assert res["ok"] is True
    assert res["initial_tab"] == "reclaim"
    assert res["status"]["role"] == "admin"
    assert res["status"]["security"]["cwmp_enabled"] is True
    assert res["status"]["security"]["remote_open_count"] == 2
    assert len(res["status"]["ports"]) == 5


def test_lock_down_all_and_cwmp_and_wifi_toggles() -> None:
    fake = FakeRouterClient("192.168.1.1")
    ctrl = GuiController(client_factory=lambda host, timeout: fake, discover_fn=lambda: None)
    assert ctrl.connect("192.168.1.1", "sticker-1234")["ok"] is True

    locked = ctrl.lock_down_all()
    assert locked["ok"] is True
    assert locked["status"]["security"]["cwmp_enabled"] is False
    assert locked["status"]["security"]["remote_open_count"] == 0
    assert locked["status"]["security"]["wifi_enabled"] is True
    assert locked["prompt_rotate_admin"] is True

    wifi_off = ctrl.set_wifi(False)
    assert wifi_off["ok"] is True
    assert wifi_off["status"]["security"]["wifi_enabled"] is False

    wifi_on = ctrl.set_wifi(True)
    assert wifi_on["ok"] is True
    assert wifi_on["status"]["security"]["wifi_enabled"] is True


def test_rotate_admin_password_reauthenticates_and_disconnect_clears_state() -> None:
    fake = FakeRouterClient("192.168.1.1")
    ctrl = GuiController(client_factory=lambda host, timeout: fake, discover_fn=lambda: None)
    assert ctrl.connect("192.168.1.1", "sticker-1234")["ok"] is True

    rot = ctrl.rotate_admin_password("NewStrongPass99!")
    assert rot["ok"] is True
    assert fake.admin_pwd == "NewStrongPass99!"
    assert fake.username == "admin"

    disc = ctrl.disconnect()
    assert disc["ok"] is True
    assert ctrl.refresh_status()["error_code"] == "not_connected"


def test_bridge_lifecycle_and_management_ip_change() -> None:
    fake = FakeRouterClient("192.168.1.1")
    ctrl = GuiController(client_factory=lambda host, timeout: fake, discover_fn=lambda: None)
    assert ctrl.connect("192.168.1.1", "sticker-1234")["ok"] is True

    pre = ctrl.bridge_preflight()
    assert pre["ok"] is True
    assert pre["vlan_id"] == "20"
    assert pre["default_port"] == "ETH__4"
    assert pre["pppoe"][0]["username"] == "digi123@digi"

    applied = ctrl.apply_bridge("ETH__4", "20", "0")
    assert applied["ok"] is True
    assert applied["status"]["mode"]["is_bridged"] is True

    reverted = ctrl.revert_bridge_mode("20")
    assert reverted["ok"] is True
    assert reverted["status"]["mode"]["is_bridged"] is False

    ip_res = ctrl.change_management_ip("192.168.200.1", "255.255.255.0")
    assert ip_res["ok"] is True
    assert ip_res["new_ip"] == "192.168.200.1"
    assert fake.lan_ip == "192.168.200.1"
    assert ctrl.refresh_status()["error_code"] == "not_connected"


def test_backup_save_and_offline_decryption(tmp_path: Path) -> None:
    fake = FakeRouterClient("192.168.1.1")
    save_target = tmp_path / "router-backup.bin"
    dialogs = MockDialogProvider(open_path=save_target, save_path=save_target)
    ctrl = GuiController(
        client_factory=lambda host, timeout: fake,
        discover_fn=lambda: None,
        dialog_provider=dialogs,
    )
    assert ctrl.connect("192.168.1.1", "sticker-1234")["ok"] is True

    saved = ctrl.save_backup()
    assert saved["ok"] is True
    assert Path(saved["path"]).exists()
    if os.name == "posix":
        assert (Path(saved["path"]).stat().st_mode & 0o777) == 0o600

    ctrl.disconnect()
    offline = ctrl.open_offline_backup()
    assert offline["ok"] is True
    assert offline["credentials"]["pppoe"][0]["username"] == "digi123@digi"
    assert offline["credentials"]["gpon_sn"] == "TPLG12345678"


def test_login_lockout_maps_to_structured_error_without_retry() -> None:
    fake = FakeRouterClient("192.168.1.1")
    fake.lockout = True
    ctrl = GuiController(client_factory=lambda host, timeout: fake, discover_fn=lambda: None)
    res = ctrl.connect("192.168.1.1", "wrong")
    assert res["ok"] is False
    assert res["error_code"] == "login_locked"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_gui_api.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'xgb430v_bridge.gui_api'`.

- [ ] **Step 3: Implement `src/xgb430v_bridge/gui_api.py`**

Implement `DialogProvider` and `GuiController` in `src/xgb430v_bridge/gui_api.py`:
- Guard all client reads/writes with `self._lock = threading.Lock()`.
- Format `RouterStatus` into a clean, frontend-ready dictionary via `_serialize_status(status, role, host)`:
  - `model`, `hardware_version`, `firmware_version`, `host`, `lan_ip`, `lan_mask`, `role`
  - `mode`: `{"is_bridged": bool, "bridge_eth": str, "bridge_port_label": str, "vlan_id": str, "vlan_pr": str, "voip_configured": bool}`
  - `security`: `{"cwmp_enabled": bool, "acs_url_set": bool, "remote_open_count": int, "remote_flags": {"http_remote": bool, "https_remote": bool, "telnet_local": bool, "telnet_remote": bool, "ssh_local": bool, "ssh_remote": bool}, "admin_default_pwd": bool, "wifi_enabled": bool, "wifi_bands": list[str], "wired_mgmt_ports": list[str], "is_reclaimed": bool}`
  - `ports`: ordered list from `status.eth_port_labels` & `status.eth_port_aliases`, each `{"eth_id", "alias", "label", "is_recommended", "is_bridged", "status"}`
  - `default_bridge_eth`: `status.default_bridge_eth`
- Map exceptions cleanly: `LoginLockedError -> "login_locked"`, `SessionBusyError -> "session_busy"`, `AuthError -> "auth_failed"`, `BackupError` containing `"AES"` `-> "aes_unsupported"`, other `BackupError -> "invalid_backup"`, `httpx.HTTPError` / `OSError -> "unreachable"`, `ValueError -> "invalid_input"`, `RouterError -> "generic"`.
- In `disconnect()` and after `change_management_ip()`, call `client.logout()` / `client.close()` suppressing errors, then reset `self._client = None`, `self._active_password = ""`, `self._cached_creds = None`, `self._host = ""`.
- In `save_backup()` and `save_setup_summary()` and `export_offline_xml()`, write files with `0o600` permissions on POSIX (`if os.name == "posix": os.chmod(path, 0o600)`).
- Never print passwords or credentials to stdout/stderr.

- [ ] **Step 4: Run tests and lint**

Run: `uv run ruff check src tests && uv run pytest tests/test_gui_api.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/xgb430v_bridge/gui_api.py tests/test_gui_api.py
git commit -m "feat: add thread-safe GuiController bridge API for RouterReclaim"
```

---

### Task 4: RouterReclaim Native-Style Frontend (`gui_assets/`)

**Files:**
- Create: `src/xgb430v_bridge/gui_assets/index.html`
- Create: `src/xgb430v_bridge/gui_assets/styles.css`
- Create: `src/xgb430v_bridge/gui_assets/app.js`
- Test: `tests/test_gui_assets.py`

**Interfaces:**
- Consumes: Every `GuiController` method via `window.pywebview.api.*` and every translation key in [gui_i18n.py](file:///Users/jon.robbins/GitHub/xgb430v-bridge-tui/src/xgb430v_bridge/gui_i18n.py)
- Produces: Complete self-contained HTML, CSS, and JS files embedded by [gui.py](file:///Users/jon.robbins/GitHub/xgb430v-bridge-tui/src/xgb430v_bridge/gui.py)

- [ ] **Step 1: Write failing asset validation tests in `tests/test_gui_assets.py`**

```python
"""Static structural and design-constraint checks for RouterReclaim GUI assets."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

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
    assert "class=\"pill" not in html


def test_all_data_i18n_keys_exist_in_translation_catalogue() -> None:
    html = (ASSETS_DIR / "index.html").read_text(encoding="utf-8")
    js = (ASSETS_DIR / "app.js").read_text(encoding="utf-8")
    en_keys = set(GUI_TRANSLATIONS["en"].keys())

    html_keys = set(re.findall(r'data-i18n="([a-z0-9_]+)"', html))
    js_keys = set(re.findall(r'\bt\(\s*["\']([a-z0-9_]+)["\']', js))
    assert html_keys, "Expected data-i18n keys in index.html"
    assert js_keys, "Expected t(...) calls in app.js"

    missing = (html_keys | js_keys) - en_keys
    assert not missing, f"Missing translation keys: {sorted(missing)}"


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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_gui_assets.py -v`
Expected: FAIL with `FileNotFoundError` for `gui_assets/index.html`.

- [ ] **Step 3: Create `index.html`, `styles.css`, and `app.js`**

Implement all three files under `src/xgb430v_bridge/gui_assets/`:
1. **`index.html`**:
   - Clean `<style>/*__INLINE_CSS__*/</style>` and `<script>/*__INLINE_JS__*/</script>` markers (inlined by `gui.py` so zero localhost server and zero `file://` CORS issues).
   - Top app bar: `RouterReclaim` wordmark + `<select id="lang-select">` (`English`, `Català`, `Español`).
   - **Connect View** (`#view-connect`): centered hairline inset panel with auto-discovered host input + Re-detect button, single password input with helper text explaining sticker `user` or `admin` password, primary **Connect** button, inline calm status/error area, quiet **"Open an offline backup file…"** button, and recovery footer.
   - **Offline Backup View** (`#view-offline`): read-only inspection view reachable from Connect screen with Back button, masked/revealable PPPoE, GPON SN, SIP VoIP, and router account rows with Copy buttons, plus **Export Decrypted XML…** button.
   - **Connected Workspace Shell** (`#view-app`):
     - Left sidebar (`215px`): device model/IP/role header, 4 navigation buttons (`Overview`, `Reclaim & Security`, `Bridge Mode` with quiet `Optional` label, `Backups & Details`), live `● Connected` + firmware build + **Disconnect** button.
     - **Overview pane** (`#pane-overview`): Refresh button, 2×2 Summary inset grid, dynamic Back-Panel Ethernet Ports strip, recovery reassurance footer.
     - **Reclaim & Security pane** (`#pane-reclaim`): primary **Lock Down All** button, Operator & Remote Access group (*Block DIGI remote control* with native two-way switch; *Turn off remote login & debug access* with lock-only `Close All…` button / `● Closed` state), Accounts & Wireless group (*Replace factory admin password* with `Change Password…` button; *Router Wi-Fi radios* with native two-way switch).
     - **Bridge Mode pane** (`#pane-bridge`): *Enable Fibre Bridge Mode* (`Set Up Bridge…`), *Management address* (`Change IP…`), *Return to standard router mode* (`Revert to Routed…`).
     - **Backups & Details pane** (`#pane-backups`): primary **Save Backup…** button, masked-by-default expandable/revealable sections for Internet login (PPPoE), Fibre serial & landline (GPON SN / SIP), Router accounts, and **Open Backup File…** offline inspector.
   - Reusable native-style modal overlay (`#modal-overlay`) supporting confirmations, password rotation, multi-step Bridge Mode setup + post-setup cable link verification, and Change Management IP.
2. **`styles.css`**:
   - Follows the approved mockup aesthetic faithfully: system font stack, OS-aware `@media (prefers-color-scheme: dark)`, crisp 1px borders (`#e2e2e7` light / `#38383c` dark), `6px` button radius, `8px` grouped inset boxes, single restrained accent (`#0066cc` light / `#0a84ff` dark), 7px solid status dots (`.s-dot.ok`, `.warn`, `.bad`, `.off`), native toggle switches (`.switch`, `.switch.on`), `user-select: none` on UI chrome and `user-select: text` on `.selectable` values/inputs, **zero pill badges / zero `border-radius: 999px`**.
3. **`app.js`**:
   - Waits for `pywebviewready` event (or immediate `window.pywebview?.api`).
   - Implements `t(key, params)` for live instant language switching without disconnecting.
   - Disables browser context menu except inside `input`, `textarea`, and `.selectable`.
   - Binds `Escape` to close modals and `Cmd/Ctrl+R` (when connected) to refresh router status rather than reloading the WebView.
   - Wires every control, confirmation guardrail, Wi-Fi lockout warning when `status.security.wired_mgmt_ports.length === 0`, Lock Down All follow-up admin password prompt, Bridge Mode backup + PPPoE reveal-before-cut + live link check, and clipboard copy (`navigator.clipboard.writeText` with textarea fallback).

- [ ] **Step 4: Run tests and lint**

Run: `uv run ruff check src tests && uv run pytest tests/test_gui_assets.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/xgb430v_bridge/gui_assets/ tests/test_gui_assets.py
git commit -m "feat: add RouterReclaim native desktop HTML/CSS/JS frontend"
```

---

### Task 5: PyWebView Launcher, Optional Dependency Extra & Minimal App Icon

**Files:**
- Create: `src/xgb430v_bridge/gui.py`
- Create: `packaging/icons/routerreclaim.svg`
- Create: `scripts/generate-icons.py`
- Generate: `packaging/icons/RouterReclaim.icns` and `packaging/icons/RouterReclaim.ico`
- Modify: `pyproject.toml:19-30`
- Test: `tests/test_gui_launcher.py`

**Interfaces:**
- Consumes: `GuiController`, `DialogProvider` from [gui_api.py](file:///Users/jon.robbins/GitHub/xgb430v-bridge-tui/src/xgb430v_bridge/gui_api.py); assets in `src/xgb430v_bridge/gui_assets/`
- Produces:
  - `resolve_assets_dir() -> Path`
  - `build_html_document(assets_dir: Path | None = None) -> str`
  - `normalize_dialog_result(result: Any) -> Path | None`
  - `PyWebViewDialogProvider`
  - `main(argv: list[str] | None = None) -> int` (bound to `routerreclaim` console/GUI script)

- [ ] **Step 1: Write failing tests in `tests/test_gui_launcher.py`**

```python
"""Tests for RouterReclaim GUI launcher HTML assembly, resource lookup, and dialog helpers."""

from __future__ import annotations

from pathlib import Path

from xgb430v_bridge.gui import (
    build_html_document,
    normalize_dialog_result,
    resolve_assets_dir,
)


def test_resolve_assets_dir_and_build_html_document() -> None:
    assets = resolve_assets_dir()
    assert (assets / "index.html").is_file()

    html = build_html_document(assets)
    assert "/*__INLINE_CSS__*/" not in html
    assert "/*__INLINE_JS__*/" not in html
    assert "RouterReclaim" in html
    assert "window.pywebview" in html


def test_normalize_dialog_result_handles_macos_and_windows_shapes() -> None:
    assert normalize_dialog_result(None) is None
    assert normalize_dialog_result([]) is None
    assert normalize_dialog_result(()) is None
    assert normalize_dialog_result("/tmp/a.bin") == Path("/tmp/a.bin")
    assert normalize_dialog_result(["/tmp/b.bin"]) == Path("/tmp/b.bin")
    assert normalize_dialog_result(("/tmp/c.bin",)) == Path("/tmp/c.bin")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_gui_launcher.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'xgb430v_bridge.gui'`.

- [ ] **Step 3: Implement `src/xgb430v_bridge/gui.py` and update `pyproject.toml`**

1. Create `src/xgb430v_bridge/gui.py`:

```python
"""RouterReclaim desktop GUI launcher powered by PyWebView."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from xgb430v_bridge.gui_api import GuiController

WEBVIEW2_URL = "https://developer.microsoft.com/en-us/microsoft-edge/webview2/"


def resolve_assets_dir() -> Path:
    """Locate bundled `gui_assets` in both source checkout and PyInstaller frozen builds."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        frozen = Path(meipass) / "xgb430v_bridge" / "gui_assets"
        if frozen.is_dir():
            return frozen
    return Path(__file__).resolve().parent / "gui_assets"


def build_html_document(assets_dir: Path | None = None) -> str:
    """Inline CSS and JS into `index.html` so PyWebView needs no localhost HTTP server."""
    base = assets_dir or resolve_assets_dir()
    html = (base / "index.html").read_text(encoding="utf-8")
    css = (base / "styles.css").read_text(encoding="utf-8")
    js = (base / "app.js").read_text(encoding="utf-8")
    return html.replace("/*__INLINE_CSS__*/", css, 1).replace("/*__INLINE_JS__*/", js, 1)


def normalize_dialog_result(result: Any) -> Path | None:
    """Normalise PyWebView file dialog return values across v5/v6 and macOS/Windows."""
    if not result:
        return None
    if isinstance(result, (list, tuple)):
        return Path(result[0]) if result[0] else None
    return Path(str(result))


class PyWebViewDialogProvider:
    """Native OS Open/Save file dialog bridge backed by the active PyWebView window."""

    def __init__(self, webview_module: Any) -> None:
        self._webview = webview_module
        self.window: Any = None

    def _dialog_type(self, name: str) -> Any:
        enum_cls = getattr(self._webview, "FileDialog", None)
        if enum_cls is not None and hasattr(enum_cls, name):
            return getattr(enum_cls, name)
        return getattr(self._webview, f"{name}_DIALOG")

    def open_file(self, title: str, file_types: tuple[str, ...]) -> Path | None:
        _ = title
        win = self.window or self._webview.active_window()
        if win is None:
            return None
        res = win.create_file_dialog(
            self._dialog_type("OPEN"),
            allow_multiple=False,
            file_types=file_types,
        )
        return normalize_dialog_result(res)

    def save_file(
        self,
        title: str,
        default_name: str,
        file_types: tuple[str, ...],
    ) -> Path | None:
        _ = title
        win = self.window or self._webview.active_window()
        if win is None:
            return None
        res = win.create_file_dialog(
            self._dialog_type("SAVE"),
            save_filename=default_name,
            file_types=file_types,
        )
        return normalize_dialog_result(res)


def _show_windows_error(title: str, message: str) -> None:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, message, title, 0x10)  # type: ignore[attr-defined]
            return
        except Exception:
            pass
    print(f"{title}: {message}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    _ = argv
    try:
        import webview  # type: ignore[import-not-found]
    except ImportError:
        print(
            "RouterReclaim GUI requires the optional 'gui' extra (`uv sync --extra gui`).\n"
            "On Linux or headless terminals, use `xgb430v-bridge` for the TUI/CLI.",
            file=sys.stderr,
        )
        return 1

    dialogs = PyWebViewDialogProvider(webview)
    controller = GuiController(dialog_provider=dialogs)
    html_doc = build_html_document()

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
    except Exception as exc:
        if sys.platform == "win32":
            _show_windows_error(
                "RouterReclaim — WebView2 Required",
                "RouterReclaim requires Microsoft Edge WebView2 Runtime to display its window.\n\n"
                f"Install it from: {WEBVIEW2_URL}\n\nDetails: {exc}",
            )
            return 1
        raise
    finally:
        controller.disconnect()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

2. Update [pyproject.toml](file:///Users/jon.robbins/GitHub/xgb430v-bridge-tui/pyproject.toml):

```diff
 [project.optional-dependencies]
+gui = [
+    "pywebview>=5.0",
+]
 dev = [
     "pytest>=8.0.0",
     "ruff>=0.6.0",
 ]
 
 [project.scripts]
 xgb430v-bridge = "xgb430v_bridge.cli:main"
+routerreclaim = "xgb430v_bridge.gui:main"
```

3. Create minimal geometric `packaging/icons/routerreclaim.svg` (restrained rounded squircle in slate `#1f2937` / `#0066cc` accent with a crisp white shield + locked centre motif) and `scripts/generate-icons.py` (using pure Python / macOS `sips` + `iconutil` or Pillow-free PNG+ICO/ICNS generation) to generate `packaging/icons/RouterReclaim.icns` and `packaging/icons/RouterReclaim.ico`. Run `python3 scripts/generate-icons.py` and verify both `.icns` and `.ico` files exist and are valid.

- [ ] **Step 4: Run tests, lint, and local macOS GUI smoke check**

Run: `uv run ruff check src tests && uv run pytest -v`
Expected: PASS (all tests including `tests/test_gui_launcher.py`).

- [ ] **Step 5: Commit**

```bash
git add src/xgb430v_bridge/gui.py pyproject.toml packaging/icons/ scripts/generate-icons.py tests/test_gui_launcher.py
git commit -m "feat: add PyWebView RouterReclaim launcher, gui extra, and app icons"
```

---

### Task 6: macOS `.dmg` & Windows `.exe` Release Pipeline and Documentation

**Files:**
- Modify: `scripts/build-macos-dmg.sh`
- Remove: `packaging/macos/launcher.c`
- Modify: `.github/workflows/release.yml`
- Modify: `README.md`, `README.ca.md`, `README.es.md`

**Interfaces:**
- Consumes: `src/xgb430v_bridge/gui.py`, `src/xgb430v_bridge/gui_assets/`, `packaging/icons/RouterReclaim.icns`, `packaging/icons/RouterReclaim.ico`, `pyproject.toml` `[gui]` extra
- Produces:
  - `dist/RouterReclaim.app` and `dist/RouterReclaim-macos-arm64.dmg` (macOS signed & notarised GUI bundle)
  - `release-assets/RouterReclaim-windows-x86_64.exe` (Windows single-file GUI executable in CI)
  - `release-assets/xgb430v-bridge-linux-x86_64` (unchanged Linux TUI/CLI binary in CI)

- [ ] **Step 1: Update `scripts/build-macos-dmg.sh` and remove `packaging/macos/launcher.c`**

Update [scripts/build-macos-dmg.sh](file:///Users/jon.robbins/GitHub/xgb430v-bridge-tui/scripts/build-macos-dmg.sh):
- Set `APP_NAME="RouterReclaim.app"`, `BUNDLE_ID="${BUNDLE_ID:-com.jonrobbins.routerreclaim}"`, `DMG_NAME="RouterReclaim-macos-${ARCH}.dmg"`.
- Sync with GUI extra (`uv sync --extra gui`) and install `pyinstaller`.
- Build `RouterReclaim.app` directly via PyInstaller:

```bash
uv run pyinstaller \
  --noconfirm \
  --clean \
  --onedir \
  --windowed \
  --name RouterReclaim \
  --icon "$ROOT_DIR/packaging/icons/RouterReclaim.icns" \
  --osx-bundle-identifier "$BUNDLE_ID" \
  --specpath "$ROOT_DIR/build" \
  --distpath "$DIST_DIR/pyi" \
  --collect-all webview \
  --add-data "$ROOT_DIR/src/xgb430v_bridge/gui_assets:xgb430v_bridge/gui_assets" \
  src/xgb430v_bridge/gui.py
```

- Move `$DIST_DIR/pyi/RouterReclaim.app` to `$APP_PATH` and stamp `CFBundleDisplayName` (`RouterReclaim`), `CFBundleShortVersionString` (`$VERSION`), `CFBundleVersion` (`$VERSION`), `LSMinimumSystemVersion` (`12.0`), and `NSHighResolutionCapable` (`true`) via `/usr/libexec/PlistBuddy`.
- Deep-sign every nested Mach-O binary/dylib/so inside `$APP_PATH/Contents/Frameworks` and `$APP_PATH/Contents/Resources` first, then `$APP_PATH/Contents/MacOS/RouterReclaim`, then `$APP_PATH`, verify with `codesign --verify --deep --strict --verbose=2 "$APP_PATH"`, notarise & staple `.app`, assemble DMG with `-volname "RouterReclaim"`, sign + notarise + staple DMG.
- Remove `packaging/macos/launcher.c` (`git rm packaging/macos/launcher.c`).

- [ ] **Step 2: Update `.github/workflows/release.yml`**

In [.github/workflows/release.yml](file:///Users/jon.robbins/GitHub/xgb430v-bridge-tui/.github/workflows/release.yml):
1. Keep `test` job on `ubuntu-latest` (`uv sync --extra dev`, `ruff check`, `pytest -v` — zero GUI dependency on Linux!).
2. Split `build-binaries` cleanly into:
   - `build-linux-tui` (`ubuntu-latest`): unchanged (`uv sync`, PyInstaller `--onefile` on `cli.py`, uploads `xgb430v-bridge-linux-x86_64`).
   - `build-windows-gui` (`windows-latest`): `uv sync --extra gui`, `uv pip install pyinstaller`, builds `RouterReclaim-windows-x86_64.exe`:

```yaml
      - name: Build Windows GUI executable
        shell: bash
        run: |
          uv run pyinstaller \
            --noconfirm \
            --clean \
            --onefile \
            --windowed \
            --name RouterReclaim \
            --icon packaging/icons/RouterReclaim.ico \
            --collect-all webview \
            --collect-all pythonnet \
            --hidden-import clr \
            --add-data "src/xgb430v_bridge/gui_assets;xgb430v_bridge/gui_assets" \
            src/xgb430v_bridge/gui.py
          mkdir -p release-assets
          cp dist/RouterReclaim.exe release-assets/RouterReclaim-windows-x86_64.exe
```

3. Update `build-macos-dmg` to upload `dist/RouterReclaim-macos-arm64.dmg`.

- [ ] **Step 3: Update `README.md`, `README.ca.md`, and `README.es.md`**

Update the Quick Start / Standalone download sections in all three READMEs to highlight:
- **macOS (Apple Silicon):** `RouterReclaim-macos-arm64.dmg` (`RouterReclaim.app` — standalone desktop GUI, Developer ID signed & notarised)
- **Windows:** `RouterReclaim-windows-x86_64.exe` (standalone desktop GUI)
- **Linux:** `xgb430v-bridge-linux-x86_64` (standalone TUI/CLI)
- Running GUI from source: `uv sync --extra gui && uv run routerreclaim`
- Note that security lockdown (removing DIGI TR-069/remote access) is standalone and Bridge Mode is optional.

- [ ] **Step 4: Verify tests, lint, and local macOS DMG build**

Run:
1. `uv run ruff check src tests && uv run pytest -v`
2. `./scripts/build-macos-dmg.sh` (without `NOTARY_PROFILE` unless set; verify `dist/RouterReclaim.app` and `dist/RouterReclaim-macos-arm64.dmg` build cleanly and `codesign --verify --deep --strict` passes if Developer ID identity is present).

- [ ] **Step 5: Commit**

```bash
git add scripts/build-macos-dmg.sh .github/workflows/release.yml README.md README.ca.md README.es.md
git rm packaging/macos/launcher.c
git commit -m "build: package RouterReclaim GUI for macOS DMG and Windows EXE"
```
