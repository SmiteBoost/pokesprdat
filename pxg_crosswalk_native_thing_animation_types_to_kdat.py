#!/usr/bin/env python3
"""Exact-byte crosswalk for runtime ThingAnimationTypes nodes and KDAT case 117."""

from __future__ import annotations

import argparse
import bisect
import csv
import hashlib
import json
import struct
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_NATIVE = ROOT / "Saidas/pxg_thingtype_frame_reference_analysis_20261224/parser_thingtype_candidates.csv"
DEFAULT_KDAT = ROOT / "Saidas/pxg_kdat_decrypted/things.kdat"
DEFAULT_SEGMENTS = ROOT / "Saidas/pxg_kdat_object_segments.csv"
DEFAULT_CANDIDATES = ROOT / "Saidas/pxg_kdat_native_item_id_candidate_crosswalk_20261223.csv"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_native_thing_animation_types_kdat_crosswalk_20261224.csv"
DEFAULT_SUMMARY = ROOT / "Saidas/pxg_native_thing_animation_types_kdat_crosswalk_summary_20261224.json"
TAG = 0x0075


def as_int(value: Any) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def build_payload(values: list[int], trailing_u16: int, flag_raw: int) -> bytes:
    if len(values) > 0xFFFF:
        raise ValueError("ThingAnimationTypes vector exceeds U16 count")
    if not 0 <= trailing_u16 <= 0xFFFF:
        raise ValueError("trailing U16 is out of range")
    if not 0 <= flag_raw <= 0xFF:
        raise ValueError("flag byte is out of range")
    return (
        TAG.to_bytes(2, "little")
        + len(values).to_bytes(2, "little")
        + (struct.pack("<{}I".format(len(values)), *values) if values else b"")
        + trailing_u16.to_bytes(2, "little")
        + flag_raw.to_bytes(1, "little")
    )


def find_all(data: bytes, payload: bytes) -> list[int]:
    offsets: list[int] = []
    position = 0
    while True:
        position = data.find(payload, position)
        if position < 0:
            return offsets
        offsets.append(position)
        position += 1


def load_segments(path: Path) -> tuple[list[tuple[int, int, int, int]], list[int]]:
    ranges: list[tuple[int, int, int, int]] = []
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            start = int(row["kdat_record_offset"]) + int(row["local_start"])
            end = int(row["kdat_record_offset"]) + int(row["local_end"])
            ranges.append((
                start, end,
                int(row["kidx_object_index"]),
                int(row["kdat_record_index"]),
            ))
    ranges.sort(key=lambda item: item[0])
    return ranges, [item[0] for item in ranges]


def find_segment(
    offset: int,
    record_end: int,
    ranges: list[tuple[int, int, int, int]],
    starts: list[int],
) -> dict[str, Any]:
    index = bisect.bisect_right(starts, offset) - 1
    if index < 0:
        return {"inside_segment": False}
    start, end, object_index, record_index = ranges[index]
    if not (start <= offset < end):
        return {"inside_segment": False}
    return {
        "inside_segment": record_end <= end,
        "object_index": object_index,
        "kdat_record_index": record_index,
        "segment_start": start,
        "segment_end": end,
        "segment_local_offset": offset - start,
        "bytes_remaining_after_record": end - record_end,
    }


def crosswalk(
    native_rows: list[dict[str, Any]],
    kdat_data: bytes,
    ranges: list[tuple[int, int, int, int]],
    starts: list[int],
    candidate_map: dict[int, dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    output: list[dict[str, Any]] = []
    skipped_absent = skipped_incomplete = 0
    for native in native_rows:
        if str(native.get("thing_animation_types_node_present", "")).lower() not in ("true", "1"):
            skipped_absent += 1
            continue
        values_text = native.get("thing_animation_types_values_json") or "[]"
        try:
            values = json.loads(values_text)
        except json.JSONDecodeError:
            skipped_incomplete += 1
            continue
        count = as_int(native.get("thing_animation_types_count"))
        trailing = as_int(native.get("thing_animation_types_trailing_u16"))
        flag = as_int(native.get("thing_animation_types_flag_raw"))
        truncated = str(native.get("thing_animation_types_values_truncated", "")).lower() in ("true", "1")
        if not isinstance(values, list) or count is None or count != len(values):
            skipped_incomplete += 1
            continue
        if truncated or trailing is None or flag is None:
            skipped_incomplete += 1
            continue
        try:
            payload = build_payload([int(value) for value in values], trailing & 0xFFFF, flag)
        except (ValueError, TypeError):
            skipped_incomplete += 1
            continue

        offsets = find_all(kdat_data, payload)
        matches: list[dict[str, Any]] = []
        for offset in offsets:
            segment = find_segment(
                offset, offset + len(payload), ranges, starts
            )
            matches.append({
                "absolute_offset": offset,
                "record_end_absolute": offset + len(payload),
                **segment,
            })
        object_indices = sorted({
            item["object_index"] for item in matches
            if item.get("inside_segment") and item.get("object_index") is not None
        })
        candidate_records = [candidate_map.get(index, {}) for index in object_indices]
        candidate_native_ids = [
            as_int(item.get("native_item_id_candidate")) for item in candidate_records
        ]
        candidate_server_ids = [
            as_int(item.get("candidate_new_server_id")) for item in candidate_records
        ]
        thingtype_id = as_int(native.get("thingtype_id"))
        category = native.get("category", "")
        candidate_object_matches = [
            object_indices[index]
            for index, candidate_id in enumerate(candidate_native_ids)
            if category == "Item" and candidate_id is not None and candidate_id == thingtype_id
        ]

        inside_matches = [item for item in matches if item.get("inside_segment")]
        if not offsets:
            match_type = "NO_EXACT_BYTE_MATCH"
        elif len(inside_matches) == 1 and len(offsets) == 1:
            match_type = "EXACT_UNIQUE_SEGMENT_MATCH"
        elif len(inside_matches) == 0 and len(offsets) == 1:
            match_type = "EXACT_UNIQUE_OFFSET_OUTSIDE_SEGMENT"
        elif len(object_indices) == 1 and len(inside_matches) > 1:
            match_type = "MULTIPLE_OFFSETS_SAME_OBJECT"
        elif len(candidate_object_matches) == 1:
            match_type = "CANDIDATE_ID_DISAMBIGUATED_OBJECT"
        else:
            match_type = "MULTIPLE_OBJECTS_OR_OFFSETS"
        if count == 0 and len(offsets) > 1:
            match_type = "EMPTY_VECTOR_AMBIGUOUS"

        output.append({
            "category": category,
            "thingtype_id": thingtype_id,
            "native_node_pointer": native.get("thing_animation_types_node_pointer"),
            "native_node_vtable": native.get("thing_animation_types_node_vtable"),
            "vector_count": count,
            "vector_values_json": json.dumps(values, separators=(",", ":")),
            "trailing_u16": trailing,
            "flag_raw": flag,
            "payload_length": len(payload),
            "payload_sha256": hashlib.sha256(payload).hexdigest(),
            "payload_hex": payload.hex(),
            "exact_offset_count": len(offsets),
            "inside_segment_match_count": len(inside_matches),
            "matched_object_indices_json": json.dumps(object_indices),
            "matched_offsets_json": json.dumps(matches, separators=(",", ":")),
            "candidate_native_item_ids_json": json.dumps(candidate_native_ids),
            "candidate_new_server_ids_json": json.dumps(candidate_server_ids),
            "candidate_id_match_object_indices_json": json.dumps(candidate_object_matches),
            "candidate_object_id_disambiguated": len(candidate_object_matches) == 1,
            "match_type": match_type,
        })

    counts = Counter(row["match_type"] for row in output)
    summary = {
        "status": "PASS",
        "native_ThingAnimationTypes_nodes_considered": len(output),
        "native_rows_skipped_absent": skipped_absent,
        "native_rows_skipped_incomplete_or_truncated": skipped_incomplete,
        "match_type_counts": dict(sorted(counts.items())),
        "exact_byte_match_count": sum(row["exact_offset_count"] > 0 for row in output),
        "unique_segment_match_count": sum(
            row["match_type"] == "EXACT_UNIQUE_SEGMENT_MATCH" for row in output
        ),
        "candidate_object_disambiguation_count": sum(
            row["candidate_object_id_disambiguated"] for row in output
        ),
        "interpretation_limits": [
            "The wire payload is derived from parser case 117: U16 tag 0x0075, U16 count, count U32 values, U16, U8 bool.",
            "A byte match is not accepted as an object mapping unless it lies fully inside a mapped physical KDAT object segment.",
            "Empty vectors can produce coincidental matches and are labeled ambiguous when repeated.",
            "Candidate Item-ID equality is reported separately and is not an assignment rule.",
            "No match may mean the native parser input is transformed/decompressed differently from the committed decrypted KDAT file.",
        ],
    }
    return summary, output


def self_test() -> None:
    values = [0x1234, 2967, 0xABCDEF01]
    payload = build_payload(values, 0x5678, 1)
    data = b"prefix" + payload + b"padding"
    offsets = find_all(data, payload)
    if offsets != [6]:
        raise AssertionError("case-117 exact payload search self-test failed")
    ranges = [(6, 6 + len(payload), 103, 8)]
    segment = find_segment(6, 6 + len(payload), ranges, [6])
    if not segment.get("inside_segment") or segment.get("object_index") != 103:
        raise AssertionError("case-117 physical segment mapping self-test failed")
    if build_payload([], 0, 0) != b"\x75\x00\x00\x00\x00\x00\x00":
        raise AssertionError("case-117 empty payload self-test failed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-csv", type=Path, default=DEFAULT_NATIVE)
    parser.add_argument("--kdat-file", type=Path, default=DEFAULT_KDAT)
    parser.add_argument("--segments-csv", type=Path, default=DEFAULT_SEGMENTS)
    parser.add_argument("--candidate-crosswalk-csv", type=Path, default=DEFAULT_CANDIDATES)
    parser.add_argument("--output-csv", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--summary-json", type=Path, default=DEFAULT_SUMMARY)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("native ThingAnimationTypes to KDAT exact-byte crosswalk self-test: PASS")
        return

    with args.native_csv.open("r", newline="", encoding="utf-8-sig") as handle:
        native_rows = list(csv.DictReader(handle))
    ranges, starts = load_segments(args.segments_csv)
    kdat_data = args.kdat_file.read_bytes()
    candidate_map: dict[int, dict[str, Any]] = {}
    with args.candidate_crosswalk_csv.open("r", newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            object_index = as_int(row.get("kidx_object_index"))
            if object_index is not None:
                candidate_map[object_index] = row

    summary, rows = crosswalk(native_rows, kdat_data, ranges, starts, candidate_map)
    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0]) if rows else [
        "category", "thingtype_id", "native_node_pointer", "native_node_vtable",
        "vector_count", "vector_values_json", "trailing_u16", "flag_raw",
        "payload_length", "payload_sha256", "payload_hex", "exact_offset_count",
        "inside_segment_match_count", "matched_object_indices_json",
        "matched_offsets_json", "candidate_native_item_ids_json",
        "candidate_new_server_ids_json", "candidate_id_match_object_indices_json",
        "candidate_object_id_disambiguated", "match_type",
    ]
    with args.output_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    args.summary_json.parent.mkdir(parents=True, exist_ok=True)
    args.summary_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
