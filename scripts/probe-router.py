#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "httpx>=0.27.0",
#   "pycryptodome>=3.20.0",
#   "questionary>=2.0.1",
#   "rich>=13.7.0",
# ]
# ///
"""Standalone runner for RouterReclaim's read-only router compatibility probe."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if _SRC_DIR.is_dir() and str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from xgb430v_bridge.cli import main as cli_main
from xgb430v_bridge.gui_mock import MOCK_STATES

DEFAULT_REPORT_PATH = Path("routerreclaim-probe-bundle.zip")


def _build_script_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="probe-router.py",
        description=(
            "Check whether your router is compatible with RouterReclaim (read-only, redacted report)."
        ),
    )
    p.add_argument("--host", default=None, help="Router IP or URL (auto-detected if omitted)")
    p.add_argument("--user", default="auto", help="Login username (`auto`, `user`, or `admin`)")
    p.add_argument(
        "--password",
        default=None,
        help="Router password (prefers $XGB430V_PASSWORD or interactive prompt)",
    )
    p.add_argument("--timeout", type=float, default=10.0, help="HTTP timeout in seconds")
    p.add_argument(
        "--no-auth",
        action="store_true",
        help="Run only unauthenticated HTTP/GDPR checks without logging in",
    )
    p.add_argument("--json", action="store_true", dest="as_json", help="Print JSON output")
    p.add_argument("--markdown", action="store_true", help="Print Markdown output to stdout")
    p.add_argument(
        "--out",
        type=Path,
        default=None,
        help=f"Write .zip bundle, .md, or .json to PATH (defaults to {DEFAULT_REPORT_PATH})",
    )
    p.add_argument(
        "--include-raw-backup",
        action="store_true",
        help="Include raw _backupcfg.bin inside .zip bundle (contains plaintext passwords)",
    )
    p.add_argument("--mock", action="store_true", help="Use built-in simulated router")
    p.add_argument("--mock-state", choices=MOCK_STATES, default="exposed", help="Mock preset")
    return p


def main(argv: list[str] | None = None) -> int:
    """Translate standalone flags into `xgb430v-bridge probe` and execute."""
    args = _build_script_parser().parse_args(argv)
    forwarded: list[str] = []
    if args.host:
        forwarded.extend(["--host", args.host])
    if args.user:
        forwarded.extend(["--user", args.user])
    if args.password:
        forwarded.extend(["--password", args.password])
    forwarded.extend(["--timeout", str(args.timeout), "probe"])

    if args.no_auth:
        forwarded.append("--no-auth")
    if args.as_json:
        forwarded.append("--json")
    if args.markdown:
        forwarded.append("--markdown")

    out_path = args.out
    if out_path is None and not args.as_json and not args.markdown:
        out_path = DEFAULT_REPORT_PATH
    if out_path is not None:
        forwarded.extend(["--out", str(out_path)])
    if args.include_raw_backup:
        forwarded.append("--include-raw-backup")

    if args.mock:
        forwarded.extend(["--mock", "--mock-state", args.mock_state])

    return cli_main(forwarded)


if __name__ == "__main__":
    sys.exit(main())
