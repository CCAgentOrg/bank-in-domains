#!/usr/bin/env python3
"""Merge new probe results into the master bank_domains_status.csv.

Usage:
    # From refresh workflow (may have both sources + CT expansion)
    python3 scripts/merge_master_csv.py

    # From ct-refresh workflow (only CT expansion)
    python3 scripts/merge_master_csv.py --ct-only

Behaviour:
  - Upsert by domain: a fresh probe row replaces the stored row for
    that domain. (Previously merge was append-only, so a domain's
    recorded status never changed after first discovery.)
    Pass --append-only to restore the old behaviour.
  - Anti-regression guard: a dead probe (does not resolve and no
    HTTP status) never replaces a live stored row (resolves or has
    a status). Nothing in the daily pipeline re-probes existing
    master rows, so without this guard one transient timeout would
    permanently erase a known-live domain. Dead→alive and
    alive→alive upserts are unaffected.
  - Only the master schema columns are kept; extra input columns
    (e.g. ct_* metadata from merge_ct_results.py) are dropped instead
    of crashing DictWriter.
  - Domains are normalised (strip/lower) and de-duplicated; within
    the inputs the last row for a domain wins.
  - Paths default to <repo>/data and <repo>/out regardless of CWD;
    override with --data-dir / --out-dir.
"""
import argparse
import csv
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MASTER_NAME = "bank_domains_status.csv"
NEW_PROBED_NAME = "bank_domains_new_probed.csv"
CT_EXPANSION_NAME = "bank_domains_ct_expansion.csv"


def load_csv(path: Path) -> tuple[list[dict], list[str]]:
    """Rows + fieldnames from a CSV; ([], []) for missing/empty files."""
    if not path.exists() or path.stat().st_size == 0:
        return [], []
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        return list(reader), (reader.fieldnames or [])


def normalise(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        domain = (r.get("domain") or "").strip().lower()
        if domain:
            out.append({**r, "domain": domain})
    return out


def _is_alive(row: dict) -> bool:
    return row.get("dns_resolves") == "True" or bool(row.get("status_code"))


def dedupe_merge(existing: list[dict], new_rows: list[dict],
                 fieldnames: list[str], append_only: bool = False) -> list[dict]:
    by_domain = {r["domain"]: r for r in existing}
    for r in new_rows:
        if append_only and r["domain"] in by_domain:
            continue
        stored = by_domain.get(r["domain"])
        if stored is not None and _is_alive(stored) and not _is_alive(r):
            # One transient failed probe must not erase a live row;
            # existing rows are never re-probed by the daily job.
            continue
        by_domain[r["domain"]] = r
    merged = [{k: row.get(k, "") for k in fieldnames}
              for row in by_domain.values()]
    merged.sort(key=lambda r: r["domain"])
    return merged


def write_master(rows: list[dict], fieldnames: list[str], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Merge new probe results into master bank_domains_status.csv")
    parser.add_argument("--ct-only", action="store_true",
                        help="Only merge CT expansion (skip new_probed)")
    parser.add_argument("--append-only", action="store_true",
                        help="Keep stored rows for known domains (old behaviour)")
    parser.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data")
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "out")
    args = parser.parse_args()

    master_csv = args.data_dir / MASTER_NAME
    if not master_csv.exists():
        print(f"Master CSV not found: {master_csv}", file=sys.stderr)
        return 1

    existing, fieldnames = load_csv(master_csv)
    if not fieldnames:
        print(f"Master CSV has no header: {master_csv}", file=sys.stderr)
        return 1
    existing = normalise(existing)

    new_rows: list[dict] = []
    if not args.ct_only:
        new_probed, _ = load_csv(args.out_dir / NEW_PROBED_NAME)
        new_rows.extend(normalise(new_probed))
        print(f"New probed (Wayback/urlscan/HT): {len(new_probed)}", file=sys.stderr)

    ct_expansion, _ = load_csv(args.out_dir / CT_EXPANSION_NAME)
    new_rows.extend(normalise(ct_expansion))
    print(f"CT expansion: {len(ct_expansion)}", file=sys.stderr)

    merged = dedupe_merge(existing, new_rows, fieldnames,
                          append_only=args.append_only)
    write_master(merged, fieldnames, master_csv)

    live = sum(1 for r in merged if r.get("dns_resolves") == "True")
    ok = sum(1 for r in merged if r.get("status_code") == "200")
    print(f"Merged: {len(merged)} total, {live} live, {ok} HTTP 200")
    return 0


if __name__ == "__main__":
    sys.exit(main())
