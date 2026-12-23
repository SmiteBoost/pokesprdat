#!/usr/bin/env python3
"""Analyze A/B values in accepted KDAT multi-reference frame groups.

Run from repository root:
    py pxg_analyze_kdat_sprite_ab.py

This measures per-KIDX and per-group variation plus the global value range
of A/B. It does not decide whether A/B are pivots, crop origins, draw offsets,
or another coordinate convention.
"""
from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "Saidas/pxg_kdat_frame_group_manifest_multi_20261222.csv"
KIDX_OUT = ROOT / "Saidas/pxg_kdat_sprite_ab_per_kidx_20261222.csv"
VAR_OUT = ROOT / "Saidas/pxg_kdat_sprite_ab_variations_20261222.csv"
OBJECT_OUT = ROOT / "Saidas/pxg_kdat_sprite_ab_object_summary_20261222.csv"
HIST_OUT = ROOT / "Saidas/pxg_kdat_sprite_ab_value_histogram_20261222.csv"
REPORT_OUT = ROOT / "Saidas/pxg_kdat_sprite_ab_semantics_20261222.md"


def write_csv(path: Path, fields: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    per_kidx: dict[int, dict[str, object]] = {}
    variation_rows: list[dict[str, object]] = []
    object_variations: dict[int, dict[str, object]] = defaultdict(
        lambda: {"varied_pairs": 0, "groups": set()}
    )
    a_hist: Counter[int] = Counter()
    b_hist: Counter[int] = Counter()
    group_count = 0
    entry_count = 0
    min_a = 65535
    min_b = 65535
    max_a = 0
    max_b = 0
    out_of_range_a = 0
    out_of_range_b = 0
    zero_zero = 0

    with INPUT.open("r", encoding="utf-8-sig", newline="") as handle:
        for group in csv.DictReader(handle):
            group_count += 1
            object_id = int(group["object_index"])
            marker = int(group["marker_offset"])
            dimensions = {
                "width": int(group["width"]),
                "height": int(group["height"]),
                "layers": int(group["layers"]),
                "pattern_x": int(group["pattern_x"]),
                "pattern_y": int(group["pattern_y"]),
                "pattern_z": int(group["pattern_z"]),
                "animation_phases": int(group["animation_phases"]),
            }
            group_kidx: dict[int, Counter[tuple[int, int]]] = defaultdict(Counter)

            for item in group["sprite_entries"].split(";"):
                sprite_kidx, coords = item.split(":", 1)
                a_text, b_text = coords.split(",", 1)
                kidx = int(sprite_kidx)
                a_value, b_value = int(a_text), int(b_text)
                pair = (a_value, b_value)
                entry_count += 1
                a_hist[a_value] += 1
                b_hist[b_value] += 1
                min_a = min(min_a, a_value)
                min_b = min(min_b, b_value)
                max_a = max(max_a, a_value)
                max_b = max(max_b, b_value)
                out_of_range_a += a_value > 31
                out_of_range_b += b_value > 31
                zero_zero += a_value == 0 and b_value == 0

                if kidx not in per_kidx:
                    per_kidx[kidx] = {
                        "occurrences": 0,
                        "pairs": Counter(),
                        "objects": set(),
                        "example_object": object_id,
                        "example_marker_offset": marker,
                    }
                item_stats = per_kidx[kidx]
                item_stats["occurrences"] += 1
                item_stats["pairs"][pair] += 1
                item_stats["objects"].add(object_id)
                group_kidx[kidx][pair] += 1

            for kidx, pair_counts in group_kidx.items():
                if len(pair_counts) <= 1:
                    continue

                distribution = " | ".join(
                    f"{a},{b} x{count}"
                    for (a, b), count in sorted(pair_counts.items())
                )
                variation_rows.append({
                    "object_index": object_id,
                    "kdat_record_index": int(group["kdat_record_index"]),
                    "marker_offset": marker,
                    **dimensions,
                    "kidx_index": kidx,
                    "occurrences_in_group": sum(pair_counts.values()),
                    "distinct_ab_pairs": len(pair_counts),
                    "ab_distribution": distribution,
                })
                object_stats = object_variations[object_id]
                object_stats["varied_pairs"] += 1
                object_stats["groups"].add(marker)

    kidx_rows = []
    for kidx, stats in per_kidx.items():
        pairs: Counter[tuple[int, int]] = stats["pairs"]
        kidx_rows.append({
            "kidx_index": kidx,
            "occurrences": stats["occurrences"],
            "distinct_ab_pairs": len(pairs),
            "distinct_objects": len(stats["objects"]),
            "ab_distribution": " | ".join(
                f"{a},{b} x{count}" for (a, b), count in sorted(pairs.items())
            ),
            "example_object": stats["example_object"],
            "example_marker_offset": stats["example_marker_offset"],
        })
    kidx_rows.sort(key=lambda row: int(row["kidx_index"]))

    object_rows = [{
        "object_index": object_id,
        "group_kidx_pairs_with_variation": stats["varied_pairs"],
        "groups_with_variation": len(stats["groups"]),
    } for object_id, stats in object_variations.items()]
    object_rows.sort(
        key=lambda row: int(row["group_kidx_pairs_with_variation"]),
        reverse=True,
    )

    histogram_rows = [
        {"axis": axis, "value": value, "occurrences": counter[value]}
        for axis, counter in (("A", a_hist), ("B", b_hist))
        for value in range(32)
    ]

    kidx_fields = [
        "kidx_index", "occurrences", "distinct_ab_pairs", "distinct_objects",
        "ab_distribution", "example_object", "example_marker_offset",
    ]
    variation_fields = [
        "object_index", "kdat_record_index", "marker_offset", "width", "height",
        "layers", "pattern_x", "pattern_y", "pattern_z", "animation_phases",
        "kidx_index", "occurrences_in_group", "distinct_ab_pairs",
        "ab_distribution",
    ]
    object_fields = [
        "object_index", "group_kidx_pairs_with_variation", "groups_with_variation"
    ]
    histogram_fields = ["axis", "value", "occurrences"]

    write_csv(KIDX_OUT, kidx_fields, kidx_rows)
    write_csv(VAR_OUT, variation_fields, variation_rows)
    write_csv(OBJECT_OUT, object_fields, object_rows)
    write_csv(HIST_OUT, histogram_fields, histogram_rows)

    varied_kidx = sum(int(row["distinct_ab_pairs"]) > 1 for row in kidx_rows)
    varied_phase = sum(int(row["animation_phases"]) > 1 for row in variation_rows)
    animation_only = sum(
        int(row["animation_phases"]) > 1
        and all(int(row[field]) == 1 for field in (
            "width", "height", "layers", "pattern_x", "pattern_y", "pattern_z"
        ))
        for row in variation_rows
    )
    pattern_phase1 = sum(
        int(row["animation_phases"]) == 1
        and any(int(row[field]) > 1 for field in (
            "layers", "pattern_x", "pattern_y", "pattern_z"
        ))
        for row in variation_rows
    )
    unique_group_keys = {
        (int(row["object_index"]), int(row["marker_offset"]))
        for row in variation_rows
    }
    reused_across_objects = sum(int(row["distinct_objects"]) > 1 for row in kidx_rows)

    report = f"""# KDAT A/B field: global consistency and phase/pattern variation

Multi-reference groups: {group_count}
Reference entries: {entry_count}
Distinct KIDX values: {len(kidx_rows)}
KIDX values with one A/B pair: {len(kidx_rows) - varied_kidx}
KIDX values with multiple A/B pairs: {varied_kidx}
KIDX values reused across objects: {reused_across_objects}
Group/KIDX pairs with varying A/B: {len(variation_rows)}
Distinct groups with varying A/B: {len(unique_group_keys)}
Variations in groups with animation_phases > 1: {varied_phase}
Animation-only cardinality variations: {animation_only}
Pattern/layer variations with animation_phases = 1: {pattern_phase1}

Global A/B value range:
- A: min={min_a}, max={max_a}, distinct={len(a_hist)}, values >31={out_of_range_a}
- B: min={min_b}, max={max_b}, distinct={len(b_hist)}, values >31={out_of_range_b}
- A=B=0 entries: {zero_zero}

A/B is not a fixed property of KIDX alone. It can vary for the same KIDX
inside a single multi-reference group. Examples include object 28 with
animation_phases=4 and all other cardinality fields equal to 1:
- marker 1323, KIDX 171502: 8,6 | 9,6 | 10,6 | 9,6
- marker 2114, KIDX 171527: 8,6 | 8,7 | 8,8 | 8,7
- marker 1368, KIDX 171503: 1,0 | 2,0 | 3,0 | 0,0

This supports per-reference placement/offset data associated with animation
phases or pattern positions. The 0..31 range is consistent with positions
inside a 32x32 cell, but does not prove the coordinate convention. It does
not distinguish draw origin, pivot, crop origin, or another anchor convention.
"""
    REPORT_OUT.write_text(report, encoding="utf-8")

    print(f"Multi-reference groups: {group_count}")
    print(f"Reference entries: {entry_count}")
    print(f"Distinct KIDX: {len(kidx_rows)}")
    print(f"KIDX with multiple A/B pairs: {varied_kidx}")
    print(f"Group/KIDX variations: {len(variation_rows)}")
    print(f"Distinct groups with variations: {len(unique_group_keys)}")
    print(f"Animation phase variations: {varied_phase}")
    print(f"Animation-only variations: {animation_only}")
    print(f"Pattern/layer variations with phase 1: {pattern_phase1}")
    print(f"A range: {min_a}..{max_a}; distinct={len(a_hist)}; >31={out_of_range_a}")
    print(f"B range: {min_b}..{max_b}; distinct={len(b_hist)}; >31={out_of_range_b}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
