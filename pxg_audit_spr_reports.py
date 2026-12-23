#!/usr/bin/env python3
"""Audit the 45 saved PXG SPR per-shard decompression reports.

This checks existing report CSVs. It does not re-inflate binary payloads.
Run from the repository root:
    py pxg_audit_spr_reports.py
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

SHARD_COUNT = 45
REPORT_TEMPLATE = "Saidas/pxg_sprite_decrypted/things{shard}_report.csv"
OUTPUT_DEFAULT = "Saidas/pxg_spr_full_validation_20261222.csv"
REQUIRED = {
    "ordinal",
    "width",
    "height",
    "expected_raw_size",
    "decoded_size",
    "zlib_ok",
    "size_ok",
    "error",
    "compressed_size",
}


def as_int(row: dict[str, str], name: str, path: Path, line: int) -> int:
    try:
        return int(row[name], 0)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"{path}:{line}: invalid integer field {name}") from exc


def audit_report(path: Path, shard: int) -> dict[str, int | str]:
    if not path.is_file():
        raise FileNotFoundError(path)

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = REQUIRED - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: missing columns: {', '.join(sorted(missing))}")

        records = 0
        zlib_ok = 0
        size_ok = 0
        decoded_bytes = 0
        failures = 0

        for line, row in enumerate(reader, start=2):
            records += 1
            ordinal = as_int(row, "ordinal", path, line)
            width = as_int(row, "width", path, line)
            height = as_int(row, "height", path, line)
            expected = as_int(row, "expected_raw_size", path, line)
            decoded = as_int(row, "decoded_size", path, line)
            compressed = as_int(row, "compressed_size", path, line)

            if row["zlib_ok"].strip().lower() == "true":
                zlib_ok += 1
            else:
                failures += 1

            if row["size_ok"].strip().lower() == "true":
                size_ok += 1
            else:
                failures += 1

            if width <= 0 or height <= 0 or compressed <= 0:
                failures += 1
            if expected != width * height * 4:
                failures += 1
            if decoded != expected:
                failures += 1
            if row["error"].strip():
                failures += 1
            if ordinal != records - 1:
                failures += 1

            decoded_bytes += decoded

    if records == 0:
        failures += 1

    return {
        "shard": str(shard),
        "records": records,
        "zlib_ok_records": zlib_ok,
        "size_ok_records": size_ok,
        "failed_checks": failures,
        "decoded_rgba_bytes": decoded_bytes,
        "status": "PASS" if failures == 0 else "FAIL",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Repository root directory")
    parser.add_argument("--out", default=OUTPUT_DEFAULT, help="Summary CSV output")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    out_path = root / args.out
    rows = []
    for shard in range(SHARD_COUNT):
        report = root / REPORT_TEMPLATE.format(shard=shard)
        rows.append(audit_report(report, shard))

    totals = {
        "shard": "TOTAL",
        "records": sum(int(row["records"]) for row in rows),
        "zlib_ok_records": sum(int(row["zlib_ok_records"]) for row in rows),
        "size_ok_records": sum(int(row["size_ok_records"]) for row in rows),
        "failed_checks": sum(int(row["failed_checks"]) for row in rows),
        "decoded_rgba_bytes": sum(int(row["decoded_rgba_bytes"]) for row in rows),
        "status": "PASS" if all(row["status"] == "PASS" for row in rows) else "FAIL",
    }
    rows.append(totals)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "shard", "records", "zlib_ok_records", "size_ok_records",
        "failed_checks", "decoded_rgba_bytes", "status",
    ]
    with out_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Shards audited: {SHARD_COUNT}")
    print(f"Outer records: {totals['records']}")
    print(f"Reported decoded RGBA bytes: {totals['decoded_rgba_bytes']}")
    print(f"Failed checks: {totals['failed_checks']}")
    print(f"Status: {totals['status']}")
    print(f"Summary: {out_path}")
    return 0 if totals["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
