"""CLI.

    python -m pipeline generate                 # (re)create the 4 synthetic weekly drops in data/raw
    python -m pipeline run --snapshot latest    # weekly refresh for the newest drop
    python -m pipeline run --snapshot 2026-11-30
    python -m pipeline run --all                # every drop in date order
    python -m pipeline list                     # show available drops
"""
from __future__ import annotations

import argparse
import os
import sys

from .config import Paths


def main(argv: list[str] | None = None) -> int:
    os.environ.setdefault("PYTHONUTF8", "1")
    ap = argparse.ArgumentParser(prog="python -m pipeline", description="Sales pipeline analytics & reporting")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="generate synthetic Salesforce-style export drops")
    g.add_argument("--seed", type=int, default=42)
    g.add_argument("--accounts", type=int, default=1500)
    g.add_argument("--opportunities", type=int, default=10000)

    r = sub.add_parser("run", help="run the weekly refresh")
    grp = r.add_mutually_exclusive_group()
    grp.add_argument("--snapshot", default="latest", help="'latest' or YYYY-MM-DD")
    grp.add_argument("--all", action="store_true", help="process every snapshot in date order")
    r.add_argument("--excel", choices=["auto", "com", "openpyxl"], default="auto",
                   help="auto: use Excel COM when installed, else openpyxl")
    r.add_argument("--no-site", action="store_true", help="skip building the dashboard")
    r.add_argument("--allow-fail", action="store_true", help="exit 0 even if reconciliation FAILs")

    sub.add_parser("list", help="list available snapshots")
    a = ap.parse_args(argv)
    paths = Paths()

    if a.cmd == "generate":
        from .generate import generate
        summary = generate(paths.raw, seed=a.seed, n_accounts=a.accounts, n_opps=a.opportunities)
        for snap, counts in summary.items():
            print(snap, ", ".join(f"{k}={v:,}" for k, v in counts.items()))
        return 0
    if a.cmd == "list":
        print("\n".join(paths.snapshots()) or "no snapshots - run `python -m pipeline generate`")
        return 0

    from .run import run_snapshot
    snaps = paths.snapshots()
    if not snaps:
        print("No snapshots found in data/raw - run `python -m pipeline generate` first.", file=sys.stderr)
        return 2
    targets = snaps if a.all else [snaps[-1] if a.snapshot == "latest" else a.snapshot]
    worst = "PASS"
    for s in targets:
        res = run_snapshot(s, paths, excel=a.excel, build_site=not a.no_site)
        st = res["recon"]["overall"]
        worst = "FAIL" if "FAIL" in (worst, st) else ("WARN" if "WARN" in (worst, st) else "PASS")
    print(f"Overall reconciliation status: {worst}")
    return 1 if worst == "FAIL" and not a.allow_fail else 0


if __name__ == "__main__":
    sys.exit(main())
