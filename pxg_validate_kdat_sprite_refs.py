#!/usr/bin/env python3
"""Validate the detected 8-byte KDAT sprite-reference entries.

Run from the repository root:
    py pxg_validate_kdat_sprite_refs.py
"""
from __future__ import annotations

import csv
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CANDIDATES = ROOT / "Saidas/pxg_kdat_sprite_ref_8byte_candidates.csv"
RECORDS = ROOT / "Saidas/pxg_kdat_record_dump/kdat_records.csv"
MAPPING = ROOT / "Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv"
MANIFEST_OUT = ROOT / "Saidas/pxg_kdat_sprite_reference_manifest_20261222.csv"
OBJECTS_OUT = ROOT / "Saidas/pxg_kdat_sprite_object_summary_20261222.csv"


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(path)
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, object]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    candidates = read_csv(CANDIDATES)
    records = {row["index"]: row for row in read_csv(RECORDS)}
    mappings = {row["kidx_index"]: row for row in read_csv(MAPPING)}

    manifest_fields = [
        "object_index", "kdat_record_index", "segment_relative_offset",
        "record_local_offset", "field_u16_a", "sprite_kidx_u24", "flags_byte",
        "field_u16_b", "shard", "outer_ordinal", "outer_header_offset",
        "delta_payload", "outer_compressed_size", "parent_image_width",
        "parent_image_height", "mapping_status", "object_strings",
    ]
    manifest: list[dict[str, object]] = []
    objects: dict[str, dict[str, object]] = defaultdict(lambda: {
        "kdat_record_index": "", "record_size": "", "object_strings": "",
        "sprite_ref_rows": 0, "kidx": set(), "pairs": set(),
        "nonzero_flags": 0, "min_a": None, "max_a": None,
        "min_b": None, "max_b": None,
    })

    failures = 0
    flags_nonzero = 0

    for row in candidates:
        kidx = row["sprite_kidx_u24"]
        target = mappings.get(kidx)
        record = records.get(row["kdat_record_index"])
        valid = bool(target) and all([
            target["status"] == "MATCH",
            int(target["shard"]) == int(row["shard"]),
            int(target["ordinal"]) == int(row["outer_ordinal"]),
            int(target["delta_payload"]) == int(row["delta_payload"]),
            int(target["record_size"]) == int(row["outer_compressed_size"]),
            int(target["width"]) == int(row["width"]),
            int(target["height"]) == int(row["height"]),
        ])
        if not valid:
            failures += 1
        if int(row["flags_byte"]) != 0:
            flags_nonzero += 1

        manifest.append({
            "object_index": row["object_index"],
            "kdat_record_index": row["kdat_record_index"],
            "segment_relative_offset": row["segment_relative_offset"],
            "record_local_offset": row["record_absolute_offset"],
            "field_u16_a": row["x_u16"],
            "sprite_kidx_u24": kidx,
            "flags_byte": row["flags_byte"],
            "field_u16_b": row["y_u16"],
            "shard": row["shard"],
            "outer_ordinal": row["outer_ordinal"],
            "outer_header_offset": row["outer_header_offset"],
            "delta_payload": row["delta_payload"],
            "outer_compressed_size": row["outer_compressed_size"],
            "parent_image_width": row["width"],
            "parent_image_height": row["height"],
            "mapping_status": "VERIFIED" if valid else "MISMATCH",
            "object_strings": record["strings"] if record else "",
        })

        obj = objects[row["object_index"]]
        obj["kdat_record_index"] = row["kdat_record_index"]
        obj["record_size"] = record["size"] if record else ""
        obj["object_strings"] = record["strings"] if record else ""
        obj["sprite_ref_rows"] = int(obj["sprite_ref_rows"]) + 1
        obj["kidx"].add(kidx)
        obj["pairs"].add((int(row["x_u16"]), int(row["y_u16"])))
        obj["nonzero_flags"] = int(obj["nonzero_flags"]) + (int(row["flags_byte"]) != 0)
        for key, value in [
            ("min_a", int(row["x_u16"])), ("max_a", int(row["x_u16"])),
            ("min_b", int(row["y_u16"])), ("max_b", int(row["y_u16"])),
        ]:
            current = obj[key]
            if current is None:
                obj[key] = value
            elif key.startswith("min"):
                obj[key] = min(int(current), value)
            else:
                obj[key] = max(int(current), value)

    object_rows = []
    for object_index, obj in objects.items():
        object_rows.append({
            "object_index": object_index,
            "kdat_record_index": obj["kdat_record_index"],
            "record_size": obj["record_size"],
            "object_strings": obj["object_strings"],
            "sprite_ref_rows": obj["sprite_ref_rows"],
            "unique_kidx_indices": len(obj["kidx"]),
            "unique_u16_pairs": len(obj["pairs"]),
            "nonzero_flags": obj["nonzero_flags"],
            "field_u16_a_min": obj["min_a"],
            "field_u16_a_max": obj["max_a"],
            "field_u16_b_min": obj["min_b"],
            "field_u16_b_max": obj["max_b"],
        })
    object_rows.sort(key=lambda row: int(row["sprite_ref_rows"]), reverse=True)

    object_fields = [
        "object_index", "kdat_record_index", "record_size", "object_strings",
        "sprite_ref_rows", "unique_kidx_indices", "unique_u16_pairs",
        "nonzero_flags", "field_u16_a_min", "field_u16_a_max",
        "field_u16_b_min", "field_u16_b_max",
    ]
    write_csv(MANIFEST_OUT, manifest, manifest_fields)
    write_csv(OBJECTS_OUT, object_rows, object_fields)

    distinct_kidx = len({row["sprite_kidx_u24"] for row in candidates})
    print(f"Candidate entries: {len(candidates)}")
    print(f"Object indices: {len(objects)}")
    print(f"Distinct KIDX indices: {distinct_kidx}")
    print(f"Mapping mismatches: {failures}")
    print(f"Nonzero flags bytes: {flags_nonzero}")
    print(f"Manifest: {MANIFEST_OUT}")
    print(f"Object summary: {OBJECTS_OUT}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
