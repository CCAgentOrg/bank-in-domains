#!/usr/bin/env python3
"""Extract or merge CT-discovered subdomain metadata with probe results.

Usage:
    # Extract domain list for probing (pipe to file)
    python3 scripts/merge_ct_results.py --extract-domains \
        --ct-csv data/ct_new_subdomains.csv > out/ct_domains_to_probe.txt

    # Merge probe results with CT metadata
    python3 scripts/merge_ct_results.py \
        --ct-csv data/ct_new_subdomains.csv \
        --probe-csv out/ct_probed.csv \
        --out-csv out/bank_domains_ct_expansion.csv

Empty (0-byte) input CSVs — produced by fetch_ct_subdomains.py when
crt.sh returns nothing new — are treated as "no rows", not an error.
Domains are normalised (strip/lower) on both sides before joining.
Output is sorted by domain.
"""
import argparse
import csv
import sys
from pathlib import Path


def _rows(path: Path) -> list[dict]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def _domain(row: dict) -> str:
    return (row.get("domain") or "").strip().lower()


def extract_domains(ct_csv: Path) -> list[str]:
    return sorted({_domain(r) for r in _rows(ct_csv) if _domain(r)})


def merge_results(ct_csv: Path, probe_csv: Path, out_csv: Path) -> None:
    ct_meta: dict[str, dict] = {}
    for row in _rows(ct_csv):
        if _domain(row):
            ct_meta[_domain(row)] = row

    merged: list[dict] = []
    for row in _rows(probe_csv):
        domain = _domain(row)
        if not domain:
            continue
        row = {**row, "domain": domain}
        for k, v in ct_meta.get(domain, {}).items():
            if k not in row:
                row[k] = v
        merged.append(row)
    merged.sort(key=lambda r: r["domain"])

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    if not merged:
        out_csv.write_text("")
        print("No merged results to write", file=sys.stderr)
        return

    fieldnames = list(merged[0].keys())
    for row in merged[1:]:
        for k in row:
            if k not in fieldnames:
                fieldnames.append(k)

    with open(out_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(merged)
    print(f"Merged {len(merged)} rows -> {out_csv}", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extract or merge CT-discovered subdomain metadata with probe results")
    parser.add_argument("--extract-domains", action="store_true",
                        help="Extract domain list for probing (stdout)")
    parser.add_argument("--ct-csv", required=True,
                        help="Path to ct_new_subdomains.csv")
    parser.add_argument("--probe-csv",
                        help="Path to probe results CSV (required for merge)")
    parser.add_argument("--out-csv",
                        help="Path to output merged CSV (required for merge)")
    args = parser.parse_args()

    ct_csv = Path(args.ct_csv)

    if args.extract_domains:
        if not ct_csv.exists():
            print(f"CT CSV not found: {ct_csv}", file=sys.stderr)
            return 1
        for domain in extract_domains(ct_csv):
            print(domain)
        return 0

    if args.probe_csv and args.out_csv:
        probe_csv = Path(args.probe_csv)
        out_csv = Path(args.out_csv)
        if not ct_csv.exists():
            print(f"CT CSV not found: {ct_csv}", file=sys.stderr)
            return 1
        if not probe_csv.exists():
            print(f"Probe CSV not found: {probe_csv}", file=sys.stderr)
            return 1
        merge_results(ct_csv, probe_csv, out_csv)
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
