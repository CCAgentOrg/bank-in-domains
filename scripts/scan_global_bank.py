#!/usr/bin/env python3
"""Scan the global `.bank` gTLD for Indian bank deployments.

Prefixes are the single-label institution names found under .bank.in
in the master CSV plus a curated list. Output defaults to
<repo>/data/bank_tld_domains_status.csv (override with --out).
"""
import argparse
import asyncio
import csv
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from probe import FIELDS, probe_domain  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent

CURATED_BANKS = [
    "sbi", "hdfc", "icici", "axis", "kotak", "bob", "boi", "pnb", "canara",
    "union", "indian", "iob", "uco", "central", "bom", "indusind", "yes",
    "federal", "kvb", "tmb", "cub", "dbs", "dhan", "sbm", "karnataka",
    "karur", "csb", "idfc", "idbi", "rbl", "bandhan", "au", "ujjivan",
    "equitas", "esaf", "suryoday", "utkarsh", "jana", "fino", "paytm",
    "airtel", "jio", "india1", "indus", "india",
    "sbilife", "hdfclife", "icicipru", "maxlife", "kotaklife", "bajajlife",
    "birla", "tataaia", "nippon", "indiafirst", "starhealth",
    "sc", "bnpparibas", "deutsche", "jpmorgan", "mashreq", "qnb", "citi",
    "citibank", "hsbc", "barclays", "amex", "american", "discover",
    "standard", "chartered", "rabobank", "mizuho", "mufg", "smbc", "smfg",
]


def load_prefixes(bank_csv: Path = REPO_ROOT / "data" / "bank_domains_status.csv") -> list[str]:
    """Single-label institution prefixes from the master CSV + curated list."""
    seen = set(CURATED_BANKS)
    if bank_csv.exists():
        with bank_csv.open(newline="") as f:
            for row in csv.DictReader(f):
                d = (row.get("domain") or "").strip().lower()
                if d.endswith(".bank.in"):
                    label = d[: -len(".bank.in")].rsplit(".", 1)[-1]
                    if label:
                        seen.add(label)
    return sorted(seen)


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path,
                        default=REPO_ROOT / "data" / "bank_tld_domains_status.csv")
    parser.add_argument("--concurrency", type=int, default=30)
    args = parser.parse_args()

    prefixes = load_prefixes()
    print(f"Probing {len(prefixes)} prefixes under .bank")
    executor = ThreadPoolExecutor(max_workers=max(1, args.concurrency))
    sem = asyncio.Semaphore(max(1, args.concurrency))
    try:
        tasks = [asyncio.ensure_future(probe_domain(f"{p}.bank", executor, sem))
                 for p in prefixes]
        results = []
        for i, fut in enumerate(asyncio.as_completed(tasks), 1):
            results.append(await fut)
            if i % 25 == 0 or i == len(tasks):
                live = sum(1 for r in results if r["dns_resolves"] == "True")
                print(f"  .bank: {i}/{len(tasks)}  (live: {live})")
    finally:
        executor.shutdown(wait=False)

    results.sort(key=lambda x: x["domain"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(results)
    live = sum(1 for r in results if r["dns_resolves"] == "True")
    print(f"  .bank: probed {len(results)}, resolves: {live}, -> {args.out}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        sys.exit(1)
