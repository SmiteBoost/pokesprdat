#!/usr/bin/env python3
"""Export every structurally valid KDAT group with low/high KIDX namespaces split.

This is a parallel audit export. It does not replace or overwrite the legacy
physical sprite-reference CSVs.
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from pxg_export_corrected_kdat_sprite_refs import (
    KDAT_PATH, SEGMENTS_PATH, KIDX_PATH, SHARD_AUDIT_PATH,
    read_segments, read_native_id_prefix, read_sprite_parents, write_csv,
)
from pxg_route_mixed_kdat_group_refs import KDAT_OBJECT_KIDX_LIMIT

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "Saidas/pxg_mixed_kdat_export_20261225"


def classify_reference(kidx: int, parents: dict, object_indices: set[int]):
    if 0 <= kidx < KDAT_OBJECT_KIDX_LIMIT:
        return "low_kdat_object", None, kidx in object_indices
    parent = parents.get(kidx)
    return "high_sprite", parent, False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        object_indices = {0, 1, 3}
        parents = {2967: {"native_sprite_id": 10}}
        routed = [
            classify_reference(3, parents, object_indices),
            classify_reference(2967, parents, object_indices),
            classify_reference(2, parents, object_indices),
        ]
        assert [item[0] for item in routed] == [
            "low_kdat_object", "high_sprite", "low_kdat_object"
        ]
        assert routed[0][2] is True and routed[2][2] is False
        assert routed[1][1]["native_sprite_id"] == 10
        assert classify_reference(2968, parents, object_indices)[1] is None
        print("PASS: mixed KDAT routing, reference order, low-target presence and unresolved high-parent detection")
        return 0

    kdat = KDAT_PATH.read_bytes()
    if len(kdat) != 5_702_099:
        raise ValueError("Unexpected KDAT byte length {}".format(len(kdat)))
    prefix = read_native_id_prefix(SHARD_AUDIT_PATH)
    segments = read_segments(SEGMENTS_PATH)
    parents = read_sprite_parents(KIDX_PATH, prefix)
    object_indices = {int(segment["object"]) for segment in segments}

    object_rows: list[dict[str, object]] = []
    sprite_rows: list[dict[str, object]] = []
    manifest_rows: list[dict[str, object]] = []
    counts = Counter()
    group_id = total_refs = 0
    rejected_cardinality = rejected_bounds = rejected_high_parent = 0
    unresolved_low_target_refs = 0
    unresolved_low_target_indices: Counter[int] = Counter()
    for segment in segments:
        start, end = int(segment["start"]), int(segment["end"])
        if start < 0 or end > len(kdat) or end <= start:
            raise ValueError("Invalid segment byte bounds")
        marker = start
        group_index = 0
        while marker + 9 < end:
            if kdat[marker:marker + 2] != b"\xff\xff":
                marker += 1
                continue
            width, height = kdat[marker + 2], kdat[marker + 3]
            nonunit = width > 1 or height > 1
            descriptor_length = 8 if nonunit else 7
            descriptor = kdat[marker + 2:marker + 2 + descriptor_length]
            if len(descriptor) != descriptor_length:
                marker += 1
                continue
            tail = descriptor[3:8] if nonunit else descriptor[2:7]
            layers, pattern_x, pattern_y, pattern_z, phases = tail
            ref_count = width * height * layers * pattern_x * pattern_y * pattern_z * phases
            if ref_count < 1 or ref_count > 4096:
                rejected_cardinality += 1
                marker += 1
                continue
            refs_start = marker + 2 + descriptor_length
            refs_end = refs_start + ref_count * 8
            if refs_end > end:
                rejected_bounds += 1
                marker += 1
                continue

            tuples = []
            low_count = high_count = 0
            missing_high = []
            for index, pos in enumerate(range(refs_start, refs_end, 8)):
                kidx = int.from_bytes(kdat[pos:pos + 4], "little")
                a = int.from_bytes(kdat[pos + 4:pos + 6], "little")
                b = int.from_bytes(kdat[pos + 6:pos + 8], "little")
                namespace, parent, target_present = classify_reference(
                    kidx, parents, object_indices
                )
                if namespace == "high_sprite" and parent is None:
                    missing_high.append(kidx)
                tuples.append((index, kidx, a, b, namespace, parent, target_present))
                low_count += namespace == "low_kdat_object"
                high_count += namespace == "high_sprite"
            if missing_high:
                rejected_high_parent += 1
                marker += 1
                continue

            group_id += 1
            group_kind = "mixed" if low_count and high_count else ("low_only" if low_count else "high_only")
            counts[group_kind] += 1
            total_refs += ref_count
            unresolved_group_targets = sum(
                1 for item in tuples
                if item[4] == "low_kdat_object" and not item[6]
            )
            unresolved_low_target_refs += unresolved_group_targets
            for item in tuples:
                if item[4] == "low_kdat_object" and not item[6]:
                    unresolved_low_target_indices[item[1]] += 1
            manifest_rows.append({
                "group_id": group_id,
                "object_index": segment["object"],
                "kdat_record_index": segment["record"],
                "group_index_in_segment": group_index,
                "group_marker_offset": marker - start,
                "width": width, "height": height,
                "layers": layers, "pattern_x": pattern_x,
                "pattern_y": pattern_y, "pattern_z": pattern_z,
                "animation_phases": phases,
                "reference_count": ref_count,
                "low_kdat_object_ref_count": low_count,
                "high_sprite_ref_count": high_count,
                "unresolved_low_target_ref_count": unresolved_group_targets,
                "namespace_class": group_kind,
                "all_high_parents_resolved": 1,
            })
            for index, kidx, a, b, namespace, parent, target_present in tuples:
                common = {
                    "group_id": group_id,
                    "object_index": segment["object"],
                    "kdat_record_index": segment["record"],
                    "group_marker_offset": marker - start,
                    "reference_count": ref_count,
                    "reference_index": index,
                    "kidx_index": kidx,
                    "field_a_raw": a,
                    "field_b_raw": b,
                }
                if namespace == "low_kdat_object":
                    object_rows.append({
                        **common,
                        "target_object_index": kidx,
                        "target_segment_present": int(target_present),
                    })
                else:
                    sprite_rows.append({
                        **common,
                        "native_sprite_id": parent["native_sprite_id"],
                        "parent_shard": parent["shard"],
                        "parent_ordinal": parent["ordinal"],
                        "parent_width": parent["width"],
                        "parent_height": parent["height"],
                        "parent_compressed_size": parent["compressed_size"],
                        "parent_delta_payload": parent["delta"],
                        "parent_pointer_range": parent["pointer_range"],
                    })
            marker = refs_end
            group_index += 1

    if group_id == 0 or total_refs != len(object_rows) + len(sprite_rows):
        raise ValueError("Mixed export reference conservation failed")
    if sum(counts.values()) != group_id:
        raise ValueError("Mixed export group conservation failed")
    OUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUT / "kdat_object_edges.csv", object_rows)
    write_csv(OUT / "physical_sprite_refs.csv", sprite_rows)
    write_csv(OUT / "group_manifest.csv", manifest_rows)
    report = [
        "# Parallel mixed KDAT namespace export",
        "",
        "- This export is additive and does not overwrite legacy physical CSVs.",
        "- Low namespace boundary used: KIDX 0..{} (exclusive upper bound {}).".format(
            KDAT_OBJECT_KIDX_LIMIT - 1, KDAT_OBJECT_KIDX_LIMIT
        ),
        "- Accepted groups: {:,}".format(group_id),
        "- Preserved reference tuples: {:,}".format(total_refs),
        "- Low KDAT object edges: {:,}".format(len(object_rows)),
        "- High SPR parent references: {:,}".format(len(sprite_rows)),
        "- Group classes: {}".format(dict(counts)),
        "- Rejected cardinality candidates: {:,}".format(rejected_cardinality),
        "- Rejected truncated/bounds candidates: {:,}".format(rejected_bounds),
        "- Rejected groups with unresolved high SPR parents: {:,}".format(rejected_high_parent),
        "- Low-KIDX references whose target has no KDAT object segment: {:,}".format(unresolved_low_target_refs),
        "- Distinct unresolved low target indices: {}".format(dict(sorted(unresolved_low_target_indices.items()))),
        "- Reference conservation: {} + {} = {}".format(len(object_rows), len(sprite_rows), total_refs),
        "",
        "The low-KIDX target is an object index candidate, not a final sprite ID. target_segment_present=0 means the index is absent from the KDAT object-segment table and must remain unresolved; it is not silently discarded. High-KIDX references retain their validated outer SPR parent. Original group IDs and reference_index values are shared across outputs.",
        "",
        "This is an analysis export only; it does not prove recursive low-object closure or build a final DAT/SPR pair.",
    ]
    (OUT / "README.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
