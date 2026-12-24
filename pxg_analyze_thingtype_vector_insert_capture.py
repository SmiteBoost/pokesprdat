#!/usr/bin/env python3
"""Validate runtime ThingType parser-to-vector insertion capture events."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any


DEFAULT_INPUT = Path("Saidas/pxg_thingtype_vector_insert_validation.jsonl")
DEFAULT_OUTPUT = Path("Saidas/pxg_thingtype_vector_insert_validation_analysis")


def pointer_value(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(str(value), 16)
    except (TypeError, ValueError):
        return None


def read_events(path: Path) -> list[dict[str, Any]]:
    events = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            text = line.strip()
            if not text:
                continue
            try:
                value = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError("invalid JSON on line {}: {}".format(line_number, exc)) from exc
            if isinstance(value, dict):
                events.append(value)
    return events


def analyze_events(events: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    parser_leaves: dict[tuple[int, int], dict[str, Any]] = {}
    vector_events = []
    kind_counts = Counter(event.get("kind", "unknown") for event in events)
    ready_event = next((event for event in events if event.get("kind") == "ready"), {})
    module_base = pointer_value(ready_event.get("base"))
    expected_return = module_base + 0x28ACE1 if module_base is not None else None

    for event in events:
        if event.get("kind") == "thingtype_parser_leave":
            key = (int(event.get("thread_id", -1)), int(event.get("sequence", -1)))
            parser_leaves[key] = event

    for event in events:
        if event.get("kind") != "thingtype_vector_insert":
            continue

        thread_id = int(event.get("thread_id", -1))
        previous = event.get("previous_parser_event") or {}
        parser_sequence = event.get("parser_sequence")
        parser_key = (thread_id, int(parser_sequence)) if parser_sequence is not None else None
        parser_leave = parser_leaves.get(parser_key) if parser_key is not None else None

        thingtype_id = event.get("thingtype_id")
        category = event.get("category_enum")
        vector_begin = pointer_value(event.get("vector_begin"))
        vector_end = pointer_value(event.get("vector_end"))
        vector_capacity_end = pointer_value(event.get("vector_capacity_end"))
        slot = pointer_value(event.get("slot_pointer"))
        stored_pointer = pointer_value(event.get("stored_pointer"))
        object_pointer = pointer_value(event.get("thingtype_pointer"))
        previous_object = pointer_value(previous.get("object_pointer"))
        previous_id = previous.get("thingtype_id")
        previous_category = previous.get("category")
        previous_return = previous.get("return_address")

        expected_slot = (
            vector_begin + int(thingtype_id) * 8
            if vector_begin is not None and thingtype_id is not None else None
        )
        vector_layout_valid = (
            vector_begin is not None and vector_end is not None and
            vector_capacity_end is not None and
            vector_begin <= vector_end <= vector_capacity_end and
            (vector_end - vector_begin) % 8 == 0
        )
        slot_matches_id = slot is not None and expected_slot is not None and slot == expected_slot
        slot_in_live_range = (
            vector_layout_valid and slot is not None and
            vector_begin <= slot and slot + 8 <= vector_end
        )
        stored_pointer_matches = (
            stored_pointer is not None and object_pointer is not None and
            stored_pointer == object_pointer
        )
        parser_event_matches = (
            parser_leave is not None and
            previous.get("sequence") == parser_sequence and
            previous_object == object_pointer and
            previous_id == thingtype_id and
            previous_category == category and
            parser_leave.get("thingtype_pointer") == event.get("thingtype_pointer") and
            parser_leave.get("thingtype_id_argument") == thingtype_id and
            parser_leave.get("category_argument") == category
        )
        return_address = pointer_value(previous_return)
        return_address_matches = (
            expected_return is not None and return_address == expected_return
        )
        category_id_valid = (
            isinstance(category, int) and isinstance(thingtype_id, int) and
            ((category == 0 and thingtype_id >= 100) or
             (category in (1, 2, 3) and thingtype_id >= 1))
        )

        checks = {
            "parser_event_matches": parser_event_matches,
            "return_address_matches_0x28ace1": return_address_matches,
            "category_id_valid": category_id_valid,
            "vector_layout_valid": vector_layout_valid,
            "slot_matches_id_times_8": slot_matches_id,
            "slot_inside_live_vector": slot_in_live_range,
            "stored_pointer_matches_parser_object": stored_pointer_matches,
        }
        vector_events.append({
            "sequence": event.get("sequence"),
            "thread_id": thread_id,
            "parser_sequence": parser_sequence,
            "category": category,
            "thingtype_id": thingtype_id,
            "thingtype_pointer": event.get("thingtype_pointer"),
            "vector_header": event.get("vector_header"),
            "vector_begin": event.get("vector_begin"),
            "vector_end": event.get("vector_end"),
            "vector_capacity_end": event.get("vector_capacity_end"),
            "slot_pointer": event.get("slot_pointer"),
            "expected_slot_pointer": (
                "0x{:X}".format(expected_slot) if expected_slot is not None else None
            ),
            "stored_pointer": event.get("stored_pointer"),
            "previous_parser_return": previous_return,
            **checks,
            "all_checks_pass": all(checks.values()),
            "read_error": event.get("read_error"),
        })

    category_counts = Counter(str(row["category"]) for row in vector_events)
    passed = sum(row["all_checks_pass"] for row in vector_events)
    summary = {
        "event_count": len(events),
        "event_kind_counts": dict(sorted(kind_counts.items())),
        "module_base": ready_event.get("base"),
        "expected_parser_return_rva": "0x28ACE1",
        "expected_parser_return_address": (
            "0x{:X}".format(expected_return) if expected_return is not None else None
        ),
        "parser_leave_count": len(parser_leaves),
        "vector_insert_count": len(vector_events),
        "vector_insert_checks_passed": passed,
        "vector_insert_checks_failed": len(vector_events) - passed,
        "all_vector_insert_checks_pass": bool(vector_events) and passed == len(vector_events),
        "category_insert_counts": dict(sorted(category_counts.items())),
        "categories": {},
        "check_failure_counts": {
            name: sum(not row[name] for row in vector_events)
            for name in (
                "parser_event_matches", "return_address_matches_0x28ace1",
                "category_id_valid", "vector_layout_valid",
                "slot_matches_id_times_8", "slot_inside_live_vector",
                "stored_pointer_matches_parser_object",
            )
        },
    }
    for category in sorted({row["category"] for row in vector_events if row["category"] is not None}):
        rows = [row for row in vector_events if row["category"] == category]
        ids = [row["thingtype_id"] for row in rows if isinstance(row["thingtype_id"], int)]
        summary["categories"][str(category)] = {
            "insert_count": len(rows),
            "min_id": min(ids) if ids else None,
            "max_id": max(ids) if ids else None,
            "all_checks_pass": bool(rows) and all(row["all_checks_pass"] for row in rows),
        }
    return vector_events, summary


def write_outputs(output_dir: Path, rows: list[dict[str, Any]], summary: dict[str, Any]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    if rows:
        with (output_dir / "vector_insertions.csv").open(
            "w", newline="", encoding="utf-8"
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    else:
        (output_dir / "vector_insertions.csv").write_text("no_rows\n", encoding="utf-8")

    lines = [
        "# ThingType vector insertion runtime audit",
        "",
        "- Parser leave events: {}".format(summary["parser_leave_count"]),
        "- Vector insert events: {}".format(summary["vector_insert_count"]),
        "- All checks passed: {}".format(summary["all_vector_insert_checks_pass"]),
        "- Failed vector events: {}".format(summary["vector_insert_checks_failed"]),
        "",
        "## Event counts",
        "",
    ]
    for kind, count in summary["event_kind_counts"].items():
        lines.append("- {}: {}".format(kind, count))
    lines.extend(["", "## Per-category insertion counts", ""])
    for category, item in summary["categories"].items():
        lines.append(
            "- Category {}: {} inserts, IDs {}..{}, all checks pass={}".format(
                category, item["insert_count"], item["min_id"], item["max_id"],
                item["all_checks_pass"]
            )
        )
    lines.extend([
        "",
        "A passing row independently checks parser-event correlation, the expected return RVA, category/ID start constraints, vector pointer ordering, the slot formula begin + ID * 8, live-vector bounds, and the stored object pointer. A mismatch remains a failed row.",
        "",
    ])
    (output_dir / "analysis.md").write_text("\n".join(lines), encoding="utf-8")


def self_test() -> None:
    parser_leave = {
        "kind": "thingtype_parser_leave",
        "sequence": 7,
        "thread_id": 11,
        "thingtype_pointer": "0xABC0",
        "thingtype_id_argument": 100,
        "category_argument": 0,
    }
    previous = {
        "sequence": 7,
        "thingtype_pointer": "0xABC0",
        "thingtype_id": 100,
        "category": 0,
        "object_pointer": "0xABC0",
        "return_address": "0x14028ACE1",
    }
    vector_event = {
        "kind": "thingtype_vector_insert",
        "sequence": 1,
        "thread_id": 11,
        "parser_sequence": 7,
        "thingtype_pointer": "0xABC0",
        "thingtype_id": 100,
        "category_enum": 0,
        "vector_begin": "0x1000",
        "vector_end": "0x1800",
        "vector_capacity_end": "0x2000",
        "slot_pointer": "0x1320",
        "stored_pointer": "0xABC0",
        "previous_parser_event": previous,
        "read_error": None,
    }
    rows, summary = analyze_events([
        {"kind": "ready", "base": "0x140000000"},
        parser_leave,
        vector_event,
    ])
    if len(rows) != 1 or not rows[0]["all_checks_pass"]:
        raise ValueError("valid vector insertion fixture failed")
    if summary["vector_insert_count"] != 1 or not summary["all_vector_insert_checks_pass"]:
        raise ValueError("vector insertion summary fixture failed")

    invalid = dict(vector_event)
    invalid["slot_pointer"] = "0x1328"
    rows, _ = analyze_events([
        {"kind": "ready", "base": "0x140000000"},
        parser_leave,
        invalid,
    ])
    if rows[0]["slot_matches_id_times_8"]:
        raise ValueError("invalid slot fixture was accepted")
    print("self-test passed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return 0
    if not args.input.is_file():
        print("Input not found: {}".format(args.input))
        return 2
    events = read_events(args.input)
    rows, summary = analyze_events(events)
    write_outputs(args.output_dir, rows, summary)
    print(json.dumps(summary, indent=2))
    print("Output: {}".format(args.output_dir.resolve()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
