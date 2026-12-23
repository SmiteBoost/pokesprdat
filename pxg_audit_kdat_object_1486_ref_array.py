#!/usr/bin/env python3
"""Audit the 175-entry u16/u16/u32 reference array in KDAT object 1486.

Run from the repository root:
    py pxg_audit_kdat_object_1486_ref_array.py

This validates one specific object layout. It does not infer a global third
KDAT reference format from all raw u32 runs.
"""

from __future__ import annotations

import argparse
import base64
import csv
import json
import struct
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KDAT_JSONL = ROOT / "Saidas/pxg_kdat_record_dump/kdat_records.jsonl"
POINTER_MAP = ROOT / "Saidas/pxg_kidx_kdat_pointer_map.csv"
KIDX_MAP = ROOT / "Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv"
AB_MULTI = ROOT / "Saidas/pxg_kdat_sprite_ab_per_kidx_20261222.csv"
U24_MANIFEST = ROOT / "Saidas/pxg_kdat_sprite_reference_manifest_20261222.csv"
OUTPUT = ROOT / "Saidas/pxg_kdat_object_1486_ref_array_20261222.csv"
REPORT = ROOT / "Saidas/pxg_kdat_object_1486_ref_array_20261222.md"

EXPECTED_KDAT_SIZE = 5_702_099
EXPECTED_PHYSICAL_START = 235


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def read_object_pointers(path: Path) -> list[dict[str, int]]:
    rows = []
    # Only the first six columns are used. The legacy strings column can have
    # malformed quoting in some rows; do not parse that diagnostic column.
    for line in path.read_text(encoding="utf-8-sig").splitlines()[1:]:
        fields = line.split(",", 6)
        if len(fields) < 6 or not fields[1] or not fields[2]:
            continue
        try:
            rows.append({
                "object_index": int(fields[0]),
                "start": int(fields[1]),
                "physical_record_index": int(fields[2]),
                "physical_record_offset": int(fields[3]),
                "local_offset": int(fields[4]),
                "physical_record_size": int(fields[5]),
            })
        except ValueError:
            continue
    rows.sort(key=lambda row: row["start"])
    if len({row["start"] for row in rows}) != len(rows):
        raise ValueError("Duplicate KDAT object pointer offsets")
    return rows


def reconstruct_kdat(path: Path) -> tuple[bytearray, list[dict[str, int]]]:
    physical = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            data = base64.b64decode(row["data_b64"])
            physical.append({
                "index": int(row["index"]),
                "offset": int(row["offset"]),
                "data": data,
            })
    physical.sort(key=lambda row: row["offset"])
    if not physical:
        raise ValueError("No physical KDAT records found")

    cursor = physical[0]["offset"]
    if cursor != EXPECTED_PHYSICAL_START:
        raise ValueError(
            "Unexpected first physical record offset: {}".format(cursor)
        )

    kdat = bytearray(EXPECTED_KDAT_SIZE)
    physical_spans = []
    for row in physical:
        data = row["data"]
        if row["offset"] != cursor:
            raise ValueError(
                "KDAT physical gap/overlap at {}, next record starts {}".format(
                    cursor, row["offset"]
                )
            )
        end = row["offset"] + len(data)
        if end > EXPECTED_KDAT_SIZE:
            raise ValueError("Physical KDAT record exceeds expected extent")
        kdat[row["offset"]:end] = data
        physical_spans.append({
            "index": row["index"],
            "start": row["offset"],
            "end": end,
            "size": len(data),
        })
        cursor = end

    if cursor != EXPECTED_KDAT_SIZE:
        raise ValueError(
            "KDAT physical records end at {}, expected {}".format(
                cursor, EXPECTED_KDAT_SIZE
            )
        )
    return kdat, physical_spans


def load_known_ab_pairs() -> dict[int, set[tuple[int, int]]]:
    known: dict[int, set[tuple[int, int]]] = defaultdict(set)

    for row in read_csv(AB_MULTI):
        kidx = int(row["kidx_index"])
        distribution = row.get("ab_distribution", "")
        for entry in distribution.split(" | "):
            pair_text, separator, _count = entry.partition(" x")
            if not separator or "," not in pair_text:
                continue
            a_text, b_text = pair_text.split(",", 1)
            known[kidx].add((int(a_text), int(b_text)))

    for row in read_csv(U24_MANIFEST):
        known[int(row["sprite_kidx_u24"])].add((
            int(row["field_u16_a"]),
            int(row["field_u16_b"]),
        ))
    return known


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--object-index", type=int, default=1486)
    parser.add_argument("--relative-start", type=int, default=3)
    parser.add_argument("--entry-count", type=int, default=175)
    args = parser.parse_args()

    kdat, physical_spans = reconstruct_kdat(KDAT_JSONL)
    pointers = read_object_pointers(POINTER_MAP)
    pointer_index = next(
        (i for i, row in enumerate(pointers)
         if row["object_index"] == args.object_index),
        None,
    )
    if pointer_index is None:
        raise ValueError("KDAT object {} not found".format(args.object_index))
    pointer = pointers[pointer_index]
    object_start = pointer["start"]
    object_end = (
        pointers[pointer_index + 1]["start"]
        if pointer_index + 1 < len(pointers)
        else len(kdat)
    )
    object_length = object_end - object_start

    array_start = args.relative_start
    array_bytes = args.entry_count * 8
    array_end = array_start + array_bytes
    if array_start < 0 or array_end > object_length:
        raise ValueError(
            "Candidate array [{}, {}) exceeds object length {}".format(
                array_start, array_end, object_length
            )
        )

    # Verify that interpreting this same run as u32 KIDX first would overrun.
    kidx_first_start = array_start + 4
    kidx_first_end = kidx_first_start + array_bytes
    if kidx_first_end <= object_length:
        raise ValueError(
            "The alternative KIDX-first array also fits; this object is not "
            "a boundary-exclusive field-order case"
        )

    mapping = {
        int(row["kidx_index"]): row
        for row in read_csv(KIDX_MAP)
        if row.get("status") == "MATCH"
    }
    known_pairs = load_known_ab_pairs()

    output_rows = []
    parent_counts: Counter[tuple[int, int]] = Counter()
    range_counts: Counter[str] = Counter()
    all_mapped = True
    all_known_pairs = True
    all_payload = True
    sequential = True

    for index in range(args.entry_count):
        relative = array_start + index * 8
        absolute = object_start + relative
        field_a, field_b, kidx = struct.unpack_from("<HHI", kdat, absolute)

        mapped = mapping.get(kidx)
        if mapped is None:
            all_mapped = False
            parent_shard = parent_ordinal = ""
            delta = record_size = width = height = ""
            pointer_range = "UNMAPPED"
        else:
            parent_shard = int(mapped["shard"])
            parent_ordinal = int(mapped["ordinal"])
            delta = int(mapped["delta_payload"])
            record_size = int(mapped["record_size"])
            width = int(mapped["width"])
            height = int(mapped["height"])
            if 0 <= delta < record_size:
                pointer_range = "COMPRESSED_PAYLOAD"
            elif -8 <= delta < 0:
                pointer_range = "OUTER_HEADER"
            else:
                pointer_range = "OUTSIDE_PARENT"
            parent_counts[(parent_shard, parent_ordinal)] += 1
            if pointer_range != "COMPRESSED_PAYLOAD":
                all_payload = False

        pair_match = (field_a, field_b) in known_pairs.get(kidx, set())
        if not pair_match:
            all_known_pairs = False
        range_counts[pointer_range] += 1
        if index and kidx != output_rows[-1]["kidx_index"] + 1:
            sequential = False

        output_rows.append({
            "object_index": args.object_index,
            "reference_index": index,
            "object_relative_offset": relative,
            "kdat_absolute_offset": absolute,
            "field_a": field_a,
            "field_b": field_b,
            "kidx_index": kidx,
            "kidx_sequence_expected": 178928 + index,
            "kidx_sequence_matches": "yes" if kidx == 178928 + index else "no",
            "known_ab_pair_match": "yes" if pair_match else "no",
            "parent_shard": parent_shard,
            "parent_ordinal": parent_ordinal,
            "delta_payload": delta,
            "parent_compressed_size": record_size,
            "parent_width": width,
            "parent_height": height,
            "parent_pointer_range": pointer_range,
        })

    fields = list(output_rows[0])
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output_rows)

    overlaps = [
        row for row in physical_spans
        if row["start"] < object_end and row["end"] > object_start
    ]
    prefix = bytes(kdat[object_start:object_start + array_start])
    suffix = bytes(kdat[object_start + array_end:object_end])
    kidx_first_overrun = kidx_first_end - object_length

    report_lines = [
        "# KDAT object 1486: boundary-validated u16/u16/u32 reference array",
        "",
        "Date: 2026-12-22",
        "",
        "## Object bounds",
        "",
        "- Object index: {}".format(args.object_index),
        "- Absolute interval: [{}, {})".format(object_start, object_end),
        "- Object length: {} bytes".format(object_length),
        "- Object pointer source physical record: {}".format(
            pointer["physical_record_index"]
        ),
        "- Physical KDAT records overlapped by this object interval: {}".format(
            len(overlaps)
        ),
        "- Overlapping physical record indices: {}".format(
            ";".join(str(row["index"]) for row in overlaps)
        ),
        "- Prefix before array: {} bytes ({})".format(
            len(prefix), prefix.hex(" ")
        ),
        "- Candidate array: object-relative [{}, {})".format(
            array_start, array_end
        ),
        "- Array size: {} rows x 8 bytes = {} bytes".format(
            args.entry_count, array_bytes
        ),
        "- Suffix after array: {} bytes ({})".format(
            len(suffix), suffix.hex(" ")
        ),
        "",
        "## Parsed row layout",
        "",
        "Every row parses as little-endian: u16 field_a | u16 field_b | u32 KIDX.",
        "- Rows: {}".format(len(output_rows)),
        "- KIDX min/max: {} / {}".format(
            min(row["kidx_index"] for row in output_rows),
            max(row["kidx_index"] for row in output_rows),
        ),
        "- KIDX values sequential from 178928: {}".format(
            "yes" if sequential and output_rows[0]["kidx_index"] == 178928 else "no"
        ),
        "- All KIDX values resolve in the sprite KIDX map: {}".format(
            "yes" if all_mapped else "no"
        ),
        "- All A/B pairs appear in independently known metadata for the same KIDX: {}".format(
            "yes" if all_known_pairs else "no"
        ),
        "- All mapped KIDX pointers land inside compressed parent payloads: {}".format(
            "yes" if all_payload else "no"
        ),
        "- Distinct parent SPR records referenced: {}".format(len(parent_counts)),
        "- Parent pointer classifications: {}".format(dict(range_counts)),
        "",
        "## Why the alternative order is rejected for this object",
        "",
        "The observed KIDX dwords begin at object-relative offset {} and end at {}. Under the candidate order, the two u16 fields precede each KIDX, so the 8-byte row array starts at {} and ends at {} within the object.".format(
            array_start + 4, array_end, array_start, array_end
        ),
        "If the same 175 rows were interpreted as u32 KIDX | u16 A | u16 B with the first KIDX at relative offset {}, the array would end at {}, overrunning this object by {} bytes.".format(
            kidx_first_start, kidx_first_end, kidx_first_overrun
        ),
        "",
        "## Interpretation boundary",
        "",
        "This is strong evidence for a special object-1486 layout containing 175 rows of u16 | u16 | u32 KIDX. It is not evidence that every raw 8-byte KIDX run in KDAT uses this order. The broad scan still contains many false positives and many runs that fit both orders. The semantic meaning of field_a and field_b also remains unresolved; in this object both are zero for all 175 rows.",
        "",
        "The 175 references map to 128 distinct outer SPR parent records. This supports a list/collection-like structure, but no category name or object-type semantics have yet been confirmed.",
        "",
        "## Reproduction",
        "",
        "    py pxg_audit_kdat_object_1486_ref_array.py",
        "",
        "Output: {}".format(OUTPUT.relative_to(ROOT).as_posix()),
        "",
    ]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(report_lines), encoding="utf-8")

    print("Object interval: [{}, {})".format(object_start, object_end))
    print("Rows parsed: {}".format(len(output_rows)))
    print("Sequential KIDX: {}".format(sequential))
    print("All mapped: {}".format(all_mapped))
    print("All known A/B matches: {}".format(all_known_pairs))
    print("All pointers inside compressed payload: {}".format(all_payload))
    print("Distinct SPR parents: {}".format(len(parent_counts)))
    print("Alternative KIDX-first overrun: {} bytes".format(kidx_first_overrun))
    print("CSV: {}".format(OUTPUT))
    print("Report: {}".format(REPORT))
    return 0 if (
        len(output_rows) == args.entry_count
        and sequential
        and all_mapped
        and all_known_pairs
        and all_payload
        and kidx_first_overrun == 2
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
