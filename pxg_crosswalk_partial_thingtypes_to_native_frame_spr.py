#!/usr/bin/env python3
"""Map exact partial native ThingTypes through KDAT groups into native-frame SPR IDs."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import struct
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_NATIVE_REFS = ROOT / "Saidas/pxg_thingtype_frame_reference_partial_analysis_20261224/thingtype_frame_references.csv"
DEFAULT_CROSSWALK = ROOT / "Saidas/pxg_native_thingtype_kdat_group_crosswalk_partial_20261224.csv"
DEFAULT_GROUPS = ROOT / "Saidas/pxg_kdat_physical_groups_20261223.csv"
DEFAULT_PHYSICAL_REFS = ROOT / "Saidas/pxg_kdat_physical_refs_20261223.csv"
DEFAULT_SPR_MAP = ROOT / "Saidas/redemption_1098_native_frames/native_frame_reference_to_sprite.csv"
DEFAULT_SPR = ROOT / "Saidas/redemption_1098_native_frames/things.spr"
DEFAULT_OUTPUT_DIR = ROOT / "Saidas/pxg_partial_thingtype_native_frame_spr_crosswalk_20261224"
EXPECTED_SIGNATURE = 0x57BBD603

OUTPUT_FIELDS = [
    "category", "thingtype_id", "group_id", "group_object_index",
    "kdat_record_index", "group_index_in_segment", "group_marker_absolute",
    "reference_index", "kidx", "a", "b", "native_parent_sprite_id",
    "output_sprite_id", "spr_record_present", "parent_shard", "parent_ordinal",
    "parent_width", "parent_height", "parent_compressed_size",
    "destination_x", "destination_y", "blit_width", "blit_height", "mapping_scope",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def json_int_list(value: str) -> list[int]:
    raw = json.loads(value or "[]")
    if not isinstance(raw, list):
        raise ValueError("expected a JSON list")
    return [int(item) for item in raw]


def read_spr_offsets(path: Path, expected_signature: int = EXPECTED_SIGNATURE) -> tuple[int, int, list[int], str]:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    with path.open("rb") as handle:
        header = handle.read(8)
        if len(header) != 8:
            raise ValueError("truncated SPR header")
        signature, count = struct.unpack("<II", header)
        if signature != expected_signature:
            raise ValueError("unexpected SPR signature 0x{:08X}".format(signature))
        table = handle.read(count * 4)
        if len(table) != count * 4:
            raise ValueError("truncated SPR offset table")
    offsets = [struct.unpack_from("<I", table, index * 4)[0] for index in range(count)]
    return signature, count, offsets, digest.hexdigest()


def audit(
    native_refs: list[dict[str, str]],
    crosswalk: list[dict[str, str]],
    physical_groups: list[dict[str, str]],
    physical_refs: list[dict[str, str]],
    spr_map: list[dict[str, str]],
    spr_offsets: list[int],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    group_index: dict[tuple[int, int, int], dict[str, str]] = {}
    for group in physical_groups:
        key = (
            int(group["object_index"]),
            int(group["kdat_record_index"]),
            int(group["group_marker_absolute"]) + 9,
        )
        if key in group_index:
            raise ValueError("duplicate physical group key {}".format(key))
        group_index[key] = group

    refs_by_group: dict[int, list[dict[str, str]]] = collections.defaultdict(list)
    for ref in physical_refs:
        refs_by_group[int(ref["group_id"])].append(ref)
    for rows in refs_by_group.values():
        rows.sort(key=lambda row: int(row["reference_index"]))

    native_by_thingtype: dict[tuple[str, int], list[dict[str, str]]] = collections.defaultdict(list)
    for ref in native_refs:
        native_by_thingtype[(ref["category"], int(ref["thingtype_id"]))].append(ref)
    for rows in native_by_thingtype.values():
        rows.sort(key=lambda row: int(row["reference_index"]))

    spr_index: dict[tuple[int, int], dict[str, str]] = {}
    for row in spr_map:
        key = (int(row["group_id"]), int(row["reference_index"]))
        if key in spr_index:
            raise ValueError("duplicate native-frame SPR map key {}".format(key))
        spr_index[key] = row

    match_counts = collections.Counter(row.get("match_type", "") for row in crosswalk)
    exact_rows = [row for row in crosswalk if row.get("match_type") == "EXACT_SINGLE_GROUP_MATCH"]
    missing_physical = malformed_exact = physical_tuple_mismatches = spr_map_mismatches = 0
    verified_thingtypes: set[tuple[str, int]] = set()
    unique_output_ids: set[int] = set()
    unique_parent_ids: set[int] = set()
    output: list[dict[str, Any]] = []

    for row in exact_rows:
        objects = json_int_list(row.get("matched_object_indices_json", "[]"))
        records = json_int_list(row.get("matched_kdat_record_indices_json", "[]"))
        offsets = json_int_list(row.get("matched_group_relative_offsets_json", "[]"))
        if not (len(objects) == len(records) == len(offsets) == 1):
            malformed_exact += 1
            continue
        group = group_index.get((objects[0], records[0], offsets[0]))
        if group is None:
            missing_physical += 1
            continue

        group_refs = refs_by_group.get(int(group["group_id"]), [])
        native_key = (row["category"], int(row["thingtype_id"]))
        native_rows = native_by_thingtype.get(native_key, [])
        if len(group_refs) != len(native_rows) or len(group_refs) != int(row["native_ref_count"]):
            physical_tuple_mismatches += 1
            continue

        group_tuples = [
            (int(ref["kidx_index"]), int(ref["field_a_raw"]), int(ref["field_b_raw"]))
            for ref in group_refs
        ]
        native_tuples = [
            (int(ref["kidx"]), int(ref["a"]), int(ref["b"]))
            for ref in native_rows
        ]
        if group_tuples != native_tuples:
            physical_tuple_mismatches += 1
            continue

        sprite_rows: list[dict[str, str]] = []
        for ref in group_refs:
            sprite_row = spr_index.get((int(group["group_id"]), int(ref["reference_index"])))
            if sprite_row is None:
                spr_map_mismatches += 1
                sprite_rows = []
                break
            expected = (
                int(ref["kidx_index"]), int(ref["field_a_raw"]),
                int(ref["field_b_raw"]), int(ref["native_sprite_id"]),
            )
            actual = (
                int(sprite_row["kidx_index"]), int(sprite_row["field_a_raw"]),
                int(sprite_row["field_b_raw"]), int(sprite_row["native_parent_sprite_id"]),
            )
            if actual != expected:
                spr_map_mismatches += 1
                sprite_rows = []
                break
            output_id = int(sprite_row["output_sprite_id"])
            if not 1 <= output_id <= len(spr_offsets):
                spr_map_mismatches += 1
                sprite_rows = []
                break
            sprite_rows.append(sprite_row)
        if len(sprite_rows) != len(group_refs):
            continue

        verified_thingtypes.add(native_key)
        for ref, sprite_row in zip(group_refs, sprite_rows):
            parent_id = int(ref["native_sprite_id"])
            output_id = int(sprite_row["output_sprite_id"])
            unique_parent_ids.add(parent_id)
            unique_output_ids.add(output_id)
            output.append({
                "category": row["category"],
                "thingtype_id": row["thingtype_id"],
                "group_id": group["group_id"],
                "group_object_index": group["object_index"],
                "kdat_record_index": group["kdat_record_index"],
                "group_index_in_segment": group["group_index_in_segment"],
                "group_marker_absolute": group["group_marker_absolute"],
                "reference_index": ref["reference_index"],
                "kidx": ref["kidx_index"],
                "a": ref["field_a_raw"],
                "b": ref["field_b_raw"],
                "native_parent_sprite_id": parent_id,
                "output_sprite_id": output_id,
                "spr_record_present": str(spr_offsets[output_id - 1] != 0).lower(),
                "parent_shard": ref["parent_shard"],
                "parent_ordinal": ref["parent_ordinal"],
                "parent_width": ref["parent_width"],
                "parent_height": ref["parent_height"],
                "parent_compressed_size": ref["parent_compressed_size"],
                "destination_x": sprite_row["destination_x"],
                "destination_y": sprite_row["destination_y"],
                "blit_width": sprite_row["blit_width"],
                "blit_height": sprite_row["blit_height"],
                "mapping_scope": sprite_row["mapping_scope"],
            })

    summary = {
        "status": "PASS" if not (malformed_exact or physical_tuple_mismatches or spr_map_mismatches) else "REVIEW_REQUIRED",
        "crosswalk_thingtypes": len(crosswalk),
        "native_reference_records": len(native_refs),
        "physical_group_rows": len(physical_groups),
        "physical_reference_rows": len(physical_refs),
        "native_frame_spr_map_rows": len(spr_map),
        "spr_sprite_count": len(spr_offsets),
        "match_type_counts": dict(sorted(match_counts.items())),
        "exact_single_group_matches": len(exact_rows),
        "exact_matches_missing_from_physical_export": missing_physical,
        "malformed_exact_match_rows": malformed_exact,
        "physical_reference_tuple_mismatches": physical_tuple_mismatches,
        "spr_map_reference_mismatches": spr_map_mismatches,
        "verified_thingtypes": len(verified_thingtypes),
        "verified_reference_rows": len(output),
        "unique_kdat_groups": len({int(row["group_id"]) for row in output}),
        "unique_native_parent_sprite_ids": len(unique_parent_ids),
        "unique_output_sprite_ids": len(unique_output_ids),
        "unique_output_sprite_ids_nonblank": len({int(row["output_sprite_id"]) for row in output if row["spr_record_present"] == "true"}),
        "unique_output_sprite_ids_blank": len({int(row["output_sprite_id"]) for row in output if row["spr_record_present"] == "false"}),
        "verified_category_counts": dict(sorted(collections.Counter(key[0] for key in verified_thingtypes).items())),
        "shared_groups_by_thingtype": {
            str(group_id): sorted({int(row["thingtype_id"]) for row in output if int(row["group_id"]) == group_id})
            for group_id in sorted({int(row["group_id"]) for row in output})
            if len({row["thingtype_id"] for row in output if int(row["group_id"]) == group_id}) > 1
        },
        "physical_group_join_key": "object_index + kdat_record_index + (group_marker_absolute + 9 == refs_absolute_start)",
        "reference_validation": "ordered exact equality of (KIDX, A, B) across native vector, physical KDAT refs and native-frame SPR map; native parent sprite IDs also agree",
        "interpretation_limits": [
            "Only EXACT_SINGLE_GROUP_MATCH rows with a physical export row are considered; ambiguous and no-match rows are excluded.",
            "The output maps native ThingType references to output_sprite_id values in this partial native-frame SPR.",
            "A zero SPR offset is preserved as a blank sprite record; it is not silently discarded.",
            "The output is a partial ThingType-to-SPR crosswalk, not a complete DAT or final client-ready asset pair.",
            "Pixel details listed as unverified by the source SPR report remain open.",
        ],
    }
    return summary, output


def self_test() -> None:
    native = [{"category": "Item", "thingtype_id": "100", "reference_index": "0", "kidx": "50", "a": "2", "b": "3"}]
    crosswalk = [{
        "category": "Item", "thingtype_id": "100", "match_type": "EXACT_SINGLE_GROUP_MATCH",
        "matched_object_indices_json": "[7]", "matched_kdat_record_indices_json": "[6]",
        "matched_group_relative_offsets_json": "[109]", "native_ref_count": "1",
    }]
    groups = [{"object_index": "7", "kdat_record_index": "6", "group_marker_absolute": "100", "group_id": "1", "group_index_in_segment": "0"}]
    refs = [{
        "group_id": "1", "reference_index": "0", "kidx_index": "50", "field_a_raw": "2", "field_b_raw": "3",
        "native_sprite_id": "500", "parent_shard": "1", "parent_ordinal": "2", "parent_width": "32",
        "parent_height": "32", "parent_compressed_size": "100",
    }]
    spr_map = [{
        "group_id": "1", "reference_index": "0", "kidx_index": "50", "field_a_raw": "2", "field_b_raw": "3",
        "native_parent_sprite_id": "500", "output_sprite_id": "1", "destination_x": "2", "destination_y": "3",
        "blit_width": "30", "blit_height": "29", "mapping_scope": "TEST",
    }]
    summary, rows = audit(native, crosswalk, groups, refs, spr_map, [12])
    if summary["status"] != "PASS" or summary["verified_thingtypes"] != 1 or rows[0]["output_sprite_id"] != 1:
        raise AssertionError("exact native ThingType to SPR ID self-test failed")
    bad_map = [dict(spr_map[0], field_b_raw="9")]
    bad_summary, bad_rows = audit(native, crosswalk, groups, refs, bad_map, [12])
    if bad_summary["spr_map_reference_mismatches"] != 1 or bad_rows:
        raise AssertionError("SPR map tuple mismatch rejection self-test failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-refs", type=Path, default=DEFAULT_NATIVE_REFS)
    parser.add_argument("--crosswalk", type=Path, default=DEFAULT_CROSSWALK)
    parser.add_argument("--physical-groups", type=Path, default=DEFAULT_GROUPS)
    parser.add_argument("--physical-refs", type=Path, default=DEFAULT_PHYSICAL_REFS)
    parser.add_argument("--spr-map", type=Path, default=DEFAULT_SPR_MAP)
    parser.add_argument("--spr-file", type=Path, default=DEFAULT_SPR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print(json.dumps({"status": "PASS", "self_test": "native ThingType to native-frame SPR ID crosswalk"}, indent=2))
        return 0

    signature, sprite_count, offsets, spr_sha256 = read_spr_offsets(args.spr_file)
    summary, rows = audit(
        read_csv(args.native_refs), read_csv(args.crosswalk),
        read_csv(args.physical_groups), read_csv(args.physical_refs),
        read_csv(args.spr_map), offsets,
    )
    summary["spr_signature"] = "0x{:08X}".format(signature)
    summary["spr_sha256"] = spr_sha256
    args.output_dir.mkdir(parents=True, exist_ok=True)
    summary_path = args.output_dir / "partial_thingtype_native_frame_spr_summary.json"
    csv_path = args.output_dir / "partial_thingtype_to_native_frame_spr_id_crosswalk.csv"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({
        "status": summary["status"],
        "summary": str(summary_path),
        "crosswalk_csv": str(csv_path),
        "verified_thingtypes": summary["verified_thingtypes"],
        "verified_reference_rows": summary["verified_reference_rows"],
        "unique_output_sprite_ids": summary["unique_output_sprite_ids"],
        "unique_output_sprite_ids_nonblank": summary["unique_output_sprite_ids_nonblank"],
        "unique_output_sprite_ids_blank": summary["unique_output_sprite_ids_blank"],
        "exact_matches_missing_from_physical_export": summary["exact_matches_missing_from_physical_export"],
        "physical_reference_tuple_mismatches": summary["physical_reference_tuple_mismatches"],
        "spr_map_reference_mismatches": summary["spr_map_reference_mismatches"],
    }, indent=2))
    return 0 if summary["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
