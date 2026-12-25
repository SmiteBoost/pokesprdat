#!/usr/bin/env python3
"""Audit conditional sprite candidates inside Item 383 low-KIDX KDAT objects."""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

import pxg_audit_low_kidx_object_graph as object_graph
import pxg_export_corrected_kdat_sprite_refs as sprite_export

ROOT = Path(__file__).resolve().parent
DEFAULT_KDAT = ROOT / "Saidas/pxg_kdat_decrypted/things.kdat"
DEFAULT_SEGMENTS = ROOT / "Saidas/pxg_kdat_object_segments.csv"
DEFAULT_ALL_SHARDS = ROOT / "Saidas/pxg_spr_full_validation_20261222.csv"
DEFAULT_KIDX_MAP = ROOT / "Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv"
DEFAULT_PHYSICAL_REFS = ROOT / "Saidas/pxg_kdat_physical_refs_20261223.csv"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_item383_low_object_sprite_candidates_20261225"
ROOT_OBJECTS = tuple(range(171, 180))
EXPECTED_HIGH_ROOT_REFS = 228
EXPECTED_MAPPED_ROOT_REFS = 228


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def parse_object_groups(kdat: bytes, segment: dict[str, str]) -> tuple[list[dict[str, Any]], int, int]:
    start = int(segment["kdat_record_offset"]) + int(segment["local_start"])
    end = int(segment["kdat_record_offset"]) + int(segment["local_end"])
    if start < 0 or end <= start or end > len(kdat):
        raise ValueError("Invalid KDAT object segment {}".format(segment["kidx_object_index"]))
    groups = object_graph.scan_groups(kdat[start:end])
    return groups, start, end


def self_test() -> None:
    payload = (
        b"\xff\xff" + bytes((1, 1, 1, 2, 1, 1, 1))
        + (82).to_bytes(4, "little") + (0).to_bytes(2, "little") + (0).to_bytes(2, "little")
        + (200950).to_bytes(4, "little") + (0).to_bytes(2, "little") + (1).to_bytes(2, "little")
    )
    groups = object_graph.scan_groups(payload)
    if len(groups) != 1:
        raise ValueError("Item 383 object group parser self-test failed")
    if [row["kidx"] for row in groups[0]["low_refs"]] != [82]:
        raise ValueError("Item 383 low-KIDX self-test failed")
    if [row["kidx"] for row in groups[0]["high_refs"]] != [200950]:
        raise ValueError("Item 383 high-KIDX self-test failed")



OBJECT_1217_EXPECTED_GROUP_OFFSETS = (
    2507266, 2507405, 2507544, 2507683, 2507816, 2507949, 2508082,
)
OBJECT_1217_EXPECTED_KIDX = tuple(range(218506, 218604))
OBJECT_1217_EXPECTED_PARENT_COUNTS = (9, 10, 10, 14, 11, 13, 12)


def audit_object1217_phase_groups(
    group_rows: list[dict[str, Any]],
    sprite_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate the seven 14-phase sprite-only groups inside KDAT object 1217."""
    groups = sorted(
        (
            row for row in group_rows
            if int(row["object_index"]) == 1217
        ),
        key=lambda row: int(row["group_index"]),
    )
    refs = [
        row for row in sprite_rows
        if int(row["object_index"]) == 1217
    ]
    if len(groups) != 7:
        raise ValueError("Object 1217 must contain exactly seven accepted groups")
    if [int(row["group_index"]) for row in groups] != list(range(7)):
        raise ValueError("Object 1217 group indexes must be 0..6")
    if tuple(int(row["group_kdat_offset"]) for row in groups) != OBJECT_1217_EXPECTED_GROUP_OFFSETS:
        raise ValueError("Object 1217 group offsets changed")
    for row in groups:
        if (
            int(row["width"]) != 1
            or int(row["height"]) != 1
            or int(row["layers"]) != 1
            or int(row["pattern_x"]) != 1
            or int(row["pattern_y"]) != 1
            or int(row["pattern_z"]) != 1
            or int(row["phases"]) != 14
            or int(row["reference_count"]) != 14
            or int(row["low_reference_count"]) != 0
            or int(row["high_candidate_count"]) != 14
        ):
            raise ValueError(
                "Object 1217 group {} is not a 14-phase sprite-only group".format(
                    row["group_index"]
                )
            )

    if len(refs) != 98:
        raise ValueError("Object 1217 must have exactly 98 high sprite references")
    ordered_kidx = sorted(int(row["kidx"]) for row in refs)
    if tuple(ordered_kidx) != OBJECT_1217_EXPECTED_KIDX:
        raise ValueError("Object 1217 KIDX set must be the unique range 218506..218603")
    if any(
        not row["parent_map_found"]
        or int(row["parent_width"]) != 32
        or int(row["parent_height"]) != 32
        or int(row["parent_shard"]) != 30
        or int(row["field_a"]) != 0
        or int(row["field_b"]) != 0
        or row["pointer_range"] != "COMPRESSED_PAYLOAD"
        or not 0 <= int(row["parent_delta"]) < int(row["parent_compressed_size"])
        for row in refs
    ):
        raise ValueError(
            "Object 1217 references must map to shard-30 32x32 compressed parents with A/B=0"
        )

    group_summaries = []
    for group in groups:
        group_index = int(group["group_index"])
        group_refs = [
            row for row in refs
            if int(row["group_index"]) == group_index
        ]
        group_kidx = sorted(int(row["kidx"]) for row in group_refs)
        parent_ids = {int(row["native_sprite_parent_id"]) for row in group_refs}
        if (
            len(group_refs) != 14
            or len(set(group_kidx)) != 14
            or len(parent_ids) != OBJECT_1217_EXPECTED_PARENT_COUNTS[group_index]
        ):
            raise ValueError(
                "Object 1217 group {} reference/parent cardinality changed".format(
                    group_index
                )
            )
        group_summaries.append({
            "group_index": group_index,
            "group_kdat_offset": int(group["group_kdat_offset"]),
            "canvas": [1, 1],
            "layers": 1,
            "pattern": [1, 1, 1],
            "phases": 14,
            "reference_count": len(group_refs),
            "first_kidx": min(group_kidx),
            "last_kidx": max(group_kidx),
            "unique_kidx_count": len(set(group_kidx)),
            "unique_native_parent_count": len(parent_ids),
            "parent_shard": 30,
            "all_parents_32x32": True,
            "all_a_b_zero": True,
        })

    parent_to_refs: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in refs:
        parent_to_refs[int(row["native_sprite_parent_id"])].append(row)
    unique_parents = set(parent_to_refs)
    multiplicity_counts: dict[str, int] = {}
    for parent_rows in parent_to_refs.values():
        multiplicity = len(parent_rows)
        key = str(multiplicity)
        multiplicity_counts[key] = multiplicity_counts.get(key, 0) + 1
    if len(unique_parents) != 78 or multiplicity_counts != {"1": 58, "2": 20}:
        raise ValueError(
            "Object 1217 parent mapping must contain 58 single-KIDX and 20 dual-KIDX parents"
        )
    duplicate_parent_offset_pairs = []
    for parent_id, parent_rows in sorted(parent_to_refs.items()):
        if len(parent_rows) != 2:
            continue
        ordered_rows = sorted(parent_rows, key=lambda row: int(row["parent_delta"]))
        if int(ordered_rows[0]["parent_delta"]) == int(ordered_rows[1]["parent_delta"]):
            raise ValueError("Two KIDX entries into one parent must have distinct payload deltas")
        duplicate_parent_offset_pairs.append({
            "native_sprite_parent_id": parent_id,
            "kidx_values": [int(row["kidx"]) for row in ordered_rows],
            "payload_deltas": [int(row["parent_delta"]) for row in ordered_rows],
            "compressed_size": int(ordered_rows[0]["parent_compressed_size"]),
            "parent_ordinal": int(ordered_rows[0]["parent_ordinal"]),
        })

    return {
        "structural_pattern_valid": True,
        "object_index": 1217,
        "segment_start": 2507162,
        "segment_end": 2508312,
        "segment_length": 1150,
        "group_count": len(groups),
        "group_offsets": list(OBJECT_1217_EXPECTED_GROUP_OFFSETS),
        "canvas": [1, 1],
        "layers": 1,
        "pattern": [1, 1, 1],
        "phases_per_group": 14,
        "references_per_group": 14,
        "total_high_reference_occurrences": len(refs),
        "unique_kidx_count": len(set(ordered_kidx)),
        "kidx_min": min(ordered_kidx),
        "kidx_max": max(ordered_kidx),
        "unique_native_parent_count": len(unique_parents),
        "parent_kidx_multiplicity_histogram": multiplicity_counts,
        "parents_with_two_kidx_entries": duplicate_parent_offset_pairs,
        "parent_payload_delta_min": min(int(row["parent_delta"]) for row in refs),
        "parent_payload_delta_max": max(int(row["parent_delta"]) for row in refs),
        "all_payload_deltas_within_compressed_record": True,
        "pointer_range": "COMPRESSED_PAYLOAD",
        "parent_shards": [30],
        "parent_dimensions": [32, 32],
        "all_a_b_zero": True,
        "all_references_mapped": True,
        "group_summaries": group_summaries,
        "native_recursive_expansion_proven": False,
        "native_phase_playback_proven": False,
    }


def test_object1217_phase_groups() -> None:
    groups = []
    sprites = []
    parent_counts = OBJECT_1217_EXPECTED_PARENT_COUNTS
    next_kidx = 218506
    next_parent = 218475
    parent_ids_by_group: dict[int, list[int]] = {}
    for group_index, offset in enumerate(OBJECT_1217_EXPECTED_GROUP_OFFSETS):
        groups.append({
            "object_index": 1217, "group_index": group_index,
            "group_kdat_offset": offset, "width": 1, "height": 1,
            "layers": 1, "pattern_x": 1, "pattern_y": 1, "pattern_z": 1,
            "phases": 14, "reference_count": 14, "low_reference_count": 0,
            "high_candidate_count": 14,
        })
        group_parents = []
        for parent_index in range(parent_counts[group_index]):
            group_parents.append(next_parent + parent_index)
        if group_index == 3:
            # The real groups share one outer parent across the group2/group3 boundary.
            group_parents[0] = parent_ids_by_group[2][-1]
        parent_ids_by_group[group_index] = group_parents
        for phase_index in range(14):
            parent_id = group_parents[phase_index % len(group_parents)]
            sprites.append({
                "object_index": 1217, "group_index": group_index,
                "kidx": next_kidx, "field_a": 0, "field_b": 0,
                "parent_map_found": True, "native_sprite_parent_id": parent_id,
                "parent_width": 32, "parent_height": 32, "parent_shard": 30,
                "parent_delta": 19 + len(sprites) * 25,
                "parent_compressed_size": 2800,
                "parent_ordinal": parent_id - 218255,
                "pointer_range": "COMPRESSED_PAYLOAD",
            })
            next_kidx += 1
        next_parent += parent_counts[group_index]

    result = audit_object1217_phase_groups(groups, sprites)
    if (
        not result["structural_pattern_valid"]
        or result["total_high_reference_occurrences"] != 98
        or result["unique_kidx_count"] != 98
        or result["unique_native_parent_count"] != 78
        or result["parent_kidx_multiplicity_histogram"] != {"1": 58, "2": 20}
        or len(result["parents_with_two_kidx_entries"]) != 20
    ):
        raise ValueError("Object 1217 positive phase-group fixture failed")

    try:
        audit_object1217_phase_groups(groups, sprites[:-1])
    except ValueError:
        return
    raise ValueError("Object 1217 incomplete reference fixture was not rejected")


def build_audit(args: argparse.Namespace) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    kdat = args.kdat.read_bytes()
    segments = read_csv(args.segments)
    segment_by_object = {int(row["kidx_object_index"]): row for row in segments}
    physical_rows = read_csv(args.physical_refs)
    physical_by_kidx: dict[int, list[dict[str, str]]] = defaultdict(list)
    for row in physical_rows:
        physical_by_kidx[int(row["kidx_index"])].append(row)
    prefix = sprite_export.read_native_id_prefix(args.all_shards)
    parents = sprite_export.read_sprite_parents(args.kidx_map, prefix)

    missing_roots = sorted(set(ROOT_OBJECTS) - set(segment_by_object))
    if missing_roots:
        raise ValueError("Missing root KDAT object segments: {}".format(missing_roots))

    nodes: set[int] = set()
    depths = {object_index: 0 for object_index in ROOT_OBJECTS}
    queue = deque(ROOT_OBJECTS)
    adjacency: dict[int, set[int]] = {}
    group_rows: list[dict[str, Any]] = []
    sprite_rows: list[dict[str, Any]] = []
    low_edge_rows: list[dict[str, Any]] = []
    object_stats: list[dict[str, Any]] = []
    unresolved_low_targets: set[int] = set()
    total_low_refs = total_high_refs = 0

    while queue:
        object_index = queue.popleft()
        if object_index in nodes:
            continue
        nodes.add(object_index)
        segment = segment_by_object.get(object_index)
        if segment is None:
            unresolved_low_targets.add(object_index)
            adjacency[object_index] = set()
            object_stats.append({
                "object_index": object_index, "depth": depths[object_index],
                "resolved": False, "group_count": 0, "segment_length": 0,
                "low_reference_count": 0, "high_candidate_count": 0,
            })
            continue

        groups, segment_start, segment_end = parse_object_groups(kdat, segment)
        low_count = high_count = 0
        children: set[int] = set()
        for group_index, group in enumerate(groups):
            group_abs = segment_start + int(group["offset"])
            group_rows.append({
                "object_index": object_index, "depth": depths[object_index],
                "group_index": group_index, "group_kdat_offset": group_abs,
                "width": group["width"], "height": group["height"],
                "layers": group["layers"], "pattern_x": group["pattern_x"],
                "pattern_y": group["pattern_y"], "pattern_z": group["pattern_z"],
                "phases": group["phases"], "reference_count": group["reference_count"],
                "low_reference_count": len(group["low_refs"]),
                "high_candidate_count": len(group["high_refs"]),
            })
            low_count += len(group["low_refs"])
            total_low_refs += len(group["low_refs"])
            for low_reference_index, ref in enumerate(group["low_refs"]):
                target = int(ref["kidx"])
                low_edge_rows.append({
                    "source_object_index": object_index,
                    "source_depth": depths[object_index],
                    "group_index": group_index,
                    "group_kdat_offset": group_abs,
                    "low_reference_index": low_reference_index,
                    "reference_index_in_group": int(ref["reference_index"]),
                    "target_kdat_object_index": target,
                    "field_a": int(ref["a"]),
                    "field_b": int(ref["b"]),
                    "group_reference_count": int(group["reference_count"]),
                    "group_low_reference_count": len(group["low_refs"]),
                    "group_high_candidate_count": len(group["high_refs"]),
                    "width": int(group["width"]),
                    "height": int(group["height"]),
                    "layers": int(group["layers"]),
                    "pattern_x": int(group["pattern_x"]),
                    "pattern_y": int(group["pattern_y"]),
                    "pattern_z": int(group["pattern_z"]),
                    "phases": int(group["phases"]),
                })
                children.add(target)
                if target not in depths:
                    depths[target] = depths[object_index] + 1
                    queue.append(target)
                else:
                    depths[target] = min(depths[target], depths[object_index] + 1)

            high_count += len(group["high_refs"])
            total_high_refs += len(group["high_refs"])
            for reference_index, ref in enumerate(group["high_refs"]):
                kidx = int(ref["kidx"])
                parent = parents.get(kidx)
                physical = physical_by_kidx.get(kidx, [])
                physical_parent_ids = sorted({int(row["native_sprite_id"]) for row in physical})
                if parent is not None and physical_parent_ids and physical_parent_ids != [int(parent["native_sprite_id"])]:
                    raise ValueError("Physical export disagrees with all-shard parent map for KIDX {}".format(kidx))
                sprite_rows.append({
                    "object_index": object_index, "depth": depths[object_index],
                    "group_index": group_index, "group_kdat_offset": group_abs,
                    "reference_index_in_high_refs": reference_index,
                    "reference_index_in_group": int(ref["reference_index"]),
                    "kidx": kidx, "field_a": int(ref["a"]), "field_b": int(ref["b"]),
                    "parent_map_found": parent is not None,
                    "native_sprite_parent_id": int(parent["native_sprite_id"]) if parent else "",
                    "parent_shard": int(parent["shard"]) if parent else "",
                    "parent_ordinal": int(parent["ordinal"]) if parent else "",
                    "parent_width": int(parent["width"]) if parent else "",
                    "parent_height": int(parent["height"]) if parent else "",
                    "parent_compressed_size": int(parent["compressed_size"]) if parent else "",
                    "parent_delta": int(parent["delta"]) if parent else "",
                    "pointer_range": parent["pointer_range"] if parent else "",
                    "physical_export_occurrences": len(physical),
                })

        adjacency[object_index] = children
        object_stats.append({
            "object_index": object_index, "depth": depths[object_index],
            "resolved": True, "record_index": segment["kdat_record_index"],
            "segment_start": segment_start, "segment_end": segment_end,
            "segment_length": segment_end - segment_start,
            "group_count": len(groups), "low_reference_count": low_count,
            "high_candidate_count": high_count,
            "unique_high_kidx_count": len({int(ref["kidx"]) for group in groups for ref in group["high_refs"]}),
            "label_sample": segment.get("strings", ""),
        })

    root_sprite_rows = [row for row in sprite_rows if int(row["depth"]) == 0]
    child_sprite_rows = [row for row in sprite_rows if int(row["depth"]) > 0]
    mapped_root_rows = [row for row in root_sprite_rows if row["parent_map_found"]]
    mapped_child_rows = [row for row in child_sprite_rows if row["parent_map_found"]]
    mapped_root_unique_kidx = sorted({int(row["kidx"]) for row in mapped_root_rows})
    mapped_root_parent_ids = sorted({int(row["native_sprite_parent_id"]) for row in mapped_root_rows})
    unresolved_root_sprite_kidx = sorted({int(row["kidx"]) for row in root_sprite_rows if not row["parent_map_found"]})
    unresolved_child_sprite_kidx = sorted({int(row["kidx"]) for row in child_sprite_rows if not row["parent_map_found"]})
    group_reference_order_rows = []
    for row in low_edge_rows:
        group_reference_order_rows.append({
            "object_index": int(row["source_object_index"]),
            "depth": int(row["source_depth"]),
            "group_index": int(row["group_index"]),
            "group_kdat_offset": int(row["group_kdat_offset"]),
            "reference_index_in_group": int(row["reference_index_in_group"]),
            "namespace": "low_kdat_object",
            "kidx": int(row["target_kdat_object_index"]),
            "native_sprite_parent_id": "",
            "field_a": int(row["field_a"]),
            "field_b": int(row["field_b"]),
        })
    for row in sprite_rows:
        group_reference_order_rows.append({
            "object_index": int(row["object_index"]),
            "depth": int(row["depth"]),
            "group_index": int(row["group_index"]),
            "group_kdat_offset": int(row["group_kdat_offset"]),
            "reference_index_in_group": int(row["reference_index_in_group"]),
            "namespace": "high_sprite_candidate",
            "kidx": int(row["kidx"]),
            "native_sprite_parent_id": row["native_sprite_parent_id"],
            "field_a": int(row["field_a"]),
            "field_b": int(row["field_b"]),
        })
    group_reference_order_rows.sort(key=lambda row: (
        row["object_index"], row["group_index"], row["reference_index_in_group"]
    ))
    object177_group_sequences = {}
    for group_index in range(53, 61):
        ordered = [
            row for row in group_reference_order_rows
            if row["object_index"] == 177 and row["group_index"] == group_index
        ]
        if [row["reference_index_in_group"] for row in ordered] != [0, 1, 2, 3]:
            raise ValueError(
                "Object177 group {} did not preserve ordered references".format(group_index)
            )
        object177_group_sequences[str(group_index)] = [
            {
                "index": row["reference_index_in_group"],
                "namespace": row["namespace"],
                "kidx": row["kidx"],
                "native_sprite_parent_id": row["native_sprite_parent_id"],
                "a": row["field_a"],
                "b": row["field_b"],
            }
            for row in ordered
        ]
    root_unique_kidx = sorted({int(row["kidx"]) for row in root_sprite_rows})
    child_unique_kidx = sorted({int(row["kidx"]) for row in child_sprite_rows})
    root_missing_physical_kidx = sorted(
        kidx for kidx in root_unique_kidx if not physical_by_kidx.get(kidx)
    )
    child_missing_physical_kidx = sorted(
        kidx for kidx in child_unique_kidx if not physical_by_kidx.get(kidx)
    )
    root_candidate_refs_without_physical_row = sum(
        1 for row in root_sprite_rows if not physical_by_kidx.get(int(row["kidx"]))
    )
    child_candidate_refs_without_physical_row = sum(
        1 for row in child_sprite_rows if not physical_by_kidx.get(int(row["kidx"]))
    )
    root_physical_export_rows_for_unique_kidx = sum(
        len(physical_by_kidx[kidx]) for kidx in root_unique_kidx
    )
    child_physical_export_rows_for_unique_kidx = sum(
        len(physical_by_kidx[kidx]) for kidx in child_unique_kidx
    )
    repeated_pattern_rows = [
        row for row in group_rows
        if int(row["object_index"]) == 177
        and int(row["group_index"]) in range(53, 61)
    ]
    repeated_pattern_edges = [
        row for row in low_edge_rows
        if int(row["source_object_index"]) == 177
        and int(row["group_index"]) in range(53, 61)
    ]
    repeated_pattern_sprites = [
        row for row in sprite_rows
        if int(row["object_index"]) == 177
        and int(row["group_index"]) in range(53, 61)
    ]
    repeated_pattern_valid = (
        len(repeated_pattern_rows) == 8
        and all(
            int(row["width"]) == 1
            and int(row["height"]) == 1
            and int(row["layers"]) == 2
            and int(row["pattern_x"]) == 1
            and int(row["pattern_y"]) == 1
            and int(row["pattern_z"]) == 1
            and int(row["phases"]) == 2
            and int(row["reference_count"]) == 4
            and int(row["low_reference_count"]) == 2
            and int(row["high_candidate_count"]) == 2
            for row in repeated_pattern_rows
        )
        and len(repeated_pattern_edges) == 16
        and all(
            int(row["target_kdat_object_index"]) == 1217
            and int(row["field_a"]) == 4
            and int(row["field_b"]) == 4
            for row in repeated_pattern_edges
        )
        and len(repeated_pattern_sprites) == 16
        and {
            (int(row["kidx"]), int(row["field_a"]), int(row["field_b"]),
             int(row["native_sprite_parent_id"]))
            for row in repeated_pattern_sprites
        } == {(7916, 0, 0, 7915), (7917, 0, 0, 7916)}
    )
    object1217_phase_summary = audit_object1217_phase_groups(
        group_rows, sprite_rows
    )
    closure_metrics = object_graph.graph_metrics(nodes, set(ROOT_OBJECTS), adjacency)
    summary = {
        "status": "PASS" if (
            set(ROOT_OBJECTS).issubset(nodes)
            and closure_metrics["acyclic"]
            and all(row["resolved"] for row in object_stats)
            and len(root_sprite_rows) == EXPECTED_HIGH_ROOT_REFS
            and len(mapped_root_rows) == EXPECTED_MAPPED_ROOT_REFS
            and repeated_pattern_valid
            and object1217_phase_summary["structural_pattern_valid"]
        ) else "REVIEW",
        "root_objects": list(ROOT_OBJECTS),
        "root_object_count": len(ROOT_OBJECTS),
        "closure_object_count": len(nodes),
        "depth_counts": {str(d): sum(1 for value in depths.values() if value == d) for d in sorted(set(depths.values()))},
        "graph": closure_metrics,
        "root_object_group_shape_distribution": [],
        "object_1217_phase_group_pattern": object1217_phase_summary,
        "object_177_repeated_composition_pattern": {
            "group_indices": list(range(53, 61)),
            "group_count": len(repeated_pattern_rows),
            "dimensions": {
                "width": 1, "height": 1, "layers": 2,
                "pattern_x": 1, "pattern_y": 1, "pattern_z": 1, "phases": 2,
            },
            "references_per_group": 4,
            "low_object_references_per_group": 2,
            "high_sprite_references_per_group": 2,
            "low_object_target": 1217,
            "low_reference_occurrences": len(repeated_pattern_edges),
            "low_reference_a_b": [4, 4],
            "high_kidx_parent_pairs": [[7916, 7915], [7917, 7916]],
            "high_reference_occurrences": len(repeated_pattern_sprites),
            "all_eight_group_signatures_match": repeated_pattern_valid,
            "ordered_references_by_group": object177_group_sequences,
            "native_recursive_expansion_proven": False,
        },
        "unresolved_low_object_ids": sorted(unresolved_low_targets),
        "accepted_groups_across_closure": len(group_rows),
        "low_reference_occurrences_across_closure": total_low_refs,
        "high_candidate_occurrences_across_closure": total_high_refs,
        "root_object_high_candidate_occurrences": len(root_sprite_rows),
        "root_object_high_candidate_unique_kidx": len({int(row['kidx']) for row in root_sprite_rows}),
        "root_object_high_candidate_mapped_occurrences": len(mapped_root_rows),
        "root_object_high_candidate_unmapped_occurrences": len(root_sprite_rows) - len(mapped_root_rows),
        "root_object_high_candidate_unique_native_parent_ids": len(mapped_root_parent_ids),
        "root_object_high_candidate_unique_kidx_unmapped": unresolved_root_sprite_kidx,
        "root_object_high_candidate_unique_kidx_absent_from_physical_export": root_missing_physical_kidx,
        "root_object_candidate_reference_occurrences_absent_from_physical_export": root_candidate_refs_without_physical_row,
        "root_object_physical_export_rows_for_unique_candidate_kidx": root_physical_export_rows_for_unique_kidx,
        "child_object_high_candidate_occurrences": len(child_sprite_rows),
        "child_object_high_candidate_mapped_occurrences": len(mapped_child_rows),
        "child_object_high_candidate_unique_native_parent_ids": len({int(row['native_sprite_parent_id']) for row in child_sprite_rows if row['parent_map_found']}),
        "child_object_high_candidate_unmapped_occurrences": len(child_sprite_rows) - len(mapped_child_rows),
        "child_object_high_candidate_unique_kidx_unmapped": unresolved_child_sprite_kidx,
        "child_object_high_candidate_unique_kidx_absent_from_physical_export": child_missing_physical_kidx,
        "child_object_candidate_reference_occurrences_absent_from_physical_export": child_candidate_refs_without_physical_row,
        "child_object_physical_export_rows_for_unique_candidate_kidx": child_physical_export_rows_for_unique_kidx,
        "limitations": [
            "Only complete FF FF groups passing KIDX/A/B range checks are included; unframed preambles and opaque payloads are omitted.",
            "This is a structural candidate graph, not proof that the native client recursively expands low KDAT KIDX references.",
            "A parent map match identifies a native outer SPR parent, not final Redemption sprite output.",
            "The nine low objects are direct references from Item 383; depth-1 child objects are conditional on recursive expansion semantics.",
        ],
    }
    shape_counts: dict[tuple[Any, ...], int] = defaultdict(int)
    for row in group_rows:
        if int(row["depth"]) == 0:
            key = tuple(int(row[field]) for field in (
                "width", "height", "layers", "pattern_x", "pattern_y",
                "pattern_z", "phases", "reference_count",
                "low_reference_count", "high_candidate_count",
            ))
            shape_counts[key] += 1
    summary["root_object_group_shape_distribution"] = [
        {
            "width": key[0], "height": key[1], "layers": key[2],
            "pattern_x": key[3], "pattern_y": key[4], "pattern_z": key[5],
            "phases": key[6], "reference_count": key[7],
            "low_reference_count": key[8], "high_candidate_count": key[9],
            "group_count": count,
        }
        for key, count in sorted(shape_counts.items())
    ]
    return (
        summary, object_stats, group_rows, sprite_rows,
        low_edge_rows, group_reference_order_rows,
    )


def write_outputs(
    output_dir: Path,
    summary: dict[str, Any],
    object_stats: list[dict[str, Any]],
    group_rows: list[dict[str, Any]],
    sprite_rows: list[dict[str, Any]],
    low_edge_rows: list[dict[str, Any]],
    group_reference_order_rows: list[dict[str, Any]],
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    write_csv(output_dir / "objects.csv", object_stats)
    write_csv(output_dir / "accepted_groups.csv", group_rows)
    write_csv(output_dir / "sprite_candidate_references.csv", sprite_rows)
    write_csv(output_dir / "low_object_reference_edges.csv", low_edge_rows)
    write_csv(output_dir / "group_reference_order.csv", group_reference_order_rows)
    write_csv(
        output_dir / "root_group_shape_distribution.csv",
        summary["root_object_group_shape_distribution"],
    )
    report = [
        "# Item 383 low-KIDX object sprite candidates",
        "",
        "Status: {}".format(summary["status"]),
        "",
        "The Item 383 parser group directly references low KDAT objects 171..179. This report scans accepted FF FF groups inside those objects and any low-KIDX child objects. It does not claim that the native renderer recursively expands these objects.",
        "",
        "| Object | Depth | Bytes | Groups | Low refs | High candidates | Mapped high candidates | Unique mapped parents |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in sorted(object_stats, key=lambda value: (int(value["depth"]), int(value["object_index"]))):
        object_rows = [item for item in sprite_rows if int(item["object_index"]) == int(row["object_index"])]
        report.append("| {} | {} | {} | {} | {} | {} | {} | {} |".format(
            row["object_index"], row["depth"], row.get("segment_length", 0),
            row.get("group_count", 0), row.get("low_reference_count", 0),
            row.get("high_candidate_count", 0),
            sum(1 for item in object_rows if item["parent_map_found"]),
            len({int(item["native_sprite_parent_id"]) for item in object_rows if item["parent_map_found"]}),
        ))
    report.extend([
        "",
        "## Root group structural shapes",
        "",
        "| Canvas | Layers | Pattern | Phases | Refs | Low refs | High refs | Groups |",
        "|---|---:|---|---:|---:|---:|---:|---:|",
        *[
            "| {}x{} | {} | {}x{}x{} | {} | {} | {} | {} | {} |".format(
                row["width"], row["height"], row["layers"],
                row["pattern_x"], row["pattern_y"], row["pattern_z"],
                row["phases"], row["reference_count"],
                row["low_reference_count"], row["high_candidate_count"],
                row["group_count"],
            )
            for row in summary["root_object_group_shape_distribution"]
        ],
        "",
        "## Repeated object 177 composition candidate",
        "",
        "- Groups 53..60: {} groups with 1x1 canvas, 2 layers and 2 phases.".format(
            summary["object_177_repeated_composition_pattern"]["group_count"]
        ),
        "- Each group: 4 refs (2 low object refs + 2 high sprite-parent refs).",
        "- All 16 low refs point to KDAT object 1217 with A/B=4/4.",
        "- The 16 high refs are KIDX 7916 -> native parent 7915 and KIDX 7917 -> native parent 7916; A/B=0/0.",
        "- This is a repeated structural motif; native recursive expansion is not proven.",
        "",
        "| Source group | KDAT offset | Low child | A | B |",
        "|---:|---:|---:|---:|---:|",
        *[
            "| {} | {} | {} | {} | {} |".format(
                row["group_index"], row["group_kdat_offset"],
                row["target_kdat_object_index"], row["field_a"], row["field_b"]
            )
            for row in low_edge_rows
            if int(row["source_object_index"]) == 177
            and int(row["group_index"]) in range(53, 61)
        ],
        "",
        "## Child object 1217: seven 14-phase groups",
        "",
        "- Physical segment: [2507162,2508312), 1,150 bytes.",
        "- Seven groups, each with 1x1 canvas, one layer, pattern1x1x1, 14 phases and 14 high sprite references.",
        "- 98 unique KIDX values: 218506..218603; all map to 32x32 native outer SPR parents in shard30.",
        "- A/B is 0/0 for all references; the 98 KIDX values resolve to 78 distinct native outer parent IDs.",
        "- This is a structural phase-group signature, not proof of recursive native expansion or playback.",
        "",
        "| Group | KDAT offset | KIDX range | Unique native parents |",
        "|---:|---:|---:|---:|",
        *[
            "| {} | {} | {}–{} | {} |".format(
                row["group_index"], row["group_kdat_offset"],
                row["first_kidx"], row["last_kidx"],
                row["unique_native_parent_count"],
            )
            for row in summary["object_1217_phase_group_pattern"]["group_summaries"]
        ],
        "",
        "## Root-object high-range references",
        "",
        "- High-range candidates inside direct objects 171..179: {}.".format(summary["root_object_high_candidate_occurrences"]),
        "- Unique candidate KIDX values: {}.".format(summary["root_object_high_candidate_unique_kidx"]),
        "- Mapped candidate occurrences: {}.".format(summary["root_object_high_candidate_mapped_occurrences"]),
        "- Unmapped occurrences: {}.".format(summary["root_object_high_candidate_unmapped_occurrences"]),
        "- Unique native outer SPR parent IDs among mapped candidates: {}.".format(summary["root_object_high_candidate_unique_native_parent_ids"]),
        "- Unmapped candidate KIDX values: {}.".format(summary["root_object_high_candidate_unique_kidx_unmapped"]),
        "- Candidate reference occurrences whose KIDX is absent from the corrected physical export: {}.".format(summary["root_object_candidate_reference_occurrences_absent_from_physical_export"]),
        "- Distinct candidate KIDX values absent from the corrected physical export: {}.".format(summary["root_object_high_candidate_unique_kidx_absent_from_physical_export"]),
        "- Physical export rows for the distinct candidate KIDX set: {}.".format(summary["root_object_physical_export_rows_for_unique_candidate_kidx"]),
        "",
        "## Child-object references",
        "",
        "- Additional depth-1 high-range candidate occurrences: {}.".format(summary["child_object_high_candidate_occurrences"]),
        "- Mapped occurrences: {}.".format(summary["child_object_high_candidate_mapped_occurrences"]),
        "- Unique mapped native parent IDs: {}.".format(summary["child_object_high_candidate_unique_native_parent_ids"]),
        "- Candidate reference occurrences whose KIDX is absent from the corrected physical export: {}.".format(summary["child_object_candidate_reference_occurrences_absent_from_physical_export"]),
        "- Distinct candidate KIDX values absent from the corrected physical export: {}.".format(summary["child_object_high_candidate_unique_kidx_absent_from_physical_export"]),
        "- Physical export rows for the distinct candidate KIDX set: {}.".format(summary["child_object_physical_export_rows_for_unique_candidate_kidx"]),
        "",
        "## Interpretation",
        "",
        "The 171..179 references are direct from native Item 383's parser-matched group. Their internal groups expose a candidate set of native outer SPR parents, but the parser's structural format alone cannot prove how the client consumes these nested objects. The depth-1 child objects are an additional conditional layer.",
        "",
        "Native parent IDs are not final Redemption SPR IDs. Pixel decoding, A/B composition and blitter placement remain unresolved. This audit does not modify production DAT/SPR or production crosswalk files.",
        "",
    ])
    (output_dir / "report.md").write_text("\n".join(report), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kdat", type=Path, default=DEFAULT_KDAT)
    parser.add_argument("--segments", type=Path, default=DEFAULT_SEGMENTS)
    parser.add_argument("--all-shards", type=Path, default=DEFAULT_ALL_SHARDS)
    parser.add_argument("--kidx-map", type=Path, default=DEFAULT_KIDX_MAP)
    parser.add_argument("--physical-refs", type=Path, default=DEFAULT_PHYSICAL_REFS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    self_test()
    test_object1217_phase_groups()
    if args.self_test:
        print("PASS: Item 383 low-object sprite candidate self-test")
        return 0
    summary, objects, groups, sprites, low_edges, ordered_refs = build_audit(args)
    write_outputs(
        args.output_dir, summary, objects, groups, sprites, low_edges, ordered_refs
    )
    print(json.dumps(summary, indent=2))
    return 0 if summary["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
