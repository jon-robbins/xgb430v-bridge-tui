"""Lightweight internationalisation (English, Catalan, Spanish) following system locale."""

from __future__ import annotations

import locale
import os
import re
import subprocess
import sys
from collections.abc import Mapping

SUPPORTED_LANGS = ("en", "ca", "es")
LANG_LABELS = {
    "en": "English",
    "ca": "Català",
    "es": "Español",
}

_ACTIVE_LANG: str | None = None


def _normalize_lang(raw: str | None) -> str | None:
    if not raw:
        return None
    token = raw.strip().lower()
    if not token or token in ("c", "posix", "c.utf-8", "c.utf8", "auto"):
        return None
    # Handle colon-separated LANGUAGE lists (e.g. "ca:es:en")
    for part in token.split(":"):
        code = re.split(r"[-_.@]", part.strip())[0]
        if code in SUPPORTED_LANGS:
            return code
    return None


def _detect_macos_lang() -> str | None:
    try:
        out = subprocess.check_output(
            ["defaults", "read", "-g", "AppleLanguages"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    for match in re.finditer(r'"([A-Za-z0-9_-]+)"', out):
        lang = _normalize_lang(match.group(1))
        if lang:
            return lang
    return None


def _detect_windows_lang() -> str | None:
    try:
        import ctypes

        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()  # type: ignore[attr-defined]
        primary = lang_id & 0x3FF
        if primary == 0x03:  # LANG_CATALAN
            return "ca"
        if primary == 0x0A:  # LANG_SPANISH
            return "es"
        if primary == 0x09:  # LANG_ENGLISH
            return "en"
    except (AttributeError, ImportError, OSError):
        return None
    return None


def detect_language(
    env: Mapping[str, str] | None = None,
    *,
    platform: str | None = None,
) -> str:
    """Detect preferred language (`en`, `ca`, or `es`) from environment and OS settings."""
    env_map = os.environ if env is None else env
    plat = sys.platform if platform is None else platform

    # 1. Explicit tool override
    override = _normalize_lang(env_map.get("XGB430V_LANG"))
    if override:
        return override

    # 2. Standard POSIX locale variables
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        lang = _normalize_lang(env_map.get(var))
        if lang:
            return lang

    # 3. OS-native UI language (important when launched via macOS .app or Windows double-click)
    if plat == "darwin":
        mac_lang = _detect_macos_lang()
        if mac_lang:
            return mac_lang
    elif plat == "win32":
        win_lang = _detect_windows_lang()
        if win_lang:
            return win_lang

    # 4. Python locale fallback
    try:
        loc_lang, _ = locale.getlocale()
        lang = _normalize_lang(loc_lang)
        if lang:
            return lang
    except ValueError:
        pass

    return "en"


def get_language() -> str:
    global _ACTIVE_LANG
    if _ACTIVE_LANG is None:
        _ACTIVE_LANG = detect_language()
    return _ACTIVE_LANG


def set_language(lang: str | None) -> str:
    """Set active language (`en`, `ca`, `es`, or `auto`/None to auto-detect)."""
    global _ACTIVE_LANG
    if not lang or lang.strip().lower() == "auto":
        _ACTIVE_LANG = detect_language()
    else:
        norm = _normalize_lang(lang)
        _ACTIVE_LANG = norm or "en"
    return _ACTIVE_LANG


def t(key: str, **kwargs: object) -> str:
    """Look up a translated string for the active language, with English fallback."""
    lang = get_language()
    template = STRINGS.get(lang, STRINGS["en"]).get(key) or STRINGS["en"][key]
    return template.format(**kwargs) if kwargs else template


STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "enabled": "ENABLED",
        "disabled": "disabled",
        "unknown": "unknown",
        "all_lan_ports": "all LAN ports",
        "any_lan_port": "any LAN port",
        "banner_subtitle": "GPON Bridge Mode & hardening for DIGI Spain TP-Link XGB430v / XGB430v Pro",
        "banner_note": "No browser extension or hardware modification required.",
        "discover_searching": "Looking for DIGI router on 192.168.1.1 / 192.168.200.1...",
        "discover_found": "✓ Found TP-Link GDPR router at {host}",
        "prompt_router_ip": "Router IP address:",
        "prompt_router_pwd": "Router password (from the sticker on the router, or your admin password):",
        "connecting": "Connecting to {host}...",
        "login_failed": "Connection / login failed:",
        "connected_as": "✓ Connected to {url} as `{user}`",
        "overview_router": "Router",
        "overview_mode": "Mode",
        "mode_bridge_active": "✓ Bridge Mode active",
        "mode_bridge_and_pppoe": "! Bridge exists, but DIGI PPPoE is still on",
        "mode_routed_stock": "Routed Mode (stock DIGI)",
        "overview_guard": "Auto-Reset Guard",
        "guard_protected": "✓ Protected (DIGI TR-069 off)",
        "guard_exposed": "✗ Exposed (DIGI TR-069 on — can revert bridge)",
        "overview_landline": "DIGI Landline",
        "landline_separate": "✓ Separate VLAN {vlan} (untouched by bridge)",
        "overview_remote": "Remote Access",
        "remote_blocked": "✓ Blocked (remote web, Telnet & SSH off)",
        "remote_open": "! Remote web or Telnet/SSH open",
        "overview_wifi": "DIGI Wi-Fi",
        "wifi_on": "On ({bands})",
        "wifi_off": "✓ Off",
        "overview_mgmt_ip": "Management IP",
        "mgmt_ip_clash": "192.168.1.1 (may clash with your own router)",
        "title_overview_ready": "Router Overview — Bridge Ready",
        "title_overview": "Router Overview",
        "tech_title": "Technical Router Status",
        "tech_model": "Model",
        "tech_firmware": "Firmware",
        "tech_lan_ip": "LAN IP",
        "tech_gpon_present": "(present — use Backup & Credentials to view)",
        "tech_remote_web": "Remote Web",
        "tech_wan_table": "WAN Interfaces (DEV2_ADT_WAN)",
        "col_name": "Name",
        "col_mode": "Mode",
        "col_type": "Type",
        "col_service": "Service",
        "col_vlan": "VLAN",
        "col_en": "En",
        "col_status": "Status",
        "col_bound_port": "Bound Port",
        "col_nodhcp": "NoDHCP",
        "creds_title": "Extracted Router & ONT Credentials (in memory)",
        "creds_col_category": "Category",
        "creds_col_user": "Username / Key",
        "creds_col_pass": "Password / Value",
        "creds_router_account": "Router Account",
        "creds_gpon_serial": "GPON Serial",
        "creds_gpon_sn_key": "SN (for own ONT)",
        "creds_password_key": "Password",
        "creds_empty": "(empty)",
        "creds_internet_vlan": "Internet VLAN",
        "creds_vlan_key": "802.1Q / Priority",
        "creds_olt_mode": "GPON OLT Mode",
        "confirm_apply": "Apply these changes to the router?",
        "wifi_already_off": "✓ DIGI Wi-Fi radios already off.",
        "confirm_wifi_off_safe": "Turn off DIGI Wi-Fi ({bands})? (Wired management detected on {ports} — safe to disable)",
        "wifi_no_wired_warn": "⚠ No wired management cable detected on LAN1-LAN4.",
        "wifi_no_wired_detail": "Turning off DIGI Wi-Fi now will disconnect you until you plug into LAN1-LAN4.",
        "confirm_wifi_off_still": "Still turn off DIGI Wi-Fi ({bands})?",
        "confirm_wifi_off_final": "Confirm: disconnect DIGI Wi-Fi even though no wired LAN1-LAN4 cable is Up?",
        "confirm_show_pppoe_pwd": "Show DIGI PPPoE password now so you can copy it into your own router?",
        "pppoe_proto": "Protocol",
        "pppoe_proto_val": "PPPoE (untagged — do NOT set a VLAN tag on your router)",
        "pppoe_user": "Username",
        "pppoe_user_fallback": "(run Backup & Credentials to view)",
        "pppoe_pass": "Password",
        "pppoe_mtu_ipv6": "MTU / IPv6",
        "final_checks_title": "Final checks for your own router",
        "wan_cable_up": "✓ WAN cable detected:",
        "wan_cable_is_up": "DIGI {port} is Up.",
        "wan_cable_missing": "! No link on DIGI {port}.",
        "wan_cable_plug_in": "Plug it into your router's WAN port.",
        "confirm_recheck_wan": "Re-check WAN cable now?",
        "wan_cable_still_down": "Still no link on DIGI {port}.",
        "wan_cable_label": "WAN cable:",
        "wan_cable_arrow": "DIGI [cyan]{port}[/cyan] -> your router's WAN port.",
        "pppoe_heading_after": "PPPoE settings for your router",
        "mgmt_link_detected": "✓ Management link detected:",
        "mgmt_link_ports_up": "DIGI {ports} Up -> [cyan]http://{ip}/[/cyan]",
        "confirm_want_mgmt": "\nWant wired access to http://{ip}/ from your own Wi-Fi?",
        "mgmt_step_1": "  1. Patch cable: DIGI [cyan]LAN1-LAN4[/cyan] -> spare port on your router.",
        "mgmt_step_2": "  2. Set that port to static [cyan]{prefix}.2/24[/cyan] (NAT on, no gateway).",
        "all_done": "✓ All done!",
        "wizard_title": "Guided Bridge Setup",
        "wizard_detected_vlan": "Auto-detected fibre Internet VLAN {vlan}.",
        "wizard_voip_untouched": " DIGI landline VoIP (VLAN {vlan}) will NOT be touched.",
        "confirm_save_backup": "Save a private backup of current settings (./xgb430v-backup-{ts}.bin)?",
        "bridge_port_existing": "✓ Bridge port already configured:",
        "port_link_up": "{base} [link Up]",
        "port_all_lan": "All LAN ports (full-LAN bridge)",
        "prompt_bridge_port": "Which port connects to your own router's WAN?",
        "confirm_replace_admin": "Replace the default DIGI `admin` password with one only you know?",
        "panel_save_pwd_now": "Save this password in your password manager NOW",
        "label_username": "Username:",
        "label_new_password": "New Password:",
        "confirm_saved_admin": "Confirm you have saved this new `admin` password:",
        "skip_admin_rotate": "Skipping `admin` password rotation (not confirmed saved).",
        "admin_already_rotated": "✓ `admin` password already rotated from default.",
        "confirm_move_lan_ip": "Move DIGI management IP from 192.168.1.1 to 192.168.200.1 (avoids clash with your own router on 192.168.1.1)?",
        "plan_save_backup": "Save private encrypted backup (0600) -> {path}",
        "plan_rotate_admin": "Rotate `admin` password and re-verify login",
        "plan_bridge_title": "Bridge Setup Plan",
        "cancelled_no_changes": "Cancelled — no changes made.",
        "status_saving_backup": "Saving backup & reading PPPoE credentials...",
        "backup_saved": "✓ Backup saved (0600): {path}",
        "pppoe_heading_before": "Copy your DIGI PPPoE settings BEFORE switching to Bridge Mode",
        "confirm_switch_now": "Ready to switch the DIGI router to Bridge Mode now?",
        "stopped_before_wan": "Stopped before switching WAN — your backup is saved.",
        "status_enabling_bridge": "Disabling TR-069 and enabling GPON Bridge Mode...",
        "done_bridge_active": "✓ TR-069 disabled & GPON Bridge Mode active",
        "status_applying_hardening": "Applying security hardening...",
        "done_remote_disabled": "✓ Remote access & CLI disabled",
        "status_rotating_admin": "Rotating `admin` password and verifying login...",
        "done_admin_rotated": "✓ `admin` password rotated and verified",
        "summary_saved": "✓ Saved setup summary (no passwords) -> {path}",
        "status_moving_lan_ip": "Moving DIGI LAN IP to {ip}...",
        "done_lan_ip_moved": "✓ LAN IP moved -> http://{ip}/",
        "remote_already_disabled": "✓ Remote HTTP/HTTPS, Telnet & SSH already disabled.",
        "confirm_replace_default_admin": "Replace default DIGI `admin` password?",
        "confirm_rotate_admin": "Rotate `admin` password?",
        "prompt_new_admin_mode": "New `admin` password:",
        "choice_gen_pwd": "Generate strong 18-char password",
        "choice_manual_pwd": "Enter my own password",
        "panel_save_before_continue": "Save this password NOW before continuing",
        "prompt_enter_new_admin": "Enter new `admin` password:",
        "prompt_confirm_new_admin": "Confirm new `admin` password:",
        "pwds_mismatch": "Passwords did not match — skipping rotation.",
        "plan_rotate_admin_auth": "Rotate `admin` password via /cgi/auth and verify new login",
        "nothing_to_harden": "Nothing left to harden.",
        "plan_hardening_title": "Security & Hardening Plan",
        "done_hardening_applied": "✓ Security hardening applied.",
        "menu_prompt": "\nWhat would you like to do?",
        "menu_wizard": "Set up Bridge Mode (Guided)",
        "menu_harden": "Security & Hardening",
        "menu_backup": "Backup & Credentials",
        "menu_revert": "Revert to Routed Mode",
        "menu_advanced": "Advanced Tools  ›",
        "menu_exit": "Exit",
        "logging_out": "Logging out cleanly...",
        "adv_prompt": "Advanced Tools:",
        "adv_tech": "Technical Status (WAN / TR-181 table)",
        "adv_lan_ip": "Change LAN IP",
        "adv_refresh": "Refresh overview",
        "adv_lang": "Language / Idioma ({lang})",
        "adv_back": "‹ Back",
        "prompt_language": "Select interface language:",
        "lang_updated": "✓ Language set to {lang}.",
        "confirm_save_raw_backup": "Save raw encrypted `_backupcfg.bin` to disk?",
        "prompt_backup_path": "Backup output path:",
        "status_downloading_backup": "Downloading and decrypting backup...",
        "saved_encrypted_backup": "Saved encrypted backup (0600): {path}",
        "confirm_reveal_creds": "Reveal plaintext credentials in this terminal?",
        "prompt_new_lan_ip": "New LAN IP:",
        "note_lan_ip_drop": "Note: changing LAN IP will drop this session until you reconnect at {ip}.",
        "plan_lan_ip_title": "LAN IP Change Preview",
        "lan_ip_submitted": "LAN IP change submitted. Reconnect at http://{ip}/",
        "plan_revert_title": "Revert to Routed Mode Preview",
        "status_reverting": "Reverting to routed PPPoE...",
        "done_reverted": "Reverted to routed PPPoE.",
        "op_failed": "Operation failed:",
        "press_enter_close": "\nPress Enter to close...",
    },
    "ca": {
        "enabled": "ACTIVAT",
        "disabled": "desactivat",
        "unknown": "desconegut",
        "all_lan_ports": "tots els ports LAN",
        "any_lan_port": "qualsevol port LAN",
        "banner_subtitle": "Mode Bridge GPON i enduriment per a TP-Link XGB430v / XGB430v Pro de DIGI Espanya",
        "banner_note": "Sense extensions de navegador ni modificacions de maquinari.",
        "discover_searching": "Cercant el router DIGI a 192.168.1.1 / 192.168.200.1...",
        "discover_found": "✓ Router TP-Link GDPR trobat a {host}",
        "prompt_router_ip": "Adreça IP del router:",
        "prompt_router_pwd": "Contrasenya del router (de l'etiqueta del router o la teva contrasenya d'admin):",
        "connecting": "Connectant a {host}...",
        "login_failed": "Error de connexió / inici de sessió:",
        "connected_as": "✓ Connectat a {url} com a `{user}`",
        "overview_router": "Router",
        "overview_mode": "Mode",
        "mode_bridge_active": "✓ Mode Bridge actiu",
        "mode_bridge_and_pppoe": "! El Bridge existeix, però el PPPoE de DIGI continua actiu",
        "mode_routed_stock": "Mode encaminat (DIGI de fàbrica)",
        "overview_guard": "Protecció anti-reset",
        "guard_protected": "✓ Protegit (TR-069 de DIGI desactivat)",
        "guard_exposed": "✗ Exposat (TR-069 de DIGI actiu — pot revertir el bridge)",
        "overview_landline": "Fix de DIGI",
        "landline_separate": "✓ VLAN separada {vlan} (intacta amb el bridge)",
        "overview_remote": "Accés remot",
        "remote_blocked": "✓ Bloquejat (web remota, Telnet i SSH desactivats)",
        "remote_open": "! Web remota o Telnet/SSH oberts",
        "overview_wifi": "Wi-Fi de DIGI",
        "wifi_on": "Actiu ({bands})",
        "wifi_off": "✓ Desactivat",
        "overview_mgmt_ip": "IP de gestió",
        "mgmt_ip_clash": "192.168.1.1 (pot coincidir amb el teu propi router)",
        "title_overview_ready": "Resum del router — Bridge llest",
        "title_overview": "Resum del router",
        "tech_title": "Estat tècnic del router",
        "tech_model": "Model",
        "tech_firmware": "Firmware",
        "tech_lan_ip": "IP LAN",
        "tech_gpon_present": "(present — usa Còpia de seguretat i credencials per veure'l)",
        "tech_remote_web": "Web remota",
        "tech_wan_table": "Interfícies WAN (DEV2_ADT_WAN)",
        "col_name": "Nom",
        "col_mode": "Mode",
        "col_type": "Tipus",
        "col_service": "Servei",
        "col_vlan": "VLAN",
        "col_en": "Act",
        "col_status": "Estat",
        "col_bound_port": "Port enllaçat",
        "col_nodhcp": "SenseDHCP",
        "creds_title": "Credencials del router i ONT extretes (en memòria)",
        "creds_col_category": "Categoria",
        "creds_col_user": "Usuari / Clau",
        "creds_col_pass": "Contrasenya / Valor",
        "creds_router_account": "Compte del router",
        "creds_gpon_serial": "Sèrie GPON",
        "creds_gpon_sn_key": "SN (per a ONT pròpia)",
        "creds_password_key": "Contrasenya",
        "creds_empty": "(buida)",
        "creds_internet_vlan": "VLAN d'Internet",
        "creds_vlan_key": "802.1Q / Prioritat",
        "creds_olt_mode": "Mode OLT GPON",
        "confirm_apply": "Vols aplicar aquests canvis al router?",
        "wifi_already_off": "✓ Les ràdios Wi-Fi de DIGI ja estan desactivades.",
        "confirm_wifi_off_safe": "Desactivar el Wi-Fi de DIGI ({bands})? (Gestió per cable detectada a {ports} — segur desactivar-lo)",
        "wifi_no_wired_warn": "⚠ No s'ha detectat cap cable de gestió a LAN1-LAN4.",
        "wifi_no_wired_detail": "Desactivar el Wi-Fi de DIGI ara et desconnectarà fins que et connectis per cable a LAN1-LAN4.",
        "confirm_wifi_off_still": "Desactivar igualment el Wi-Fi de DIGI ({bands})?",
        "confirm_wifi_off_final": "Confirma: vols desactivar el Wi-Fi de DIGI tot i que no hi ha cap cable actiu a LAN1-LAN4?",
        "confirm_show_pppoe_pwd": "Mostrar ara la contrasenya PPPoE de DIGI per copiar-la al teu router?",
        "pppoe_proto": "Protocol",
        "pppoe_proto_val": "PPPoE (sense etiqueta — NO posis etiqueta VLAN al teu router)",
        "pppoe_user": "Usuari",
        "pppoe_user_fallback": "(executa Còpia de seguretat i credencials per veure'l)",
        "pppoe_pass": "Contrasenya",
        "pppoe_mtu_ipv6": "MTU / IPv6",
        "final_checks_title": "Comprovacions finals per al teu router",
        "wan_cable_up": "✓ Cable WAN detectat:",
        "wan_cable_is_up": "El port {port} de DIGI està actiu (Up).",
        "wan_cable_missing": "! Sense enllaç al port {port} de DIGI.",
        "wan_cable_plug_in": "Connecta'l al port WAN del teu propi router.",
        "confirm_recheck_wan": "Tornar a comprovar el cable WAN ara?",
        "wan_cable_still_down": "Continua sense enllaç al port {port} de DIGI.",
        "wan_cable_label": "Cable WAN:",
        "wan_cable_arrow": "DIGI [cyan]{port}[/cyan] -> port WAN del teu router.",
        "pppoe_heading_after": "Configuració PPPoE per al teu router",
        "mgmt_link_detected": "✓ Enllaç de gestió detectat:",
        "mgmt_link_ports_up": "DIGI {ports} actiu -> [cyan]http://{ip}/[/cyan]",
        "confirm_want_mgmt": "\nVols accés per cable a http://{ip}/ des del teu propi Wi-Fi?",
        "mgmt_step_1": "  1. Cable de xarxa: DIGI [cyan]LAN1-LAN4[/cyan] -> port lliure del teu router.",
        "mgmt_step_2": "  2. Configura aquell port amb IP estàtica [cyan]{prefix}.2/24[/cyan] (NAT activat, sense porta d'enllaç).",
        "all_done": "✓ Tot llest!",
        "wizard_title": "Configuració guiada del mode Bridge",
        "wizard_detected_vlan": "VLAN d'Internet de fibra detectada automàticament: {vlan}.",
        "wizard_voip_untouched": " La telefonia fixa VoIP de DIGI (VLAN {vlan}) NO es tocarà.",
        "confirm_save_backup": "Desar una còpia de seguretat privada de la configuració actual (./xgb430v-backup-{ts}.bin)?",
        "bridge_port_existing": "✓ Port del Bridge ja configurat:",
        "port_link_up": "{base} [enllaç actiu]",
        "port_all_lan": "Tots els ports LAN (bridge complet)",
        "prompt_bridge_port": "Quin port es connecta a la WAN del teu propi router?",
        "confirm_replace_admin": "Substituir la contrasenya `admin` per defecte de DIGI per una que només coneguis tu?",
        "panel_save_pwd_now": "Desa aquesta contrasenya al teu gestor de contrasenyes ARA",
        "label_username": "Usuari:",
        "label_new_password": "Nova contrasenya:",
        "confirm_saved_admin": "Confirma que has desat aquesta nova contrasenya d'`admin`:",
        "skip_admin_rotate": "S'omet el canvi de contrasenya d'`admin` (no s'ha confirmat que s'hagi desat).",
        "admin_already_rotated": "✓ La contrasenya d'`admin` ja s'ha canviat respecte a la de fàbrica.",
        "confirm_move_lan_ip": "Canviar la IP de gestió de DIGI de 192.168.1.1 a 192.168.200.1 (evita conflictes amb el teu router a 192.168.1.1)?",
        "plan_save_backup": "Desar còpia de seguretat xifrada privada (0600) -> {path}",
        "plan_rotate_admin": "Canviar la contrasenya d'`admin` i verificar el nou inici de sessió",
        "plan_bridge_title": "Pla de configuració del mode Bridge",
        "cancelled_no_changes": "Cancel·lat — no s'ha fet cap canvi.",
        "status_saving_backup": "Desant còpia de seguretat i llegint credencials PPPoE...",
        "backup_saved": "✓ Còpia de seguretat desada (0600): {path}",
        "pppoe_heading_before": "Copia les teves dades PPPoE de DIGI ABANS de passar al mode Bridge",
        "confirm_switch_now": "A punt per canviar el router DIGI a mode Bridge ara?",
        "stopped_before_wan": "Aturat abans de canviar la WAN — la teva còpia de seguretat està desada.",
        "status_enabling_bridge": "Desactivant TR-069 i activant el mode Bridge GPON...",
        "done_bridge_active": "✓ TR-069 desactivat i mode Bridge GPON actiu",
        "status_applying_hardening": "Aplicant l'enduriment de seguretat...",
        "done_remote_disabled": "✓ Accés remot i CLI desactivats",
        "status_rotating_admin": "Canviant la contrasenya d'`admin` i verificant l'accés...",
        "done_admin_rotated": "✓ Contrasenya d'`admin` canviada i verificada",
        "summary_saved": "✓ Resum de configuració desat (sense contrasenyes) -> {path}",
        "status_moving_lan_ip": "Canviant la IP LAN de DIGI a {ip}...",
        "done_lan_ip_moved": "✓ IP LAN canviada -> http://{ip}/",
        "remote_already_disabled": "✓ HTTP/HTTPS remot, Telnet i SSH ja estan desactivats.",
        "confirm_replace_default_admin": "Substituir la contrasenya `admin` per defecte de DIGI?",
        "confirm_rotate_admin": "Canviar la contrasenya d'`admin`?",
        "prompt_new_admin_mode": "Nova contrasenya d'`admin`:",
        "choice_gen_pwd": "Generar contrasenya robusta de 18 caràcters",
        "choice_manual_pwd": "Introduir la meva pròpia contrasenya",
        "panel_save_before_continue": "Desa aquesta contrasenya ARA abans de continuar",
        "prompt_enter_new_admin": "Introdueix la nova contrasenya d'`admin`:",
        "prompt_confirm_new_admin": "Confirma la nova contrasenya d'`admin`:",
        "pwds_mismatch": "Les contrasenyes no coincideixen — s'omet el canvi.",
        "plan_rotate_admin_auth": "Canviar la contrasenya d'`admin` via /cgi/auth i verificar el nou inici de sessió",
        "nothing_to_harden": "No queda res més per endurir.",
        "plan_hardening_title": "Pla de seguretat i enduriment",
        "done_hardening_applied": "✓ Enduriment de seguretat aplicat.",
        "menu_prompt": "\nQuè vols fer?",
        "menu_wizard": "Configurar mode Bridge (Guiat)",
        "menu_harden": "Seguretat i enduriment",
        "menu_backup": "Còpia de seguretat i credencials",
        "menu_revert": "Revertir a mode encaminat",
        "menu_advanced": "Eines avançades  ›",
        "menu_exit": "Sortir",
        "logging_out": "Tancant la sessió netament...",
        "adv_prompt": "Eines avançades:",
        "adv_tech": "Estat tècnic (taula WAN / TR-181)",
        "adv_lan_ip": "Canviar IP LAN",
        "adv_refresh": "Actualitzar resum",
        "adv_lang": "Idioma / Language ({lang})",
        "adv_back": "‹ Enrere",
        "prompt_language": "Selecciona l'idioma de la interfície:",
        "lang_updated": "✓ Idioma canviat a {lang}.",
        "confirm_save_raw_backup": "Desar el fitxer xifrat `_backupcfg.bin` al disc?",
        "prompt_backup_path": "Ruta de sortida del backup:",
        "status_downloading_backup": "Descarregant i desxifrant la còpia de seguretat...",
        "saved_encrypted_backup": "Còpia de seguretat xifrada desada (0600): {path}",
        "confirm_reveal_creds": "Mostrar les credencials en text pla en aquest terminal?",
        "prompt_new_lan_ip": "Nova IP LAN:",
        "note_lan_ip_drop": "Nota: canviar la IP LAN tallarà aquesta sessió fins que tornis a connectar a {ip}.",
        "plan_lan_ip_title": "Previsualització del canvi d'IP LAN",
        "lan_ip_submitted": "Canvi d'IP LAN enviat. Torna a connectar a http://{ip}/",
        "plan_revert_title": "Previsualització de reversió a mode encaminat",
        "status_reverting": "Revertint a PPPoE encaminat...",
        "done_reverted": "Revertit a PPPoE encaminat.",
        "op_failed": "L'operació ha fallat:",
        "press_enter_close": "\nPrem Retorn per tancar...",
    },
    "es": {
        "enabled": "ACTIVADO",
        "disabled": "desactivado",
        "unknown": "desconocido",
        "all_lan_ports": "todos los puertos LAN",
        "any_lan_port": "cualquier puerto LAN",
        "banner_subtitle": "Modo Bridge GPON y bastionado para TP-Link XGB430v / XGB430v Pro de DIGI España",
        "banner_note": "Sin extensiones de navegador ni modificaciones de hardware.",
        "discover_searching": "Buscando el router DIGI en 192.168.1.1 / 192.168.200.1...",
        "discover_found": "✓ Router TP-Link GDPR encontrado en {host}",
        "prompt_router_ip": "Dirección IP del router:",
        "prompt_router_pwd": "Contraseña del router (de la pegatina del router o tu contraseña de admin):",
        "connecting": "Conectando a {host}...",
        "login_failed": "Error de conexión / inicio de sesión:",
        "connected_as": "✓ Conectado a {url} como `{user}`",
        "overview_router": "Router",
        "overview_mode": "Modo",
        "mode_bridge_active": "✓ Modo Bridge activo",
        "mode_bridge_and_pppoe": "! El Bridge existe, pero el PPPoE de DIGI sigue activo",
        "mode_routed_stock": "Modo enrutado (DIGI de fábrica)",
        "overview_guard": "Protección anti-reset",
        "guard_protected": "✓ Protegido (TR-069 de DIGI desactivado)",
        "guard_exposed": "✗ Expuesto (TR-069 de DIGI activo — puede revertir el bridge)",
        "overview_landline": "Fijo de DIGI",
        "landline_separate": "✓ VLAN separada {vlan} (intacta con el bridge)",
        "overview_remote": "Acceso remoto",
        "remote_blocked": "✓ Bloqueado (web remota, Telnet y SSH desactivados)",
        "remote_open": "! Web remota o Telnet/SSH abiertos",
        "overview_wifi": "Wi-Fi de DIGI",
        "wifi_on": "Activo ({bands})",
        "wifi_off": "✓ Desactivado",
        "overview_mgmt_ip": "IP de gestión",
        "mgmt_ip_clash": "192.168.1.1 (puede coincidir con tu propio router)",
        "title_overview_ready": "Resumen del router — Bridge listo",
        "title_overview": "Resumen del router",
        "tech_title": "Estado técnico del router",
        "tech_model": "Modelo",
        "tech_firmware": "Firmware",
        "tech_lan_ip": "IP LAN",
        "tech_gpon_present": "(presente — usa Copia de seguridad y credenciales para verlo)",
        "tech_remote_web": "Web remota",
        "tech_wan_table": "Interfaces WAN (DEV2_ADT_WAN)",
        "col_name": "Nombre",
        "col_mode": "Modo",
        "col_type": "Tipo",
        "col_service": "Servicio",
        "col_vlan": "VLAN",
        "col_en": "Act",
        "col_status": "Estado",
        "col_bound_port": "Puerto enlazado",
        "col_nodhcp": "SinDHCP",
        "creds_title": "Credenciales del router y ONT extraídas (en memoria)",
        "creds_col_category": "Categoría",
        "creds_col_user": "Usuario / Clave",
        "creds_col_pass": "Contraseña / Valor",
        "creds_router_account": "Cuenta del router",
        "creds_gpon_serial": "Serie GPON",
        "creds_gpon_sn_key": "SN (para ONT propia)",
        "creds_password_key": "Contraseña",
        "creds_empty": "(vacía)",
        "creds_internet_vlan": "VLAN de Internet",
        "creds_vlan_key": "802.1Q / Prioridad",
        "creds_olt_mode": "Modo OLT GPON",
        "confirm_apply": "¿Aplicar estos cambios al router?",
        "wifi_already_off": "✓ Las radios Wi-Fi de DIGI ya están desactivadas.",
        "confirm_wifi_off_safe": "¿Desactivar el Wi-Fi de DIGI ({bands})? (Gestión por cable detectada en {ports} — seguro desactivarlo)",
        "wifi_no_wired_warn": "⚠ No se detectó ningún cable de gestión en LAN1-LAN4.",
        "wifi_no_wired_detail": "Desactivar el Wi-Fi de DIGI ahora te desconectará hasta que te conectes por cable a LAN1-LAN4.",
        "confirm_wifi_off_still": "¿Desactivar igualmente el Wi-Fi de DIGI ({bands})?",
        "confirm_wifi_off_final": "Confirma: ¿desactivar el Wi-Fi de DIGI aunque no haya ningún cable activo en LAN1-LAN4?",
        "confirm_show_pppoe_pwd": "¿Mostrar ahora la contraseña PPPoE de DIGI para copiarla en tu propio router?",
        "pppoe_proto": "Protocolo",
        "pppoe_proto_val": "PPPoE (sin etiquetar — NO pongas etiqueta VLAN en tu router)",
        "pppoe_user": "Usuario",
        "pppoe_user_fallback": "(ejecuta Copia de seguridad y credenciales para verlo)",
        "pppoe_pass": "Contraseña",
        "pppoe_mtu_ipv6": "MTU / IPv6",
        "final_checks_title": "Comprobaciones finales para tu propio router",
        "wan_cable_up": "✓ Cable WAN detectado:",
        "wan_cable_is_up": "El puerto {port} de DIGI está activo (Up).",
        "wan_cable_missing": "! Sin enlace en el puerto {port} de DIGI.",
        "wan_cable_plug_in": "Conéctalo al puerto WAN de tu propio router.",
        "confirm_recheck_wan": "¿Volver a comprobar el cable WAN ahora?",
        "wan_cable_still_down": "Sigue sin enlace en el puerto {port} de DIGI.",
        "wan_cable_label": "Cable WAN:",
        "wan_cable_arrow": "DIGI [cyan]{port}[/cyan] -> puerto WAN de tu router.",
        "pppoe_heading_after": "Configuración PPPoE para tu router",
        "mgmt_link_detected": "✓ Enlace de gestión detectado:",
        "mgmt_link_ports_up": "DIGI {ports} activo -> [cyan]http://{ip}/[/cyan]",
        "confirm_want_mgmt": "\n¿Quieres acceso por cable a http://{ip}/ desde tu propio Wi-Fi?",
        "mgmt_step_1": "  1. Cable de red: DIGI [cyan]LAN1-LAN4[/cyan] -> puerto libre de tu router.",
        "mgmt_step_2": "  2. Configura ese puerto con IP estática [cyan]{prefix}.2/24[/cyan] (NAT activo, sin puerta de enlace).",
        "all_done": "✓ ¡Todo listo!",
        "wizard_title": "Configuración guiada del modo Bridge",
        "wizard_detected_vlan": "VLAN de Internet de fibra detectada automáticamente: {vlan}.",
        "wizard_voip_untouched": " La telefonía fija VoIP de DIGI (VLAN {vlan}) NO se tocará.",
        "confirm_save_backup": "¿Guardar una copia de seguridad privada de la configuración actual (./xgb430v-backup-{ts}.bin)?",
        "bridge_port_existing": "✓ Puerto Bridge ya configurado:",
        "port_link_up": "{base} [enlace activo]",
        "port_all_lan": "Todos los puertos LAN (bridge completo)",
        "prompt_bridge_port": "¿Qué puerto se conecta a la WAN de tu propio router?",
        "confirm_replace_admin": "¿Sustituir la contraseña `admin` por defecto de DIGI por una que solo conozcas tú?",
        "panel_save_pwd_now": "Guarda esta contraseña en tu gestor de contraseñas AHORA",
        "label_username": "Usuario:",
        "label_new_password": "Nueva contraseña:",
        "confirm_saved_admin": "Confirma que has guardado esta nueva contraseña de `admin`:",
        "skip_admin_rotate": "Se omite el cambio de contraseña de `admin` (no se confirmó que estuviera guardada).",
        "admin_already_rotated": "✓ La contraseña de `admin` ya se cambió respecto a la de fábrica.",
        "confirm_move_lan_ip": "¿Mover la IP de gestión de DIGI de 192.168.1.1 a 192.168.200.1 (evita conflictos con tu router en 192.168.1.1)?",
        "plan_save_backup": "Guardar copia de seguridad cifrada privada (0600) -> {path}",
        "plan_rotate_admin": "Cambiar la contraseña de `admin` y verificar el nuevo inicio de sesión",
        "plan_bridge_title": "Plan de configuración del modo Bridge",
        "cancelled_no_changes": "Cancelado — no se realizaron cambios.",
        "status_saving_backup": "Guardando copia de seguridad y leyendo credenciales PPPoE...",
        "backup_saved": "✓ Copia de seguridad guardada (0600): {path}",
        "pppoe_heading_before": "Copia tus datos PPPoE de DIGI ANTES de cambiar a modo Bridge",
        "confirm_switch_now": "¿Listo para cambiar el router DIGI a modo Bridge ahora?",
        "stopped_before_wan": "Detenido antes de cambiar la WAN — tu copia de seguridad está guardada.",
        "status_enabling_bridge": "Desactivando TR-069 y activando el modo Bridge GPON...",
        "done_bridge_active": "✓ TR-069 desactivado y modo Bridge GPON activo",
        "status_applying_hardening": "Aplicando bastionado de seguridad...",
        "done_remote_disabled": "✓ Acceso remoto y CLI desactivados",
        "status_rotating_admin": "Cambiando la contraseña de `admin` y verificando el acceso...",
        "done_admin_rotated": "✓ Contraseña de `admin` cambiada y verificada",
        "summary_saved": "✓ Resumen de configuración guardado (sin contraseñas) -> {path}",
        "status_moving_lan_ip": "Moviendo la IP LAN de DIGI a {ip}...",
        "done_lan_ip_moved": "✓ IP LAN movida -> http://{ip}/",
        "remote_already_disabled": "✓ HTTP/HTTPS remoto, Telnet y SSH ya están desactivados.",
        "confirm_replace_default_admin": "¿Sustituir la contraseña `admin` por defecto de DIGI?",
        "confirm_rotate_admin": "¿Cambiar la contraseña de `admin`?",
        "prompt_new_admin_mode": "Nueva contraseña de `admin`:",
        "choice_gen_pwd": "Generar contraseña robusta de 18 caracteres",
        "choice_manual_pwd": "Introducir mi propia contraseña",
        "panel_save_before_continue": "Guarda esta contraseña AHORA antes de continuar",
        "prompt_enter_new_admin": "Introduce la nueva contraseña de `admin`:",
        "prompt_confirm_new_admin": "Confirma la nueva contraseña de `admin`:",
        "pwds_mismatch": "Las contraseñas no coinciden — se omite el cambio.",
        "plan_rotate_admin_auth": "Cambiar la contraseña de `admin` vía /cgi/auth y verificar el nuevo inicio de sesión",
        "nothing_to_harden": "No queda nada más por bastionar.",
        "plan_hardening_title": "Plan de seguridad y bastionado",
        "done_hardening_applied": "✓ Bastionado de seguridad aplicado.",
        "menu_prompt": "\n¿Qué te gustaría hacer?",
        "menu_wizard": "Configurar modo Bridge (Guiado)",
        "menu_harden": "Seguridad y bastionado",
        "menu_backup": "Copia de seguridad y credenciales",
        "menu_revert": "Revertir a modo enrutado",
        "menu_advanced": "Herramientas avanzadas  ›",
        "menu_exit": "Salir",
        "logging_out": "Cerrando sesión limpiamente...",
        "adv_prompt": "Herramientas avanzadas:",
        "adv_tech": "Estado técnico (tabla WAN / TR-181)",
        "adv_lan_ip": "Cambiar IP LAN",
        "adv_refresh": "Actualizar resumen",
        "adv_lang": "Idioma / Language ({lang})",
        "adv_back": "‹ Atrás",
        "prompt_language": "Selecciona el idioma de la interfaz:",
        "lang_updated": "✓ Idioma cambiado a {lang}.",
        "confirm_save_raw_backup": "¿Guardar el archivo cifrado `_backupcfg.bin` en disco?",
        "prompt_backup_path": "Ruta de salida del backup:",
        "status_downloading_backup": "Descargando y descifrando copia de seguridad...",
        "saved_encrypted_backup": "Copia de seguridad cifrada guardada (0600): {path}",
        "confirm_reveal_creds": "¿Mostrar las credenciales en texto plano en este terminal?",
        "prompt_new_lan_ip": "Nueva IP LAN:",
        "note_lan_ip_drop": "Nota: cambiar la IP LAN cortará esta sesión hasta que te reconectes en {ip}.",
        "plan_lan_ip_title": "Vista previa del cambio de IP LAN",
        "lan_ip_submitted": "Cambio de IP LAN enviado. Reconéctate en http://{ip}/",
        "plan_revert_title": "Vista previa de reversión a modo enrutado",
        "status_reverting": "Revirtiendo a PPPoE enrutado...",
        "done_reverted": "Revertido a PPPoE enrutado.",
        "op_failed": "La operación falló:",
        "press_enter_close": "\nPulsa Intro para cerrar...",
    },
}
