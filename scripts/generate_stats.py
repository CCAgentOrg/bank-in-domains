#!/usr/bin/env python3
"""Recompute README statistics from the committed data/*.csv files.

Prints Markdown tables (Quick Stats rows + Data Files rows + Top
institutions) to stdout. Paste the output into README.md whenever
the data changes — the previous README numbers were hand-copied in
June 2026 and silently rotted (they claimed 4,199 master rows while
the CSV had grown to 17,774).

Usage:
    python3 scripts/generate_stats.py [--data-dir data] [--top N]
"""
import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# (label for README, filename, suffix) — "master" row has extra https stat.
FILES = [
    ("*.bank.in (master)", "bank_domains_status.csv"),
    ("*.bank.in (CT expansion)", "bank_domains_ct_expansion.csv"),
    ("*.bank (global fTLD)", "bank_tld_domains_status.csv"),
    ("*.fin.in", "fin_in_domains_status.csv"),
    ("*.insurance.in", "insurance_in_domains_status.csv"),
    ("*.nbfc.in", "nbfc_in_domains_status.csv"),
    ("*.npci.in", "npci_in_domains_status.csv"),
]


def load(path: Path) -> list[dict]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def stats(rows: list[dict]) -> tuple[int, int, int, int]:
    n = len(rows)
    resolves = sum(r.get("dns_resolves") == "True" for r in rows)
    ok200 = sum(r.get("status_code") == "200" for r in rows)
    https = sum(r.get("https_works") == "True" for r in rows)
    return n, resolves, ok200, https


def fmt(count: int, total: int) -> str:
    pct = f" ({count / total:.1%})" if total else ""
    return f"**{count:,}**{pct}" if total else f"{count:,}"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data")
    p.add_argument("--top", type=int, default=20)
    args = p.parse_args()

    loaded = {name: load(args.data_dir / name) for _, name in FILES}
    master = loaded["bank_domains_status.csv"]

    print("## Quick Stats\n")
    print("| Namespace | Probed | Resolves | HTTP 200 | HTTPS Works |")
    print("|---|---|---|---|---|")
    for label, name in FILES:
        rows = loaded[name]
        n, resolves, ok200, https = stats(rows)
        if name == "bank_domains_status.csv":
            print(f"| `{label}` | **{n:,}** | {fmt(resolves, n)} | {fmt(ok200, n)} | {fmt(https, n)} |")
        else:
            print(f"| `{label}` | {n:,} | {resolves:,} | {ok200:,} | {https:,} |")
    print()

    print("## Data Files\n")
    print("| File | Rows | Description |")
    print("|---|---|---|")
    desc = {
        "bank_domains_status.csv": "**Master** — all known `*.bank.in` subdomains with full probe results",
        "bank_domains_ct_expansion.csv": "Subdomains from crt.sh CT logs, with probe results",
        "bank_tld_domains_status.csv": "Global `*.bank` (fTLD) probe results",
        "fin_in_domains_status.csv": "`*.fin.in` — TLD exists, zero real subdomains",
        "insurance_in_domains_status.csv": "`*.insurance.in` — apex parked, no subdomains",
        "nbfc_in_domains_status.csv": "`*.nbfc.in` — apex parked",
        "npci_in_domains_status.csv": "`*.npci.in` — wildcard catch-all (no real signal)",
    }
    for _, name in FILES:
        print(f"| `data/{name}` | {len(loaded[name]):,} | {desc[name]} |")
    txt = args.data_dir / "new_subdomains.txt"
    if txt.exists():
        lines = sum(1 for l in txt.read_text().splitlines() if l.strip())
        print(f"| `data/new_subdomains.txt` | {lines:,} | Discovered-subdomain union from the latest daily run (overwritten each run; input list for `scan_subdomains.py`) |")
    print()

    # Top institutions: label immediately left of .bank.in.
    total: Counter = Counter()
    live: Counter = Counter()
    for r in master:
        parts = (r.get("domain") or "").split(".")
        if len(parts) >= 3 and parts[-2:] == ["bank", "in"]:
            inst = parts[-3]
            total[inst] += 1
            if r.get("status_code") == "200":
                live[inst] += 1
    print(f"## Top {args.top} Institutions by Subdomain Count\n")
    print("Grouped by the label immediately left of `.bank.in` (e.g. `axis` in "
          "`netbanking.axis.bank.in`); Live = HTTP 200.\n")
    print("| Institution | Subdomains | Live (HTTP 200) |")
    print("|---|---|---|")
    for inst, count in total.most_common(args.top):
        print(f"| {inst} | {count:,} | {live[inst]:,} |")
    print()
    print(f"Master total: {len(master):,} rows.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
