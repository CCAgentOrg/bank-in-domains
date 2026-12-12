#!/usr/bin/env python3
"""Audit: probe parallel Indian financial TLDs for active subdomain registration.

Compares .fin.in, .insurance.in, .nbfc.in and .npci.in using the
single-label institution prefixes found under .bank.in in the master
CSV plus the curated list in institutions.txt. (Multi-label prefixes
such as netbanking.axis are not institution names and are skipped.)

Outputs <repo>/data/<tld>_domains_status.csv (override with --out-dir).
Previously this wrote to a hard-coded /home/workspace/bank-in-research
directory that does not exist in a fresh checkout.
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
TLDS = ["fin.in", "insurance.in", "nbfc.in", "npci.in"]
CURATED = Path(__file__).parent / "institutions.txt"
BANK_IN_CSV = REPO_ROOT / "data" / "bank_domains_status.csv"


def load_prefixes(bank_in_csv: Path = BANK_IN_CSV,
                  curated: Path = CURATED) -> list[str]:
    """Single-label prefixes: the label immediately left of .bank.in."""
    prefixes: set[str] = set()
    with open(bank_in_csv, newline="") as f:
        for row in csv.DictReader(f):
            d = (row.get("domain") or "").strip().lower()
            if d.endswith(".bank.in"):
                label = d[: -len(".bank.in")].rsplit(".", 1)[-1]
                if label:
                    prefixes.add(label)
    for line in curated.read_text().splitlines():
        line = line.strip().lower()
        if line and not line.startswith("#"):
            prefixes.add(line)
    return sorted(prefixes)


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "data")
    parser.add_argument("--concurrency", type=int, default=30)
    parser.add_argument("--tlds", nargs="*", default=TLDS)
    args = parser.parse_args()

    prefixes = load_prefixes()
    print(f"Loaded {len(prefixes)} unique prefixes", file=sys.stderr)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    executor = ThreadPoolExecutor(max_workers=max(1, args.concurrency))
    sem = asyncio.Semaphore(max(1, args.concurrency))
    try:
        for tld in args.tlds:
            out_path = args.out_dir / f"{tld.replace('.', '_')}_domains_status.csv"
            domains = [f"{p}.{tld}" for p in prefixes]
            tasks = [asyncio.ensure_future(probe_domain(d, executor, sem)) for d in domains]
            results = []
            for i, fut in enumerate(asyncio.as_completed(tasks), 1):
                results.append(await fut)
                if i % 50 == 0:
                    print(f"  {tld}: {i}/{len(domains)}", file=sys.stderr)
            results.sort(key=lambda x: x["domain"])
            with open(out_path, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=FIELDS)
                w.writeheader()
                w.writerows(results)
            live = sum(1 for r in results if r["dns_resolves"] == "True")
            print(f"  {tld}: probed {len(results)}, resolves: {live}, -> {out_path}",
                  file=sys.stderr)
    finally:
        executor.shutdown(wait=False)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
