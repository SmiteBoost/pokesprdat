#!/usr/bin/env python3
"""Build a directed graph from low-KIDX ThingType frame-group references."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT / "Saidas/pxg_parser_group_kidx_namespace_audit_20261223/thingtype_group_kidx_references.csv"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_parser_group_kidx_graph_20261223"


def read_references(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def strongly_connected_components(adjacency: dict[int, set[int]]) -> list[list[int]]:
    index = 0
    stack: list[int] = []
    on_stack: set[int] = set()
    indices: dict[int, int] = {}
    lowlink: dict[int, int] = {}
    components: list[list[int]] = []

    def visit(node: int) -> None:
        nonlocal index
        indices[node] = index
        lowlink[node] = index
        index += 1
        stack.append(node)
        on_stack.add(node)

        for target in adjacency.get(node, set()):
            if target not in indices:
                visit(target)
                lowlink[node] = min(lowlink[node], lowlink[target])
            elif target in on_stack:
                lowlink[node] = min(lowlink[node], indices[target])

        if lowlink[node] == indices[node]:
            component = []
            while True:
                target = stack.pop()
                on_stack.remove(target)
                component.append(target)
                if target == node:
                    break
            components.append(sorted(component))

    nodes = set(adjacency)
    for targets in adjacency.values():
        nodes.update(targets)
    for node in sorted(nodes):
        if node not in indices:
            visit(node)
    return components


def analyze(rows: list[dict[str, str]]) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    namespace_counts = Counter()
    a_b_counts: dict[str, Counter[tuple[int, int]]] = defaultdict(Counter)
    groups: dict[tuple[int, int], Counter[str]] = defaultdict(Counter)
    low_refs = []
    high_ref_count = 0

    for row in rows:
        namespace = row["namespace"]
        namespace_counts[namespace] += 1
        a = int(row["a"])
        b = int(row["b"])
        a_b_counts[namespace][(a, b)] += 1
        group_key = (int(row["sequence"]), int(row["group_index"]))
        groups[group_key][namespace] += 1
        if namespace == "low_kdat_object":
            low_refs.append(row)
        elif namespace == "high_spr_parent":
            high_ref_count += 1

    pair_counts: Counter[tuple[int, int]] = Counter()
    pair_thingtypes: dict[tuple[int, int], set[int]] = defaultdict(set)
    pair_groups: dict[tuple[int, int], set[tuple[int, int]]] = defaultdict(set)
    source_degree: Counter[int] = Counter()
    target_degree: Counter[int] = Counter()
    unresolved_source_rows = []
    unresolved_target_rows = []
    unresolved_by_key: dict[tuple[int, int, int], dict[str, Any]] = {}
    source_objects: set[int] = set()
    target_objects: set[int] = set()
    source_thingtypes: set[int] = set()
    adjacency: dict[int, set[int]] = defaultdict(set)

    for row in low_refs:
        target = int(row["target_kdat_object_index"])
        target_objects.add(target)
        source_id = int(row["thingtype_id"])
        source_thingtypes.add(source_id)
        source_raw = row.get("source_kdat_object_index", "").strip()
        source_values = [value.strip() for value in source_raw.split(";") if value.strip()]
        source_status = row.get("segment_mapping_status", "")
        source_proven = (
            source_status == "unique_full_containment"
            and len(source_values) == 1
            and source_values[0].isdigit()
        )
        target_resolved = row.get("low_kidx_resolved", "").strip().lower() == "true"
        reasons = []
        if not target_resolved:
            unresolved_target_rows.append(row)
            reasons.append("target_object_unresolved")
        if not source_proven:
            unresolved_source_rows.append(row)
            if len(source_values) > 1:
                reasons.append("source_object_ambiguous")
            elif source_values:
                reasons.append("source_object_unverified")
            else:
                reasons.append("source_object_unmapped")
        if reasons:
            key = (
                int(row["sequence"]),
                int(row["group_index"]),
                int(row["reference_index"]),
            )
            unresolved_by_key[key] = {
                **row,
                "unresolved_reason": ";".join(reasons),
            }
        if not source_proven:
            continue

        source = int(source_values[0])
        source_objects.add(source)
        if not target_resolved:
            continue

        pair = (source, target)
        pair_counts[pair] += 1
        pair_thingtypes[pair].add(source_id)
        pair_groups[pair].add((int(row["sequence"]), int(row["group_index"])))
        source_degree[source] += 1
        target_degree[target] += 1
        adjacency[source].add(target)

    components = strongly_connected_components(adjacency)
    cyclic_components = [
        component for component in components
        if len(component) > 1 or (
            len(component) == 1 and component[0] in adjacency.get(component[0], set())
        )
    ]
    edge_rows = []
    for (source, target), count in sorted(pair_counts.items()):
        edge_rows.append({
            "source_kdat_object_index": source,
            "target_kdat_object_index": target,
            "reference_count": count,
            "source_thingtype_ids": ";".join(
                str(value) for value in sorted(pair_thingtypes[(source, target)])
            ),
            "group_count": len(pair_groups[(source, target)]),
            "is_self_reference": str(source == target).lower(),
        })

    summary = {
        "status": "PASS" if len(rows) == sum(namespace_counts.values()) else "REVIEW",
        "reference_row_count": len(rows),
        "namespace_reference_counts": dict(namespace_counts),
        "low_kidx_reference_count": len(low_refs),
        "high_spr_parent_reference_count": high_ref_count,
        "low_kidx_distinct_target_objects": len(target_objects),
        "low_kidx_target_object_min": min(target_objects) if target_objects else None,
        "low_kidx_target_object_max": max(target_objects) if target_objects else None,
        "low_kidx_resolved_target_reference_count": len(low_refs) - len(unresolved_target_rows),
        "low_kidx_unresolved_target_reference_count": len(unresolved_target_rows),
        "low_kidx_references_with_source_object_mapping": len(low_refs) - len(unresolved_source_rows),
        "low_kidx_references_without_source_object_mapping": len(unresolved_source_rows),
        "distinct_source_kdat_objects": len(source_objects),
        "distinct_source_thingtype_ids": len(source_thingtypes),
        "resolved_object_edge_count": sum(pair_counts.values()),
        "distinct_resolved_object_edges": len(pair_counts),
        "self_reference_edge_count": sum(1 for source, target in pair_counts if source == target),
        "source_object_out_degree_top10": [
            {"object_index": key, "references": value}
            for key, value in source_degree.most_common(10)
        ],
        "target_object_in_degree_top10": [
            {"object_index": key, "references": value}
            for key, value in target_degree.most_common(10)
        ],
        "strongly_connected_component_count": len(components),
        "cyclic_component_count": len(cyclic_components),
        "cyclic_components_sample": cyclic_components[:50],
        "group_namespace_combinations": {
            "low_only": sum(1 for value in groups.values() if value["low_kdat_object"] and not value["high_spr_parent"]),
            "high_only": sum(1 for value in groups.values() if value["high_spr_parent"] and not value["low_kdat_object"]),
            "mixed": sum(1 for value in groups.values() if value["low_kdat_object"] and value["high_spr_parent"]),
        },
        "A_B_values_by_namespace": {
            key: [
                {"A": a, "B": b, "count": count}
                for (a, b), count in sorted(value.items())
            ]
            for key, value in sorted(a_b_counts.items())
        },
        "interpretation_limit": (
            "Edges are parser-observed low-KIDX references from a ThingType whose source KDAT object "
            "is known only for strict segment mappings. Low KIDX targets identify KDAT object indices, "
            "but recursive expansion and renderer semantics are not proven. Do not flatten this graph "
            "into SPR references or production DAT records."
        ),
    }
    return summary, edge_rows, list(unresolved_by_key.values())


def self_test() -> None:
    fixture = [
        {"sequence": "1", "thingtype_category": "Item", "thingtype_id": "100",
         "segment_mapping_status": "unique_full_containment", "source_kdat_object_index": "1",
         "group_index": "0", "reference_index": "0", "namespace": "low_kdat_object", "kidx": "2",
         "a": "0", "b": "0", "low_kidx_resolved": "true", "target_kdat_object_index": "2"},
        {"sequence": "1", "thingtype_category": "Item", "thingtype_id": "100",
         "segment_mapping_status": "unique_full_containment", "source_kdat_object_index": "1",
         "group_index": "0", "reference_index": "1", "namespace": "high_spr_parent", "kidx": "200950",
         "a": "0", "b": "1", "low_kidx_resolved": "", "target_kdat_object_index": ""},
        {"sequence": "2", "thingtype_category": "Item", "thingtype_id": "101",
         "segment_mapping_status": "unique_full_containment", "source_kdat_object_index": "2",
         "group_index": "0", "reference_index": "0", "namespace": "low_kdat_object", "kidx": "1",
         "a": "1", "b": "0", "low_kidx_resolved": "true", "target_kdat_object_index": "1"},
        {"sequence": "3", "thingtype_category": "Item", "thingtype_id": "102",
         "segment_mapping_status": "outside_known_segments", "source_kdat_object_index": "",
         "group_index": "0", "reference_index": "0", "namespace": "low_kdat_object", "kidx": "99",
         "a": "0", "b": "0", "low_kidx_resolved": "false", "target_kdat_object_index": "99"},
        {"sequence": "4", "thingtype_category": "Item", "thingtype_id": "103",
         "segment_mapping_status": "partial_overlap", "source_kdat_object_index": "15;16",
         "group_index": "0", "reference_index": "0", "namespace": "low_kdat_object", "kidx": "2",
         "a": "0", "b": "0", "low_kidx_resolved": "true", "target_kdat_object_index": "2"},
    ]
    summary, edges, unresolved = analyze(fixture)
    if summary["low_kidx_reference_count"] != 3 or summary["high_spr_parent_reference_count"] != 1:
        raise ValueError("low/high KIDX graph self-test count mismatch")
    if summary["distinct_resolved_object_edges"] != 2 or summary["cyclic_component_count"] != 1:
        raise ValueError("low KIDX object graph cycle self-test failed")
    if len(edges) != 2 or len(unresolved) != 2:
        raise ValueError("low KIDX graph edge/unresolved export self-test failed")
    reasons = {row["unresolved_reason"] for row in unresolved}
    if reasons != {
        "target_object_unresolved;source_object_unmapped",
        "source_object_ambiguous",
    }:
        raise ValueError("low KIDX graph unresolved reason self-test failed")
    if summary["group_namespace_combinations"]["mixed"] != 1:
        raise ValueError("low/high mixed group self-test failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("PASS: low-KIDX reference graph self-test")
        return 0

    rows = read_references(args.input)
    summary, edges, unresolved = analyze(rows)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    if edges:
        with (args.output_dir / "low_kidx_object_edges.csv").open(
            "w", encoding="utf-8", newline=""
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=list(edges[0]))
            writer.writeheader()
            writer.writerows(edges)
    if unresolved:
        with (args.output_dir / "low_kidx_unresolved_references.csv").open(
            "w", encoding="utf-8", newline=""
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=list(unresolved[0]))
            writer.writeheader()
            writer.writerows(unresolved)
    print(json.dumps(summary, indent=2))
    print("Wrote {}".format(args.output_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
