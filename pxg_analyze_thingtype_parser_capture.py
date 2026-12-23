#!/usr/bin/env python3
"""Analyze ThingType parser entry captures for native object identity candidates."""
from __future__ import annotations

import argparse
import csv
import json
import struct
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

def decode_event(event: dict[str, Any]) -> dict[str, Any]:
    memory = event.get("memory") or {}
    raw_hex = memory.get("rcx")
    row: dict[str, Any] = {
        "sequence": event.get("sequence"),
        "thread_id": event.get("thread_id"),
        "pc": event.get("pc"),
        "return_address": event.get("return_address"),
        "rcx": (event.get("args") or {}).get("rcx"),
        "rdx": (event.get("args") or {}).get("rdx"),
        "category_enum": None,
        "category": None,
        "thingtype_id": None,
        "status": "unreadable_rcx_snapshot",
        "rdx_prefix_hex": (memory.get("rdx") or "")[:128],
    }
    if not isinstance(raw_hex, str):
        return row
    try:
        raw = bytes.fromhex(raw_hex)
    except ValueError:
        row["status"] = "invalid_rcx_hex"
        return row
    if len(raw) < 0x24:
        row["status"] = "short_rcx_snapshot"
        return row
    category = struct.unpack_from("<I", raw, 0x1C)[0]
    thing_id = struct.unpack_from("<I", raw, 0x20)[0]
    row["category_enum"] = category
    row["thingtype_id"] = thing_id
    info = CATEGORIES.get(category)
    if info is None:
        row["status"] = "category_out_of_range"
        return row
    name, min_id, max_id = info
    row["category"] = name
    row["status"] = "candidate" if min_id <= thing_id <= max_id else "id_out_of_range"
    return row

def analyze(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            event = json.loads(line)
            if event.get("kind") != "thingtype_parser_enter":
                continue
            row = decode_event(event)
            row["line_number"] = line_number
            rows.append(row)
    candidates = [row for row in rows if row["status"] == "candidate"]
    summary = {
        "status": "PASS" if rows else "NO_PARSER_EVENTS",
        "input": str(path),
        "parser_event_count": len(rows),
        "candidate_count": len(candidates),
        "unique_candidate_thingtypes": len({(r['category'], r['thingtype_id']) for r in candidates}),
        "category_counts": dict(Counter(r["category"] for r in candidates)),
        "status_counts": dict(Counter(r["status"] for r in rows)),
        "caller_return_addresses": dict(Counter(r["return_address"] for r in rows)),
        "interpretation_limit": [
            "This tests whether RCX memory at offsets +0x1C/+0x20 resembles a native ThingType category/ID pair.",
            "A candidate must be confirmed against the parser's actual ABI and a correlated KDAT object/group; range plausibility alone is not identity proof.",
            "The RDX prefix is preserved as raw stream-context evidence and is not decoded as an InputMessage layout.",
        ],
    }
    return summary, rows

def self_test() -> None:
    raw = bytearray(0x80)
    struct.pack_into("<I", raw, 0x1C, 2)
    struct.pack_into("<I", raw, 0x20, 123)
    event = {
        "kind": "thingtype_parser_enter", "sequence": 1, "thread_id": 7,
        "pc": "0x14028ecd0", "return_address": "0x140123456",
        "args": {"rcx": "0x1000", "rdx": "0x2000"},
        "memory": {"rcx": raw.hex(), "rdx": "aabbccdd"},
    }
    row = decode_event(event)
    if row["status"] != "candidate" or row["category"] != "Effect" or row["thingtype_id"] != 123:
        raise ValueError("parser RCX ThingType identity self-test failed")

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            self_test()
            print(json.dumps({"status": "PASS", "self_test": "parser RCX ThingType fields"}, indent=2))
            return 0
        summary, rows = analyze(args.input.resolve())
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "parser_capture_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        fields = ["line_number", "sequence", "thread_id", "pc", "return_address", "rcx", "rdx", "category_enum", "category", "thingtype_id", "status", "rdx_prefix_hex"]
        with (args.output_dir / "parser_thingtype_candidates.csv").open("w", newline="", encoding="utf-8") as handle:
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