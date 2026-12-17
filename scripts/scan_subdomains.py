#!/usr/bin/env python3
"""Scan a list of bank.in subdomains and write status CSV.

Probe logic lives in probe.py (shared). HTTP probing is blocking
urllib, so it runs in a thread pool: `--concurrency` is real
concurrency, not an async semaphore around a blocking call.

Output is sorted by domain. Input is lower-cased and de-duplicated.
"""
import argparse
import asyncio
import csv
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from probe import FIELDS, probe_domain  # noqa: E402


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-list", required=True, help="File with one subdomain per line")
    ap.add_argument("--out-csv", required=True)
    ap.add_argument("--concurrency", type=int, default=200)
    ap.add_argument("--max", type=int, default=0, help="Cap rows for testing")
    args = ap.parse_args()

    raw = Path(args.in_list).read_text().splitlines()
    domains = sorted({l.strip().lower() for l in raw if l.strip()})
    if args.max:
        domains = domains[: args.max]
    print(f"Probing {len(domains)} subdomains...", flush=True)

    executor = ThreadPoolExecutor(max_workers=max(1, args.concurrency))
    sem = asyncio.Semaphore(max(1, args.concurrency))
    try:
        tasks = [asyncio.ensure_future(probe_domain(d, executor, sem)) for d in domains]
        results = []
        done = 0
        for fut in asyncio.as_completed(tasks):
            results.append(await fut)
            done += 1
            if done % 100 == 0 or done == len(tasks):
                live = sum(1 for r in results if r["dns_resolves"] == "True")
                print(f"  {done}/{len(tasks)}  live: {live}", flush=True)
    finally:
        executor.shutdown(wait=False)

    rows = sorted(results, key=lambda x: x["domain"])
    out_path = Path(args.out_csv)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {args.out_csv}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
