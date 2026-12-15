#!/usr/bin/env python3
"""Fetch the captn3m0/bank.in daily git-scraped inventory as a discovery source.

Upstream: https://github.com/captn3m0/bank.in — passive (subfinder/CT/DNS/WHOIS)
inventory of the bank.in namespace, refreshed daily via git-scraping.

Fetches:
  - data/hostnames.txt       -> out/captn3m0.txt        (every hostname ever seen)
  - data/hostnames-live.txt  -> out/captn3m0_live.txt   (resolved A/AAAA on last run)
  - data/domains.txt         -> out/captn3m0_domains.txt (registered X.bank.in domains)

Files are consumed by zo_refresh.sh (merge step) like the other discovery sources.

Usage:
    python3 scripts/fetch_captn3m0.py [--ref main]
"""
import argparse
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE.parent / "out"

BASE = "https://raw.githubusercontent.com/captn3m0/bank.in/{ref}/data/{name}"

FILES = [
    ("hostnames.txt", "captn3m0.txt"),
    ("hostnames-live.txt", "captn3m0_live.txt"),
    ("domains.txt", "captn3m0_domains.txt"),
]


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "bank-in-domains-audit"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8", errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default="main", help="git ref on captn3m0/bank.in")
    args = parser.parse_args()

    OUT.mkdir(exist_ok=True)
    failures = 0
    for src, dst in FILES:
        url = BASE.format(ref=args.ref, name=src)
        try:
            body = fetch(url)
            lines = sorted({ln.strip().lower() for ln in body.splitlines() if ln.strip()})
            (OUT / dst).write_text("\n".join(lines) + "\n")
            print(f"{src}: {len(lines)} entries -> out/{dst}")
        except Exception as e:
            failures += 1
            print(f"{src}: FAILED ({e})", file=sys.stderr)
            (OUT / dst).write_text("")
    return 1 if failures == len(FILES) else 0


if __name__ == "__main__":
    sys.exit(main())
