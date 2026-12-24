#!/usr/bin/env python3
"""Summarize a PXG native ThingType snapshot JSONL without requiring Frida."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8-sig") as handle:
        for line_number, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(
                    "Invalid JSON at line {}: {}".format(line_number, exc)
                ) from exc
    return rows


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_kind: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_kind.setdefault(str(row.get("kind", "unknown")), []).append(row)

    inventory_rows = by_kind.get("getthingtypes_inventory", [])
    start_rows = by_kind.get("thingtype_frame_reference_snapshot_started", [])
    if len(inventory_rows) != 1 or len(start_rows) != 1:
        raise ValueError("Expected exactly one inventory and one snapshot-start row")

    inventory = inventory_rows[0]
    start = start_rows[0]
    vectors = inventory.get("vectors", [])
    batches = by_kind.get("thingtype_frame_reference_batch", [])
    objects = [
        obj
        for batch in batches
        for obj in batch.get("objects", [])
    ]
    slots = [
        slot
        for obj in objects
        for slot in obj.get("slots", [])
    ]
    refs = [
        (slot, ref)
        for obj in objects
        for slot in obj.get("slots", [])
        for ref in obj.get("frame_ref_records", [])
    ]

    low_refs = [(slot, ref) for slot, ref in refs if int(ref["kidx"]) < 2967]
    high_refs = [(slot, ref) for slot, ref in refs if int(ref["kidx"]) >= 2967]
    resolver_rows = by_kind.get("kidx_image_resolver_result", [])
    resolver_low = [row for row in resolver_rows if int(row["kidx"]) < 2967]
    resolver_high = [row for row in resolver_rows if int(row["kidx"]) >= 2967]

    category_counts = Counter(str(slot["category_name"]) for slot in slots)
    batch_indices = sorted(int(batch["batch_index"]) for batch in batches)
    expected_batches = int(start.get("batch_count", 0))
    complete_batches = len(batch_indices) == expected_batches and (
        batch_indices == list(range(expected_batches))
    )

    def resolver_stats(items: list[dict[str, Any]]) -> dict[str, int]:
        return {
            "calls": len(items),
            "resolved": sum(bool(row.get("image_resolved")) for row in items),
            "nonnull": sum(bool(row.get("image_pointer_nonnull")) for row in items),
            "valid_vectors": sum(bool(row.get("image_vector_valid")) for row in items),
            "unique_kidx": len({int(row["kidx"]) for row in items}),
        }

    return {
        "inventory": [
            {
                "category": row["category_name"],
                "count": int(row["element_count"]),
            }
            for row in vectors
        ],
        "inventory_total": sum(int(row["element_count"]) for row in vectors),
        "snapshot": {
            "slot_count": int(start.get("slot_count", 0)),
            "unique_object_count": int(start.get("unique_object_count", 0)),
            "selected_object_count": int(start.get("selected_object_count", 0)),
            "omitted_object_count": int(start.get("omitted_object_count", 0)),
            "expected_batches": expected_batches,
            "captured_batches": len(batch_indices),
            "complete": complete_batches,
            "first_batch": batch_indices[0] if batch_indices else None,
            "last_batch": batch_indices[-1] if batch_indices else None,
            "objects_captured": len(objects),
            "slots_captured": len(slots),
            "category_slots": dict(sorted(category_counts.items())),
            "truncated_vectors": sum(
                bool(obj.get("frame_ref_vector_truncated")) for obj in objects
            ),
            "invalid_reference_counts": sum(
                not bool(obj.get("frame_ref_count_matches_pattern_product"))
                for obj in objects
            ),
            "reference_vector_errors": sum(
                bool(obj.get("frame_ref_vector_error")) for obj in objects
            ),
        },
        "references": {
            "total": len(refs),
            "low_kidx_lt_2967": len(low_refs),
            "high_kidx_gte_2967": len(high_refs),
            "low_unique_kidx": len({int(ref["kidx"]) for _, ref in low_refs}),
            "high_unique_kidx": len({int(ref["kidx"]) for _, ref in high_refs}),
            "low_kidx_min": min((int(ref["kidx"]) for _, ref in low_refs), default=None),
            "low_kidx_max": max((int(ref["kidx"]) for _, ref in low_refs), default=None),
            "low_top_kidx": [
                {"kidx": int(kidx), "references": count}
                for kidx, count in Counter(
                    int(ref["kidx"]) for _, ref in low_refs
                ).most_common(20)
            ],
        },
        "resolver": {
            "all": resolver_stats(resolver_rows),
            "low_kidx_lt_2967": resolver_stats(resolver_low),
            "high_kidx_gte_2967": resolver_stats(resolver_high),
        },
        "record_kinds": {key: len(value) for key, value in sorted(by_kind.items())},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "snapshot",
        nargs="?",
        type=Path,
        default=Path("Saidas/pxg_getthingtypes_frame_snapshot_20261224_attempt2.jsonl"),
    )
    parser.add_argument("--json", action="store_true", help="Print JSON instead of text")
    args = parser.parse_args()

    result = summarize(load_jsonl(args.snapshot))
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0

    print("Inventory total: {}".format(result["inventory_total"]))
    for row in result["inventory"]:
        print("  {}: {}".format(row["category"], row["count"]))
    snap = result["snapshot"]
    print(
        "Snapshot batches: {}/{} (complete={})".format(
            snap["captured_batches"], snap["expected_batches"], snap["complete"]
        )
    )
    print("Objects: {}".format(snap["objects_captured"]))
    print("Frame references: {}".format(result["references"]["total"]))
    print("  Low KIDX: {}".format(result["references"]["low_kidx_lt_2967"]))
    print("  High KIDX: {}".format(result["references"]["high_kidx_gte_2967"]))
    print("Resolver calls: {}".format(result["resolver"]["all"]["calls"]))
    print(
        "  Low resolved: {}".format(
            result["resolver"]["low_kidx_lt_2967"]["resolved"]
        )
    )
    print(
        "  High resolved: {}".format(
            result["resolver"]["high_kidx_gte_2967"]["resolved"]
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
