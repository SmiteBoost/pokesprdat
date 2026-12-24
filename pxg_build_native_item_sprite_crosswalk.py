#!/usr/bin/env python3
"""Map exact native Item KIDX/A/B sequences to reconstructed 10.98 SPR IDs.

Inputs are the partial native ThingType/KDAT crosswalk and the native-frame
builder's reference-to-output-sprite map. Only exact single-group native
matches are considered. The physical group is matched by the same canonical
ASCII tuple sequence used by pxg_crosswalk_native_thingtypes_to_kdat_groups.py.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def signature(rows: list[dict[str, Any]]) -> str:
    ordered = sorted(rows, key=lambda row: int(row["reference_index"]))
    indices = [int(row["reference_index"]) for row in ordered]
    if indices != list(range(len(ordered))):
        raise ValueError("reference indices are not contiguous from zero")
    raw = ";".join(
        "{},{},{}".format(
            int(row["kidx_index"]),
            int(row["field_a_raw"]),
            int(row["field_b_raw"]),
        )
        for row in ordered
    ).encode("ascii")
    return hashlib.sha256(raw).hexdigest()


def build(
    native_path: Path,
    frame_path: Path,
    output_path: Path,
    summary_path: Path,
) -> dict[str, Any]:
    native_rows = read_csv(native_path)
    frame_rows = read_csv(frame_path)
    max_output_sprite_id = max(int(row["output_sprite_id"]) for row in frame_rows)
    by_group: dict[int, list[dict[str, str]]] = defaultdict(list)
    for row in frame_rows:
        by_group[int(row["group_id"])].append(row)

    hash_to_groups: dict[str, list[tuple[int, list[dict[str, str]]]]] = defaultdict(list)
    for group_id, rows in by_group.items():
        ordered = sorted(rows, key=lambda row: int(row["reference_index"]))
        if not ordered:
            raise ValueError("empty physical group {}".format(group_id))
        expected_count = int(ordered[0]["group_reference_count"])
        if len(ordered) != expected_count:
            raise ValueError(
                "group {} has {} rows, expected {}".format(
                    group_id, len(ordered), expected_count
                )
            )
        if any(int(row["group_reference_count"]) != expected_count for row in ordered):
            raise ValueError("group {} has inconsistent reference counts".format(group_id))
        hash_to_groups[signature(ordered)].append((group_id, ordered))

    output: list[dict[str, Any]] = []
    exact_native_count = 0
    missing_physical: list[int] = []
    ambiguous_physical: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    used_group_ids: Counter[int] = Counter()
    used_sprite_ids: set[int] = set()
    duplicate_canvas_refs = 0
    phase_counts: Counter[int] = Counter()

    for native in native_rows:
        if (
            native.get("category") != "Item"
            or native.get("match_type") != "EXACT_SINGLE_GROUP_MATCH"
        ):
            continue
        exact_native_count += 1
        thingtype_id = int(native["thingtype_id"])
        digest = native["native_reference_sha256"]
        matches = hash_to_groups.get(digest, [])
        if not matches:
            missing_physical.append(thingtype_id)
            continue
        if len(matches) != 1:
            ambiguous_physical.append({
                "thingtype_id": thingtype_id,
                "physical_group_ids": [group_id for group_id, _ in matches],
            })
            continue

        group_id, ordered = matches[0]
        if len(ordered) != int(native["native_ref_count"]):
            rejected.append({
                "thingtype_id": thingtype_id,
                "reason": "reference_count_mismatch",
                "physical_group_id": group_id,
            })
            continue
        if signature(ordered) != digest:
            rejected.append({
                "thingtype_id": thingtype_id,
                "reason": "tuple_sequence_mismatch",
                "physical_group_id": group_id,
            })
            continue
        if any(int(row["kidx_index"]) < 2967 for row in ordered):
            rejected.append({
                "thingtype_id": thingtype_id,
                "reason": "low_kidx_in_physical_group",
                "physical_group_id": group_id,
            })
            continue

        for index, row in enumerate(ordered):
            sprite_id = int(row["output_sprite_id"])
            if not 1 <= sprite_id <= max_output_sprite_id:
                raise ValueError(
                    "ThingType {} references output sprite {} outside 1..{}".format(
                        thingtype_id, sprite_id, max_output_sprite_id
                    )
                )
            if int(row["reference_index"]) != index:
                raise ValueError("non-contiguous frame order in group {}".format(group_id))
            used_sprite_ids.add(sprite_id)
            duplicate_canvas_refs += int(row.get("is_duplicate_canvas", "false").lower() == "true")
            output.append({
                "category": "Item",
                "thingtype_id": thingtype_id,
                "native_frame_index": index,
                "output_sprite_id": sprite_id,
                "native_parent_sprite_id": int(row["native_parent_sprite_id"]),
                "kidx_index": int(row["kidx_index"]),
                "field_a_raw": int(row["field_a_raw"]),
                "field_b_raw": int(row["field_b_raw"]),
                "a_signed": int(row["a_signed"]),
                "b_signed": int(row["b_signed"]),
                "pattern_z": int(row["pattern_z"]),
                "pattern_y": int(row["pattern_y"]),
                "pattern_x": int(row["pattern_x"]),
                "layer": int(row["layer"]),
                "phase": int(row["phase"]),
                "physical_group_id": group_id,
                "group_reference_index": index,
                "group_reference_count": len(ordered),
                "kdat_object_index": int(row["object_index"]),
                "kdat_record_index": int(row["kdat_record_index"]),
                "group_marker_offset": int(row["group_marker_offset"]),
                "canvas_sha256": row.get("canvas_sha256", ""),
                "is_duplicate_canvas": row.get("is_duplicate_canvas", ""),
                "native_reference_sha256": digest,
            })
        used_group_ids[group_id] += 1
        phase_counts[int(native["animation_phases"])] += 1

    output.sort(key=lambda row: (row["thingtype_id"], row["native_frame_index"]))
    if not output:
        raise ValueError("no verified native Item sprite references were produced")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=list(output[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(output)

    thingtype_ids = sorted({row["thingtype_id"] for row in output})
    summary = {
        "status": (
            "PASS"
            if not rejected and not ambiguous_physical
            else "INCOMPLETE_WITH_REJECTIONS"
        ),
        "native_crosswalk_rows": len(native_rows),
        "native_exact_single_group_matches": exact_native_count,
        "verified_thingtype_count": len(thingtype_ids),
        "verified_thingtype_id_min": min(thingtype_ids),
        "verified_thingtype_id_max": max(thingtype_ids),
        "unique_physical_group_count": len(used_group_ids),
        "native_thingtypes_reusing_a_physical_group": sum(
            count - 1 for count in used_group_ids.values() if count > 1
        ),
        "physical_group_reuse_distribution": dict(
            sorted(Counter(used_group_ids.values()).items())
        ),
        "exact_native_matches_missing_from_physical_export": len(missing_physical),
        "ambiguous_physical_group_matches": len(ambiguous_physical),
        "rejected_matches": len(rejected),
        "verified_frame_reference_rows": len(output),
        "unique_output_sprite_ids_used": len(used_sprite_ids),
        "output_sprite_id_min": min(used_sprite_ids),
        "output_sprite_id_max": max(used_sprite_ids),
        "source_native_frame_spr_sprite_count": max_output_sprite_id,
        "canvas_dedup_metadata_available": all("is_duplicate_canvas" in row for row in frame_rows),
        "references_reusing_an_existing_rgba_canvas": (
            duplicate_canvas_refs if all("is_duplicate_canvas" in row for row in frame_rows) else None
        ),
        "animation_phase_count_distribution": dict(sorted(phase_counts.items())),
        "missing_thingtype_ids": missing_physical,
        "ambiguous_physical_matches": ambiguous_physical,
        "rejected": rejected,
        "constraints": [
            "Only Item rows labeled EXACT_SINGLE_GROUP_MATCH are considered.",
            "The canonical ordered KIDX/A/B tuple sequence is matched to a unique physical frame group.",
            "The sequence hash is recomputed; reference count and contiguous reference order are checked.",
            "All matched references use KIDX >= 2967.",
            "Output sprite IDs are 1-based IDs from the supplied native-frame SPR map; its maximum ID is read from that map.",
            "A physical group may be reused by multiple native ThingTypes only when each has the same exact tuple sequence.",
            "This is a partial Item sprite-reference crosswalk, not a complete DAT or final SPR/DAT pair.",
        ],
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def self_test() -> None:
    import tempfile

    rows = [
        {
            "reference_index": "0", "kidx_index": "3000",
            "field_a_raw": "1", "field_b_raw": "2",
        },
        {
            "reference_index": "1", "kidx_index": "3001",
            "field_a_raw": "3", "field_b_raw": "4",
        },
    ]
    expected = hashlib.sha256(b"3000,1,2;3001,3,4").hexdigest()
    if signature(rows) != expected:
        raise AssertionError("canonical tuple signature self-test failed")
    if signature(list(reversed(rows))) != expected:
        raise AssertionError("tuple ordering self-test failed")
    broken = [dict(rows[0]), dict(rows[1])]
    broken[1]["reference_index"] = "2"
    try:
        signature(broken)
    except ValueError:
        pass
    else:
        raise AssertionError("non-contiguous frame index was accepted")
    print("native Item to Redemption SPR crosswalk self-test: PASS")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-crosswalk", type=Path)
    parser.add_argument("--native-frame-map", type=Path)
    parser.add_argument("--output-csv", type=Path)
    parser.add_argument("--summary-json", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    required = (
        args.native_crosswalk, args.native_frame_map,
        args.output_csv, args.summary_json,
    )
    if any(value is None for value in required):
        parser.error(
            "supply --native-crosswalk, --native-frame-map, --output-csv and --summary-json"
        )
    print(json.dumps(build(*required), indent=2))


if __name__ == "__main__":
    main()
