#!/usr/bin/env python3
"""Build a unified bank.in subdomain list from archival discovery dumps.

Legacy helper: reads host lists previously fetched by hand —
  /tmp/wayback_hosts.txt   one host per line (Wayback CDX)
  /tmp/u0.json             urlscan.io search response
  /tmp/ht_hosts.txt        one host per line (HackerTarget)
— and writes every *.bank.in host not already in the master CSV to
data/new_subdomains.txt (one per line, sorted).

The daily pipelines (refresh.yml / zo_refresh.sh) fetch these sources
themselves and use build_new_subdomains.py instead; this script is
kept for ad-hoc/manual runs. Paths resolve relative to the repo root
(overridable below) — previously it read scripts/bank_domains_status.csv,
which does not exist, and crashed on import.

Usage:
    python3 scripts/build_subdomain_list.py [--existing PATH] [--out PATH]
"""
import argparse
import csv
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EXISTING = REPO_ROOT / "data" / "bank_domains_status.csv"
DEFAULT_OUT = REPO_ROOT / "data" / "new_subdomains.txt"
WAYBACK_HOSTS = Path("/tmp/wayback_hosts.txt")
URLSCAN_JSON = Path("/tmp/u0.json")
HACKERTARGET_HOSTS = Path("/tmp/ht_hosts.txt")


def load_existing(path: Path) -> set[str]:
    existing = set()
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            domain = (row.get("domain") or "").strip().lower()
            if domain:
                existing.add(domain)
    return existing


def collect(existing: set[str], wayback: Path = WAYBACK_HOSTS,
            urlscan: Path = URLSCAN_JSON,
            hackertarget: Path = HACKERTARGET_HOSTS) -> set[str]:
    new_subs: set[str] = set()

    def consider(host: str) -> None:
        host = host.strip().lower()
        if host.endswith(".bank.in") and host not in existing:
            new_subs.add(host)

    if wayback.exists():
        for line in wayback.read_text().splitlines():
            consider(line)
    else:
        print(f"warning: {wayback} not found, skipping Wayback", file=sys.stderr)

    if urlscan.exists():
        data = json.loads(urlscan.read_text())
        for r in data.get("results", []):
            consider(r.get("page", {}).get("domain", ""))
    else:
        print(f"warning: {urlscan} not found, skipping urlscan", file=sys.stderr)

    if hackertarget.exists():
        for line in hackertarget.read_text().splitlines():
            consider(line.split(",")[0])
    else:
        print(f"warning: {hackertarget} not found, skipping HackerTarget",
              file=sys.stderr)

    return new_subs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--existing", type=Path, default=DEFAULT_EXISTING)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    if not args.existing.exists():
        print(f"Existing CSV not found: {args.existing}", file=sys.stderr)
        return 1

    new_subs = collect(load_existing(args.existing))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(sorted(new_subs)) + ("\n" if new_subs else ""))
    print(f"Total new unique subdomains: {len(new_subs)}")
    print(f"Wrote: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
