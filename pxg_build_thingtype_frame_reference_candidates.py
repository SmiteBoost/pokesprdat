#!/usr/bin/env python3
"""Build complete per-ThingType frame-reference candidates from getter snapshot JSONL."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

import pxg_build_getthingtypes_id_inventory as id_inventory

ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT / "Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_thingtype_frame_reference_snapshot_analysis_20261224"
CATEGORY_ORDER = ("Item", "Creature", "Effect", "Missile")
CATEGORY_IDS = {name: index for index, name in enumerate(CATEGORY_ORDER)}

CANDIDATE_FIELDS = [
    "category", "thingtype_id", "object_pointer", "frame_width_u8",
    "frame_height_u8", "layers", "pattern_x", "pattern_y", "pattern_z",
    "animation_phases", "frame_ref_count",
    "frame_ref_count_matches_pattern_product", "frame_ref_vector_truncated",
    "frame_ref_vector_error", "frame_ref_records_json", "snapshot_slot_count",
]
REFERENCE_FIELDS = [
    "category", "thingtype_id", "object_pointer", "reference_index",
    "frame_ref_count", "kidx", "a", "b", "pattern_z_index",
    "pattern_y_index", "pattern_x_index", "layer_index", "phase_index",
]


def normalize_pointer(value: str) -> str:
    try:
        return "0x{:016X}".format(int(value, 16))
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid object pointer {!r}".format(value)) from exc


def load_capture(path: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]], dict[str, Any]]:
    inventory_events: list[dict[str, Any]] = []
    snapshots: dict[str, dict[str, Any]] = {}
    complete_events: list[dict[str, Any]] = []
    started_events: list[dict[str, Any]] = []
    batch_count = 0
    batch_indices: list[int] = []

    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError("invalid JSON at line {}: {}".format(line_no, exc)) from exc
            kind = event.get("kind")
            if kind == "getthingtypes_inventory":
                inventory_events.append(event)
            elif kind == "thingtype_frame_reference_snapshot_started":
                started_events.append(event)
            elif kind == "thingtype_frame_reference_batch":
                batch_count += 1
                batch_indices.append(int(event.get("batch_index", -1)))
                for item in event.get("objects", []):
                    pointer = normalize_pointer(item.get("object_pointer", ""))
                    if pointer in snapshots:
                        raise ValueError("duplicate frame snapshot pointer {}".format(pointer))
                    snapshots[pointer] = item
            elif kind == "thingtype_frame_reference_snapshot_complete":
                complete_events.append(event)

    if not inventory_events:
        raise ValueError("no getthingtypes_inventory event found")
    if not started_events or not complete_events:
        raise ValueError("frame-reference snapshot did not emit started and complete events")

    inventory = max(
        inventory_events,
        key=lambda event: sum(
            len(vector.get("elements_hex") or "")
            for vector in event.get("vectors", [])
        ),
    )
    complete = complete_events[-1]
    expected_batches = int(complete.get("batch_count", -1))
    if batch_indices != list(range(expected_batches)):
        raise ValueError("frame snapshot batch indices are incomplete or out of order")
    if batch_count != expected_batches:
        raise ValueError("frame snapshot batch count mismatch")
    if int(complete.get("captured_object_count", -1)) != len(snapshots):
        raise ValueError("captured object count does not match snapshot rows")
    complete["observed_batch_count"] = batch_count
    return inventory, snapshots, complete


def decode_reference_index(index: int, row: dict[str, Any]) -> dict[str, int]:
    phases = int(row["animation_phases"])
    layers = int(row["layers"])
    pattern_x = int(row["pattern_x"])
    pattern_y = int(row["pattern_y"])
    pattern_z = int(row["pattern_z"])
    if min(phases, layers, pattern_x, pattern_y, pattern_z) <= 0:
        raise ValueError("non-positive ThingType pattern count")
    remaining = index
    phase = remaining % phases
    remaining //= phases
    layer = remaining % layers
    remaining //= layers
    x = remaining % pattern_x
    remaining //= pattern_x
    y = remaining % pattern_y
    remaining //= pattern_y
    z = remaining % pattern_z
    remaining //= pattern_z
    if remaining:
        raise ValueError("reference index exceeds ThingType vector cardinality")
    return {
        "pattern_z_index": z,
        "pattern_y_index": y,
        "pattern_x_index": x,
        "layer_index": layer,
        "phase_index": phase,
    }


def build_candidate_rows(
    inventory_rows: list[dict[str, Any]],
    snapshots: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    references: list[dict[str, Any]] = []
    missing_pointers: list[str] = []
    vector_errors = 0
    truncated_vectors = 0
    pattern_mismatches = 0
    category_counts: Counter[str] = Counter()
    category_complete: Counter[str] = Counter()

    for inventory_row in inventory_rows:
        if inventory_row["is_shared_sentinel"] == "true":
            continue

        category = inventory_row["category"]
        thingtype_id = int(inventory_row["native_thingtype_id"])
        pointer = normalize_pointer(inventory_row["object_pointer"])
        snapshot = snapshots.get(pointer)
        category_counts[category] += 1
        if snapshot is None:
            missing_pointers.append(pointer)
            continue

        slots = snapshot.get("slots", [])
        if not any(
            slot.get("category") == CATEGORY_IDS[category]
            and slot.get("thingtype_id") == thingtype_id
            for slot in slots
        ):
            raise ValueError(
                "snapshot slot mismatch for {} {} at {}".format(
                    category, thingtype_id, pointer
                )
            )

        records = snapshot.get("frame_ref_records", [])
        count = snapshot.get("frame_ref_count")
        if not isinstance(count, int):
            count = None
        is_error = snapshot.get("frame_ref_vector_error") is not None
        is_truncated = bool(snapshot.get("frame_ref_vector_truncated"))
        count_matches = bool(snapshot.get("frame_ref_count_matches_pattern_product"))
        if is_error:
            vector_errors += 1
        if is_truncated:
            truncated_vectors += 1
        if not count_matches:
            pattern_mismatches += 1
        if not is_error and not is_truncated and count_matches and count == len(records):
            category_complete[category] += 1

        candidate = {
            "category": category,
            "thingtype_id": thingtype_id,
            "object_pointer": pointer,
            "frame_width_u8": snapshot.get("frame_width_u8"),
            "frame_height_u8": snapshot.get("frame_height_u8"),
            "layers": snapshot.get("layers"),
            "pattern_x": snapshot.get("pattern_x"),
            "pattern_y": snapshot.get("pattern_y"),
            "pattern_z": snapshot.get("pattern_z"),
            "animation_phases": snapshot.get("animation_phases"),
            "frame_ref_count": count,
            "frame_ref_count_matches_pattern_product": str(count_matches).lower(),
            "frame_ref_vector_truncated": str(is_truncated).lower(),
            "frame_ref_vector_error": snapshot.get("frame_ref_vector_error") or "",
            "frame_ref_records_json": json.dumps(records, separators=(",", ":")),
            "snapshot_slot_count": len(slots),
        }
        candidates.append(candidate)

        if is_error or is_truncated or not count_matches or count != len(records):
            continue
        for reference_index, record in enumerate(records):
            coords = decode_reference_index(reference_index, candidate)
            references.append({
                "category": category,
                "thingtype_id": thingtype_id,
                "object_pointer": pointer,
                "reference_index": reference_index,
                "frame_ref_count": count,
                "kidx": int(record["kidx"]),
                "a": int(record["a"]),
                "b": int(record["b"]),
                **coords,
            })

    summary = {
        "ordinary_inventory_rows": sum(category_counts.values()),
        "snapshot_slot_count": sum(len(item.get("slots", [])) for item in snapshots.values()),
        "candidate_rows_emitted": len(candidates),
        "complete_candidate_rows": sum(category_complete.values()),
        "missing_snapshot_pointer_count": len(missing_pointers),
        "missing_snapshot_pointers_sample": missing_pointers[:25],
        "frame_vector_error_count": vector_errors,
        "truncated_vector_count": truncated_vectors,
        "pattern_product_mismatch_count": pattern_mismatches,
        "flattened_reference_rows": len(references),
        "category_counts": {
            category: {
                "ordinary_thingtype_count": category_counts[category],
                "complete_frame_vector_count": category_complete[category],
            }
            for category in CATEGORY_ORDER
        },
    }
    return candidates, references, summary


def self_test() -> None:
    if normalize_pointer("0x1234") != "0x0000000000001234":
        raise ValueError("pointer normalization self-test failed")
    row = {
        "layers": 2,
        "pattern_x": 3,
        "pattern_y": 2,
        "pattern_z": 2,
        "animation_phases": 4,
    }
    total = 2 * 3 * 2 * 2 * 4
    for index in range(total):
        coords = decode_reference_index(index, row)
        rebuilt = (
            ((((coords["pattern_z_index"] * row["pattern_y"] + coords["pattern_y_index"])
                * row["pattern_x"] + coords["pattern_x_index"])
                * row["layers"] + coords["layer_index"])
                * row["animation_phases"] + coords["phase_index"])
        )
        if rebuilt != index:
            raise ValueError("frame reference index self-test failed at {}".format(index))

    inventory_rows = [{
        "category": "Item",
        "native_thingtype_id": 100,
        "object_pointer": "0x0000000000002000",
        "is_shared_sentinel": "false",
    }]
    snapshot = {
        "object_pointer": "0x0000000000002000",
        "slots": [{"category": 0, "thingtype_id": 100}],
        "frame_width_u8": 1,
        "frame_height_u8": 1,
        "layers": 1,
        "pattern_x": 1,
        "pattern_y": 1,
        "pattern_z": 1,
        "animation_phases": 2,
        "frame_ref_count": 2,
        "frame_ref_count_matches_pattern_product": True,
        "frame_ref_vector_truncated": False,
        "frame_ref_vector_error": None,
        "frame_ref_records": [
            {"kidx": 3000, "a": 0, "b": 0},
            {"kidx": 3001, "a": 1, "b": 2},
        ],
    }
    candidates, refs, summary = build_candidate_rows(
        inventory_rows, {"0x0000000000002000": snapshot}
    )
    if len(candidates) != 1 or len(refs) != 2:
        raise ValueError("frame candidate output self-test failed")
    if summary["missing_snapshot_pointer_count"] != 0:
        raise ValueError("frame snapshot pointer join self-test failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        id_inventory.self_test()
        self_test()
        print(json.dumps({"status": "PASS", "self_test": "frame snapshot candidate export"}, indent=2))
        return 0

    inventory, snapshots, complete = load_capture(args.input.resolve())
    inventory_rows, inventory_summary = id_inventory.build_rows(inventory)
    candidates, references, candidate_summary = build_candidate_rows(
        inventory_rows, snapshots
    )
    snapshot_slot_count = sum(len(item.get("slots", [])) for item in snapshots.values())
    pointer_inventory_matches = (
        len(snapshots) == inventory_summary["unique_object_pointers"]
        and int(complete.get("unique_object_count", -1)) == inventory_summary["unique_object_pointers"]
        and int(complete.get("slot_count", -1)) == inventory_summary["category_total_slots"]
        and snapshot_slot_count == inventory_summary["category_total_slots"]
    )

    snapshot_complete = (
        pointer_inventory_matches
        and
        int(complete.get("omitted_object_count", -1)) == 0
        and int(complete.get("read_error_count", -1)) == 0
        and int(complete.get("truncated_vector_count", -1)) == 0
        and int(complete.get("total_reference_records_omitted", -1)) == 0
    )
    all_ordinary_joined = candidate_summary["missing_snapshot_pointer_count"] == 0
    all_vectors_complete = (
        candidate_summary["frame_vector_error_count"] == 0
        and candidate_summary["truncated_vector_count"] == 0
        and candidate_summary["pattern_product_mismatch_count"] == 0
        and candidate_summary["complete_candidate_rows"] == candidate_summary["candidate_rows_emitted"]
    )
    status = "PASS" if snapshot_complete and all_ordinary_joined and all_vectors_complete else "INCOMPLETE"

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    inventory_path = output_dir / "getthingtypes_id_inventory.csv"
    inventory_summary_path = output_dir / "getthingtypes_id_inventory_summary.json"
    candidates_path = output_dir / "parser_thingtype_candidates.csv"
    references_path = output_dir / "thingtype_frame_references.csv"
    summary_path = output_dir / "frame_snapshot_summary.json"

    with inventory_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(inventory_rows[0]))
        writer.writeheader()
        writer.writerows(inventory_rows)

    with candidates_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CANDIDATE_FIELDS)
        writer.writeheader()
        writer.writerows(candidates)

    with references_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=REFERENCE_FIELDS)
        writer.writeheader()
        writer.writerows(references)

    inventory_summary["frame_reference_snapshot"] = {
        "status": status,
        "snapshot_complete_event": complete,
        "pointer_inventory_matches": pointer_inventory_matches,
        **candidate_summary,
    }
    inventory_summary_path.write_text(
        json.dumps(inventory_summary, indent=2) + "\n", encoding="utf-8"
    )
    summary = {
        "status": status,
        "input": str(args.input.resolve()),
        "output_dir": str(output_dir),
        "snapshot_complete_event": complete,
        "pointer_inventory_matches": pointer_inventory_matches,
        "inventory": {
            "category_total_slots": inventory_summary["category_total_slots"],
            "unique_object_pointers": inventory_summary["unique_object_pointers"],
            "ordinary_thingtype_count": inventory_summary["ordinary_thingtype_count"],
        },
        **candidate_summary,
        "outputs": {
            "inventory_csv": str(inventory_path),
            "parser_thingtype_candidates_csv": str(candidates_path),
            "frame_references_csv": str(references_path),
        },
        "limitations": [
            "A complete vector snapshot does not by itself prove a ThingType-to-KDAT group match; exact ordered KIDX/A/B crosswalk is still required.",
            "Candidate CSV preserves frame-reference vectors and is intended for pxg_crosswalk_native_thingtypes_to_kdat_groups.py.",
            "Animation and ThingAnimationTypes metadata are not captured by this snapshot mode.",
        ],
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": status,
        "inventory_csv": str(inventory_path),
        "parser_candidates_csv": str(candidates_path),
        "frame_references_csv": str(references_path),
        "summary_json": str(summary_path),
        "ordinary_thingtypes": inventory_summary["ordinary_thingtype_count"],
        "candidate_rows": len(candidates),
        "complete_candidate_rows": candidate_summary["complete_candidate_rows"],
        "reference_rows": len(references),
        "missing_snapshot_pointers": candidate_summary["missing_snapshot_pointer_count"],
    }, indent=2))

    if args.require_complete and status != "PASS":
        return 8
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
