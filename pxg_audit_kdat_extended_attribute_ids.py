#!/usr/bin/env python3
"""Cross-check const.klua AttributesIds against physical KDAT gap payloads.

Run from the repository root:
    py pxg_audit_kdat_extended_attribute_ids.py

The audit respects the physical KDAT segment manifest and first removes the
recognized standard 10.98 attribute prefix. Enum-ID byte patterns found in the
remaining bytes are only candidates; they are not promoted to KDAT wire tags.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
KDAT = ROOT / "Saidas/pxg_kdat_decrypted/things.kdat"
SEGMENTS = ROOT / "Saidas/pxg_kdat_object_segments.csv"
KIDX_MAP = ROOT / "Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv"

EXPECTED_KDAT_BYTES = 5_702_099
EXPECTED_SEGMENTS = 2_966
EXPECTED_GROUPS = 21_194
EXPECTED_REFS = 55_258
ENUM_IDS = {
    "Opacity": 1,
    "AttachmentDevice": 2,
    "Visual": 44,
    "Mask": 45,
    "DisplacementX": 57,
    "DisplacementY": 58,
    "HookSide": 83,
}
STANDARD_PAYLOAD_BYTES = {
    0: 2,    # Ground
    8: 2,    # Writable
    9: 2,    # WritableOnce
    22: 4,   # Light
    25: 4,   # Displacement
    26: 2,   # Elevation
    29: 2,   # MinimapColor
    30: 2,   # LensHelp
    33: 2,   # Cloth
    35: 2,   # DefaultAction
}
STANDARD_WIRE_IDS = set(range(36)) | {254}
CUSTOM_TAGS = {0x67, 0x86, 0x90, 0xA4}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_segments(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in read_csv(path):
        record_offset = int(row["kdat_record_offset"])
        local_start = int(row["local_start"])
        local_end = int(row["local_end"])
        record_size = int(row["record_size"])
        if local_end - local_start != int(row["segment_length"]):
            raise ValueError("segment length mismatch at object {}".format(
                row["kidx_object_index"]
            ))
        if local_start < 0 or local_end > record_size:
            raise ValueError("segment escapes physical record at object {}".format(
                row["kidx_object_index"]
            ))
        rows.append({
            "object": int(row["kidx_object_index"]),
            "record": int(row["kdat_record_index"]),
            "start": record_offset + local_start,
            "end": record_offset + local_end,
            "label": row.get("strings", ""),
        })
    rows.sort(key=lambda item: (item["record"], item["start"]))
    return rows


def read_valid_sprite_kidx(path: Path) -> set[int]:
    valid: set[int] = set()
    for row in read_csv(path):
        if row.get("status") == "MATCH":
            valid.add(int(row["kidx_index"]))
    if len(valid) != 291_937:
        raise ValueError("expected 291937 valid sprite KIDX rows, got {}".format(
            len(valid)
        ))
    return valid


def parse_standard_attribute_prefix(data: bytes, start: int, end: int) -> tuple[int, list[int]]:
    """Return byte length and the wire attribute IDs in a simple standard prefix."""
    pos = start
    attrs: list[int] = []
    while pos + 2 <= end:
        wire_id = data[pos] | (data[pos + 1] << 8)
        if wire_id not in STANDARD_WIRE_IDS:
            break
        # Serialized wire ID 34 is the structured Market property. Do not
        # guess its internal payload grammar or scan through it as scalar attrs.
        if wire_id == 34:
            break
        payload = STANDARD_PAYLOAD_BYTES.get(wire_id, 0)
        if pos + 2 + payload > end:
            break
        attrs.append(wire_id)
        pos += 2 + payload
    return pos - start, attrs


def scan_group(data: bytes, segment: dict[str, Any], valid_kidx: set[int]) -> tuple[list[dict[str, Any]], int, int]:
    groups: list[dict[str, Any]] = []
    marker = int(segment["start"])
    previous_end = marker
    rejected_kidx = 0
    rejected_cardinality = 0
    seg_end = int(segment["end"])

    while marker + 9 < seg_end:
        if data[marker] != 0xFF or data[marker + 1] != 0xFF:
            marker += 1
            continue

        width = data[marker + 2]
        height = data[marker + 3]
        multi = width > 1 or height > 1
        descriptor_length = 8 if multi else 7
        descriptor_end = marker + 2 + descriptor_length
        if descriptor_end > seg_end:
            marker += 1
            continue

        fields_start = marker + (5 if multi else 4)
        layers = data[fields_start]
        pattern_x = data[fields_start + 1]
        pattern_y = data[fields_start + 2]
        pattern_z = data[fields_start + 3]
        phases = data[fields_start + 4]
        count = width * height * layers * pattern_x * pattern_y * pattern_z * phases
        if count < 1 or count > 4096:
            rejected_cardinality += 1
            marker += 1
            continue

        refs_start = descriptor_end
        refs_end = refs_start + count * 8
        if refs_end > seg_end:
            marker += 1
            continue

        valid = True
        for position in range(refs_start, refs_end, 8):
            kidx = int.from_bytes(data[position:position + 4], "little")
            if kidx not in valid_kidx:
                valid = False
                break
        if not valid:
            rejected_kidx += 1
            marker += 1
            continue

        groups.append({
            "marker": marker,
            "previous_end": previous_end,
            "refs_end": refs_end,
            "reference_count": count,
            "group_index": len(groups),
        })
        previous_end = refs_end
        marker = refs_end

    return groups, rejected_kidx, rejected_cardinality


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    data = KDAT.read_bytes()
    if len(data) != EXPECTED_KDAT_BYTES:
        raise ValueError("unexpected KDAT size {}".format(len(data)))

    segments = read_segments(SEGMENTS)
    if len(segments) != EXPECTED_SEGMENTS:
        raise ValueError("unexpected segment count {}".format(len(segments)))
    valid_kidx = read_valid_sprite_kidx(KIDX_MAP)

    totals = Counter()
    attr_stats: dict[str, dict[str, Any]] = {}
    for name, value in ENUM_IDS.items():
        attr_stats[name] = {
            "enum_id": value,
            "raw_u8_count_in_residual": 0,
            "raw_u16le_count_in_residual": 0,
            "residual_objects": set(),
            "labels": Counter(),
            "tag_proximity": Counter(),
            "examples": [],
        }

    residual_u16: Counter[int] = Counter()
    tag_pairs: Counter[str] = Counter()
    standard_attrs: Counter[int] = Counter()
    top_residual_bytes: Counter[int] = Counter()
    segment_groups: dict[int, int] = defaultdict(int)

    for segment in segments:
        groups, reject_kidx, reject_cardinality = scan_group(
            data, segment, valid_kidx
        )
        totals["rejected_kidx_candidates"] += reject_kidx
        totals["rejected_cardinality_candidates"] += reject_cardinality

        for group in groups:
            totals["accepted_groups"] += 1
            totals["reference_slots"] += int(group["reference_count"])
            segment_groups[int(segment["object"])] += 1

            gap_start = int(group["previous_end"])
            gap_end = int(group["marker"])
            if gap_end <= gap_start:
                totals["empty_gaps"] += 1
                continue
            totals["nonempty_gaps"] += 1

            prefix_length, prefix_attrs = parse_standard_attribute_prefix(
                data, gap_start, gap_end
            )
            totals["standard_prefix_bytes"] += prefix_length
            standard_attrs.update(prefix_attrs)

            residual_start = gap_start + prefix_length
            if residual_start < gap_end:
                totals["nonempty_residual_gaps"] += 1
            residual = data[residual_start:gap_end]
            totals["residual_bytes"] += len(residual)
            for byte in residual:
                top_residual_bytes[byte] += 1

            for pos in range(residual_start, gap_end):
                if pos + 1 < gap_end:
                    word = data[pos] | (data[pos + 1] << 8)
                    residual_u16[word] += 1

                for name, value in ENUM_IDS.items():
                    stat = attr_stats[name]
                    if data[pos] == value:
                        stat["raw_u8_count_in_residual"] += 1
                    if pos + 1 < gap_end and (
                        data[pos] | (data[pos + 1] << 8)
                    ) == value:
                        stat["raw_u16le_count_in_residual"] += 1
                        stat["residual_objects"].add(int(segment["object"]))
                        if segment["label"]:
                            stat["labels"].update(
                                label.strip()
                                for label in segment["label"].split("|")
                                if label.strip()
                            )
                        nearby_tags = []
                        for nearby in range(max(residual_start, pos - 8), min(gap_end, pos + 9)):
                            if data[nearby] in CUSTOM_TAGS:
                                nearby_tags.append(data[nearby])
                        for tag in set(nearby_tags):
                            stat["tag_proximity"]["0x{:02X}".format(tag)] += 1
                        if len(stat["examples"]) < 8:
                            left = max(gap_start, pos - 5)
                            right = min(gap_end, pos + 10)
                            stat["examples"].append({
                                "object_index": int(segment["object"]),
                                "record_index": int(segment["record"]),
                                "label": segment["label"],
                                "gap_offset": pos - gap_start,
                                "residual_offset": pos - residual_start,
                                "context_hex": data[left:right].hex(" "),
                            })

            for pos in range(residual_start, gap_end):
                if data[pos] in CUSTOM_TAGS:
                    tag = data[pos]
                    following = data[pos + 1] if pos + 1 < gap_end else 0xFF
                    tag_pairs["0x{:02X}/0x{:02X}".format(tag, following)] += 1

    if totals["accepted_groups"] != EXPECTED_GROUPS:
        raise ValueError("accepted group total changed: {}".format(
            totals["accepted_groups"]
        ))
    if totals["reference_slots"] != EXPECTED_REFS:
        raise ValueError("reference slot total changed: {}".format(
            totals["reference_slots"]
        ))

    serializable_attrs = {}
    for name, stat in attr_stats.items():
        serializable_attrs[name] = {
            **{key: value for key, value in stat.items() if key != "residual_objects" and key != "labels" and key != "tag_proximity" and key != "examples"},
            "residual_object_count": len(stat["residual_objects"]),
            "labels": stat["labels"].most_common(15),
            "tag_proximity": stat["tag_proximity"].most_common(),
            "examples": stat["examples"],
        }

    summary = {
        "kdat_bytes": len(data),
        "physical_segments": len(segments),
        "segments_with_groups": len(segment_groups),
        "valid_sprite_kidx": len(valid_kidx),
        "totals": dict(totals),
        "standard_attribute_prefixes": {
            "distinct_wire_ids": len(standard_attrs),
            "most_common": standard_attrs.most_common(40),
        },
        "extended_attribute_id_candidates": serializable_attrs,
        "residual_u16_top": residual_u16.most_common(60),
        "residual_byte_top": top_residual_bytes.most_common(40),
        "custom_tag_following_byte_top": tag_pairs.most_common(60),
        "caution": (
            "Occurrences in residual bytes are candidates only. No AttributesIds value "
            "is confirmed as a KDAT wire tag until a field grammar and semantic consumer "
            "are independently established."
        ),
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
