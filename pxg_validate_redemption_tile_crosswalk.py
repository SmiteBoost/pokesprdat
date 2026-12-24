#!/usr/bin/env python3
"""Validate the two crosswalk CSVs emitted by the partial Redemption SPR builder.

Run after pxg_build_redemption_partial_spr.py:
    py pxg_validate_redemption_tile_crosswalk.py \
        --parent-map Saidas/redemption_1098_partial/native_parent_to_redemption_tiles.csv \
        --reference-map Saidas/redemption_1098_partial/kdat_reference_to_redemption_tiles.csv \
        --json Saidas/redemption_1098_partial/tile_crosswalk_validation.json

This verifies IDs, parent tile cardinalities, tile coordinates, and every
KDAT-reference-to-parent-tile list. It does not resolve KIDX byte deltas into
subimages and does not prove that the provisional source anchor is correct.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

EXPECTED_PARENT_TILES = 68906
EXPECTED_UNIQUE_PARENTS = 29613
EXPECTED_REFERENCE_ROWS = 55258
UNRESOLVED_SCOPE = "PARENT_TILES_ONLY_FRAME_COMPOSITION_PENDING"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def as_int(row: dict[str, str], key: str, context: str) -> int:
    try:
        return int(row[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("{}: invalid integer field {}".format(context, key)) from exc


def validate(parent_path: Path, reference_path: Path) -> dict[str, Any]:
    parents = read_csv(parent_path)
    references = read_csv(reference_path)
    errors: list[dict[str, Any]] = []

    expected_ids = list(range(1, len(parents) + 1))
    actual_ids = [as_int(row, "new_sprite_id", "parent row") for row in parents]
    if actual_ids != expected_ids:
        errors.append({"check": "contiguous_new_sprite_ids", "expected_rows": len(parents)})

    by_parent: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in parents:
        key = (row["parent_shard"], row["parent_ordinal"])
        by_parent[key].append(row)

    parent_tile_ids: dict[tuple[str, str], list[int]] = {}
    parent_dimensions: dict[tuple[str, str], tuple[int, int, int, int, int]] = {}
    total_parent_extra = 0
    for key, rows in by_parent.items():
        context = "parent {}:{}".format(*key)
        first = rows[0]
        width = as_int(first, "parent_width", context)
        height = as_int(first, "parent_height", context)
        grid_x = (width + 31) // 32
        grid_y = (height + 31) // 32
        expected = grid_x * grid_y
        if len(rows) != expected:
            errors.append({
                "check": "parent_tile_cardinality",
                "parent": list(key),
                "rows": len(rows),
                "expected": expected,
            })

        seen_coordinates: set[tuple[int, int]] = set()
        ordered = sorted(
            rows,
            key=lambda row: (
                as_int(row, "tile_h_from_bottom_right", context),
                as_int(row, "tile_w_from_bottom_right", context),
            ),
        )
        ids = []
        for row in ordered:
            tile_w = as_int(row, "tile_w_from_bottom_right", context)
            tile_h = as_int(row, "tile_h_from_bottom_right", context)
            source_x = as_int(row, "source_grid_x_from_left", context)
            source_y = as_int(row, "source_grid_y_from_top", context)
            if not (0 <= tile_w < grid_x and 0 <= tile_h < grid_y):
                errors.append({"check": "tile_coordinate_bounds", "parent": list(key)})
            if (tile_w, tile_h) in seen_coordinates:
                errors.append({"check": "duplicate_tile_coordinate", "parent": list(key)})
            seen_coordinates.add((tile_w, tile_h))
            if source_x != grid_x - 1 - tile_w or source_y != grid_y - 1 - tile_h:
                errors.append({"check": "source_grid_coordinate", "parent": list(key)})
            if as_int(row, "tile_grid_width", context) != grid_x:
                errors.append({"check": "tile_grid_width", "parent": list(key)})
            if as_int(row, "tile_grid_height", context) != grid_y:
                errors.append({"check": "tile_grid_height", "parent": list(key)})
            if row.get("source_anchor") != "bottom-right-provisional":
                errors.append({"check": "source_anchor_label", "parent": list(key)})
            ids.append(as_int(row, "new_sprite_id", context))

        if len(seen_coordinates) != expected:
            errors.append({"check": "tile_coordinate_coverage", "parent": list(key)})
        parent_tile_ids[key] = ids
        parent_dimensions[key] = (
            width, height, grid_x, grid_y, ids[0] if ids else 0
        )
        total_parent_extra += max(0, len(rows) - 1)

    reference_sequence_mismatches = 0
    reference_parent_missing = 0
    reference_tile_count_mismatches = 0
    reference_first_id_mismatches = 0
    reference_dimension_mismatches = 0
    unresolved_scope_rows = 0

    for index, row in enumerate(references):
        key = (row["parent_shard"], row["parent_ordinal"])
        context = "reference row {}".format(index + 1)
        ids = parent_tile_ids.get(key)
        dims = parent_dimensions.get(key)
        if ids is None or dims is None:
            reference_parent_missing += 1
            continue

        width, height, grid_x, grid_y, first_id = dims
        actual_count = as_int(row, "output_tile_count", context)
        first_ref_id = as_int(row, "output_parent_first_sprite_id", context)
        ref_grid_x = as_int(row, "output_parent_tiles_x", context)
        ref_grid_y = as_int(row, "output_parent_tiles_y", context)
        listed_ids = [
            int(value)
            for value in row.get("output_tile_ids_bottom_right_order", "").split(";")
            if value
        ]

        if row.get("output_mapping_scope") == UNRESOLVED_SCOPE:
            unresolved_scope_rows += 1
        if actual_count != len(ids) or listed_ids != ids:
            reference_sequence_mismatches += 1
        if actual_count != len(ids):
            reference_tile_count_mismatches += 1
        if first_ref_id != first_id:
            reference_first_id_mismatches += 1
        if (ref_grid_x, ref_grid_y) != (grid_x, grid_y):
            reference_dimension_mismatches += 1

        if as_int(row, "parent_width", context) != width:
            reference_dimension_mismatches += 1
        if as_int(row, "parent_height", context) != height:
            reference_dimension_mismatches += 1

    if len(parents) != EXPECTED_PARENT_TILES:
        errors.append({
            "check": "expected_parent_tile_rows",
            "actual": len(parents),
            "expected": EXPECTED_PARENT_TILES,
        })
    if len(by_parent) != EXPECTED_UNIQUE_PARENTS:
        errors.append({
            "check": "expected_unique_parents",
            "actual": len(by_parent),
            "expected": EXPECTED_UNIQUE_PARENTS,
        })
    if len(references) != EXPECTED_REFERENCE_ROWS:
        errors.append({
            "check": "expected_reference_rows",
            "actual": len(references),
            "expected": EXPECTED_REFERENCE_ROWS,
        })
    if reference_parent_missing:
        errors.append({"check": "reference_parent_missing", "count": reference_parent_missing})
    if reference_sequence_mismatches:
        errors.append({
            "check": "reference_tile_sequence",
            "count": reference_sequence_mismatches,
        })
    if reference_first_id_mismatches:
        errors.append({
            "check": "reference_first_tile_id",
            "count": reference_first_id_mismatches,
        })
    if reference_dimension_mismatches:
        errors.append({
            "check": "reference_dimensions",
            "count": reference_dimension_mismatches,
        })
    if unresolved_scope_rows != len(references):
        errors.append({
            "check": "unresolved_scope_label",
            "count": unresolved_scope_rows,
            "expected": len(references),
        })

    tile_counts = [len(rows) for rows in by_parent.values()]
    return {
        "status": "PASS" if not errors else "FAIL",
        "parent_tile_rows": len(parents),
        "unique_native_parents": len(by_parent),
        "kdat_reference_rows": len(references),
        "max_tiles_per_parent": max(tile_counts, default=0),
        "multi_tile_parents": sum(count > 1 for count in tile_counts),
        "parent_tile_cardinality_errors": sum(
            row.get("check") == "parent_tile_cardinality" for row in errors
        ),
        "reference_parent_missing": reference_parent_missing,
        "reference_tile_sequence_mismatches": reference_sequence_mismatches,
        "reference_tile_count_mismatches": reference_tile_count_mismatches,
        "reference_first_id_mismatches": reference_first_id_mismatches,
        "reference_dimension_mismatches": reference_dimension_mismatches,
        "unresolved_scope_rows": unresolved_scope_rows,
        "scope_note": (
            "All KDAT reference rows resolve to their full outer SPR parent using the native "
            "(stream_index, outer_record_header_offset) mapping. This crosswalk maps parent "
            "tiles only; it is not the final ThingType frame/tile map."
        ),
        "anchor_note": (
            "Bottom-right source alignment is preserved as provisional. Native A/B values are "
            "signed destination offsets, but this parent-only atlas does not compose ThingType "
            "frames; this validator checks crosswalk consistency, not native visual correctness."
        ),
        "error_count": len(errors),
        "errors": errors[:100],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent-map", type=Path, required=True)
    parser.add_argument("--reference-map", type=Path, required=True)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()

    try:
        result = validate(args.parent_map, args.reference_map)
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, indent=2))
        return 1

    output = json.dumps(result, indent=2)
    print(output)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(output + "\n", encoding="utf-8")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
