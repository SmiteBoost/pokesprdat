#!/usr/bin/env python3
"""Analyze runtime KIDX-to-reader seek events for native Item ThingType 383."""
from __future__ import annotations

import argparse
import csv
import gzip
import json
from pathlib import Path
from typing import Any, Iterable

EXPECTED_KIDX = tuple(range(171, 180)) + (200950,)
CSV_FIELDS = (
    "kidx", "thingtype_category", "thingtype_id", "kidx_table_index",
    "reader_index", "reader_offset", "reader_pointer_from_table",
    "reader_pointer_actual", "seek_offset_actual",
    "reader_pointer_matches_table", "seek_offset_matches_table",
    "row_pointer", "cache_node_pointer", "seek_callsite_rva",
    "seek_return_rva", "index_entry_error",
)


def parse_events(lines: Iterable[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    events: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for line_number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
            if isinstance(value, dict):
                events.append(value)
            else:
                errors.append({"line": line_number, "error": "JSON value is not an object"})
        except json.JSONDecodeError as exc:
            errors.append({"line": line_number, "error": str(exc)})
    return events, errors


def analyze_events(events: list[dict[str, Any]], parse_errors: list[dict[str, Any]]) -> dict[str, Any]:
    expected = set(EXPECTED_KIDX)
    target_seeks = [
        event for event in events
        if event.get("kind") == "kidx_fallback_seek"
        and event.get("thingtype_category") == 0
        and event.get("thingtype_id") == 383
        and event.get("kidx") in expected
    ]
    target_enters = [
        event for event in events
        if event.get("kind") == "kidx_fallback_lookup_enter"
        and event.get("thingtype_category") == 0
        and event.get("thingtype_id") == 383
        and event.get("kidx") in expected
    ]
    target_without_seek = [
        event for event in events
        if event.get("kind") == "kidx_fallback_lookup_without_seek"
        and event.get("thingtype_category") == 0
        and event.get("thingtype_id") == 383
        and event.get("kidx") in expected
    ]
    seen = {int(event["kidx"]) for event in target_seeks}
    missing = [kidx for kidx in EXPECTED_KIDX if kidx not in seen]
    mismatches = [
        event for event in target_seeks
        if event.get("reader_pointer_matches_table") is not True
        or event.get("seek_offset_matches_table") is not True
    ]
    if mismatches:
        status = "MISMATCH"
    elif not missing and not parse_errors:
        status = "PASS"
    else:
        status = "INCOMPLETE"

    rows_by_kidx: dict[str, list[dict[str, Any]]] = {}
    for event in target_seeks:
        rows_by_kidx.setdefault(str(event["kidx"]), []).append({
            field: event.get(field) for field in CSV_FIELDS
        })
    return {
        "status": status,
        "expected_kidx": list(EXPECTED_KIDX),
        "expected_count": len(EXPECTED_KIDX),
        "observed_unique_kidx": sorted(seen),
        "observed_unique_count": len(seen),
        "missing_kidx": missing,
        "target_fallback_enter_count": len(target_enters),
        "target_fallback_seek_count": len(target_seeks),
        "target_fallback_without_seek_count": len(target_without_seek),
        "mismatch_count": len(mismatches),
        "mismatch_rows": mismatches,
        "rows_by_kidx": rows_by_kidx,
        "parse_error_count": len(parse_errors),
        "parse_errors": parse_errors,
        "total_event_count": len(events),
        "all_fallback_seek_count": sum(
            event.get("kind") == "kidx_fallback_seek" for event in events
        ),
    }


def write_outputs(output_dir: Path, events: list[dict[str, Any]], summary: dict[str, Any]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = [
        {field: event.get(field) for field in CSV_FIELDS}
        for event in events
        if event.get("kind") == "kidx_fallback_seek"
        and event.get("thingtype_category") == 0
        and event.get("thingtype_id") == 383
        and event.get("kidx") in set(EXPECTED_KIDX)
    ]
    with (output_dir / "item383_kidx_reader_offsets.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    (output_dir / "item383_kidx_reader_offsets_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    lines = [
        "# Item 383 KIDX reader offset analysis",
        "",
        f"**Status: {summary['status']}**",
        "",
        f"- Expected KIDX values: {summary['expected_count']}",
        f"- Observed unique KIDX values: {summary['observed_unique_count']}",
        f"- Missing KIDX values: {summary['missing_kidx']}",
        f"- Matching fallback entries: {summary['target_fallback_enter_count']}",
        f"- Actual seek events: {summary['target_fallback_seek_count']}",
        f"- Fallback entries without seek: {summary['target_fallback_without_seek_count']}",
        f"- Mismatched reader/offset rows: {summary['mismatch_count']}",
        f"- JSON parse errors: {summary['parse_error_count']}",
        "",
        "| KIDX | Reader index | Offset | Reader match | Offset match |",
        "|---:|---:|---:|---|---|",
    ]
    for kidx in EXPECTED_KIDX:
        entries = summary["rows_by_kidx"].get(str(kidx), [])
        if not entries:
            lines.append(f"| {kidx} | — | — | — | — |")
            continue
        for entry in entries:
            lines.append(
                "| {kidx} | {reader} | {offset} | {reader_match} | {offset_match} |".format(
                    kidx=kidx,
                    reader=entry.get("reader_index"),
                    offset=entry.get("seek_offset_actual"),
                    reader_match=entry.get("reader_pointer_matches_table"),
                    offset_match=entry.get("seek_offset_matches_table"),
                )
            )
    lines.extend([
        "",
        "A PASS means all ten expected Item 383 KIDX values were observed in the native fallback seek path and both the selected reader pointer and seek offset matched the computed 8-byte table row. It does not by itself prove pixel decoding or final Redemption SPR mapping.",
        "",
        "A missing seek event may mean the KIDX was served from cache; it is not proof that the KIDX is invalid.",
    ])
    (output_dir / "item383_kidx_reader_offsets_report.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )


def self_test() -> None:
    fixture = []
    for index, kidx in enumerate(EXPECTED_KIDX):
        fixture.append(json.dumps({
            "kind": "kidx_fallback_lookup_enter",
            "thingtype_category": 0,
            "thingtype_id": 383,
            "kidx": kidx,
        }))
        fixture.append(json.dumps({
            "kind": "kidx_fallback_seek",
            "thingtype_category": 0,
            "thingtype_id": 383,
            "kidx": kidx,
            "reader_index": index % 2,
            "reader_offset": 0x1000 + index * 64,
            "seek_offset_actual": 0x1000 + index * 64,
            "reader_pointer_matches_table": True,
            "seek_offset_matches_table": True,
        }))
    events, errors = parse_events(fixture)
    summary = analyze_events(events, errors)
    if summary["status"] != "PASS" or summary["observed_unique_count"] != 10:
        raise SystemExit("complete KIDX mapping self-test failed")
    broken = [dict(event) for event in events]
    next(event for event in broken if event.get("kind") == "kidx_fallback_seek")[
        "seek_offset_matches_table"
    ] = False
    if analyze_events(broken, [])["status"] != "MISMATCH":
        raise SystemExit("mismatched seek self-test failed")
    partial = [event for event in events if event.get("kidx") != 200950]
    if analyze_events(partial, [])["status"] != "INCOMPLETE":
        raise SystemExit("incomplete KIDX mapping self-test failed")
    if analyze_events(events, [{"line": 99, "error": "fixture"}])["status"] != "INCOMPLETE":
        raise SystemExit("parse-error status self-test failed")
    print(json.dumps({
        "status": "PASS",
        "expected_kidx_count": len(EXPECTED_KIDX),
        "complete_mapping": "PASS",
        "mismatch_detection": "PASS",
        "incomplete_detection": "PASS",
    }, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("Saidas/pxg_item383_kidx_offset_analysis_20261225"),
    )
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if args.input is None:
        parser.error("--input is required unless --self-test is used")
    if args.input.suffix.lower() == ".gz":
        with gzip.open(args.input, "rt", encoding="utf-8") as handle:
            events, errors = parse_events(handle)
    else:
        with args.input.open("r", encoding="utf-8") as handle:
            events, errors = parse_events(handle)
    summary = analyze_events(events, errors)
    write_outputs(args.output_dir, events, summary)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
