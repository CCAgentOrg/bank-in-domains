#!/usr/bin/env python3
"""Build release dataset formats from the master CSV.

The README promises CSV/JSONL/SQLite/Parquet release assets (the
manual 2026.06 release had all four), but release.yml only attached
CSVs. This script generates the missing formats so weekly releases
match the docs.

Usage:
    python3 scripts/build_release_formats.py \
        --csv data/bank_domains_status.csv \
        --out-dir /tmp/release-assets --stem bank-domains-2026.12.2 \
        [--formats csv,jsonl,sqlite,parquet]

Parquet needs pyarrow (`pip install pyarrow`); the other formats use
only the standard library. Values are kept as the CSV's strings
("True"/"False", "" for missing) in every format for fidelity.
"""
import argparse
import csv
import json
import sqlite3
import sys
from pathlib import Path

TABLE = "bank_domains"


def load_rows(csv_path: Path) -> tuple[list[str], list[dict]]:
    with open(csv_path, newline="") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def write_csv_copy(fieldnames, rows, out: Path) -> None:
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def write_jsonl(rows, out: Path) -> None:
    with open(out, "w") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_sqlite(fieldnames, rows, out: Path) -> None:
    if out.exists():
        out.unlink()
    con = sqlite3.connect(out)
    try:
        cols = ", ".join(f'"{c}" TEXT' for c in fieldnames)
        con.execute(f'CREATE TABLE "{TABLE}" ({cols})')
        placeholders = ", ".join("?" * len(fieldnames))
        con.executemany(
            f'INSERT INTO "{TABLE}" VALUES ({placeholders})',
            ([r.get(c, "") for c in fieldnames] for r in rows),
        )
        con.commit()
    finally:
        con.close()


def write_parquet(fieldnames, rows, out: Path) -> None:
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as e:
        raise SystemExit(
            "parquet format requires pyarrow: pip install pyarrow") from e
    columns = {c: [r.get(c, "") for r in rows] for c in fieldnames}
    table = pa.table(columns)
    pq.write_table(table, out)


WRITERS = {
    "csv": lambda fields, rows, out: write_csv_copy(fields, rows, out),
    "jsonl": lambda fields, rows, out: write_jsonl(rows, out),
    "sqlite": write_sqlite,
    "parquet": write_parquet,
}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--stem", required=True,
                   help="Output basename stem, e.g. bank-domains-2026.12.2")
    p.add_argument("--formats", default="csv,jsonl,sqlite,parquet")
    args = p.parse_args()

    fieldnames, rows = load_rows(args.csv)
    if not fieldnames:
        print(f"No header in {args.csv}", file=sys.stderr)
        return 1
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for fmt in [f.strip() for f in args.formats.split(",") if f.strip()]:
        if fmt not in WRITERS:
            print(f"Unknown format: {fmt}", file=sys.stderr)
            return 1
        out = args.out_dir / f"{args.stem}.{fmt}"
        WRITERS[fmt](fieldnames, rows, out)
        print(f"Wrote {out} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
