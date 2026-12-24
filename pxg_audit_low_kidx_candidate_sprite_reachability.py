#!/usr/bin/env python3
"""Join sprite rows through strict parser roots plus recursive low-KIDX object edges."""
from __future__ import annotations
import argparse
import csv
import json
from collections import defaultdict, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_EDGES = ROOT / "Saidas/pxg_parser_group_kidx_graph_20261223/low_kidx_object_edges.csv"
DEFAULT_RECURSIVE_EDGES = ROOT / "Saidas/pxg_low_kidx_object_graph_20261223/object_edges.csv"
DEFAULT_SPRITES = ROOT / "Saidas/pxg_kdat_sprite_reference_manifest_20261222.csv"
DEFAULT_RANGES = ROOT / "Saidas/pxg_parser_capture_attempt2_kdat_object_item_ranges_20261223.csv"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_low_kidx_candidate_sprite_reachability_20261223"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def analyze(edges, sprites, ranges, recursive_edges=None):
    adjacency = defaultdict(set)
    for row in edges:
        adjacency[int(row["source_kdat_object_index"])].add(int(row["target_kdat_object_index"]))
    recursive_edges = recursive_edges or []
    for row in recursive_edges:
        source = row.get("source_object_index", row.get("source_kdat_object_index", ""))
        target = row.get("target_object_index", row.get("target_kdat_object_index", ""))
        if source != "" and target != "":
            adjacency[int(source)].add(int(target))
    sprites_by_object = defaultdict(list)
    for row in sprites:
        sprites_by_object[int(row["object_index"])].append(row)
    roots = {int(row["kdat_object_index"]): row for row in ranges}
    closure, candidates = [], []
    roots_direct = roots_transitive = direct_count = transitive_count = 0

    for root, root_row in sorted(roots.items()):
        depth = {root: 0}
        queue = deque([root])
        while queue:
            current = queue.popleft()
            for target in sorted(adjacency.get(current, ())):
                if target not in depth:
                    depth[target] = depth[current] + 1
                    queue.append(target)
        if sprites_by_object.get(root):
            roots_direct += 1
        if any(d > 0 and sprites_by_object.get(obj) for obj, d in depth.items()):
            roots_transitive += 1
        for obj, d in sorted(depth.items(), key=lambda item: (item[1], item[0])):
            refs = sprites_by_object.get(obj, [])
            closure.append({
                "root_kdat_object_index": root,
                "root_thingtype_ids": root_row.get("thingtype_ids", ""),
                "reachable_kdat_object_index": obj,
                "minimum_low_kidx_depth": d,
                "reachability_kind": "direct" if d == 0 else "via_low_kidx",
                "sprite_reference_count": len(refs),
            })
            for ref in refs:
                candidates.append({
                    "root_kdat_object_index": root,
                    "root_thingtype_ids": root_row.get("thingtype_ids", ""),
                    "reachable_kdat_object_index": obj,
                    "minimum_low_kidx_depth": d,
                    "reachability_kind": "direct" if d == 0 else "via_low_kidx",
                    **ref,
                })
                if d == 0:
                    direct_count += 1
                else:
                    transitive_count += 1

    summary = {
        "status": "PASS",
        "root_object_count": len(roots),
        "low_kidx_edge_count": len(edges),
        "recursive_object_edge_count": len(recursive_edges),
        "combined_unique_edge_count": sum(len(targets) for targets in adjacency.values()),
        "objects_with_direct_sprite_references": len(sprites_by_object),
        "roots_with_direct_sprite_references": roots_direct,
        "roots_with_transitive_sprite_references": roots_transitive,
        "direct_candidate_reference_rows": direct_count,
        "transitive_candidate_reference_rows": transitive_count,
        "total_candidate_reference_rows": len(candidates),
        "interpretation_limit": (
            "Transitive rows are candidate joins only. Parser-observed low-KIDX edges do not "
            "prove recursive renderer expansion, A/B semantics, or final DAT ordering. "
            "Never promote these rows directly into production SPR/DAT."
        ),
    }
    return summary, closure, candidates


def self_test():
    edges = [
        {"source_kdat_object_index": "1", "target_kdat_object_index": "2"},
        {"source_kdat_object_index": "2", "target_kdat_object_index": "3"},
        {"source_kdat_object_index": "3", "target_kdat_object_index": "1"},
    ]
    sprites = [
        {"object_index": "1", "sprite_kidx_u24": "200001"},
        {"object_index": "3", "sprite_kidx_u24": "200003"},
    ]
    ranges = [
        {"kdat_object_index": "1", "thingtype_ids": "100;101"},
        {"kdat_object_index": "2", "thingtype_ids": "102"},
        {"kdat_object_index": "4", "thingtype_ids": "103"},
    ]
    recursive_edges = [
        {"source_object_index": "3", "target_object_index": "5"},
        {"source_object_index": "5", "target_object_index": "6"},
    ]
    summary, closure, candidates = analyze(edges, sprites, ranges, recursive_edges)
    assert summary["root_object_count"] == 3
    assert summary["roots_with_direct_sprite_references"] == 1
    assert summary["roots_with_transitive_sprite_references"] == 2
    assert summary["total_candidate_reference_rows"] == 4
    assert {r["reachable_kdat_object_index"] for r in closure if r["root_kdat_object_index"] == 1} == {1, 2, 3, 5, 6}
    assert 5 in {r["reachable_kdat_object_index"] for r in closure if r["root_kdat_object_index"] == 1}
    assert 6 in {r["reachable_kdat_object_index"] for r in closure if r["root_kdat_object_index"] == 1}
    assert any(r["root_kdat_object_index"] == 1 and r["minimum_low_kidx_depth"] == 2 and r["sprite_kidx_u24"] == "200003" for r in candidates)
    assert not any(r["root_kdat_object_index"] == 4 for r in candidates)


def write_csv(path, rows):
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edges", type=Path, default=DEFAULT_EDGES)
    parser.add_argument("--recursive-edges", type=Path, default=DEFAULT_RECURSIVE_EDGES)
    parser.add_argument("--sprites", type=Path, default=DEFAULT_SPRITES)
    parser.add_argument("--ranges", type=Path, default=DEFAULT_RANGES)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("PASS: low-KIDX candidate sprite reachability self-test")
        return 0
    summary, closure, candidates = analyze(
        read_csv(args.edges),
        read_csv(args.sprites),
        read_csv(args.ranges),
        read_csv(args.recursive_edges),
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    write_csv(args.output_dir / "object_reachability.csv", closure)
    write_csv(args.output_dir / "candidate_sprite_references.csv", candidates)
    print(json.dumps(summary, indent=2))
    print("Wrote {}".format(args.output_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
