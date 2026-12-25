#!/usr/bin/env python3
"""Route mixed KDAT group tuples without losing original reference order.

This is a tested routing primitive, not a replacement for the production
physical-reference exporter. Low KIDX values are KDAT object references;
high KIDX values must resolve through the all-shard SPR parent map.
"""
from __future__ import annotations

import argparse
from typing import Any, Iterable

KDAT_OBJECT_KIDX_LIMIT = 2967


def route_group_references(
    references: Iterable[dict[str, int]],
    parents_by_kidx: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return ordered, namespace-tagged rows for one structurally valid group."""
    routed: list[dict[str, Any]] = []
    for expected_index, reference in enumerate(references):
        index = int(reference.get("reference_index", expected_index))
        if index != expected_index:
            raise ValueError(
                "Non-contiguous original reference index: expected {}, got {}".format(
                    expected_index, index
                )
            )
        kidx = int(reference["kidx"])
        field_a = int(reference["a"])
        field_b = int(reference["b"])
        if not 0 <= field_a <= 31 or not 0 <= field_b <= 31:
            raise ValueError("A/B outside validated 0..31 range")
        common = {
            "reference_index": index,
            "kidx_index": kidx,
            "field_a_raw": field_a,
            "field_b_raw": field_b,
        }
        if 0 <= kidx < KDAT_OBJECT_KIDX_LIMIT:
            routed.append({
                **common,
                "namespace": "low_kdat_object",
                "target_object_index": kidx,
                "native_sprite_id": "",
                "parent_shard": "",
                "parent_ordinal": "",
            })
            continue

        parent = parents_by_kidx.get(kidx)
        if parent is None:
            raise ValueError(
                "High SPR KIDX {} has no validated outer parent".format(kidx)
            )
        routed.append({
            **common,
            "namespace": "high_sprite",
            "target_object_index": "",
            "native_sprite_id": int(parent["native_sprite_id"]),
            "parent_shard": int(parent["shard"]),
            "parent_ordinal": int(parent["ordinal"]),
        })
    return routed


def self_test() -> None:
    parents = {
        7734: {"native_sprite_id": 7732, "shard": 0, "ordinal": 7731},
        7916: {"native_sprite_id": 7915, "shard": 0, "ordinal": 7914},
        7917: {"native_sprite_id": 7916, "shard": 0, "ordinal": 7915},
    }
    object172 = [
        {"reference_index": 0, "kidx": 404, "a": 0, "b": 0},
        {"reference_index": 1, "kidx": 7734, "a": 9, "b": 6},
    ]
    routed = route_group_references(object172, parents)
    if [row["namespace"] for row in routed] != [
        "low_kdat_object", "high_sprite"
    ]:
        raise ValueError("object172 mixed namespace routing failed")
    if [row["reference_index"] for row in routed] != [0, 1]:
        raise ValueError("object172 original order was not preserved")
    if routed[0]["target_object_index"] != 404:
        raise ValueError("object172 low object target changed")
    if routed[1]["native_sprite_id"] != 7732:
        raise ValueError("object172 high KIDX parent mapping changed")

    object177 = [
        {"reference_index": 0, "kidx": 1217, "a": 4, "b": 4},
        {"reference_index": 1, "kidx": 7916, "a": 0, "b": 0},
        {"reference_index": 2, "kidx": 1217, "a": 4, "b": 4},
        {"reference_index": 3, "kidx": 7917, "a": 0, "b": 0},
    ]
    routed = route_group_references(object177, parents)
    if [row["namespace"] for row in routed] != [
        "low_kdat_object", "high_sprite", "low_kdat_object", "high_sprite"
    ]:
        raise ValueError("object177 mixed namespace routing failed")
    if [row["reference_index"] for row in routed] != [0, 1, 2, 3]:
        raise ValueError("object177 original tuple order was not preserved")
    if [row["target_object_index"] for row in routed if row["namespace"] == "low_kdat_object"] != [1217, 1217]:
        raise ValueError("object177 low object edges changed")
    if [row["native_sprite_id"] for row in routed if row["namespace"] == "high_sprite"] != [7915, 7916]:
        raise ValueError("object177 high sprite parents changed")

    try:
        route_group_references(
            [{"reference_index": 0, "kidx": 8000, "a": 0, "b": 0}], {}
        )
    except ValueError:
        pass
    else:
        raise ValueError("unmapped high KIDX must fail closed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.parse_args()
    self_test()
    print("PASS: mixed low/high KDAT group routing")
    print("PASS: original reference order preserved")
    print("PASS: low KIDX routed to KDAT object edges")
    print("PASS: high KIDX requires validated SPR parent")
    print("PASS: unmapped high KIDX fails closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
