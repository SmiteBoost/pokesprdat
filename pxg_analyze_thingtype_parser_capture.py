#!/usr/bin/env python3
"""Analyze native ThingType parser captures and InputMessage cursor positions."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

DEFAULT_INPUT = Path("Saidas/pxg_thingtype_runtime_capture.jsonl")
DEFAULT_OUTPUT = Path("Saidas/pxg_thingtype_runtime_analysis")
CATEGORIES = {
    0: ("Item", 100, 70400),
    1: ("Creature", 1, 11420),
    2: ("Effect", 1, 6543),
    3: ("Missile", 1, 790),
}


def category_info(value: Any) -> tuple[str | None, int | None, int | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, None, None
    return CATEGORIES.get(value, (None, None, None))




def load_segments(path: Path) -> list[dict[str, Any]] | None:
    if not path.is_file():
        return None
    segments: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            try:
                record_offset = int(row["kdat_record_offset"])
                local_start = int(row["local_start"])
                local_end = int(row["local_end"])
                object_index = int(row["kidx_object_index"])
                record_index = int(row["kdat_record_index"])
            except (KeyError, TypeError, ValueError):
                continue
            segments.append({
                "object_index": object_index,
                "record_index": record_index,
                "absolute_start": record_offset + local_start,
                "absolute_end": record_offset + local_end,
            })
    return segments


def find_segment_range_matches(
    start: int, end: int, segments: list[dict[str, Any]] | None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    contained: list[dict[str, Any]] = []
    overlapping: list[dict[str, Any]] = []
    if segments is None:
        return contained, overlapping
    for segment in segments:
        item = dict(segment)
        item["offset"] = start
        item["start"] = segment["absolute_start"]
        item["end"] = segment["absolute_end"]
        if segment["absolute_start"] <= start and end <= segment["absolute_end"]:
            contained.append(item)
        if segment["absolute_start"] < end and segment["absolute_end"] > start:
            overlapping.append(item)
    return contained, overlapping


def find_kdat_match(kdat_data: bytes | None, raw_hex: Any) -> dict[str, Any]:
    result = {"status": "not_checked", "match_count": None, "match_offsets": [], "match_bytes": 0}
    if kdat_data is None:
        return result
    if not isinstance(raw_hex, str):
        result["status"] = "no_fast_buffer_window"
        return result
    try:
        window = bytes.fromhex(raw_hex)
    except ValueError:
        result["status"] = "invalid_window_hex"
        return result
    if len(window) < 32:
        result["status"] = "window_too_short"
        return result
    lengths = []
    for length in (len(window), min(128, len(window)), min(64, len(window)), 32):
        if length >= 32 and length not in lengths:
            lengths.append(length)
    for length in lengths:
        needle = window[:length]
        offsets = []
        count = 0
        start = 0
        while True:
            offset = kdat_data.find(needle, start)
            if offset < 0:
                break
            count += 1
            if len(offsets) < 20:
                offsets.append(offset)
            start = offset + 1
        if count:
            result.update({
                "status": "unique_match" if count == 1 else "ambiguous_match",
                "match_count": count,
                "match_offsets": offsets,
                "match_bytes": length,
            })
            return result
    result["status"] = "no_match"
    result["match_count"] = 0
    return result


def build_rows(events: list[dict[str, Any]], kdat_data: bytes | None = None, segments: list[dict[str, Any]] | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    enters: dict[int, dict[str, Any]] = {}
    leaves: dict[int, dict[str, Any]] = {}
    for event in events:
        kind = event.get("kind")
        sequence = event.get("sequence")
        if not isinstance(sequence, int):
            continue
        if kind == "thingtype_parser_enter":
            enters[sequence] = event
        elif kind == "thingtype_parser_leave":
            leaves[sequence] = event

    # Infer the shared InputMessage-buffer to KDAT-file offset from globally
    # unique byte windows. Do not infer it from parser event order.
    base_offset_counts: Counter[int] = Counter()
    for candidate_event in enters.values():
        candidate_input = candidate_event.get("input_message_before") or {}
        candidate_args = candidate_event.get("parser_arguments") or {}
        candidate_mode = candidate_input.get("mode_flag")
        candidate_hex = (
            candidate_input.get("bytes_at_cursor_hex")
            if candidate_mode == 0
            else candidate_input.get("candidate_bytes_at_data_ptr_cursor_hex")
        )
        candidate_match = find_kdat_match(kdat_data, candidate_hex)
        candidate_cursor = candidate_input.get("cursor")
        if (
            candidate_match.get("status") == "unique_match"
            and len(candidate_match.get("match_offsets") or []) == 1
            and isinstance(candidate_cursor, int)
        ):
            base_offset_counts[candidate_match["match_offsets"][0] - candidate_cursor] += 1
    inferred_base_offset = None
    inferred_base_support = 0
    inferred_base_ratio = 0.0
    if base_offset_counts:
        inferred_base_offset, inferred_base_support = base_offset_counts.most_common(1)[0]
        inferred_base_ratio = inferred_base_support / sum(base_offset_counts.values())
        if inferred_base_support < 1 or inferred_base_ratio < 0.90:
            inferred_base_offset = None

    rows: list[dict[str, Any]] = []
    for sequence, event in sorted(enters.items()):
        args = event.get("parser_arguments") or {}
        input_before = event.get("input_message_before") or {}
        leave = leaves.get(sequence) or {}
        input_after = leave.get("input_message_after") or {}

        # Prefer the parser ABI arguments. The RCX memory snapshot is taken
        # before the parser prologue writes category and ID into the object.
        has_native_args = (
            isinstance(args.get("thingtype_id"), int)
            and isinstance(args.get("category_enum"), int)
        )
        category_enum = args.get("category_enum") if has_native_args else None
        thingtype_id = args.get("thingtype_id") if has_native_args else None
        category, min_id, max_id = category_info(category_enum)
        range_match = (
            min_id <= thingtype_id <= max_id
            if min_id is not None and isinstance(thingtype_id, int)
            else None
        )

        category_after_raw = leave.get("category_field_after")
        category_after = leave.get("category_field_after_u8")
        object_memory_after_hex = leave.get("object_memory_after_hex")
        if category_after is None and isinstance(object_memory_after_hex, str) and len(object_memory_after_hex) >= 58:
            try:
                category_after = int(object_memory_after_hex[56:58], 16)
            except ValueError:
                category_after = category_after_raw
        if category_after is None:
            category_after = category_after_raw
        id_after = leave.get("id_field_after")
        frame_width = leave.get("frame_width_u8")
        frame_height = leave.get("frame_height_u8")
        frame_dimensions_hex = leave.get("frame_dimensions_hex")
        frame_vector = leave.get("frame_reference_vector") or {}
        animation_metadata = leave.get("animation_metadata")
        animation_metadata_captured = isinstance(animation_metadata, dict)
        if not isinstance(animation_metadata, dict):
            animation_metadata = {}
        animation_type_values = animation_metadata.get("thing_animation_types_values")
        if not isinstance(animation_type_values, list):
            animation_type_values = []
        frame_records = frame_vector.get("records")
        if not isinstance(frame_records, list):
            frame_records = []
        frame_ref_low_count = sum(
            isinstance(item, dict) and isinstance(item.get("kidx"), int)
            and item["kidx"] < 2967 for item in frame_records
        )
        frame_ref_high_count = sum(
            isinstance(item, dict) and isinstance(item.get("kidx"), int)
            and item["kidx"] >= 2967 for item in frame_records
        )
        has_leave = bool(leave)
        fields_match = (
            category_after == category_enum and id_after == thingtype_id
            if has_native_args and has_leave
            else None
        )

        cursor_before = input_before.get("cursor")
        cursor_after = input_after.get("cursor")
        cursor_delta = (
            cursor_after - cursor_before
            if isinstance(cursor_before, int) and isinstance(cursor_after, int)
            else None
        )

        if not has_native_args:
            status = "legacy_entry_snapshot_unverified"
        elif category is None:
            status = "category_out_of_range"
        elif range_match is False:
            status = "id_out_of_native_vector_range"
        elif has_leave and fields_match is False:
            status = "post_parse_field_mismatch"
        elif has_leave and fields_match is True:
            status = "verified_parser_arguments_and_object_fields"
        else:
            status = "native_arguments_entry_only"

        mode_flag = input_before.get("mode_flag")
        match_window_hex = (
            input_before.get("bytes_at_cursor_hex")
            if mode_flag == 0
            else input_before.get("candidate_bytes_at_data_ptr_cursor_hex")
        )
        kdat_match = find_kdat_match(kdat_data, match_window_hex)
        original_match_count = kdat_match.get("match_count")
        aligned_offset = None
        if (
            inferred_base_offset is not None
            and isinstance(cursor_before, int)
            and isinstance(match_window_hex, str)
            and kdat_data is not None
        ):
            try:
                candidate_window = bytes.fromhex(match_window_hex)
            except ValueError:
                candidate_window = b""
            expected_offset = cursor_before + inferred_base_offset
            if (
                candidate_window
                and expected_offset >= 0
                and kdat_data[expected_offset:expected_offset + len(candidate_window)] == candidate_window
            ):
                aligned_offset = expected_offset
                if kdat_match.get("status") == "ambiguous_match":
                    kdat_match["status"] = "stream_aligned_match"
                    kdat_match["match_offsets"] = [expected_offset]
                    kdat_match["match_bytes"] = len(candidate_window)
                elif kdat_match.get("status") == "no_match":
                    kdat_match["status"] = "stream_aligned_match"
                    kdat_match["match_offsets"] = [expected_offset]
                    kdat_match["match_count"] = 1
                    kdat_match["match_bytes"] = len(candidate_window)
                elif kdat_match.get("status") == "unique_match":
                    if kdat_match["match_offsets"][0] != expected_offset:
                        kdat_match["status"] = "stream_alignment_conflict"
                        kdat_match["match_offsets"] = []
        match_window_source = (
            "fast_path_data_ptr_cursor" if mode_flag == 0
            else "diagnostic_data_ptr_cursor_nonzero_mode"
            if isinstance(match_window_hex, str)
            else "unavailable"
        )
        match_offsets = kdat_match.get("match_offsets") or []
        buffer_base_offsets = [
            offset - cursor_before
            for offset in match_offsets
            if isinstance(cursor_before, int)
        ]
        source_start = match_offsets[0] if len(match_offsets) == 1 else None
        source_end = (
            source_start + cursor_delta
            if isinstance(source_start, int) and isinstance(cursor_delta, int) and cursor_delta > 0
            else source_start + 1 if isinstance(source_start, int) else None
        )
        contained_segments: list[dict[str, Any]] = []
        overlapping_segments: list[dict[str, Any]] = []
        if isinstance(source_start, int) and isinstance(source_end, int):
            contained_segments, overlapping_segments = find_segment_range_matches(
                source_start, source_end, segments
            )
        segment_matches = contained_segments if contained_segments else overlapping_segments
        object_indices = sorted({item["object_index"] for item in segment_matches})
        record_indices = sorted({item["record_index"] for item in segment_matches})
        if segments is None:
            segment_mapping_status = "segments_not_loaded"
        elif kdat_match.get("status") not in ("unique_match", "stream_aligned_match"):
            segment_mapping_status = "requires_unique_or_aligned_kdat_window"
        elif len(contained_segments) == 1:
            segment_mapping_status = "unique_segment_range"
        elif len(contained_segments) > 1:
            segment_mapping_status = "ambiguous_segment_ranges"
        elif overlapping_segments:
            segment_mapping_status = "partial_segment_overlap"
        else:
            segment_mapping_status = "outside_known_segments"

        rows.append({
            "sequence": sequence,
            "thread_id": event.get("thread_id"),
            "return_address": event.get("return_address"),
            "thingtype_pointer": args.get("thingtype_pointer"),
            "category_enum": category_enum,
            "category": category,
            "thingtype_id": thingtype_id,
            "argument_source": "RCX/EDX/R8B parser ABI" if has_native_args else "legacy RCX snapshot (unverified)",
            "native_id_range_match": range_match,
            "parser_leave_seen": has_leave,
            "category_field_after": category_after,
            "category_field_after_raw_u32": category_after_raw,
            "id_field_after": id_after,
            "frame_width_u8": frame_width,
            "frame_height_u8": frame_height,
            "frame_dimensions_hex": frame_dimensions_hex,
            "pattern_x": frame_vector.get("pattern_x"),
            "pattern_y": frame_vector.get("pattern_y"),
            "pattern_z": frame_vector.get("pattern_z"),
            "layers": frame_vector.get("layers"),
            "animation_phases": frame_vector.get("animation_phases"),
            "frame_ref_count": frame_vector.get("record_count"),
            "frame_ref_expected_count": frame_vector.get("expected_reference_count"),
            "frame_ref_count_matches_pattern_product": frame_vector.get("record_count_matches_pattern_product"),
            "frame_ref_low_kidx_count": frame_ref_low_count,
            "frame_ref_high_kidx_count": frame_ref_high_count,
            "frame_ref_records_json": json.dumps(frame_records, separators=(",", ":")),
            "frame_ref_vector_error": frame_vector.get("error"),
            "frame_ref_vector_truncated": frame_vector.get("records_truncated"),
            "animation_metadata_captured": animation_metadata_captured,
            "animation_node_present": animation_metadata.get("animation_node_present"),
            "animation_node_vtable": animation_metadata.get("animation_node_vtable"),
            "animation_mode_u8": animation_metadata.get("animation_mode_u8"),
            "animation_bool_raw": animation_metadata.get("animation_bool_raw"),
            "animation_delay_u16": animation_metadata.get("animation_delay_u16"),
            "thingtype_animation_offset_u32": animation_metadata.get("thingtype_animation_offset_u32"),
            "thing_animation_types_node_present": animation_metadata.get("thing_animation_types_node_present"),
            "thing_animation_types_node_vtable": animation_metadata.get("thing_animation_types_node_vtable"),
            "thing_animation_types_count": animation_metadata.get("thing_animation_types_count"),
            "thing_animation_types_values_json": json.dumps(animation_type_values, separators=(",", ":")),
            "thing_animation_types_values_truncated": animation_metadata.get("thing_animation_types_values_truncated"),
            "thing_animation_types_nodes_json": json.dumps(
                animation_metadata.get("thing_animation_types_nodes", []),
                separators=(",", ":")
            ),
            "thing_animation_types_node_count": animation_metadata.get("thing_animation_types_node_count"),
            "thing_animation_types_nodes_truncated": animation_metadata.get("thing_animation_types_nodes_truncated"),
            "thing_animation_types_trailing_u16": animation_metadata.get("thing_animation_types_trailing_u16"),
            "thing_animation_types_flag_raw": animation_metadata.get("thing_animation_types_flag_raw"),
            "animation_metadata_json": (
                json.dumps(animation_metadata, separators=(",", ":"))
                if animation_metadata_captured else None
            ),
            "post_parse_fields_match": fields_match,
            "input_message_wrapper": args.get("input_message_wrapper"),
            "input_message_pointer": input_before.get("input_message_ptr") or args.get("input_message_pointer"),
            "input_mode_flag": input_before.get("mode_flag"),
            "input_cursor_before": cursor_before,
            "input_cursor_after": cursor_after,
            "input_cursor_delta": cursor_delta,
            "input_buffer_length": input_before.get("buffer_length"),
            "input_data_pointer": input_before.get("data_ptr"),
            "input_current_data_pointer": input_before.get("current_data_ptr"),
            "input_candidate_data_ptr_cursor": input_before.get("candidate_data_ptr_cursor"),
            "input_candidate_bytes_at_data_ptr_cursor_hex": input_before.get("candidate_bytes_at_data_ptr_cursor_hex"),
            "kdat_match_window_source": match_window_source,
            "kdat_stream_alignment_base_offset": inferred_base_offset,
            "kdat_stream_consumed_start": source_start,
            "kdat_stream_consumed_end": source_end,
            "input_remaining_bytes": input_before.get("remaining_bytes"),
            "input_bytes_at_cursor_hex": input_before.get("bytes_at_cursor_hex"),
            "input_after_bytes_at_cursor_hex": input_after.get("bytes_at_cursor_hex"),
            "kdat_window_match_status": kdat_match.get("status"),
            "kdat_window_match_count": kdat_match.get("match_count"),
            "kdat_window_match_bytes": kdat_match.get("match_bytes"),
            "kdat_window_match_offsets": ";".join(str(value) for value in match_offsets),
            "kdat_input_buffer_base_offsets": ";".join(str(value) for value in buffer_base_offsets),
            "kdat_segment_mapping_status": segment_mapping_status,
            "kdat_segment_match_mode": "fully_contained" if contained_segments else "overlap_only" if overlapping_segments else "none",
            "kdat_segment_match_count": len(segment_matches),
            "kdat_segment_object_indices": ";".join(str(value) for value in object_indices),
            "kdat_segment_record_indices": ";".join(str(value) for value in record_indices),
            "kdat_segment_ranges": ";".join(
                "{}:{}:{}-{}".format(item["offset"], item["object_index"], item["start"], item["end"])
                for item in segment_matches
            ),
            "status": status,
        })

    native_rows = [row for row in rows if row["argument_source"] == "RCX/EDX/R8B parser ABI"]
    valid_rows = [row for row in native_rows if row["category"] is not None and row["native_id_range_match"]]
    summary = {
        "status": "PASS" if rows else "NO_PARSER_EVENTS",
        "parser_enter_event_count": len(enters),
        "parser_leave_event_count": len(leaves),
        "matched_enter_leave_count": sum(1 for seq in enters if seq in leaves),
        "native_argument_event_count": len(native_rows),
        "legacy_unverified_event_count": len(rows) - len(native_rows),
        "native_in_range_event_count": len(valid_rows),
        "unique_native_thingtypes": len({
            (row["category"], row["thingtype_id"]) for row in valid_rows
        }),
        "frame_dimension_observation_count": sum(
            isinstance(row.get("frame_width_u8"), int)
            and isinstance(row.get("frame_height_u8"), int)
            for row in valid_rows
        ),
        "frame_dimension_pair_counts": dict(Counter(
            "{}x{}".format(row["frame_width_u8"], row["frame_height_u8"])
            for row in valid_rows
            if isinstance(row.get("frame_width_u8"), int)
            and isinstance(row.get("frame_height_u8"), int)
        )),
        "frame_reference_vector_observation_count": sum(
            isinstance(row.get("frame_ref_count"), int) for row in valid_rows
        ),
        "frame_reference_record_total": sum(
            row.get("frame_ref_count") or 0 for row in valid_rows
        ),
        "frame_reference_low_kidx_total": sum(
            row.get("frame_ref_low_kidx_count") or 0 for row in valid_rows
        ),
        "frame_reference_high_kidx_total": sum(
            row.get("frame_ref_high_kidx_count") or 0 for row in valid_rows
        ),
        "frame_reference_pattern_count_mismatch": sum(
            row.get("frame_ref_count_matches_pattern_product") is False
            for row in valid_rows
        ),
        "frame_reference_vector_truncated_count": sum(
            row.get("frame_ref_vector_truncated") is True for row in valid_rows
        ),
        "animation_metadata_observation_count": sum(
            row.get("animation_metadata_captured") is True for row in valid_rows
        ),
        "animation_node_present_count": sum(
            row.get("animation_node_present") is True for row in valid_rows
        ),
        "thing_animation_types_node_present_count": sum(
            row.get("thing_animation_types_node_present") is True for row in valid_rows
        ),
        "thing_animation_types_node_total_count": sum(
            int(row.get("thing_animation_types_node_count") or 0)
            for row in valid_rows
        ),
        "thing_animation_types_nodes_truncated_count": sum(
            row.get("thing_animation_types_nodes_truncated") is True for row in valid_rows
        ),
        "animation_delay_value_counts": dict(Counter(
            str(row.get("animation_delay_u16"))
            for row in valid_rows if row.get("animation_delay_u16") is not None
        )),
        "thingtype_animation_offset_value_counts": dict(Counter(
            str(row.get("thingtype_animation_offset_u32"))
            for row in valid_rows if row.get("thingtype_animation_offset_u32") is not None
        )),
        "category_counts": dict(Counter(row["category"] for row in valid_rows)),
        "status_counts": dict(Counter(row["status"] for row in rows)),
        "cursor_delta_counts": dict(Counter(
            str(row["input_cursor_delta"]) for row in rows
            if row["input_cursor_delta"] is not None
        )),
        "kdat_window_match_status_counts": dict(Counter(
            row["kdat_window_match_status"] for row in rows
        )),
        "kdat_unique_window_match_event_count": sum(
            row["kdat_window_match_status"] == "unique_match" for row in rows
        ),
        "kdat_ambiguous_window_match_event_count": sum(
            row["kdat_window_match_status"] == "ambiguous_match" for row in rows
        ),
        "kdat_stream_aligned_window_event_count": sum(
            row["kdat_window_match_status"] == "stream_aligned_match" for row in rows
        ),
        "kdat_global_repeated_window_resolved_by_stream_offset_count": sum(
            row["kdat_window_match_status"] == "stream_aligned_match" for row in rows
        ),
        "kdat_stream_base_offset": inferred_base_offset,
        "kdat_stream_base_offset_support_count": inferred_base_support,
        "kdat_stream_base_offset_support_ratio": inferred_base_ratio,
        "kdat_unique_segment_mapping_event_count": sum(
            row["kdat_segment_mapping_status"] == "unique_segment_range" for row in rows
        ),
        "kdat_segment_mapping_status_counts": dict(Counter(
            row["kdat_segment_mapping_status"] for row in rows
        )),
        "caller_return_addresses": dict(Counter(row["return_address"] for row in rows)),
        "interpretation_limits": [
            "Parser ABI arguments directly identify the destination pointer, category and category-local ID.",
            "The RCX memory snapshot at parser entry predates the prologue stores at ThingType+0x1C and +0x20; legacy snapshots are not accepted as identity proof.",
            "A valid native category/ID is joined to the decrypted KDAT stream only when its captured byte window matches at the globally inferred InputMessage buffer base offset.",
            "Ambiguous repeated byte windows may use the inferred shared stream offset only when the full captured window also matches at cursor + that offset.",
            "Physical object association uses the complete parser-consumed byte interval; partial overlaps and uncovered stream ranges remain explicitly unassigned.",
            "Do not use parser event order alone to associate KDAT objects."
        ],
    }
    return summary, rows


def flatten_frame_references(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    flattened: list[dict[str, Any]] = []
    for row in rows:
        raw = row.get("frame_ref_records_json")
        if not isinstance(raw, str) or not raw:
            continue
        try:
            records = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(records, list):
            continue
        for index, record in enumerate(records):
            if not isinstance(record, dict):
                continue
            kidx = record.get("kidx")
            if isinstance(kidx, int):
                namespace = (
                    "low_kdat_object_candidate" if kidx < 2967
                    else "high_spr_parent_candidate"
                )
            else:
                namespace = "invalid_or_missing_kidx"
            flattened.append({
                "sequence": row.get("sequence"),
                "category": row.get("category"),
                "category_enum": row.get("category_enum"),
                "thingtype_id": row.get("thingtype_id"),
                "frame_width_u8": row.get("frame_width_u8"),
                "frame_height_u8": row.get("frame_height_u8"),
                "pattern_x": row.get("pattern_x"),
                "pattern_y": row.get("pattern_y"),
                "pattern_z": row.get("pattern_z"),
                "layers": row.get("layers"),
                "animation_phases": row.get("animation_phases"),
                "frame_ref_index": index,
                "frame_ref_count": row.get("frame_ref_count"),
                "kidx": kidx,
                "kidx_namespace_candidate": namespace,
                "a": record.get("a"),
                "b": record.get("b"),
            })
    return flattened


def analyze(path: Path, kdat_path: Path, segments_path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    kdat_data = kdat_path.read_bytes() if kdat_path.is_file() else None
    segments = load_segments(segments_path)
    events: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError("invalid JSON at line {}: {}".format(line_number, exc)) from exc
            if event.get("kind") in ("thingtype_parser_enter", "thingtype_parser_leave"):
                event["_line_number"] = line_number
                events.append(event)
    summary, rows = build_rows(events, kdat_data=kdat_data, segments=segments)
    summary["input"] = str(path)
    summary["kdat_path"] = str(kdat_path)
    summary["segments_path"] = str(segments_path)
    summary["segments_loaded"] = segments is not None
    summary["segment_row_count"] = len(segments) if segments is not None else 0
    summary["kdat_found"] = kdat_data is not None
    if kdat_data is not None:
        summary["kdat_size_bytes"] = len(kdat_data)
        summary["kdat_sha256"] = hashlib.sha256(kdat_data).hexdigest()
    return summary, rows


def self_test() -> None:
    enter = {
        "kind": "thingtype_parser_enter",
        "sequence": 7,
        "thread_id": 10,
        "return_address": "0x140100000",
        "parser_arguments": {
            "thingtype_pointer": "0x2000",
            "thingtype_id": 123,
            "category_enum": 2,
            "input_message_wrapper": "0x3000",
            "input_message_pointer": "0x4000",
        },
        "input_message_before": {
            "input_message_ptr": "0x4000",
            "mode_flag": 0,
            "cursor": 0,
            "buffer_length": 64,
            "data_ptr": "0x5000",
            "current_data_ptr": "0x5000",
            "remaining_bytes": 64,
            "bytes_at_cursor_hex": "000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f202122232425262728292a2b2c2d2e2f303132333435363738393a3b3c3d3e3f",
        },
        "memory": {"rcx": "00" * 0x80},
    }
    memory_after = bytearray(0x40)
    memory_after[0x1C] = 2
    memory_after[0x20:0x24] = (123).to_bytes(4, "little")
    leave = {
        "kind": "thingtype_parser_leave",
        "sequence": 7,
        "category_field_after": 0x72614273,
        "id_field_after": 123,
        "frame_width_u8": 32,
        "frame_height_u8": 32,
        "frame_dimensions_hex": "2000000020000000",
        "frame_reference_vector": {
            "pattern_x": 1, "pattern_y": 1, "pattern_z": 1,
            "layers": 1, "animation_phases": 1,
            "record_count": 1, "expected_reference_count": 1,
            "record_count_matches_pattern_product": True,
            "records": [{"kidx": 123, "a": 2, "b": 3}],
            "records_truncated": False,
        },
        "animation_metadata": {
            "animation_node_present": True,
            "animation_node_vtable": "0x121d980",
            "animation_mode_u8": 1,
            "animation_bool_raw": 1,
            "animation_delay_u16": 100,
            "thingtype_animation_offset_u32": 1234,
            "thing_animation_types_node_present": True,
            "thing_animation_types_node_vtable": "0x121d7d0",
            "thing_animation_types_count": 2,
            "thing_animation_types_values": [100, 200],
            "thing_animation_types_values_truncated": False,
            "thing_animation_types_nodes": [{
                "node_index": 0, "node_pointer": "0x1000",
                "node_vtable": "0x121d7d0", "vector_values": [100, 200],
                "trailing_u16": 3, "flag_raw": 1,
            }],
            "thing_animation_types_node_count": 1,
            "thing_animation_types_nodes_truncated": False,
            "thing_animation_types_trailing_u16": 3,
            "thing_animation_types_flag_raw": 1,
        },
        "object_memory_after_hex": memory_after.hex(),
        "input_message_after": {"cursor": 64},
    }
    synthetic_window = bytes(range(64))
    summary, rows = build_rows([enter, leave], kdat_data=b"prefix" + synthetic_window + b"suffix", segments=[{"object_index": 42, "record_index": 41, "absolute_start": 6, "absolute_end": 70}])
    row = rows[0]
    if row["status"] != "verified_parser_arguments_and_object_fields":
        raise ValueError("native parser ABI self-test failed")
    if row["input_cursor_delta"] != 64 or row["thingtype_id"] != 123:
        raise ValueError("InputMessage cursor/ThingType ID self-test failed")
    if row["frame_width_u8"] != 32 or row["frame_height_u8"] != 32:
        raise ValueError("ThingType frame dimension extraction self-test failed")
    if row["frame_ref_count"] != 1 or row["frame_ref_low_kidx_count"] != 1:
        raise ValueError("ThingType frame-reference vector extraction self-test failed")
    if row["frame_ref_records_json"] != '[{"kidx":123,"a":2,"b":3}]':
        raise ValueError("ThingType KIDX/A/B tuple serialization self-test failed")
    if row["animation_delay_u16"] != 100 or row["animation_mode_u8"] != 1:
        raise ValueError("native Animation metadata extraction self-test failed")
    if row["thingtype_animation_offset_u32"] != 1234:
        raise ValueError("ThingType animation offset extraction self-test failed")
    if row["thing_animation_types_values_json"] != "[100,200]":
        raise ValueError("ThingAnimationTypes vector extraction self-test failed")
    if row["thing_animation_types_node_count"] != 1:
        raise ValueError("ThingAnimationTypes node count self-test failed")
    if '"node_vtable":"0x121d7d0"' not in row["thing_animation_types_nodes_json"]:
        raise ValueError("ThingAnimationTypes node serialization self-test failed")
    flattened = flatten_frame_references(rows)
    if len(flattened) != 1 or flattened[0]["kidx"] != 123:
        raise ValueError("ThingType flattened frame-reference export self-test failed")
    if flattened[0]["kidx_namespace_candidate"] != "low_kdat_object_candidate":
        raise ValueError("ThingType low/high KIDX candidate label self-test failed")
    if row["kdat_window_match_status"] != "unique_match":
        raise ValueError("KDAT byte-window matching self-test failed")
    if row["kdat_window_match_offsets"] != "6" or row["kdat_input_buffer_base_offsets"] != "6":
        raise ValueError("KDAT source offset self-test failed")
    if row["kdat_segment_mapping_status"] != "unique_segment_range" or row["kdat_segment_object_indices"] != "42":
        raise ValueError("KDAT physical segment lookup self-test failed")

    alternate_enter = dict(enter)
    alternate_enter["sequence"] = 9
    alternate_enter["input_message_before"] = dict(enter["input_message_before"])
    alternate_enter["input_message_before"].update({
        "mode_flag": 1,
        "current_data_ptr": None,
        "bytes_at_cursor_hex": None,
        "candidate_data_ptr_cursor": "0x5000",
        "candidate_bytes_at_data_ptr_cursor_hex": enter["input_message_before"]["bytes_at_cursor_hex"],
    })
    alternate_leave = dict(leave)
    alternate_leave["sequence"] = 9
    _, alternate_rows = build_rows(
        [alternate_enter, alternate_leave],
        kdat_data=b"prefix" + synthetic_window + b"suffix",
        segments=[{"object_index": 42, "record_index": 41, "absolute_start": 0, "absolute_end": 64}],
    )
    if alternate_rows[0]["kdat_window_match_status"] != "unique_match":
        raise ValueError("nonzero-mode diagnostic data-pointer window self-test failed")
    if alternate_rows[0]["kdat_match_window_source"] != "diagnostic_data_ptr_cursor_nonzero_mode":
        raise ValueError("nonzero-mode window provenance self-test failed")

    second_window = bytes((value + 64) % 256 for value in range(64))
    repeated_kdat = (
        b"prefix" + synthetic_window + second_window + b"gap" + second_window + b"suffix"
    )
    ambiguous_enter = dict(alternate_enter)
    ambiguous_enter["sequence"] = 10
    ambiguous_enter["input_message_before"] = dict(alternate_enter["input_message_before"])
    ambiguous_enter["input_message_before"].update({
        "cursor": 64,
        "candidate_bytes_at_data_ptr_cursor_hex": second_window.hex(),
    })
    ambiguous_leave = dict(alternate_leave)
    ambiguous_leave["sequence"] = 10
    ambiguous_leave["input_message_after"] = {"cursor": 128}
    _, aligned_rows = build_rows(
        [enter, leave, ambiguous_enter, ambiguous_leave],
        kdat_data=repeated_kdat,
        segments=[
            {"object_index": 42, "record_index": 41, "absolute_start": 6, "absolute_end": 70},
            {"object_index": 43, "record_index": 42, "absolute_start": 70, "absolute_end": 134},
        ],
    )
    aligned_row = next(row for row in aligned_rows if row["sequence"] == 10)
    if aligned_row["kdat_window_match_status"] != "stream_aligned_match":
        raise ValueError("ambiguous KDAT window was not resolved by inferred stream alignment")
    if aligned_row["kdat_window_match_offsets"] != "70":
        raise ValueError("ambiguous KDAT window resolved to the wrong cursor-derived offset")
    if aligned_row["kdat_segment_mapping_status"] != "unique_segment_range":
        raise ValueError("stream-aligned KDAT interval did not resolve to its physical segment")

    legacy = {
        "kind": "thingtype_parser_enter",
        "sequence": 8,
        "args": {"rcx": "0x2000"},
        "memory": {"rcx": "00" * 0x80},
    }
    _, legacy_rows = build_rows([legacy])
    if legacy_rows[0]["status"] != "legacy_entry_snapshot_unverified":
        raise ValueError("legacy entry snapshots must remain unverified")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--kdat", type=Path, default=Path("Saidas/pxg_kdat_decrypted/things.kdat"))
    parser.add_argument("--segments", type=Path, default=Path("Saidas/pxg_kdat_object_segments.csv"))
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            self_test()
            print(json.dumps({"status": "PASS", "self_test": "native parser ABI and InputMessage cursor"}, indent=2))
            return 0
        summary, rows = analyze(args.input.resolve(), args.kdat.resolve(), args.segments.resolve())
        flattened = flatten_frame_references(rows)
        summary["flattened_frame_reference_count"] = len(flattened)
        summary["flattened_low_kidx_candidate_count"] = sum(
            row["kidx_namespace_candidate"] == "low_kdat_object_candidate"
            for row in flattened
        )
        summary["flattened_high_kidx_candidate_count"] = sum(
            row["kidx_namespace_candidate"] == "high_spr_parent_candidate"
            for row in flattened
        )
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "parser_capture_summary.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8"
        )
        fields = list(rows[0]) if rows else [
            "sequence", "thread_id", "return_address", "thingtype_pointer",
            "category_enum", "category", "thingtype_id", "argument_source",
            "native_id_range_match", "parser_leave_seen", "category_field_after",
            "id_field_after", "frame_width_u8", "frame_height_u8",
            "frame_dimensions_hex", "pattern_x", "pattern_y", "pattern_z",
            "layers", "animation_phases", "frame_ref_count",
            "frame_ref_expected_count", "frame_ref_count_matches_pattern_product",
            "frame_ref_low_kidx_count", "frame_ref_high_kidx_count",
            "frame_ref_records_json", "frame_ref_vector_error",
            "frame_ref_vector_truncated", "animation_metadata_captured",
            "animation_node_present", "animation_node_vtable", "animation_mode_u8",
            "animation_bool_raw", "animation_delay_u16", "thingtype_animation_offset_u32",
            "thing_animation_types_node_present", "thing_animation_types_node_vtable",
            "thing_animation_types_count", "thing_animation_types_values_json",
            "thing_animation_types_values_truncated", "thing_animation_types_nodes_json",
            "thing_animation_types_node_count", "thing_animation_types_nodes_truncated",
            "thing_animation_types_trailing_u16",
            "thing_animation_types_flag_raw", "animation_metadata_json",
            "post_parse_fields_match", "input_message_wrapper",
            "input_message_pointer", "input_mode_flag", "input_cursor_before",
            "input_cursor_after", "input_cursor_delta", "input_buffer_length",
            "input_data_pointer", "input_current_data_pointer", "input_remaining_bytes",
            "input_bytes_at_cursor_hex", "input_after_bytes_at_cursor_hex",
            "input_candidate_data_ptr_cursor", "input_candidate_bytes_at_data_ptr_cursor_hex",
            "kdat_match_window_source", "kdat_stream_alignment_base_offset",
            "kdat_stream_consumed_start", "kdat_stream_consumed_end", "status",
        ]
        with (args.output_dir / "parser_thingtype_candidates.csv").open(
            "w", newline="", encoding="utf-8"
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        frame_ref_fields = list(flattened[0]) if flattened else [
            "sequence", "category", "category_enum", "thingtype_id",
            "frame_width_u8", "frame_height_u8", "pattern_x", "pattern_y",
            "pattern_z", "layers", "animation_phases", "frame_ref_index",
            "frame_ref_count", "kidx", "kidx_namespace_candidate", "a", "b",
        ]
        with (args.output_dir / "thingtype_frame_references.csv").open(
            "w", newline="", encoding="utf-8"
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=frame_ref_fields)
            writer.writeheader()
            writer.writerows(flattened)
        print(json.dumps(summary, indent=2))
        return 0 if rows else 2
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
