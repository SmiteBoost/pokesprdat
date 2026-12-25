#!/usr/bin/env python3
"""Build the low-KIDX KDAT object graph reachable from captured ThingTypes."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_KDAT = ROOT / "Saidas/pxg_kdat_decrypted/things.kdat"
DEFAULT_CROSSWALK = ROOT / "Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv"
DEFAULT_SEGMENTS = ROOT / "Saidas/pxg_kdat_object_segments.csv"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_low_kidx_object_graph_20261223"
KDAT_OBJECT_KIDX_LIMIT = 2967
KIDX_ENTRY_COUNT = 294904
MAX_GROUP_REFS = 4096
MAX_AB = 31


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def u16(data: bytes, offset: int) -> int:
    return data[offset] | (data[offset + 1] << 8)


def u32(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset:offset + 4], "little", signed=False)


def scan_groups(data: bytes) -> list[dict[str, Any]]:
    """Find complete FF FF groups with valid 8-byte KIDX/A/B tuples."""
    groups: list[dict[str, Any]] = []
    pos = 0
    while pos + 11 <= len(data):
        if data[pos] != 0xFF or data[pos + 1] != 0xFF:
            pos += 1
            continue

        width, height = data[pos + 2], data[pos + 3]
        multi = width > 1 or height > 1
        descriptor_length = 8 if multi else 7
        if pos + 2 + descriptor_length > len(data):
            pos += 1
            continue

        if multi:
            layers = data[pos + 5]
            pattern_x = data[pos + 6]
            pattern_y = data[pos + 7]
            pattern_z = data[pos + 8]
            phases = data[pos + 9]
        else:
            layers = data[pos + 4]
            pattern_x = data[pos + 5]
            pattern_y = data[pos + 6]
            pattern_z = data[pos + 7]
            phases = data[pos + 8]

        cardinality = (
            width * height * layers * pattern_x *
            pattern_y * pattern_z * phases
        )
        if cardinality < 1 or cardinality > MAX_GROUP_REFS:
            pos += 1
            continue

        refs_start = pos + 2 + descriptor_length
        refs_end = refs_start + cardinality * 8
        if refs_end > len(data):
            pos += 1
            continue

        low_refs: list[dict[str, int]] = []
        high_refs: list[dict[str, int]] = []
        all_refs: list[dict[str, int | str]] = []
        valid = True
        for reference_index, offset in enumerate(range(refs_start, refs_end, 8)):
            kidx = u32(data, offset)
            field_a = u16(data, offset + 4)
            field_b = u16(data, offset + 6)
            if kidx >= KIDX_ENTRY_COUNT or field_a > MAX_AB or field_b > MAX_AB:
                valid = False
                break
            namespace = (
                "low_kdat_object"
                if kidx < KDAT_OBJECT_KIDX_LIMIT
                else "high_sprite_candidate"
            )
            item = {
                "reference_index": reference_index,
                "kidx": kidx,
                "a": field_a,
                "b": field_b,
                "namespace": namespace,
            }
            all_refs.append(item)
            if kidx < KDAT_OBJECT_KIDX_LIMIT:
                low_refs.append(item)
            else:
                high_refs.append(item)

        if not valid:
            pos += 1
            continue

        groups.append({
            "offset": pos,
            "width": width,
            "height": height,
            "layers": layers,
            "pattern_x": pattern_x,
            "pattern_y": pattern_y,
            "pattern_z": pattern_z,
            "phases": phases,
            "reference_count": cardinality,
            "low_refs": low_refs,
            "high_refs": high_refs,
            "all_refs": all_refs,
        })
        pos = refs_end

    return groups


def graph_metrics(nodes: set[int], roots: set[int],
                  adjacency: dict[int, set[int]]) -> dict[str, Any]:
    indegree = {node: 0 for node in nodes}
    for source, targets in adjacency.items():
        for target in targets:
            if target in indegree:
                indegree[target] += 1
    for root in roots:
        if root in indegree:
            indegree[root] += 1  # virtual ThingType source edge

    queue = deque([-1])
    depth = {-1: -1}
    processed = 0
    while queue:
        source = queue.popleft()
        processed += 1
        targets = roots if source == -1 else adjacency.get(source, set())
        for target in targets:
            if target not in indegree:
                continue
            next_depth = depth[source] + 1
            depth[target] = max(depth.get(target, -1), next_depth)
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)

    acyclic = processed - 1 == len(nodes)
    depth_counts = Counter(depth_value for node, depth_value in depth.items()
                           if node != -1 and depth_value >= 0)
    return {
        "acyclic": acyclic,
        "topological_nodes_processed": processed - 1,
        "node_count": len(nodes),
        "max_depth": max(depth_counts) if depth_counts else 0,
        "depth_counts": dict(sorted(depth_counts.items())),
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def audit(kdat_path: Path, crosswalk_path: Path,
          segments_path: Path) -> tuple[dict[str, Any], list[dict[str, Any]],
                                        list[dict[str, Any]], list[dict[str, Any]]]:
    kdat = kdat_path.read_bytes()
    crosswalk = read_csv(crosswalk_path)
    segments = read_csv(segments_path)
    segment_by_object = {
        int(row["kidx_object_index"]): row for row in segments
    }

    roots: set[int] = set()
    root_edges: list[dict[str, Any]] = []
    for row in crosswalk:
        start = int(row["kdat_offset_start"])
        end = int(row["kdat_offset_end"])
        if start < 0 or end <= start or end > len(kdat):
            raise ValueError("Invalid parser KDAT interval at sequence {}".format(
                row["sequence"]
            ))
        groups = scan_groups(kdat[start:end])
        for group_index, group in enumerate(groups):
            for ref in group["low_refs"]:
                target = ref["kidx"]
                roots.add(target)
                root_edges.append({
                    "sequence": row["sequence"],
                    "thingtype_category": row["thingtype_category"],
                    "thingtype_id": row["thingtype_id"],
                    "segment_mapping_status": row["segment_mapping_status"],
                    "group_index": group_index,
                    "group_kdat_offset": start + group["offset"],
                    "target_object_index": target,
                    "field_a": ref["a"],
                    "field_b": ref["b"],
                    "target_segment_resolved": target in segment_by_object,
                })

    nodes: set[int] = set()
    queue = deque(sorted(roots))
    adjacency: dict[int, set[int]] = {}
    node_stats: dict[int, dict[str, Any]] = {}
    object_edges: list[dict[str, Any]] = []
    global_high_kidx: set[int] = set()
    total_groups = total_low_refs = total_high_refs = 0
    unresolved: set[int] = set()

    while queue:
        object_index = queue.popleft()
        if object_index in nodes:
            continue
        nodes.add(object_index)
        segment = segment_by_object.get(object_index)
        if segment is None:
            unresolved.add(object_index)
            adjacency[object_index] = set()
            node_stats[object_index] = {
                "resolved": False, "record_index": "", "segment_start": "",
                "segment_end": "", "segment_length": 0, "group_count": 0,
                "low_ref_count": 0, "high_range_kidx_candidate_count": 0,
                "unique_high_kidx_count": 0, "label_sample": "",
            }
            continue

        record_offset = int(segment["kdat_record_offset"])
        segment_start = record_offset + int(segment["local_start"])
        segment_end = record_offset + int(segment["local_end"])
        if segment_start < 0 or segment_end > len(kdat) or segment_end <= segment_start:
            raise ValueError("Invalid object segment for KIDX {}".format(object_index))

        groups = scan_groups(kdat[segment_start:segment_end])
        targets: set[int] = set()
        object_low_count = object_high_count = 0
        object_high_unique: set[int] = set()

        for group_index, group in enumerate(groups):
            total_groups += 1
            for ref in group["low_refs"]:
                target = ref["kidx"]
                object_low_count += 1
                total_low_refs += 1
                targets.add(target)
                object_edges.append({
                    "source_object_index": object_index,
                    "target_object_index": target,
                    "group_index": group_index,
                    "group_kdat_offset": segment_start + group["offset"],
                    "field_a": ref["a"],
                    "field_b": ref["b"],
                })
                if target not in nodes:
                    queue.append(target)
            for ref in group["high_refs"]:
                object_high_count += 1
                total_high_refs += 1
                object_high_unique.add(ref["kidx"])
                global_high_kidx.add(ref["kidx"])

        adjacency[object_index] = targets
        node_stats[object_index] = {
            "resolved": True,
            "record_index": segment["kdat_record_index"],
            "segment_start": segment_start,
            "segment_end": segment_end,
            "segment_length": segment_end - segment_start,
            "group_count": len(groups),
            "low_ref_count": object_low_count,
            "high_range_kidx_candidate_count": object_high_count,
            "unique_high_kidx_count": len(object_high_unique),
            "label_sample": segment.get("strings", ""),
        }

    metrics = graph_metrics(nodes, roots, adjacency)
    indegree = Counter()
    for source, targets in adjacency.items():
        for target in targets:
            indegree[target] += 1

    node_rows = []
    for object_index in sorted(nodes):
        stat = node_stats[object_index]
        node_rows.append({
            "object_index": object_index,
            **stat,
            "root_referenced": object_index in roots,
            "object_graph_fan_in": indegree[object_index],
        })

    unique_edges = {(row["source_object_index"], row["target_object_index"])
                    for row in object_edges}
    summary = {
        "status": "PASS" if metrics["acyclic"] else "REVIEW_CYCLE_DETECTED",
        "kdat_size": len(kdat),
        "kdat_sha256": hashlib.sha256(kdat).hexdigest(),
        "parser_interval_count": len(crosswalk),
        "direct_low_kidx_reference_count": len(root_edges),
        "direct_low_kidx_unique_object_count": len(roots),
        "closure_node_count": len(nodes),
        "resolved_object_count": len(nodes) - len(unresolved),
        "unresolved_object_ids": sorted(unresolved),
        "new_nodes_beyond_direct_roots": len(nodes - roots),
        "unique_object_edges": len(unique_edges),
        "low_kidx_reference_occurrences_inside_objects": total_low_refs,
        "accepted_groups_inside_objects": total_groups,
        "high_range_kidx_candidate_occurrences_inside_objects": total_high_refs,
        "distinct_high_range_kidx_candidates_inside_objects": len(global_high_kidx),
        "objects_with_groups": sum(bool(row["group_count"]) for row in node_rows),
        "objects_with_high_range_kidx_candidates": sum(bool(row["high_range_kidx_candidate_count"]) for row in node_rows),
        "objects_with_low_refs": sum(bool(row["low_ref_count"]) for row in node_rows),
        "objects_with_fan_in_2_plus": sum(row["object_graph_fan_in"] >= 2 for row in node_rows),
        "maximum_object_graph_fan_in": max(
            (row["object_graph_fan_in"] for row in node_rows), default=0
        ),
        "graph": metrics,
        "interpretation_limit": (
            "This graph follows only accepted FF FF groups with in-range KIDX/A/B. "
            "It is a structural candidate graph, not proof that the native client "
            "recursively expands low KIDX references. Unframed preambles and opaque "
            "PXG payloads are not included."
        ),
    }
    return summary, root_edges, node_rows, object_edges


def self_test() -> None:
    payload = (
        b"\xff\xff" + bytes([1, 1, 1, 2, 1, 1, 1])
        + (82).to_bytes(4, "little") + (1).to_bytes(2, "little") + (0).to_bytes(2, "little")
        + (200950).to_bytes(4, "little") + (0).to_bytes(2, "little") + (1).to_bytes(2, "little")
    )
    groups = scan_groups(payload)
    if len(groups) != 1 or len(groups[0]["low_refs"]) != 1 or len(groups[0]["high_refs"]) != 1:
        raise ValueError("low/high KIDX group scanner self-test failed")
    refs = groups[0]["all_refs"]
    if [item["reference_index"] for item in refs] != [0, 1]:
        raise ValueError("low/high KIDX original reference indices were not preserved")
    if [item["namespace"] for item in refs] != [
        "low_kdat_object", "high_sprite_candidate"
    ]:
        raise ValueError("low/high KIDX original interleave self-test failed")

    metrics = graph_metrics(
        {82, 171, 200},
        {82},
        {82: {171}, 171: {200}, 200: set()},
    )
    if not metrics["acyclic"] or metrics["max_depth"] != 2:
        raise ValueError("low-KIDX graph depth self-test failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kdat", type=Path, default=DEFAULT_KDAT)
    parser.add_argument("--crosswalk", type=Path, default=DEFAULT_CROSSWALK)
    parser.add_argument("--segments", type=Path, default=DEFAULT_SEGMENTS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    self_test()
    if args.self_test:
        print("PASS: low-KIDX object graph self-test")
        return 0

    summary, root_edges, nodes, edges = audit(
        args.kdat, args.crosswalk, args.segments
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    write_csv(args.output_dir / "thingtype_root_references.csv", root_edges)
    write_csv(args.output_dir / "object_nodes.csv", nodes)
    write_csv(args.output_dir / "object_edges.csv", edges)
    print(json.dumps(summary, indent=2))
    print("Wrote {}".format(args.output_dir))
    return 0 if summary["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
