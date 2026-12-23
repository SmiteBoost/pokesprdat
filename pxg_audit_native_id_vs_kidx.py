#!/usr/bin/env python3
"""Audit collisions between native SPR sprite IDs and KIDX indices.

This is a parent-record audit. It does not assume equal numeric values are
the same sprite and does not infer a universal conversion."""

from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LINKS = ROOT / "Saidas" / "pxg_native_capture_kdat_links_20261222.csv"
MAPPING = ROOT / "Saidas" / "pxg_kidx_all_shards_analysis" / "all_shards_mapping.csv"
OUTPUT = ROOT / "Saidas" / "pxg_native_id_kidx_collision_audit_20261222.csv"


def load_mapping(path: Path) -> dict[str, dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return {row["kidx_index"]: row for row in csv.DictReader(handle)}


def audit() -> list[dict[str, str]]:
    mapping = load_mapping(MAPPING)
    rows: list[dict[str, str]] = []
    with LINKS.open("r", newline="", encoding="utf-8-sig") as handle:
        for link in csv.DictReader(handle):
            native_id = link["native_sprite_id"]
            capture_shard = link["shard"]
            capture_ordinal = link["outer_record_ordinal"]
            ref_ids = [value for value in link["kidx_reference_ids"].split(";") if value]
            numeric_row = mapping.get(native_id)
            ref_rows = [(ref_id, mapping[ref_id]) for ref_id in ref_ids if ref_id in mapping]
            all_refs_match = bool(ref_rows) and all(
                row["shard"] == capture_shard and row["ordinal"] == capture_ordinal
                for _, row in ref_rows
            )
            any_ref_matches = any(
                row["shard"] == capture_shard and row["ordinal"] == capture_ordinal
                for _, row in ref_rows
            )
            numeric_same_parent = bool(
                numeric_row and numeric_row["shard"] == capture_shard
                and numeric_row["ordinal"] == capture_ordinal
            )
            if not ref_rows:
                verdict = "NO_COMPARABLE_KIDX_REFERENCE"
            elif numeric_same_parent and all_refs_match:
                verdict = "NUMERIC_ID_AND_REFERENCES_SHARE_CAPTURE_PARENT"
            elif not numeric_same_parent and all_refs_match:
                verdict = "CONFIRMED_NUMERIC_COLLISION"
            elif any_ref_matches:
                verdict = "PARTIAL_REFERENCE_PARENT_MATCH"
            else:
                verdict = "REFERENCE_PARENT_MISMATCH"
            rows.append({
                "native_sprite_id": native_id,
                "capture_parent_shard": capture_shard,
                "capture_parent_ordinal": capture_ordinal,
                "referenced_kidx_ids": ";".join(ref_ids),
                "referenced_kidx_parents": ";".join(
                    f"{ref_id}@{row['shard']}:{row['ordinal']}"
                    for ref_id, row in ref_rows
                ),
                "numeric_id_kidx_exists": "yes" if numeric_row else "no",
                "numeric_id_kidx_parent": (
                    f"{numeric_row['shard']}:{numeric_row['ordinal']}" if numeric_row else ""
                ),
                "numeric_id_kidx_delta": numeric_row["delta"] if numeric_row else "",
                "numeric_id_kidx_dimensions": (
                    f"{numeric_row['width']}x{numeric_row['height']}" if numeric_row else ""
                ),
                "references_match_capture_parent": "yes" if all_refs_match else "no",
                "verdict": verdict,
            })
    return rows


def main() -> int:
    rows = audit()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1
    print(f"Capture links audited: {len(rows)}")
    for verdict, count in sorted(counts.items()):
        print(f"{verdict}: {count}")
    print(f"Output: {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
