#!/usr/bin/env python3
"""Crosswalk partial native ThingTypes through all physical KDAT groups to SPR IDs."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import itertools
import json
import struct
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_CANDIDATES = ROOT / "Saidas/pxg_thingtype_frame_reference_partial_analysis_20261224/parser_thingtype_candidates.csv"
DEFAULT_NATIVE_REFS = ROOT / "Saidas/pxg_thingtype_frame_reference_partial_analysis_20261224/thingtype_frame_references.csv"
DEFAULT_OBJECT_MEMORY = ROOT / "Saidas/pxg_thingtype_frame_reference_partial_analysis_20261224/thingtype_object_memory.csv"
DEFAULT_GROUPS = ROOT / "Saidas/pxg_kdat_physical_groups_20261223.csv"
DEFAULT_PHYSICAL_REFS = ROOT / "Saidas/pxg_kdat_physical_refs_20261223.csv"
DEFAULT_SPR_MAP = ROOT / "Saidas/redemption_1098_native_frames/native_frame_reference_to_sprite.csv"
DEFAULT_SPR = ROOT / "Saidas/redemption_1098_native_frames/things.spr"
DEFAULT_LEGACY_CROSSWALK = ROOT / "Saidas/pxg_native_thingtype_kdat_group_crosswalk_partial_20261224.csv"
DEFAULT_OUTPUT_DIR = ROOT / "Saidas/pxg_partial_thingtype_native_frame_spr_crosswalk_20261224"
EXPECTED_SIGNATURE = 0x57BBD603
NATIVE_FIELDS = ("layers", "pattern_x", "pattern_y", "pattern_z", "animation_phases")
PHYSICAL_FIELDS = ("layers", "pattern_x", "pattern_y", "pattern_z", "animation_phases")
# Empirically unique best mapping across all 120 permutations of these fields.
NATIVE_TO_PHYSICAL = (
    "pattern_x", "pattern_y", "pattern_z", "animation_phases", "layers"
)

OUTPUT_FIELDS = [
    "category", "thingtype_id", "group_id", "group_object_index", "kdat_record_index",
    "group_index_in_segment", "group_marker_absolute", "group_marker_offset",
    "width", "height", "real_size", "dat_layers", "dat_pattern_x", "dat_pattern_y",
    "dat_pattern_z", "dat_phases", "reference_count", "reference_index",
    "pattern_z_index", "pattern_y_index", "pattern_x_index", "layer_index", "phase_index",
    "kidx", "a", "b", "native_parent_sprite_id", "output_sprite_id", "spr_record_present",
    "parent_shard", "parent_ordinal", "parent_width", "parent_height", "parent_compressed_size",
    "destination_x", "destination_y", "blit_width", "blit_height", "mapping_scope",
    "native_frame_mapping_scope", "a4_tail_present", "a4_mode_u8", "a4_bool_u8",
    "a4_delay_u16", "thingtype_animation_offset_u32",
]
AMBIGUOUS_FIELDS = [
    "category", "thingtype_id", "native_ref_count", "vector_match_count",
    "metadata_match_count", "candidate_group_ids_json", "candidate_object_indices_json",
    "candidate_record_indices_json", "candidate_marker_absolute_json",
]
MISMATCH_FIELDS = ["category", "thingtype_id", "native_ref_count", "candidate_group_ids_json", "reason"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def json_int_list(value: str) -> list[int]:
    raw = json.loads(value or "[]")
    if not isinstance(raw, list):
        raise ValueError("expected a JSON list")
    return [int(item) for item in raw]


def parse_native_entries(value: str) -> tuple[tuple[int, int, int], ...]:
    rows = json.loads(value or "[]")
    return tuple((int(row["kidx"]), int(row["a"]), int(row["b"])) for row in rows)


def corrected_dat_fields(native: dict[str, Any]) -> dict[str, int]:
    # Raw snapshot labels reflect offsets +0x70..+0x80, not DAT semantic names.
    return {
        "dat_layers": int(native["animation_phases"]),
        "dat_pattern_x": int(native["layers"]),
        "dat_pattern_y": int(native["pattern_x"]),
        "dat_pattern_z": int(native["pattern_y"]),
        "dat_phases": int(native["pattern_z"]),
    }


def decode_reference_index(index: int, fields: dict[str, int]) -> dict[str, int]:
    remaining = index
    phase = remaining % fields["dat_phases"]
    remaining //= fields["dat_phases"]
    layer = remaining % fields["dat_layers"]
    remaining //= fields["dat_layers"]
    x = remaining % fields["dat_pattern_x"]
    remaining //= fields["dat_pattern_x"]
    y = remaining % fields["dat_pattern_y"]
    remaining //= fields["dat_pattern_y"]
    z = remaining % fields["dat_pattern_z"]
    remaining //= fields["dat_pattern_z"]
    if remaining:
        raise ValueError("reference index exceeds corrected DAT frame cardinality")
    return {
        "pattern_z_index": z,
        "pattern_y_index": y,
        "pattern_x_index": x,
        "layer_index": layer,
        "phase_index": phase,
    }


def read_spr_offsets(path: Path) -> tuple[int, list[int], str]:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    with path.open("rb") as handle:
        header = handle.read(8)
        if len(header) != 8:
            raise ValueError("truncated SPR header")
        signature, count = struct.unpack("<II", header)
        if signature != EXPECTED_SIGNATURE:
            raise ValueError("unexpected SPR signature 0x{:08X}".format(signature))
        table = handle.read(count * 4)
        if len(table) != count * 4:
            raise ValueError("truncated SPR offset table")
    return count, [struct.unpack_from("<I", table, i * 4)[0] for i in range(count)], digest.hexdigest()


def parse_a4_tail(hex_text: str) -> tuple[bool, int | None, int | None, int | None]:
    gap = bytes.fromhex(hex_text or "")
    if len(gap) < 6 or gap[-6:-4] != b"\xA4\x00":
        return False, None, None, None
    return True, gap[-4], int(gap[-3] != 0), int.from_bytes(gap[-2:], "little")


def permutation_audit(
    candidates: list[dict[str, str]],
    groups_by_signature: dict[tuple[tuple[int, int, int], ...], list[dict[str, str]]],
) -> dict[str, Any]:
    eligible: list[tuple[dict[str, str], list[dict[str, str]]]] = []
    for native in candidates:
        if str(native.get("frame_ref_vector_truncated", "")).lower() in ("true", "1"):
            continue
        if str(native.get("frame_ref_count_matches_pattern_product", "")).lower() not in ("true", "1"):
            continue
        entries = parse_native_entries(native.get("frame_ref_records_json", "[]"))
        matches = groups_by_signature.get(entries, [])
        if matches:
            eligible.append((native, matches))

    results = []
    for permutation in itertools.permutations(PHYSICAL_FIELDS):
        unique = ambiguous = single_mismatch = multi_mismatch = 0
        for native, matches in eligible:
            metadata = [
                group for group in matches
                if all(int(native[native_field]) == int(group[physical_field])
                       for native_field, physical_field in zip(NATIVE_FIELDS, permutation))
            ]
            if len(metadata) == 1:
                unique += 1
            elif len(metadata) > 1:
                ambiguous += 1
            elif len(matches) == 1:
                single_mismatch += 1
            else:
                multi_mismatch += 1
        results.append({
            "unique_matches": unique,
            "ambiguous_matches": ambiguous,
            "single_vector_metadata_mismatches": single_mismatch,
            "multi_vector_metadata_mismatches": multi_mismatch,
            "native_to_physical_mapping": dict(zip(NATIVE_FIELDS, permutation)),
        })
    results.sort(key=lambda row: (
        row["unique_matches"], -row["single_vector_metadata_mismatches"],
        -row["multi_vector_metadata_mismatches"], -row["ambiguous_matches"],
    ), reverse=True)
    max_unique = results[0]["unique_matches"]
    ties = sum(row["unique_matches"] == max_unique for row in results)
    return {
        "permutations_tested": len(results),
        "best": results[0],
        "second_best": results[1],
        "unique_best_mapping": ties == 1,
        "eligible_native_vectors_with_physical_signature": len(eligible),
        "top_five": results[:5],
    }


def build_crosswalk(
    candidates: list[dict[str, str]],
    native_refs: list[dict[str, str]],
    object_memory: list[dict[str, str]],
    physical_groups: list[dict[str, str]],
    physical_refs: list[dict[str, str]],
    spr_map: list[dict[str, str]],
    spr_offsets: list[int],
    legacy_crosswalk: list[dict[str, str]] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    refs_by_group: dict[int, list[dict[str, str]]] = collections.defaultdict(list)
    for ref in physical_refs:
        refs_by_group[int(ref["group_id"])].append(ref)
    for rows in refs_by_group.values():
        rows.sort(key=lambda row: int(row["reference_index"]))

    groups_by_signature: dict[tuple[tuple[int, int, int], ...], list[dict[str, str]]] = collections.defaultdict(list)
    for group in physical_groups:
        rows = refs_by_group.get(int(group["group_id"]), [])
        signature = tuple((int(r["kidx_index"]), int(r["field_a_raw"]), int(r["field_b_raw"])) for r in rows)
        group["_signature"] = signature
        groups_by_signature[signature].append(group)

    spr_index: dict[tuple[int, int], dict[str, str]] = {}
    for row in spr_map:
        key = (int(row["group_id"]), int(row["reference_index"]))
        if key in spr_index:
            raise ValueError("duplicate native-frame SPR map key {}".format(key))
        spr_index[key] = row

    memory_by_type = {(row["category"], int(row["thingtype_id"])): bytes.fromhex(row["object_memory_hex"])
                      for row in object_memory}
    native_refs_by_type: dict[tuple[str, int], list[dict[str, str]]] = collections.defaultdict(list)
    for row in native_refs:
        native_refs_by_type[(row["category"], int(row["thingtype_id"]))].append(row)
    for rows in native_refs_by_type.values():
        rows.sort(key=lambda row: int(row["reference_index"]))

    perm_summary = permutation_audit(candidates, groups_by_signature)
    expected_map = dict(zip(NATIVE_FIELDS, NATIVE_TO_PHYSICAL))
    mapping_is_expected = perm_summary["best"]["native_to_physical_mapping"] == expected_map
    exact_vector_count = unique_count = ambiguous_count = metadata_mismatch_count = no_match_count = 0
    native_reference_csv_mismatches = 0
    physical_tuple_mismatches = spr_map_mismatches = coordinate_mismatches = output_id_range_errors = 0
    output_rows: list[dict[str, Any]] = []
    ambiguous_rows: list[dict[str, Any]] = []
    mismatch_rows: list[dict[str, Any]] = []
    verified_types: set[tuple[str, int]] = set()
    unique_groups: set[int] = set()
    unique_parent_ids: set[int] = set()
    unique_output_ids: set[int] = set()
    old_physical_overlap = old_same_key = 0
    old_key_by_type: dict[int, tuple[int, int, int]] = {}
    if legacy_crosswalk:
        physical_key_index = {
            (int(g["object_index"]), int(g["kdat_record_index"]), int(g["group_marker_absolute"]) + 9): g
            for g in physical_groups
        }
        for old in legacy_crosswalk:
            if old.get("match_type") != "EXACT_SINGLE_GROUP_MATCH":
                continue
            objects = json_int_list(old.get("matched_object_indices_json", "[]"))
            records = json_int_list(old.get("matched_kdat_record_indices_json", "[]"))
            offsets = json_int_list(old.get("matched_group_relative_offsets_json", "[]"))
            if len(objects) == len(records) == len(offsets) == 1:
                key = (objects[0], records[0], offsets[0])
                if key in physical_key_index:
                    old_physical_overlap += 1
                    old_key_by_type[int(old["thingtype_id"])] = key

    for native in candidates:
        if str(native.get("frame_ref_vector_truncated", "")).lower() in ("true", "1"):
            continue
        if str(native.get("frame_ref_count_matches_pattern_product", "")).lower() not in ("true", "1"):
            continue
        category = native["category"]
        thingtype_id = int(native["thingtype_id"])
        native_key = (category, thingtype_id)
        native_entries = parse_native_entries(native.get("frame_ref_records_json", "[]"))
        flat_native_rows = native_refs_by_type.get(native_key, [])
        flat_native_entries = tuple((int(row["kidx"]), int(row["a"]), int(row["b"])) for row in flat_native_rows)
        if flat_native_entries != native_entries or len(flat_native_rows) != len(native_entries):
            native_reference_csv_mismatches += 1
            continue
        corrected_fields = corrected_dat_fields(native)
        if any(
            decode_reference_index(index, corrected_fields) != {
                "pattern_z_index": int(flat_native_rows[index]["pattern_z_index"]),
                "pattern_y_index": int(flat_native_rows[index]["pattern_y_index"]),
                "pattern_x_index": int(flat_native_rows[index]["pattern_x_index"]),
                "layer_index": int(flat_native_rows[index]["layer_index"]),
                "phase_index": int(flat_native_rows[index]["phase_index"]),
            }
            for index in range(len(flat_native_rows))
        ):
            native_reference_csv_mismatches += 1
            continue
        vector_matches = groups_by_signature.get(native_entries, [])
        if not vector_matches:
            no_match_count += 1
            continue
        exact_vector_count += 1
        metadata_matches = [
            group for group in vector_matches
            if all(int(native[native_field]) == int(group[physical_field])
                   for native_field, physical_field in zip(NATIVE_FIELDS, NATIVE_TO_PHYSICAL))
        ]
        if len(metadata_matches) > 1:
            ambiguous_count += 1
            ambiguous_rows.append({
                "category": category,
                "thingtype_id": thingtype_id,
                "native_ref_count": len(native_entries),
                "vector_match_count": len(vector_matches),
                "metadata_match_count": len(metadata_matches),
                "candidate_group_ids_json": json.dumps([int(g["group_id"]) for g in metadata_matches]),
                "candidate_object_indices_json": json.dumps([int(g["object_index"]) for g in metadata_matches]),
                "candidate_record_indices_json": json.dumps([int(g["kdat_record_index"]) for g in metadata_matches]),
                "candidate_marker_absolute_json": json.dumps([int(g["group_marker_absolute"]) for g in metadata_matches]),
            })
            continue
        if not metadata_matches:
            if len(vector_matches) == 1:
                metadata_mismatch_count += 1
                mismatch_rows.append({
                    "category": category, "thingtype_id": thingtype_id,
                    "native_ref_count": len(native_entries),
                    "candidate_group_ids_json": json.dumps([int(g["group_id"]) for g in vector_matches]),
                    "reason": "exact KIDX/A/B vector but corrected five-field metadata mapping did not match",
                })
            else:
                ambiguous_count += 1
                ambiguous_rows.append({
                    "category": category, "thingtype_id": thingtype_id,
                    "native_ref_count": len(native_entries),
                    "vector_match_count": len(vector_matches),
                    "metadata_match_count": 0,
                    "candidate_group_ids_json": json.dumps([int(g["group_id"]) for g in vector_matches]),
                    "candidate_object_indices_json": json.dumps([int(g["object_index"]) for g in vector_matches]),
                    "candidate_record_indices_json": json.dumps([int(g["kdat_record_index"]) for g in vector_matches]),
                    "candidate_marker_absolute_json": json.dumps([int(g["group_marker_absolute"]) for g in vector_matches]),
                })
            continue

        group = metadata_matches[0]
        group_id = int(group["group_id"])
        group_refs = refs_by_group[group_id]
        if len(group_refs) != len(native_entries) or len(group_refs) != int(group["reference_count"]):
            physical_tuple_mismatches += 1
            continue
        native_tuples = list(native_entries)
        physical_tuples = [(int(x["kidx_index"]), int(x["field_a_raw"]), int(x["field_b_raw"])) for x in group_refs]
        if native_tuples != physical_tuples:
            physical_tuple_mismatches += 1
            continue

        dat_fields = corrected_dat_fields(native)
        expected_product = (
            int(group["width"]) * int(group["height"]) * dat_fields["dat_layers"]
            * dat_fields["dat_pattern_x"] * dat_fields["dat_pattern_y"]
            * dat_fields["dat_pattern_z"] * dat_fields["dat_phases"]
        )
        if expected_product != len(native_entries):
            physical_tuple_mismatches += 1
            continue

        memory = memory_by_type.get(native_key, b"")
        animation_offset = int.from_bytes(memory[0x59:0x5D], "little") if len(memory) >= 0x5D else None
        a4_present, a4_mode, a4_bool, a4_delay = parse_a4_tail(group.get("metadata_gap_hex", ""))
        pending_rows: list[dict[str, Any]] = []
        group_failed = False
        for index, (native_ref, physical_ref) in enumerate(zip(native_entries, group_refs)):
            sprite_row = spr_index.get((group_id, index))
            if sprite_row is None:
                spr_map_mismatches += 1
                group_failed = True
                break
            expected_tuple = (
                int(native_ref[0]), int(native_ref[1]), int(native_ref[2]),
                int(physical_ref["native_sprite_id"]),
            )
            actual_tuple = (
                int(sprite_row["kidx_index"]), int(sprite_row["field_a_raw"]),
                int(sprite_row["field_b_raw"]), int(sprite_row["native_parent_sprite_id"]),
            )
            if expected_tuple != actual_tuple:
                spr_map_mismatches += 1
                group_failed = True
                break
            output_id = int(sprite_row["output_sprite_id"])
            if not 1 <= output_id <= len(spr_offsets):
                output_id_range_errors += 1
                group_failed = True
                break
            coords = decode_reference_index(index, dat_fields)
            sprite_coords = {
                "pattern_z_index": int(sprite_row["pattern_z"]),
                "pattern_y_index": int(sprite_row["pattern_y"]),
                "pattern_x_index": int(sprite_row["pattern_x"]),
                "layer_index": int(sprite_row["layer"]),
                "phase_index": int(sprite_row["phase"]),
            }
            if coords != sprite_coords:
                coordinate_mismatches += 1
                group_failed = True
                break
            pending_rows.append({
                "category": category,
                "thingtype_id": thingtype_id,
                "group_id": group_id,
                "group_object_index": group["object_index"],
                "kdat_record_index": group["kdat_record_index"],
                "group_index_in_segment": group["group_index_in_segment"],
                "group_marker_absolute": group["group_marker_absolute"],
                "group_marker_offset": group["group_marker_offset"],
                "width": group["width"],
                "height": group["height"],
                "real_size": group["real_size"],
                **dat_fields,
                "reference_count": group["reference_count"],
                "reference_index": index,
                **coords,
                "kidx": native_ref[0],
                "a": native_ref[1],
                "b": native_ref[2],
                "native_parent_sprite_id": physical_ref["native_sprite_id"],
                "output_sprite_id": output_id,
                "spr_record_present": str(spr_offsets[output_id - 1] != 0).lower(),
                "parent_shard": physical_ref["parent_shard"],
                "parent_ordinal": physical_ref["parent_ordinal"],
                "parent_width": physical_ref["parent_width"],
                "parent_height": physical_ref["parent_height"],
                "parent_compressed_size": physical_ref["parent_compressed_size"],
                "destination_x": sprite_row["destination_x"],
                "destination_y": sprite_row["destination_y"],
                "blit_width": sprite_row["blit_width"],
                "blit_height": sprite_row["blit_height"],
                "mapping_scope": "NATIVE_THINGTYPE_TO_PHYSICAL_KDAT_TO_NATIVE_FRAME_SPR_VERIFIED",
                "native_frame_mapping_scope": sprite_row["mapping_scope"],
                "a4_tail_present": str(a4_present).lower(),
                "a4_mode_u8": a4_mode,
                "a4_bool_u8": a4_bool,
                "a4_delay_u16": a4_delay,
                "thingtype_animation_offset_u32": animation_offset,
            })
        if group_failed:
            continue
        unique_count += 1
        verified_types.add(native_key)
        unique_groups.add(group_id)
        output_rows.extend(pending_rows)
        unique_parent_ids.update(int(row["native_parent_sprite_id"]) for row in pending_rows)
        unique_output_ids.update(int(row["output_sprite_id"]) for row in pending_rows)
        if thingtype_id in old_key_by_type:
            key = old_key_by_type[thingtype_id]
            if key == (int(group["object_index"]), int(group["kdat_record_index"]), int(group["group_marker_absolute"]) + 9):
                old_same_key += 1

    shared_groups: dict[str, list[int]] = {}
    types_by_group: dict[int, set[int]] = collections.defaultdict(set)
    for row in output_rows:
        types_by_group[int(row["group_id"])].add(int(row["thingtype_id"]))
    for group_id, type_ids in sorted(types_by_group.items()):
        if len(type_ids) > 1:
            shared_groups[str(group_id)] = sorted(type_ids)

    phase_counts = collections.Counter(int(row["dat_phases"]) for row in output_rows if int(row["reference_index"]) == 0)
    layer_counts = collections.Counter(int(row["dat_layers"]) for row in output_rows if int(row["reference_index"]) == 0)
    a4_groups = {int(row["group_id"]) for row in output_rows if row["a4_tail_present"] == "true"}
    a4_rows = [row for row in output_rows if row["a4_tail_present"] == "true" and int(row["reference_index"]) == 0]
    animation_offset_values = [int(row["thingtype_animation_offset_u32"]) for row in output_rows if int(row["reference_index"]) == 0 and row["thingtype_animation_offset_u32"] is not None]
    animation_offset_counts = collections.Counter(str(value) for value in animation_offset_values)
    legacy_exact_count = sum(1 for row in (legacy_crosswalk or []) if row.get("match_type") == "EXACT_SINGLE_GROUP_MATCH")
    summary = {
        "status": "PASS" if mapping_is_expected and perm_summary["unique_best_mapping"] and not (native_reference_csv_mismatches or physical_tuple_mismatches or spr_map_mismatches or coordinate_mismatches or output_id_range_errors) else "REVIEW_REQUIRED",
        "native_candidate_rows": len(candidates),
        "native_reference_rows": len(native_refs),
        "physical_kdat_group_rows": len(physical_groups),
        "physical_kdat_reference_rows": len(physical_refs),
        "native_frame_spr_map_rows": len(spr_map),
        "spr_sprite_count": len(spr_offsets),
        "exact_vector_match_thingtypes": exact_vector_count,
        "unique_physical_group_matches": unique_count,
        "ambiguous_physical_group_matches": ambiguous_count,
        "single_vector_metadata_mismatches": metadata_mismatch_count,
        "no_exact_vector_match_thingtypes": no_match_count,
        "verified_reference_rows": len(output_rows),
        "unique_physical_groups": len(unique_groups),
        "unique_native_parent_sprite_ids": len(unique_parent_ids),
        "unique_output_sprite_ids": len(unique_output_ids),
        "unique_output_sprite_ids_nonblank": len({int(row["output_sprite_id"]) for row in output_rows if row["spr_record_present"] == "true"}),
        "unique_output_sprite_ids_blank": len({int(row["output_sprite_id"]) for row in output_rows if row["spr_record_present"] == "false"}),
        "native_reference_csv_mismatches": native_reference_csv_mismatches,
        "physical_reference_tuple_mismatches": physical_tuple_mismatches,
        "native_frame_spr_map_mismatches": spr_map_mismatches,
        "coordinate_mismatches": coordinate_mismatches,
        "output_sprite_id_range_errors": output_id_range_errors,
        "legacy_exact_match_count": legacy_exact_count,
        "legacy_exact_matches_missing_from_physical_export": legacy_exact_count - old_physical_overlap,
        "legacy_exact_physical_group_overlap": old_physical_overlap,
        "legacy_overlap_same_physical_group_key": old_same_key,
        "newly_verified_beyond_legacy_physical_subset": unique_count - old_same_key,
        "shared_groups_by_thingtype": shared_groups,
        "dat_phase_count_distribution": dict(sorted(phase_counts.items())),
        "dat_layer_count_distribution": dict(sorted(layer_counts.items())),
        "groups_with_a4_tail_record": len(a4_groups),
        "a4_tail_mode_counts": dict(sorted(collections.Counter(str(row["a4_mode_u8"]) for row in a4_rows).items())),
        "a4_tail_bool_counts": dict(sorted(collections.Counter(str(row["a4_bool_u8"]) for row in a4_rows).items())),
        "a4_tail_delay_counts": dict(sorted(collections.Counter(str(row["a4_delay_u16"]) for row in a4_rows).items())),
        "a4_tail_phase_count_distribution": dict(sorted(collections.Counter(str(row["dat_phases"]) for row in a4_rows).items())),
        "thingtypes_with_nonzero_non_sentinel_animation_offset_u32": sum(1 for value in animation_offset_values if value not in (0, 0x00FFFFFF)),
        "thingtypes_with_0x00ffffff_animation_offset_sentinel": sum(1 for value in animation_offset_values if value == 0x00FFFFFF),
        "animation_offset_value_counts": dict(sorted(animation_offset_counts.items())),
        "blank_output_sprite_ids": sorted({int(row["output_sprite_id"]) for row in output_rows if row["spr_record_present"] == "false"}),
        "shared_group_count": len(shared_groups),
        "shared_group_extra_thingtype_assignments": sum(len(values) - 1 for values in shared_groups.values()),
        "field_permutation_audit": perm_summary,
        "native_to_dat_field_mapping": {
            "dat_layers": "native.animation_phases",
            "dat_pattern_x": "native.layers",
            "dat_pattern_y": "native.pattern_x",
            "dat_pattern_z": "native.pattern_y",
            "dat_phases": "native.pattern_z",
        },
        "interpretation_limits": [
            "Only unique exact KIDX/A/B vectors with one metadata-compatible physical KDAT group are emitted.",
            "Ambiguous groups and exact-vector metadata mismatches are preserved in sidecar CSVs, not guessed.",
            "Every emitted reference is rechecked against physical KDAT refs and native-frame SPR map, including DAT coordinate indices.",
            "A4 tail fields are diagnostic metadata only; this script does not serialize a Redemption Animator.",
            "The output is a partial Item ThingType-to-SPR crosswalk, not a complete DAT or final client-ready asset pair.",
        ],
    }
    return summary, output_rows, ambiguous_rows, mismatch_rows


def self_test() -> None:
    native = {
        "layers": "2", "pattern_x": "3", "pattern_y": "2", "pattern_z": "4", "animation_phases": "5"
    }
    fields = corrected_dat_fields(native)
    if fields != {"dat_layers": 5, "dat_pattern_x": 2, "dat_pattern_y": 3, "dat_pattern_z": 2, "dat_phases": 4}:
        raise AssertionError("native-to-DAT field rotation self-test failed")
    total = 5 * 2 * 3 * 2 * 4
    for index in range(total):
        coords = decode_reference_index(index, fields)
        rebuilt = (((((coords["pattern_z_index"] * fields["dat_pattern_y"] + coords["pattern_y_index"])
                      * fields["dat_pattern_x"] + coords["pattern_x_index"])
                     * fields["dat_layers"] + coords["layer_index"])
                    * fields["dat_phases"] + coords["phase_index"]))
        if rebuilt != index:
            raise AssertionError("corrected reference coordinate round-trip failed at {}".format(index))
    if parse_a4_tail("02 00 A4 00 01 01 64 00") != (True, 1, 1, 100):
        raise AssertionError("A4 tail decoder self-test failed")
    if parse_a4_tail("02 00 11 00") != (False, None, None, None):
        raise AssertionError("non-A4 gap self-test failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=Path, default=DEFAULT_CANDIDATES)
    parser.add_argument("--native-refs", type=Path, default=DEFAULT_NATIVE_REFS)
    parser.add_argument("--object-memory", type=Path, default=DEFAULT_OBJECT_MEMORY)
    parser.add_argument("--physical-groups", type=Path, default=DEFAULT_GROUPS)
    parser.add_argument("--physical-refs", type=Path, default=DEFAULT_PHYSICAL_REFS)
    parser.add_argument("--spr-map", type=Path, default=DEFAULT_SPR_MAP)
    parser.add_argument("--spr-file", type=Path, default=DEFAULT_SPR)
    parser.add_argument("--legacy-crosswalk", type=Path, default=DEFAULT_LEGACY_CROSSWALK)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print(json.dumps({"status": "PASS", "self_test": "expanded native ThingType to physical KDAT to SPR crosswalk"}, indent=2))
        return 0

    sprite_count, spr_offsets, spr_sha256 = read_spr_offsets(args.spr_file)
    summary, output_rows, ambiguous_rows, mismatch_rows = build_crosswalk(
        read_csv(args.candidates), read_csv(args.native_refs), read_csv(args.object_memory),
        read_csv(args.physical_groups), read_csv(args.physical_refs), read_csv(args.spr_map),
        spr_offsets, read_csv(args.legacy_crosswalk) if args.legacy_crosswalk.is_file() else None,
    )
    summary["spr_signature"] = "0x{:08X}".format(EXPECTED_SIGNATURE)
    summary["spr_sha256"] = spr_sha256
    summary["spr_sprite_count"] = sprite_count
    args.output_dir.mkdir(parents=True, exist_ok=True)
    summary_path = args.output_dir / "partial_thingtype_native_frame_spr_summary.json"
    crosswalk_path = args.output_dir / "partial_thingtype_to_native_frame_spr_id_crosswalk.csv"
    ambiguous_path = args.output_dir / "ambiguous_thingtype_physical_group_candidates.csv"
    mismatch_path = args.output_dir / "thingtype_physical_group_metadata_mismatches.csv"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    for path, rows, fields in (
        (crosswalk_path, output_rows, OUTPUT_FIELDS),
        (ambiguous_path, ambiguous_rows, AMBIGUOUS_FIELDS),
        (mismatch_path, mismatch_rows, MISMATCH_FIELDS),
    ):
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps({
        "status": summary["status"],
        "summary": str(summary_path),
        "crosswalk_csv": str(crosswalk_path),
        "ambiguous_csv": str(ambiguous_path),
        "metadata_mismatch_csv": str(mismatch_path),
        "unique_physical_group_matches": summary["unique_physical_group_matches"],
        "ambiguous_physical_group_matches": summary["ambiguous_physical_group_matches"],
        "verified_reference_rows": summary["verified_reference_rows"],
        "unique_output_sprite_ids": summary["unique_output_sprite_ids"],
        "unique_output_sprite_ids_blank": summary["unique_output_sprite_ids_blank"],
        "coordinate_mismatches": summary["coordinate_mismatches"],
    }, indent=2))
    return 0 if summary["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
