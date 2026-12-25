#!/usr/bin/env python3
"""Analyze a filtered native ThingType scan for the 45 offset-4 KIDX keys."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


TARGET_KIDX = (
    2, 11515, 25302, 35615, 45549, 58042, 68357, 84406, 99160,
    110940, 120524, 130277, 139864, 143277, 146035, 148507, 150045,
    151978, 153534, 156033, 158698, 162290, 168705, 174036, 177877,
    183841, 188879, 195849, 205999, 217009, 218286, 228897, 236749,
    239433, 241146, 244552, 247927, 252216, 258515, 265798, 270648,
    275431, 286150, 291482, 292236,
)
TARGET_SET = set(TARGET_KIDX)


def analyze_events(events: Iterable[dict[str, Any]]) -> dict[str, Any]:
    started = None
    completed = None
    inventory = None
    matches: list[dict[str, Any]] = []
    resolver_events: list[dict[str, Any]] = []
    event_counts: Counter[str] = Counter()
    scanned_batches: set[int] = set()

    for event in events:
        kind = event.get("kind", "unknown")
        event_counts[kind] += 1
        if kind == "thingtype_frame_reference_snapshot_started":
            started = event
        elif kind == "thingtype_frame_reference_snapshot_complete":
            completed = event
        elif kind == "getthingtypes_inventory":
            inventory = event
        elif kind == "thingtype_frame_reference_batch":
            batch_index = event.get("batch_index")
            if isinstance(batch_index, int):
                scanned_batches.add(batch_index)
            for obj in event.get("objects") or []:
                slots = obj.get("slots") or []
                for reference_index, ref in enumerate(obj.get("frame_ref_records") or []):
                    try:
                        kidx = int(ref.get("kidx"))
                    except (TypeError, ValueError):
                        continue
                    if kidx not in TARGET_SET:
                        continue
                    base = {
                        "kidx": kidx,
                        "namespace": "low" if kidx < 2967 else "high",
                        "reference_index": reference_index,
                        "a": ref.get("a"),
                        "b": ref.get("b"),
                        "thingtype_pointer": obj.get("object_pointer"),
                        "frame_ref_count": obj.get("frame_ref_count"),
                        "frame_ref_vector_error": obj.get("frame_ref_vector_error"),
                        "frame_ref_vector_truncated": obj.get("frame_ref_vector_truncated"),
                        "frame_width": obj.get("frame_width_u8"),
                        "frame_height": obj.get("frame_height_u8"),
                        "layers": obj.get("layers"),
                        "pattern_x": obj.get("pattern_x"),
                        "pattern_y": obj.get("pattern_y"),
                        "pattern_z": obj.get("pattern_z"),
                        "animation_phases": obj.get("animation_phases"),
                        "object_memory_error": obj.get("object_memory_error"),
                    }
                    if slots:
                        for slot in slots:
                            matches.append({
                                **base,
                                "category": slot.get("category_name", slot.get("category")),
                                "thingtype_id": slot.get("thingtype_id"),
                            })
                    else:
                        matches.append({**base, "category": None, "thingtype_id": None})
        elif kind.startswith("kidx_image_resolver_"):
            if event.get("kidx") in TARGET_SET:
                resolver_events.append(event)

    seen = {row["kidx"] for row in matches}
    missing = [kidx for kidx in TARGET_KIDX if kidx not in seen]
    scan_complete = completed is not None
    if scan_complete:
        scan_complete = (
            completed.get("captured_object_count") == completed.get("unique_object_count")
            and completed.get("omitted_object_count", 0) == 0
            and completed.get("read_error_count", 0) == 0
            and completed.get("truncated_vector_count", 0) == 0
            and completed.get("total_reference_records_omitted", 0) == 0
            and completed.get("kidx_filter_enabled") is True
        )

    key_counts = Counter(row["kidx"] for row in matches)
    return {
        "status": "PASS" if scan_complete else "INCOMPLETE",
        "target_kidx_count": len(TARGET_KIDX),
        "observed_kidx_count": len(seen),
        "missing_kidx": missing,
        "match_row_count": len(matches),
        "match_counts_by_kidx": {str(k): key_counts[k] for k in sorted(key_counts)},
        "matches": matches,
        "resolver_event_count": len(resolver_events),
        "resolver_events": resolver_events,
        "started": started,
        "completed": completed,
        "inventory": inventory,
        "event_counts": dict(event_counts),
        "emitted_batch_indices": sorted(scanned_batches),
    }


def write_outputs(result: dict[str, Any], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    summary = {key: value for key, value in result.items() if key not in ("matches", "resolver_events")}
    summary["matches_file"] = "kidx_matches.csv"
    summary["resolver_events_file"] = "kidx_resolver_events.json"
    (output_dir / "kidx_filtered_scan_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    fields = [
        "kidx", "namespace", "category", "thingtype_id", "reference_index", "a", "b",
        "frame_ref_count", "frame_width", "frame_height", "layers", "pattern_x",
        "pattern_y", "pattern_z", "animation_phases", "thingtype_pointer",
        "frame_ref_vector_error", "frame_ref_vector_truncated", "object_memory_error",
    ]
    with (output_dir / "kidx_matches.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(result["matches"])

    (output_dir / "kidx_resolver_events.json").write_text(
        json.dumps(result["resolver_events"], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def self_test() -> int:
    sample = [
        {"kind": "thingtype_frame_reference_snapshot_started", "selected_object_count": 1},
        {"kind": "getthingtypes_inventory"},
        {
            "kind": "thingtype_frame_reference_batch",
            "batch_index": 0,
            "objects": [{
                "object_pointer": "0x1234",
                "slots": [{"category": 0, "category_name": "Item", "thingtype_id": 100}],
                "frame_ref_count": 2,
                "frame_ref_records": [{"kidx": 1, "a": 0, "b": 0}, {"kidx": 2, "a": 0, "b": 0}],
            }],
        },
        {
            "kind": "kidx_image_resolver_result",
            "kidx": 2,
            "image_resolved": False,
        },
        {
            "kind": "thingtype_frame_reference_snapshot_complete",
            "unique_object_count": 1,
            "captured_object_count": 1,
            "omitted_object_count": 0,
            "read_error_count": 0,
            "truncated_vector_count": 0,
            "total_reference_records_omitted": 0,
            "kidx_filter_enabled": True,
        },
    ]
    result = analyze_events(sample)
    if result["status"] != "PASS" or result["observed_kidx_count"] != 1:
        raise SystemExit("complete filtered scan self-test failed")
    row = result["matches"][0]
    if (row["kidx"], row["category"], row["thingtype_id"], row["reference_index"]) != (2, "Item", 100, 1):
        raise SystemExit("KIDX match identity self-test failed")
    if result["resolver_event_count"] != 1:
        raise SystemExit("resolver event filter self-test failed")

    incomplete = analyze_events(sample[:-1])
    if incomplete["status"] != "INCOMPLETE":
        raise SystemExit("missing completion event self-test failed")
    print(json.dumps({"status": "PASS", "target_kidx_count": len(TARGET_KIDX)}))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("Saidas/pxg_offset4_kidx_filtered_scan_analysis"))
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        return self_test()
    if args.input is None or not args.input.is_file():
        parser.error("--input must point to an existing JSONL capture")

    events = []
    with args.input.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"Invalid JSON at line {line_number}: {exc}") from exc
            if isinstance(event, dict):
                events.append(event)

    result = analyze_events(events)
    write_outputs(result, args.output_dir)
    print(json.dumps({
        "status": result["status"],
        "observed_kidx_count": result["observed_kidx_count"],
        "missing_kidx": result["missing_kidx"],
        "match_row_count": result["match_row_count"],
        "resolver_event_count": result["resolver_event_count"],
        "output_dir": str(args.output_dir),
    }, indent=2, ensure_ascii=False))
    return 0 if result["status"] == "PASS" else 3


if __name__ == "__main__":
    sys.exit(main())
