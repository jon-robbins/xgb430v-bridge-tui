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
        return "[bold red]ENABLED[/bold red]" if bad_when_on else "[green]ENABLED[/green]"
    if val == "0":
        return "[green]disabled[/green]" if bad_when_on else "[yellow]disabled[/yellow]"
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
    """Render a jargon-free, plain-English overview for everyday users."""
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

    grid.add_row("Router", f"TP-Link {status.model or 'XGB430v'} ({status.firmware_version or '?'})")

    if br and not ppp_on:
        port_id = br.get("boundTSEthList", "")
        port_desc = labels.get(port_id, port_id or "all LAN ports")
        grid.add_row("Mode", f"[bold green]✓ Bridge Mode active[/bold green] ({port_desc})")
    elif br and ppp_on:
        grid.add_row(
            "Mode",
            "[bold yellow]! Bridge exists, but DIGI PPPoE is still on[/bold yellow]",
        )
    else:
        grid.add_row("Mode", "[yellow]Routed Mode (stock DIGI)[/yellow]")

    grid.add_row(
        "Auto-Reset Guard",
        "[green]✓ Protected (DIGI TR-069 off)[/green]"
        if cwmp_off
        else "[bold red]✗ Exposed (DIGI TR-069 on — can revert bridge)[/bold red]",
    )

    if voip:
        grid.add_row(
            "DIGI Landline",
            f"[green]✓ Separate VLAN {voip.get('vlanID', '2')} (untouched by bridge)[/green]",
        )

    grid.add_row(
        "Remote Access",
        "[green]✓ Blocked (remote web, Telnet & SSH off)[/green]"
        if remote_off
        else "[yellow]! Remote web or Telnet/SSH open[/yellow]",
    )

    grid.add_row(
        "DIGI Wi-Fi",
        f"On ({', '.join(wifi_on)})" if wifi_on else "[green]✓ Off[/green]",
    )

    if status.lan_ip == "192.168.1.1":
        grid.add_row(
            "Management IP",
            "[yellow]192.168.1.1 (may clash with your own router)[/yellow]",
        )
    else:
        grid.add_row("Management IP", f"[green]{status.lan_ip or 'unknown'}[/green]")

    ready = cwmp_off and bool(br) and not ppp_on
    border = "green" if ready else "cyan"
    title = "Router Overview — Bridge Ready" if ready else "Router Overview"
    console.print(Panel(grid, title=title, border_style=border))


def render_status(status: RouterStatus, *, show_gpon_sn: bool = False) -> None:
    """Render the full technical status dashboard (CLI `status` and Advanced -> Technical Status)."""
    labels = status.eth_port_labels or ETH_PORT_LABELS
    info = Table.grid(padding=(0, 2))
    info.add_column(style="bold cyan")
    info.add_column()
    info.add_row("Model", f"{status.model} ({status.hardware_version})")
    info.add_row("Firmware", status.firmware_version or "unknown")
    info.add_row("LAN IP", f"{status.lan_ip} / {status.lan_mask}" if status.lan_ip else "unknown")
    gpon_display = (
        status.gpon_sn
        if (show_gpon_sn and status.gpon_sn)
        else ("[dim](present — use Backup & Credentials to view)[/dim]" if status.gpon_sn else "n/a")
    )
    info.add_row("GPON SN", gpon_display)
    info.add_row(
        "TR-069 / CWMP",
        f"{_flag_badge(status.cwmp_enabled)} (ACS URL set: {status.acs_url_set})",
    )
    info.add_row(
        "Remote Web",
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
    console.print(Panel(info, title="Technical Router Status", border_style="cyan"))

    wan_table = Table(title="WAN Interfaces (DEV2_ADT_WAN)", show_lines=False)
    wan_table.add_column("Name", style="bold", no_wrap=True)
    wan_table.add_column("Mode", no_wrap=True)
    wan_table.add_column("Type", no_wrap=True)
    wan_table.add_column("Service", no_wrap=True)
    wan_table.add_column("VLAN", no_wrap=True)
    wan_table.add_column("En", no_wrap=True)
    wan_table.add_column("Status", no_wrap=True)
    wan_table.add_column("Bound Port")
    wan_table.add_column("NoDHCP", no_wrap=True)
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

    table = Table(title="Extracted Router & ONT Credentials (in memory)")
    table.add_column("Category", style="bold cyan")
    table.add_column("Username / Key")
    table.add_column("Password / Value")
    for acc in creds.accounts:
        table.add_row("Router Account", acc.username, mask(acc.password))
    for ppp in creds.pppoe:
        table.add_row("DIGI PPPoE", ppp.username, mask(ppp.password))
    for sip in creds.sip:
        table.add_row("DIGI SIP/VoIP", sip.username, mask(sip.password))

    gpon_sn = creds.gpon_sn or (status.gpon_sn if status else "")
    if gpon_sn:
        table.add_row("GPON Serial", "SN (for own ONT)", mask(gpon_sn))
    if creds.gpon_password:
        table.add_row("GPON PLOAM", "Password", mask(creds.gpon_password))
    elif gpon_sn:
        table.add_row("GPON PLOAM", "Password", "(empty)")
    if status:
        vlan_id, vlan_pr = _detect_pon_internet_vlan(status)
        table.add_row("Internet VLAN", "802.1Q / Priority", f"{vlan_id} / {vlan_pr}")
        if status.olt_mode:
            table.add_row("GPON OLT Mode", "oltMode", status.olt_mode)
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
    return bool(questionary.confirm("Apply these changes to the router?", default=False).ask())


def _ask_disable_wifi_safely(
    status: RouterStatus,
    *,
    bridged_eth: str,
) -> bool:
    """Prompt for Wi-Fi disable with a self-lockout guardrail when no wired mgmt link is Up."""
    wifi_on = [wf["band"] for wf in status.wifi_bands if str(wf.get("primaryEnable")) == "1"]
    if not wifi_on:
        console.print("[green]✓ DIGI Wi-Fi radios already off.[/green]")
        return False

    mgmt_ports = active_mgmt_lan_ports(status, exclude_eth=bridged_eth)
    if mgmt_ports:
        return bool(
            questionary.confirm(
                f"Turn off DIGI Wi-Fi ({', '.join(wifi_on)})? "
                f"(Wired management detected on {', '.join(mgmt_ports)} — safe to disable)",
                default=True,
            ).ask()
        )

    console.print(
        "[yellow]⚠ No wired management cable detected on LAN1-LAN4.[/yellow] "
        "Turning off DIGI Wi-Fi now will disconnect you until you plug into LAN1-LAN4."
    )
    want_off = bool(
        questionary.confirm(
            f"Still turn off DIGI Wi-Fi ({', '.join(wifi_on)})?",
            default=False,
        ).ask()
    )
    if want_off:
        return bool(
            questionary.confirm(
                "Confirm: disconnect DIGI Wi-Fi even though no wired LAN1-LAN4 cable is Up?",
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
                "Show DIGI PPPoE password now so you can copy it into your own router?",
                default=False,
            ).ask()
        )
    tbl = Table(show_header=False, box=None, padding=(0, 2))
    tbl.add_column(style="bold cyan")
    tbl.add_column()
    tbl.add_row("Protocol", "PPPoE (untagged — do NOT set a VLAN tag on your router)")
    tbl.add_row("Username", ppp_user or "(run Backup & Credentials to view)")
    if ppp_pwd:
        tbl.add_row("Password", ppp_pwd if reveal_pwd else "*" * min(len(ppp_pwd), 12))
    tbl.add_row("MTU / IPv6", "1492  |  DHCPv6-PD (/56)")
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
    port_desc = port_labels.get(bound_eth, bound_eth or "any LAN port")
    live_status = fetch_status(client) if can_query_router else None

    console.print("\n[bold cyan]Final checks for your own router[/bold cyan]\n")

    # 1. WAN cable: verify deterministically via DEV2_ETH_INTF when possible
    if live_status and bound_eth:
        link = eth_port_status(live_status, bound_eth)
        if link and link.lower() == "up":
            console.print(f"[green]✓ WAN cable detected:[/green] DIGI {port_desc} is Up.")
        else:
            console.print(
                f"[yellow]! No link on DIGI {port_desc}.[/yellow] "
                "Plug it into your router's WAN port."
            )
            while questionary.confirm("Re-check WAN cable now?", default=True).ask():
                live_status = fetch_status(client)
                if (eth_port_status(live_status, bound_eth) or "").lower() == "up":
                    console.print(f"[green]✓ WAN cable detected:[/green] DIGI {port_desc} is Up.")
                    break
                console.print(f"[yellow]Still no link on DIGI {port_desc}.[/yellow]")
    else:
        console.print(
            f"[bold]WAN cable:[/bold] DIGI [cyan]{port_desc}[/cyan] -> your router's WAN port."
        )

    # 2. PPPoE credentials (only if not already shown before cutover)
    if not pppoe_already_shown:
        _show_pppoe_card(creds, heading="PPPoE settings for your router")

    # 3. Management cable: verify deterministically via DEV2_ETH_INTF
    if live_status and bound_eth:
        mgmt_ports = active_mgmt_lan_ports(live_status, exclude_eth=bound_eth)
        if mgmt_ports:
            console.print(
                f"\n[green]✓ Management link detected:[/green] DIGI {', '.join(mgmt_ports)} Up "
                f"-> [cyan]http://{mgmt_ip}/[/cyan]"
            )
        else:
            want_mgmt = bool(
                questionary.confirm(
                    f"\nWant wired access to http://{mgmt_ip}/ from your own Wi-Fi?",
                    default=False,
                ).ask()
            )
            if want_mgmt:
                prefix = ".".join(mgmt_ip.split(".")[:3]) if mgmt_ip.count(".") == 3 else "192.168.200"
                console.print(
                    f"  1. Patch cable: DIGI [cyan]LAN1-LAN4[/cyan] -> spare port on your router.\n"
                    f"  2. Set that port to static [cyan]{prefix}.2/24[/cyan] (NAT on, no gateway)."
                )
    console.print("\n[bold green]✓ All done![/bold green]")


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

    note = f"Auto-detected fibre Internet VLAN {vlan_id}."
    if voip:
        note += f" DIGI landline VoIP (VLAN {voip.get('vlanID', '2')}) will NOT be touched."
    console.print(Panel(note, title="Guided Bridge Setup", border_style="cyan"))

    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    do_backup = bool(
        questionary.confirm(
            f"Save a private backup of current settings (./xgb430v-backup-{ts}.bin)?",
            default=True,
        ).ask()
    )
    backup_path: Path | None = Path(f"./xgb430v-backup-{ts}.bin") if do_backup else None

    existing_br = _active_bridge_wan(status)
    if existing_br and existing_br.get("boundTSEthList"):
        port_choice = existing_br["boundTSEthList"]
        console.print(
            f"[green]✓ Bridge port already configured:[/green] "
            f"{labels.get(port_choice, port_choice)}"
        )
    else:
        def _port_label(eth_id: str, base: str) -> str:
            st = eth_port_status(status, eth_id)
            return f"{base} [link Up]" if (st and st.lower() == "up") else base

        ordered_ids = [status.default_bridge_eth] + [
            k for k in labels if k != status.default_bridge_eth
        ]
        choices = [
            questionary.Choice(_port_label(eth_id, labels[eth_id]), value=eth_id)
            for eth_id in ordered_ids
            if eth_id in labels
        ]
        choices.append(questionary.Choice("All LAN ports (full-LAN bridge)", value=""))
        port_choice = questionary.select(
            "Which port connects to your own router's WAN?",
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
                "Replace the default DIGI `admin` password with one only you know?",
                default=True,
            ).ask()
        )
        if do_rotate:
            new_admin_pwd = _generate_strong_password(18)
            console.print(
                Panel(
                    f"Username: [bold]admin[/bold]\n"
                    f"New Password: [bold yellow]{new_admin_pwd}[/bold yellow]",
                    title="Save this password in your password manager NOW",
                    border_style="yellow",
                )
            )
            saved = bool(
                questionary.confirm(
                    "Confirm you have saved this new `admin` password:", default=False
                ).ask()
            )
            if not saved:
                console.print(
                    "[yellow]Skipping `admin` password rotation (not confirmed saved).[/yellow]"
                )
                do_rotate = False
                new_admin_pwd = ""
    elif client.username == "admin" and status.admin_default_pwd == "0":
        console.print("[green]✓ `admin` password already rotated from default.[/green]")

    default_move_ip = status.lan_ip == "192.168.1.1"
    do_lan_ip = False
    target_lan_ip = status.lan_ip or "192.168.200.1"
    if default_move_ip:
        do_lan_ip = bool(
            questionary.confirm(
                "Move DIGI management IP from 192.168.1.1 to 192.168.200.1 "
                "(avoids clash with your own router on 192.168.1.1)?",
                default=True,
            ).ask()
        )
        if do_lan_ip:
            target_lan_ip = "192.168.200.1"

    # Build full dry-run plan preview
    svc_type = "Others" if port_choice else "Internet"
    plan: list[str] = []
    if backup_path:
        plan.append(f"Save private encrypted backup (0600) -> {backup_path}")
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
        plan.append("Rotate `admin` password and re-verify login")
    if do_lan_ip and target_lan_ip != status.lan_ip:
        plan.extend(change_lan_ip(client, new_ip=target_lan_ip, dry_run=True))

    if not _confirm_actions("Bridge Setup Plan", plan):
        console.print("[yellow]Cancelled — no changes made.[/yellow]")
        return active_password, cached_creds, False

    # Step 1: Backup FIRST (while internet & connection are still untouched)
    if backup_path or cached_creds is None:
        with console.status("Saving backup & reading PPPoE credentials..."):
            _, _, cached_creds = download_and_decrypt_backup(client, save_path=backup_path)
        if backup_path:
            console.print(f"[green]✓ Backup saved (0600): {backup_path}[/green]")

    # Show PPPoE details BEFORE cutting DIGI's PPPoE so the user has them ready
    pppoe_shown = False
    if _active_pppoe_wan(status) and cached_creds and cached_creds.pppoe:
        _show_pppoe_card(
            cached_creds,
            heading="Copy your DIGI PPPoE settings BEFORE switching to Bridge Mode",
        )
        if not questionary.confirm("Ready to switch the DIGI router to Bridge Mode now?", default=True).ask():
            console.print("[yellow]Stopped before switching WAN — your backup is saved.[/yellow]")
            return active_password, cached_creds, False
        pppoe_shown = True

    with console.status("Disabling TR-069 and enabling GPON Bridge Mode..."):
        enable_bridge(
            client,
            vlan_id=vlan_id,
            vlan_pr=vlan_pr,
            bound_eth=port_choice,
            service_type=svc_type,
            disable_cwmp=True,
            dry_run=False,
        )
    console.print("[green]✓ TR-069 disabled & GPON Bridge Mode active[/green]")

    with console.status("Applying security hardening..."):
        harden_router(
            client,
            disable_remote_http=True,
            disable_telnet=True,
            disable_ssh=True,
            disable_wifi=disable_wifi,
            dry_run=False,
        )
    console.print("[green]✓ Remote access & CLI disabled[/green]")

    if do_rotate and new_admin_pwd:
        with console.status("Rotating `admin` password and verifying login..."):
            rotate_password(
                client,
                username="admin",
                old_password=active_password,
                new_password=new_admin_pwd,
            )
            client.login("admin", new_admin_pwd)
            active_password = new_admin_pwd
        console.print("[green]✓ `admin` password rotated and verified[/green]")

    lan_changed = False
    if do_lan_ip and target_lan_ip != status.lan_ip:
        summary_path = Path(f"./xgb430v-setup-summary-{ts}.txt")
        ppp_u = cached_creds.pppoe[0].username if (cached_creds and cached_creds.pppoe) else ""
        _save_setup_summary(
            summary_path,
            port_desc=labels.get(port_choice, port_choice or "all LAN ports"),
            mgmt_ip=target_lan_ip,
            ppp_user=ppp_u,
        )
        console.print(f"[green]✓ Saved setup summary (no passwords) -> {summary_path}[/green]")
        with console.status(f"Moving DIGI LAN IP to {target_lan_ip}..."):
            change_lan_ip(client, new_ip=target_lan_ip, dry_run=False)
        lan_changed = True
        console.print(f"[green]✓ LAN IP moved -> http://{target_lan_ip}/[/green]")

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
        console.print("[green]✓ Remote HTTP/HTTPS, Telnet & SSH already disabled.[/green]")

    disable_wifi = _ask_disable_wifi_safely(status, bridged_eth=bridged_eth)

    do_rotate = False
    new_pwd = ""
    if client.username == "admin":
        default_rotate = status.admin_default_pwd != "0"
        prompt = (
            "Replace default DIGI `admin` password?"
            if default_rotate
            else "Rotate `admin` password?"
        )
        do_rotate = bool(questionary.confirm(prompt, default=default_rotate).ask())
        if do_rotate:
            mode = questionary.select(
                "New `admin` password:",
                choices=[
                    questionary.Choice("Generate strong 18-char password", value="gen"),
                    questionary.Choice("Enter my own password", value="manual"),
                ],
            ).ask()
            if mode == "gen":
                new_pwd = _generate_strong_password(18)
                console.print(
                    Panel(
                        f"Username: [bold]admin[/bold]\n"
                        f"New Password: [bold yellow]{new_pwd}[/bold yellow]",
                        title="Save this password NOW before continuing",
                        border_style="yellow",
                    )
                )
            elif mode == "manual":
                new_pwd = questionary.password("Enter new `admin` password:").ask() or ""
                confirm_pwd = questionary.password("Confirm new `admin` password:").ask() or ""
                if new_pwd != confirm_pwd:
                    console.print("[red]Passwords did not match — skipping rotation.[/red]")
                    do_rotate = False
                    new_pwd = ""
            else:
                do_rotate = False

            if do_rotate and new_pwd:
                validate_router_password(new_pwd, active_password)
                saved = bool(
                    questionary.confirm(
                        "Confirm you have saved this new `admin` password:", default=False
                    ).ask()
                )
                if not saved:
                    console.print(
                        "[yellow]Skipping password rotation (not confirmed saved).[/yellow]"
                    )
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
        plan.append("Rotate `admin` password via /cgi/auth and verify new login")

    if not plan:
        console.print("[green]Nothing left to harden.[/green]")
        return active_password

    if not _confirm_actions("Security & Hardening Plan", plan):
        console.print("[yellow]Cancelled — no changes made.[/yellow]")
        return active_password

    if remote_open or disable_wifi:
        with console.status("Applying hardening settings..."):
            harden_router(
                client,
                disable_remote_http=remote_open,
                disable_telnet=remote_open,
                disable_ssh=remote_open,
                disable_wifi=disable_wifi,
                dry_run=False,
            )
    if do_rotate and new_pwd:
        with console.status("Rotating `admin` password and verifying login..."):
            rotate_password(
                client,
                username="admin",
                old_password=active_password,
                new_password=new_pwd,
            )
            client.login("admin", new_pwd)
            active_password = new_pwd

    console.print("[bold green]✓ Security hardening applied.[/bold green]")
    render_simple_status(fetch_status(client))
    return active_password


def run_tui(default_host: str | None = None) -> int:
    """Launch the interactive Rich + questionary TUI."""
    console.print(
        Panel.fit(
            f"[bold cyan]xgb430v-bridge-tui[/bold cyan] v{__version__}\n"
            "GPON Bridge Mode & hardening for DIGI Spain TP-Link XGB430v / XGB430v Pro\n"
            "[dim]No browser extension or hardware modification required.[/dim]",
            border_style="cyan",
        )
    )

    host = default_host
    if not host:
        with console.status("Looking for DIGI router on 192.168.1.1 / 192.168.200.1..."):
            detected = discover_router_ip()
        if detected:
            console.print(f"[green]✓ Found TP-Link GDPR router at {detected}[/green]")
            host = detected
        else:
            host = questionary.text("Router IP address:", default="192.168.1.1").ask()
            if not host:
                return 0

    password = questionary.password(
        "Router password (from the sticker on the router, or your admin password):"
    ).ask()
    if password is None:
        return 0

    cached_creds: BackupCredentials | None = None
    active_password = password

    with XGB430vClient(host) as client:
        try:
            with console.status(f"Connecting to {host}..."):
                active_password, cached_creds = smart_login(client, password)
        except (AuthError, BackupError, RouterError, httpx.HTTPError, OSError) as exc:
            console.print(f"[bold red]Connection / login failed:[/bold red] {exc}")
            return 1

        console.print(
            f"[bold green]✓ Connected to {client.base_url} as `{client.username}`[/bold green]"
        )

        render_simple_status(fetch_status(client))

        while True:
            action = questionary.select(
                "\nWhat would you like to do?",
                choices=[
                    questionary.Choice("Set up Bridge Mode (Guided)", value="wizard"),
                    questionary.Choice("Security & Hardening", value="harden"),
                    questionary.Choice("Backup & Credentials", value="backup"),
                    questionary.Choice("Revert to Routed Mode", value="revert"),
                    questionary.Choice("Advanced Tools  ›", value="advanced"),
                    questionary.Choice("Exit", value="exit"),
                ],
            ).ask()

            if not action or action == "exit":
                console.print("[cyan]Logging out cleanly...[/cyan]")
                break

            if action == "advanced":
                action = questionary.select(
                    "Advanced Tools:",
                    choices=[
                        questionary.Choice("Technical Status (WAN / TR-181 table)", value="tech"),
                        questionary.Choice("Change LAN IP", value="lan_ip"),
                        questionary.Choice("Refresh overview", value="status"),
                        questionary.Choice("‹ Back", value="back"),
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

                elif action == "backup":
                    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
                    save_file = questionary.confirm(
                        "Save raw encrypted `_backupcfg.bin` to disk?", default=True
                    ).ask()
                    save_path: Path | None = None
                    if save_file:
                        path_str = questionary.text(
                            "Backup output path:",
                            default=f"./xgb430v-backup-{ts}.bin",
                        ).ask()
                        if path_str:
                            save_path = Path(path_str).expanduser()

                    with console.status("Downloading and decrypting backup..."):
                        _, _, creds = download_and_decrypt_backup(client, save_path=save_path)
                        cached_creds = creds
                        st = fetch_status(client)
                    if save_path:
                        console.print(f"[green]Saved encrypted backup (0600): {save_path}[/green]")
                    reveal = bool(
                        questionary.confirm(
                            "Reveal plaintext credentials in this terminal?", default=False
                        ).ask()
                    )
                    render_credentials(creds, reveal=reveal, status=st)

                elif action == "harden":
                    active_password = _run_security_hardening(client, active_password)

                elif action == "lan_ip":
                    new_ip = questionary.text("New LAN IP:", default="192.168.200.1").ask()
                    if not new_ip:
                        continue
                    preview = change_lan_ip(client, new_ip=new_ip, dry_run=True)
                    console.print(
                        "[yellow]Note: changing LAN IP will drop this session until you reconnect "
                        f"at {new_ip}.[/yellow]"
                    )
                    if _confirm_actions("LAN IP Change Preview", preview):
                        change_lan_ip(client, new_ip=new_ip, dry_run=False)
                        console.print(
                            f"[bold green]LAN IP change submitted. "
                            f"Reconnect at http://{new_ip}/[/bold green]"
                        )
                        break

                elif action == "revert":
                    st = fetch_status(client)
                    vlan_id, _ = _detect_pon_internet_vlan(st)
                    preview = revert_bridge(client, vlan_id=vlan_id, dry_run=True)
                    if _confirm_actions("Revert to Routed Mode Preview", preview):
                        with console.status("Reverting to routed PPPoE..."):
                            revert_bridge(client, vlan_id=vlan_id, dry_run=False)
                        console.print("[bold green]Reverted to routed PPPoE.[/bold green]")
                        render_simple_status(fetch_status(client))

            except (BackupError, RouterError, ValueError) as exc:
                console.print(f"[bold red]Operation failed:[/bold red] {exc}")

    return 0
