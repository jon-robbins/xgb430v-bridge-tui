"""Internationalised UI copy for the RouterReclaim desktop GUI (EN / CA / ES)."""

from __future__ import annotations

from typing import Any

from xgb430v_bridge.i18n import LANG_LABELS, SUPPORTED_LANGS, detect_language, set_language

GUI_TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        # Window / branding
        "app_name": "RouterReclaim",
        "app_tagline": "DIGI fibre router security & bridge utility",
        "recovery_footer": (
            "Recovery: keep an encrypted backup or hold the rear Reset pinhole for 10 s."
        ),
        # Connect screen
        "connect_title": "RouterReclaim",
        "connect_subtitle": "Sign in to your DIGI router to manage security or Bridge Mode.",
        "connect_host_label": "Router address",
        "connect_host_detecting": "Searching…",
        "connect_host_detected": "Found",
        "connect_host_not_found": "Not detected — enter IP",
        "connect_username_label": "Username",
        "connect_username_placeholder": "user",
        "connect_username_help": "Use 'user' (rear sticker) or 'admin'.",
        "connect_password_label": "Password",
        "connect_password_help": "Rear sticker password for 'user', or your admin password.",
        "connect_password_placeholder": "Enter password",
        "connect_button": "Connect",
        "connect_busy_connecting": "Connecting…",
        "connect_busy_elevating": "Unlocking admin access…",
        "connect_offline_button": "Open Offline Backup…",
        "connect_redetect_button": "Detect",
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
        "btn_show": "Show",
        "btn_reveal": "Reveal",
        "btn_hide": "Hide",
        # Overview pane
        "overview_title": "Overview",
        "overview_lead": "Router status and live Ethernet port links.",
        "overview_untested_firmware_banner": (
            "Untested firmware ({model} · {firmware}). Verified on XGB430v Pro Build 250808 — "
            "save a backup before making changes."
        ),
        "overview_group_summary": "Summary",
        "overview_group_ports": "Back-panel Ethernet ports",
        "overview_mode_label": "Mode",
        "overview_mode_routed": "Routed (stock DIGI)",
        "overview_mode_bridge": "GPON Bridge",
        "overview_isp_label": "ISP remote control",
        "overview_isp_active": "Allowed",
        "overview_isp_blocked": "Blocked",
        "overview_voip_label": "Landline VoIP",
        "overview_voip_active": "Active (separate VLAN)",
        "overview_voip_none": "Not configured",
        "overview_mgmt_ip_label": "Management IP",
        "port_up": "Connected",
        "port_empty": "Empty",
        "port_recommended": "Recommended",
        "port_blue_tag": "Blue 10G WAN/LAN",
        "port_recommended_bridge": "Recommended for Bridge Mode",
        # Reclaim & Security pane
        "reclaim_title": "Reclaim & Security",
        "reclaim_lead": "Shut off ISP access and secure local login. Internet and landline stay up.",
        "reclaim_lock_all_btn": "Lock Down All",
        "reclaim_all_locked_btn": "Remote Access Locked",
        "reclaim_group_operator": "Operator & remote access",
        "reclaim_group_accounts": "Account & Wi-Fi",
        "sec_cwmp_title": "Block ISP remote control",
        "sec_cwmp_overview": "Stops DIGI from reading or changing settings remotely.",
        "sec_cwmp_tech": "TR-069 / CWMP lets DIGI push changes or overwrite Bridge Mode remotely. Safe to keep blocked.",
        "state_allowed": "Allowed",
        "state_blocked": "Blocked",
        "sec_remote_web_title": "Block remote web admin",
        "sec_remote_web_overview": "Stops router login from outside your home network.",
        "sec_remote_web_tech": "Blocks external HTTP and HTTPS admin login. Re-enabling here allows HTTPS only with Referer checks.",
        "sec_telnet_title": "Block Telnet",
        "sec_telnet_overview": "Turns off unencrypted command-line access.",
        "sec_telnet_tech": "Legacy plaintext shell. Re-enabling here allows local LAN Telnet only; remote Telnet stays off.",
        "sec_ssh_title": "Block SSH",
        "sec_ssh_overview": "Turns off encrypted shell login.",
        "sec_ssh_tech": "Command-line SSH shell. Re-enabling here allows local LAN SSH only; remote SSH stays off.",
        "sec_admin_pwd_title": "Hidden DIGI admin account",
        "sec_admin_pwd_overview": "Replace DIGI's hidden factory 'admin' password.",
        "sec_admin_pwd_tech": "DIGI provisions a hidden 'admin' account with full router control alongside 'user'. Changing it locks out factory credentials.",
        "btn_change_password": "Change…",
        "sec_wifi_title": "Router Wi-Fi",
        "sec_wifi_overview": "Turn off if you use a separate Wi-Fi router.",
        "sec_wifi_tech": "Switches both the 2.4 GHz and 5 GHz radios on this router.",
        "state_on": "On",
        "state_off": "Off",
        # Bridge Mode pane
        "bridge_title": "Bridge Mode",
        "bridge_lead": "Optional. Pass fibre straight to your own router while keeping landline VoIP.",
        "bridge_group_main": "Bridge configuration",
        "bridge_enable_title": "Fibre Bridge Mode",
        "bridge_enable_overview": "Passes fibre through one port and pauses built-in routing.",
        "bridge_enable_tech": "Creates a GPON Bridge WAN bound to one Ethernet port while keeping landline VoIP active.",
        "btn_setup_bridge": "Set Up…",
        "bridge_active_label": "Bridge active",
        "bridge_mgmt_ip_title": "Management IP",
        "bridge_mgmt_ip_overview": "Avoid IP conflicts with your own router (e.g. 192.168.200.1).",
        "bridge_mgmt_ip_tech": "Updates the router's local LAN IPv4 address and DHCP server pool.",
        "btn_change_ip": "Change IP…",
        "bridge_revert_title": "Return to Routed Mode",
        "bridge_revert_overview": "Remove the bridge and restore stock DIGI routing.",
        "bridge_revert_tech": "Deletes the GPON Bridge interface and re-enables the router's built-in PON PPPoE connection.",
        "btn_revert_bridge": "Revert…",
        # Backups & Details pane
        "backups_title": "Backups & Details",
        "backups_lead": "Encrypted backups, connection credentials, and offline inspection.",
        "btn_save_backup": "Save Backup…",
        "backups_group_details": "Credentials & offline tools",
        "bak_pppoe_title": "Internet login (PPPoE)",
        "bak_pppoe_overview": "Credentials for your own router in Bridge Mode.",
        "bak_pppoe_tech": "In Bridge Mode, configure your downstream router with these PPPoE credentials and no VLAN tag (untagged).",
        "bak_gpon_sip_title": "Fibre serial & landline VoIP",
        "bak_gpon_sip_overview": "Fibre serial number and landline VoIP credentials.",
        "bak_gpon_sip_tech": "Extracted from the router's GPON optical auth settings and SIP voice configuration.",
        "bak_accounts_title": "Router accounts",
        "bak_accounts_overview": "Local admin and user passwords stored in the backup.",
        "bak_accounts_tech": "Reads the local 'admin' and 'user' credentials embedded in _backupcfg.bin.",
        "bak_offline_title": "Offline backup file",
        "bak_offline_overview": "Decrypt a saved .bin backup or export XML.",
        "bak_offline_tech": "Decrypts TP-Link DES-ECB + LZSS backup files locally without connecting to a router.",
        "btn_open_backup": "Open File…",
        "btn_export_xml": "Export XML…",
        "field_username": "Username",
        "field_password": "Password",
        "field_vlan": "Fibre VLAN (ref)",
        "field_gpon_sn": "GPON Serial",
        "field_gpon_pwd": "GPON Password",
        "field_none_found": "None found",
        "backup_saved_notice": "Saved backup to {path}",
        "xml_saved_notice": "Saved decrypted XML to {path}",
        "offline_title": "Offline Backup",
        "offline_subtitle": "File: {filename}",
        "offline_back_btn": "Back",
        # Modals & guardrails
        "modal_lock_all_title": "Lock down all remote access?",
        "modal_lock_all_body": (
            "Disables DIGI TR-069 / CWMP and blocks remote HTTP/S, Telnet, and SSH. "
            "Local web access and Wi-Fi stay active."
        ),
        "modal_cwmp_disable_title": "Block ISP remote control?",
        "modal_cwmp_disable_body": (
            "Stops DIGI servers from reading settings or reverting Bridge Mode."
        ),
        "modal_cwmp_enable_title": "Allow ISP remote control?",
        "modal_cwmp_enable_body": (
            "Lets DIGI servers manage this router again and may overwrite your settings."
        ),
        "modal_remote_web_disable_title": "Block remote web admin?",
        "modal_remote_web_disable_body": (
            "Turns off external HTTP and HTTPS router login while keeping local access active."
        ),
        "modal_remote_web_enable_title": "Allow remote web admin?",
        "modal_remote_web_enable_body": (
            "Enables HTTPS-only remote login with Referer checks. Leave blocked unless needed."
        ),
        "modal_telnet_disable_title": "Block Telnet access?",
        "modal_telnet_disable_body": (
            "Turns off both local and remote Telnet shells on the router."
        ),
        "modal_telnet_enable_title": "Allow local Telnet access?",
        "modal_telnet_enable_body": (
            "Turns on plaintext Telnet on your home LAN only. Remote Telnet stays disabled."
        ),
        "modal_ssh_disable_title": "Block SSH access?",
        "modal_ssh_disable_body": (
            "Turns off both local and remote SSH shell access on the router."
        ),
        "modal_ssh_enable_title": "Allow local SSH access?",
        "modal_ssh_enable_body": (
            "Turns on SSH on your home LAN only. Remote SSH stays disabled."
        ),
        "modal_default_pwd_prompt_title": "Update default admin password?",
        "modal_default_pwd_prompt_body": (
            "Remote access is blocked, but the admin account still uses its factory password."
        ),
        "modal_default_pwd_prompt_cta": "Change Admin Password",
        "modal_wifi_off_title": "Turn off router Wi-Fi?",
        "modal_wifi_off_wired_body": (
            "A wired cable is active on LAN 1–4, so you will keep local access."
        ),
        "modal_wifi_off_lockout_body": (
            "No wired cable detected on LAN 1–4. Turning Wi-Fi off will disconnect you until "
            "you plug in an Ethernet cable."
        ),
        "modal_wifi_on_title": "Turn on router Wi-Fi?",
        "modal_wifi_on_body": "Re-enables the router's 2.4 GHz and 5 GHz radios.",
        "modal_pwd_title": "Change hidden 'admin' password",
        "modal_pwd_lead": (
            "DIGI ships this router with a hidden 'admin' superuser account they can access if "
            "remote control is on. Save both the username and new password before applying."
        ),
        "modal_pwd_username_label": "Username",
        "modal_pwd_generate_btn": "Generate strong password",
        "modal_pwd_input_label": "New admin password",
        "modal_pwd_confirm_label": "Confirm password",
        "modal_pwd_rules": "6–32 chars, no spaces, ≥2 types (letters, digits, ~!@#$%^&*?_-).",
        "modal_pwd_saved_check": "I have saved this new password",
        "modal_pwd_mismatch": "Passwords do not match.",
        "modal_pwd_success": "Admin password updated.",
        "modal_bridge_title": "Fibre Bridge Mode",
        "modal_bridge_step1_title": "1. Choose port & copy PPPoE login",
        "modal_bridge_port_label": "Port connected to your own router's WAN",
        "modal_bridge_vlan_label": "Fibre Internet VLAN",
        "modal_bridge_backup_hint": "Save a backup first so you can always restore stock settings.",
        "modal_bridge_pppoe_heading": "Copy these PPPoE details before switching",
        "modal_bridge_apply_btn": "Switch to Bridge Mode",
        "modal_bridge_done_title": "2. Bridge Mode is active",
        "modal_bridge_done_lead": (
            "Connect your own router's WAN to the chosen port and enter the PPPoE login above "
            "without a VLAN tag."
        ),
        "modal_bridge_check_links_btn": "Check port links",
        "modal_bridge_save_summary_btn": "Save summary…",
        "modal_bridge_link_bridged": "Bridged WAN port",
        "modal_bridge_link_mgmt": "Management LAN",
        "summary_saved_notice": "Saved setup summary to {path}",
        "modal_ip_title": "Change management IP",
        "modal_ip_lead": (
            "Move this router's local IP (e.g. 192.168.200.1) so it does not clash with your router."
        ),
        "modal_ip_field_label": "New IPv4 address",
        "modal_ip_mask_label": "Subnet mask",
        "modal_ip_warning": "Your session will disconnect until you reconnect at the new IP.",
        "modal_ip_applied": "Management IP changed to {ip}. Sign in at the new address.",
        "modal_revert_title": "Return to Routed Mode?",
        "modal_revert_body": "Deletes the GPON Bridge interface and restores stock DIGI PPPoE.",
        # Structured error messages
        "err_unreachable": "Could not reach the router. Check the IP and network connection.",
        "err_auth_failed": "Sign-in failed. Check username and password.",
        "err_login_locked": "Too many failed attempts. Wait 60 seconds and try again.",
        "err_session_busy": "Another web session is active on the router. Close it or wait a moment.",
        "err_aes_unsupported": "Unsupported firmware backup encryption (AES enabled).",
        "err_invalid_backup": "Not a valid encrypted XGB430v backup (.bin).",
        "err_generic": "{detail}",
        "err_not_connected": "Not connected to a router.",
        "err_invalid_input": "Check the entered value and try again.",
    },
    "ca": {
        # Window / branding
        "app_name": "RouterReclaim",
        "app_tagline": "Seguretat i mode Bridge per al router de fibra DIGI",
        "recovery_footer": (
            "Recuperació: desa una còpia xifrada o prem el botó Reset posterior 10 s."
        ),
        # Connect screen
        "connect_title": "RouterReclaim",
        "connect_subtitle": "Inicia sessió al router DIGI per gestionar la seguretat o el mode Bridge.",
        "connect_host_label": "Adreça del router",
        "connect_host_detecting": "Cercant…",
        "connect_host_detected": "Trobat",
        "connect_host_not_found": "No detectat — introdueix la IP",
        "connect_username_label": "Usuari",
        "connect_username_placeholder": "user",
        "connect_username_help": "Fes servir «user» (etiqueta) o «admin».",
        "connect_password_label": "Contrasenya",
        "connect_password_help": "Contrasenya de l'etiqueta per a «user», o la d'admin.",
        "connect_password_placeholder": "Introdueix la contrasenya",
        "connect_button": "Connecta",
        "connect_busy_connecting": "Connectant…",
        "connect_busy_elevating": "Desbloquejant accés admin…",
        "connect_offline_button": "Obre còpia fora de línia…",
        "connect_redetect_button": "Detecta",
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
        "btn_show": "Mostra",
        "btn_reveal": "Mostra",
        "btn_hide": "Amaga",
        # Overview pane
        "overview_title": "Resum",
        "overview_lead": "Estat del router i enllaços dels ports Ethernet.",
        "overview_untested_firmware_banner": (
            "Firmware no provat ({model} · {firmware}). Verificat a XGB430v Pro Build 250808 — "
            "desa una còpia abans de fer canvis."
        ),
        "overview_group_summary": "Resum",
        "overview_group_ports": "Ports Ethernet posteriors",
        "overview_mode_label": "Mode",
        "overview_mode_routed": "Encaminat (DIGI)",
        "overview_mode_bridge": "Bridge GPON",
        "overview_isp_label": "Control remot ISP",
        "overview_isp_active": "Permès",
        "overview_isp_blocked": "Bloquejat",
        "overview_voip_label": "Telèfon fix VoIP",
        "overview_voip_active": "Actiu (VLAN separada)",
        "overview_voip_none": "Sense configurar",
        "overview_mgmt_ip_label": "IP de gestió",
        "port_up": "Connectat",
        "port_empty": "Buit",
        "port_recommended": "Recomanat",
        "port_blue_tag": "Blau 10G WAN/LAN",
        "port_recommended_bridge": "Recomanat per a Mode Bridge",
        # Reclaim & Security pane
        "reclaim_title": "Control i seguretat",
        "reclaim_lead": "Talla l'accés de l'operador i assegura el router. Internet i fix continuen actius.",
        "reclaim_lock_all_btn": "Bloqueja-ho tot",
        "reclaim_all_locked_btn": "Accés remot bloquejat",
        "reclaim_group_operator": "Operador i accés remot",
        "reclaim_group_accounts": "Compte i Wi-Fi",
        "sec_cwmp_title": "Bloqueja el control remot de DIGI",
        "sec_cwmp_overview": "Impedeix que DIGI llegeixi o canviï ajustos remotament.",
        "sec_cwmp_tech": "TR-069 / CWMP permet a DIGI enviar canvis o sobreescriure el mode Bridge remotament. És segur deixar-lo bloquejat.",
        "state_allowed": "Permès",
        "state_blocked": "Bloquejat",
        "sec_remote_web_title": "Bloqueja l'administració web remota",
        "sec_remote_web_overview": "Impedeix iniciar sessió al router des de fora de casa.",
        "sec_remote_web_tech": "Bloqueja l'accés web extern HTTP i HTTPS. Si el reactives aquí, només s'activa HTTPS amb comprovació Referer.",
        "sec_telnet_title": "Bloqueja Telnet",
        "sec_telnet_overview": "Desactiva l'accés per consola sense xifrar.",
        "sec_telnet_tech": "Consola en text pla antiga. Si es reactiva aquí, només funciona a la xarxa local; el Telnet remot continua desactivat.",
        "sec_ssh_title": "Bloqueja SSH",
        "sec_ssh_overview": "Desactiva l'accés de consola xifrada.",
        "sec_ssh_tech": "Consola SSH. Si es reactiva aquí, només funciona a la xarxa local; l'SSH remot continua desactivat.",
        "sec_admin_pwd_title": "Compte ocult «admin» de DIGI",
        "sec_admin_pwd_overview": "Substitueix la contrasenya de fàbrica del compte ocult «admin».",
        "sec_admin_pwd_tech": "DIGI inclou un compte ocult «admin» amb control total del router a banda de «user». Canviar-lo anul·la les credencials de fàbrica.",
        "btn_change_password": "Canvia…",
        "sec_wifi_title": "Wi-Fi del router",
        "sec_wifi_overview": "Apaga-la si fas servir un altre router Wi-Fi.",
        "sec_wifi_tech": "Encén o apaga les ràdios de 2,4 GHz i 5 GHz d'aquest router.",
        "state_on": "Encès",
        "state_off": "Apagat",
        # Bridge Mode pane
        "bridge_title": "Mode Bridge",
        "bridge_lead": "Opcional. Passa la fibra al teu router mantenint la línia fixa VoIP.",
        "bridge_group_main": "Configuració de Bridge",
        "bridge_enable_title": "Mode Bridge de fibra",
        "bridge_enable_overview": "Passa la fibra per un port i atura l'encaminament intern.",
        "bridge_enable_tech": "Crea una WAN Bridge GPON vinculada a un port Ethernet mantenint activa la línia fixa VoIP.",
        "btn_setup_bridge": "Configura…",
        "bridge_active_label": "Bridge actiu",
        "bridge_mgmt_ip_title": "IP de gestió",
        "bridge_mgmt_ip_overview": "Evita conflictes d'IP amb el teu router (p. ex. 192.168.200.1).",
        "bridge_mgmt_ip_tech": "Actualitza l'adreça IPv4 local del router i el servidor DHCP.",
        "btn_change_ip": "Canvia IP…",
        "bridge_revert_title": "Torna al mode encaminat",
        "bridge_revert_overview": "Elimina el Bridge i recupera l'encaminament de DIGI.",
        "bridge_revert_tech": "Elimina la interfície Bridge GPON i reactiva la connexió PON PPPoE interna del router.",
        "btn_revert_bridge": "Reverteix…",
        # Backups & Details pane
        "backups_title": "Còpies i dades",
        "backups_lead": "Còpies xifrades, credencials de connexió i inspecció fora de línia.",
        "btn_save_backup": "Desa còpia…",
        "backups_group_details": "Credencials i eines locals",
        "bak_pppoe_title": "Accés d'Internet (PPPoE)",
        "bak_pppoe_overview": "Credencials per al teu router en mode Bridge.",
        "bak_pppoe_tech": "En mode Bridge, configura el teu router amb aquestes credencials PPPoE sense etiqueta VLAN (untagged).",
        "bak_gpon_sip_title": "Sèrie de fibra i VoIP",
        "bak_gpon_sip_overview": "Número de sèrie GPON i credencials de línia fixa VoIP.",
        "bak_gpon_sip_tech": "Extret dels ajustos òptics GPON i la configuració de veu SIP del router.",
        "bak_accounts_title": "Comptes del router",
        "bak_accounts_overview": "Contrasenyes locals d'admin i user desades a la còpia.",
        "bak_accounts_tech": "Llegeix les credencials locals «admin» i «user» contingudes a _backupcfg.bin.",
        "bak_offline_title": "Fitxer de còpia fora de línia",
        "bak_offline_overview": "Desxifra un fitxer .bin o exporta l'XML.",
        "bak_offline_tech": "Desxifra còpies DES-ECB + LZSS de TP-Link localment sense connectar-se al router.",
        "btn_open_backup": "Obre fitxer…",
        "btn_export_xml": "Exporta XML…",
        "field_username": "Usuari",
        "field_password": "Contrasenya",
        "field_vlan": "VLAN fibra (ref)",
        "field_gpon_sn": "Sèrie GPON",
        "field_gpon_pwd": "Contrasenya GPON",
        "field_none_found": "No trobat",
        "backup_saved_notice": "Còpia desada a {path}",
        "xml_saved_notice": "XML desxifrat desat a {path}",
        "offline_title": "Còpia fora de línia",
        "offline_subtitle": "Fitxer: {filename}",
        "offline_back_btn": "Enrere",
        # Modals & guardrails
        "modal_lock_all_title": "Bloquejar tot l'accés remot?",
        "modal_lock_all_body": (
            "Desactiva TR-069 / CWMP i bloqueja HTTP/S remot, Telnet i SSH. "
            "L'accés local i la Wi-Fi es mantenen."
        ),
        "modal_cwmp_disable_title": "Bloquejar el control remot de l'ISP?",
        "modal_cwmp_disable_body": (
            "Impedeix que DIGI llegeixi ajustos o reverteixi el mode Bridge."
        ),
        "modal_cwmp_enable_title": "Permetre el control remot de l'ISP?",
        "modal_cwmp_enable_body": (
            "Permet que DIGI gestioni el router de nou i pugui sobreescriure ajustos."
        ),
        "modal_remote_web_disable_title": "Bloquejar la web remota?",
        "modal_remote_web_disable_body": (
            "Desactiva l'accés web extern per HTTP i HTTPS mantenint l'accés local actiu."
        ),
        "modal_remote_web_enable_title": "Permetre la web remota?",
        "modal_remote_web_enable_body": (
            "Activa l'accés remot només per HTTPS amb comprovació Referer."
        ),
        "modal_telnet_disable_title": "Bloquejar l'accés Telnet?",
        "modal_telnet_disable_body": (
            "Desactiva les consoles Telnet locals i remotes al router."
        ),
        "modal_telnet_enable_title": "Permetre l'accés Telnet local?",
        "modal_telnet_enable_body": (
            "Activa Telnet en text pla només a la teva xarxa local. El Telnet remot segueix desactivat."
        ),
        "modal_ssh_disable_title": "Bloquejar l'accés SSH?",
        "modal_ssh_disable_body": (
            "Desactiva les consoles SSH locals i remotes al router."
        ),
        "modal_ssh_enable_title": "Permetre l'accés SSH local?",
        "modal_ssh_enable_body": (
            "Activa SSH només a la teva xarxa local. L'SSH remot segueix desactivat."
        ),
        "modal_default_pwd_prompt_title": "Actualitzar la contrasenya d'admin?",
        "modal_default_pwd_prompt_body": (
            "L'accés remot està bloquejat, però admin encara usa la contrasenya de fàbrica."
        ),
        "modal_default_pwd_prompt_cta": "Canvia contrasenya d'admin",
        "modal_wifi_off_title": "Apagar la Wi-Fi del router?",
        "modal_wifi_off_wired_body": (
            "Hi ha un cable actiu a LAN 1–4, així que mantindràs l'accés local."
        ),
        "modal_wifi_off_lockout_body": (
            "No s'ha detectat cap cable a LAN 1–4. Si apagues la Wi-Fi perdràs l'accés fins "
            "que connectis un cable Ethernet."
        ),
        "modal_wifi_on_title": "Encendre la Wi-Fi del router?",
        "modal_wifi_on_body": "Torna a activar les ràdios de 2,4 GHz i 5 GHz.",
        "modal_pwd_title": "Canvia la contrasenya oculta d'«admin»",
        "modal_pwd_lead": (
            "DIGI entrega aquest router amb un compte ocult «admin» accessible si el control remot "
            "és actiu. Desa tant l'usuari com la nova contrasenya abans d'aplicar."
        ),
        "modal_pwd_username_label": "Usuari",
        "modal_pwd_generate_btn": "Genera contrasenya segura",
        "modal_pwd_input_label": "Nova contrasenya d'admin",
        "modal_pwd_confirm_label": "Confirma contrasenya",
        "modal_pwd_rules": "6–32 caràcters, sense espais, ≥2 tipus (lletres, dígits, ~!@#$%^&*?_-).",
        "modal_pwd_saved_check": "He desat aquesta contrasenya",
        "modal_pwd_mismatch": "Les contrasenyes no coincideixen.",
        "modal_pwd_success": "Contrasenya d'admin actualitzada.",
        "modal_bridge_title": "Mode Bridge de fibra",
        "modal_bridge_step1_title": "1. Tria el port i copia l'accés PPPoE",
        "modal_bridge_port_label": "Port connectat a la WAN del teu router",
        "modal_bridge_vlan_label": "VLAN d'Internet",
        "modal_bridge_backup_hint": "Desa abans una còpia per poder restaurar la configuració original.",
        "modal_bridge_pppoe_heading": "Copia aquestes dades PPPoE abans de canviar",
        "modal_bridge_apply_btn": "Activa Mode Bridge",
        "modal_bridge_done_title": "2. Mode Bridge actiu",
        "modal_bridge_done_lead": (
            "Connecta la WAN del teu router al port triat i introdueix el PPPoE anterior sense etiqueta VLAN."
        ),
        "modal_bridge_check_links_btn": "Comprova enllaços",
        "modal_bridge_save_summary_btn": "Desa resum…",
        "modal_bridge_link_bridged": "Port WAN en bridge",
        "modal_bridge_link_mgmt": "LAN de gestió",
        "summary_saved_notice": "Resum desat a {path}",
        "modal_ip_title": "Canvia la IP de gestió",
        "modal_ip_lead": (
            "Mou la IP local d'aquest router (p. ex. 192.168.200.1) per evitar conflictes."
        ),
        "modal_ip_field_label": "Nova adreça IPv4",
        "modal_ip_mask_label": "Màscara de subxarxa",
        "modal_ip_warning": "La sessió es tancarà fins que et tornis a connectar a la nova IP.",
        "modal_ip_applied": "IP de gestió canviada a {ip}. Inicia sessió a la nova adreça.",
        "modal_revert_title": "Tornar al mode encaminat?",
        "modal_revert_body": "Elimina la interfície Bridge GPON i restaura el PPPoE de DIGI.",
        # Structured error messages
        "err_unreachable": "No s'ha pogut connectar amb el router. Revisa la IP i la connexió.",
        "err_auth_failed": "Error d'accés. Revisa l'usuari i la contrasenya.",
        "err_login_locked": "Massa intents fallits. Espera 60 segons i torna-ho a provar.",
        "err_session_busy": "Hi ha una altra sessió web activa al router. Tanca-la o espera.",
        "err_aes_unsupported": "Xifratge de còpia no compatible (AES activat).",
        "err_invalid_backup": "No és una còpia xifrada vàlida d'XGB430v (.bin).",
        "err_generic": "{detail}",
        "err_not_connected": "Sense connexió amb cap router.",
        "err_invalid_input": "Revisa el valor introduït i torna-ho a provar.",
    },
    "es": {
        # Window / branding
        "app_name": "RouterReclaim",
        "app_tagline": "Seguridad y modo Bridge para tu router de fibra DIGI",
        "recovery_footer": (
            "Recuperación: guarda una copia cifrada o pulsa el botón Reset trasero 10 s."
        ),
        # Connect screen
        "connect_title": "RouterReclaim",
        "connect_subtitle": "Inicia sesión en tu router DIGI para gestionar seguridad o modo Bridge.",
        "connect_host_label": "Dirección del router",
        "connect_host_detecting": "Buscando…",
        "connect_host_detected": "Encontrado",
        "connect_host_not_found": "No detectado — introduce la IP",
        "connect_username_label": "Usuario",
        "connect_username_placeholder": "user",
        "connect_username_help": "Usa «user» (pegatina) o «admin».",
        "connect_password_label": "Contraseña",
        "connect_password_help": "Contraseña de la pegatina para «user», o tu contraseña de admin.",
        "connect_password_placeholder": "Introduce la contraseña",
        "connect_button": "Conectar",
        "connect_busy_connecting": "Conectando…",
        "connect_busy_elevating": "Desbloqueando acceso admin…",
        "connect_offline_button": "Abrir copia sin conexión…",
        "connect_redetect_button": "Detectar",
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
        "btn_show": "Mostrar",
        "btn_reveal": "Mostrar",
        "btn_hide": "Ocultar",
        # Overview pane
        "overview_title": "Resumen",
        "overview_lead": "Estado del router y enlaces físicos de los puertos Ethernet.",
        "overview_untested_firmware_banner": (
            "Firmware no probado ({model} · {firmware}). Verificado en XGB430v Pro Build 250808 — "
            "guarda una copia antes de hacer cambios."
        ),
        "overview_group_summary": "Resumen",
        "overview_group_ports": "Puertos Ethernet traseros",
        "overview_mode_label": "Modo",
        "overview_mode_routed": "Enrutado (DIGI)",
        "overview_mode_bridge": "Bridge GPON",
        "overview_isp_label": "Control remoto ISP",
        "overview_isp_active": "Permitido",
        "overview_isp_blocked": "Bloqueado",
        "overview_voip_label": "Teléfono fijo VoIP",
        "overview_voip_active": "Activo (VLAN separada)",
        "overview_voip_none": "Sin configurar",
        "overview_mgmt_ip_label": "IP de gestión",
        "port_up": "Conectado",
        "port_empty": "Vacío",
        "port_recommended": "Recomendado",
        "port_blue_tag": "Azul 10G WAN/LAN",
        "port_recommended_bridge": "Recomendado para Modo Bridge",
        # Reclaim & Security pane
        "reclaim_title": "Control y seguridad",
        "reclaim_lead": "Corta el acceso del operador y protege el router. Internet y fijo siguen activos.",
        "reclaim_lock_all_btn": "Bloquear todo",
        "reclaim_all_locked_btn": "Acceso remoto bloqueado",
        "reclaim_group_operator": "Operador y acceso remoto",
        "reclaim_group_accounts": "Cuenta y Wi-Fi",
        "sec_cwmp_title": "Bloquear control remoto de DIGI",
        "sec_cwmp_overview": "Impide que DIGI lea o cambie ajustes de forma remota.",
        "sec_cwmp_tech": "TR-069 / CWMP permite a DIGI enviar cambios o sobrescribir el modo Bridge a distancia. Es seguro dejarlo bloqueado.",
        "state_allowed": "Permitido",
        "state_blocked": "Bloqueado",
        "sec_remote_web_title": "Bloquear administración web remota",
        "sec_remote_web_overview": "Impide iniciar sesión en el router desde fuera de tu red.",
        "sec_remote_web_tech": "Bloquea el inicio de sesión web externo HTTP y HTTPS. Al reactivarlo aquí solo se habilita HTTPS con comprobación Referer.",
        "sec_telnet_title": "Bloquear Telnet",
        "sec_telnet_overview": "Desactiva el acceso por consola sin cifrar.",
        "sec_telnet_tech": "Consola clásica en texto plano. Al reactivarla aquí solo funciona en tu red local; el Telnet remoto sigue desactivado.",
        "sec_ssh_title": "Bloquear SSH",
        "sec_ssh_overview": "Desactiva el inicio de sesión en consola cifrada.",
        "sec_ssh_tech": "Consola SSH. Al reactivarla aquí solo funciona en tu red local; el SSH remoto sigue desactivado.",
        "sec_admin_pwd_title": "Cuenta oculta «admin» de DIGI",
        "sec_admin_pwd_overview": "Reemplaza la contraseña de fábrica de la cuenta oculta «admin».",
        "sec_admin_pwd_tech": "DIGI incluye una cuenta oculta «admin» con control total del router además de «user». Cambiarla anula la clave de fábrica.",
        "btn_change_password": "Cambiar…",
        "sec_wifi_title": "Wi-Fi del router",
        "sec_wifi_overview": "Apágala si usas un router Wi-Fi propio.",
        "sec_wifi_tech": "Activa o desactiva las radios de 2,4 GHz y 5 GHz de este router.",
        "state_on": "Encendido",
        "state_off": "Apagado",
        # Bridge Mode pane
        "bridge_title": "Modo Bridge",
        "bridge_lead": "Opcional. Pasa la fibra a tu propio router manteniendo el fijo VoIP.",
        "bridge_group_main": "Configuración de Bridge",
        "bridge_enable_title": "Modo Bridge de fibra",
        "bridge_enable_overview": "Pasa la fibra por un puerto y pausa el enrutado interno.",
        "bridge_enable_tech": "Crea una WAN Bridge GPON asociada a un puerto Ethernet manteniendo activo el teléfono fijo VoIP.",
        "btn_setup_bridge": "Configurar…",
        "bridge_active_label": "Bridge activo",
        "bridge_mgmt_ip_title": "IP de gestión",
        "bridge_mgmt_ip_overview": "Evita conflictos de IP con tu router (ej. 192.168.200.1).",
        "bridge_mgmt_ip_tech": "Actualiza la dirección IPv4 local del router y el servidor DHCP.",
        "btn_change_ip": "Cambiar IP…",
        "bridge_revert_title": "Volver a modo enrutado",
        "bridge_revert_overview": "Elimina el Bridge y restaura el enrutado de DIGI.",
        "bridge_revert_tech": "Elimina la interfaz Bridge GPON y reactiva la conexión PON PPPoE interna del router.",
        "btn_revert_bridge": "Revertir…",
        # Backups & Details pane
        "backups_title": "Copias y datos",
        "backups_lead": "Copias cifradas, credenciales de conexión e inspección sin conexión.",
        "btn_save_backup": "Guardar copia…",
        "backups_group_details": "Credenciales y herramientas",
        "bak_pppoe_title": "Acceso a Internet (PPPoE)",
        "bak_pppoe_overview": "Credenciales para tu propio router en modo Bridge.",
        "bak_pppoe_tech": "En modo Bridge, configura tu router con estas credenciales PPPoE y sin etiqueta VLAN (untagged).",
        "bak_gpon_sip_title": "Serie de fibra y fijo VoIP",
        "bak_gpon_sip_overview": "Número de serie GPON y credenciales del teléfono fijo VoIP.",
        "bak_gpon_sip_tech": "Extraído de los ajustes ópticos GPON y la configuración de voz SIP del router.",
        "bak_accounts_title": "Cuentas del router",
        "bak_accounts_overview": "Contraseñas locales de admin y user guardadas en la copia.",
        "bak_accounts_tech": "Lee las credenciales locales «admin» y «user» incluidas en _backupcfg.bin.",
        "bak_offline_title": "Archivo de copia sin conexión",
        "bak_offline_overview": "Descifra un archivo .bin o exporta el XML.",
        "bak_offline_tech": "Descifra copias DES-ECB + LZSS de TP-Link localmente sin conectarse al router.",
        "btn_open_backup": "Abrir archivo…",
        "btn_export_xml": "Exportar XML…",
        "field_username": "Usuario",
        "field_password": "Contraseña",
        "field_vlan": "VLAN fibra (ref)",
        "field_gpon_sn": "Serie GPON",
        "field_gpon_pwd": "Contraseña GPON",
        "field_none_found": "No encontrado",
        "backup_saved_notice": "Copia guardada en {path}",
        "xml_saved_notice": "XML descifrado guardado en {path}",
        "offline_title": "Copia sin conexión",
        "offline_subtitle": "Archivo: {filename}",
        "offline_back_btn": "Atrás",
        # Modals & guardrails
        "modal_lock_all_title": "¿Bloquear todo el acceso remoto?",
        "modal_lock_all_body": (
            "Desactiva TR-069 / CWMP y bloquea HTTP/S remoto, Telnet y SSH. "
            "El acceso local y el Wi-Fi siguen activos."
        ),
        "modal_cwmp_disable_title": "¿Bloquear el control remoto del ISP?",
        "modal_cwmp_disable_body": (
            "Impide que DIGI lea ajustes o revierta el modo Bridge."
        ),
        "modal_cwmp_enable_title": "¿Permitir el control remoto del ISP?",
        "modal_cwmp_enable_body": (
            "Permite que DIGI gestione el router de nuevo y pueda sobrescribir tus ajustes."
        ),
        "modal_remote_web_disable_title": "¿Bloquear la web remota?",
        "modal_remote_web_disable_body": (
            "Desactiva el inicio de sesión externo por HTTP y HTTPS manteniendo el acceso local."
        ),
        "modal_remote_web_enable_title": "¿Permitir la web remota?",
        "modal_remote_web_enable_body": (
            "Activa el acceso remoto solo por HTTPS con comprobación Referer."
        ),
        "modal_telnet_disable_title": "¿Bloquear el acceso Telnet?",
        "modal_telnet_disable_body": (
            "Desactiva las consolas Telnet locales y remotas del router."
        ),
        "modal_telnet_enable_title": "¿Permitir el acceso Telnet local?",
        "modal_telnet_enable_body": (
            "Activa Telnet en texto plano solo en tu red local. El Telnet remoto sigue desactivado."
        ),
        "modal_ssh_disable_title": "¿Bloquear el acceso SSH?",
        "modal_ssh_disable_body": (
            "Desactiva las consolas SSH locales y remotas del router."
        ),
        "modal_ssh_enable_title": "¿Permitir el acceso SSH local?",
        "modal_ssh_enable_body": (
            "Activa SSH solo en tu red local. El SSH remoto sigue desactivado."
        ),
        "modal_default_pwd_prompt_title": "¿Actualizar la contraseña de admin?",
        "modal_default_pwd_prompt_body": (
            "El acceso remoto está bloqueado, pero admin sigue usando la contraseña de fábrica."
        ),
        "modal_default_pwd_prompt_cta": "Cambiar contraseña de admin",
        "modal_wifi_off_title": "¿Apagar el Wi-Fi del router?",
        "modal_wifi_off_wired_body": (
            "Hay un cable activo en LAN 1–4, por lo que mantendrás el acceso local."
        ),
        "modal_wifi_off_lockout_body": (
            "No se detectó ningún cable en LAN 1–4. Apagar el Wi-Fi te desconectará hasta "
            "que conectes un cable Ethernet."
        ),
        "modal_wifi_on_title": "¿Encender el Wi-Fi del router?",
        "modal_wifi_on_body": "Reactiva las radios de 2,4 GHz y 5 GHz.",
        "modal_pwd_title": "Cambiar contraseña oculta de «admin»",
        "modal_pwd_lead": (
            "DIGI entrega este router con una cuenta oculta «admin» accesible si el control remoto "
            "está activo. Guarda tanto el usuario como la nueva contraseña antes de aplicar."
        ),
        "modal_pwd_username_label": "Usuario",
        "modal_pwd_generate_btn": "Generar contraseña segura",
        "modal_pwd_input_label": "Nueva contraseña de admin",
        "modal_pwd_confirm_label": "Confirmar contraseña",
        "modal_pwd_rules": "6–32 caracteres, sin espacios, ≥2 tipos (letras, dígitos, ~!@#$%^&*?_-).",
        "modal_pwd_saved_check": "He guardado esta contraseña",
        "modal_pwd_mismatch": "Las contraseñas no coinciden.",
        "modal_pwd_success": "Contraseña de admin actualizada.",
        "modal_bridge_title": "Modo Bridge de fibra",
        "modal_bridge_step1_title": "1. Elige puerto y copia el acceso PPPoE",
        "modal_bridge_port_label": "Puerto conectado a la WAN de tu router",
        "modal_bridge_vlan_label": "VLAN de Internet",
        "modal_bridge_backup_hint": "Guarda antes una copia para conservar los ajustes originales.",
        "modal_bridge_pppoe_heading": "Copia estos datos PPPoE antes de cambiar",
        "modal_bridge_apply_btn": "Activar Modo Bridge",
        "modal_bridge_done_title": "2. Modo Bridge activo",
        "modal_bridge_done_lead": (
            "Conecta la WAN de tu router al puerto elegido e introduce el PPPoE anterior sin etiqueta VLAN."
        ),
        "modal_bridge_check_links_btn": "Comprobar enlaces",
        "modal_bridge_save_summary_btn": "Guardar resumen…",
        "modal_bridge_link_bridged": "Puerto WAN en bridge",
        "modal_bridge_link_mgmt": "LAN de gestión",
        "summary_saved_notice": "Resumen guardado en {path}",
        "modal_ip_title": "Cambiar IP de gestión",
        "modal_ip_lead": (
            "Mueve la IP local de este router (ej. 192.168.200.1) para evitar conflictos."
        ),
        "modal_ip_field_label": "Nueva dirección IPv4",
        "modal_ip_mask_label": "Máscara de subred",
        "modal_ip_warning": "La sesión se cerrará hasta que te reconectes en la nueva IP.",
        "modal_ip_applied": "IP de gestión cambiada a {ip}. Inicia sesión en la nueva dirección.",
        "modal_revert_title": "¿Volver a modo enrutado?",
        "modal_revert_body": "Elimina la interfaz Bridge GPON y restaura el PPPoE de DIGI.",
        # Structured error messages
        "err_unreachable": "No se pudo conectar con el router. Revisa la IP y la conexión.",
        "err_auth_failed": "Error al iniciar sesión. Revisa el usuario y la contraseña.",
        "err_login_locked": "Demasiados intentos fallidos. Espera 60 segundos e inténtalo de nuevo.",
        "err_session_busy": "Hay otra sesión web activa en el router. Ciérrala o espera.",
        "err_aes_unsupported": "Cifrado de copia no compatible (AES activado).",
        "err_invalid_backup": "No es una copia cifrada válida de XGB430v (.bin).",
        "err_generic": "{detail}",
        "err_not_connected": "Sin conexión con ningún router.",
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
