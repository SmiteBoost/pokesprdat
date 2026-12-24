#!/usr/bin/env python3
"""Crosswalk captured native Animation nodes to KDAT 0x00A4 tail records."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def as_int(value: Any) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def load_a4_rows(path: Path) -> tuple[dict[tuple[int, int, int, int], list[dict[str, Any]]], int]:
    index: dict[tuple[int, int, int, int], list[dict[str, Any]]] = defaultdict(list)
    eligible = 0
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            if str(row.get("six_byte_record_at_gap_tail", "")).lower() not in ("1", "true"):
                continue
            phases = as_int(row.get("animation_phases"))
            mode = as_int(row.get("native_case164_u8_0"))
            flag = as_int(row.get("native_case164_u8_1_bool"))
            delay = as_int(row.get("native_case164_u16"))
            if phases is None or phases <= 1 or mode is None or flag is None or delay is None:
                continue
            key = (phases, mode, flag, delay)
            index[key].append(row)
            eligible += 1
    return index, eligible


def crosswalk_rows(
    native_rows: list[dict[str, Any]],
    a4_index: dict[tuple[int, int, int, int], list[dict[str, Any]]],
    candidate_map: dict[int, dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    output: list[dict[str, Any]] = []
    skipped = 0
    for native in native_rows:
        if str(native.get("animation_node_present", "")).lower() not in ("true", "1"):
            skipped += 1
            continue
        phases = as_int(native.get("animation_phases"))
        mode = as_int(native.get("animation_mode_u8"))
        flag = as_int(native.get("animation_bool_raw"))
        delay = as_int(native.get("animation_delay_u16"))
        thingtype_id = as_int(native.get("thingtype_id"))
        category = native.get("category", "")
        if None in (phases, mode, flag, delay):
            skipped += 1
            continue
        key = (phases, mode, int(flag != 0), delay)
        matches = a4_index.get(key, [])
        time_offset = as_int(native.get("thingtype_animation_offset_u32"))
        effective_delay = delay if delay > 0 else 250
        total_duration = phases * effective_delay
        offset_mod_total = (
            time_offset % total_duration
            if time_offset is not None and total_duration > 0 and mode == 1
            else None
        )
        candidate_start_phase = (
            offset_mod_total // effective_delay
            if offset_mod_total is not None else None
        )
        candidate_offset_remainder = (
            offset_mod_total % effective_delay
            if offset_mod_total is not None else None
        )
        candidate_durations = [
            [effective_delay, effective_delay] for _ in range(phases)
        ]
        object_indices = sorted({
            as_int(row.get("object_index"))
            for row in matches if as_int(row.get("object_index")) is not None
        })
        candidate_records = [
            candidate_map.get(object_index, {}) for object_index in object_indices
        ]
        candidate_native_ids = [
            as_int(row.get("native_item_id_candidate"))
            for row in candidate_records
        ]
        candidate_new_ids = [
            as_int(row.get("candidate_new_server_id"))
            for row in candidate_records
        ]
        candidate_matches = [
            object_indices[i] for i, value in enumerate(candidate_native_ids)
            if category == "Item" and value is not None and value == thingtype_id
        ]
        candidate_id_match = None
        if category == "Item" and any(value is not None for value in candidate_native_ids):
            candidate_id_match = thingtype_id in candidate_native_ids

        candidate_filtered_matches = (
            [row for row in matches if as_int(row.get("object_index")) == candidate_matches[0]]
            if len(candidate_matches) == 1 else []
        )
        if len(matches) == 1:
            match_type = "EXACT_UNIQUE_A4_TAIL_MATCH"
        elif len(candidate_matches) == 1 and len(candidate_filtered_matches) == 1:
            match_type = "CANDIDATE_ID_DISAMBIGUATED_A4_MATCH"
        elif len(candidate_matches) == 1 and len(candidate_filtered_matches) > 1:
            match_type = "CANDIDATE_ID_DISAMBIGUATED_OBJECT_GROUP_AMBIGUOUS"
        elif len(matches) > 1:
            match_type = "AMBIGUOUS_A4_TAIL_MATCH"
        else:
            match_type = "NO_EXACT_A4_TAIL_MATCH"

        output.append({
            "category": category,
            "thingtype_id": thingtype_id,
            "animation_phases": phases,
            "animation_mode_u8": mode,
            "animation_bool_raw": flag,
            "animation_bool_normalized": int(flag != 0),
            "animation_delay_u16": delay,
            "thingtype_animation_offset_u32": time_offset,
            "mode_uses_time_offset": mode == 1,
            "candidate_loop_count": 0 if flag != 0 else 1,
            "candidate_durations_json": json.dumps(candidate_durations, separators=(",", ":")),
            "candidate_start_phase_from_offset": candidate_start_phase,
            "candidate_offset_mod_total_ms": offset_mod_total,
            "candidate_offset_remainder_ms": candidate_offset_remainder,
            "candidate_start_phase_aligned_to_delay": (
                candidate_offset_remainder == 0
                if candidate_offset_remainder is not None else None
            ),
            "candidate_async_mapping": None,
            "match_type": match_type,
            "matched_occurrence_count": len(matches),
            "matched_object_indices_json": json.dumps(object_indices),
            "matched_kdat_record_indices_json": json.dumps(sorted({
                as_int(row.get("kdat_record_index"))
                for row in matches if as_int(row.get("kdat_record_index")) is not None
            })),
            "matched_offsets_json": json.dumps([
                {
                    "object_index": as_int(row.get("object_index")),
                    "kdat_record_index": as_int(row.get("kdat_record_index")),
                    "marker_offset": as_int(row.get("marker_offset")),
                    "tag_offset_in_gap": as_int(row.get("tag_offset_in_gap")),
                }
                for row in matches
            ], separators=(",", ":")),
            "candidate_new_server_ids_json": json.dumps(candidate_new_ids),
            "candidate_native_item_ids_json": json.dumps(candidate_native_ids),
            "candidate_id_match_object_indices_json": json.dumps(candidate_matches),
            "candidate_object_mapping_disambiguated": len(candidate_matches) == 1,
            "candidate_filtered_occurrence_count": len(candidate_filtered_matches),
            "candidate_filtered_offsets_json": json.dumps([
                {
                    "object_index": as_int(row.get("object_index")),
                    "kdat_record_index": as_int(row.get("kdat_record_index")),
                    "marker_offset": as_int(row.get("marker_offset")),
                    "tag_offset_in_gap": as_int(row.get("tag_offset_in_gap")),
                }
                for row in candidate_filtered_matches
            ], separators=(",", ":")),
            "group_record_disambiguated": len(matches) == 1 or len(candidate_filtered_matches) == 1,
            "candidate_group_record_disambiguated": len(candidate_filtered_matches) == 1,
            "candidate_new_id_equals_thingtype_id": candidate_id_match,
        })

    counts = Counter(row["match_type"] for row in output)
    comparisons = [
        row for row in output
        if row["candidate_new_id_equals_thingtype_id"] is not None
    ]
    summary = {
        "status": "PASS",
        "native_animation_nodes_considered": len(output),
        "native_rows_skipped_absent_or_incomplete": skipped,
        "eligible_kdat_a4_tail_records": sum(len(v) for v in a4_index.values()),
        "unique_native_animation_keys": len(a4_index),
        "match_type_counts": dict(sorted(counts.items())),
        "candidate_item_id_comparison_count": len(comparisons),
        "candidate_item_id_match_count": sum(
            row["candidate_new_id_equals_thingtype_id"] is True
            for row in comparisons
        ),
        "candidate_item_id_mismatch_count": sum(
            row["candidate_new_id_equals_thingtype_id"] is False
            for row in comparisons
        ),
        "candidate_object_mapping_disambiguated_count": sum(
            row["candidate_object_mapping_disambiguated"] is True
            for row in output
        ),
        "candidate_group_record_disambiguated_count": sum(
            row["candidate_group_record_disambiguated"] is True
            for row in output
        ),
        "candidate_object_but_group_ambiguous_count": sum(
            row["match_type"] == "CANDIDATE_ID_DISAMBIGUATED_OBJECT_GROUP_AMBIGUOUS"
            for row in output
        ),
        "candidate_start_phase_aligned_count": sum(
            row["candidate_start_phase_aligned_to_delay"] is True for row in output
        ),
        "candidate_start_phase_unaligned_count": sum(
            row["candidate_start_phase_aligned_to_delay"] is False for row in output
        ),
        "group_record_disambiguated_count": sum(
            row["group_record_disambiguated"] is True for row in output
        ),
        "interpretation_limits": [
            "Only six-byte 0x00A4 records ending exactly at a KDAT group gap are considered.",
            "A key match uses animation phase count, first U8, normalized bool, and U16 interval.",
            "Duplicate KDAT keys remain ambiguous unless the existing candidate Item-ID crosswalk selects exactly one object.",
            "Candidate Item-ID equality is a separate validation signal, not an assignment rule.",
            "This audit does not yet prove full Animator field semantics or final DAT serialization.",
        ],
    }
    return summary, output


def self_test() -> None:
    native = [{
        "category": "Item",
        "thingtype_id": "7476",
        "animation_node_present": "true",
        "animation_phases": "6",
        "animation_mode_u8": "1",
        "animation_bool_raw": "1",
        "animation_delay_u16": "100",
        "thingtype_animation_offset_u32": "650",
    }]
    a4_index = {
        (6, 1, 1, 100): [
            {"object_index": "103", "kdat_record_index": "102", "marker_offset": "500", "tag_offset_in_gap": "10"},
            {"object_index": "104", "kdat_record_index": "103", "marker_offset": "600", "tag_offset_in_gap": "20"},
        ]
    }
    candidate_map = {
        103: {"candidate_new_server_id": "7476", "native_item_id_candidate": "7476"},
        104: {"candidate_new_server_id": "7477", "native_item_id_candidate": "7477"},
    }
    summary, rows = crosswalk_rows(native, a4_index, candidate_map)
    if len(rows) != 1:
        raise AssertionError("A4 crosswalk self-test row count failed")
    if rows[0]["match_type"] != "CANDIDATE_ID_DISAMBIGUATED_A4_MATCH":
        raise AssertionError("A4 candidate ID disambiguation self-test failed")
    if rows[0]["candidate_id_match_object_indices_json"] != "[103]":
        raise AssertionError("A4 matched object self-test failed")
    if summary["candidate_item_id_match_count"] != 1:
        raise AssertionError("A4 candidate ID summary self-test failed")
    if rows[0]["candidate_start_phase_from_offset"] != 0:
        raise AssertionError("A4 candidate start phase self-test failed: {}".format(rows[0]))
    if rows[0]["candidate_offset_remainder_ms"] != 50:
        raise AssertionError("A4 candidate offset remainder self-test failed")
    if rows[0]["candidate_loop_count"] != 0:
        raise AssertionError("A4 candidate loop count self-test failed")

    same_object_index = {
        (6, 1, 1, 100): [
            {"object_index": "103", "kdat_record_index": "102", "marker_offset": "500", "tag_offset_in_gap": "10"},
            {"object_index": "103", "kdat_record_index": "104", "marker_offset": "700", "tag_offset_in_gap": "30"},
            {"object_index": "104", "kdat_record_index": "103", "marker_offset": "600", "tag_offset_in_gap": "20"},
        ]
    }
    summary, rows = crosswalk_rows(native, same_object_index, candidate_map)
    if rows[0]["match_type"] != "CANDIDATE_ID_DISAMBIGUATED_OBJECT_GROUP_AMBIGUOUS":
        raise AssertionError("A4 object/group ambiguity self-test failed: {}".format(rows[0]))
    if rows[0]["candidate_group_record_disambiguated"] is not False or rows[0]["group_record_disambiguated"] is not False:
        raise AssertionError("A4 group-level ambiguity flag self-test failed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-csv", type=Path, default=Path(
        "Saidas/pxg_thingtype_frame_reference_analysis_20261224/"
        "parser_thingtype_candidates.csv"
    ))
    parser.add_argument("--a4-csv", type=Path, default=Path(
        "Saidas/pxg_kdat_a4_occurrences_20261223.csv"
    ))
    parser.add_argument("--candidate-crosswalk-csv", type=Path, default=Path(
        "Saidas/pxg_kdat_native_item_id_candidate_crosswalk_20261223.csv"
    ))
    parser.add_argument("--output-csv", type=Path, default=Path(
        "Saidas/pxg_native_animation_kdat_a4_crosswalk_20261224.csv"
    ))
    parser.add_argument("--summary-json", type=Path, default=Path(
        "Saidas/pxg_native_animation_kdat_a4_crosswalk_summary_20261224.json"
    ))
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("native Animation to KDAT A4 crosswalk self-test: PASS")
        return

    native_rows: list[dict[str, Any]] = []
    with args.native_csv.open("r", newline="", encoding="utf-8-sig") as handle:
        native_rows = list(csv.DictReader(handle))
    a4_index, _ = load_a4_rows(args.a4_csv)
    candidate_map: dict[int, dict[str, Any]] = {}
    with args.candidate_crosswalk_csv.open("r", newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            object_index = as_int(row.get("kidx_object_index"))
            if object_index is not None:
                candidate_map[object_index] = row
    summary, output = crosswalk_rows(native_rows, a4_index, candidate_map)

    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    fields = list(output[0]) if output else [
        "category", "thingtype_id", "animation_phases", "animation_mode_u8",
        "animation_bool_raw", "animation_bool_normalized", "animation_delay_u16",
        "thingtype_animation_offset_u32", "mode_uses_time_offset", "candidate_loop_count",
        "candidate_durations_json", "candidate_start_phase_from_offset",
        "candidate_offset_mod_total_ms", "candidate_offset_remainder_ms",
        "candidate_start_phase_aligned_to_delay", "candidate_async_mapping",
        "match_type", "matched_occurrence_count", "matched_object_indices_json",
        "matched_kdat_record_indices_json", "matched_offsets_json",
        "candidate_new_server_ids_json", "candidate_native_item_ids_json",
        "candidate_id_match_object_indices_json", "candidate_object_mapping_disambiguated",
        "candidate_filtered_occurrence_count", "candidate_filtered_offsets_json",
        "group_record_disambiguated", "candidate_group_record_disambiguated",
        "candidate_new_id_equals_thingtype_id",
    ]
    with args.output_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output)
    args.summary_json.parent.mkdir(parents=True, exist_ok=True)
    args.summary_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
