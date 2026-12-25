#!/usr/bin/env python3
"""Audit native Item 383 against its parser-captured KDAT frame group."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

import pxg_build_getthingtypes_id_inventory as id_inventory
import pxg_build_thingtype_frame_reference_candidates as frame_builder
import pxg_audit_parser_group_kidx_namespaces as namespace_audit
import pxg_export_corrected_kdat_sprite_refs as sprite_export

ROOT = Path(__file__).resolve().parent
DEFAULT_SNAPSHOT = ROOT / "Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl"
DEFAULT_KDAT = ROOT / "Saidas/pxg_kdat_decrypted/things.kdat"
DEFAULT_PARSER_CROSSWALK = ROOT / "Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv"
DEFAULT_SEGMENTS = ROOT / "Saidas/pxg_kdat_object_segments.csv"
DEFAULT_ALL_SHARDS = ROOT / "Saidas/pxg_spr_full_validation_20261222.csv"
DEFAULT_KIDX_MAP = ROOT / "Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv"
DEFAULT_PHYSICAL_REFS = ROOT / "Saidas/pxg_kdat_physical_refs_20261223.csv"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_item383_parser_group_audit_20261225"
TARGET_ID = 383
TARGET_HIGH_KIDX = 200950


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tuples(rows: list[dict[str, Any]]) -> list[tuple[int, int, int]]:
    rows = sorted(rows, key=lambda row: int(row["reference_index"]))
    return [(int(row["kidx"]), int(row["a"]), int(row["b"])) for row in rows]


def assert_exact_tuple_sequence(
    actual: list[tuple[int, int, int]],
    expected: list[tuple[int, int, int]],
) -> None:
    if len(actual) != len(expected) or actual != expected:
        raise ValueError("Item 383 ordered KIDX/A/B sequence mismatch")


def self_test() -> None:
    expected = [(171, 0, 0), (200950, 0, 1)] * 9
    rows = [
        {"reference_index": i, "kidx": k, "a": a, "b": b}
        for i, (k, a, b) in enumerate(expected)
    ]
    assert_exact_tuple_sequence(tuples(rows), expected)

    mismatched = expected[:-1] + [(200951, 0, 1)]
    try:
        assert_exact_tuple_sequence(mismatched, expected)
    except ValueError:
        return
    raise ValueError("Item 383 mismatch self-test was not rejected")


def build_audit(args: argparse.Namespace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    inventory, snapshots, _complete, _resolver, _resolver_summary = (
        frame_builder.load_capture(args.snapshot, allow_partial=True)
    )
    inventory_rows, _ = id_inventory.build_rows(inventory)
    native_candidates, native_refs, _ = frame_builder.build_candidate_rows(
        inventory_rows, snapshots
    )
    native_candidate = [
        row for row in native_candidates
        if row["category"] == "Item" and int(row["thingtype_id"]) == TARGET_ID
    ]
    native_refs = [
        row for row in native_refs
        if row["category"] == "Item" and int(row["thingtype_id"]) == TARGET_ID
    ]
    if len(native_candidate) != 1:
        raise ValueError("Expected one native Item 383 candidate")
    candidate = native_candidate[0]
    if (
        candidate["frame_ref_vector_truncated"] != "false"
        or candidate["frame_ref_vector_error"]
        or candidate["frame_ref_count_matches_pattern_product"] != "true"
        or int(candidate["frame_ref_count"]) != 18
    ):
        raise ValueError("Native Item 383 vector is not complete")

    parser_summary, parser_groups, parser_refs = namespace_audit.audit(
        args.kdat, args.parser_crosswalk, args.segments
    )
    parser_refs = [
        row for row in parser_refs
        if row["thingtype_category"] == "Item" and int(row["thingtype_id"]) == TARGET_ID
    ]
    parser_groups = [
        row for row in parser_groups
        if row["thingtype_category"] == "Item" and int(row["thingtype_id"]) == TARGET_ID
    ]
    if len(parser_groups) != 1:
        raise ValueError("Expected one parser group for Item 383")
    group = parser_groups[0]
    parser_source = parser_refs[0]
    native_tuples = tuples(native_refs)
    parser_tuples = tuples(parser_refs)
    assert_exact_tuple_sequence(native_tuples, parser_tuples)
    if str(group["sequence"]) != "284" or int(group["group_index"]) != 0:
        raise ValueError("Unexpected parser sequence/group identity for Item 383")
    if any(
        row["source_kdat_object_index"] != parser_source["source_kdat_object_index"]
        or row["source_kdat_record_index"] != parser_source["source_kdat_record_index"]
        for row in parser_refs
    ):
        raise ValueError("Parser references disagree on their source object/record")

    native_dims = {
        "width": int(candidate["frame_width_u8"]),
        "height": int(candidate["frame_height_u8"]),
        "layers": int(candidate["dat_layers"]),
        "pattern_x": int(candidate["dat_pattern_x"]),
        "pattern_y": int(candidate["dat_pattern_y"]),
        "pattern_z": int(candidate["dat_pattern_z"]),
        "phases": int(candidate["dat_phases"]),
    }
    parser_dims = {
        key: int(group[key])
        for key in ("width", "height", "layers", "pattern_x", "pattern_y", "pattern_z", "phases")
    }
    if native_dims != parser_dims:
        raise ValueError("Item 383 native DAT dimensions differ from parser group")

    object_index = int(parser_source["source_kdat_object_index"])
    group_start = int(group["group_kdat_offset"])
    descriptor_length = 8 if native_dims["width"] > 1 or native_dims["height"] > 1 else 7
    group_end = group_start + 2 + descriptor_length + 18 * 8
    if group_end != int(group["parser_kdat_end"]):
        raise ValueError("Parser group byte end differs from parser interval end")

    segment = next(
        row for row in read_csv(args.segments)
        if int(row["kidx_object_index"]) == object_index
    )
    segment_start = int(segment["kdat_record_offset"]) + int(segment["local_start"])
    segment_end = int(segment["kdat_record_offset"]) + int(segment["local_end"])
    overlap = max(0, min(group_end, segment_end) - max(group_start, segment_start))
    if not (group_start <= segment_start < segment_end <= group_end):
        raise ValueError("Unexpected source object segment overlap")
    if overlap != int(segment["segment_length"]):
        raise ValueError("Partial-overlap byte count mismatch")

    low_values = sorted({
        k for k, _a, _b in parser_tuples
        if k < namespace_audit.KDAT_OBJECT_KIDX_LIMIT
    })
    high_values = sorted({
        k for k, _a, _b in parser_tuples
        if k >= namespace_audit.KDAT_OBJECT_KIDX_LIMIT
    })
    if low_values != list(range(171, 180)) or high_values != [TARGET_HIGH_KIDX]:
        raise ValueError("Item 383 KIDX namespace values changed")
    if int(group["low_kidx_resolved_count"]) != 9 or int(group["low_kidx_unresolved_count"]) != 0:
        raise ValueError("Not all low KIDX references resolve")

    prefix = sprite_export.read_native_id_prefix(args.all_shards)
    parents = sprite_export.read_sprite_parents(args.kidx_map, prefix)
    parent = parents.get(TARGET_HIGH_KIDX)
    if parent is None or int(parent["native_sprite_id"]) != 200921:
        raise ValueError("KIDX 200950 did not resolve to native SPR parent 200921")
    physical_high = [
        row for row in read_csv(args.physical_refs)
        if int(row["kidx_index"]) == TARGET_HIGH_KIDX
    ]
    if not physical_high or {int(row["native_sprite_id"]) for row in physical_high} != {200921}:
        raise ValueError("Corrected physical export disagrees on KIDX 200950")
    if any(
        int(row["parent_shard"]) != int(parent["shard"])
        or int(row["parent_ordinal"]) != int(parent["ordinal"])
        for row in physical_high
    ):
        raise ValueError("Physical KIDX 200950 rows disagree on outer parent")

    rows = []
    for index, ((kidx, field_a, field_b), parser_ref) in enumerate(zip(native_tuples, parser_refs)):
        rows.append({
            "reference_index": index,
            "native_kidx": kidx,
            "native_a": field_a,
            "native_b": field_b,
            "parser_kidx": int(parser_ref["kidx"]),
            "parser_namespace": parser_ref["namespace"],
            "low_kidx_resolved": parser_ref["low_kidx_resolved"],
            "target_kdat_object_index": parser_ref["target_kdat_object_index"],
            "native_sprite_parent_id": 200921 if kidx == TARGET_HIGH_KIDX else "",
        })

    summary = {
        "status": "PASS",
        "thingtype": {"category": "Item", "native_thingtype_id": TARGET_ID},
        "native_reference_count": len(native_tuples),
        "parser_reference_count": len(parser_tuples),
        "ordered_kidx_a_b_sequence_exact": native_tuples == parser_tuples,
        "native_dimensions_after_validated_permutation": native_dims,
        "parser_group_dimensions": parser_dims,
        "dimensions_exact": native_dims == parser_dims,
        "parser": {
            "sequence": str(group["sequence"]),
            "segment_mapping_status": group["segment_mapping_status"],
            "source_object_index": object_index,
            "source_record_index": int(parser_source["source_kdat_record_index"]),
            "interval_start": int(group["parser_kdat_start"]),
            "interval_end": int(group["parser_kdat_end"]),
            "group_start": group_start,
            "group_end": group_end,
            "group_relative_offset": int(group["group_offset_in_interval"]),
            "group_length": group_end - group_start,
        },
        "source_object_segment": {
            "object_index": object_index,
            "start": segment_start,
            "end": segment_end,
            "length": int(segment["segment_length"]),
            "overlap_bytes": overlap,
        },
        "low_kdat_object_kidx": {
            "values": low_values,
            "resolved_count": int(group["low_kidx_resolved_count"]),
            "unresolved_count": int(group["low_kidx_unresolved_count"]),
        },
        "high_spr_parent_kidx": {
            "values": high_values,
            "native_sprite_parent_id": int(parent["native_sprite_id"]),
            "shard": int(parent["shard"]),
            "outer_ordinal": int(parent["ordinal"]),
            "width": int(parent["width"]),
            "height": int(parent["height"]),
            "compressed_size": int(parent["compressed_size"]),
            "kidx_delta": int(parent["delta"]),
            "pointer_range": parent["pointer_range"],
            "physical_export_occurrences": len(physical_high),
            "final_redemption_sprite_id_proven": False,
        },
        "source_hashes": {
            "snapshot": file_sha256(args.snapshot),
            "kdat": file_sha256(args.kdat),
            "parser_crosswalk": file_sha256(args.parser_crosswalk),
            "object_segments": file_sha256(args.segments),
            "all_shards_audit": file_sha256(args.all_shards),
            "kidx_map": file_sha256(args.kidx_map),
            "physical_refs": file_sha256(args.physical_refs),
        },
        "parser_group_audit_status": parser_summary["status"],
        "limitations": [
            "The match proves native Item 383 to parser KDAT interval/group structure, not NewServerId or final Redemption Item identity.",
            "Low KIDX values 171..179 resolve to KDAT object segments; recursive renderer expansion remains unproven.",
            "KIDX 200950 maps to native outer SPR parent 200921, not a final Redemption SPR ID.",
            "The 7x32 parent still requires native blitter composition and correct A/B placement.",
            "The parser group is only partially overlapped by source object segment 18; strict object-segment ownership is not proven.",
            "The complete ThingType pointer snapshot remains partial; only Item 383's target vector is complete."
        ],
    }
    return summary, rows


def write_outputs(output_dir: Path, summary: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    with (output_dir / "item383_native_parser_reference_match.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    parent = summary["high_spr_parent_kidx"]
    report = [
        "# Item 383: exact native frame vector to parser KDAT group",
        "",
        "Status: PASS",
        "",
        "- Native ThingType: Item / ID 383.",
        "- Native frame references: 18.",
        "- Parser group: sequence 284, group 0.",
        "- Ordered KIDX/A/B tuples: 18/18 identical.",
        "- DAT dimensions after validated field permutation: exact match.",
        "- Parser group byte span: [{},{}) ({} bytes).".format(
            summary["parser"]["group_start"], summary["parser"]["group_end"],
            summary["parser"]["group_length"],
        ),
        "",
        "| Index | KIDX | A | B | Namespace / target |",
        "|---:|---:|---:|---:|---|",
    ]
    for row in rows:
        target = (
            "KDAT object {}".format(row["target_kdat_object_index"])
            if row["parser_namespace"] == "low_kdat_object"
            else "native SPR parent 200921"
        )
        report.append("| {} | {} | {} | {} | {} |".format(
            row["reference_index"], row["native_kidx"], row["native_a"], row["native_b"], target
        ))
    report.extend([
        "",
        "## Dimensions",
        "",
        "| Field | Native after permutation | Parser group |",
        "|---|---:|---:|",
    ])
    for field in ("width", "height", "layers", "pattern_x", "pattern_y", "pattern_z", "phases"):
        report.append("| {} | {} | {} |".format(
            field, summary["native_dimensions_after_validated_permutation"][field],
            summary["parser_group_dimensions"][field],
        ))
    report.extend([
        "",
        "## Namespace resolution",
        "",
        "- Low KIDX 171..179: all 9 references resolve to known KDAT object segments.",
        "- High KIDX 200950: maps to native outer SPR parent 200921.",
        "- Parent: shard {}, ordinal {}, {}x{}, compressed size {}, KIDX delta {}, pointer range {}.".format(
            parent["shard"], parent["outer_ordinal"], parent["width"], parent["height"],
            parent["compressed_size"], parent["kidx_delta"], parent["pointer_range"],
        ),
        "- Corrected physical export occurrences for KIDX 200950: {}.".format(
            parent["physical_export_occurrences"]
        ),
        "- Parent 200921 is not a proven final Redemption SPR ID.",
        "",
        "## Why the strict object-segment crosswalk can say NO_EXACT_MATCH",
        "",
        "Parser sequence {} spans [{},{}) and is marked partial_overlap from source object {} / record {}. The parser group occupies [{},{}) ({} bytes), while the source object segment occupies [{},{}) ({} bytes). The segment covers only part of the parser group, so it cannot establish ownership of the complete group. This does not contradict the exact native-to-parser-interval match.".format(
            summary["parser"]["sequence"], summary["parser"]["interval_start"],
            summary["parser"]["interval_end"], summary["parser"]["source_object_index"],
            summary["parser"]["source_record_index"], summary["parser"]["group_start"],
            summary["parser"]["group_end"], summary["parser"]["group_length"],
            summary["source_object_segment"]["start"], summary["source_object_segment"]["end"],
            summary["source_object_segment"]["length"],
        ),
        "",
        "## Reproduction",
        "",
        "    py pxg_audit_item383_parser_group_exact_match.py --self-test",
        "    py pxg_audit_item383_parser_group_exact_match.py",
        "",
        "Input SHA-256 values are recorded in summary.json.",
        "",
        "## Limits",
        "",
        "- This is not a ThingType ID to NewServerId mapping.",
        "- Recursive rendering of low KDAT objects 171..179 remains unproven.",
        "- Parent 200921 is not a final Redemption sprite; pixel decoding, A/B composition and final SPR serialization remain open.",
        "- No production DAT/SPR or production crosswalk is changed.",
        "",
    ])
    (output_dir / "report.md").write_text("\n".join(report), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    parser.add_argument("--kdat", type=Path, default=DEFAULT_KDAT)
    parser.add_argument("--parser-crosswalk", type=Path, default=DEFAULT_PARSER_CROSSWALK)
    parser.add_argument("--segments", type=Path, default=DEFAULT_SEGMENTS)
    parser.add_argument("--all-shards", type=Path, default=DEFAULT_ALL_SHARDS)
    parser.add_argument("--kidx-map", type=Path, default=DEFAULT_KIDX_MAP)
    parser.add_argument("--physical-refs", type=Path, default=DEFAULT_PHYSICAL_REFS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("PASS: Item 383 parser KDAT exact-match self-test")
        return 0
    summary, rows = build_audit(args)
    write_outputs(args.output_dir, summary, rows)
    print(json.dumps({
        "status": summary["status"],
        "tuple_match": summary["ordered_kidx_a_b_sequence_exact"],
        "dimensions_exact": summary["dimensions_exact"],
        "native_sprite_parent_for_200950": summary["high_spr_parent_kidx"]["native_sprite_parent_id"],
        "low_kidx_resolved": summary["low_kdat_object_kidx"]["resolved_count"],
        "output_dir": str(args.output_dir),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
