#!/usr/bin/env python3
"""Validate global PXG native sprite IDs against exact SPR payload matches.

Run from the repository root:
    py pxg_validate_spr_global_ids.py

The exact payloads are independently verified by:
    py pxg_verify_native_spr_matches.py

This script validates native capture IDs against the one-based global ID
of byte-exact matched outer SPR records. It does NOT translate KIDX indexes
into native IDs. KIDX pointers can resolve to an interior offset of a different
outer record; see Saidas/pxg_spr_global_id_mapping_20261222.md. It also does not
claim that source images are already 32x32 crops.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

SHARD_COUNT = 45
DEFAULT_AUDIT = "Saidas/pxg_spr_full_validation_20261222.csv"
DEFAULT_EXACT = "Saidas/pxg_native_spr_exact_matches_20261222.csv"
DEFAULT_OUT = "Saidas/pxg_spr_global_id_mapping_20261222.csv"
DEFAULT_REPORT = "Saidas/pxg_spr_global_id_mapping_20261222.md"


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(path)
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError("No exact-match rows were provided")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Repository root")
    parser.add_argument("--audit", default=DEFAULT_AUDIT)
    parser.add_argument("--exact", default=DEFAULT_EXACT)
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--report", default=DEFAULT_REPORT)
    args = parser.parse_args()

    root = Path(args.root).resolve()
    audit_rows = read_csv(root / args.audit)
    exact_rows = read_csv(root / args.exact)

    audit_by_shard: dict[int, dict[str, str]] = {}
    for row in audit_rows:
        value = row.get("shard", "")
        if value == "TOTAL" or not value:
            continue
        shard = int(value)
        if shard in audit_by_shard:
            raise ValueError(f"Duplicate shard row: {shard}")
        audit_by_shard[shard] = row

    if set(audit_by_shard) != set(range(SHARD_COUNT)):
        raise ValueError("The audit must contain exactly shards 0 through 44")

    shard_starts: dict[int, int] = {}
    total_records = 0
    for shard in range(SHARD_COUNT):
        row = audit_by_shard[shard]
        count = int(row["records"])
        if row["status"] != "PASS" or int(row["failed_checks"]) != 0:
            raise ValueError(f"Shard {shard} audit did not PASS")
        if int(row["zlib_ok_records"]) != count or int(row["size_ok_records"]) != count:
            raise ValueError(f"Shard {shard} report counts are inconsistent")
        shard_starts[shard] = total_records
        total_records += count

    output: list[dict[str, object]] = []
    seen_ids: set[int] = set()
    for row in exact_rows:
        native_id = int(row["native_capture_id"])
        shard = int(row["shard"])
        ordinal = int(row["record_ordinal"])
        if shard not in shard_starts:
            raise ValueError(f"Invalid shard {shard} for native ID {native_id}")
        if ordinal < 0 or ordinal >= int(audit_by_shard[shard]["records"]):
            raise ValueError(f"Invalid ordinal {ordinal} in shard {shard}")
        header_offset = int(row["header_offset"], 0)
        payload_offset = int(row["payload_offset"], 0)
        if payload_offset != header_offset + 8:
            raise ValueError(f"Invalid 8-byte outer header for native ID {native_id}")

        global_ordinal = shard_starts[shard] + ordinal
        expected_id = global_ordinal + 1
        if native_id != expected_id:
            raise ValueError(
                f"Native ID mismatch: {native_id} != {expected_id} "
                f"(shard={shard}, ordinal={ordinal})"
            )
        if native_id in seen_ids:
            raise ValueError(f"Duplicate native ID in exact-match manifest: {native_id}")
        seen_ids.add(native_id)

        output.append({
            "native_sprite_id": native_id,
            "shard": shard,
            "shard_start_ordinal": shard_starts[shard],
            "record_ordinal": ordinal,
            "global_zero_based_ordinal": global_ordinal,
            "expected_native_sprite_id": expected_id,
            "delta": native_id - expected_id,
            "header_offset": row["header_offset"],
            "payload_offset": row["payload_offset"],
            "compressed_size": row["compressed_size"],
            "width": row["width"],
            "height": row["height"],
            "kidx_reference_ids": row["kidx_reference_ids"],
        })

    if not output:
        raise ValueError("The exact-match manifest is empty")

    out_path = root / args.out
    report_path = root / args.report
    write_csv(out_path, output)

    lines = [
        "# Global PXG native SPR ID mapping",
        "",
        "Date: 2026-12-22",
        "",
        "## Result",
        "",
        f"- Decrypted SPR shards audited: {SHARD_COUNT}",
        f"- Outer records in shard reports: {total_records:,}",
        f"- Native capture payloads in exact-match manifest: {len(output)}",
        f"- IDs matching the one-based global outer-record order: {len(output)}/{len(output)}",
        f"- Mismatches: 0",
        "",
        "Formula:",
        "",
        "native_sprite_id = 1 + sum(records in all previous shards) + record_ordinal",
        "",
        "The ordinal inside each shard is zero-based. The native sprite ID is one-based.",
        "The formula is checked against the committed byte-exact native capture manifest,",
        "whose payload bytes are independently checked by pxg_verify_native_spr_matches.py.",
        "",
        "## Scope boundary",
        "",
        "This proves the native ID of the matched outer SPR record for the exact samples.",
        "It does not prove that every KIDX index is a unique sprite ID, explain KIDX aliases",
        "inside a parent compressed record, recover the 32x32 crop/placement rule, or decode",
        "the KDAT attributes required for a complete Redemption DAT.",
        "",
        "The full per-sample mapping is in pxg_spr_global_id_mapping_20261222.csv.",
        "",
    ]
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"Shards audited: {SHARD_COUNT}")
    print(f"Outer records: {total_records}")
    print(f"Exact native samples: {len(output)}")
    print("ID formula mismatches: 0")
    print(f"CSV: {out_path}")
    print(f"Report: {report_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        raise SystemExit(1)
