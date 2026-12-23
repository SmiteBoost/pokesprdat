#!/usr/bin/env python3
"""Analyze Frida getThingTypes vector captures and export raw object pointers."""
from __future__ import annotations

import argparse
import csv
import json
import struct
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT / "Saidas/pxg_getthingtypes_runtime_capture.jsonl"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_getthingtypes_runtime_analysis_20261223"
CATEGORY_ORDER = ("Item", "Creature", "Effect", "Missile")


def decode_vector(vector: dict[str, Any]) -> list[int]:
    raw_hex = vector.get("elements_hex")
    if raw_hex is None:
        raise ValueError(
            "{} vector was not captured: {}".format(
                vector.get("category_name", "unknown"),
                vector.get("error") or "missing elements_hex",
            )
        )
    try:
        raw = bytes.fromhex(raw_hex)
    except ValueError as exc:
        raise ValueError("invalid vector hex for {}".format(
            vector.get("category_name", "unknown")
        )) from exc

    element_size = vector.get("element_size")
    if element_size != 8:
        raise ValueError(
            "expected 8-byte pointer elements, got {}".format(element_size)
        )
    if len(raw) % 8:
        raise ValueError("vector data length is not divisible by 8")

    pointers = [
        struct.unpack_from("<Q", raw, offset)[0]
        for offset in range(0, len(raw), 8)
    ]
    expected_count = vector.get("element_count")
    if expected_count is not None and expected_count != len(pointers):
        raise ValueError(
            "element count mismatch for {}".format(vector.get("category_name"))
        )
    return pointers


def load_inventory(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError("capture file not found: {}".format(path))

    candidates: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                event = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    "invalid JSON on line {}: {}".format(line_number, exc)
                ) from exc
            if event.get("kind") == "getthingtypes_inventory":
                candidates.append(event)

    if not candidates:
        raise ValueError(
            "no getthingtypes_inventory event; download the updated capture probe"
        )

    # Prefer the most complete inventory event if the probe retried a failed read.
    def completeness(event: dict[str, Any]) -> tuple[int, int]:
        vectors = event.get("vectors", [])
        complete = sum(
            1 for vector in vectors
            if vector.get("error") is None and vector.get("elements_hex") is not None
        )
        return complete, sum(len(vector.get("elements_hex") or "") for vector in vectors)

    return max(candidates, key=completeness)


def collect_object_samples(inventory: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for vector in inventory.get("vectors", []):
        category = vector.get("category_name", "unknown")
        samples = vector.get("object_samples", [])
        for sample in samples:
            rows.append({
                "category": category,
                "index": sample.get("index"),
                "object_pointer": sample.get("object_pointer"),
                "object_memory_bytes": sample.get("object_memory_bytes"),
                "object_memory_hex": sample.get("object_memory_hex"),
                "object_memory_error": sample.get("object_memory_error"),
            })
    return rows


def audit_object_fields(
    samples: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Check sampled ThingType category/ID fields, excluding shared sentinels."""
    category_ids = {"Item": 0, "Creature": 1, "Effect": 2, "Missile": 3}
    pointer_categories: dict[str, set[str]] = {}
    for sample in samples:
        pointer = sample.get("object_pointer")
        category = sample.get("category")
        if pointer:
            pointer_categories.setdefault(str(pointer).lower(), set()).add(str(category))

    shared_pointers = {
        pointer for pointer, categories in pointer_categories.items()
        if len(categories) > 1
    }
    rows: list[dict[str, Any]] = []
    for sample in samples:
        raw_hex = sample.get("object_memory_hex")
        pointer = str(sample.get("object_pointer") or "").lower()
        row = {
            "category": sample.get("category"),
            "expected_category_id": category_ids.get(sample.get("category")),
            "index": sample.get("index"),
            "object_pointer": sample.get("object_pointer"),
            "category_field_u32": None,
            "id_field_u32": None,
            "classification": "unreadable",
            "category_match": None,
            "id_match": None,
        }
        if sample.get("object_memory_error") or not raw_hex:
            rows.append(row)
            continue
        try:
            raw = bytes.fromhex(raw_hex)
        except ValueError:
            rows.append(row)
            continue
        if len(raw) < 0x24:
            rows.append(row)
            continue
        category_field = struct.unpack_from("<I", raw, 0x1C)[0]
        id_field = struct.unpack_from("<I", raw, 0x20)[0]
        row["category_field_u32"] = category_field
        row["id_field_u32"] = id_field
        if pointer in shared_pointers:
            row["classification"] = "shared_sentinel_candidate"
        else:
            row["classification"] = "ordinary"
            row["category_match"] = category_field == row["expected_category_id"]
            row["id_match"] = id_field == row["index"]
        rows.append(row)

    ordinary = [row for row in rows if row["classification"] == "ordinary"]
    sentinels = [row for row in rows if row["classification"] == "shared_sentinel_candidate"]
    unreadable = [row for row in rows if row["classification"] == "unreadable"]
    category_mismatches = sum(row["category_match"] is False for row in ordinary)
    id_mismatches = sum(row["id_match"] is False for row in ordinary)
    summary = {
        "status": "PASS" if ordinary and not unreadable and not category_mismatches and not id_mismatches else "INCOMPLETE_OR_FAIL",
        "sample_count": len(rows),
        "ordinary_sample_count": len(ordinary),
        "shared_sentinel_candidate_sample_count": len(sentinels),
        "unreadable_sample_count": len(unreadable),
        "category_mismatches": category_mismatches,
        "id_index_mismatches": id_mismatches,
        "category_field_offset": "0x1C",
        "id_field_offset": "0x20",
        "shared_pointer_candidates": sorted(shared_pointers),
        "interpretation_limit": [
            "This audit covers only sampled object snapshots, not every vector entry.",
            "A pointer repeated across multiple categories is excluded as a shared-sentinel candidate; the semantic name of that object is not inferred.",
            "Category-local vector index matching the object ID field does not by itself map KDAT records to ThingType objects.",
        ],
    }
    return summary, rows


def analyze(inventory: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    vectors = inventory.get("vectors")
    if not isinstance(vectors, list) or len(vectors) != 4:
        raise ValueError("expected exactly four category vectors")

    by_category = {item.get("category_name"): item for item in vectors}
    missing = [name for name in CATEGORY_ORDER if name not in by_category]
    if missing:
        raise ValueError("missing categories: {}".format(", ".join(missing)))

    rows: list[dict[str, Any]] = []
    summary_categories = []
    global_pointers: dict[int, set[str]] = {}
    for category in CATEGORY_ORDER:
        vector = by_category[category]
        pointers = decode_vector(vector)
        counts = Counter(pointers)
        non_null = [value for value in pointers if value != 0]
        summary_categories.append({
            "category": category,
            "count": len(pointers),
            "null_pointers": sum(1 for value in pointers if value == 0),
            "unique_pointers": len(set(non_null)),
            "duplicate_entries": sum(value - 1 for value in counts.values()),
            "begin": vector.get("begin"),
            "end": vector.get("end"),
            "capacity_end": vector.get("capacity_end"),
            "data_bytes": vector.get("data_bytes"),
            "end_equals_capacity": vector.get("end") == vector.get("capacity_end"),
        })
        for index, pointer in enumerate(pointers):
            if pointer:
                global_pointers.setdefault(pointer, set()).add(category)
            rows.append({
                "category": category,
                "index": index,
                "object_pointer": "0x{:016X}".format(pointer),
                "is_null": pointer == 0,
            })

    overlaps = [
        {
            "object_pointer": "0x{:016X}".format(pointer),
            "categories": sorted(categories),
        }
        for pointer, categories in global_pointers.items()
        if len(categories) > 1
    ]

    summary = {
        "status": "PASS",
        "manager_ptr": inventory.get("manager_ptr"),
        "sequence": inventory.get("sequence"),
        "thread_id": inventory.get("thread_id"),
        "element_size_bytes": 8,
        "category_total": sum(item["count"] for item in summary_categories),
        "unique_non_null_object_pointers_across_categories": len(global_pointers),
        "cross_category_pointer_overlaps": len(overlaps),
        "categories": summary_categories,
        "cross_category_overlaps": overlaps,
        "interpretation_limit": [
            "These are ThingType object addresses, not numeric ThingType IDs.",
            "A pointer-to-ID field offset has not yet been established.",
            "The captured order is the native category vector order; it is not assumed to equal final Redemption DAT IDs.",
        ],
    }
    samples = collect_object_samples(inventory)
    summary["object_sample_count"] = len(samples)
    summary["object_sample_read_failures"] = sum(
        1 for sample in samples
        if sample.get("object_memory_error") or sample.get("object_memory_hex") is None
    )
    field_audit, field_rows = audit_object_fields(samples)
    summary["object_field_audit"] = field_audit
    summary["interpretation_limit"].append(
        "Object memory samples are bounded snapshots; field checks apply only to sampled objects."
    )
    return summary, rows, samples, field_rows


def self_test() -> None:
    fixture = {
        "vectors": [
            {
                "category_name": "Item",
                "element_size": 8,
                "element_count": 2,
                "elements_hex": "7856341200000000efcdab9000000000",
                "object_samples": [
                    {
                        "index": 0,
                        "object_pointer": "0x12345678",
                        "object_memory_hex": "aabb",
                        "object_memory_bytes": 2,
                        "object_memory_error": None,
                    }
                ],
            }
        ]
    }
    pointers = decode_vector(fixture["vectors"][0])
    if pointers != [0x12345678, 0x90ABCDEF]:
        raise ValueError("little-endian pointer decode self-test failed")
    samples = collect_object_samples(fixture)
    if len(samples) != 1 or samples[0]["object_memory_hex"] != "aabb":
        raise ValueError("object sample collection self-test failed")

    fixture_bytes = bytearray(0x24)
    struct.pack_into("<I", fixture_bytes, 0x1C, 2)
    struct.pack_into("<I", fixture_bytes, 0x20, 42)
    audit, audit_rows = audit_object_fields([{
        "category": "Effect",
        "index": 42,
        "object_pointer": "0x1000",
        "object_memory_hex": fixture_bytes.hex(),
        "object_memory_error": None,
    }])
    if audit["status"] != "PASS" or audit_rows[0]["id_match"] is not True:
        raise ValueError("ThingType category/ID field audit self-test failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    try:
        if args.self_test:
            self_test()
            print(json.dumps({"status": "PASS", "self_test": "little-endian pointer decode"}, indent=2))
            return 0

        inventory = load_inventory(args.input.resolve())
        summary, rows, samples, field_rows = analyze(inventory)
        output_dir = args.output_dir.resolve()
        output_dir.mkdir(parents=True, exist_ok=True)

        summary_path = output_dir / "getthingtypes_pointer_summary.json"
        csv_path = output_dir / "getthingtypes_object_pointers.csv"
        summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

        with csv_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=["category", "index", "object_pointer", "is_null"],
            )
            writer.writeheader()
            writer.writerows(rows)

        samples_path = output_dir / "getthingtypes_object_samples.csv"
        with samples_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=[
                    "category", "index", "object_pointer",
                    "object_memory_bytes", "object_memory_hex", "object_memory_error",
                ],
            )
            writer.writeheader()
            writer.writerows(samples)

        field_audit_path = output_dir / "getthingtypes_object_field_audit.csv"
        with field_audit_path.open("w", newline="", encoding="utf-8") as handle:
            field_fields = [
                "category", "expected_category_id", "index", "object_pointer",
                "category_field_u32", "id_field_u32", "classification",
                "category_match", "id_match",
            ]
            writer = csv.DictWriter(handle, fieldnames=field_fields)
            writer.writeheader()
            writer.writerows(field_rows)

        print(json.dumps({
            "status": "PASS",
            "summary": str(summary_path),
            "csv": str(csv_path),
            "object_samples_csv": str(samples_path),\n            "object_field_audit_csv": str(field_audit_path),\n            "object_field_audit": summary["object_field_audit"],
            "object_sample_count": len(samples),
            "object_sample_read_failures": summary["object_sample_read_failures"],
            "category_total": summary["category_total"],
            "unique_non_null_object_pointers_across_categories":
                summary["unique_non_null_object_pointers_across_categories"],
            "cross_category_pointer_overlaps":
                summary["cross_category_pointer_overlaps"],
            "categories": summary["categories"],
        }, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
