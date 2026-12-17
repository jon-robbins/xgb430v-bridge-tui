"""Command-line interface and default TUI launcher for xgb430v-bridge."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

from rich.console import Console

from xgb430v_bridge import __version__
from xgb430v_bridge.backup import decrypt_backup, extract_credentials
from xgb430v_bridge.client import RouterError, XGB430vClient, discover_router_ip
from xgb430v_bridge.gui_mock import MOCK_STATES, create_mock_client_factory
from xgb430v_bridge.i18n import set_language, t
from xgb430v_bridge.operations import (
    change_lan_ip,
    download_and_decrypt_backup,
    enable_bridge,
    escalate_to_admin,
    fetch_status,
    harden_router,
    revert_bridge,
    smart_login,
)
from xgb430v_bridge.probe import (
    render_markdown_report,
    render_probe_summary,
    run_compatibility_probe_bundle,
    write_probe_report,
    write_probe_zip,
)
from xgb430v_bridge.tui import render_credentials, render_status, run_tui

console = Console()


def _resolve_password(args: argparse.Namespace) -> str:
    if args.password:
        return str(args.password)
    env_pw = os.environ.get("XGB430V_PASSWORD")
    if env_pw:
        return env_pw
    return getpass.getpass(f"Router `{args.user}` password: ")


def _connect(args: argparse.Namespace) -> XGB430vClient:
    host = args.host or discover_router_ip() or "192.168.1.1"
    client = XGB430vClient(host, timeout=args.timeout)
    pwd = _resolve_password(args)
    if args.auto_admin:
        escalate_to_admin(client, pwd, user_name=args.user)
    elif args.user == "auto":
        smart_login(client, pwd)
    else:
        client.login(args.user, pwd)
    return client


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="xgb430v-bridge",
        description=(
            "Standalone TUI & CLI to enable GPON Bridge Mode and harden DIGI Spain "
            "TP-Link XGB430v Pro routers without browser extensions or UART."
        ),
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument(
        "--host",
        default=os.environ.get("XGB430V_HOST"),
        help="Router IP or URL (default: auto-detect 192.168.1.1 / 192.168.200.1)",
    )
    p.add_argument(
        "--user",
        default=os.environ.get("XGB430V_USER", "auto"),
        help="Login username (`auto`, `user`, or `admin`; default: auto)",
    )
    p.add_argument(
        "--password",
        default=None,
        help="Login password (prefer $XGB430V_PASSWORD or interactive prompt)",
    )
    p.add_argument(
        "--auto-admin",
        action="store_true",
        help="Log in with --user (e.g. `user`), extract `admin` password from backup, and elevate",
    )
    p.add_argument("--timeout", type=float, default=10.0, help="HTTP timeout in seconds")
    p.add_argument(
        "--lang",
        choices=("auto", "en", "ca", "es"),
        default=os.environ.get("XGB430V_LANG", "auto"),
        help="Interface language (default: auto-detect system locale)",
    )

    sub = p.add_subparsers(dest="command")

    # status
    s_status = sub.add_parser("status", help="Inspect router WAN, CWMP, and security status")
    s_status.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    s_status.add_argument("--show-gpon-sn", action="store_true", help="Display GPON serial number")

    # backup
    s_bak = sub.add_parser("backup", help="Download _backupcfg.bin and optionally show credentials")
    s_bak.add_argument("--out", type=Path, default=None, help="Save raw encrypted backup to file")
    s_bak.add_argument("--show-creds", action="store_true", help="Reveal plaintext credentials")

    # decrypt-backup (offline)
    s_dec = sub.add_parser("decrypt-backup", help="Decrypt an offline _backupcfg.bin file")
    s_dec.add_argument("file", type=Path, help="Path to encrypted _backupcfg.bin")
    s_dec.add_argument("--out-xml", type=Path, default=None, help="Write decrypted XML to file")
    s_dec.add_argument("--show-creds", action="store_true", help="Reveal plaintext credentials")

    # bridge
    s_br = sub.add_parser("bridge", help="Disable CWMP + PPPoE and create GPON Bridge WAN")
    s_br.add_argument("--name", default="gpon-bridge", help="Custom connection name")
    s_br.add_argument("--vlan", default="20", help="GPON Internet VLAN ID (default: 20)")
    s_br.add_argument("--prio", default="0", help="802.1p priority (default: 0)")
    s_br.add_argument(
        "--port",
        default=None,
        help="Bound Ethernet port (default: auto-detect WAN/LAN port, '' for full-LAN bridge)",
    )
    s_br.add_argument("--keep-cwmp", action="store_true", help="Do not disable TR-069/CWMP")
    s_br.add_argument("--dry-run", action="store_true", help="Print planned changes without writing")
    s_br.add_argument("--yes", action="store_true", help="Skip confirmation prompt")

    # harden
    s_hd = sub.add_parser("harden", help="Disable remote HTTP/HTTPS, Telnet, SSH, optional Wi-Fi")
    s_hd.add_argument("--disable-wifi", action="store_true", help="Also disable 2.4/5 GHz Wi-Fi")
    s_hd.add_argument("--dry-run", action="store_true", help="Print planned changes without writing")
    s_hd.add_argument("--yes", action="store_true", help="Skip confirmation prompt")

    # revert
    s_rv = sub.add_parser("revert", help="Delete GPON Bridge WAN and re-enable PON PPPoE")
    s_rv.add_argument("--vlan", default="20", help="GPON Internet VLAN ID (default: 20)")
    s_rv.add_argument("--dry-run", action="store_true", help="Print planned changes without writing")
    s_rv.add_argument("--yes", action="store_true", help="Skip confirmation prompt")

    # lan-ip
    s_lan = sub.add_parser("lan-ip", help="Change router LAN IP (e.g. 192.168.1.1 -> 192.168.200.1)")
    s_lan.add_argument("ip", help="New LAN IPv4 address")
    s_lan.add_argument("--mask", default="255.255.255.0", help="Subnet mask")
    s_lan.add_argument("--dry-run", action="store_true", help="Print planned changes without writing")
    s_lan.add_argument("--yes", action="store_true", help="Skip confirmation prompt")

    # probe
    s_probe = sub.add_parser(
        "probe",
        help="Run read-only compatibility checks and export a sanitized feasibility report",
    )
    s_probe.add_argument(
        "--no-auth",
        action="store_true",
        help="Run only unauthenticated HTTP/GDPR fingerprinting without logging in",
    )
    s_probe.add_argument("--json", action="store_true", dest="as_json", help="Print raw JSON report")
    s_probe.add_argument(
        "--markdown",
        action="store_true",
        help="Print Markdown compatibility report to stdout",
    )
    s_probe.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Write .zip diagnostic bundle, Markdown (.md), or JSON (.json) to PATH",
    )
    s_probe.add_argument(
        "--include-raw-backup",
        action="store_true",
        help=(
            "Include raw _backupcfg.bin inside .zip output (WARNING: contains router, Wi-Fi, "
            "PPPoE, and VoIP passwords; share privately only)"
        ),
    )
    s_probe.add_argument(
        "--mock",
        action="store_true",
        help="Probe the built-in simulated XGB430v Pro instead of real hardware",
    )
    s_probe.add_argument(
        "--mock-state",
        choices=MOCK_STATES,
        default="exposed",
        help="Simulated router preset when --mock is set (default: exposed)",
    )

    return p


def _confirm_cli(actions: list[str], *, dry_run: bool, assume_yes: bool) -> bool:
    for act in actions:
        console.print(f"• {act}")
    if dry_run:
        console.print("[cyan]Dry run — no changes applied.[/cyan]")
        return False
    if assume_yes:
        return True
    ans = input("Apply these changes? [y/N]: ").strip().lower()
    return ans in ("y", "yes")


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    set_language(args.lang)

    # No subcommand -> launch interactive Rich + questionary TUI
    if not args.command:
        rc = run_tui(default_host=args.host)
        if getattr(sys, "frozen", False) and sys.platform == "win32" and sys.stdin.isatty():
            try:
                input(t("press_enter_close"))
            except EOFError:
                pass
        return rc

    # Offline backup decryption does not need router connectivity
    if args.command == "decrypt-backup":
        raw = args.file.read_bytes()
        xml_text = decrypt_backup(raw)
        if args.out_xml:
            args.out_xml.write_text(xml_text, encoding="utf-8")
            os.chmod(args.out_xml, 0o600)
            console.print(f"[green]Wrote decrypted XML (0600): {args.out_xml}[/green]")
        creds = extract_credentials(xml_text)
        render_credentials(creds, reveal=args.show_creds)
        return 0

    if args.command == "probe":
        client_factory = None
        default_host: str | None = None
        if args.mock:
            client_factory, default_host = create_mock_client_factory(args.mock_state)
        host = args.host or default_host or discover_router_ip() or "192.168.1.1"

        pwd: str | None
        if args.no_auth:
            pwd = None
        elif args.mock:
            pwd = args.password or os.environ.get("XGB430V_PASSWORD") or "mock-password"
        else:
            pwd = args.password or os.environ.get("XGB430V_PASSWORD")
            if not pwd:
                pwd = (
                    getpass.getpass(
                        f"Router `{args.user}` password at {host} (Enter for unauth probe only): "
                    )
                    or None
                )

        bundle = run_compatibility_probe_bundle(
            host,
            username=args.user,
            password=pwd,
            timeout=args.timeout,
            client_factory=client_factory,
        )
        report = bundle.report
        if args.out:
            if args.out.suffix.lower() == ".zip":
                write_probe_zip(bundle, args.out, include_raw_backup=args.include_raw_backup)
            else:
                write_probe_report(report, args.out, as_json=args.as_json)
            if not args.as_json and not args.markdown:
                console.print(f"[green]Saved compatibility output: {args.out}[/green]")

        if args.as_json:
            print(json.dumps(report, indent=2))
        elif args.markdown:
            print(render_markdown_report(report))
        else:
            render_probe_summary(report, console)
            if not args.out:
                console.print(
                    "[dim]Tip: pass --out routerreclaim-probe.zip to save a shareable diagnostic bundle.[/dim]"
                )
        return 0

    try:
        with _connect(args) as client:
            if args.command == "status":
                st = fetch_status(client)
                if args.as_json:
                    data = st.__dict__.copy()
                    if not args.show_gpon_sn:
                        data["gpon_sn"] = "REDACTED" if data["gpon_sn"] else ""
                    print(json.dumps(data, indent=2))
                else:
                    render_status(st, show_gpon_sn=args.show_gpon_sn)
                return 0

            if args.command == "backup":
                _, _, creds = download_and_decrypt_backup(client, save_path=args.out)
                st = fetch_status(client)
                if args.out:
                    console.print(f"[green]Saved encrypted backup (0600): {args.out}[/green]")
                render_credentials(creds, reveal=args.show_creds, status=st)
                return 0

            if args.command == "bridge":
                st = fetch_status(client)
                port = args.port if args.port is not None else st.default_bridge_eth
                svc_type = "Others" if port else "Internet"
                preview = enable_bridge(
                    client,
                    bridge_name=args.name,
                    vlan_id=args.vlan,
                    vlan_pr=args.prio,
                    bound_eth=port,
                    service_type=svc_type,
                    disable_cwmp=not args.keep_cwmp,
                    dry_run=True,
                )
                if _confirm_cli(preview, dry_run=args.dry_run, assume_yes=args.yes):
                    enable_bridge(
                        client,
                        bridge_name=args.name,
                        vlan_id=args.vlan,
                        vlan_pr=args.prio,
                        bound_eth=port,
                        service_type=svc_type,
                        disable_cwmp=not args.keep_cwmp,
                        dry_run=False,
                    )
                    console.print("[bold green]GPON Bridge Mode applied.[/bold green]")
                return 0

            if args.command == "harden":
                preview = harden_router(
                    client,
                    disable_wifi=args.disable_wifi,
                    dry_run=True,
                )
                if _confirm_cli(preview, dry_run=args.dry_run, assume_yes=args.yes):
                    harden_router(client, disable_wifi=args.disable_wifi, dry_run=False)
                    console.print("[bold green]Router hardening applied.[/bold green]")
                return 0

            if args.command == "revert":
                preview = revert_bridge(client, vlan_id=args.vlan, dry_run=True)
                if _confirm_cli(preview, dry_run=args.dry_run, assume_yes=args.yes):
                    revert_bridge(client, vlan_id=args.vlan, dry_run=False)
                    console.print("[bold green]Reverted to routed PPPoE.[/bold green]")
                return 0

            if args.command == "lan-ip":
                preview = change_lan_ip(client, new_ip=args.ip, netmask=args.mask, dry_run=True)
                if _confirm_cli(preview, dry_run=args.dry_run, assume_yes=args.yes):
                    change_lan_ip(client, new_ip=args.ip, netmask=args.mask, dry_run=False)
                    console.print(f"[bold green]LAN IP updated to {args.ip}.[/bold green]")
                return 0
    except (RouterError, ValueError) as exc:
        console.print(f"[bold red]Error:[/bold red] {exc}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
