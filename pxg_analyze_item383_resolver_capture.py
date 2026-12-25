#!/usr/bin/env python3
"""Validate per-reference KIDX resolver observations for native Item ThingType 383."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

TARGET_CATEGORY = 0
TARGET_THINGTYPE_ID = 383
EXPECTED = [
    {"reference_index": 0, "kidx": 171, "a": 0, "b": 0},
    {"reference_index": 1, "kidx": 200950, "a": 0, "b": 1},
    {"reference_index": 2, "kidx": 172, "a": 0, "b": 0},
    {"reference_index": 3, "kidx": 200950, "a": 0, "b": 1},
    {"reference_index": 4, "kidx": 173, "a": 0, "b": 0},
    {"reference_index": 5, "kidx": 200950, "a": 0, "b": 1},
    {"reference_index": 6, "kidx": 174, "a": 0, "b": 0},
    {"reference_index": 7, "kidx": 200950, "a": 0, "b": 1},
    {"reference_index": 8, "kidx": 175, "a": 0, "b": 0},
    {"reference_index": 9, "kidx": 200950, "a": 0, "b": 1},
    {"reference_index": 10, "kidx": 176, "a": 0, "b": 0},
    {"reference_index": 11, "kidx": 200950, "a": 0, "b": 1},
    {"reference_index": 12, "kidx": 177, "a": 0, "b": 0},
    {"reference_index": 13, "kidx": 200950, "a": 0, "b": 1},
    {"reference_index": 14, "kidx": 178, "a": 0, "b": 0},
    {"reference_index": 15, "kidx": 200950, "a": 0, "b": 1},
    {"reference_index": 16, "kidx": 179, "a": 0, "b": 0},
    {"reference_index": 17, "kidx": 200950, "a": 0, "b": 1},
]
EVENT_KINDS = {
    "kidx_image_resolver_context_result",
    "kidx_image_resolver_context_image_update",
    "kidx_image_resolver_context_update",
}


def read_events(path: Path) -> list[dict[str, Any]]:
    events = []
    with path.open("r", encoding="utf-8-sig") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError("invalid JSON at line {}: {}".format(line_number, exc)) from exc
            if isinstance(event, dict):
                event["_line"] = line_number
                events.append(event)
    return events


def analyze(events: list[dict[str, Any]]) -> dict[str, Any]:
    rows: dict[int, dict[str, Any]] = {}
    invalid_target_events = []
    for event in events:
        kind = event.get("kind")
        if kind not in EVENT_KINDS:
            continue
        if event.get("thingtype_category") != TARGET_CATEGORY or event.get("thingtype_id") != TARGET_THINGTYPE_ID:
            continue
        index = event.get("reference_index")
        if not isinstance(index, int) or not 0 <= index < len(EXPECTED):
            invalid_target_events.append({
                "line": event.get("_line"),
                "reason": "missing or out-of-range reference_index",
                "event": event,
            })
            continue
        row = rows.setdefault(index, {
            **EXPECTED[index],
            "observed": False,
            "event_lines": [],
            "image_resolved": False,
            "image_vector_valid": False,
            "pixel_count_matches_dimensions": False,
            "image_width": None,
            "image_height": None,
            "pixel_count": None,
            "calls": 0,
            "context_source": None,
            "callsite_rva": None,
            "thingtype_pointer": None,
            "record_pointer": None,
            "kidx_argument_matches_record": None,
            "a_observed": None,
            "b_observed": None,
            "kidx_observed": None,
            "context_valid": None,
        })
        row["event_lines"].append(event.get("_line"))
        row["observed"] = True
        row["calls"] = max(row["calls"], int(event.get("calls") or 0))
        for source, target in (
            ("context_source", "context_source"),
            ("callsite_rva", "callsite_rva"),
            ("thingtype_pointer", "thingtype_pointer"),
            ("record_pointer", "record_pointer"),
            ("kidx_argument_matches_record", "kidx_argument_matches_record"),
            ("a", "a_observed"),
            ("b", "b_observed"),
            ("kidx", "kidx_observed"),
            ("context_valid", "context_valid"),
            ("image_width", "image_width"),
            ("image_height", "image_height"),
            ("pixel_count", "pixel_count"),
            ("image_resolved", "image_resolved"),
            ("image_vector_valid", "image_vector_valid"),
            ("pixel_count_matches_dimensions", "pixel_count_matches_dimensions"),
        ):
            if source in event and event[source] is not None:
                row[target] = event[source]
    for row in rows.values():
        row["mapping_matches"] = (
            row["kidx_observed"] == row["kidx"]
            and row["a_observed"] == row["a"]
            and row["b_observed"] == row["b"]
            and row["kidx_argument_matches_record"] is True
            and row["context_valid"] is True
        )
    result_rows = [rows.get(item["reference_index"], {
        **item,
        "observed": False,
        "event_lines": [],
        "image_resolved": False,
        "image_vector_valid": False,
        "pixel_count_matches_dimensions": False,
        "image_width": None,
        "image_height": None,
        "pixel_count": None,
        "calls": 0,
        "context_source": None,
        "callsite_rva": None,
        "thingtype_pointer": None,
        "record_pointer": None,
        "kidx_argument_matches_record": None,
        "a_observed": None,
        "b_observed": None,
        "kidx_observed": None,
        "context_valid": None,
        "mapping_matches": False,
    }) for item in EXPECTED]
    observed = sum(row["observed"] for row in result_rows)
    mapped = sum(row["mapping_matches"] for row in result_rows)
    resolved = sum(row["image_resolved"] and row["image_vector_valid"] and row["pixel_count_matches_dimensions"] for row in result_rows)
    return {
        "status": "PASS" if observed == len(EXPECTED) and mapped == len(EXPECTED) else "INCOMPLETE",
        "target": {"category": TARGET_CATEGORY, "thingtype_id": TARGET_THINGTYPE_ID},
        "expected_reference_count": len(EXPECTED),
        "observed_reference_count": observed,
        "mapping_valid_reference_count": mapped,
        "valid_image_reference_count": resolved,
        "missing_reference_indices": [row["reference_index"] for row in result_rows if not row["observed"]],
        "mapping_mismatch_indices": [row["reference_index"] for row in result_rows if row["observed"] and not row["mapping_matches"]],
        "invalid_target_events": invalid_target_events,
        "references": result_rows,
        "note": "PASS means all 18 frame-reference contexts were observed and their KIDX/A/B tuples match the committed native ThingType vector. Image validity is reported separately; unresolved images do not invalidate the context mapping.",
    }


def write_outputs(result: dict[str, Any], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "item383_resolver_summary.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    fields = [
        "reference_index", "kidx", "a", "b", "observed", "mapping_matches",
        "context_valid", "context_source", "callsite_rva", "calls",
        "image_resolved", "image_vector_valid", "image_width", "image_height",
        "pixel_count", "pixel_count_matches_dimensions", "thingtype_pointer",
        "record_pointer", "kidx_observed", "a_observed", "b_observed", "event_lines",
    ]
    with (output_dir / "item383_resolver_references.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in result["references"]:
            writer.writerow({key: json.dumps(row.get(key), ensure_ascii=False) if isinstance(row.get(key), list) else row.get(key) for key in fields})
    lines = [
        "# Item 383 KIDX resolver capture analysis",
        "",
        "- Status: **{}**".format(result["status"]),
        "- Expected references: {}".format(result["expected_reference_count"]),
        "- Observed contexts: {}".format(result["observed_reference_count"]),
        "- Exact KIDX/A/B matches: {}".format(result["mapping_valid_reference_count"]),
        "- Valid decoded images: {}".format(result["valid_image_reference_count"]),
        "- Missing reference indices: {}".format(result["missing_reference_indices"]),
        "- Mapping mismatch indices: {}".format(result["mapping_mismatch_indices"]),
        "",
        "| Ref | KIDX | A | B | Observed | Exact tuple | Image valid | Dimensions | Pixels |",
        "|---:|---:|---:|---:|:---:|:---:|:---:|---:|---:|",
    ]
    for row in result["references"]:
        dims = "{}x{}".format(row["image_width"], row["image_height"]) if row["image_width"] is not None else ""
        lines.append("| {reference_index} | {kidx} | {a} | {b} | {observed} | {mapping_matches} | {image_resolved} | {dims} | {pixel_count} |".format(**row, dims=dims))
    lines.extend(["", result["note"], ""])
    (output_dir / "item383_resolver_analysis.md").write_text("\n".join(lines), encoding="utf-8")


def self_test() -> None:
    fixture = []
    for item in EXPECTED:
        fixture.append({
            "kind": "kidx_image_resolver_context_result",
            "thingtype_category": 0,
            "thingtype_id": 383,
            "context_valid": True,
            "kidx_argument_matches_record": True,
            "reference_index": item["reference_index"],
            "kidx": item["kidx"],
            "a": item["a"],
            "b": item["b"],
            "image_resolved": item["reference_index"] % 2 == 0,
            "image_vector_valid": True,
            "pixel_count_matches_dimensions": True,
            "image_width": 32,
            "image_height": 32,
            "pixel_count": 1024,
            "calls": 1,
        })
    result = analyze(fixture)
    assert result["status"] == "PASS"
    assert result["observed_reference_count"] == 18
    assert result["mapping_valid_reference_count"] == 18
    assert result["valid_image_reference_count"] == 9
    incomplete = analyze(fixture[:-1])
    assert incomplete["status"] == "INCOMPLETE"
    assert incomplete["missing_reference_indices"] == [17]
    # Context can become valid after the initial resolver result. Verify the update event is merged.
    delayed = [dict(item) for item in fixture]
    delayed[0]["context_valid"] = False
    delayed[0]["kidx_argument_matches_record"] = False
    delayed[0]["kind"] = "kidx_image_resolver_context_result"
    update = dict(delayed[0])
    update["kind"] = "kidx_image_resolver_context_update"
    update["context_valid"] = True
    update["kidx_argument_matches_record"] = True
    merged = analyze([*delayed[1:], delayed[0], update])
    assert merged["mapping_valid_reference_count"] == 18
    wrong = [dict(item) for item in fixture]
    wrong[0]["a"] = 9
    mismatch = analyze(wrong)
    assert mismatch["mapping_mismatch_indices"] == [0]
    print("Item 383 resolver analyzer self-test: PASS")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("Saidas/pxg_item383_resolver_analysis_20261225"))
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--require-complete", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if args.input is None:
        parser.error("--input is required unless --self-test is used")
    result = analyze(read_events(args.input))
    write_outputs(result, args.output_dir)
    print(json.dumps({
        "status": result["status"],
        "observed_reference_count": result["observed_reference_count"],
        "mapping_valid_reference_count": result["mapping_valid_reference_count"],
        "valid_image_reference_count": result["valid_image_reference_count"],
        "missing_reference_indices": result["missing_reference_indices"],
        "mapping_mismatch_indices": result["mapping_mismatch_indices"],
        "output_dir": str(args.output_dir),
    }, indent=2))
    return 1 if args.require_complete and result["status"] != "PASS" else 0


if __name__ == "__main__":
    raise SystemExit(main())
