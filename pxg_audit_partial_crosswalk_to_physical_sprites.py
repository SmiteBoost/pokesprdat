#!/usr/bin/env python3
"""Verify exact partial ThingType/KDAT matches against physical sprite exports."""
from __future__ import annotations

import argparse
import collections
import csv
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_NATIVE_REFS = ROOT / "Saidas/pxg_thingtype_frame_reference_partial_analysis_20261224/thingtype_frame_references.csv"
DEFAULT_CROSSWALK = ROOT / "Saidas/pxg_native_thingtype_kdat_group_crosswalk_partial_20261224.csv"
DEFAULT_GROUPS = ROOT / "Saidas/pxg_kdat_physical_groups_20261223.csv"
DEFAULT_PHYSICAL_REFS = ROOT / "Saidas/pxg_kdat_physical_refs_20261223.csv"
DEFAULT_OUTPUT_DIR = ROOT / "Saidas/pxg_partial_thingtype_physical_sprite_audit_20261224"

OUTPUT_FIELDS = [
    "category", "thingtype_id", "group_id", "group_object_index",
    "kdat_record_index", "group_index_in_segment", "group_marker_absolute",
    "reference_index", "kidx", "a", "b", "native_sprite_id",
    "parent_shard", "parent_ordinal", "parent_width", "parent_height",
    "parent_compressed_size",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def json_int_list(value: str) -> list[int]:
    raw = json.loads(value or "[]")
    if not isinstance(raw, list):
        raise ValueError("expected a JSON list")
    return [int(item) for item in raw]


def audit(
    native_refs: list[dict[str, str]],
    crosswalk: list[dict[str, str]],
    physical_groups: list[dict[str, str]],
    physical_refs: list[dict[str, str]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    group_index: dict[tuple[int, int, int], dict[str, str]] = {}
    for group in physical_groups:
        # The manifest refs_absolute_start is the 9-byte prefix after the marker.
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

    match_counts = collections.Counter(row.get("match_type", "") for row in crosswalk)
    exact_rows = [row for row in crosswalk if row.get("match_type") == "EXACT_SINGLE_GROUP_MATCH"]
    missing_physical = 0
    malformed_exact = 0
    tuple_mismatches = 0
    verified_thingtypes: set[tuple[str, int]] = set()
    unique_sprite_ids: set[int] = set()
    output: list[dict[str, Any]] = []

    for row in exact_rows:
        objects = json_int_list(row.get("matched_object_indices_json", "[]"))
        records = json_int_list(row.get("matched_kdat_record_indices_json", "[]"))
        offsets = json_int_list(row.get("matched_group_relative_offsets_json", "[]"))
        if not (len(objects) == len(records) == len(offsets) == 1):
            malformed_exact += 1
            continue
        key = (objects[0], records[0], offsets[0])
        group = group_index.get(key)
        if group is None:
            missing_physical += 1
            continue

        group_refs = refs_by_group.get(int(group["group_id"]), [])
        native_key = (row["category"], int(row["thingtype_id"]))
        native_rows = native_by_thingtype.get(native_key, [])
        if len(group_refs) != len(native_rows) or len(group_refs) != int(row["native_ref_count"]):
            tuple_mismatches += 1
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
            tuple_mismatches += 1
            continue

        verified_thingtypes.add(native_key)
        for ref in group_refs:
            sprite_id = int(ref["native_sprite_id"])
            unique_sprite_ids.add(sprite_id)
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
                "native_sprite_id": sprite_id,
                "parent_shard": ref["parent_shard"],
                "parent_ordinal": ref["parent_ordinal"],
                "parent_width": ref["parent_width"],
                "parent_height": ref["parent_height"],
                "parent_compressed_size": ref["parent_compressed_size"],
            })

    summary = {
        "status": "PASS" if tuple_mismatches == 0 and malformed_exact == 0 else "REVIEW_REQUIRED",
        "crosswalk_thingtypes": len(crosswalk),
        "native_reference_records": len(native_refs),
        "physical_group_rows": len(physical_groups),
        "physical_reference_rows": len(physical_refs),
        "match_type_counts": dict(sorted(match_counts.items())),
        "exact_single_group_matches": len(exact_rows),
        "exact_matches_missing_from_physical_export": missing_physical,
        "malformed_exact_match_rows": malformed_exact,
        "physical_reference_tuple_mismatches": tuple_mismatches,
        "verified_thingtypes": len(verified_thingtypes),
        "verified_reference_rows": len(output),
        "unique_native_sprite_ids": len(unique_sprite_ids),
        "verified_category_counts": dict(sorted(collections.Counter(k[0] for k in verified_thingtypes).items())),
        "physical_group_join_key": "object_index + kdat_record_index + (group_marker_absolute + 9 == refs_absolute_start)",
        "reference_validation": "ordered exact equality of (KIDX, A, B) for every reference in the matched group",
        "interpretation_limits": [
            "Only EXACT_SINGLE_GROUP_MATCH rows are considered; ambiguous and no-match rows are excluded.",
            "An exact native/KDAT manifest match is emitted only when its group is present in the physical export and every ordered KIDX/A/B tuple agrees.",
            "The output maps native ThingType references to native sprite IDs; it does not yet decode pixel crops or serialize a final SPR/DAT.",
            "Exact manifest matches absent from the physical export remain unresolved, not rejected.",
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
    groups = [{
        "object_index": "7", "kdat_record_index": "6", "group_marker_absolute": "100",
        "group_id": "1", "group_index_in_segment": "0",
    }]
    refs = [{
        "group_id": "1", "reference_index": "0", "kidx_index": "50",
        "field_a_raw": "2", "field_b_raw": "3", "native_sprite_id": "500",
        "parent_shard": "1", "parent_ordinal": "2", "parent_width": "32",
        "parent_height": "32", "parent_compressed_size": "100",
    }]
    summary, rows = audit(native, crosswalk, groups, refs)
    if summary["status"] != "PASS" or summary["verified_thingtypes"] != 1:
        raise AssertionError("exact physical sprite crosswalk self-test failed")
    if len(rows) != 1 or rows[0]["native_sprite_id"] != 500:
        raise AssertionError("native sprite ID export self-test failed")
    bad_refs = [dict(refs[0], field_b_raw="9")]
    bad_summary, bad_rows = audit(native, crosswalk, groups, bad_refs)
    if bad_summary["physical_reference_tuple_mismatches"] != 1 or bad_rows:
        raise AssertionError("KIDX/A/B mismatch rejection self-test failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-refs", type=Path, default=DEFAULT_NATIVE_REFS)
    parser.add_argument("--crosswalk", type=Path, default=DEFAULT_CROSSWALK)
    parser.add_argument("--physical-groups", type=Path, default=DEFAULT_GROUPS)
    parser.add_argument("--physical-refs", type=Path, default=DEFAULT_PHYSICAL_REFS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print(json.dumps({"status": "PASS", "self_test": "exact physical sprite crosswalk"}, indent=2))
        return 0

    summary, rows = audit(
        read_csv(args.native_refs), read_csv(args.crosswalk),
        read_csv(args.physical_groups), read_csv(args.physical_refs),
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    summary_path = args.output_dir / "partial_thingtype_physical_sprite_summary.json"
    csv_path = args.output_dir / "partial_thingtype_native_sprite_crosswalk.csv"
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
        "unique_native_sprite_ids": summary["unique_native_sprite_ids"],
        "exact_matches_missing_from_physical_export": summary["exact_matches_missing_from_physical_export"],
        "physical_reference_tuple_mismatches": summary["physical_reference_tuple_mismatches"],
    }, indent=2))
    return 0 if summary["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
