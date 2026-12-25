#!/usr/bin/env python3
"""Validate and analyze a runtime capture of the PXG global generic skip map."""
from __future__ import annotations

import argparse
import csv
import json
import struct
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT / "Saidas/pxg_global_skip_map_capture.jsonl"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_global_skip_map_analysis_20261225"

GENERIC_RANGES = (
    (1, 8), (11, 21), (23, 24), (27, 28), (30, 32), (34, 34),
    (36, 99), (106, 106), (122, 122), (136, 143), (145, 155),
    (157, 160), (170, 170), (175, 175), (178, 178), (180, 180),
)


def generic_case_ids() -> list[int]:
    return [value for first, last in GENERIC_RANGES for value in range(first, last + 1)]


def load_capture(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    records = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    enter = next((item for item in records if item.get("kind") == "global_skip_map_enter"), None)
    complete = next((item for item in records if item.get("kind") == "global_skip_map_complete"), None)
    if enter is None or complete is None:
        raise ValueError("capture must contain global_skip_map_enter and global_skip_map_complete")
    return enter, complete


def analyze(enter: dict[str, Any], complete: dict[str, Any]) -> dict[str, Any]:
    stream = enter.get("stream") or {}
    tree = complete.get("tree") or {}
    entries = stream.get("entries") or []
    tree_entries = tree.get("entries") or []

    if enter.get("manager_pointer") != complete.get("manager_pointer"):
        raise ValueError("manager pointer changed between writer entry and completion")
    if enter.get("manager_matches_global_things") is not True:
        raise ValueError("captured manager is not confirmed equal to live g_things")
    if stream.get("error"):
        raise ValueError("stream extraction error: {}".format(stream["error"]))
    if tree.get("error") or tree.get("truncated"):
        raise ValueError("tree traversal failed or was truncated")
    if stream.get("entry_count") != len(entries):
        raise ValueError("stream entry count does not match extracted entry list")
    if tree.get("visited_count") != len(tree_entries):
        raise ValueError("tree visited count does not match extracted tree entries")
    if int(tree.get("declared_count", -1)) != len(tree_entries):
        raise ValueError("tree declared count does not match extracted tree entries")

    normalized_tree = [
        {"attribute_id": item.get("attribute_id"), "skip_size_or_mode": item.get("skip_size_or_mode")}
        for item in tree_entries
    ]
    if entries != normalized_tree:
        raise ValueError("input table entries differ from the post-load manager tree")

    expected_hex = b"".join(
        struct.pack("<HH", int(item["attribute_id"]), int(item["skip_size_or_mode"]))
        for item in entries
    )
    expected_hex = struct.pack("<H", len(entries)).hex() + expected_hex.hex()
    if stream.get("raw_table_hex") != expected_hex:
        raise ValueError("raw table bytes do not match decoded U16 records")

    ids = [int(item["attribute_id"]) for item in entries]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate attribute IDs in global skip map")

    generic = generic_case_ids()
    mapping = {int(item["attribute_id"]): int(item["skip_size_or_mode"]) for item in entries}
    explicit = [
        {"attribute_id": case_id, "skip_size_or_mode": mapping[case_id],
         "mode": "u16_length_prefixed" if mapping[case_id] == 0xFFFF else "fixed_bytes"}
        for case_id in generic if case_id in mapping
    ]
    absent = [case_id for case_id in generic if case_id not in mapping]
    distribution: dict[str, int] = {}
    for value in mapping.values():
        key = str(value)
        distribution[key] = distribution.get(key, 0) + 1

    return {
        "runtime_capture": {
            "module": "pxgme.exe",
            "hook_rva": "0x2851B0",
            "manager_matches_global_things": enter["manager_matches_global_things"],
            "manager_pointer": enter["manager_pointer"],
            "global_things_pointer": enter.get("global_things_pointer"),
            "reader_cursor_at_table": stream.get("cursor"),
            "buffer_size": stream.get("buffer_size"),
            "entry_count": len(entries),
            "tree_count": len(tree_entries),
            "declared_tree_count": tree.get("declared_count"),
            "tree_error": tree.get("error"),
            "tree_truncated": tree.get("truncated"),
            "raw_table_hex": stream.get("raw_table_hex"),
            "raw_entries_match_tree": True,
        },
        "generic_case_analysis": {
            "generic_case_count": len(generic),
            "explicit_map_entry_count": len(explicit),
            "absent_entry_count": len(absent),
            "explicit_entries": explicit,
            "absent_entries": absent,
            "interpretation": (
                "The generic handler returns without skipping payload bytes when the case ID "
                "is absent from the global map. For present IDs, 0xFFFF means read a U16 "
                "length and skip that many bytes; all other values mean skip that fixed number."
            ),
        },
        "full_map_distribution": distribution,
        "all_entries": entries,
    }


def write_outputs(analysis: dict[str, Any], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    entries = analysis["all_entries"]
    generic = generic_case_ids()
    mapping = {int(item["attribute_id"]): int(item["skip_size_or_mode"]) for item in entries}

    with (output_dir / "pxg_global_skip_map_entries.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["attribute_id", "skip_size_or_mode", "mode"])
        for item in entries:
            value = int(item["skip_size_or_mode"])
            writer.writerow([item["attribute_id"], value,
                             "u16_length_prefixed" if value == 0xFFFF else "fixed_byte_skip"])

    with (output_dir / "pxg_global_skip_map_generic_cases.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["attribute_id", "has_map_entry", "skip_size_or_mode", "mode", "parser_behavior"])
        for case_id in generic:
            value = mapping.get(case_id)
            if value is None:
                writer.writerow([case_id, "false", "", "no_entry", "zero_bytes_skipped"])
            else:
                mode = "u16_length_prefixed" if value == 0xFFFF else "fixed_bytes"
                behavior = "read_u16_length_then_skip_payload" if value == 0xFFFF else "skip_fixed_bytes"
                writer.writerow([case_id, "true", value, mode, behavior])

    (output_dir / "pxg_global_skip_map_analysis.json").write_text(
        json.dumps(analysis, indent=2) + "\n", encoding="utf-8"
    )


def self_test() -> None:
    ids = generic_case_ids()
    assert len(ids) == 120
    entries = [
        {"attribute_id": 98, "skip_size_or_mode": 0xFFFF},
        {"attribute_id": 100, "skip_size_or_mode": 1},
        {"attribute_id": 139, "skip_size_or_mode": 1},
    ]
    raw = struct.pack("<H", len(entries)) + b"".join(
        struct.pack("<HH", item["attribute_id"], item["skip_size_or_mode"]) for item in entries
    )
    raw_hex = raw.hex()
    manager = "0x1000"
    enter = {
        "manager_pointer": manager,
        "manager_matches_global_things": True,
        "global_things_pointer": manager,
        "stream": {
            "cursor": 14, "buffer_size": 4096, "entry_count": len(entries),
            "entries": entries, "raw_table_hex": raw_hex, "error": None,
        },
    }
    tree_entries = [
        {"attribute_id": item["attribute_id"], "skip_size_or_mode": item["skip_size_or_mode"],
         "node_pointer": "0x{:x}".format(0x2000 + index * 0x30)}
        for index, item in enumerate(entries)
    ]
    complete = {
        "manager_pointer": manager,
        "tree": {"visited_count": 3, "declared_count": "3", "entries": tree_entries,
                 "error": None, "truncated": False},
    }
    result = analyze(enter, complete)
    assert result["runtime_capture"]["raw_entries_match_tree"] is True
    assert result["generic_case_analysis"]["generic_case_count"] == 120
    assert result["generic_case_analysis"]["explicit_map_entry_count"] == 2
    assert result["generic_case_analysis"]["absent_entry_count"] == 118
    assert result["generic_case_analysis"]["explicit_entries"][0]["attribute_id"] == 98
    print("global skip-map capture analyzer self-test: PASS")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    enter, complete = load_capture(args.input)
    result = analyze(enter, complete)
    write_outputs(result, args.output_dir)
    print(json.dumps({
        "status": "PASS",
        "map_entry_count": result["runtime_capture"]["entry_count"],
        "generic_case_count": result["generic_case_analysis"]["generic_case_count"],
        "generic_explicit_count": result["generic_case_analysis"]["explicit_map_entry_count"],
        "generic_absent_count": result["generic_case_analysis"]["absent_entry_count"],
        "output_dir": str(args.output_dir),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
