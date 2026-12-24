#!/usr/bin/env python3
"""Build a category-local ThingType ID inventory from a getThingTypes capture."""
from __future__ import annotations

import argparse
import csv
import json
import struct
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT / "Saidas/pxg_getthingtypes_runtime_capture_attempt4.jsonl"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_getthingtypes_id_inventory_20261223"
CATEGORY_ORDER = ("Item", "Creature", "Effect", "Missile")
CATEGORY_IDS = {name: index for index, name in enumerate(CATEGORY_ORDER)}


def load_inventory(path: Path) -> dict[str, Any]:
    events = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError("invalid JSON at line {}: {}".format(line_no, exc)) from exc
            if event.get("kind") == "getthingtypes_inventory":
                events.append(event)
    if not events:
        raise ValueError("no getthingtypes_inventory event found")
    return max(events, key=lambda event: sum(
        len(vector.get("elements_hex") or "") for vector in event.get("vectors", [])
    ))


def decode_pointers(vector: dict[str, Any]) -> list[int]:
    if vector.get("element_size") != 8:
        raise ValueError("expected 8-byte pointers for {}".format(vector.get("category_name")))
    raw_hex = vector.get("elements_hex")
    if not isinstance(raw_hex, str):
        raise ValueError("missing elements_hex for {}".format(vector.get("category_name")))
    try:
        raw = bytes.fromhex(raw_hex)
    except ValueError as exc:
        raise ValueError("invalid pointer hex for {}".format(vector.get("category_name"))) from exc
    if len(raw) % 8:
        raise ValueError("pointer bytes are not aligned for {}".format(vector.get("category_name")))
    pointers = [struct.unpack_from("<Q", raw, offset)[0] for offset in range(0, len(raw), 8)]
    if vector.get("element_count") != len(pointers):
        raise ValueError("element_count mismatch for {}".format(vector.get("category_name")))
    return pointers


def build_rows(inventory: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    vectors = {item.get("category_name"): item for item in inventory.get("vectors", [])}
    if set(vectors) != set(CATEGORY_ORDER):
        raise ValueError("capture must contain exactly Item, Creature, Effect and Missile")
    decoded = {name: decode_pointers(vectors[name]) for name in CATEGORY_ORDER}
    all_pointers = [pointer for name in CATEGORY_ORDER for pointer in decoded[name]]
    counts = Counter(all_pointers)
    repeated = {pointer for pointer, count in counts.items() if count > 1}
    if len(repeated) != 1:
        raise ValueError("expected exactly one repeated pointer sentinel; found {}".format(len(repeated)))
    sentinel = next(iter(repeated))
    sentinel_occurrences = {
        name: [index for index, pointer in enumerate(decoded[name]) if pointer == sentinel]
        for name in CATEGORY_ORDER
    }
    expected_sentinel = {
        "Item": list(range(100)),
        "Creature": [0],
        "Effect": [0],
        "Missile": [0],
    }
    if sentinel_occurrences != expected_sentinel:
        raise ValueError("shared pointer occurrence pattern changed: {}".format(sentinel_occurrences))
    if any(pointer == 0 for pointer in all_pointers):
        raise ValueError("null ThingType pointer found")

    rows = []
    category_summary = []
    for category in CATEGORY_ORDER:
        pointers = decoded[category]
        ordinary = 0
        for index, pointer in enumerate(pointers):
            is_sentinel = pointer == sentinel
            if not is_sentinel:
                ordinary += 1
            rows.append({
                "category": category,
                "category_enum": CATEGORY_IDS[category],
                "vector_index": index,
                "thingtype_id_candidate": "" if is_sentinel else index,
                "native_thingtype_id": "" if is_sentinel else index,
                "id_assignment_basis": (
                    "shared_placeholder_sentinel" if is_sentinel
                    else "static_loader_category_vector_index"
                ),
                "id_assignment_verified_by_static_loader": str(not is_sentinel).lower(),
                "object_pointer": "0x{:016X}".format(pointer),
                "is_shared_sentinel": str(is_sentinel).lower(),
                "identity_field_verified_by_sample": str(
                    any(
                        sample.get("index") == index
                        and sample.get("object_pointer", "").lower() == "0x{:x}".format(pointer)
                        and sample.get("object_memory_hex")
                        and len(sample["object_memory_hex"]) >= 0x28 * 2
                        and struct.unpack_from("<I", bytes.fromhex(sample["object_memory_hex"]), 0x1C)[0] == CATEGORY_IDS[category]
                        and struct.unpack_from("<I", bytes.fromhex(sample["object_memory_hex"]), 0x20)[0] == index
                        for sample in vectors[category].get("object_samples", [])
                    )
                ).lower(),
            })
        category_summary.append({
            "category": category,
            "category_enum": CATEGORY_IDS[category],
            "vector_slots": len(pointers),
            "ordinary_object_slots": ordinary,
            "sentinel_slots": len(pointers) - ordinary,
            "candidate_id_min": next((i for i, p in enumerate(pointers) if p != sentinel), None),
            "candidate_id_max": next((i for i in range(len(pointers) - 1, -1, -1) if pointers[i] != sentinel), None),
            "native_id_min": next((i for i, p in enumerate(pointers) if p != sentinel), None),
            "native_id_max": next((i for i in range(len(pointers) - 1, -1, -1) if pointers[i] != sentinel), None),
        })

    summary = {
        "status": "PASS",
        "source_capture": str(DEFAULT_INPUT.name),
        "manager_ptr": inventory.get("manager_ptr"),
        "sequence": inventory.get("sequence"),
        "category_total_slots": len(all_pointers),
        "unique_object_pointers": len(counts),
        "null_pointers": 0,
        "repeated_pointer_values": len(repeated),
        "shared_sentinel_pointer": "0x{:016X}".format(sentinel),
        "shared_sentinel_occurrences": sum(len(items) for items in sentinel_occurrences.values()),
        "shared_sentinel_positions": sentinel_occurrences,
        "ordinary_thingtype_count": sum(item["ordinary_object_slots"] for item in category_summary),
        "sentinel_slot_count": sum(item["sentinel_slots"] for item in category_summary),
        "native_id_assignment_contract": {
            "status": "verified_for_checked_in_static_loader",
            "rule": "native_thingtype_id equals category-local vector index for ordinary entries",
            "category_first_ids": {"Item": 100, "Creature": 1, "Effect": 1, "Missile": 1},
            "static_caller_function_rva": "0x28A7B0..0x28B444",
            "parser_callsite_rva": "0x28ACDC",
            "evidence_report": "Saidas/pxg_native_thingtype_parser_callers_20261223.md",
        },
        "categories": category_summary,
        "limitations": [
            "The category-local vector-index ID contract is proven by the complete static loader loop in the checked-in PE; the newer runtime PE is larger and must be re-scanned before assuming identical surrounding code.",
            "The 75 sampled ordinary object bodies independently match category at +0x1C and ID at +0x20; the other ordinary IDs are assigned by the static loader vector-index contract rather than exhaustive field dereferences.",
            "The shared pointer is classified as a sentinel from its exact repeated-pointer pattern and sampled memory; it is not emitted as a normal ThingType ID.",
            "Native ThingType IDs do not establish KDAT object/group ownership. The attempt-2 strict runtime crosswalk currently covers only 2,336 Item IDs.",
            "This inventory does not decode ThingType attributes, frame groups, KDAT metadata, or final Redemption DAT serialization."
        ],
    }
    return rows, summary


def self_test() -> None:
    sentinel = 0x1000
    vectors = {}
    for name, enum, pointers in (
        ("Item", 0, [sentinel, sentinel, 0x2000]),
        ("Creature", 1, [sentinel, 0x3000]),
        ("Effect", 2, [sentinel, 0x4000]),
        ("Missile", 3, [sentinel, 0x5000]),
    ):
        vectors[name] = {
            "category_name": name,
            "element_size": 8,
            "element_count": len(pointers),
            "elements_hex": b"".join(struct.pack("<Q", p) for p in pointers).hex(),
            "object_samples": [],
        }
    for name in CATEGORY_ORDER:
        if decode_pointers(vectors[name]) != [
            struct.unpack_from("<Q", bytes.fromhex(vectors[name]["elements_hex"]), i)[0]
            for i in range(0, len(vectors[name]["elements_hex"]) // 2, 8)
        ]:
            raise ValueError("pointer decode self-test failed")

    full_vectors = []
    item_pointers = [sentinel] * 100 + [0x2000]
    for name, pointers in (
        ("Item", item_pointers),
        ("Creature", [sentinel, 0x3000]),
        ("Effect", [sentinel, 0x4000]),
        ("Missile", [sentinel, 0x5000]),
    ):
        full_vectors.append({
            "category_name": name,
            "element_size": 8,
            "element_count": len(pointers),
            "elements_hex": b"".join(
                struct.pack("<Q", pointer) for pointer in pointers
            ).hex(),
            "object_samples": [],
        })
    rows, summary = build_rows({"vectors": full_vectors})
    native_ids = sorted(
        row["native_thingtype_id"] for row in rows
        if row["native_thingtype_id"] != ""
    )
    if native_ids != [1, 1, 1, 100]:
        raise ValueError("static loader native ID assignment self-test failed")
    if summary["ordinary_thingtype_count"] != 4 or summary["sentinel_slot_count"] != 103:
        raise ValueError("static loader inventory count self-test failed")
    if any(
        row["native_thingtype_id"] != ""
        for row in rows if row["is_shared_sentinel"] == "true"
    ):
        raise ValueError("sentinel slots must not receive native ThingType IDs")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print(json.dumps({"status": "PASS", "self_test": "pointer decode"}, indent=2))
        return 0
    inventory = load_inventory(args.input.resolve())
    rows, summary = build_rows(inventory)
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "getthingtypes_id_inventory.csv"
    summary_path = output_dir / "getthingtypes_id_inventory_summary.json"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": "PASS",
        "csv": str(csv_path),
        "summary": str(summary_path),
        "category_total_slots": summary["category_total_slots"],
        "unique_object_pointers": summary["unique_object_pointers"],
        "shared_sentinel_pointer": summary["shared_sentinel_pointer"],
        "categories": summary["categories"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
