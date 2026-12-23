#!/usr/bin/env python3
"""Export accepted KDAT frame-group references and their SPR parent mappings.

Run from the repository root:
    py pxg_export_kdat_kidx_reference_usage.py

The exporter rebuilds the KDAT byte image from the physical record JSONL,
follows KDAT object pointers, accepts only structurally valid FF FF groups,
and writes a flattened KDAT -> KIDX -> SPR-parent table in numbered parts.
"""

from __future__ import annotations

import argparse
import base64
import csv
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEFAULT_RECORDS = "Saidas/pxg_kdat_record_dump/kdat_records.jsonl"
DEFAULT_POINTERS = "Saidas/pxg_kidx_kdat_pointer_map.csv"
DEFAULT_KIDX_MAP = "Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv"
DEFAULT_OUTPUT_DIR = "Saidas"
DEFAULT_PREFIX = "pxg_kdat_kidx_reference_usage_part"
DEFAULT_REPORT = "Saidas/pxg_kdat_kidx_reference_usage_20261222.md"
FIELDS = [
    "object_index", "kdat_record_index", "object_label_sample",
    "object_start", "object_end", "group_marker_offset", "group_absolute_marker",
    "group_width", "group_height", "group_real_size", "layers", "pattern_x",
    "pattern_y", "pattern_z", "animation_phases", "group_reference_count",
    "reference_index", "kidx_index", "field_a", "field_b",
    "kdat_reference_absolute_offset", "kdat_reference_object_offset",
    "parent_shard", "parent_ordinal", "parent_delta_payload",
    "parent_compressed_size", "parent_width", "parent_height",
    "parent_pointer_range",
]


def read_pointers(path: Path) -> list[dict[str, object]]:
    rows = []
    for line in path.read_text(encoding="utf-8-sig").splitlines()[1:]:
        fields = line.split(",", 6)
        if len(fields) < 3 or not fields[1].strip() or not fields[2].strip():
            continue
        try:
            object_id = int(fields[0])
            start = int(fields[1])
            record_id = int(fields[2])
        except ValueError:
            continue
        labels = fields[6] if len(fields) > 6 else ""
        labels = " ".join(labels.replace('"', "").split())[:140]
        rows.append({
            "object": object_id,
            "start": start,
            "record": record_id,
            "labels": labels,
        })
    rows.sort(key=lambda row: int(row["start"]))
    starts = [int(row["start"]) for row in rows]
    if not rows:
        raise ValueError("No mapped KDAT object pointers were loaded")
    if len(starts) != len(set(starts)):
        raise ValueError("Duplicate mapped KDAT object pointer offsets")
    return rows


def read_records(path: Path) -> tuple[bytearray, int]:
    records = []
    kdat_end = 0
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            offset = int(row["offset"])
            data = base64.b64decode(row["data_b64"], validate=True)
            records.append((offset, data))
            kdat_end = max(kdat_end, offset + len(data))
    if not records or kdat_end <= 0:
        raise ValueError("No KDAT physical record data was loaded")

    kdat = bytearray(kdat_end)
    occupied = bytearray(kdat_end)
    for offset, data in records:
        end = offset + len(data)
        if offset < 0 or end > kdat_end:
            raise ValueError("Invalid physical KDAT record bounds")
        if any(occupied[offset:end]):
            raise ValueError("Overlapping physical KDAT record ranges")
        kdat[offset:end] = data
        occupied[offset:end] = b"\x01" * len(data)
    if not all(occupied):
        raise ValueError(
            "Gap in reconstructed KDAT at absolute offset {}".format(occupied.find(0))
        )
    return kdat, len(records)


def read_valid_kidx(path: Path) -> dict[int, dict[str, str]]:
    result = {}
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            index = int(row["kidx_index"])
            if 2967 <= index < 294904 and row["status"] == "MATCH":
                result[index] = row
    if not result:
        raise ValueError("No valid sprite KIDX rows were loaded")
    return result


def classify_pointer(delta: int, compressed_size: int) -> str:
    if 0 <= delta < compressed_size:
        return "COMPRESSED_PAYLOAD"
    if -8 <= delta < 0:
        return "OUTER_HEADER"
    return "OUTSIDE_PARENT"


def scan_groups(kdat, pointers, kidx_map):
    rows = []
    used_kidx = set()
    use_counts = Counter()
    group_sizes = Counter()
    objects_with_groups = set()
    invalid_candidates = 0
    overflow_candidates = 0
    kdat_end = len(kdat)

    for object_pos, pointer in enumerate(pointers):
        object_id = int(pointer["object"])
        object_start = int(pointer["start"])
        object_end = (
            int(pointers[object_pos + 1]["start"])
            if object_pos + 1 < len(pointers) else kdat_end
        )
        if object_start < 0 or object_end > kdat_end or object_end <= object_start:
            raise ValueError("Invalid KDAT object interval: {}".format(object_id))

        marker = object_start
        while marker + 8 < object_end:
            if kdat[marker] != 0xFF or kdat[marker + 1] != 0xFF:
                marker += 1
                continue

            width = kdat[marker + 2]
            height = kdat[marker + 3]
            nonunit = width > 1 or height > 1
            descriptor_length = 8 if nonunit else 7
            descriptor = kdat[marker + 2:marker + 2 + descriptor_length]
            if len(descriptor) != descriptor_length:
                marker += 1
                continue

            real_size = descriptor[2] if nonunit else ""
            tail = descriptor[3:8] if nonunit else descriptor[2:7]
            layers, pattern_x, pattern_y, pattern_z, animation_phases = tail
            count = (
                width * height * layers * pattern_x *
                pattern_y * pattern_z * animation_phases
            )
            if count < 1 or count > 4096:
                overflow_candidates += 1
                marker += 1
                continue

            references_start = marker + 2 + descriptor_length
            references_end = references_start + count * 8
            if references_end > object_end:
                marker += 1
                continue

            entries = []
            valid = True
            for position in range(references_start, references_end, 8):
                sprite_kidx = int.from_bytes(kdat[position:position + 4], "little")
                field_a = int.from_bytes(kdat[position + 4:position + 6], "little")
                field_b = int.from_bytes(kdat[position + 6:position + 8], "little")
                mapping = kidx_map.get(sprite_kidx)
                if mapping is None:
                    valid = False
                    break
                entries.append((sprite_kidx, field_a, field_b, position, mapping))

            if not valid:
                invalid_candidates += 1
                marker += 1
                continue

            objects_with_groups.add(object_id)
            group_sizes[count] += 1
            for reference_index, entry in enumerate(entries):
                sprite_kidx, field_a, field_b, position, mapping = entry
                delta = int(mapping["delta_payload"])
                compressed_size = int(mapping["record_size"])
                rows.append({
                    "object_index": object_id,
                    "kdat_record_index": pointer["record"],
                    "object_label_sample": pointer["labels"],
                    "object_start": object_start,
                    "object_end": object_end,
                    "group_marker_offset": marker - object_start,
                    "group_absolute_marker": marker,
                    "group_width": width,
                    "group_height": height,
                    "group_real_size": real_size,
                    "layers": layers,
                    "pattern_x": pattern_x,
                    "pattern_y": pattern_y,
                    "pattern_z": pattern_z,
                    "animation_phases": animation_phases,
                    "group_reference_count": count,
                    "reference_index": reference_index,
                    "kidx_index": sprite_kidx,
                    "field_a": field_a,
                    "field_b": field_b,
                    "kdat_reference_absolute_offset": position,
                    "kdat_reference_object_offset": position - object_start,
                    "parent_shard": mapping["shard"],
                    "parent_ordinal": mapping["ordinal"],
                    "parent_delta_payload": delta,
                    "parent_compressed_size": compressed_size,
                    "parent_width": mapping["width"],
                    "parent_height": mapping["height"],
                    "parent_pointer_range": classify_pointer(delta, compressed_size),
                })
                used_kidx.add(sprite_kidx)
                use_counts[sprite_kidx] += 1
            marker = references_end

    stats = {
        "accepted_groups": sum(group_sizes.values()),
        "flattened_references": len(rows),
        "objects_with_groups": len(objects_with_groups),
        "distinct_kidx_used": len(used_kidx),
        "kidx_repeated_in_groups": sum(1 for value in use_counts.values() if value > 1),
        "invalid_reference_candidates": invalid_candidates,
        "invalid_or_oversize_cardinality": overflow_candidates,
        "kidx_indices_in_mapping": len(kidx_map),
        "kidx_absent_from_accepted_groups": len(kidx_map) - len(used_kidx),
    }
    return rows, stats, group_sizes


def write_parts(rows, output_dir: Path, prefix: str, chunk_rows: int):
    if chunk_rows < 1:
        raise ValueError("--chunk-rows must be at least 1")
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for start in range(0, len(rows), chunk_rows):
        part_number = start // chunk_rows + 1
        path = output_dir / "{}{:02d}.csv".format(prefix, part_number)
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows[start:start + chunk_rows])
        paths.append(path)
    return paths


def write_report(path: Path, stats, part_paths, physical_records, kdat_bytes):
    lines = [
        "# Flattened KDAT-to-KIDX reference usage",
        "",
        "Generated by pxg_export_kdat_kidx_reference_usage.py.",
        "",
        "- Physical KDAT records: **{}**.".format(physical_records),
        "- Reconstructed KDAT bytes: **{}**.".format(kdat_bytes),
        "- Accepted groups: **{}**.".format(stats["accepted_groups"]),
        "- Flattened references: **{}**.".format(stats["flattened_references"]),
        "- Objects with accepted groups: **{}**.".format(stats["objects_with_groups"]),
        "- Distinct KIDX indices used: **{}**.".format(stats["distinct_kidx_used"]),
        "- KIDX mapping entries absent from accepted groups: **{}**.".format(
            stats["kidx_absent_from_accepted_groups"]
        ),
        "- KIDX indices referenced more than once: **{}**.".format(
            stats["kidx_repeated_in_groups"]
        ),
        "- Invalid-reference candidates: **{}**.".format(
            stats["invalid_reference_candidates"]
        ),
        "- Invalid/oversize cardinality candidates: **{}**.".format(
            stats["invalid_or_oversize_cardinality"]
        ),
        "",
        "## CSV parts",
        "",
    ]
    for part in part_paths:
        with part.open("r", newline="", encoding="utf-8") as handle:
            count = sum(1 for _ in csv.DictReader(handle))
        lines.append("- {}: {} data rows.".format(part.as_posix(), count))
    lines.extend([
        "",
        "## Interpretation boundary",
        "",
        "KIDX indices absent from accepted frame groups are not automatically",
        "unused; other KDAT structures may reference them. A pointer inside a",
        "compressed payload is not necessarily a standalone zlib stream, a",
        "sprite boundary, or a raw RGBA offset. Header pointers are labelled",
        "OUTER_HEADER and must not be treated as zlib bytes.",
        "",
    ])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", default=DEFAULT_RECORDS)
    parser.add_argument("--pointers", default=DEFAULT_POINTERS)
    parser.add_argument("--kidx-map", default=DEFAULT_KIDX_MAP)
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--prefix", default=DEFAULT_PREFIX)
    parser.add_argument("--chunk-rows", type=int, default=20000)
    parser.add_argument("--report", default=DEFAULT_REPORT)
    args = parser.parse_args()

    records_path = ROOT / args.records
    pointers_path = ROOT / args.pointers
    kidx_path = ROOT / args.kidx_map
    output_dir = ROOT / args.output_dir
    report_path = ROOT / args.report
    for path in (records_path, pointers_path, kidx_path):
        if not path.is_file():
            parser.error("Input file not found: {}".format(path))

    print("[1/4] Loading KDAT records...")
    kdat, physical_records = read_records(records_path)
    print("Physical records: {}".format(physical_records))
    print("KDAT bytes: {}".format(len(kdat)))

    print("[2/4] Loading pointer and KIDX maps...")
    pointers = read_pointers(pointers_path)
    kidx_map = read_valid_kidx(kidx_path)
    print("Object intervals: {}".format(len(pointers)))
    print("Valid sprite KIDX indices: {}".format(len(kidx_map)))

    print("[3/4] Scanning valid frame groups...")
    rows, stats, group_sizes = scan_groups(kdat, pointers, kidx_map)
    for key in (
        "accepted_groups", "flattened_references", "objects_with_groups",
        "distinct_kidx_used", "kidx_absent_from_accepted_groups",
        "kidx_repeated_in_groups", "invalid_reference_candidates",
        "invalid_or_oversize_cardinality",
    ):
        print("{}: {}".format(key, stats[key]))

    print("[4/4] Writing CSV parts and report...")
    parts = write_parts(rows, output_dir, args.prefix, args.chunk_rows)
    write_report(report_path, stats, parts, physical_records, len(kdat))
    for part in parts:
        print(part)
    print(report_path)

    expected = {
        "accepted_groups": 43321,
        "flattened_references": 113646,
        "objects_with_groups": 1709,
        "distinct_kidx_used": 74607,
    }
    mismatches = {
        key: (stats[key], value)
        for key, value in expected.items()
        if stats[key] != value
    }
    if mismatches:
        print("[WARNING] Baseline count mismatch: {}".format(mismatches))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
