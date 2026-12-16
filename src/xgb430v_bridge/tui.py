"""Rich + questionary interactive TUI for the DIGI TP-Link XGB430v / XGB430v Pro."""

from __future__ import annotations

import os
import secrets
import string
from datetime import datetime
from pathlib import Path

import httpx
import questionary
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from xgb430v_bridge import __version__
from xgb430v_bridge.backup import BackupCredentials, BackupError
from xgb430v_bridge.client import AuthError, RouterError, XGB430vClient, discover_router_ip
from xgb430v_bridge.i18n import LANG_LABELS, get_language, set_language, t
from xgb430v_bridge.operations import (
    ETH_PORT_LABELS,
    RouterStatus,
    active_mgmt_lan_ports,
    change_lan_ip,
    download_and_decrypt_backup,
    enable_bridge,
    eth_port_status,
    fetch_status,
    harden_router,
    revert_bridge,
    rotate_password,
    smart_login,
    validate_router_password,
)

console = Console()


def _flag_badge(val: str, *, bad_when_on: bool = True) -> str:
    if val == "1":
        return f"[bold red]{t('enabled')}[/bold red]" if bad_when_on else f"[green]{t('enabled')}[/green]"
    if val == "0":
        return f"[green]{t('disabled')}[/green]" if bad_when_on else f"[yellow]{t('disabled')}[/yellow]"
    return f"[dim]{val or 'n/a'}[/dim]"


def _active_bridge_wan(status: RouterStatus) -> dict[str, str] | None:
    for w in status.wans:
        if w["accessMode"] == "PON" and w["connType"] == "Bridge" and str(w["enable"]) == "1":
            return w
    return None


def _active_pppoe_wan(status: RouterStatus) -> dict[str, str] | None:
    for w in status.wans:
        if w["accessMode"] == "PON" and w["connType"] == "PPPoE" and str(w["enable"]) == "1":
            return w
    return None


def _voip_wan(status: RouterStatus) -> dict[str, str] | None:
    for w in status.wans:
        if w["accessMode"] == "PON" and "VOIP" in str(w.get("serviceType", "")).upper():
            return w
    return None


def _detect_pon_internet_vlan(status: RouterStatus) -> tuple[str, str]:
    """Auto-detect the ISP's GPON Internet VLAN ID and 802.1p priority from live WANs."""
    for conn_type in ("PPPoE", "Bridge"):
        for w in status.wans:
            if w["accessMode"] == "PON" and w["connType"] == conn_type and w.get("vlanID"):
                return str(w["vlanID"]), str(w.get("vlanPr") or "0")
    return "20", "0"


def _remote_is_locked(status: RouterStatus) -> bool:
    return all(
        v == "0"
        for v in (
            status.http_remote_enabled,
            status.https_remote_enabled,
            status.telnet_local_enabled,
            status.telnet_remote_enabled,
            status.ssh_local_enabled,
            status.ssh_remote_enabled,
        )
    )


def render_simple_status(status: RouterStatus) -> None:
    """Render a jargon-free overview for everyday users in the active locale."""
    br = _active_bridge_wan(status)
    ppp_on = _active_pppoe_wan(status)
    voip = _voip_wan(status)
    cwmp_off = status.cwmp_enabled == "0"
    remote_off = _remote_is_locked(status)
    wifi_on = [wf["band"] for wf in status.wifi_bands if str(wf["primaryEnable"]) == "1"]
    labels = status.eth_port_labels or ETH_PORT_LABELS

    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold cyan")
    grid.add_column()

    grid.add_row(
        t("overview_router"),
        f"TP-Link {status.model or 'XGB430v'} ({status.firmware_version or '?'})",
    )

    if br and not ppp_on:
        port_id = br.get("boundTSEthList", "")
        port_desc = labels.get(port_id, port_id or t("all_lan_ports"))
        grid.add_row(
            t("overview_mode"),
            f"[bold green]{t('mode_bridge_active')}[/bold green] ({port_desc})",
        )
    elif br and ppp_on:
        grid.add_row(
            t("overview_mode"),
            f"[bold yellow]{t('mode_bridge_and_pppoe')}[/bold yellow]",
        )
    else:
        grid.add_row(t("overview_mode"), f"[yellow]{t('mode_routed_stock')}[/yellow]")

    grid.add_row(
        t("overview_guard"),
        f"[green]{t('guard_protected')}[/green]"
        if cwmp_off
        else f"[bold red]{t('guard_exposed')}[/bold red]",
    )

    if voip:
        grid.add_row(
            t("overview_landline"),
            f"[green]{t('landline_separate', vlan=voip.get('vlanID', '2'))}[/green]",
        )

    grid.add_row(
        t("overview_remote"),
        f"[green]{t('remote_blocked')}[/green]"
        if remote_off
        else f"[yellow]{t('remote_open')}[/yellow]",
    )

    grid.add_row(
        t("overview_wifi"),
        t("wifi_on", bands=", ".join(wifi_on)) if wifi_on else f"[green]{t('wifi_off')}[/green]",
    )

    if status.lan_ip == "192.168.1.1":
        grid.add_row(t("overview_mgmt_ip"), f"[yellow]{t('mgmt_ip_clash')}[/yellow]")
    else:
        grid.add_row(t("overview_mgmt_ip"), f"[green]{status.lan_ip or t('unknown')}[/green]")

    ready = cwmp_off and bool(br) and not ppp_on
    border = "green" if ready else "cyan"
    title = t("title_overview_ready") if ready else t("title_overview")
    console.print(Panel(grid, title=title, border_style=border))


def render_status(status: RouterStatus, *, show_gpon_sn: bool = False) -> None:
    """Render the full technical status dashboard (CLI `status` and Advanced -> Technical Status)."""
    labels = status.eth_port_labels or ETH_PORT_LABELS
    info = Table.grid(padding=(0, 2))
    info.add_column(style="bold cyan")
    info.add_column()
    info.add_row(t("tech_model"), f"{status.model} ({status.hardware_version})")
    info.add_row(t("tech_firmware"), status.firmware_version or t("unknown"))
    info.add_row(
        t("tech_lan_ip"),
        f"{status.lan_ip} / {status.lan_mask}" if status.lan_ip else t("unknown"),
    )
    gpon_display = (
        status.gpon_sn
        if (show_gpon_sn and status.gpon_sn)
        else (f"[dim]{t('tech_gpon_present')}[/dim]" if status.gpon_sn else "n/a")
    )
    info.add_row("GPON SN", gpon_display)
    info.add_row(
        "TR-069 / CWMP",
        f"{_flag_badge(status.cwmp_enabled)} (ACS URL: {status.acs_url_set})",
    )
    info.add_row(
        t("tech_remote_web"),
        f"HTTP: {_flag_badge(status.http_remote_enabled)} | "
        f"HTTPS: {_flag_badge(status.https_remote_enabled)}",
    )
    info.add_row(
        "Telnet / SSH",
        f"Telnet L/R: {_flag_badge(status.telnet_local_enabled)} / "
        f"{_flag_badge(status.telnet_remote_enabled)} | "
        f"SSH L/R: {_flag_badge(status.ssh_local_enabled)} / "
        f"{_flag_badge(status.ssh_remote_enabled)}",
    )
    console.print(Panel(info, title=t("tech_title"), border_style="cyan"))

    wan_table = Table(title=t("tech_wan_table"), show_lines=False)
    wan_table.add_column(t("col_name"), style="bold", no_wrap=True)
    wan_table.add_column(t("col_mode"), no_wrap=True)
    wan_table.add_column(t("col_type"), no_wrap=True)
    wan_table.add_column(t("col_service"), no_wrap=True)
    wan_table.add_column(t("col_vlan"), no_wrap=True)
    wan_table.add_column(t("col_en"), no_wrap=True)
    wan_table.add_column(t("col_status"), no_wrap=True)
    wan_table.add_column(t("col_bound_port"))
    wan_table.add_column(t("col_nodhcp"), no_wrap=True)
    for w in status.wans:
        if w["accessMode"] == "USB":
            continue
        en_style = "[green]1[/green]" if str(w["enable"]) == "1" else "[dim]0[/dim]"
        st_style = (
            f"[green]{w['connStatusV4']}[/green]"
            if w["connStatusV4"] == "Connected"
            else f"[yellow]{w['connStatusV4']}[/yellow]"
        )
        bound = w["boundTSEthList"]
        if bound in labels:
            bound = f"{bound} ({labels[bound]})"
        wan_table.add_row(
            w["name"],
            w["accessMode"],
            w["connType"],
            w["serviceType"],
            f"{w['vlanID']} (p{w['vlanPr']})" if str(w["vlanEnabled"]) == "1" else "off",
            en_style,
            st_style,
            bound or "-",
            str(w["disableDHCP"]),
        )
    console.print(wan_table)


def render_credentials(
    creds: BackupCredentials,
    *,
    reveal: bool = False,
    status: RouterStatus | None = None,
) -> None:
    """Display extracted credentials plus ONT cloning details (masked by default)."""

    def mask(s: str) -> str:
        if not s:
            return "-"
        return s if reveal else ("*" * min(len(s), 12))

    table = Table(title=t("creds_title"))
    table.add_column(t("creds_col_category"), style="bold cyan")
    table.add_column(t("creds_col_user"))
    table.add_column(t("creds_col_pass"))
    for acc in creds.accounts:
        table.add_row(t("creds_router_account"), acc.username, mask(acc.password))
    for ppp in creds.pppoe:
        table.add_row("DIGI PPPoE", ppp.username, mask(ppp.password))
    for sip in creds.sip:
        table.add_row("DIGI SIP/VoIP", sip.username, mask(sip.password))

    gpon_sn = creds.gpon_sn or (status.gpon_sn if status else "")
    if gpon_sn:
        table.add_row(t("creds_gpon_serial"), t("creds_gpon_sn_key"), mask(gpon_sn))
    if creds.gpon_password:
        table.add_row("GPON PLOAM", t("creds_password_key"), mask(creds.gpon_password))
    elif gpon_sn:
        table.add_row("GPON PLOAM", t("creds_password_key"), t("creds_empty"))
    if status:
        vlan_id, vlan_pr = _detect_pon_internet_vlan(status)
        table.add_row(t("creds_internet_vlan"), t("creds_vlan_key"), f"{vlan_id} / {vlan_pr}")
        if status.olt_mode:
            table.add_row(t("creds_olt_mode"), "oltMode", status.olt_mode)
    console.print(table)


def _generate_strong_password(length: int = 18) -> str:
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*?"
    while True:
        pwd = "".join(secrets.choice(alphabet) for _ in range(length))
        try:
            validate_router_password(pwd, "")
            return pwd
        except ValueError:
            continue


def _confirm_actions(title: str, actions: list[str]) -> bool:
    body = "\n".join(f"• {a}" for a in actions)
    console.print(Panel(body, title=title, border_style="yellow"))
    return bool(questionary.confirm(t("confirm_apply"), default=False).ask())


def _ask_disable_wifi_safely(
    status: RouterStatus,
    *,
    bridged_eth: str,
) -> bool:
    """Prompt for Wi-Fi disable with a self-lockout guardrail when no wired mgmt link is Up."""
    wifi_on = [wf["band"] for wf in status.wifi_bands if str(wf.get("primaryEnable")) == "1"]
    if not wifi_on:
        console.print(f"[green]{t('wifi_already_off')}[/green]")
        return False

    bands_str = ", ".join(wifi_on)
    mgmt_ports = active_mgmt_lan_ports(status, exclude_eth=bridged_eth)
    if mgmt_ports:
        return bool(
            questionary.confirm(
                t("confirm_wifi_off_safe", bands=bands_str, ports=", ".join(mgmt_ports)),
                default=True,
            ).ask()
        )

    console.print(
        f"[yellow]{t('wifi_no_wired_warn')}[/yellow] {t('wifi_no_wired_detail')}"
    )
    want_off = bool(
        questionary.confirm(
            t("confirm_wifi_off_still", bands=bands_str),
            default=False,
        ).ask()
    )
    if want_off:
        return bool(
            questionary.confirm(
                t("confirm_wifi_off_final"),
                default=False,
            ).ask()
        )
    return False


def _show_pppoe_card(creds: BackupCredentials | None, *, heading: str) -> None:
    ppp_user = creds.pppoe[0].username if (creds and creds.pppoe) else None
    ppp_pwd = creds.pppoe[0].password if (creds and creds.pppoe) else None
    console.print(f"\n[bold]{heading}[/bold]")
    reveal_pwd = False
    if ppp_pwd:
        reveal_pwd = bool(
            questionary.confirm(
                t("confirm_show_pppoe_pwd"),
                default=False,
            ).ask()
        )
    tbl = Table(show_header=False, box=None, padding=(0, 2))
    tbl.add_column(style="bold cyan")
    tbl.add_column()
    tbl.add_row(t("pppoe_proto"), t("pppoe_proto_val"))
    tbl.add_row(t("pppoe_user"), ppp_user or t("pppoe_user_fallback"))
    if ppp_pwd:
        tbl.add_row(t("pppoe_pass"), ppp_pwd if reveal_pwd else "*" * min(len(ppp_pwd), 12))
    tbl.add_row(t("pppoe_mtu_ipv6"), "1492  |  DHCPv6-PD (/56)")
    console.print(tbl)


def _run_post_setup_walkthrough(
    client: XGB430vClient,
    *,
    bound_eth: str,
    mgmt_ip: str,
    creds: BackupCredentials | None,
    port_labels: dict[str, str],
    can_query_router: bool = True,
    pppoe_already_shown: bool = False,
) -> None:
    """Short walkthrough: auto-verify physical links via DEV2_ETH_INTF; only ask what can't be sensed."""
    port_desc = port_labels.get(bound_eth, bound_eth or t("any_lan_port"))
    live_status = fetch_status(client) if can_query_router else None

    console.print(f"\n[bold cyan]{t('final_checks_title')}[/bold cyan]\n")

    # 1. WAN cable: verify deterministically via DEV2_ETH_INTF when possible
    if live_status and bound_eth:
        link = eth_port_status(live_status, bound_eth)
        if link and link.lower() == "up":
            console.print(
                f"[green]{t('wan_cable_up')}[/green] {t('wan_cable_is_up', port=port_desc)}"
            )
        else:
            console.print(
                f"[yellow]{t('wan_cable_missing', port=port_desc)}[/yellow] {t('wan_cable_plug_in')}"
            )
            while questionary.confirm(t("confirm_recheck_wan"), default=True).ask():
                live_status = fetch_status(client)
                if (eth_port_status(live_status, bound_eth) or "").lower() == "up":
                    console.print(
                        f"[green]{t('wan_cable_up')}[/green] {t('wan_cable_is_up', port=port_desc)}"
                    )
                    break
                console.print(f"[yellow]{t('wan_cable_still_down', port=port_desc)}[/yellow]")
    else:
        console.print(
            f"[bold]{t('wan_cable_label')}[/bold] {t('wan_cable_arrow', port=port_desc)}"
        )

    # 2. PPPoE credentials (only if not already shown before cutover)
    if not pppoe_already_shown:
        _show_pppoe_card(creds, heading=t("pppoe_heading_after"))

    # 3. Management cable: verify deterministically via DEV2_ETH_INTF
    if live_status and bound_eth:
        mgmt_ports = active_mgmt_lan_ports(live_status, exclude_eth=bound_eth)
        if mgmt_ports:
            console.print(
                f"\n[green]{t('mgmt_link_detected')}[/green] "
                f"{t('mgmt_link_ports_up', ports=', '.join(mgmt_ports), ip=mgmt_ip)}"
            )
        else:
            want_mgmt = bool(
                questionary.confirm(
                    t("confirm_want_mgmt", ip=mgmt_ip),
                    default=False,
                ).ask()
            )
            if want_mgmt:
                prefix = ".".join(mgmt_ip.split(".")[:3]) if mgmt_ip.count(".") == 3 else "192.168.200"
                console.print(f"{t('mgmt_step_1')}\n{t('mgmt_step_2', prefix=prefix)}")
    console.print(f"\n[bold green]{t('all_done')}[/bold green]")


def _save_setup_summary(path: Path, *, port_desc: str, mgmt_ip: str, ppp_user: str) -> None:
    content = (
        "DIGI TP-Link XGB430v Bridge Mode Summary\n"
        "========================================\n"
        f"WAN bridge port : {port_desc}\n"
        f"Downstream WAN  : PPPoE (untagged — no VLAN tag), MTU 1492, IPv6 DHCPv6-PD (/56)\n"
        f"PPPoE username  : {ppp_user or '(see backup)'}\n"
        f"ONT mgmt URL    : http://{mgmt_ip}/ (via LAN1-LAN4 or DIGI Wi-Fi)\n"
        "Recovery        : Hold Reset pinhole 10s to restore factory DIGI defaults.\n"
    )
    path.write_text(content, encoding="utf-8")
    os.chmod(path, 0o600)


def _run_guided_wizard(
    client: XGB430vClient,
    active_password: str,
    cached_creds: BackupCredentials | None,
) -> tuple[str, BackupCredentials | None, bool]:
    """One-pass guided setup: ask only what can't be sensed, show PPPoE before cutover, apply all."""
    status = fetch_status(client)
    vlan_id, vlan_pr = _detect_pon_internet_vlan(status)
    labels = status.eth_port_labels or ETH_PORT_LABELS
    voip = _voip_wan(status)

    note = t("wizard_detected_vlan", vlan=vlan_id)
    if voip:
        note += t("wizard_voip_untouched", vlan=voip.get("vlanID", "2"))
    console.print(Panel(note, title=t("wizard_title"), border_style="cyan"))

    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    do_backup = bool(
        questionary.confirm(
            t("confirm_save_backup", ts=ts),
            default=True,
        ).ask()
    )
    backup_path: Path | None = Path(f"./xgb430v-backup-{ts}.bin") if do_backup else None

    existing_br = _active_bridge_wan(status)
    if existing_br and existing_br.get("boundTSEthList"):
        port_choice = existing_br["boundTSEthList"]
        console.print(
            f"[green]{t('bridge_port_existing')}[/green] "
            f"{labels.get(port_choice, port_choice)}"
        )
    else:
        def _port_label(eth_id: str, base: str) -> str:
            st = eth_port_status(status, eth_id)
            return t("port_link_up", base=base) if (st and st.lower() == "up") else base

        ordered_ids = [status.default_bridge_eth] + [
            k for k in labels if k != status.default_bridge_eth
        ]
        choices = [
            questionary.Choice(_port_label(eth_id, labels[eth_id]), value=eth_id)
            for eth_id in ordered_ids
            if eth_id in labels
        ]
        choices.append(questionary.Choice(t("port_all_lan"), value=""))
        port_choice = questionary.select(
            t("prompt_bridge_port"),
            choices=choices,
        ).ask()
        if port_choice is None:
            return active_password, cached_creds, False

    disable_wifi = _ask_disable_wifi_safely(status, bridged_eth=port_choice)

    do_rotate = False
    new_admin_pwd = ""
    if client.username == "admin" and status.admin_default_pwd != "0":
        do_rotate = bool(
            questionary.confirm(
                t("confirm_replace_admin"),
                default=True,
            ).ask()
        )
        if do_rotate:
            new_admin_pwd = _generate_strong_password(18)
            console.print(
                Panel(
                    f"{t('label_username')} [bold]admin[/bold]\n"
                    f"{t('label_new_password')} [bold yellow]{new_admin_pwd}[/bold yellow]",
                    title=t("panel_save_pwd_now"),
                    border_style="yellow",
                )
            )
            saved = bool(
                questionary.confirm(
                    t("confirm_saved_admin"), default=False
                ).ask()
            )
            if not saved:
                console.print(f"[yellow]{t('skip_admin_rotate')}[/yellow]")
                do_rotate = False
                new_admin_pwd = ""
    elif client.username == "admin" and status.admin_default_pwd == "0":
        console.print(f"[green]{t('admin_already_rotated')}[/green]")

    default_move_ip = status.lan_ip == "192.168.1.1"
    do_lan_ip = False
    target_lan_ip = status.lan_ip or "192.168.200.1"
    if default_move_ip:
        do_lan_ip = bool(
            questionary.confirm(
                t("confirm_move_lan_ip"),
                default=True,
            ).ask()
        )
        if do_lan_ip:
            target_lan_ip = "192.168.200.1"

    # Build full dry-run plan preview
    svc_type = "Others" if port_choice else "Internet"
    plan: list[str] = []
    if backup_path:
        plan.append(t("plan_save_backup", path=backup_path))
    plan.extend(
        enable_bridge(
            client,
            vlan_id=vlan_id,
            vlan_pr=vlan_pr,
            bound_eth=port_choice,
            service_type=svc_type,
            disable_cwmp=True,
            dry_run=True,
        )
    )
    plan.extend(
        harden_router(
            client,
            disable_remote_http=True,
            disable_telnet=True,
            disable_ssh=True,
            disable_wifi=disable_wifi,
            dry_run=True,
        )
    )
    if do_rotate:
        plan.append(t("plan_rotate_admin"))
    if do_lan_ip and target_lan_ip != status.lan_ip:
        plan.extend(change_lan_ip(client, new_ip=target_lan_ip, dry_run=True))

    if not _confirm_actions(t("plan_bridge_title"), plan):
        console.print(f"[yellow]{t('cancelled_no_changes')}[/yellow]")
        return active_password, cached_creds, False

    # Step 1: Backup FIRST (while internet & connection are still untouched)
    if backup_path or cached_creds is None:
        with console.status(t("status_saving_backup")):
            _, _, cached_creds = download_and_decrypt_backup(client, save_path=backup_path)
        if backup_path:
            console.print(f"[green]{t('backup_saved', path=backup_path)}[/green]")

    # Show PPPoE details BEFORE cutting DIGI's PPPoE so the user has them ready
    pppoe_shown = False
    if _active_pppoe_wan(status) and cached_creds and cached_creds.pppoe:
        _show_pppoe_card(cached_creds, heading=t("pppoe_heading_before"))
        if not questionary.confirm(t("confirm_switch_now"), default=True).ask():
            console.print(f"[yellow]{t('stopped_before_wan')}[/yellow]")
            return active_password, cached_creds, False
        pppoe_shown = True

    with console.status(t("status_enabling_bridge")):
        enable_bridge(
            client,
            vlan_id=vlan_id,
            vlan_pr=vlan_pr,
            bound_eth=port_choice,
            service_type=svc_type,
            disable_cwmp=True,
            dry_run=False,
        )
    console.print(f"[green]{t('done_bridge_active')}[/green]")

    with console.status(t("status_applying_hardening")):
        harden_router(
            client,
            disable_remote_http=True,
            disable_telnet=True,
            disable_ssh=True,
            disable_wifi=disable_wifi,
            dry_run=False,
        )
    console.print(f"[green]{t('done_remote_disabled')}[/green]")

    if do_rotate and new_admin_pwd:
        with console.status(t("status_rotating_admin")):
            rotate_password(
                client,
                username="admin",
                old_password=active_password,
                new_password=new_admin_pwd,
            )
            client.login("admin", new_admin_pwd)
            active_password = new_admin_pwd
        console.print(f"[green]{t('done_admin_rotated')}[/green]")

    lan_changed = False
    if do_lan_ip and target_lan_ip != status.lan_ip:
        summary_path = Path(f"./xgb430v-setup-summary-{ts}.txt")
        ppp_u = cached_creds.pppoe[0].username if (cached_creds and cached_creds.pppoe) else ""
        _save_setup_summary(
            summary_path,
            port_desc=labels.get(port_choice, port_choice or t("all_lan_ports")),
            mgmt_ip=target_lan_ip,
            ppp_user=ppp_u,
        )
        console.print(f"[green]{t('summary_saved', path=summary_path)}[/green]")
        with console.status(t("status_moving_lan_ip", ip=target_lan_ip)):
            change_lan_ip(client, new_ip=target_lan_ip, dry_run=False)
        lan_changed = True
        console.print(f"[green]{t('done_lan_ip_moved', ip=target_lan_ip)}[/green]")

    if not lan_changed:
        render_simple_status(fetch_status(client))

    _run_post_setup_walkthrough(
        client,
        bound_eth=port_choice,
        mgmt_ip=target_lan_ip,
        creds=cached_creds,
        port_labels=labels,
        can_query_router=not lan_changed,
        pppoe_already_shown=pppoe_shown,
    )
    return active_password, cached_creds, lan_changed


def _run_security_hardening(
    client: XGB430vClient,
    active_password: str,
) -> str:
    """Unified Security & Hardening flow: remote/CLI lock, optional Wi-Fi off, optional admin rotate."""
    status = fetch_status(client)
    remote_open = not _remote_is_locked(status)
    bridged = _active_bridge_wan(status)
    bridged_eth = (
        bridged.get("boundTSEthList", status.default_bridge_eth)
        if bridged
        else status.default_bridge_eth
    )

    if not remote_open:
        console.print(f"[green]{t('remote_already_disabled')}[/green]")

    disable_wifi = _ask_disable_wifi_safely(status, bridged_eth=bridged_eth)

    do_rotate = False
    new_pwd = ""
    if client.username == "admin":
        default_rotate = status.admin_default_pwd != "0"
        prompt = (
            t("confirm_replace_default_admin")
            if default_rotate
            else t("confirm_rotate_admin")
        )
        do_rotate = bool(questionary.confirm(prompt, default=default_rotate).ask())
        if do_rotate:
            mode = questionary.select(
                t("prompt_new_admin_mode"),
                choices=[
                    questionary.Choice(t("choice_gen_pwd"), value="gen"),
                    questionary.Choice(t("choice_manual_pwd"), value="manual"),
                ],
            ).ask()
            if mode == "gen":
                new_pwd = _generate_strong_password(18)
                console.print(
                    Panel(
                        f"{t('label_username')} [bold]admin[/bold]\n"
                        f"{t('label_new_password')} [bold yellow]{new_pwd}[/bold yellow]",
                        title=t("panel_save_before_continue"),
                        border_style="yellow",
                    )
                )
            elif mode == "manual":
                new_pwd = questionary.password(t("prompt_enter_new_admin")).ask() or ""
                confirm_pwd = questionary.password(t("prompt_confirm_new_admin")).ask() or ""
                if new_pwd != confirm_pwd:
                    console.print(f"[red]{t('pwds_mismatch')}[/red]")
                    do_rotate = False
                    new_pwd = ""
            else:
                do_rotate = False

            if do_rotate and new_pwd:
                validate_router_password(new_pwd, active_password)
                saved = bool(
                    questionary.confirm(
                        t("confirm_saved_admin"), default=False
                    ).ask()
                )
                if not saved:
                    console.print(f"[yellow]{t('skip_admin_rotate')}[/yellow]")
                    do_rotate = False
                    new_pwd = ""

    plan: list[str] = []
    if remote_open or disable_wifi:
        plan.extend(
            harden_router(
                client,
                disable_remote_http=remote_open,
                disable_telnet=remote_open,
                disable_ssh=remote_open,
                disable_wifi=disable_wifi,
                dry_run=True,
            )
        )
    if do_rotate:
        plan.append(t("plan_rotate_admin_auth"))

    if not plan:
        console.print(f"[green]{t('nothing_to_harden')}[/green]")
        return active_password

    if not _confirm_actions(t("plan_hardening_title"), plan):
        console.print(f"[yellow]{t('cancelled_no_changes')}[/yellow]")
        return active_password

    if remote_open or disable_wifi:
        with console.status(t("status_applying_hardening")):
            harden_router(
                client,
                disable_remote_http=remote_open,
                disable_telnet=remote_open,
                disable_ssh=remote_open,
                disable_wifi=disable_wifi,
                dry_run=False,
            )
    if do_rotate and new_pwd:
        with console.status(t("status_rotating_admin")):
            rotate_password(
                client,
                username="admin",
                old_password=active_password,
                new_password=new_pwd,
            )
            client.login("admin", new_pwd)
            active_password = new_pwd

    console.print(f"[bold green]{t('done_hardening_applied')}[/bold green]")
    render_simple_status(fetch_status(client))
    return active_password


def run_tui(default_host: str | None = None) -> int:
    """Launch the interactive Rich + questionary TUI."""
    console.print(
        Panel.fit(
            f"[bold cyan]xgb430v-bridge-tui[/bold cyan] v{__version__}\n"
            f"{t('banner_subtitle')}\n"
            f"[dim]{t('banner_note')}[/dim]",
            border_style="cyan",
        )
    )

    host = default_host
    if not host:
        with console.status(t("discover_searching")):
            detected = discover_router_ip()
        if detected:
            console.print(f"[green]{t('discover_found', host=detected)}[/green]")
            host = detected
        else:
            host = questionary.text(t("prompt_router_ip"), default="192.168.1.1").ask()
            if not host:
                return 0

    password = questionary.password(t("prompt_router_pwd")).ask()
    if password is None:
        return 0

    cached_creds: BackupCredentials | None = None
    active_password = password

    with XGB430vClient(host) as client:
        try:
            with console.status(t("connecting", host=host)):
                active_password, cached_creds = smart_login(client, password)
        except (AuthError, BackupError, RouterError, httpx.HTTPError, OSError) as exc:
            console.print(f"[bold red]{t('login_failed')}[/bold red] {exc}")
            return 1

        console.print(
            f"[bold green]{t('connected_as', url=client.base_url, user=client.username)}[/bold green]"
        )

        render_simple_status(fetch_status(client))

        while True:
            action = questionary.select(
                t("menu_prompt"),
                choices=[
                    questionary.Choice(t("menu_wizard"), value="wizard"),
                    questionary.Choice(t("menu_harden"), value="harden"),
                    questionary.Choice(t("menu_backup"), value="backup"),
                    questionary.Choice(t("menu_revert"), value="revert"),
                    questionary.Choice(t("menu_advanced"), value="advanced"),
                    questionary.Choice(t("menu_exit"), value="exit"),
                ],
            ).ask()

            if not action or action == "exit":
                console.print(f"[cyan]{t('logging_out')}[/cyan]")
                break

            if action == "advanced":
                cur_lang = LANG_LABELS.get(get_language(), get_language())
                action = questionary.select(
                    t("adv_prompt"),
                    choices=[
                        questionary.Choice(t("adv_tech"), value="tech"),
                        questionary.Choice(t("adv_lan_ip"), value="lan_ip"),
                        questionary.Choice(t("adv_refresh"), value="status"),
                        questionary.Choice(t("adv_lang", lang=cur_lang), value="lang"),
                        questionary.Choice(t("adv_back"), value="back"),
                    ],
                ).ask()
                if not action or action == "back":
                    continue

            try:
                if action == "wizard":
                    active_password, cached_creds, lan_changed = _run_guided_wizard(
                        client, active_password, cached_creds
                    )
                    if lan_changed:
                        break

                elif action == "status":
                    render_simple_status(fetch_status(client))

                elif action == "tech":
                    render_status(fetch_status(client))

                elif action == "lang":
                    chosen = questionary.select(
                        t("prompt_language"),
                        choices=[
                            questionary.Choice("English", value="en"),
                            questionary.Choice("Català", value="ca"),
                            questionary.Choice("Español", value="es"),
                        ],
                    ).ask()
                    if chosen:
                        set_language(chosen)
                        console.print(
                            f"[green]{t('lang_updated', lang=LANG_LABELS[chosen])}[/green]"
                        )
                        render_simple_status(fetch_status(client))

                elif action == "backup":
                    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
                    save_file = questionary.confirm(
                        t("confirm_save_raw_backup"), default=True
                    ).ask()
                    save_path: Path | None = None
                    if save_file:
                        path_str = questionary.text(
                            t("prompt_backup_path"),
                            default=f"./xgb430v-backup-{ts}.bin",
                        ).ask()
                        if path_str:
                            save_path = Path(path_str).expanduser()

                    with console.status(t("status_downloading_backup")):
                        _, _, creds = download_and_decrypt_backup(client, save_path=save_path)
                        cached_creds = creds
                        st = fetch_status(client)
                    if save_path:
                        console.print(
                            f"[green]{t('saved_encrypted_backup', path=save_path)}[/green]"
                        )
                    reveal = bool(
                        questionary.confirm(
                            t("confirm_reveal_creds"), default=False
                        ).ask()
                    )
                    render_credentials(creds, reveal=reveal, status=st)

                elif action == "harden":
                    active_password = _run_security_hardening(client, active_password)

                elif action == "lan_ip":
                    new_ip = questionary.text(t("prompt_new_lan_ip"), default="192.168.200.1").ask()
                    if not new_ip:
                        continue
                    preview = change_lan_ip(client, new_ip=new_ip, dry_run=True)
                    console.print(f"[yellow]{t('note_lan_ip_drop', ip=new_ip)}[/yellow]")
                    if _confirm_actions(t("plan_lan_ip_title"), preview):
                        change_lan_ip(client, new_ip=new_ip, dry_run=False)
                        console.print(
                            f"[bold green]{t('lan_ip_submitted', ip=new_ip)}[/bold green]"
                        )
                        break

                elif action == "revert":
                    st = fetch_status(client)
                    vlan_id, _ = _detect_pon_internet_vlan(st)
                    preview = revert_bridge(client, vlan_id=vlan_id, dry_run=True)
                    if _confirm_actions(t("plan_revert_title"), preview):
                        with console.status(t("status_reverting")):
                            revert_bridge(client, vlan_id=vlan_id, dry_run=False)
                        console.print(f"[bold green]{t('done_reverted')}[/bold green]")
                        render_simple_status(fetch_status(client))

            except (BackupError, RouterError, ValueError) as exc:
                console.print(f"[bold red]{t('op_failed')}[/bold red] {exc}")

    return 0
