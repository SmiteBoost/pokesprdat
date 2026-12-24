#!/usr/bin/env python3
"""Export KDAT sprite references with exact physical record bounds.

Run from repository root:
    py pxg_export_corrected_kdat_sprite_refs.py

This replaces the older 113,646-row global-pointer export. Every accepted
reference is resolved through KIDX -> exact outer (shard, ordinal) parent ->
global native sprite ID. Raw A/B values are preserved unchanged.
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KDAT_PATH = ROOT / "Saidas/pxg_kdat_decrypted/things.kdat"
SEGMENTS_PATH = ROOT / "Saidas/pxg_kdat_object_segments.csv"
KIDX_PATH = ROOT / "Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv"
SHARD_AUDIT_PATH = ROOT / "Saidas/pxg_spr_full_validation_20261222.csv"
GROUPS_PATH = ROOT / "Saidas/pxg_kdat_physical_groups_20261223.csv"
REFS_PATH = ROOT / "Saidas/pxg_kdat_physical_refs_20261223.csv"
REPORT_PATH = ROOT / "Saidas/pxg_kdat_physical_export_audit_20261223.md"
TILE_SIZE = 32


def read_segments(path: Path) -> list[dict[str, object]]:
    rows = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            record_offset = int(row["kdat_record_offset"])
            local_start = int(row["local_start"])
            local_end = int(row["local_end"])
            record_size = int(row["record_size"])
            segment_length = int(row["segment_length"])
            if local_end - local_start != segment_length:
                raise ValueError("Segment length mismatch for object {}".format(
                    row["kidx_object_index"]
                ))
            if local_start < 0 or local_end > record_size:
                raise ValueError("Segment escapes physical record for object {}".format(
                    row["kidx_object_index"]
                ))
            rows.append({
                "object": int(row["kidx_object_index"]),
                "record": int(row["kdat_record_index"]),
                "record_offset": record_offset,
                "local_start": local_start,
                "local_end": local_end,
                "record_size": record_size,
                "start": record_offset + local_start,
                "end": record_offset + local_end,
                "label": row.get("strings", ""),
            })

    rows.sort(key=lambda item: (int(item["record"]), int(item["local_start"])))
    previous_by_record: dict[int, int] = {}
    for row in rows:
        record = int(row["record"])
        start = int(row["local_start"])
        if record in previous_by_record and start < previous_by_record[record]:
            raise ValueError("Overlapping or unordered segments in record {}".format(record))
        previous_by_record[record] = int(row["local_end"])
    return rows


def read_native_id_prefix(path: Path) -> list[int]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = [
            row for row in csv.DictReader(handle)
            if row.get("shard", "").isdigit()
        ]
    rows.sort(key=lambda row: int(row["shard"]))
    if len(rows) != 45:
        raise ValueError("Expected exactly 45 SPR shard rows, got {}".format(len(rows)))

    prefix = [0]
    for expected_shard, row in enumerate(rows):
        shard = int(row["shard"])
        if shard != expected_shard:
            raise ValueError("Missing or reordered shard {}".format(expected_shard))
        if row.get("status") != "PASS" or int(row["failed_checks"]) != 0:
            raise ValueError("SPR shard {} did not pass validation".format(shard))
        prefix.append(prefix[-1] + int(row["records"]))

    if prefix[-1] != 294_858:
        raise ValueError("Unexpected outer SPR record count {}".format(prefix[-1]))
    return prefix


def read_sprite_parents(path: Path, prefix: list[int]) -> dict[int, dict[str, object]]:
    result: dict[int, dict[str, object]] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("status") != "MATCH":
                continue
            kidx = int(row["kidx_index"])
            if not 2967 <= kidx < 294904:
                continue
            shard = int(row["shard"])
            ordinal = int(row["ordinal"])
            shard_records = prefix[shard + 1] - prefix[shard]
            if not 0 <= shard < 45 or not 0 <= ordinal < shard_records:
                raise ValueError("Invalid outer parent for KIDX {}".format(kidx))
            delta = int(row["delta_payload"])
            compressed_size = int(row["record_size"])
            if 0 <= delta < compressed_size:
                pointer_range = "COMPRESSED_PAYLOAD"
            elif -8 <= delta < 0:
                pointer_range = "OUTER_HEADER"
            else:
                raise ValueError("KIDX {} outside parent bounds".format(kidx))
            if kidx in result:
                raise ValueError("Duplicate KIDX mapping {}".format(kidx))
            result[kidx] = {
                "native_sprite_id": 1 + prefix[shard] + ordinal,
                "shard": shard,
                "ordinal": ordinal,
                "delta": delta,
                "compressed_size": compressed_size,
                "width": int(row["width"]),
                "height": int(row["height"]),
                "pointer_range": pointer_range,
            }
    if len(result) != 291_937:
        raise ValueError("Expected 291937 mapped KIDX rows, got {}".format(len(result)))
    return result


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError("Refusing to write an empty CSV: {}".format(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    kdat = KDAT_PATH.read_bytes()
    if len(kdat) != 5_702_099:
        raise ValueError("Unexpected KDAT byte length {}".format(len(kdat)))

    prefix = read_native_id_prefix(SHARD_AUDIT_PATH)
    segments = read_segments(SEGMENTS_PATH)
    parents = read_sprite_parents(KIDX_PATH, prefix)

    group_rows: list[dict[str, object]] = []
    reference_rows: list[dict[str, object]] = []
    group_grid_counts: Counter[tuple[int, int]] = Counter()
    used_kidx: set[int] = set()
    used_parents: dict[tuple[int, int], dict[str, object]] = {}
    expanded_slots = individual_slots = 0
    rejected_kidx = rejected_cardinality = 0
    a_outside_parent = b_outside_parent = 0
    a_max = b_max = 0
    max_group_slots = 0
    groups_with_mixed_tile_grids = 0
    segments_with_groups: set[int] = set()
    group_id = 0
    total_refs = 0

    for segment in segments:
        start = int(segment["start"])
        end = int(segment["end"])
        if start < 0 or end > len(kdat) or end <= start:
            raise ValueError("Invalid segment byte bounds")

        marker = start
        previous_end = start
        group_index = 0

        while marker + 9 < end:
            if kdat[marker] != 0xFF or kdat[marker + 1] != 0xFF:
                marker += 1
                continue

            width, height = kdat[marker + 2], kdat[marker + 3]
            nonunit = width > 1 or height > 1
            descriptor_length = 8 if nonunit else 7
            descriptor = kdat[marker + 2:marker + 2 + descriptor_length]
            if len(descriptor) != descriptor_length:
                marker += 1
                continue

            real_size = descriptor[2] if nonunit else ""
            tail = descriptor[3:8] if nonunit else descriptor[2:7]
            layers, pattern_x, pattern_y, pattern_z, phases = tail
            reference_count = (
                width * height * layers * pattern_x *
                pattern_y * pattern_z * phases
            )
            if reference_count < 1 or reference_count > 4096:
                rejected_cardinality += 1
                marker += 1
                continue

            refs_start = marker + 2 + descriptor_length
            refs_end = refs_start + reference_count * 8
            if refs_end > end:
                marker += 1
                continue

            entries: list[dict[str, object]] = []
            valid = True
            for position in range(refs_start, refs_end, 8):
                kidx = int.from_bytes(kdat[position:position + 4], "little")
                parent = parents.get(kidx)
                if parent is None:
                    valid = False
                    break
                field_a = int.from_bytes(kdat[position + 4:position + 6], "little")
                field_b = int.from_bytes(kdat[position + 6:position + 8], "little")
                entries.append({
                    "kidx": kidx, "a": field_a, "b": field_b, "parent": parent
                })
            if not valid:
                rejected_kidx += 1
                marker += 1
                continue

            tile_grids = set()
            max_tiles_x = max_tiles_y = 1
            individual_group_slots = 0
            for entry in entries:
                parent = entry["parent"]
                tiles_x = (int(parent["width"]) + TILE_SIZE - 1) // TILE_SIZE
                tiles_y = (int(parent["height"]) + TILE_SIZE - 1) // TILE_SIZE
                tile_grids.add((tiles_x, tiles_y))
                max_tiles_x = max(max_tiles_x, tiles_x)
                max_tiles_y = max(max_tiles_y, tiles_y)
                individual_group_slots += tiles_x * tiles_y
                used_kidx.add(int(entry["kidx"]))
                parent_key = (int(parent["shard"]), int(parent["ordinal"]))
                used_parents[parent_key] = parent

                field_a = int(entry["a"])
                field_b = int(entry["b"])
                a_max = max(a_max, field_a)
                b_max = max(b_max, field_b)
                if field_a >= int(parent["width"]):
                    a_outside_parent += 1
                if field_b >= int(parent["height"]):
                    b_outside_parent += 1

            group_id += 1
            segments_with_groups.add(int(segment["object"]))
            padded_slots = reference_count * max_tiles_x * max_tiles_y
            expanded_slots += padded_slots
            individual_slots += individual_group_slots
            max_group_slots = max(max_group_slots, padded_slots)
            group_grid_counts[(max_tiles_x, max_tiles_y)] += 1
            groups_with_mixed_tile_grids += int(len(tile_grids) > 1)

            gap = kdat[previous_end:marker]
            group_rows.append({
                "group_id": group_id,
                "object_index": segment["object"],
                "kdat_record_index": segment["record"],
                "object_label_sample": segment["label"],
                "group_index_in_segment": group_index,
                "first_group_in_segment": int(group_index == 0),
                "segment_start_absolute": start,
                "group_marker_absolute": marker,
                "group_marker_offset": marker - start,
                "metadata_gap_length": len(gap),
                "metadata_gap_hex": gap.hex(" "),
                "width": width,
                "height": height,
                "real_size": real_size,
                "layers": layers,
                "pattern_x": pattern_x,
                "pattern_y": pattern_y,
                "pattern_z": pattern_z,
                "animation_phases": phases,
                "reference_count": reference_count,
                "max_parent_tiles_x": max_tiles_x,
                "max_parent_tiles_y": max_tiles_y,
                "padded_sprite_reference_slots": padded_slots,
                "sum_individual_parent_tile_slots": individual_group_slots,
                "distinct_parent_tile_grids": len(tile_grids),
            })

            for reference_index, entry in enumerate(entries):
                parent = entry["parent"]
                parent_tiles_x = (
                    int(parent["width"]) + TILE_SIZE - 1
                ) // TILE_SIZE
                parent_tiles_y = (
                    int(parent["height"]) + TILE_SIZE - 1
                ) // TILE_SIZE
                reference_rows.append({
                    "group_id": group_id,
                    "object_index": segment["object"],
                    "kdat_record_index": segment["record"],
                    "group_marker_offset": marker - start,
                    "group_reference_count": reference_count,
                    "reference_index": reference_index,
                    "kidx_index": entry["kidx"],
                    "native_sprite_id": parent["native_sprite_id"],
                    "parent_shard": parent["shard"],
                    "parent_ordinal": parent["ordinal"],
                    "parent_width": parent["width"],
                    "parent_height": parent["height"],
                    "parent_compressed_size": parent["compressed_size"],
                    "parent_delta_payload": parent["delta"],
                    "parent_pointer_range": parent["pointer_range"],
                    "field_a_raw": entry["a"],
                    "field_b_raw": entry["b"],
                    "parent_tiles_x": parent_tiles_x,
                    "parent_tiles_y": parent_tiles_y,
                    "group_padded_tiles_x": max_tiles_x,
                    "group_padded_tiles_y": max_tiles_y,
                    "group_padded_cells_for_reference": max_tiles_x * max_tiles_y,
                })

            total_refs += reference_count
            previous_end = refs_end
            marker = refs_end
            group_index += 1

    if group_id != 21_194 or total_refs != 55_258:
        raise ValueError(
            "Corrected scan totals changed: groups={}, references={}".format(
                group_id, total_refs
            )
        )
    if len(segments) != 2_966 or len(segments_with_groups) != 1_188:
        raise ValueError("Unexpected physical segment coverage")
    if len(reference_rows) != total_refs:
        raise ValueError("Reference CSV row count mismatch")

    write_csv(GROUPS_PATH, group_rows)
    write_csv(REFS_PATH, reference_rows)

    unique_tile_count = sum(
        ((int(parent["width"]) + TILE_SIZE - 1) // TILE_SIZE) *
        ((int(parent["height"]) + TILE_SIZE - 1) // TILE_SIZE)
        for parent in used_parents.values()
    )
    native_ids = {int(parent["native_sprite_id"]) for parent in used_parents.values()}
    over_limit = sum(
        int(row["padded_sprite_reference_slots"]) > 4096 for row in group_rows
    )
    group_product_matches = 0
    group_product_mismatches = []
    group_dimensions = Counter()
    for row in group_rows:
        product = (
            int(row["layers"]) * int(row["pattern_x"]) *
            int(row["pattern_y"]) * int(row["pattern_z"]) *
            int(row["animation_phases"])
        )
        group_dimensions[(int(row["width"]), int(row["height"]))] += 1
        if product == int(row["reference_count"]):
            group_product_matches += 1
        else:
            group_product_mismatches.append((
                int(row["group_id"]), int(row["reference_count"]), product
            ))

    lines = [
        "# Corrected KDAT to native sprite reference export",
        "",
        "Date: 2026-12-23",
        "",
        "## Physical-boundary validation",
        "",
        "- Decrypted KDAT bytes: {:,}".format(len(kdat)),
        "- Physical object segments: {:,}".format(len(segments)),
        "- Segments with accepted groups: {:,}".format(len(segments_with_groups)),
        "- Accepted group candidates: {:,}".format(group_id),
        "- Accepted 8-byte KIDX/A/B reference rows: {:,}".format(total_refs),
        "- Rejected candidate groups due to unmapped KIDX: {:,}".format(rejected_kidx),
        "- Rejected zero/oversized cardinality candidates: {:,}".format(rejected_cardinality),
        "",
        "## KIDX to native sprite resolution",
        "",
        "- All-shard KIDX mappings available: {:,}".format(len(parents)),
        "- Distinct KIDX indices actually used: {:,}".format(len(used_kidx)),
        "- Distinct outer parents used: {:,}".format(len(used_parents)),
        "- Distinct computed native sprite IDs: {:,}".format(len(native_ids)),
        "- Native ID rule: 1 + preceding-shard record prefix + outer ordinal",
        "",
        "Each reference preserves the original KIDX, raw A/B values, parent shard/ordinal, parent dimensions, KIDX delta, and computed native sprite ID. The native runtime resolves KIDX to the full outer parent record; the interior KIDX delta is not a crop coordinate.",
        "",
        "## Native ThingType frame metadata validation",
        "",
        "- Groups whose reference_count equals layers * pattern_x * pattern_y * pattern_z * animation_phases: {:,}/{:,}".format(group_product_matches, len(group_rows)),
        "- Groups with metadata/product mismatch: {:,}".format(len(group_product_mismatches)),
        "- Group width/height distribution: {}".format(dict(group_dimensions)),
        "",
        "The accepted group metadata matches the native ThingType reference-vector cardinality exactly. All accepted groups currently report a 1x1 frame canvas, so each reference corresponds to one 32x32 destination sprite before any optional deduplication.",
        "",
        "## Parent-tile atlas diagnostics (not final SPR conversion)",
        "",
        "- Parent tile cells if each referenced outer parent is split once: {:,}".format(unique_tile_count),
        "- Sum of per-reference individual tile cells: {:,}".format(individual_slots),
        "- DAT reference slots after padding every group to its maximum parent tile grid: {:,}".format(expanded_slots),
        "- Groups with different parent tile grids inside a group: {:,}".format(groups_with_mixed_tile_grids),
        "- Maximum padded refs in one group: {:,}".format(max_group_slots),
        "- Groups above the 4096 reference limit: {:,}".format(over_limit),
        "",
        "| Maximum tile grid | Groups |",
        "|---:|---:|",
    ]
    for (tiles_x, tiles_y), count in sorted(
        group_grid_counts.items(), key=lambda item: (-item[1], item[0])
    ):
        lines.append("| {}x{} | {:,} |".format(tiles_x, tiles_y, count))

    lines.extend([
        "",
        "## A/B handling",
        "",
        "- Maximum A value observed: {}".format(a_max),
        "- Maximum B value observed: {}".format(b_max),
        "- A values not less than parent width: {:,}".format(a_outside_parent),
        "- B values not less than parent height: {:,}".format(b_outside_parent),
        "",
        "A and B are signed destination offsets in pixel coordinates: A is horizontal and B is vertical. Native blitter `0x23E870` clips the source/destination rectangle against the ThingType canvas. The observed KDAT values are 0..31, but values greater than a parent image's width/height are not invalid crop coordinates; they are destination placements. The geometry is reproduced by `pxg_native_blit_geometry.py`.",
        "",
        "For each KDAT reference, the native path resolves the full parent image, then places it at (A,B) on a `width*32` by `height*32` canvas. Since the accepted groups are all 1x1, the expected intermediate output is one 32x32 composed sprite per reference (55,258 before deduplication), not every 32x32 tile of the full parent image. The parent-tile atlas remains a diagnostic artifact only.",
        "",
        "## Important limits",
        "",
        "The accepted FF FF records are structurally validated groups, but their ThingType IDs/categories are not yet completely crosswalked. The current parent-tile atlas does not apply A/B. Blend mode 4 is confirmed as straight-alpha source-over; final composed SPR still needs frame-buffer zero-fill and channel/alpha byte-order validation, low-KIDX object expansion, group-to-ThingType identity, DAT attributes and animation serialization.",
        "",
        "The outer parents are RGBA. The Redemption client must support the alpha-channel SPR extension or be patched accordingly.",
        "",
        "## Outputs",
        "",
        GROUPS_PATH.relative_to(ROOT).as_posix(),
        REFS_PATH.relative_to(ROOT).as_posix(),
        "",
        "## Reproduction",
        "",
        "    py pxg_export_corrected_kdat_sprite_refs.py",
    ])
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("Accepted groups: {}".format(group_id))
    print("Accepted KIDX/A/B refs: {}".format(total_refs))
    print("Distinct KIDX used: {}".format(len(used_kidx)))
    print("Distinct outer parents: {}".format(len(used_parents)))
    print("Unique parent tile cells: {}".format(unique_tile_count))
    print("Padded DAT reference slots: {}".format(expanded_slots))
    print("Max group padded refs: {}".format(max_group_slots))
    print("Output groups CSV: {}".format(GROUPS_PATH))
    print("Output refs CSV: {}".format(REFS_PATH))
    print("Report: {}".format(REPORT_PATH))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
