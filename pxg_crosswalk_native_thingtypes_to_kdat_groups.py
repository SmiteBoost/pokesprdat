#!/usr/bin/env python3
"""Crosswalk native ThingTypes to KDAT frame groups by exact KIDX/A/B vectors."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def as_int(value: Any) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def parse_sprite_entries(value: str) -> tuple[tuple[int, int, int], ...]:
    entries: list[tuple[int, int, int]] = []
    for token in (value or "").split(";"):
        token = token.strip()
        if not token:
            continue
        if ":" not in token:
            raise ValueError("invalid KDAT sprite entry: {}".format(token))
        kidx_text, offset_text = token.split(":", 1)
        offsets = offset_text.split(",")
        if len(offsets) != 2:
            raise ValueError("invalid A/B pair: {}".format(token))
        entries.append((int(kidx_text), int(offsets[0]), int(offsets[1])))
    return tuple(entries)


def parse_native_entries(value: str) -> tuple[tuple[int, int, int], ...]:
    records = json.loads(value or "[]")
    if not isinstance(records, list):
        raise ValueError("native frame-reference JSON must be a list")
    entries: list[tuple[int, int, int]] = []
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("native frame-reference entry must be an object")
        entries.append((
            int(record["kidx"]),
            int(record["a"]),
            int(record["b"]),
        ))
    return tuple(entries)


def signature_hash(entries: tuple[tuple[int, int, int], ...]) -> str:
    raw = ";".join("{},{},{}".format(*entry) for entry in entries).encode("ascii")
    return hashlib.sha256(raw).hexdigest()


def load_group_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            entries = parse_sprite_entries(row.get("sprite_entries", ""))
            row["_entries"] = entries
            field_sources = {
                "object_index": row.get("object_index"),
                "kdat_record_index": row.get("kdat_record_index"),
                "group_index": row.get("group_index") or row.get("kdat_record_index"),
                "group_relative_offset": (
                    row.get("group_relative_offset")
                    or row.get("refs_absolute_start")
                    or row.get("absolute_marker")
                ),
                "width": row.get("width"),
                "height": row.get("height"),
                "layers": row.get("layers"),
                "pattern_x": row.get("pattern_x"),
                "pattern_y": row.get("pattern_y"),
                "pattern_z": row.get("pattern_z"),
                "phases": row.get("phases") or row.get("animation_phases"),
                "sprite_count": (
                    row.get("sprite_count") or row.get("sprite_reference_count")
                ),
            }
            for field, value in field_sources.items():
                row["_" + field] = as_int(value)
            rows.append(row)
    return rows


def crosswalk_rows(
    native_rows: list[dict[str, Any]],
    group_rows: list[dict[str, Any]],
    candidate_map: dict[int, dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    single_index: dict[tuple[tuple[int, int, int], ...], list[dict[str, Any]]] = defaultdict(list)
    groups_by_object: dict[int, list[dict[str, Any]]] = defaultdict(list)

    for group in group_rows:
        entries = group["_entries"]
        single_index[entries].append(group)
        object_index = group.get("_object_index")
        if object_index is not None:
            groups_by_object[object_index].append(group)

    concat_index: dict[tuple[tuple[int, int, int], ...], list[list[dict[str, Any]]]] = defaultdict(list)
    for object_index, groups in groups_by_object.items():
        ordered = sorted(
            groups,
            key=lambda row: (
                row.get("_group_relative_offset")
                if row.get("_group_relative_offset") is not None
                else 2**63,
                row.get("_group_index")
                if row.get("_group_index") is not None
                else 2**31,
            ),
        )
        combined = tuple(
            entry for group in ordered for entry in group["_entries"]
        )
        concat_index[combined].append(ordered)

    output: list[dict[str, Any]] = []
    type_count = 0
    skipped = 0
    native_reference_total = 0

    for native in native_rows:
        category = native.get("category", "")
        thingtype_id = as_int(native.get("thingtype_id"))
        raw_entries = native.get("frame_ref_records_json", "")
        try:
            entries = parse_native_entries(raw_entries)
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            skipped += 1
            continue

        ref_count = as_int(native.get("frame_ref_count"))
        truncated = str(native.get("frame_ref_vector_truncated", "")).lower() in ("true", "1")
        count_match = str(
            native.get("frame_ref_count_matches_pattern_product", "")
        ).lower() in ("true", "1")
        if ref_count is None or truncated or not count_match or len(entries) != ref_count:
            skipped += 1
            continue

        type_count += 1
        native_reference_total += len(entries)
        single_matches = single_index.get(entries, [])
        concat_matches = concat_index.get(entries, [])
        match_type = "NO_EXACT_MATCH"
        selected_groups: list[dict[str, Any]] = []

        if single_matches:
            metadata_matches = [
                group for group in single_matches
                if (
                    as_int(native.get("layers")) == group.get("_pattern_x")
                    and as_int(native.get("pattern_x")) == group.get("_pattern_y")
                    and as_int(native.get("pattern_y")) == group.get("_pattern_z")
                    and as_int(native.get("pattern_z")) == group.get("_phases")
                    and as_int(native.get("animation_phases")) == group.get("_layers")
                    and len(entries) == group.get("_sprite_count")
                )
            ]
            if len(metadata_matches) == 1:
                selected_groups = metadata_matches
                match_type = "EXACT_SINGLE_GROUP_MATCH"
            elif len(metadata_matches) > 1:
                selected_groups = metadata_matches
                match_type = "AMBIGUOUS_SINGLE_GROUP_MATCH"
            else:
                selected_groups = single_matches
                match_type = "EXACT_SINGLE_GROUP_VECTOR_METADATA_MISMATCH"
        elif concat_matches:
            selected_groups = [group for match in concat_matches for group in match]
            match_type = (
                "EXACT_OBJECT_CONCAT_MATCH" if len(concat_matches) == 1
                else "AMBIGUOUS_OBJECT_CONCAT_MATCH"
            )

        object_indices = sorted({
            group["_object_index"] for group in selected_groups
            if group.get("_object_index") is not None
        })
        group_indices = [
            group.get("_group_index") for group in selected_groups
        ]
        record_indices = sorted({
            group["_kdat_record_index"] for group in selected_groups
            if group.get("_kdat_record_index") is not None
        })
        candidate_records = [
            candidate_map.get(object_index, {})
            for object_index in object_indices
        ] if candidate_map else []
        candidate_old_ids = [
            as_int(item.get("candidate_old_client_id"))
            for item in candidate_records
        ]
        candidate_new_ids = [
            as_int(item.get("candidate_new_server_id"))
            for item in candidate_records
        ]
        candidate_native_item_ids = [
            as_int(item.get("native_item_id_candidate"))
            for item in candidate_records
        ]
        candidate_statuses = [
            item.get("mapping_status", "") for item in candidate_records
        ]
        candidate_id_match = None
        if category == "Item" and any(value is not None for value in candidate_native_item_ids):
            candidate_id_match = thingtype_id in candidate_native_item_ids
        low_count = sum(1 for kidx, _, _ in entries if kidx < 2967)
        high_count = len(entries) - low_count

        output.append({
            "category": category,
            "thingtype_id": thingtype_id,
            "frame_width_u8": as_int(native.get("frame_width_u8")),
            "frame_height_u8": as_int(native.get("frame_height_u8")),
            "pattern_x": as_int(native.get("pattern_x")),
            "pattern_y": as_int(native.get("pattern_y")),
            "pattern_z": as_int(native.get("pattern_z")),
            "layers": as_int(native.get("layers")),
            "animation_phases": as_int(native.get("animation_phases")),
            "native_ref_count": len(entries),
            "native_low_kidx_candidate_count": low_count,
            "native_high_kidx_candidate_count": high_count,
            "native_reference_sha256": signature_hash(entries),
            "match_type": match_type,
            "matched_object_indices_json": json.dumps(object_indices),
            "matched_group_indices_json": json.dumps(group_indices),
            "matched_group_relative_offsets_json": json.dumps([
                group.get("_group_relative_offset") for group in selected_groups
            ]),
            "matched_kdat_record_indices_json": json.dumps(record_indices),
            "matched_group_count": len(selected_groups),
            "candidate_old_client_ids_json": json.dumps(candidate_old_ids),
            "candidate_new_server_ids_json": json.dumps(candidate_new_ids),
            "candidate_native_item_ids_json": json.dumps(candidate_native_item_ids),
            "candidate_mapping_statuses_json": json.dumps(candidate_statuses),
            "candidate_id_matches_native_thingtype": candidate_id_match,
        })

    counts = Counter(row["match_type"] for row in output)
    candidate_comparisons = [
        row for row in output
        if row["candidate_id_matches_native_thingtype"] is not None
    ]
    summary = {
        "status": "PASS",
        "native_thingtypes_considered": type_count,
        "native_thingtypes_skipped_incomplete_or_invalid": skipped,
        "native_reference_records_considered": native_reference_total,
        "kdat_group_rows": len(group_rows),
        "unique_single_group_signatures": len(single_index),
        "unique_object_concatenated_signatures": len(concat_index),
        "match_type_counts": dict(sorted(counts.items())),
        "candidate_item_id_comparison_count": len(candidate_comparisons),
        "candidate_item_id_match_count": sum(
            row["candidate_id_matches_native_thingtype"] is True
            for row in candidate_comparisons
        ),
        "candidate_item_id_mismatch_count": sum(
            row["candidate_id_matches_native_thingtype"] is False
            for row in candidate_comparisons
        ),
        "interpretation_limits": [
            "Only complete, non-truncated native vectors whose count matches the five-field product are considered.",
            "Exact KIDX/A/B sequence matches are direct crosswalk evidence; duplicate signatures remain ambiguous.",
            "Object-concatenation matches are weaker candidates because group concatenation order is inferred from physical offsets.",
            "KIDX values below 2967 and at/above 2967 are labeled candidates; native namespace dispatch is not proven.",
            "This crosswalk does not yet serialize final DAT attributes or SPR pixels.",
        ],
    }
    return summary, output


def self_test() -> None:
    native = [{
        "category": "Item",
        "thingtype_id": "100",
        "frame_width_u8": "32",
        "frame_height_u8": "32",
        "pattern_x": "2",
        "pattern_y": "1",
        "pattern_z": "1",
        "layers": "1",
        "animation_phases": "1",
        "frame_ref_count": "2",
        "frame_ref_count_matches_pattern_product": "true",
        "frame_ref_vector_truncated": "false",
        "frame_ref_records_json": '[{"kidx":100,"a":3,"b":4},{"kidx":200,"a":5,"b":6}]',
    }]
    group = {
        "_entries": ((100, 3, 4), (200, 5, 6)),
        "_object_index": 7,
        "_kdat_record_index": 4,
        "_group_index": 0,
        "_group_relative_offset": 64,
        "_pattern_x": 1,
        "_pattern_y": 2,
        "_pattern_z": 1,
        "_layers": 1,
        "_phases": 1,
        "_sprite_count": 2,
    }
    duplicate = dict(group)
    duplicate["_object_index"] = 8
    duplicate["_pattern_y"] = 1
    candidate_map = {
        7: {
            "candidate_old_client_id": "7",
            "candidate_new_server_id": "100",
            "native_item_id_candidate": "100",
            "mapping_status": "mapped",
        }
    }
    summary, rows = crosswalk_rows(native, [group, duplicate], candidate_map)
    if len(rows) != 1 or rows[0]["match_type"] != "EXACT_SINGLE_GROUP_MATCH":
        raise AssertionError("metadata-disambiguated single-group match self-test failed")
    if rows[0]["matched_object_indices_json"] != "[7]":
        raise AssertionError("matched object index disambiguation self-test failed")
    if rows[0]["matched_group_relative_offsets_json"] != "[64]":
        raise AssertionError("matched physical group offset self-test failed")
    if rows[0]["candidate_id_matches_native_thingtype"] is not True:
        raise AssertionError("candidate old/new ID comparison self-test failed")
    if summary["match_type_counts"].get("EXACT_SINGLE_GROUP_MATCH") != 1:
        raise AssertionError("match summary self-test failed")

    manifest_path = Path("Saidas/pxg_kdat_frame_group_manifest_multi_20261222.csv")
    candidate_path = Path("Saidas/pxg_kdat_native_item_id_candidate_crosswalk_20261223.csv")
    if manifest_path.is_file() and candidate_path.is_file():
        real_groups = load_group_rows(manifest_path)
        real_candidates: dict[int, dict[str, Any]] = {}
        with candidate_path.open("r", newline="", encoding="utf-8-sig") as handle:
            for candidate in csv.DictReader(handle):
                object_index = as_int(candidate.get("kidx_object_index"))
                if object_index is not None:
                    real_candidates[object_index] = candidate
        real_match = None
        for candidate_group in real_groups:
            object_index = candidate_group.get("_object_index")
            candidate = real_candidates.get(object_index)
            native_id = as_int(
                candidate.get("native_item_id_candidate") if candidate else None
            )
            if native_id is not None and candidate_group["_entries"]:
                real_match = (candidate_group, candidate, native_id)
                break
        if real_match is None:
            raise AssertionError("real KDAT manifest/candidate fixture not found")
        candidate_group, candidate, native_id = real_match
        real_entries = candidate_group["_entries"]
        real_native = [{
            "category": "Item",
            "thingtype_id": str(native_id),
            "frame_width_u8": "32",
            "frame_height_u8": "32",
            "pattern_x": str(candidate_group["_pattern_y"]),
            "pattern_y": str(candidate_group["_pattern_z"]),
            "pattern_z": str(candidate_group["_phases"]),
            "layers": str(candidate_group["_pattern_x"]),
            "animation_phases": str(candidate_group["_layers"]),
            "frame_ref_count": str(len(real_entries)),
            "frame_ref_count_matches_pattern_product": "true",
            "frame_ref_vector_truncated": "false",
            "frame_ref_records_json": json.dumps([
                {"kidx": kidx, "a": a, "b": b}
                for kidx, a, b in real_entries
            ], separators=(",", ":")),
        }]
        real_summary, real_rows = crosswalk_rows(
            real_native, [candidate_group], real_candidates
        )
        if (
            len(real_rows) != 1
            or real_rows[0]["match_type"] != "EXACT_SINGLE_GROUP_MATCH"
            or real_rows[0]["candidate_id_matches_native_thingtype"] is not True
        ):
            raise AssertionError("real manifest/candidate crosswalk self-test failed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-csv", type=Path, default=Path(
        "Saidas/pxg_thingtype_frame_reference_analysis_20261224/"
        "parser_thingtype_candidates.csv"
    ))
    parser.add_argument("--groups-csv", type=Path, default=Path(
        "Saidas/pxg_kdat_frame_group_manifest_multi_20261222.csv"
    ))
    parser.add_argument("--candidate-crosswalk-csv", type=Path, default=Path(
        "Saidas/pxg_kdat_native_item_id_candidate_crosswalk_20261223.csv"
    ))
    parser.add_argument("--output-csv", type=Path, default=Path(
        "Saidas/pxg_native_thingtype_kdat_group_crosswalk_20261224.csv"
    ))
    parser.add_argument("--summary-json", type=Path, default=Path(
        "Saidas/pxg_native_thingtype_kdat_group_crosswalk_summary_20261224.json"
    ))
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        print("native ThingType/KDAT group crosswalk self-test: PASS")
        return

    native_rows: list[dict[str, Any]] = []
    with args.native_csv.open("r", newline="", encoding="utf-8-sig") as handle:
        native_rows = list(csv.DictReader(handle))
    group_rows = load_group_rows(args.groups_csv)
    candidate_map: dict[int, dict[str, Any]] = {}
    if args.candidate_crosswalk_csv.is_file():
        with args.candidate_crosswalk_csv.open(
            "r", newline="", encoding="utf-8-sig"
        ) as handle:
            for candidate in csv.DictReader(handle):
                object_index = as_int(candidate.get("kidx_object_index"))
                if object_index is not None:
                    candidate_map[object_index] = candidate
    summary, output = crosswalk_rows(native_rows, group_rows, candidate_map)

    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    args.summary_json.parent.mkdir(parents=True, exist_ok=True)
    fields = list(output[0]) if output else [
        "category", "thingtype_id", "frame_width_u8", "frame_height_u8",
        "pattern_x", "pattern_y", "pattern_z", "layers", "animation_phases",
        "native_ref_count", "native_low_kidx_candidate_count",
        "native_high_kidx_candidate_count", "native_reference_sha256",
        "match_type", "matched_object_indices_json", "matched_group_indices_json",
        "matched_group_relative_offsets_json", "matched_kdat_record_indices_json",
        "matched_group_count",
        "candidate_old_client_ids_json", "candidate_new_server_ids_json",
        "candidate_native_item_ids_json", "candidate_mapping_statuses_json",
        "candidate_id_matches_native_thingtype",
    ]
    with args.output_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output)
    args.summary_json.write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
