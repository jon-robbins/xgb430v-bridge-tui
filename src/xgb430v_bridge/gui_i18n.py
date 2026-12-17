"""Internationalised UI copy for the RouterReclaim desktop GUI (EN / CA / ES)."""

from __future__ import annotations

from typing import Any

from xgb430v_bridge.i18n import LANG_LABELS, SUPPORTED_LANGS, detect_language, set_language

GUI_TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        # Window / branding
        "app_name": "RouterReclaim",
        "app_tagline": "Reclaim privacy and control over your DIGI fibre router",
        "recovery_footer": (
            "Recovery: keep an encrypted backup or hold the rear Reset pinhole for 10 s "
            "to restore factory defaults."
        ),
        # Connect screen
        "connect_title": "Connect to your DIGI router",
        "connect_subtitle": (
            "Inspect status, stop ISP remote access, rotate your admin password, "
            "or optionally switch to Bridge Mode."
        ),
        "connect_host_label": "Router address",
        "connect_host_detecting": "Searching for router on 192.168.1.1 / 192.168.200.1...",
        "connect_host_detected": "Router detected",
        "connect_host_not_found": "Not auto-detected — enter the router IP manually",
        "connect_username_label": "Username",
        "connect_username_placeholder": "user",
        "connect_username_help": (
            "Use 'user' with the rear sticker password (unlocks admin automatically), "
            "or 'admin' to sign in directly."
        ),
        "connect_password_label": "Router password",
        "connect_password_help": (
            "Use the password printed on the router's rear sticker, or your custom admin password."
        ),
        "connect_password_placeholder": "Enter router password",
        "connect_button": "Connect",
        "connect_busy_connecting": "Connecting to router...",
        "connect_busy_elevating": "Verifying admin access...",
        "connect_offline_button": "Inspect a backup file offline",
        "connect_redetect_button": "Re-detect",
        # Sidebar & common buttons
        "nav_overview": "Overview",
        "nav_reclaim": "Reclaim & Security",
        "nav_bridge": "Bridge Mode",
        "nav_bridge_optional": "Optional",
        "nav_backups": "Backups & Details",
        "status_connected": "Connected",
        "status_admin_role": "admin",
        "status_user_role": "user",
        "firmware_label": "Firmware",
        "btn_disconnect": "Disconnect",
        "btn_refresh": "Refresh",
        "btn_cancel": "Cancel",
        "btn_confirm": "Confirm",
        "btn_apply": "Apply",
        "btn_close": "Close",
        "btn_copy": "Copy",
        "btn_copied": "Copied",
        "btn_reveal": "Reveal",
        "btn_hide": "Hide",
        # Overview pane
        "overview_title": "Router Overview",
        "overview_lead": (
            "Live view of how your DIGI XGB430v is currently configured and which "
            "ports are linked."
        ),
        "overview_untested_firmware_banner": (
            "Untested router or firmware build ({model} · {firmware}). "
            "RouterReclaim is verified on XGB430v Pro Build 250808 — save an encrypted "
            "backup before making changes."
        ),
        "overview_group_summary": "Current status",
        "overview_group_ports": "Ethernet ports",
        "overview_mode_label": "Operating mode",
        "overview_mode_routed": "Routed Mode (stock DIGI)",
        "overview_mode_bridge": "GPON Bridge Mode active",
        "overview_isp_label": "ISP remote management",
        "overview_isp_active": "Allowed (TR-069 / CWMP active)",
        "overview_isp_blocked": "Blocked (TR-069 / CWMP off)",
        "overview_voip_label": "DIGI landline VoIP",
        "overview_voip_active": "Active on separate VLAN",
        "overview_voip_none": "Not configured",
        "overview_mgmt_ip_label": "Management IP",
        "port_up": "Link Up",
        "port_empty": "No cable",
        "port_recommended": "Recommended",
        # Reclaim & Security pane
        "reclaim_title": "Reclaim & Security",
        "reclaim_lead": (
            "Lock down ISP remote management and local debug interfaces, or rotate your "
            "admin password without enabling Bridge Mode."
        ),
        "reclaim_lock_all_btn": "Lock Down All",
        "reclaim_all_locked_btn": "All remote access locked",
        "reclaim_group_operator": "Operator & remote access",
        "reclaim_group_accounts": "Router account & wireless",
        "sec_cwmp_title": "Stop DIGI remote management",
        "sec_cwmp_overview": (
            "Prevents DIGI's auto-configuration servers from reading settings, pushing "
            "changes, or reverting Bridge Mode."
        ),
        "sec_cwmp_tech": "TR-069 / CWMP · DEV2_MANAGEMENT_SERVER.enableCWMP",
        "state_allowed": "Allowed",
        "state_blocked": "Blocked",
        "sec_remote_title": "Close remote web & debug shells",
        "sec_remote_overview": (
            "Permanently disables remote HTTP/HTTPS administration, Telnet, and SSH from "
            "this tool. Re-enabling is intentionally not offered here."
        ),
        "sec_remote_tech": "Lock-only · DEV2_HTTP_CFG, DEV2_TELNET_CFG, DEV2_SSH_CFG",
        "state_open_count": "{count} open",
        "state_closed": "Closed",
        "btn_close_all": "Close All",
        "sec_admin_pwd_title": "Change admin password",
        "sec_admin_pwd_overview": (
            "Replace the hidden factory administrator password on the verified admin "
            "account with one only you know. Scoped to admin in v1."
        ),
        "sec_admin_pwd_tech": "Account: admin · /cgi/auth (6–32 chars, ≥2 character types)",
        "btn_change_password": "Change Password",
        "sec_wifi_title": "DIGI router Wi-Fi",
        "sec_wifi_overview": (
            "Turn the built-in 2.4 GHz and 5 GHz radios off when using your own router, "
            "or leave them on in Routed Mode."
        ),
        "sec_wifi_tech": "Wireless radios · DEV2_ADT_WIFI_COMMON.primaryEnable",
        "state_on": "On",
        "state_off": "Off",
        # Bridge Mode pane
        "bridge_title": "Bridge Mode",
        "bridge_lead": (
            "Optional: pass your fibre connection straight through to your own router's "
            "WAN port while leaving DIGI landline VoIP untouched."
        ),
        "bridge_group_main": "Bridge configuration & management",
        "bridge_enable_title": "Set up GPON Bridge Mode",
        "bridge_enable_overview": (
            "Disables TR-069, exports your PPPoE credentials, creates a transparent PON "
            "bridge on your chosen LAN port, and pauses DIGI PPPoE."
        ),
        "bridge_enable_tech": "DEV2_ADT_WAN · PON Bridge + disable PON PPPoE (VoIP VLAN kept)",
        "btn_setup_bridge": "Set Up Bridge Mode",
        "bridge_active_label": "Bridge active",
        "bridge_mgmt_ip_title": "Move management IP",
        "bridge_mgmt_ip_overview": (
            "Change the DIGI router's LAN IP (for example to 192.168.200.1) so it does not "
            "clash with your own router on 192.168.1.1."
        ),
        "bridge_mgmt_ip_tech": "DEV2_ADT_LAN · LAN IPv4 address & subnet mask",
        "btn_change_ip": "Change IP",
        "bridge_revert_title": "Revert to Routed Mode",
        "bridge_revert_overview": (
            "Delete the GPON Bridge WAN interface and re-enable the stock DIGI PPPoE "
            "connection so this router handles Internet again."
        ),
        "bridge_revert_tech": "DEV2_ADT_WAN · Delete PON Bridge & enable PON PPPoE",
        "btn_revert_bridge": "Revert to Routed Mode",
        # Backups & Details pane
        "backups_title": "Backups & Details",
        "backups_lead": (
            "Save encrypted backups, inspect extracted PPPoE, GPON, VoIP, and account "
            "details, or open a saved backup file offline."
        ),
        "btn_save_backup": "Save Encrypted Backup",
        "backups_group_details": "Credentials & offline tools",
        "bak_pppoe_title": "DIGI PPPoE Internet credentials",
        "bak_pppoe_overview": (
            "Username and password used by your own router to dial DIGI Internet in "
            "Bridge Mode (without a VLAN tag); the fibre VLAN is shown for reference "
            "if replacing the ONT."
        ),
        "bak_pppoe_tech": "PPPoE WAN · Untag on your own router when bridged",
        "bak_gpon_sip_title": "GPON optical & landline VoIP details",
        "bak_gpon_sip_overview": (
            "ONT serial number, GPON password, and separate voice VLAN details stored in "
            "the router configuration."
        ),
        "bak_gpon_sip_tech": "GPON ONT / SIP · Extracted from router configuration XML",
        "bak_accounts_title": "Router local accounts",
        "bak_accounts_overview": (
            "Local management accounts found inside the router backup. Password changes "
            "in this tool apply to the admin account."
        ),
        "bak_accounts_tech": "Local web/CLI accounts · Decrypted from _backupcfg.bin",
        "bak_offline_title": "Offline backup inspector",
        "bak_offline_overview": (
            "Decrypt any saved _backupcfg.bin file locally without connecting to a router, "
            "or export the decrypted XML."
        ),
        "bak_offline_tech": "DES-ECB + TP-Link LZSS · Local decryption in memory",
        "btn_open_backup": "Open Backup File",
        "btn_export_xml": "Export Decrypted XML",
        "field_username": "Username",
        "field_password": "Password",
        "field_vlan": "Internet VLAN",
        "field_gpon_sn": "GPON Serial (SN)",
        "field_gpon_pwd": "GPON Password",
        "field_none_found": "None found",
        "backup_saved_notice": "Saved backup to {path}",
        "xml_saved_notice": "Saved decrypted XML to {path}",
        "offline_title": "Offline Backup Inspector",
        "offline_subtitle": "File: {filename}",
        "offline_back_btn": "Back to Connect",
        # Modals & guardrails
        "modal_lock_all_title": "Lock down all remote access?",
        "modal_lock_all_body": (
            "This will disable DIGI TR-069 / CWMP and permanently close remote HTTP/HTTPS, "
            "Telnet, and SSH access. Your local web session and Wi-Fi stay untouched."
        ),
        "modal_cwmp_disable_title": "Block DIGI remote management?",
        "modal_cwmp_disable_body": (
            "Disabling TR-069 / CWMP stops DIGI ACS servers from modifying your router "
            "or reverting Bridge Mode."
        ),
        "modal_cwmp_enable_title": "Allow DIGI remote management?",
        "modal_cwmp_enable_body": (
            "Enabling TR-069 / CWMP lets DIGI's servers manage this router again and may "
            "overwrite custom settings or revert Bridge Mode."
        ),
        "modal_close_remote_title": "Close remote web, Telnet, and SSH?",
        "modal_close_remote_body": (
            "This turns off remote HTTP/HTTPS, Telnet, and SSH access. For safety, this "
            "tool only locks these services and cannot re-enable them."
        ),
        "modal_default_pwd_prompt_title": "Update default admin password?",
        "modal_default_pwd_prompt_body": (
            "Remote operator access is blocked, but the admin account appears to still use "
            "its factory password. Set a private password now?"
        ),
        "modal_default_pwd_prompt_cta": "Change Admin Password",
        "modal_wifi_off_title": "Turn off DIGI Wi-Fi?",
        "modal_wifi_off_wired_body": (
            "A wired management cable is active on LAN1–LAN4, so turning off DIGI Wi-Fi "
            "will keep your wired access working."
        ),
        "modal_wifi_off_lockout_body": (
            "Warning: no wired cable is detected on LAN1–LAN4. Turning off DIGI Wi-Fi "
            "right now will disconnect you until you plug an Ethernet cable into LAN1–LAN4."
        ),
        "modal_wifi_on_title": "Turn on DIGI Wi-Fi?",
        "modal_wifi_on_body": (
            "This will re-enable the DIGI router's 2.4 GHz and 5 GHz wireless radios."
        ),
        "modal_pwd_title": "Change admin password",
        "modal_pwd_lead": (
            "Set a new password for the verified admin account. Save it in your password "
            "manager before applying."
        ),
        "modal_pwd_generate_btn": "Generate strong password",
        "modal_pwd_input_label": "New admin password",
        "modal_pwd_confirm_label": "Confirm new password",
        "modal_pwd_rules": (
            "6–32 characters, no spaces, and at least two character types (letters, "
            "digits, or symbols ~!@#$%^&*?_-)."
        ),
        "modal_pwd_saved_check": "I have saved this new admin password somewhere safe",
        "modal_pwd_mismatch": "The two password fields do not match.",
        "modal_pwd_success": "Admin password updated and verified.",
        "modal_bridge_title": "Set up GPON Bridge Mode",
        "modal_bridge_step1_title": "1. Choose port & copy your PPPoE credentials",
        "modal_bridge_port_label": "DIGI LAN port connected to your own router's WAN",
        "modal_bridge_vlan_label": "Detected fibre Internet VLAN",
        "modal_bridge_backup_hint": (
            "Save a backup first so you always have a copy of your stock settings."
        ),
        "modal_bridge_pppoe_heading": "Copy these PPPoE settings before switching",
        "modal_bridge_apply_btn": "Switch to Bridge Mode",
        "modal_bridge_done_title": "2. Bridge Mode is active",
        "modal_bridge_done_lead": (
            "Plug your own router's WAN port into the selected DIGI port and enter the "
            "PPPoE username and password above without a VLAN tag."
        ),
        "modal_bridge_check_links_btn": "Check port links",
        "modal_bridge_save_summary_btn": "Save setup summary",
        "modal_bridge_link_bridged": "Bridged WAN port link",
        "modal_bridge_link_mgmt": "Management LAN link",
        "summary_saved_notice": "Saved setup summary to {path}",
        "modal_ip_title": "Change management IP address",
        "modal_ip_lead": (
            "Move the DIGI router's management address (for example 192.168.200.1) so it "
            "stays reachable alongside your own router."
        ),
        "modal_ip_field_label": "New IPv4 address",
        "modal_ip_mask_label": "Subnet mask",
        "modal_ip_warning": (
            "Applying a new management IP ends your current session until you reconnect "
            "at the new address."
        ),
        "modal_ip_applied": (
            "Management address updated to {ip}. Reconnect using the new address."
        ),
        "modal_revert_title": "Revert to Routed Mode?",
        "modal_revert_body": (
            "This deletes the GPON Bridge WAN interface and re-enables DIGI's stock "
            "PPPoE connection."
        ),
        # Structured error messages
        "err_unreachable": (
            "Could not reach the router. Check the IP address and your network cable or Wi-Fi."
        ),
        "err_auth_failed": "Login failed. Check your router password and try again.",
        "err_login_locked": (
            "The router temporarily locked login attempts. Wait a minute and try again."
        ),
        "err_session_busy": (
            "Another web session is currently active on the router. Close it or wait a moment."
        ),
        "err_aes_unsupported": "This router firmware uses an unsupported encryption mode.",
        "err_invalid_backup": (
            "The selected file is not a valid encrypted XGB430v backup (_backupcfg.bin)."
        ),
        "err_generic": "{detail}",
        "err_not_connected": "Not connected to a router. Connect first and try again.",
        "err_invalid_input": "Check the entered value and try again.",
    },
    "ca": {
        # Window / branding
        "app_name": "RouterReclaim",
        "app_tagline": "Recupera la privacitat i el control del teu router de fibra DIGI",
        "recovery_footer": (
            "Recuperació: desa una còpia de seguretat xifrada o prem el forat Reset "
            "del darrere durant 10 s per restaurar els valors de fàbrica."
        ),
        # Connect screen
        "connect_title": "Connecta amb el teu router DIGI",
        "connect_subtitle": (
            "Consulta l'estat, atura l'accés remot de l'operador, canvia la contrasenya "
            "d'admin o activa opcionalment el mode Bridge."
        ),
        "connect_host_label": "Adreça del router",
        "connect_host_detecting": "Cercant el router a 192.168.1.1 / 192.168.200.1...",
        "connect_host_detected": "Router detectat",
        "connect_host_not_found": "No s'ha detectat automàticament — introdueix la IP manualment",
        "connect_username_label": "Usuari",
        "connect_username_placeholder": "user",
        "connect_username_help": (
            "Fes servir «user» amb la contrasenya de l'etiqueta (desbloqueja l'accés admin "
            "automàticament), o «admin» per entrar directament."
        ),
        "connect_password_label": "Contrasenya del router",
        "connect_password_help": (
            "Usa la contrasenya de l'etiqueta del darrere del router o la teva "
            "contrasenya d'admin personalitzada."
        ),
        "connect_password_placeholder": "Introdueix la contrasenya del router",
        "connect_button": "Connecta",
        "connect_busy_connecting": "Connectant amb el router...",
        "connect_busy_elevating": "Verificant l'accés d'admin...",
        "connect_offline_button": "Inspecciona una còpia fora de línia",
        "connect_redetect_button": "Torna a detectar",
        # Sidebar & common buttons
        "nav_overview": "Resum",
        "nav_reclaim": "Control i seguretat",
        "nav_bridge": "Mode Bridge",
        "nav_bridge_optional": "Opcional",
        "nav_backups": "Còpies i dades",
        "status_connected": "Connectat",
        "status_admin_role": "admin",
        "status_user_role": "user",
        "firmware_label": "Firmware",
        "btn_disconnect": "Desconnecta",
        "btn_refresh": "Actualitza",
        "btn_cancel": "Cancel·la",
        "btn_confirm": "Confirma",
        "btn_apply": "Aplica",
        "btn_close": "Tanca",
        "btn_copy": "Copia",
        "btn_copied": "Copiat",
        "btn_reveal": "Mostra",
        "btn_hide": "Amaga",
        # Overview pane
        "overview_title": "Resum del router",
        "overview_lead": (
            "Estat en directe de la configuració actual del teu DIGI XGB430v i dels "
            "ports amb enllaç actiu."
        ),
        "overview_untested_firmware_banner": (
            "Model o versió de firmware no provats ({model} · {firmware}). "
            "RouterReclaim està verificat a XGB430v Pro Build 250808 — desa una còpia "
            "xifrada abans de fer canvis."
        ),
        "overview_group_summary": "Estat actual",
        "overview_group_ports": "Ports Ethernet",
        "overview_mode_label": "Mode de funcionament",
        "overview_mode_routed": "Mode encaminat (DIGI de fàbrica)",
        "overview_mode_bridge": "Mode Bridge GPON actiu",
        "overview_isp_label": "Gestió remota de l'operador",
        "overview_isp_active": "Permesa (TR-069 / CWMP actiu)",
        "overview_isp_blocked": "Bloquejada (TR-069 / CWMP desactivat)",
        "overview_voip_label": "Telefonia fixa VoIP de DIGI",
        "overview_voip_active": "Activa en una VLAN separada",
        "overview_voip_none": "No configurada",
        "overview_mgmt_ip_label": "IP de gestió",
        "port_up": "Enllaç actiu",
        "port_empty": "Sense cable",
        "port_recommended": "Recomanat",
        # Reclaim & Security pane
        "reclaim_title": "Control i seguretat",
        "reclaim_lead": (
            "Bloqueja la gestió remota de l'operador i les interfícies de depuració locals, "
            "o canvia la contrasenya d'admin sense activar el mode Bridge."
        ),
        "reclaim_lock_all_btn": "Bloqueja-ho tot",
        "reclaim_all_locked_btn": "Tot l'accés remot bloquejat",
        "reclaim_group_operator": "Operador i accés remot",
        "reclaim_group_accounts": "Compte del router i Wi-Fi",
        "sec_cwmp_title": "Atura la gestió remota de DIGI",
        "sec_cwmp_overview": (
            "Impedeix que els servidors d'autoconfiguració de DIGI llegeixin la "
            "configuració, apliquin canvis o reverteixin el mode Bridge."
        ),
        "sec_cwmp_tech": "TR-069 / CWMP · DEV2_MANAGEMENT_SERVER.enableCWMP",
        "state_allowed": "Permès",
        "state_blocked": "Bloquejat",
        "sec_remote_title": "Tanca la web remota i consoles de depuració",
        "sec_remote_overview": (
            "Desactiva permanentment l'administració remota HTTP/HTTPS, Telnet i SSH des "
            "d'aquesta eina. No s'ofereix reactivació intencionadament."
        ),
        "sec_remote_tech": "Només bloqueig · DEV2_HTTP_CFG, DEV2_TELNET_CFG, DEV2_SSH_CFG",
        "state_open_count": "{count} oberts",
        "state_closed": "Tancat",
        "btn_close_all": "Tanca-ho tot",
        "sec_admin_pwd_title": "Canvia la contrasenya d'admin",
        "sec_admin_pwd_overview": (
            "Substitueix la contrasenya d'administrador de fàbrica oculta al compte "
            "admin verificat per una que només coneguis tu. Limitat a admin a la v1."
        ),
        "sec_admin_pwd_tech": "Compte: admin · /cgi/auth (6–32 caràcters, ≥2 tipus de caràcters)",
        "btn_change_password": "Canvia la contrasenya",
        "sec_wifi_title": "Wi-Fi del router DIGI",
        "sec_wifi_overview": (
            "Desactiva les ràdios integrades de 2,4 GHz i 5 GHz si fas servir el teu propi "
            "router, o deixa-les enceses en mode encaminat."
        ),
        "sec_wifi_tech": "Ràdios sense fil · DEV2_ADT_WIFI_COMMON.primaryEnable",
        "state_on": "Actiu",
        "state_off": "Desactivat",
        # Bridge Mode pane
        "bridge_title": "Mode Bridge",
        "bridge_lead": (
            "Opcional: passa la connexió de fibra directament al port WAN del teu propi "
            "router deixant intacta la telefonia fixa VoIP de DIGI."
        ),
        "bridge_group_main": "Configuració i gestió del Bridge",
        "bridge_enable_title": "Configura el mode Bridge GPON",
        "bridge_enable_overview": (
            "Desactiva TR-069, extreu les credencials PPPoE, crea un bridge PON transparent "
            "al port LAN escollit i atura el PPPoE de DIGI."
        ),
        "bridge_enable_tech": "DEV2_ADT_WAN · Bridge PON + desactiva PPPoE PON (VLAN VoIP intacta)",
        "btn_setup_bridge": "Configura el mode Bridge",
        "bridge_active_label": "Bridge actiu",
        "bridge_mgmt_ip_title": "Canvia la IP de gestió",
        "bridge_mgmt_ip_overview": (
            "Mou la IP LAN del router DIGI (per exemple a 192.168.200.1) perquè no "
            "coincideixi amb el teu propi router a 192.168.1.1."
        ),
        "bridge_mgmt_ip_tech": "DEV2_ADT_LAN · Adreça IPv4 LAN i màscara de subxarxa",
        "btn_change_ip": "Canvia la IP",
        "bridge_revert_title": "Reverteix a mode encaminat",
        "bridge_revert_overview": (
            "Elimina la interfície WAN en mode Bridge GPON i torna a activar la connexió "
            "PPPoE de fàbrica de DIGI perquè aquest router gestioni Internet."
        ),
        "bridge_revert_tech": "DEV2_ADT_WAN · Elimina Bridge PON i activa PPPoE PON",
        "btn_revert_bridge": "Reverteix a mode encaminat",
        # Backups & Details pane
        "backups_title": "Còpies i dades",
        "backups_lead": (
            "Desa còpies xifrades, consulta les dades PPPoE, GPON, VoIP i comptes "
            "extrets, o obre un fitxer de còpia fora de línia."
        ),
        "btn_save_backup": "Desa còpia xifrada",
        "backups_group_details": "Credencials i eines fora de línia",
        "bak_pppoe_title": "Credencials PPPoE d'Internet de DIGI",
        "bak_pppoe_overview": (
            "Usuari i contrasenya per connectar el teu propi router a Internet en mode "
            "Bridge (sense etiqueta VLAN); la VLAN de fibra es mostra com a referència "
            "per si substitueixes l'ONT."
        ),
        "bak_pppoe_tech": "WAN PPPoE · Sense etiqueta VLAN al teu router en mode Bridge",
        "bak_gpon_sip_title": "Dades òptiques GPON i VoIP de telefonia fixa",
        "bak_gpon_sip_overview": (
            "Número de sèrie ONT, contrasenya GPON i detalls de la VLAN de veu desats "
            "a la configuració del router."
        ),
        "bak_gpon_sip_tech": "ONT GPON / SIP · Extret de l'XML de configuració del router",
        "bak_accounts_title": "Comptes locals del router",
        "bak_accounts_overview": (
            "Comptes de gestió locals trobats a la còpia de seguretat. Els canvis de "
            "contrasenya d'aquesta eina s'apliquen al compte admin."
        ),
        "bak_accounts_tech": "Comptes web/CLI locals · Desxifrats de _backupcfg.bin",
        "bak_offline_title": "Inspector de còpies fora de línia",
        "bak_offline_overview": (
            "Desxifra localment qualsevol fitxer _backupcfg.bin desat sense connectar-te "
            "a un router, o exporta l'XML desxifrat."
        ),
        "bak_offline_tech": "DES-ECB + TP-Link LZSS · Desxifrat local en memòria",
        "btn_open_backup": "Obre un fitxer de còpia",
        "btn_export_xml": "Exporta l'XML desxifrat",
        "field_username": "Usuari",
        "field_password": "Contrasenya",
        "field_vlan": "VLAN d'Internet",
        "field_gpon_sn": "Sèrie GPON (SN)",
        "field_gpon_pwd": "Contrasenya GPON",
        "field_none_found": "No s'ha trobat res",
        "backup_saved_notice": "Còpia desada a {path}",
        "xml_saved_notice": "XML desxifrat desat a {path}",
        "offline_title": "Inspector de còpies fora de línia",
        "offline_subtitle": "Fitxer: {filename}",
        "offline_back_btn": "Torna a Connecta",
        # Modals & guardrails
        "modal_lock_all_title": "Bloquejar tot l'accés remot?",
        "modal_lock_all_body": (
            "Això desactivarà TR-069 / CWMP de DIGI i tancarà permanentment l'accés remot "
            "HTTP/HTTPS, Telnet i SSH. La sessió web local i el Wi-Fi no es toquen."
        ),
        "modal_cwmp_disable_title": "Bloquejar la gestió remota de DIGI?",
        "modal_cwmp_disable_body": (
            "Desactivar TR-069 / CWMP impedeix que els servidors ACS de DIGI modifiquin "
            "el router o reverteixin el mode Bridge."
        ),
        "modal_cwmp_enable_title": "Permetre la gestió remota de DIGI?",
        "modal_cwmp_enable_body": (
            "Activar TR-069 / CWMP permet que els servidors de DIGI tornin a gestionar "
            "aquest router i pot sobreescriure ajustos o revertir el mode Bridge."
        ),
        "modal_close_remote_title": "Tancar web remota, Telnet i SSH?",
        "modal_close_remote_body": (
            "Això desactiva l'accés remot HTTP/HTTPS, Telnet i SSH. Per seguretat, aquesta "
            "eina només bloqueja aquests serveis i no els pot tornar a activar."
        ),
        "modal_default_pwd_prompt_title": "Actualitzar la contrasenya admin per defecte?",
        "modal_default_pwd_prompt_body": (
            "L'accés remot de l'operador està bloquejat, però sembla que el compte admin "
            "encara fa servir la contrasenya de fàbrica. Vols definir-ne una de privada ara?"
        ),
        "modal_default_pwd_prompt_cta": "Canvia la contrasenya d'admin",
        "modal_wifi_off_title": "Desactivar el Wi-Fi de DIGI?",
        "modal_wifi_off_wired_body": (
            "Hi ha un cable de gestió actiu a LAN1–LAN4, així que desactivar el Wi-Fi de "
            "DIGI mantindrà el teu accés per cable."
        ),
        "modal_wifi_off_lockout_body": (
            "Avís: no s'ha detectat cap cable a LAN1–LAN4. Desactivar el Wi-Fi de DIGI ara "
            "et desconnectarà fins que connectis un cable Ethernet a LAN1–LAN4."
        ),
        "modal_wifi_on_title": "Activar el Wi-Fi de DIGI?",
        "modal_wifi_on_body": (
            "Això tornarà a activar les ràdios sense fil de 2,4 GHz i 5 GHz del router DIGI."
        ),
        "modal_pwd_title": "Canvia la contrasenya d'admin",
        "modal_pwd_lead": (
            "Defineix una nova contrasenya per al compte admin verificat. Desa-la al teu "
            "gestor de contrasenyes abans d'aplicar-la."
        ),
        "modal_pwd_generate_btn": "Genera una contrasenya robusta",
        "modal_pwd_input_label": "Nova contrasenya d'admin",
        "modal_pwd_confirm_label": "Confirma la nova contrasenya",
        "modal_pwd_rules": (
            "Entre 6 i 32 caràcters, sense espais i amb almenys dos tipus de caràcters "
            "(lletres, dígits o símbols ~!@#$%^&*?_-)."
        ),
        "modal_pwd_saved_check": "He desat aquesta nova contrasenya d'admin en un lloc segur",
        "modal_pwd_mismatch": "Les dues contrasenyes no coincideixen.",
        "modal_pwd_success": "Contrasenya d'admin actualitzada i verificada.",
        "modal_bridge_title": "Configura el mode Bridge GPON",
        "modal_bridge_step1_title": "1. Tria el port i copia les credencials PPPoE",
        "modal_bridge_port_label": "Port LAN de DIGI connectat a la WAN del teu router",
        "modal_bridge_vlan_label": "VLAN d'Internet de fibra detectada",
        "modal_bridge_backup_hint": (
            "Desa primer una còpia de seguretat per tenir sempre els ajustos originals."
        ),
        "modal_bridge_pppoe_heading": "Copia aquestes dades PPPoE abans de canviar",
        "modal_bridge_apply_btn": "Canvia a mode Bridge",
        "modal_bridge_done_title": "2. El mode Bridge està actiu",
        "modal_bridge_done_lead": (
            "Connecta el port WAN del teu router al port DIGI seleccionat i introdueix "
            "l'usuari i la contrasenya PPPoE anteriors sense etiqueta VLAN."
        ),
        "modal_bridge_check_links_btn": "Comprova els enllaços",
        "modal_bridge_save_summary_btn": "Desa el resum de configuració",
        "modal_bridge_link_bridged": "Enllaç del port WAN en bridge",
        "modal_bridge_link_mgmt": "Enllaç LAN de gestió",
        "summary_saved_notice": "Resum de configuració desat a {path}",
        "modal_ip_title": "Canvia l'adreça IP de gestió",
        "modal_ip_lead": (
            "Mou l'adreça de gestió del router DIGI (per exemple 192.168.200.1) perquè "
            "continuï accessible juntament amb el teu propi router."
        ),
        "modal_ip_field_label": "Nova adreça IPv4",
        "modal_ip_mask_label": "Màscara de subxarxa",
        "modal_ip_warning": (
            "Aplicar una nova IP de gestió tancarà la sessió actual fins que et tornis "
            "a connectar a la nova adreça."
        ),
        "modal_ip_applied": (
            "Adreça de gestió actualitzada a {ip}. Torna a connectar amb la nova adreça."
        ),
        "modal_revert_title": "Revertir a mode encaminat?",
        "modal_revert_body": (
            "Això elimina la interfície WAN en mode Bridge GPON i torna a activar la "
            "connexió PPPoE de fàbrica de DIGI."
        ),
        # Structured error messages
        "err_unreachable": (
            "No s'ha pogut arribar al router. Comprova l'adreça IP i el cable o Wi-Fi."
        ),
        "err_auth_failed": (
            "Ha fallat l'inici de sessió. Revisa la contrasenya del router i torna-ho a provar."
        ),
        "err_login_locked": (
            "El router ha bloquejat temporalment els intents d'accés. Espera un minut i "
            "torna-ho a provar."
        ),
        "err_session_busy": (
            "Hi ha una altra sessió web activa al router. Tanca-la o espera un moment."
        ),
        "err_aes_unsupported": "Aquest firmware utilitza un mode de xifratge no compatible.",
        "err_invalid_backup": (
            "El fitxer seleccionat no és una còpia xifrada vàlida d'XGB430v (_backupcfg.bin)."
        ),
        "err_generic": "{detail}",
        "err_not_connected": "No estàs connectat a cap router. Connecta-t'hi primer.",
        "err_invalid_input": "Revisa el valor introduït i torna-ho a provar.",
    },
    "es": {
        # Window / branding
        "app_name": "RouterReclaim",
        "app_tagline": "Recupera la privacidad y el control de tu router de fibra DIGI",
        "recovery_footer": (
            "Recuperación: guarda una copia de seguridad cifrada o pulsa el botón Reset "
            "trasero durante 10 s para restaurar los valores de fábrica."
        ),
        # Connect screen
        "connect_title": "Conecta con tu router DIGI",
        "connect_subtitle": (
            "Consulta el estado, detén el acceso remoto del operador, cambia la contraseña "
            "de admin o activa opcionalmente el modo Bridge."
        ),
        "connect_host_label": "Dirección del router",
        "connect_host_detecting": "Buscando el router en 192.168.1.1 / 192.168.200.1...",
        "connect_host_detected": "Router detectado",
        "connect_host_not_found": "No detectado automáticamente — introduce la IP manualmente",
        "connect_username_label": "Usuario",
        "connect_username_placeholder": "user",
        "connect_username_help": (
            "Usa «user» con la contraseña de la pegatina (desbloquea el acceso admin "
            "automáticamente), o «admin» para entrar directamente."
        ),
        "connect_password_label": "Contraseña del router",
        "connect_password_help": (
            "Usa la contraseña impresa en la pegatina trasera del router o tu contraseña "
            "de admin personalizada."
        ),
        "connect_password_placeholder": "Introduce la contraseña del router",
        "connect_button": "Conectar",
        "connect_busy_connecting": "Conectando con el router...",
        "connect_busy_elevating": "Verificando acceso de admin...",
        "connect_offline_button": "Inspeccionar copia sin conexión",
        "connect_redetect_button": "Detectar de nuevo",
        # Sidebar & common buttons
        "nav_overview": "Resumen",
        "nav_reclaim": "Control y seguridad",
        "nav_bridge": "Modo Bridge",
        "nav_bridge_optional": "Opcional",
        "nav_backups": "Copias y datos",
        "status_connected": "Conectado",
        "status_admin_role": "admin",
        "status_user_role": "user",
        "firmware_label": "Firmware",
        "btn_disconnect": "Desconectar",
        "btn_refresh": "Actualizar",
        "btn_cancel": "Cancelar",
        "btn_confirm": "Confirmar",
        "btn_apply": "Aplicar",
        "btn_close": "Cerrar",
        "btn_copy": "Copiar",
        "btn_copied": "Copiado",
        "btn_reveal": "Mostrar",
        "btn_hide": "Ocultar",
        # Overview pane
        "overview_title": "Resumen del router",
        "overview_lead": (
            "Vista en directo de cómo está configurado actualmente tu DIGI XGB430v y qué "
            "puertos tienen enlace activo."
        ),
        "overview_untested_firmware_banner": (
            "Modelo o versión de firmware no probados ({model} · {firmware}). "
            "RouterReclaim está verificado en XGB430v Pro Build 250808 — guarda una copia "
            "cifrada antes de hacer cambios."
        ),
        "overview_group_summary": "Estado actual",
        "overview_group_ports": "Puertos Ethernet",
        "overview_mode_label": "Modo de funcionamiento",
        "overview_mode_routed": "Modo enrutado (DIGI de fábrica)",
        "overview_mode_bridge": "Modo Bridge GPON activo",
        "overview_isp_label": "Gestión remota del operador",
        "overview_isp_active": "Permitida (TR-069 / CWMP activo)",
        "overview_isp_blocked": "Bloqueada (TR-069 / CWMP desactivado)",
        "overview_voip_label": "Telefonía fija VoIP de DIGI",
        "overview_voip_active": "Activa en una VLAN separada",
        "overview_voip_none": "No configurada",
        "overview_mgmt_ip_label": "IP de gestión",
        "port_up": "Enlace activo",
        "port_empty": "Sin cable",
        "port_recommended": "Recomendado",
        # Reclaim & Security pane
        "reclaim_title": "Control y seguridad",
        "reclaim_lead": (
            "Bloquea la gestión remota del operador y las interfaces de depuración locales, "
            "o cambia la contraseña de admin sin activar el modo Bridge."
        ),
        "reclaim_lock_all_btn": "Bloquear todo",
        "reclaim_all_locked_btn": "Todo el acceso remoto bloqueado",
        "reclaim_group_operator": "Operador y acceso remoto",
        "reclaim_group_accounts": "Cuenta del router y Wi-Fi",
        "sec_cwmp_title": "Detener la gestión remota de DIGI",
        "sec_cwmp_overview": (
            "Impide que los servidores de autoconfiguración de DIGI lean los ajustes, "
            "apliquen cambios o reviertan el modo Bridge."
        ),
        "sec_cwmp_tech": "TR-069 / CWMP · DEV2_MANAGEMENT_SERVER.enableCWMP",
        "state_allowed": "Permitido",
        "state_blocked": "Bloqueado",
        "sec_remote_title": "Cerrar web remota y consolas de depuración",
        "sec_remote_overview": (
            "Desactiva permanentemente la administración remota HTTP/HTTPS, Telnet y SSH "
            "desde esta herramienta. No se ofrece reactivación intencionadamente."
        ),
        "sec_remote_tech": "Solo bloqueo · DEV2_HTTP_CFG, DEV2_TELNET_CFG, DEV2_SSH_CFG",
        "state_open_count": "{count} abiertos",
        "state_closed": "Cerrado",
        "btn_close_all": "Cerrar todo",
        "sec_admin_pwd_title": "Cambiar contraseña de admin",
        "sec_admin_pwd_overview": (
            "Sustituye la contraseña de fábrica de la cuenta admin verificada por una "
            "que solo conozcas tú. Limitado a admin en la v1."
        ),
        "sec_admin_pwd_tech": "Cuenta: admin · /cgi/auth (6–32 caracteres, ≥2 tipos de caracteres)",
        "btn_change_password": "Cambiar contraseña",
        "sec_wifi_title": "Wi-Fi del router DIGI",
        "sec_wifi_overview": (
            "Apaga las radios integradas de 2,4 GHz y 5 GHz cuando uses tu propio router, "
            "o déjalas encendidas en modo enrutado."
        ),
        "sec_wifi_tech": "Radios inalámbricas · DEV2_ADT_WIFI_COMMON.primaryEnable",
        "state_on": "Activado",
        "state_off": "Desactivado",
        # Bridge Mode pane
        "bridge_title": "Modo Bridge",
        "bridge_lead": (
            "Opcional: pasa tu conexión de fibra directamente al puerto WAN de tu propio "
            "router dejando intacta la telefonía fija VoIP de DIGI."
        ),
        "bridge_group_main": "Configuración y gestión del Bridge",
        "bridge_enable_title": "Configurar modo Bridge GPON",
        "bridge_enable_overview": (
            "Desactiva TR-069, extrae tus credenciales PPPoE, crea un bridge PON "
            "transparente en el puerto LAN elegido y pausa el PPPoE de DIGI."
        ),
        "bridge_enable_tech": "DEV2_ADT_WAN · Bridge PON + desactivar PPPoE PON (VLAN VoIP intacta)",
        "btn_setup_bridge": "Configurar modo Bridge",
        "bridge_active_label": "Bridge activo",
        "bridge_mgmt_ip_title": "Mover IP de gestión",
        "bridge_mgmt_ip_overview": (
            "Cambia la IP LAN del router DIGI (por ejemplo a 192.168.200.1) para que no "
            "coincida con tu propio router en 192.168.1.1."
        ),
        "bridge_mgmt_ip_tech": "DEV2_ADT_LAN · Dirección IPv4 LAN y máscara de subred",
        "btn_change_ip": "Cambiar IP",
        "bridge_revert_title": "Revertir a modo enrutado",
        "bridge_revert_overview": (
            "Elimina la interfaz WAN en modo Bridge GPON y vuelve a activar la conexión "
            "PPPoE de fábrica de DIGI para que este router gestione Internet."
        ),
        "bridge_revert_tech": "DEV2_ADT_WAN · Eliminar Bridge PON y activar PPPoE PON",
        "btn_revert_bridge": "Revertir a modo enrutado",
        # Backups & Details pane
        "backups_title": "Copias y datos",
        "backups_lead": (
            "Guarda copias cifradas, consulta los datos PPPoE, GPON, VoIP y cuentas "
            "extraídas, o abre un archivo de copia sin conexión."
        ),
        "btn_save_backup": "Guardar copia cifrada",
        "backups_group_details": "Credenciales y herramientas sin conexión",
        "bak_pppoe_title": "Credenciales PPPoE de Internet de DIGI",
        "bak_pppoe_overview": (
            "Usuario y contraseña para conectar tu propio router a Internet en modo "
            "Bridge (sin etiqueta VLAN); la VLAN de fibra se muestra como referencia "
            "por si sustituyes la ONT."
        ),
        "bak_pppoe_tech": "WAN PPPoE · Sin etiqueta VLAN en tu router al estar en Bridge",
        "bak_gpon_sip_title": "Datos ópticos GPON y VoIP de telefonía fija",
        "bak_gpon_sip_overview": (
            "Número de serie ONT, contraseña GPON y detalles de la VLAN de voz guardados "
            "en la configuración del router."
        ),
        "bak_gpon_sip_tech": "ONT GPON / SIP · Extraído del XML de configuración del router",
        "bak_accounts_title": "Cuentas locales del router",
        "bak_accounts_overview": (
            "Cuentas de gestión locales encontradas en la copia de seguridad. Los cambios "
            "de contraseña de esta herramienta se aplican a la cuenta admin."
        ),
        "bak_accounts_tech": "Cuentas web/CLI locales · Descifradas de _backupcfg.bin",
        "bak_offline_title": "Inspector de copias sin conexión",
        "bak_offline_overview": (
            "Descifra localmente cualquier archivo _backupcfg.bin guardado sin conectarte "
            "a un router, o exporta el XML descifrado."
        ),
        "bak_offline_tech": "DES-ECB + TP-Link LZSS · Descifrado local en memoria",
        "btn_open_backup": "Abrir archivo de copia",
        "btn_export_xml": "Exportar XML descifrado",
        "field_username": "Usuario",
        "field_password": "Contraseña",
        "field_vlan": "VLAN de Internet",
        "field_gpon_sn": "Serie GPON (SN)",
        "field_gpon_pwd": "Contraseña GPON",
        "field_none_found": "No se encontró ninguno",
        "backup_saved_notice": "Copia guardada en {path}",
        "xml_saved_notice": "XML descifrado guardado en {path}",
        "offline_title": "Inspector de copias sin conexión",
        "offline_subtitle": "Archivo: {filename}",
        "offline_back_btn": "Volver a Conectar",
        # Modals & guardrails
        "modal_lock_all_title": "¿Bloquear todo el acceso remoto?",
        "modal_lock_all_body": (
            "Esto desactivará TR-069 / CWMP de DIGI y cerrará permanentemente el acceso "
            "remoto HTTP/HTTPS, Telnet y SSH. Tu sesión web local y el Wi-Fi siguen igual."
        ),
        "modal_cwmp_disable_title": "¿Bloquear la gestión remota de DIGI?",
        "modal_cwmp_disable_body": (
            "Desactivar TR-069 / CWMP impide que los servidores ACS de DIGI modifiquen "
            "tu router o reviertan el modo Bridge."
        ),
        "modal_cwmp_enable_title": "¿Permitir la gestión remota de DIGI?",
        "modal_cwmp_enable_body": (
            "Activar TR-069 / CWMP permite que los servidores de DIGI vuelvan a gestionar "
            "este router y puede sobrescribir ajustes o revertir el modo Bridge."
        ),
        "modal_close_remote_title": "¿Cerrar web remota, Telnet y SSH?",
        "modal_close_remote_body": (
            "Esto desactiva el acceso remoto HTTP/HTTPS, Telnet y SSH. Por seguridad, esta "
            "herramienta solo bloquea estos servicios y no puede volver a activarlos."
        ),
        "modal_default_pwd_prompt_title": "¿Actualizar contraseña admin por defecto?",
        "modal_default_pwd_prompt_body": (
            "El acceso remoto del operador está bloqueado, pero parece que la cuenta admin "
            "sigue usando la contraseña de fábrica. ¿Establecer una privada ahora?"
        ),
        "modal_default_pwd_prompt_cta": "Cambiar contraseña de admin",
        "modal_wifi_off_title": "¿Desactivar el Wi-Fi de DIGI?",
        "modal_wifi_off_wired_body": (
            "Hay un cable de gestión activo en LAN1–LAN4, así que desactivar el Wi-Fi de "
            "DIGI mantendrá tu acceso por cable funcionando."
        ),
        "modal_wifi_off_lockout_body": (
            "Aviso: no se detecta ningún cable en LAN1–LAN4. Desactivar el Wi-Fi de DIGI "
            "ahora te desconectará hasta que conectes un cable Ethernet en LAN1–LAN4."
        ),
        "modal_wifi_on_title": "¿Activar el Wi-Fi de DIGI?",
        "modal_wifi_on_body": (
            "Esto volverá a activar las radios inalámbricas de 2,4 GHz y 5 GHz del router DIGI."
        ),
        "modal_pwd_title": "Cambiar contraseña de admin",
        "modal_pwd_lead": (
            "Establece una nueva contraseña para la cuenta admin verificada. Guárdala en tu "
            "gestor de contraseñas antes de aplicarla."
        ),
        "modal_pwd_generate_btn": "Generar contraseña segura",
        "modal_pwd_input_label": "Nueva contraseña de admin",
        "modal_pwd_confirm_label": "Confirmar nueva contraseña",
        "modal_pwd_rules": (
            "Entre 6 y 32 caracteres, sin espacios y al menos dos tipos de caracteres "
            "(letras, dígitos o símbolos ~!@#$%^&*?_-)."
        ),
        "modal_pwd_saved_check": "He guardado esta nueva contraseña de admin en un lugar seguro",
        "modal_pwd_mismatch": "Las dos contraseñas no coinciden.",
        "modal_pwd_success": "Contraseña de admin actualizada y verificada.",
        "modal_bridge_title": "Configurar modo Bridge GPON",
        "modal_bridge_step1_title": "1. Elige el puerto y copia tus credenciales PPPoE",
        "modal_bridge_port_label": "Puerto LAN de DIGI conectado a la WAN de tu propio router",
        "modal_bridge_vlan_label": "VLAN de Internet de fibra detectada",
        "modal_bridge_backup_hint": (
            "Guarda antes una copia de seguridad para conservar siempre los ajustes originales."
        ),
        "modal_bridge_pppoe_heading": "Copia estos ajustes PPPoE antes de cambiar",
        "modal_bridge_apply_btn": "Cambiar a modo Bridge",
        "modal_bridge_done_title": "2. El modo Bridge está activo",
        "modal_bridge_done_lead": (
            "Conecta el puerto WAN de tu router al puerto DIGI seleccionado e introduce el "
            "usuario y la contraseña PPPoE anteriores sin etiqueta VLAN."
        ),
        "modal_bridge_check_links_btn": "Comprobar enlaces",
        "modal_bridge_save_summary_btn": "Guardar resumen de configuración",
        "modal_bridge_link_bridged": "Enlace del puerto WAN en bridge",
        "modal_bridge_link_mgmt": "Enlace LAN de gestión",
        "summary_saved_notice": "Resumen de configuración guardado en {path}",
        "modal_ip_title": "Cambiar dirección IP de gestión",
        "modal_ip_lead": (
            "Mueve la dirección de gestión del router DIGI (por ejemplo 192.168.200.1) para "
            "que siga accesible junto a tu propio router."
        ),
        "modal_ip_field_label": "Nueva dirección IPv4",
        "modal_ip_mask_label": "Máscara de subred",
        "modal_ip_warning": (
            "Aplicar una nueva IP de gestión cerrará tu sesión actual hasta que te vuelvas "
            "a conectar en la nueva dirección."
        ),
        "modal_ip_applied": (
            "Dirección de gestión actualizada a {ip}. Reconéctate usando la nueva dirección."
        ),
        "modal_revert_title": "¿Revertir a modo enrutado?",
        "modal_revert_body": (
            "Esto elimina la interfaz WAN en modo Bridge GPON y vuelve a activar la "
            "conexión PPPoE de fábrica de DIGI."
        ),
        # Structured error messages
        "err_unreachable": (
            "No se pudo conectar con el router. Comprueba la dirección IP y tu cable o Wi-Fi."
        ),
        "err_auth_failed": (
            "Error al iniciar sesión. Revisa la contraseña del router e inténtalo de nuevo."
        ),
        "err_login_locked": (
            "El router bloqueó temporalmente los intentos de acceso. Espera un minuto e "
            "inténtalo de nuevo."
        ),
        "err_session_busy": (
            "Hay otra sesión web activa en el router. Ciérrala o espera un momento."
        ),
        "err_aes_unsupported": "Este firmware utiliza un modo de cifrado no compatible.",
        "err_invalid_backup": (
            "El archivo seleccionado no es una copia cifrada válida de XGB430v (_backupcfg.bin)."
        ),
        "err_generic": "{detail}",
        "err_not_connected": "No hay conexión con ningún router. Conéctate primero.",
        "err_invalid_input": "Revisa el valor introducido e inténtalo de nuevo.",
    },
}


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
