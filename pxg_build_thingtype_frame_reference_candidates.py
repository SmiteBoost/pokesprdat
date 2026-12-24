#!/usr/bin/env python3
"""Build complete per-ThingType frame-reference candidates from getter snapshot JSONL."""
from __future__ import annotations

import argparse
import csv
import gzip
import json
from collections import Counter
from pathlib import Path
from typing import Any
import tempfile

import pxg_build_getthingtypes_id_inventory as id_inventory

ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT / "Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_thingtype_frame_reference_snapshot_analysis_20261224"
CATEGORY_ORDER = ("Item", "Creature", "Effect", "Missile")
CATEGORY_IDS = {name: index for index, name in enumerate(CATEGORY_ORDER)}
OBJECT_MEMORY_SIZE = 0xC8

CANDIDATE_FIELDS = [
    "category", "thingtype_id", "object_pointer", "frame_width_u8",
    "frame_height_u8", "layers", "pattern_x", "pattern_y", "pattern_z",
    "animation_phases", "dat_layers", "dat_pattern_x",
    "dat_pattern_y", "dat_pattern_z", "dat_phases", "frame_ref_count",
    "frame_ref_count_matches_pattern_product", "frame_ref_vector_truncated",
    "frame_ref_vector_error", "frame_ref_records_json", "snapshot_slot_count",
]
REFERENCE_FIELDS = [
    "category", "thingtype_id", "object_pointer", "reference_index",
    "frame_ref_count", "kidx", "a", "b", "pattern_z_index",
    "pattern_y_index", "pattern_x_index", "layer_index", "phase_index",
]
OBJECT_MEMORY_FIELDS = [
    "category", "thingtype_id", "object_pointer", "object_memory_size",
    "vector_begin_from_memory", "vector_end_from_memory",
    "vector_capacity_end_from_memory", "vector_header_matches_snapshot",
    "object_memory_hex",
]
RESOLVER_FIELDS = [
    "kidx", "low_high_namespace", "category", "thingtype_id",
    "thingtype_pointer", "reference_index", "record_pointer",
    "record_kidx", "a", "b", "context_valid",
    "kidx_argument_matches_record", "snapshot_reference_match",
    "image_pointer", "image_pointer_nonnull", "image_resolved",
    "image_width", "image_height", "pixel_count",
    "pixel_count_matches_dimensions", "image_vector_valid",
    "image_vector_error", "first_pixel_u32",
    "output_pointer_read_error", "thread_id",
]


def normalize_pointer(value: str) -> str:
    try:
        return "0x{:016X}".format(int(value, 16))
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid object pointer {!r}".format(value)) from exc


def load_capture(path: Path, allow_partial: bool = False) -> tuple[dict[str, Any], dict[str, dict[str, Any]], dict[str, Any], dict[int, dict[str, Any]], dict[str, Any] | None]:
    inventory_events: list[dict[str, Any]] = []
    snapshots: dict[str, dict[str, Any]] = {}
    complete_events: list[dict[str, Any]] = []
    started_events: list[dict[str, Any]] = []
    batch_count = 0
    batch_indices: list[int] = []
    resolver_results: dict[int, dict[str, Any]] = {}
    resolver_summary_events: list[dict[str, Any]] = []

    input_context = gzip.open(path, "rt", encoding="utf-8") if path.suffix.lower() == ".gz" else path.open("r", encoding="utf-8")
    with input_context as handle:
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
            elif kind == "kidx_image_resolver_result":
                resolver_results[int(event["kidx"])] = event
            elif kind in ("kidx_image_resolver_context_update", "kidx_image_resolver_image_update"):
                kidx = int(event["kidx"])
                if kidx in resolver_results:
                    resolver_results[kidx].update(event)
            elif kind == "kidx_image_resolver_snapshot_complete":
                resolver_summary_events.append(event)

    if not inventory_events:
        raise ValueError("no getthingtypes_inventory event found")
    if not started_events:
        raise ValueError("frame-reference snapshot did not emit a started event")
    if not complete_events and not allow_partial:
        raise ValueError("frame-reference snapshot did not emit a complete event")

    inventory = max(
        inventory_events,
        key=lambda event: sum(
            len(vector.get("elements_hex") or "")
            for vector in event.get("vectors", [])
        ),
    )
    if complete_events:
        complete = complete_events[-1]
        expected_batches = int(complete.get("batch_count", -1))
        if batch_indices != list(range(expected_batches)):
            raise ValueError("frame snapshot batch indices are incomplete or out of order")
        if batch_count != expected_batches:
            raise ValueError("frame snapshot batch count mismatch")
        if int(complete.get("captured_object_count", -1)) != len(snapshots):
            raise ValueError("captured object count does not match snapshot rows")
        complete["capture_complete_event_present"] = True
    else:
        if batch_indices != list(range(batch_count)):
            raise ValueError("partial frame snapshot batches are not a contiguous prefix")
        complete = {
            "capture_complete_event_present": False,
            "observed_batch_count": batch_count,
            "captured_object_count": len(snapshots),
            "partial_capture": True,
        }
    complete["observed_batch_count"] = batch_count
    resolver_summary = resolver_summary_events[-1] if resolver_summary_events else None
    return inventory, snapshots, complete, resolver_results, resolver_summary


def decode_reference_index(index: int, row: dict[str, Any]) -> dict[str, int]:
    # The raw snapshot field labels are one position ahead of the DAT group
    # semantics. The physical KDAT/SPR crosswalk proves this field mapping.
    phases = int(row.get("dat_phases", row["pattern_z"]))
    layers = int(row.get("dat_layers", row["animation_phases"]))
    pattern_x = int(row.get("dat_pattern_x", row["layers"]))
    pattern_y = int(row.get("dat_pattern_y", row["pattern_x"]))
    pattern_z = int(row.get("dat_pattern_z", row["pattern_y"]))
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
            "dat_layers": snapshot.get("animation_phases"),
            "dat_pattern_x": snapshot.get("layers"),
            "dat_pattern_y": snapshot.get("pattern_x"),
            "dat_pattern_z": snapshot.get("pattern_y"),
            "dat_phases": snapshot.get("pattern_z"),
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




def build_object_memory_rows(
    inventory_rows: list[dict[str, Any]],
    snapshots: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    missing_pointers: set[str] = set()
    unique_with_memory: set[str] = set()
    vector_header_mismatch_pointers: set[str] = set()
    for inventory_row in inventory_rows:
        if inventory_row["is_shared_sentinel"] == "true":
            continue
        pointer = normalize_pointer(inventory_row["object_pointer"])
        snapshot = snapshots.get(pointer)
        memory_hex = snapshot.get("object_memory_hex") if snapshot else None
        memory_size = int(snapshot.get("object_memory_size", 0)) if snapshot else 0
        memory_error = snapshot.get("object_memory_error") if snapshot else "snapshot pointer missing"
        if (
            memory_error is not None
            or memory_hex is None
            or len(memory_hex) != OBJECT_MEMORY_SIZE * 2
            or memory_size != OBJECT_MEMORY_SIZE
        ):
            missing_pointers.add(pointer)
            continue

        raw = bytes.fromhex(memory_hex)
        memory_vector = (
            int.from_bytes(raw[0xB0:0xB8], "little"),
            int.from_bytes(raw[0xB8:0xC0], "little"),
            int.from_bytes(raw[0xC0:0xC8], "little"),
        )
        snapshot_vector = tuple(
            int(snapshot[name], 16) if snapshot.get(name) else 0
            for name in ("vector_begin", "vector_end", "vector_capacity_end")
        )
        header_matches = memory_vector == snapshot_vector
        if not header_matches:
            vector_header_mismatch_pointers.add(pointer)

        unique_with_memory.add(pointer)
        rows.append({
            "category": inventory_row["category"],
            "thingtype_id": inventory_row["native_thingtype_id"],
            "object_pointer": pointer,
            "object_memory_size": memory_size,
            "vector_begin_from_memory": "0x{:016X}".format(memory_vector[0]),
            "vector_end_from_memory": "0x{:016X}".format(memory_vector[1]),
            "vector_capacity_end_from_memory": "0x{:016X}".format(memory_vector[2]),
            "vector_header_matches_snapshot": str(header_matches).lower(),
            "object_memory_hex": memory_hex,
        })
    return rows, {
        "expected_object_memory_size": OBJECT_MEMORY_SIZE,
        "unique_objects_with_memory": len(unique_with_memory),
        "missing_unique_object_memory_count": len(missing_pointers),
        "vector_header_mismatch_count": len(vector_header_mismatch_pointers),
        "object_memory_rows_emitted": len(rows),
    }


def build_resolver_rows(
    resolver_results: dict[int, dict[str, Any]],
    inventory_rows: list[dict[str, Any]],
    snapshots: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    pointer_to_rows: dict[str, list[dict[str, Any]]] = {}
    for inventory_row in inventory_rows:
        if inventory_row["is_shared_sentinel"] == "true":
            continue
        pointer = normalize_pointer(inventory_row["object_pointer"])
        pointer_to_rows.setdefault(pointer, []).append(inventory_row)

    rows: list[dict[str, Any]] = []
    context_valid_count = 0
    snapshot_match_count = 0
    low_resolved = 0
    low_unresolved = 0
    high_resolved = 0
    high_unresolved = 0
    unmatched_context_count = 0

    for kidx, result in sorted(resolver_results.items()):
        pointer_value = result.get("thingtype_pointer")
        pointer = normalize_pointer(pointer_value) if pointer_value else ""
        mapped_slots = pointer_to_rows.get(pointer, []) if pointer else []
        context_valid = bool(result.get("context_valid"))
        if context_valid:
            context_valid_count += 1
            if not mapped_slots:
                unmatched_context_count += 1

        reference_index = result.get("reference_index")
        snapshot_match = False
        snapshot = snapshots.get(pointer) if pointer else None
        if context_valid and snapshot is not None and isinstance(reference_index, int):
            records = snapshot.get("frame_ref_records", [])
            if 0 <= reference_index < len(records):
                record = records[reference_index]
                snapshot_match = (
                    int(record.get("kidx", -1)) == kidx
                    and int(record.get("a", -1)) == int(result.get("a", -2))
                    and int(record.get("b", -1)) == int(result.get("b", -2))
                )
        if snapshot_match:
            snapshot_match_count += 1

        namespace = result.get("low_high_namespace") or ("low" if kidx < 2967 else "high")
        resolved = bool(result.get("image_resolved"))
        if namespace == "low":
            if resolved:
                low_resolved += 1
            else:
                low_unresolved += 1
        else:
            if resolved:
                high_resolved += 1
            else:
                high_unresolved += 1

        slots = mapped_slots or [{
            "category": "",
            "native_thingtype_id": "",
        }]
        for slot in slots:
            rows.append({
                "kidx": kidx,
                "low_high_namespace": namespace,
                "category": slot.get("category", ""),
                "thingtype_id": slot.get("native_thingtype_id", ""),
                "thingtype_pointer": pointer,
                "reference_index": reference_index,
                "record_pointer": result.get("record_pointer"),
                "record_kidx": result.get("record_kidx"),
                "a": result.get("a"),
                "b": result.get("b"),
                "context_valid": str(context_valid).lower(),
                "kidx_argument_matches_record": str(bool(result.get("kidx_argument_matches_record"))).lower(),
                "snapshot_reference_match": str(snapshot_match).lower(),
                "image_pointer": result.get("image_pointer"),
                "image_pointer_nonnull": str(bool(result.get("image_pointer_nonnull"))).lower(),
                "image_resolved": str(resolved).lower(),
                "image_width": result.get("image_width"),
                "image_height": result.get("image_height"),
                "pixel_count": result.get("pixel_count"),
                "pixel_count_matches_dimensions": str(bool(result.get("pixel_count_matches_dimensions"))).lower(),
                "image_vector_valid": str(bool(result.get("image_vector_valid"))).lower(),
                "image_vector_error": result.get("image_vector_error") or "",
                "first_pixel_u32": result.get("first_pixel_u32"),
                "output_pointer_read_error": result.get("output_pointer_read_error") or "",
                "thread_id": result.get("thread_id"),
            })

    summary = {
        "status": "CAPTURED" if resolver_results else "NO_RESOLVER_RESULTS",
        "unique_kidx_results": len(resolver_results),
        "context_valid_results": context_valid_count,
        "snapshot_reference_matches": snapshot_match_count,
        "unmatched_context_count": unmatched_context_count,
        "low_kidx_resolved": low_resolved,
        "low_kidx_unresolved": low_unresolved,
        "high_kidx_resolved": high_resolved,
        "high_kidx_unresolved": high_unresolved,
    }
    return rows, summary


def self_test() -> None:
    if normalize_pointer("0x1234") != "0x0000000000001234":
        raise ValueError("pointer normalization self-test failed")
    row = {
        "layers": 2,
        "pattern_x": 3,
        "pattern_y": 2,
        "pattern_z": 4,
        "animation_phases": 5,
        "dat_layers": 5,
        "dat_pattern_x": 2,
        "dat_pattern_y": 3,
        "dat_pattern_z": 2,
        "dat_phases": 4,
    }
    total = 5 * 2 * 3 * 2 * 4
    for index in range(total):
        coords = decode_reference_index(index, row)
        rebuilt = (
            (((((coords["pattern_z_index"] * row["dat_pattern_y"] + coords["pattern_y_index"])
                * row["dat_pattern_x"] + coords["pattern_x_index"])
                * row["dat_layers"] + coords["layer_index"])
                * row["dat_phases"] + coords["phase_index"]))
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
    memory_image = bytearray(OBJECT_MEMORY_SIZE)
    memory_image[0xB0:0xB8] = (0x3000).to_bytes(8, "little")
    memory_image[0xB8:0xC0] = (0x3018).to_bytes(8, "little")
    memory_image[0xC0:0xC8] = (0x3018).to_bytes(8, "little")
    snapshot["vector_begin"] = "0x0000000000003000"
    snapshot["vector_end"] = "0x0000000000003018"
    snapshot["vector_capacity_end"] = "0x0000000000003018"
    snapshot["object_memory_size"] = OBJECT_MEMORY_SIZE
    snapshot["object_memory_hex"] = memory_image.hex()
    snapshot["object_memory_error"] = None
    if len(candidates) != 1 or len(refs) != 2:
        raise ValueError("frame candidate output self-test failed")
    memory_rows, memory_summary = build_object_memory_rows(inventory_rows, {"0x0000000000002000": snapshot})
    if (
        len(memory_rows) != 1
        or memory_summary["missing_unique_object_memory_count"] != 0
        or memory_summary["vector_header_mismatch_count"] != 0
    ):
        raise ValueError("ThingType object-memory capture self-test failed")
    if summary["missing_snapshot_pointer_count"] != 0:
        raise ValueError("frame snapshot pointer join self-test failed")

    resolver_rows, resolver_summary = build_resolver_rows(
        {
            3000: {
                "kidx": 3000,
                "low_high_namespace": "high",
                "context_valid": True,
                "thingtype_pointer": "0x0000000000002000",
                "record_pointer": "0x0000000000002100",
                "reference_index": 0,
                "record_kidx": 3000,
                "a": 0,
                "b": 0,
                "kidx_argument_matches_record": True,
                "image_pointer": "0x0000000000003000",
                "image_pointer_nonnull": True,
                "image_resolved": True,
                "image_width": 1,
                "image_height": 1,
                "pixel_count": 1,
                "pixel_count_matches_dimensions": True,
                "image_vector_valid": True,
                "calls": 1,
            }
        },
        inventory_rows,
        {"0x0000000000002000": snapshot},
    )
    if len(resolver_rows) != 1 or resolver_summary["snapshot_reference_matches"] != 1:
        raise ValueError("KIDX resolver cross-reference self-test failed")

    partial_events = [
        {"kind": "getthingtypes_inventory", "vectors": []},
        {"kind": "thingtype_frame_reference_snapshot_started"},
        {"kind": "thingtype_frame_reference_batch", "batch_index": 0, "objects": []},
    ]
    with tempfile.TemporaryDirectory() as temporary_dir:
        partial_path = Path(temporary_dir) / "partial.jsonl"
        partial_path.write_text(
            "".join(json.dumps(event) + chr(10) for event in partial_events),
            encoding="utf-8",
        )
        try:
            load_capture(partial_path)
        except ValueError:
            pass
        else:
            raise ValueError("partial snapshot must require explicit allow_partial")
        _, partial_snapshots, partial_complete, _, _ = load_capture(
            partial_path, allow_partial=True
        )
        if partial_snapshots or partial_complete.get("capture_complete_event_present") is not False:
            raise ValueError("partial snapshot loading self-test failed")
        compressed_path = Path(temporary_dir) / "partial.jsonl.gz"
        with gzip.open(compressed_path, "wt", encoding="utf-8") as handle:
            handle.write("".join(json.dumps(event) + chr(10) for event in partial_events))
        _, compressed_snapshots, compressed_complete, _, _ = load_capture(
            compressed_path, allow_partial=True
        )
        if compressed_snapshots != partial_snapshots or compressed_complete.get("capture_complete_event_present") is not False:
            raise ValueError("gzip partial snapshot loading self-test failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="export available batches without a completion event; output remains INCOMPLETE",
    )
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        id_inventory.self_test()
        self_test()
        print(json.dumps({"status": "PASS", "self_test": "frame snapshot candidate export"}, indent=2))
        return 0

    inventory, snapshots, complete, resolver_results, resolver_summary_event = load_capture(
        args.input.resolve(), allow_partial=args.allow_partial
    )
    inventory_rows, inventory_summary = id_inventory.build_rows(inventory)
    candidates, references, candidate_summary = build_candidate_rows(
        inventory_rows, snapshots
    )
    resolver_rows, resolver_row_summary = build_resolver_rows(
        resolver_results, inventory_rows, snapshots
    )
    object_memory_rows, object_memory_summary = build_object_memory_rows(
        inventory_rows, snapshots
    )
    resolver_capture_summary = {
        **resolver_row_summary,
        "status": "NOT_CAPTURED" if resolver_summary_event is None else resolver_row_summary["status"],
        "summary_event": resolver_summary_event,
    }
    snapshot_slot_count = sum(len(item.get("slots", [])) for item in snapshots.values())
    pointer_inventory_matches = (
        len(snapshots) == inventory_summary["unique_object_pointers"]
        and int(complete.get("unique_object_count", -1)) == inventory_summary["unique_object_pointers"]
        and int(complete.get("slot_count", -1)) == inventory_summary["category_total_slots"]
        and snapshot_slot_count == inventory_summary["category_total_slots"]
    )

    object_memory_missing_count = object_memory_summary["missing_unique_object_memory_count"]
    captured_reference_count = sum(
        len(item.get("frame_ref_records", [])) for item in snapshots.values()
    )
    snapshot_complete = (
        pointer_inventory_matches
        and int(complete.get("captured_object_count", -1)) == len(snapshots)
        and int(complete.get("total_reference_records_captured", -1)) == captured_reference_count
        and object_memory_missing_count == 0
        and object_memory_summary["vector_header_mismatch_count"] == 0
        and int(complete.get("object_memory_error_count", -1)) == 0
        and int(complete.get("object_memory_size", -1)) == OBJECT_MEMORY_SIZE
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
    resolver_path = output_dir / "kidx_image_resolver_results.csv"
    object_memory_path = output_dir / "thingtype_object_memory.csv"
    resolver_summary_path = output_dir / "kidx_image_resolver_summary.json"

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

    with resolver_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=RESOLVER_FIELDS)
        writer.writeheader()
        writer.writerows(resolver_rows)

    with object_memory_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=OBJECT_MEMORY_FIELDS)
        writer.writeheader()
        writer.writerows(object_memory_rows)

    resolver_summary_path.write_text(
        json.dumps(resolver_capture_summary, indent=2) + "\n", encoding="utf-8"
    )

    inventory_summary["frame_reference_snapshot"] = {
        "status": status,
        "snapshot_complete_event": complete,
        "pointer_inventory_matches": pointer_inventory_matches,
        "resolver_capture": resolver_capture_summary,
        "object_memory_capture": object_memory_summary,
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
        "resolver_capture": resolver_capture_summary,
        "object_memory_capture": object_memory_summary,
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
            "kidx_image_resolver_results_csv": str(resolver_path),
            "thingtype_object_memory_csv": str(object_memory_path),
            "kidx_image_resolver_summary_json": str(resolver_summary_path),
        },
        "limitations": [
            "A complete vector snapshot does not by itself prove a ThingType-to-KDAT group match; exact ordered KIDX/A/B crosswalk is still required.",
            "Candidate CSV preserves frame-reference vectors and is intended for pxg_crosswalk_native_thingtypes_to_kdat_groups.py.",
            "Animation and ThingAnimationTypes metadata are not captured by this snapshot mode.",
            "Resolver results are opportunistic: zero calls means the preview UI did not render a frame during the observation window.",
        ],
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": status,
        "inventory_csv": str(inventory_path),
        "parser_candidates_csv": str(candidates_path),
        "frame_references_csv": str(references_path),
        "kidx_resolver_results_csv": str(resolver_path),
        "thingtype_object_memory_csv": str(object_memory_path),
        "kidx_resolver_summary_json": str(resolver_summary_path),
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
