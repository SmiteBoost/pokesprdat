#!/usr/bin/env python3
"""Audit KDAT case 117 / 0x0075 ThingAnimationTypes payload candidates."""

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
DEFAULT_MANIFEST = ROOT / "Saidas/pxg_kdat_true_group_gap_manifest_20261223.csv"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_kdat_case117_thing_animation_types_20261224.csv"
DEFAULT_REPORT = ROOT / "Saidas/pxg_kdat_case117_thing_animation_types_20261224.md"
DEFAULT_FULL_OUTPUT = ROOT / "Saidas/pxg_kdat_case117_thing_animation_types_full_file_20261224.csv"
DEFAULT_KDAT_FILE = ROOT / "Saidas/pxg_kdat_decrypted/things.kdat"
DEFAULT_SEGMENTS = ROOT / "Saidas/pxg_kdat_object_segments.csv"
TAG = 0x0075
MAX_VALUES = 4096


def u16(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset:offset + 2], "little")


def decode_case117(data: bytes, offset: int) -> dict[str, Any] | None:
    if offset < 0 or offset + 7 > len(data) or u16(data, offset) != TAG:
        return None
    count = u16(data, offset + 2)
    if count > MAX_VALUES:
        return None
    vector_start = offset + 4
    vector_end = vector_start + count * 4
    record_end = vector_end + 3
    if record_end > len(data):
        return None
    values = list(struct.unpack_from("<{}I".format(count), data, vector_start)) if count else []
    trailing_u16 = u16(data, vector_end)
    flag_raw = data[vector_end + 2]
    raw_values = data[vector_start:vector_end]
    return {
        "count": count,
        "u32_values": values,
        "trailing_u16": trailing_u16,
        "flag_raw": flag_raw,
        "flag_bool": int(flag_raw != 0),
        "vector_sha256": hashlib.sha256(raw_values).hexdigest(),
        "record_end": record_end,
    }


def self_test() -> int:
    values = (0x11223344, 0x55667788, 2967)
    record = (
        TAG.to_bytes(2, "little")
        + len(values).to_bytes(2, "little")
        + struct.pack("<3I", *values)
        + (0x1234).to_bytes(2, "little")
        + b"\x02"
    )
    decoded = decode_case117(record, 0)
    assert decoded is not None
    assert decoded["count"] == 3
    assert decoded["u32_values"] == list(values)
    assert decoded["trailing_u16"] == 0x1234
    assert decoded["flag_raw"] == 2 and decoded["flag_bool"] == 1
    assert decoded["record_end"] == len(record)
    assert decode_case117(record[:-1], 0) is None
    assert decode_case117(TAG.to_bytes(2, "little") + b"\xff\xff" + b"\x00" * 12, 0) is None
    print("Native ThingAnimationTypes case 117 self-test: PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--full-output", type=Path, default=DEFAULT_FULL_OUTPUT)
    parser.add_argument("--kdat-file", type=Path, default=DEFAULT_KDAT_FILE)
    parser.add_argument("--segments-csv", type=Path, default=DEFAULT_SEGMENTS)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()
    if args.self_test:
        return self_test()

    rows: list[dict[str, Any]] = []
    candidates = decoded = exact_tail = 0
    count_values: Counter[int] = Counter()
    trailing_u16_values: Counter[int] = Counter()
    flag_values: Counter[int] = Counter()
    vector_value_counts: Counter[int] = Counter()
    object_groups: set[tuple[int, int]] = set()
    with args.manifest.open("r", encoding="utf-8-sig", newline="") as handle:
        for group in csv.DictReader(handle):
            gap = bytes.fromhex(group.get("gap_hex", "")) if group.get("gap_hex") else b""
            object_index = int(group["object_index"])
            group_index = int(group["group_index_in_object"])
            for offset in range(max(0, len(gap) - 1)):
                if gap[offset:offset + 2] != TAG.to_bytes(2, "little"):
                    continue
                candidates += 1
                item = decode_case117(gap, offset)
                if item is None:
                    continue
                decoded += 1
                is_tail = item["record_end"] == len(gap)
                exact_tail += int(is_tail)
                count_values[item["count"]] += 1
                trailing_u16_values[item["trailing_u16"]] += 1
                flag_values[item["flag_raw"]] += 1
                vector_value_counts.update(item["u32_values"])
                object_groups.add((object_index, group_index))
                rows.append({
                    "object_index": object_index,
                    "kdat_record_index": group.get("kdat_record_index", ""),
                    "group_index_in_object": group_index,
                    "first_group": group.get("first_group", ""),
                    "marker_offset": group.get("marker_offset", ""),
                    "gap_length": len(gap),
                    "tag_offset_in_gap": offset,
                    "count_u16": item["count"],
                    "u32_values_json": json.dumps(item["u32_values"], separators=(",", ":")),
                    "u32_values_sha256": item["vector_sha256"],
                    "trailing_u16": item["trailing_u16"],
                    "flag_raw": item["flag_raw"],
                    "flag_bool": item["flag_bool"],
                    "record_end_at_gap_tail": int(is_tail),
                    "trailing_bytes_after_record": len(gap) - item["record_end"],
                })

    args.output.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0]) if rows else [
        "object_index", "kdat_record_index", "group_index_in_object",
        "tag_offset_in_gap", "count_u16", "u32_values_json",
        "trailing_u16", "flag_raw", "flag_bool",
    ]
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        "# KDAT case 117 / 0x0075 ThingAnimationTypes candidate audit",
        "",
        "Native parser case 117 reads U16 count, count times U32, U16, U8 normalized to bool.",
        "Expected payload after the U16 tag: 5 + 4*count bytes.",
        "",
        f"- Raw tag candidates: {candidates:,}",
        f"- Fully decoded candidates (count <= {MAX_VALUES}, record fits gap): {decoded:,}",
        f"- Records ending exactly at gap tail: {exact_tail:,}",
        f"- Distinct object/group pairs: {len(object_groups):,}",
        f"- Count distribution: {dict(sorted(count_values.items()))}",
        f"- Trailing U16 top values: {trailing_u16_values.most_common(30)}",
        f"- Final bool raw values: {dict(sorted(flag_values.items()))}",
        f"- Distinct U32 values: {len(vector_value_counts):,}",
        f"- Most common U32 values: {vector_value_counts.most_common(30)}",
        "",
        "Interpretation: this is a structural candidate audit. The U32 vector, trailing U16 and bool semantics remain unknown. Do not map this data to Animator, start phase, or production DAT attributes without consumer evidence.",
        "",
        "CSV: {}".format(args.output),
    ]
    full_rows: list[dict[str, Any]] = []
    full_tag_occurrences = full_decoded = 0
    full_within_segment = full_tail = full_bool01 = 0
    full_count_values: Counter[int] = Counter()
    full_flag_values: Counter[int] = Counter()
    full_u16_values: Counter[int] = Counter()
    segment_ranges: list[tuple[int, int, int, int]] = []
    with args.segments_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        for segment in csv.DictReader(handle):
            start = int(segment["kdat_record_offset"]) + int(segment["local_start"])
            end = int(segment["kdat_record_offset"]) + int(segment["local_end"])
            segment_ranges.append((
                start, end,
                int(segment["kidx_object_index"]),
                int(segment["kdat_record_index"]),
            ))
    segment_ranges.sort(key=lambda item: item[0])
    segment_starts = [item[0] for item in segment_ranges]
    kdat_data = args.kdat_file.read_bytes()
    tag_bytes = TAG.to_bytes(2, "little")
    search_offset = 0
    while True:
        position = kdat_data.find(tag_bytes, search_offset)
        if position < 0:
            break
        full_tag_occurrences += 1
        item = decode_case117(kdat_data, position)
        if item is not None:
            full_decoded += 1
            range_index = bisect.bisect_right(segment_starts, position) - 1
            segment = segment_ranges[range_index] if range_index >= 0 else None
            if segment and segment[0] <= position < segment[1]:
                segment_start, segment_end, object_index, record_index = segment
            else:
                segment_start = segment_end = object_index = record_index = None
            within_segment = (
                segment_start is not None and item["record_end"] <= segment_end
            )
            is_segment_tail = (
                segment_end is not None and item["record_end"] == segment_end
            )
            flag01 = item["flag_raw"] in (0, 1)
            full_within_segment += int(within_segment)
            full_tail += int(is_segment_tail)
            full_bool01 += int(flag01)
            full_count_values[item["count"]] += 1
            full_flag_values[item["flag_raw"]] += 1
            full_u16_values[item["trailing_u16"]] += 1
            full_rows.append({
                "absolute_offset": position,
                "segment_object_index": object_index,
                "segment_kdat_record_index": record_index,
                "segment_start": segment_start,
                "segment_end": segment_end,
                "segment_local_offset": (
                    position - segment_start if segment_start is not None else None
                ),
                "count_u16": item["count"],
                "u32_values_json": json.dumps(item["u32_values"], separators=(",", ":")),
                "u32_values_sha256": item["vector_sha256"],
                "u32_values_max": max(item["u32_values"], default=0),
                "u32_values_all_below_100000": int(
                    all(value < 100000 for value in item["u32_values"])
                ),
                "trailing_u16": item["trailing_u16"],
                "flag_raw": item["flag_raw"],
                "flag_bool": item["flag_bool"],
                "flag_is_0_or_1": int(flag01),
                "record_end_absolute": item["record_end"],
                "record_within_segment": int(within_segment),
                "record_end_at_segment_tail": int(is_segment_tail),
                "bytes_remaining_in_segment": (
                    segment_end - item["record_end"]
                    if segment_end is not None else None
                ),
            })

        search_offset = position + 1

    within_bool01_rows = [
        row for row in full_rows
        if row["record_within_segment"] == 1 and row["flag_is_0_or_1"] == 1
    ]
    small_vector_rows = [
        row for row in within_bool01_rows
        if row["u32_values_all_below_100000"] == 1
    ]
    strict_shape_rows = [
        row for row in small_vector_rows
        if row["count_u16"] <= 64 and row["trailing_u16"] <= 4096
    ]
    strict_nonempty_rows = [
        row for row in strict_shape_rows if row["count_u16"] > 0
    ]
    strict_object_counts = Counter(
        str(row["segment_object_index"]) for row in strict_shape_rows
    )

    args.full_output.parent.mkdir(parents=True, exist_ok=True)
    full_fields = list(full_rows[0]) if full_rows else [
        "absolute_offset", "segment_object_index", "segment_kdat_record_index",
        "segment_start", "segment_end", "segment_local_offset", "count_u16",
        "u32_values_json", "u32_values_sha256", "trailing_u16", "flag_raw",
        "flag_bool", "flag_is_0_or_1", "record_within_segment",
        "record_end_at_segment_tail",
    ]
    with args.full_output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=full_fields)
        writer.writeheader()
        writer.writerows(full_rows)

    lines.extend([
        "",
        "## Full decrypted KDAT scan",
        "",
        f"- Raw 0x0075 tag occurrences: {full_tag_occurrences:,}",
        f"- Fully decoded candidates: {full_decoded:,}",
        f"- Candidates whose complete record lies inside a mapped KDAT object segment: {full_within_segment:,}",
        f"- Candidates ending exactly at a segment boundary: {full_tail:,}",
        f"- Candidates with bool byte 0 or 1: {full_bool01:,}",
        f"- Inside segment with bool byte 0/1: {len(within_bool01_rows):,}",
        f"- Inside segment, bool 0/1, all U32 values below 100,000: {len(small_vector_rows):,}",
        f"- Conservative shape filter (count <= 64, trailing U16 <= 4096): {len(strict_shape_rows):,}",
        f"- Conservative non-empty vector candidates: {len(strict_nonempty_rows):,}",
        f"- Conservative candidate object distribution: {strict_object_counts.most_common(20)}",
        f"- Count distribution: {dict(sorted(full_count_values.items()))}",
        f"- Bool raw distribution: {dict(sorted(full_flag_values.items()))}",
        f"- Trailing U16 top values: {full_u16_values.most_common(30)}",
        "",
        "Full-file scan is still candidate discovery. A plausible match must be inside a physical object segment and later match a runtime-captured ThingAnimationTypes vector exactly.",
        "",
        "Full-file CSV: {}".format(args.full_output),
    ])
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:15]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
