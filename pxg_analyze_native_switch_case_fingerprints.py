#!/usr/bin/env python3
"""Summarize native ThingType switch cases by reachable stream-reader calls.

Input directory must contain PE64 outputs from pxg_scan_native_pe_loader_xrefs.py:
  thingtype_u16_dispatch.csv
  switch_tables.json
  xref_functions.json

This is a static control-flow fingerprint, not a semantic DAT attribute decoder.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

IMAGE_BASE = 0x140000000
PARSER_RVA = 0x28ECD0
DISPATCH_CONTINUE_RVA = 0x28EEB0
HELPERS = {
    0x46FFB0: "U8",
    0x470070: "U16",
    0x470130: "U32",
    0x470240: "U64",
    0x470320: "STR_U16LEN",
    0x46FF70: "SKIP",
}


def immediate_rva(operands: str) -> int | None:
    match = re.search(r"0x([0-9a-fA-F]+)", operands)
    if not match:
        return None
    value = int(match.group(1), 16)
    if IMAGE_BASE <= value < IMAGE_BASE + 0x10000000:
        return value - IMAGE_BASE
    return None


def successors(item: dict, next_rva: int | None, by_rva: dict[int, dict]) -> list[int]:
    mnemonic = item["mnemonic"]
    target = immediate_rva(item["operands"])
    if mnemonic in {"ret", "retq", "ud2", "int3"}:
        return []
    if mnemonic == "jmp":
        return [target] if target in by_rva else []
    if (mnemonic.startswith("j") and mnemonic != "jmp") or mnemonic.startswith("loop"):
        return [value for value in (target, next_rva) if value in by_rva]
    return [next_rva] if next_rva in by_rva else []


def reachable_reader_calls(start: int, by_rva: dict[int, dict], next_by_rva: dict[int, int | None]):
    pending = [start]
    visited: set[int] = set()
    calls: list[tuple[int, str]] = []
    indirect_calls: list[int] = []
    while pending:
        rva = pending.pop()
        if rva == DISPATCH_CONTINUE_RVA or rva in visited or rva not in by_rva:
            continue
        visited.add(rva)
        item = by_rva[rva]
        if item["mnemonic"] == "call":
            target = immediate_rva(item["operands"])
            if target in HELPERS:
                calls.append((rva, HELPERS[target]))
            elif target is None or "ptr [" in item["operands"]:
                indirect_calls.append(rva)
        pending.extend(successors(item, next_by_rva[rva], by_rva))
    return sorted(calls), sorted(indirect_calls), len(visited)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--output-csv", type=Path)
    parser.add_argument("--output-summary", type=Path)
    args = parser.parse_args()

    input_dir = args.input_dir
    dispatch_path = input_dir / "thingtype_u16_dispatch.csv"
    tables_path = input_dir / "switch_tables.json"
    functions_path = input_dir / "xref_functions.json"
    for path in (dispatch_path, tables_path, functions_path):
        if not path.is_file():
            raise SystemExit(f"missing input: {path}")

    with dispatch_path.open(encoding="utf-8-sig", newline="") as handle:
        cases = list(csv.DictReader(handle))
    tables = json.loads(tables_path.read_text(encoding="utf-8"))
    functions = json.loads(functions_path.read_text(encoding="utf-8"))
    function = next((item for item in functions if item["begin_rva"] == PARSER_RVA), None)
    if function is None:
        raise SystemExit(f"parser function RVA {PARSER_RVA:#x} not found")

    instructions = function["instructions"]
    by_rva = {int(item["rva"]): item for item in instructions}
    next_by_rva = {
        int(item["rva"]): (int(instructions[index + 1]["rva"]) if index + 1 < len(instructions) else None)
        for index, item in enumerate(instructions)
    }

    target_counts = Counter(int(row["target_rva"], 16) for row in cases)
    rows = []
    profile_counts = Counter()
    for case in cases:
        target = int(case["target_rva"], 16)
        calls, indirect_calls, visited_count = reachable_reader_calls(target, by_rva, next_by_rva)
        helper_counts = Counter(name for _, name in calls)
        fingerprint = ",".join(
            f"{name}x{helper_counts[name]}"
            for name in ("U8", "U16", "U32", "U64", "STR_U16LEN", "SKIP")
            if helper_counts[name]
        )
        if target == 0x28EDD0:
            classification = "shared_dynamic_skip_path"
        elif target == 0x28EE50:
            classification = "delegated_virtual_dispatch_path"
        elif calls and indirect_calls:
            classification = "direct_reader_plus_indirect_call"
        elif calls:
            classification = "direct_stream_reader_path"
        elif indirect_calls:
            classification = "indirect_call_path"
        else:
            classification = "no_direct_reader_observed"
        profile_counts[classification] += 1
        rows.append({
            "case_value": int(case["case_value"]),
            "target_rva": f"0x{target:06x}",
            "target_alias_count": target_counts[target],
            "target_in_parser": case["target_in_parser"],
            "instruction_boundary": case["instruction_boundary"],
            "classification": classification,
            "reader_fingerprint": fingerprint,
            "reader_call_sites": ";".join(f"0x{site:x}:{name}" for site, name in calls),
            "indirect_call_sites": ";".join(f"0x{site:x}" for site in indirect_calls),
            "reachable_instruction_count": visited_count,
        })

    output_csv = args.output_csv or input_dir / "thingtype_u16_case_reader_fingerprints.csv"
    output_summary = args.output_summary or input_dir / "thingtype_u16_case_reader_fingerprints_summary.json"
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    table = next((item for item in tables if item.get("status") == "PASS"), {})
    summary = {
        "parser_rva": f"0x{PARSER_RVA:x}",
        "dispatch_continue_rva": f"0x{DISPATCH_CONTINUE_RVA:x}",
        "case_count": len(cases),
        "maximum_case": max((int(row["case_value"]) for row in cases), default=None),
        "unique_target_count": len(target_counts),
        "all_targets_inside_parser": all(row["target_in_parser"].lower() == "true" for row in cases),
        "all_targets_instruction_boundaries": all(row["instruction_boundary"].lower() == "true" for row in cases),
        "profile_case_counts": dict(profile_counts),
        "shared_targets": [
            {
                "target_rva": f"0x{target:06x}",
                "case_count": count,
                "case_values": [
                    int(row["case_value"]) for row in cases if int(row["target_rva"], 16) == target
                ],
            }
            for target, count in target_counts.most_common() if count > 1
        ],
        "scanner_table_status": table.get("status"),
        "scanner_valid_target_count": table.get("valid_target_count"),
        "scanner_instruction_target_count": table.get("instruction_target_count"),
        "scanner_unique_target_count": table.get("unique_target_count"),
        "caveat": (
            "Reachability fingerprints identify native helper calls along the parser control-flow "
            "graph until the main loop continuation. They do not assign semantic attribute names "
            "or prove every dynamic/virtual payload grammar."
        ),
    }
    output_summary.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
