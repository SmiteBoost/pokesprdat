#!/usr/bin/env python3
"""Cross-check native A4 parser-window signatures against KDAT A4 tail records."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_PARSER = ROOT / "Saidas/pxg_thingtype_parser_kdat_join_attempt2_analysis/parser_thingtype_candidates.csv"
DEFAULT_A4 = ROOT / "Saidas/pxg_kdat_a4_occurrences_20261223.csv"
DEFAULT_CANDIDATES = ROOT / "Saidas/pxg_kdat_native_item_id_candidate_crosswalk_20261223.csv"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_parser_capture_a4_candidate_crosswalk_20261224.csv"
DEFAULT_HITS = ROOT / "Saidas/pxg_parser_capture_a4_raw_hits_20261224.csv"
DEFAULT_SUMMARY = ROOT / "Saidas/pxg_parser_capture_a4_candidate_crosswalk_summary_20261224.json"


def as_int(value: Any) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def extract_a4_tags(hex_text: str) -> tuple[list[dict[str, int]], int]:
    try:
        data = bytes.fromhex(hex_text or "")
    except ValueError:
        return [], 0
    hits: list[dict[str, int]] = []
    raw_count = 0
    start = 0
    while True:
        offset = data.find(b"\xA4\x00", start)
        if offset < 0:
            break
        raw_count += 1
        if offset + 6 <= len(data):
            mode = data[offset + 2]
            flag = data[offset + 3]
            delay = int.from_bytes(data[offset + 4:offset + 6], "little")
            if mode <= 1 and flag <= 1:
                hits.append({
                    "window_offset": offset,
                    "mode": mode,
                    "flag": flag,
                    "delay": delay,
                })
        start = offset + 1
    return hits, raw_count


def build_capture_index(
    parser_rows: list[dict[str, Any]],
) -> tuple[dict[int, set[tuple[int, int, int]]], list[dict[str, Any]], dict[str, int]]:
    by_id: dict[int, set[tuple[int, int, int]]] = defaultdict(set)
    hit_rows: list[dict[str, Any]] = []
    raw_count = valid_count = invalid_count = non_item_rows = 0
    for row in parser_rows:
        if str(row.get("category", "")).lower() != "item":
            non_item_rows += 1
            continue
        thingtype_id = as_int(row.get("thingtype_id"))
        if thingtype_id is None:
            continue
        hits, row_raw = extract_a4_tags(row.get("input_candidate_bytes_at_data_ptr_cursor_hex", ""))
        raw_count += row_raw
        for hit in hits:
            valid_count += 1
            key = (hit["mode"], hit["flag"], hit["delay"])
            by_id[thingtype_id].add(key)
            hit_rows.append({
                "sequence": row.get("sequence"),
                "category": row.get("category"),
                "thingtype_id": thingtype_id,
                "window_offset": hit["window_offset"],
                "mode_u8": hit["mode"],
                "bool_u8": hit["flag"],
                "delay_u16": hit["delay"],
            })
        invalid_count += row_raw - len(hits)
    return by_id, hit_rows, {
        "raw_tag_occurrences": raw_count,
        "valid_mode_bool_occurrences": valid_count,
        "invalid_or_truncated_occurrences": invalid_count,
        "non_item_parser_rows_ignored": non_item_rows,
    }


def crosswalk(
    a4_rows: list[dict[str, Any]],
    candidate_map: dict[int, dict[str, Any]],
    capture_by_id: dict[int, set[tuple[int, int, int]]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    key_ids: dict[tuple[int, int, int], set[int]] = defaultdict(set)
    for thingtype_id, keys in capture_by_id.items():
        for key in keys:
            key_ids[key].add(thingtype_id)

    output: list[dict[str, Any]] = []
    skipped = 0
    for row in a4_rows:
        if str(row.get("six_byte_record_at_gap_tail", "")).lower() not in ("1", "true"):
            continue
        phases = as_int(row.get("animation_phases"))
        if phases is None or phases <= 1:
            continue
        object_index = as_int(row.get("object_index"))
        mode = as_int(row.get("native_case164_u8_0"))
        flag = as_int(row.get("native_case164_u8_1_bool"))
        delay = as_int(row.get("native_case164_u16"))
        if None in (object_index, mode, flag, delay):
            skipped += 1
            continue
        candidate = candidate_map.get(object_index, {})
        candidate_id = as_int(candidate.get("native_item_id_candidate"))
        candidate_new_id = as_int(candidate.get("candidate_new_server_id"))
        key = (mode, flag, delay)
        matching_ids = sorted(key_ids.get(key, set()))
        candidate_has_signature = (
            candidate_id is not None
            and key in capture_by_id.get(candidate_id, set())
        )
        if candidate_id is None:
            status = "NO_CANDIDATE_NATIVE_ITEM_ID"
        elif candidate_has_signature and len(matching_ids) == 1:
            status = "CANDIDATE_ID_SIGNATURE_MATCH_UNIQUE"
        elif candidate_has_signature:
            status = "CANDIDATE_ID_SIGNATURE_MATCH_SHARED_KEY"
        elif matching_ids:
            status = "CANDIDATE_ID_SIGNATURE_MISMATCH"
        else:
            status = "NO_PARSER_CAPTURE_SIGNATURE"
        output.append({
            "object_index": object_index,
            "kdat_record_index": as_int(row.get("kdat_record_index")),
            "animation_phases": phases,
            "mode_u8": mode,
            "bool_u8": flag,
            "delay_u16": delay,
            "candidate_native_item_id": candidate_id,
            "candidate_new_server_id": candidate_new_id,
            "parser_capture_has_candidate_signature": candidate_has_signature,
            "parser_capture_ids_with_signature_json": json.dumps(matching_ids),
            "parser_capture_id_count_for_signature": len(matching_ids),
            "candidate_crosswalk_status": candidate.get("mapping_status"),
            "status": status,
        })

    counts = Counter(row["status"] for row in output)
    mapped = [row for row in output if row["candidate_native_item_id"] is not None]
    summary = {
        "status": "PASS",
        "a4_tail_rows_considered": len(output),
        "a4_tail_rows_skipped_incomplete": skipped,
        "candidate_mapped_a4_rows": len(mapped),
        "candidate_id_signature_match_rows": sum(
            row["parser_capture_has_candidate_signature"] for row in mapped
        ),
        "candidate_id_signature_match_unique_rows": sum(
            row["status"] == "CANDIDATE_ID_SIGNATURE_MATCH_UNIQUE" for row in mapped
        ),
        "candidate_id_signature_match_shared_key_rows": sum(
            row["status"] == "CANDIDATE_ID_SIGNATURE_MATCH_SHARED_KEY" for row in mapped
        ),
        "candidate_id_signature_mismatch_rows": sum(
            row["status"] == "CANDIDATE_ID_SIGNATURE_MISMATCH" for row in mapped
        ),
        "status_counts": dict(sorted(counts.items())),
        "interpretation_limits": [
            "The parser-capture attempt-2 window is only a bounded byte window at a candidate data pointer/cursor, not a complete parser stream.",
            "This check matches mode/bool/delay only; it does not include phase count in the parser window.",
            "A shared signature across many ThingType IDs is weak evidence even when the candidate ID matches.",
            "This is an independent consistency audit of the candidate object-index-to-Item-ID hypothesis, not a production mapping rule.",
        ],
    }
    return summary, output


def self_test() -> None:
    parser_rows = [{
        "sequence": "1",
        "category": "Item",
        "thingtype_id": "7476",
        "input_candidate_bytes_at_data_ptr_cursor_hex": "0000a4000101640000",
    }]
    capture_by_id, hit_rows, stats = build_capture_index(parser_rows)
    if stats["valid_mode_bool_occurrences"] != 1:
        raise AssertionError("parser A4 tag extraction self-test failed")
    if (1, 1, 100) not in capture_by_id[7476]:
        raise AssertionError("parser A4 signature extraction self-test failed")
    a4_rows = [{
        "six_byte_record_at_gap_tail": "1",
        "animation_phases": "6",
        "native_case164_u8_0": "1",
        "native_case164_u8_1_bool": "1",
        "native_case164_u16": "100",
        "object_index": "103",
        "kdat_record_index": "102",
    }]
    candidates = {
        103: {
            "native_item_id_candidate": "7476",
            "candidate_new_server_id": "7476",
            "mapping_status": "candidate",
        }
    }
    summary, rows = crosswalk(a4_rows, candidates, capture_by_id)
    if rows[0]["status"] != "CANDIDATE_ID_SIGNATURE_MATCH_UNIQUE":
        raise AssertionError("parser A4 candidate crosswalk self-test failed")
    if summary["candidate_id_signature_match_unique_rows"] != 1:
        raise AssertionError("parser A4 crosswalk summary self-test failed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parser-csv", type=Path, default=DEFAULT_PARSER)
    parser.add_argument("--a4-csv", type=Path, default=DEFAULT_A4)
    parser.add_argument("--candidate-crosswalk-csv", type=Path, default=DEFAULT_CANDIDATES)
    parser.add_argument("--output-csv", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--hits-csv", type=Path, default=DEFAULT_HITS)
    parser.add_argument("--summary-json", type=Path, default=DEFAULT_SUMMARY)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("parser-capture A4 candidate crosswalk self-test: PASS")
        return

    with args.parser_csv.open("r", newline="", encoding="utf-8-sig") as handle:
        parser_rows = list(csv.DictReader(handle))
    capture_by_id, hit_rows, capture_stats = build_capture_index(parser_rows)
    with args.a4_csv.open("r", newline="", encoding="utf-8-sig") as handle:
        a4_rows = list(csv.DictReader(handle))
    candidate_map: dict[int, dict[str, Any]] = {}
    with args.candidate_crosswalk_csv.open("r", newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            object_index = as_int(row.get("kidx_object_index"))
            if object_index is not None:
                candidate_map[object_index] = row

    summary, output = crosswalk(a4_rows, candidate_map, capture_by_id)
    summary.update({
        "parser_capture_rows": len(parser_rows),
        "parser_capture_item_rows": sum(
            str(row.get("category", "")).lower() == "item" for row in parser_rows
        ),
        "parser_capture_thingtype_ids_with_a4_signature": len(capture_by_id),
        **capture_stats,
        "parser_capture_a4_hit_rows": len(hit_rows),
    })
    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    fields = list(output[0]) if output else [
        "object_index", "kdat_record_index", "animation_phases", "mode_u8",
        "bool_u8", "delay_u16", "candidate_native_item_id",
        "candidate_new_server_id", "parser_capture_has_candidate_signature",
        "parser_capture_ids_with_signature_json", "parser_capture_id_count_for_signature",
        "candidate_crosswalk_status", "status",
    ]
    with args.output_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output)
    args.hits_csv.parent.mkdir(parents=True, exist_ok=True)
    hit_fields = list(hit_rows[0]) if hit_rows else [
        "sequence", "category", "thingtype_id", "window_offset", "mode_u8",
        "bool_u8", "delay_u16",
    ]
    with args.hits_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=hit_fields)
        writer.writeheader()
        writer.writerows(hit_rows)
    args.summary_json.parent.mkdir(parents=True, exist_ok=True)
    args.summary_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
