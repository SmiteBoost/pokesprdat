#!/usr/bin/env python3
"""Build one native-geometry 32x32 SPR frame per accepted KDAT reference.

This is a diagnostic partial frame bank. It uses the confirmed native A/B
blit geometry and transparent frame-buffer initialization. It does not claim
that KDAT group IDs are final ThingType IDs or that low-KIDX objects are solved.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterator

import pxg_build_redemption_partial_spr as partial
from pxg_native_blit_geometry import calculate_native_blit_rect

ROOT = Path(__file__).resolve().parent
REFS_DEFAULT = ROOT / "Saidas/pxg_kdat_physical_refs_20261223.csv"
GROUPS_DEFAULT = ROOT / "Saidas/pxg_kdat_physical_groups_20261223.csv"
SHARD_AUDIT_DEFAULT = ROOT / "Saidas/pxg_spr_full_validation_20261222.csv"
SOURCE_DIR_DEFAULT = ROOT / "Saidas/pxg_sprite_decrypted"
OUTPUT_DIR_DEFAULT = ROOT / "Saidas/redemption_1098_native_frames"

TILE_SIZE = 32
TILE_PIXELS = TILE_SIZE * TILE_SIZE
RGBA_BYTES = TILE_PIXELS * 4
SPR_SIGNATURE = 0x57BBD603
EXPECTED_GROUPS = 21_194


def signed_u16(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFFFF:
        raise ValueError("A/B source values must be U16")
    return value - 0x10000 if value & 0x8000 else value


def decode_reference_index(index: int, group: dict[str, int]) -> dict[str, int]:
    """Invert the native phase-fastest reference-vector index for 1x1 groups."""
    if not isinstance(index, int) or index < 0:
        raise ValueError("reference index must be a non-negative integer")

    phases = group["animation_phases"]
    layers = group["layers"]
    pattern_x = group["pattern_x"]
    pattern_y = group["pattern_y"]
    pattern_z = group["pattern_z"]
    if min(phases, layers, pattern_x, pattern_y, pattern_z) <= 0:
        raise ValueError("group pattern/count fields must be positive")

    remaining = index
    phase = remaining % phases
    remaining //= phases
    layer = remaining % layers
    remaining //= layers
    x = remaining % pattern_x
    remaining //= pattern_x
    y = remaining % pattern_y
    remaining //= pattern_y
    z = remaining % pattern_z
    remaining //= pattern_z
    if remaining != 0:
        raise ValueError("reference index exceeds group cardinality")

    return {
        "pattern_z": z,
        "pattern_y": y,
        "pattern_x": x,
        "layer": layer,
        "phase": phase,
    }


def compose_reference_canvas(
    source_rgba: bytes,
    source_width: int,
    source_height: int,
    a_raw: int,
    b_raw: int,
) -> tuple[bytes, dict[str, int]]:
    """Blit one full parent image onto a zero-filled 32x32 native frame canvas."""
    if len(source_rgba) != source_width * source_height * 4:
        raise ValueError("source RGBA byte length does not match parent dimensions")

    offset_x = signed_u16(a_raw)
    offset_y = signed_u16(b_raw)
    rect = calculate_native_blit_rect(
        source_width,
        source_height,
        TILE_SIZE,
        TILE_SIZE,
        offset_x,
        offset_y,
        source_origin_x=0,
        source_origin_y=0,
        clip_width=-1,
        clip_height=-1,
    )

    canvas = bytearray(RGBA_BYTES)
    for y in range(rect.height):
        source_row = (rect.source_y + y) * source_width + rect.source_x
        dest_row = (rect.destination_y + y) * TILE_SIZE + rect.destination_x
        for x in range(rect.width):
            source_offset = (source_row + x) * 4
            dest_offset = (dest_row + x) * 4
            # A zero-alpha source pixel leaves the transparent destination zero.
            if source_rgba[source_offset + 3] != 0:
                canvas[dest_offset:dest_offset + 4] = source_rgba[
                    source_offset:source_offset + 4
                ]

    return bytes(canvas), {
        "source_x": rect.source_x,
        "source_y": rect.source_y,
        "destination_x": rect.destination_x,
        "destination_y": rect.destination_y,
        "blit_width": rect.width,
        "blit_height": rect.height,
        "offset_x_signed": offset_x,
        "offset_y_signed": offset_y,
    }


def read_groups(path: Path) -> dict[int, dict[str, int]]:
    rows = partial.read_csv(path)
    if len(rows) != EXPECTED_GROUPS:
        raise ValueError(
            "Expected {} accepted KDAT groups, got {}".format(EXPECTED_GROUPS, len(rows))
        )

    groups: dict[int, dict[str, int]] = {}
    total_references = 0
    for row in rows:
        group_id = int(row["group_id"])
        if group_id in groups:
            raise ValueError("Duplicate group ID {}".format(group_id))
        group = {
            "group_id": group_id,
            "width": int(row["width"]),
            "height": int(row["height"]),
            "layers": int(row["layers"]),
            "pattern_x": int(row["pattern_x"]),
            "pattern_y": int(row["pattern_y"]),
            "pattern_z": int(row["pattern_z"]),
            "animation_phases": int(row["animation_phases"]),
            "reference_count": int(row["reference_count"]),
        }
        if group["width"] != 1 or group["height"] != 1:
            raise ValueError(
                "Group {} is {}x{}; this builder only accepts the audited 1x1 groups".format(
                    group_id, group["width"], group["height"]
                )
            )
        expected = (
            group["width"]
            * group["height"]
            * group["layers"]
            * group["pattern_x"]
            * group["pattern_y"]
            * group["pattern_z"]
            * group["animation_phases"]
        )
        if group["reference_count"] != expected:
            raise ValueError(
                "Group {} cardinality mismatch: {} != {}".format(
                    group_id, group["reference_count"], expected
                )
            )
        groups[group_id] = group
        total_references += group["reference_count"]

    if total_references != partial.EXPECTED_REF_ROWS:
        raise ValueError(
            "Expected {} group references, got {}".format(
                partial.EXPECTED_REF_ROWS, total_references
            )
        )
    return groups


def read_references(
    path: Path,
    groups: dict[int, dict[str, int]],
) -> tuple[list[dict[str, str]], dict[tuple[int, int], list[dict[str, str]]]]:
    rows = partial.read_csv(path)
    if len(rows) != partial.EXPECTED_REF_ROWS:
        raise ValueError(
            "Expected {} reference rows, got {}".format(
                partial.EXPECTED_REF_ROWS, len(rows)
            )
        )

    seen: set[tuple[int, int]] = set()
    by_parent: dict[tuple[int, int], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        group_id = int(row["group_id"])
        group = groups.get(group_id)
        if group is None:
            raise ValueError("Reference points to unknown group {}".format(group_id))
        reference_index = int(row["reference_index"])
        key = (group_id, reference_index)
        if key in seen:
            raise ValueError("Duplicate group/reference pair {}".format(key))
        seen.add(key)
        if int(row["group_reference_count"]) != group["reference_count"]:
            raise ValueError("Group/reference count mismatch for {}".format(key))
        if not 0 <= reference_index < group["reference_count"]:
            raise ValueError("Reference index out of range for {}".format(key))
        if int(row["kidx_index"]) < 2967:
            raise ValueError("Low-KIDX row reached the high-parent frame builder")
        parent_key = (int(row["parent_shard"]), int(row["parent_ordinal"]))
        by_parent[parent_key].append(row)

    for key, parent_rows in by_parent.items():
        parent_rows.sort(key=lambda row: (int(row["group_id"]), int(row["reference_index"])))

    return rows, by_parent


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def self_test() -> dict[str, int]:
    if signed_u16(0) != 0 or signed_u16(0x7FFF) != 32767:
        raise AssertionError("positive U16 sign conversion failed")
    if signed_u16(0x8000) != -32768 or signed_u16(0xFFFF) != -1:
        raise AssertionError("negative U16 sign conversion failed")

    group = {
        "layers": 2,
        "pattern_x": 3,
        "pattern_y": 2,
        "pattern_z": 2,
        "animation_phases": 4,
    }
    total = 2 * 3 * 2 * 2 * 4
    for index in range(total):
        coords = decode_reference_index(index, group)
        rebuilt = (
            ((((coords["pattern_z"] * group["pattern_y"] + coords["pattern_y"])
                * group["pattern_x"] + coords["pattern_x"])
                * group["layers"] + coords["layer"])
                * group["animation_phases"] + coords["phase"])
        )
        if rebuilt != index:
            raise AssertionError("native frame-index inverse failed at {}".format(index))

    width, height = 4, 3
    source = bytearray()
    for y in range(height):
        for x in range(width):
            source.extend((x + 10 * y, x + 20, y + 30, 255))
    # A transparent source pixel with non-zero RGB must leave the canvas zero.
    source[(1 * width + 2) * 4:(1 * width + 2) * 4 + 4] = bytes((90, 80, 70, 0))

    canvas, rect = compose_reference_canvas(bytes(source), width, height, 0xFFFF, 1)
    expected_rect = {
        "source_x": 1,
        "source_y": 0,
        "destination_x": 0,
        "destination_y": 1,
        "blit_width": 3,
        "blit_height": 3,
        "offset_x_signed": -1,
        "offset_y_signed": 1,
    }
    if rect != expected_rect:
        raise AssertionError("negative A/B clipping mismatch: {}".format(rect))

    # Source (2,1) maps to destination (1,2); alpha zero leaves all channels zero.
    transparent_offset = (2 * TILE_SIZE + 1) * 4
    if canvas[transparent_offset:transparent_offset + 4] != b"\x00\x00\x00\x00":
        raise AssertionError("transparent source pixel was not kept transparent")

    visible_offset = (1 * TILE_SIZE + 0) * 4
    if canvas[visible_offset:visible_offset + 4] != bytes(source[4:8]):
        raise AssertionError("negative-offset source pixel was copied incorrectly")

    return {
        "signed_u16_cases": 4,
        "frame_index_cases": total,
        "blit_cases": 1,
        "canvas_bytes": RGBA_BYTES,
    }


def build(args: argparse.Namespace) -> dict[str, Any]:
    shard_counts, prefix = partial.read_shard_audit(args.shard_audit)
    parents, parent_tile_count = partial.load_referenced_parents(args.refs, prefix)
    if len(parents) != partial.EXPECTED_PARENT_COUNT:
        raise ValueError("Unexpected referenced parent count {}".format(len(parents)))
    if parent_tile_count != partial.EXPECTED_TILE_COUNT:
        raise ValueError("Unexpected parent tile count {}".format(parent_tile_count))

    groups = read_groups(args.groups)
    reference_rows, refs_by_parent = read_references(args.refs, groups)
    parent_keys = {(row["shard"], row["ordinal"]) for row in parents}
    if parent_keys != set(refs_by_parent):
        raise ValueError("Parent inventory and reference grouping disagree")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    spr_path = args.out_dir / "things.spr"
    map_path = args.out_dir / "native_frame_reference_to_sprite.csv"
    report_path = args.out_dir / "native_frame_spr_report.json"
    spr_tmp = spr_path.with_suffix(".spr.tmp")
    map_tmp = map_path.with_suffix(".csv.tmp")

    map_fields = [
        "output_sprite_id",
        "group_id",
        "object_index",
        "kdat_record_index",
        "group_marker_offset",
        "reference_index",
        "group_reference_count",
        "pattern_z",
        "pattern_y",
        "pattern_x",
        "layer",
        "phase",
        "kidx_index",
        "native_parent_sprite_id",
        "parent_shard",
        "parent_ordinal",
        "parent_width",
        "parent_height",
        "parent_delta_payload",
        "field_a_raw",
        "field_b_raw",
        "a_signed",
        "b_signed",
        "source_x",
        "source_y",
        "destination_x",
        "destination_y",
        "blit_width",
        "blit_height",
        "mapping_scope",
    ]

    records_by_shard: dict[int, list[dict[str, int]]] = {}
    paths_by_shard: dict[int, Path] = {}
    written = 0
    clipped_empty = 0
    with map_tmp.open("w", encoding="utf-8", newline="") as map_handle:
        map_writer = csv.DictWriter(map_handle, fieldnames=map_fields)
        map_writer.writeheader()

        def frame_stream() -> Iterator[tuple[int, bytes]]:
            nonlocal written, clipped_empty
            next_sprite_id = 1
            for parent in parents:
                shard = parent["shard"]
                ordinal = parent["ordinal"]
                if shard not in records_by_shard:
                    path = partial.source_path(args.source_dir, shard)
                    paths_by_shard[shard] = path
                    records_by_shard[shard] = partial.read_outer_shard(
                        path, shard_counts[shard]
                    )
                path = paths_by_shard[shard]
                record = records_by_shard[shard][ordinal]
                source_rgba = partial.read_parent_rgba(path, record, parent)

                parent_key = (shard, ordinal)
                for row in refs_by_parent[parent_key]:
                    group_id = int(row["group_id"])
                    group = groups[group_id]
                    reference_index = int(row["reference_index"])
                    coords = decode_reference_index(reference_index, group)
                    a_raw = int(row["field_a_raw"])
                    b_raw = int(row["field_b_raw"])
                    canvas, geometry = compose_reference_canvas(
                        source_rgba,
                        parent["width"],
                        parent["height"],
                        a_raw,
                        b_raw,
                    )
                    if geometry["blit_width"] == 0 or geometry["blit_height"] == 0:
                        clipped_empty += 1

                    map_writer.writerow({
                        "output_sprite_id": next_sprite_id,
                        "group_id": group_id,
                        "object_index": row["object_index"],
                        "kdat_record_index": row["kdat_record_index"],
                        "group_marker_offset": row["group_marker_offset"],
                        "reference_index": reference_index,
                        "group_reference_count": group["reference_count"],
                        **coords,
                        "kidx_index": row["kidx_index"],
                        "native_parent_sprite_id": parent["native_sprite_id"],
                        "parent_shard": shard,
                        "parent_ordinal": ordinal,
                        "parent_width": parent["width"],
                        "parent_height": parent["height"],
                        "parent_delta_payload": row["parent_delta_payload"],
                        "field_a_raw": a_raw,
                        "field_b_raw": b_raw,
                        "a_signed": geometry["offset_x_signed"],
                        "b_signed": geometry["offset_y_signed"],
                        "source_x": geometry["source_x"],
                        "source_y": geometry["source_y"],
                        "destination_x": geometry["destination_x"],
                        "destination_y": geometry["destination_y"],
                        "blit_width": geometry["blit_width"],
                        "blit_height": geometry["blit_height"],
                        "mapping_scope": (
                            "HIGH_KIDX_NATIVE_A_B_REFERENCE_CANVAS; "
                            "THINGTYPE_ID_CROSSWALK_PENDING"
                        ),
                    })
                    yield next_sprite_id, canvas
                    next_sprite_id += 1
                    written += 1

        sprite_stats = partial.write_spr_file(
            spr_tmp,
            len(reference_rows),
            frame_stream(),
            int(args.signature, 0),
        )

    if written != len(reference_rows):
        raise ValueError(
            "Frame stream count mismatch: {} != {}".format(written, len(reference_rows))
        )

    validated = partial.validate_spr_file(
        spr_tmp, int(args.signature, 0), len(reference_rows)
    )
    if sprite_stats["records"] != validated["records"]:
        raise ValueError("SPR writer and validator record counts disagree")

    os.replace(spr_tmp, spr_path)
    os.replace(map_tmp, map_path)

    report = {
        "status": "NATIVE_GEOMETRY_PARTIAL_FRAME_SPR_VALIDATED",
        "format": "legacy 10.98 SPR, U32 sprite count/offsets, RGBA RLE",
        "signature": "0x{:08X}".format(int(args.signature, 0)),
        "output_sprite_count": len(reference_rows),
        "nonblank_records": validated["records"],
        "blank_offsets": validated["blank_sprites"],
        "file_size": validated["file_size"],
        "sha256": sha256_file(spr_path),
        "accepted_kdat_group_count": len(groups),
        "accepted_reference_count": len(reference_rows),
        "referenced_native_parent_count": len(parents),
        "source_parent_tile_count_not_emitted": parent_tile_count,
        "group_dimensions": "1x1 only",
        "destination_canvas": "32x32 RGBA, zero-filled",
        "native_a_b": "signed 16-bit pixel-space destination offsets",
        "native_blit": "source origin (0,0), clip sentinel (-1,-1), clipped to 32x32",
        "native_blend": "mode 4 straight-alpha source-over onto transparent destination",
        "pixel_optimization": (
            "copy nonzero-alpha source pixels into zero-filled destination; "
            "fully transparent source pixels remain zero"
        ),
        "unverified_pixel_details": [
            "native float32 rounding on partial-alpha channels",
            "exact channel order against a native pixel-buffer capture",
        ],
        "unresolved_mapping": [
            "KDAT group ID to final ThingType category/ID",
            "low-KIDX KDAT object expansion",
            "complete DAT attributes and animation serialization",
            "Redemption runtime and visual validation",
        ],
        "mapping_csv": str(map_path),
        "mapping_scope": "diagnostic high-KIDX reference frames; not a final DAT manifest",
        "empty_clipped_references": clipped_empty,
    }
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return {
        "spr": str(spr_path),
        "mapping": str(map_path),
        "report": str(report_path),
        "sprites": len(reference_rows),
        "records": validated["records"],
        "blank": validated["blank_sprites"],
        "bytes": validated["file_size"],
        "sha256": report["sha256"],
        "empty_clipped": clipped_empty,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--refs", type=Path, default=REFS_DEFAULT)
    parser.add_argument("--groups", type=Path, default=GROUPS_DEFAULT)
    parser.add_argument("--shard-audit", type=Path, default=SHARD_AUDIT_DEFAULT)
    parser.add_argument("--source-dir", type=Path, default=SOURCE_DIR_DEFAULT)
    parser.add_argument("--out-dir", type=Path, default=OUTPUT_DIR_DEFAULT)
    parser.add_argument("--signature", default="0x57BBD603")
    args = parser.parse_args()

    if args.self_test:
        print(json.dumps(self_test(), indent=2))
        return 0

    print(json.dumps(build(args), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
