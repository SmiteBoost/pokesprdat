#!/usr/bin/env python3
"""Analyze native ThingType parser captures and InputMessage cursor positions."""
from __future__ import annotations

import argparse
import csv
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


def build_rows(events: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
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

        category_after = leave.get("category_field_after")
        id_after = leave.get("id_field_after")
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
            "id_field_after": id_after,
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
            "input_remaining_bytes": input_before.get("remaining_bytes"),
            "input_bytes_at_cursor_hex": input_before.get("bytes_at_cursor_hex"),
            "input_after_bytes_at_cursor_hex": input_after.get("bytes_at_cursor_hex"),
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
        "category_counts": dict(Counter(row["category"] for row in valid_rows)),
        "status_counts": dict(Counter(row["status"] for row in rows)),
        "cursor_delta_counts": dict(Counter(
            str(row["input_cursor_delta"]) for row in rows
            if row["input_cursor_delta"] is not None
        )),
        "caller_return_addresses": dict(Counter(row["return_address"] for row in rows)),
        "interpretation_limits": [
            "Parser ABI arguments directly identify the destination pointer, category and category-local ID.",
            "The RCX memory snapshot at parser entry predates the prologue stores at ThingType+0x1C and +0x20; legacy snapshots are not accepted as identity proof.",
            "A valid native category/ID does not identify the source KDAT segment until the InputMessage byte window and cursor are matched against decrypted KDAT bytes.",
            "Cursor offsets are directly interpretable only when InputMessage mode_flag is zero; alternate mode delegates through the reader at InputMessage+0x40.",
            "Do not use parser event order alone to associate KDAT objects."
        ],
    }
    return summary, rows


def analyze(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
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
    summary, rows = build_rows(events)
    summary["input"] = str(path)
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
            "cursor": 64,
            "buffer_length": 4096,
            "data_ptr": "0x5000",
            "current_data_ptr": "0x5040",
            "remaining_bytes": 4032,
            "bytes_at_cursor_hex": "a40001006400",
        },
        "memory": {"rcx": "00" * 0x80},
    }
    leave = {
        "kind": "thingtype_parser_leave",
        "sequence": 7,
        "category_field_after": 2,
        "id_field_after": 123,
        "input_message_after": {"cursor": 128},
    }
    summary, rows = build_rows([enter, leave])
    row = rows[0]
    if row["status"] != "verified_parser_arguments_and_object_fields":
        raise ValueError("native parser ABI self-test failed")
    if row["input_cursor_delta"] != 64 or row["thingtype_id"] != 123:
        raise ValueError("InputMessage cursor/ThingType ID self-test failed")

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
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            self_test()
            print(json.dumps({"status": "PASS", "self_test": "native parser ABI and InputMessage cursor"}, indent=2))
            return 0
        summary, rows = analyze(args.input.resolve())
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "parser_capture_summary.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8"
        )
        fields = list(rows[0]) if rows else [
            "sequence", "thread_id", "return_address", "thingtype_pointer",
            "category_enum", "category", "thingtype_id", "argument_source",
            "native_id_range_match", "parser_leave_seen", "category_field_after",
            "id_field_after", "post_parse_fields_match", "input_message_wrapper",
            "input_message_pointer", "input_mode_flag", "input_cursor_before",
            "input_cursor_after", "input_cursor_delta", "input_buffer_length",
            "input_data_pointer", "input_current_data_pointer", "input_remaining_bytes",
            "input_bytes_at_cursor_hex", "input_after_bytes_at_cursor_hex", "status",
        ]
        with (args.output_dir / "parser_thingtype_candidates.csv").open(
            "w", newline="", encoding="utf-8"
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        print(json.dumps(summary, indent=2))
        return 0 if rows else 2
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
