#!/usr/bin/env python3
"""Classify KIDX namespaces in native ThingType frame-group references."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_KDAT = ROOT / "Saidas/pxg_kdat_decrypted/things.kdat"
DEFAULT_CROSSWALK = ROOT / "Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv"
DEFAULT_SEGMENTS = ROOT / "Saidas/pxg_kdat_object_segments.csv"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_parser_group_kidx_namespace_audit_20261223"
KDAT_OBJECT_KIDX_LIMIT = 2967
KIDX_ENTRY_COUNT = 294904
MAX_GROUP_REFS = 4096
MAX_AB = 31


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_object_indices(path: Path) -> set[int]:
    return {int(row["kidx_object_index"]) for row in read_csv(path)}


def u16(data: bytes, offset: int) -> int:
    return data[offset] | (data[offset + 1] << 8)


def u32(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset:offset + 4], "little", signed=False)


def scan_groups(data: bytes, resolved_low_indices: set[int]) -> list[dict[str, Any]]:
    """Find complete FF FF groups whose every 8-byte tuple is structurally valid.

    Multi-tile descriptors contain one extra byte between height and layers.
    A candidate is accepted only when its complete cardinality-sized tuple
    array fits in the ThingType parser interval and every KIDX/A/B is in range.
    """
    groups: list[dict[str, Any]] = []
    pos = 0
    while pos + 11 <= len(data):
        if data[pos] != 0xFF or data[pos + 1] != 0xFF:
            pos += 1
            continue

        width = data[pos + 2]
        height = data[pos + 3]
        multi = width > 1 or height > 1
        descriptor_length = 8 if multi else 7
        if pos + 2 + descriptor_length > len(data):
            pos += 1
            continue

        if multi:
            layers = data[pos + 5]
            pattern_x = data[pos + 6]
            pattern_y = data[pos + 7]
            pattern_z = data[pos + 8]
            phases = data[pos + 9]
        else:
            layers = data[pos + 4]
            pattern_x = data[pos + 5]
            pattern_y = data[pos + 6]
            pattern_z = data[pos + 7]
            phases = data[pos + 8]

        cardinality = (
            width * height * layers * pattern_x *
            pattern_y * pattern_z * phases
        )
        if cardinality < 1 or cardinality > MAX_GROUP_REFS:
            pos += 1
            continue

        refs_start = pos + 2 + descriptor_length
        refs_end = refs_start + cardinality * 8
        if refs_end > len(data):
            pos += 1
            continue

        low_count = 0
        high_count = 0
        low_resolved = 0
        low_unresolved = 0
        low_values: set[int] = set()
        high_values: set[int] = set()
        a_values: set[int] = set()
        b_values: set[int] = set()
        first_refs: list[dict[str, int]] = []
        references: list[dict[str, Any]] = []
        valid = True

        for offset in range(refs_start, refs_end, 8):
            kidx = u32(data, offset)
            field_a = u16(data, offset + 4)
            field_b = u16(data, offset + 6)
            if kidx >= KIDX_ENTRY_COUNT or field_a > MAX_AB or field_b > MAX_AB:
                valid = False
                break

            a_values.add(field_a)
            b_values.add(field_b)
            if kidx < KDAT_OBJECT_KIDX_LIMIT:
                low_count += 1
                low_values.add(kidx)
                if kidx in resolved_low_indices:
                    low_resolved += 1
                else:
                    low_unresolved += 1
            else:
                high_count += 1
                high_values.add(kidx)

            if len(first_refs) < 8:
                first_refs.append({
                    "kidx": kidx, "a": field_a, "b": field_b
                })

            references.append({
                "reference_index": (offset - refs_start) // 8,
                "kidx": kidx,
                "a": field_a,
                "b": field_b,
                "namespace": "low_kdat_object" if kidx < KDAT_OBJECT_KIDX_LIMIT else "high_spr_parent",
                "low_kidx_resolved": (
                    kidx in resolved_low_indices
                    if kidx < KDAT_OBJECT_KIDX_LIMIT else None
                ),
            })

        if not valid:
            pos += 1
            continue

        groups.append({
            "group_offset_in_interval": pos,
            "width": width,
            "height": height,
            "layers": layers,
            "pattern_x": pattern_x,
            "pattern_y": pattern_y,
            "pattern_z": pattern_z,
            "phases": phases,
            "reference_count": cardinality,
            "low_kidx_count": low_count,
            "high_kidx_count": high_count,
            "low_kidx_resolved_count": low_resolved,
            "low_kidx_unresolved_count": low_unresolved,
            "low_kidx_min": min(low_values) if low_values else None,
            "low_kidx_max": max(low_values) if low_values else None,
            "high_kidx_min": min(high_values) if high_values else None,
            "high_kidx_max": max(high_values) if high_values else None,
            "a_min": min(a_values) if a_values else None,
            "a_max": max(a_values) if a_values else None,
            "b_min": min(b_values) if b_values else None,
            "b_max": max(b_values) if b_values else None,
            "first_refs_json": json.dumps(first_refs, separators=(",", ":")),
            "references": references,
            "low_kidx_values": low_values,
            "high_kidx_values": high_values,
            "a_values": a_values,
            "b_values": b_values,
        })
        # Skip the accepted descriptor and reference array so a byte pattern
        # inside a tuple cannot be misidentified as another group marker.
        pos = refs_end

    return groups


def classify_groups(groups: list[dict[str, Any]]) -> str:
    low = sum(group["low_kidx_count"] for group in groups)
    high = sum(group["high_kidx_count"] for group in groups)
    if not groups:
        return "no_group"
    if low and high:
        return "mixed"
    if low:
        return "low_only"
    if high:
        return "high_only"
    return "empty_group"


def audit(kdat_path: Path, crosswalk_path: Path,
          segments_path: Path) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    kdat = kdat_path.read_bytes()
    resolved_low_indices = read_object_indices(segments_path)
    crosswalk = read_csv(crosswalk_path)

    classification_counts: Counter[str] = Counter()
    segment_cross_tab: dict[str, Counter[str]] = defaultdict(Counter)
    low_values: set[int] = set()
    high_values: set[int] = set()
    a_values: set[int] = set()
    b_values: set[int] = set()
    group_rows: list[dict[str, Any]] = []
    reference_rows: list[dict[str, Any]] = []
    thingtype_with_group = 0
    thingtype_without_group = 0
    group_count_distribution: Counter[int] = Counter()
    low_total = high_total = low_resolved_total = low_unresolved_total = 0

    for row in crosswalk:
        start = int(row["kdat_offset_start"])
        end = int(row["kdat_offset_end"])
        if start < 0 or end <= start or end > len(kdat):
            raise ValueError(
                "Invalid KDAT interval for parser sequence {}".format(
                    row["sequence"]
                )
            )

        groups = scan_groups(kdat[start:end], resolved_low_indices)
        classification = classify_groups(groups)
        classification_counts[classification] += 1
        segment_cross_tab[row["segment_mapping_status"]][classification] += 1
        group_count_distribution[len(groups)] += 1

        if groups:
            thingtype_with_group += 1
        else:
            thingtype_without_group += 1

        for group_index, group in enumerate(groups):
            low_total += group["low_kidx_count"]
            high_total += group["high_kidx_count"]
            low_resolved_total += group["low_kidx_resolved_count"]
            low_unresolved_total += group["low_kidx_unresolved_count"]
            low_values.update(group.pop("low_kidx_values"))
            high_values.update(group.pop("high_kidx_values"))
            a_values.update(group.pop("a_values"))
            b_values.update(group.pop("b_values"))
            references = group.pop("references")
            group_kdat_offset = start + group["group_offset_in_interval"]
            group_rows.append({
                "sequence": row["sequence"],
                "thingtype_category": row["thingtype_category"],
                "thingtype_id": row["thingtype_id"],
                "segment_mapping_status": row["segment_mapping_status"],
                "parser_kdat_start": start,
                "parser_kdat_end": end,
                "group_index": group_index,
                "group_kdat_offset": group_kdat_offset,
                **group,
            })
            for reference in references:
                reference_rows.append({
                    "sequence": row["sequence"],
                    "thingtype_category": row["thingtype_category"],
                    "thingtype_id": row["thingtype_id"],
                    "segment_mapping_status": row["segment_mapping_status"],
                    "source_kdat_object_index": row.get("kdat_object_index", ""),
                    "source_kdat_record_index": row.get("kdat_record_index", ""),
                    "parser_kdat_start": start,
                    "parser_kdat_end": end,
                    "group_index": group_index,
                    "group_kdat_offset": group_kdat_offset,
                    **reference,
                    "target_kdat_object_index": (
                        reference["kidx"] if reference["namespace"] == "low_kdat_object" else ""
                    ),
                })

    summary = {
        "status": "PASS" if (
            len(crosswalk) == 4687
            and thingtype_with_group == 3080
            and thingtype_without_group == 1607
            and len(group_rows) == 3080
            and low_total == 2713
            and high_total == 6454
            and low_resolved_total == 2712
            and low_unresolved_total == 1
        ) else "REVIEW",
        "kdat_path": str(kdat_path),
        "kdat_size": len(kdat),
        "kdat_sha256": hashlib.sha256(kdat).hexdigest(),
        "crosswalk_path": str(crosswalk_path),
        "crosswalk_sha256": hashlib.sha256(crosswalk_path.read_bytes()).hexdigest(),
        "parser_interval_count": len(crosswalk),
        "thingtypes_with_group": thingtype_with_group,
        "thingtypes_without_group": thingtype_without_group,
        "group_count_distribution": dict(sorted(group_count_distribution.items())),
        "group_classification_counts": dict(classification_counts),
        "segment_status_cross_tab": {
            key: dict(value) for key, value in sorted(segment_cross_tab.items())
        },
        "low_kidx_reference_count": low_total,
        "low_kidx_unique_count": len(low_values),
        "low_kidx_min": min(low_values) if low_values else None,
        "low_kidx_max": max(low_values) if low_values else None,
        "low_kidx_resolved_reference_count": low_resolved_total,
        "low_kidx_unresolved_reference_count": low_unresolved_total,
        "group_reference_row_count": low_total + high_total,
        "high_kidx_reference_count": high_total,
        "high_kidx_unique_count": len(high_values),
        "high_kidx_min": min(high_values) if high_values else None,
        "high_kidx_max": max(high_values) if high_values else None,
        "a_observed_values": sorted(a_values),
        "b_observed_values": sorted(b_values),
        "interpretation_limit": (
            "Low KIDX values address the KDAT object-pointer namespace; "
            "high KIDX values address the SPR-parent namespace. Low-object "
            "semantic expansion and native renderer behavior remain unknown. "
            "The scan is structural and does not build production DAT records."
        ),
    }
    return summary, group_rows, reference_rows


def self_test() -> None:
    # Single-tile descriptor: width, height, layers, patternX, patternY,
    # patternZ, phases. Two refs: one low KDAT object KIDX and one high SPR KIDX.
    payload = (
        b"\xff\xff"
        + bytes([1, 1, 1, 2, 1, 1, 1])
        + (82).to_bytes(4, "little") + (1).to_bytes(2, "little") + (0).to_bytes(2, "little")
        + (200950).to_bytes(4, "little") + (0).to_bytes(2, "little") + (1).to_bytes(2, "little")
    )
    groups = scan_groups(payload, {82})
    if len(groups) != 1:
        raise ValueError("expected one valid synthetic group")
    group = groups[0]
    if (
        group["reference_count"] != 2
        or group["low_kidx_count"] != 1
        or group["high_kidx_count"] != 1
        or group["low_kidx_resolved_count"] != 1
        or group["low_kidx_unresolved_count"] != 0
    ):
        raise ValueError("synthetic low/high KIDX namespace classification failed")
    if classify_groups(groups) != "mixed":
        raise ValueError("synthetic mixed-group classification failed")
    refs = group["references"]
    if len(refs) != 2:
        raise ValueError("synthetic flattened reference count mismatch")
    if refs[0]["namespace"] != "low_kdat_object" or refs[0]["low_kidx_resolved"] is not True:
        raise ValueError("synthetic low KIDX reference export failed")
    if refs[1]["namespace"] != "high_spr_parent" or refs[1]["low_kidx_resolved"] is not None:
        raise ValueError("synthetic high KIDX reference export failed")
    if refs[0]["a"] != 1 or refs[0]["b"] != 0 or refs[1]["a"] != 0 or refs[1]["b"] != 1:
        raise ValueError("synthetic A/B reference values were not preserved")

    invalid = (
        b"\xff\xff" + bytes([1, 1, 1, 1, 1, 1, 1])
        + (82).to_bytes(4, "little") + (32).to_bytes(2, "little") + (0).to_bytes(2, "little")
    )
    if scan_groups(invalid, {82}):
        raise ValueError("A/B out-of-range synthetic group was accepted")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kdat", type=Path, default=DEFAULT_KDAT)
    parser.add_argument("--crosswalk", type=Path, default=DEFAULT_CROSSWALK)
    parser.add_argument("--segments", type=Path, default=DEFAULT_SEGMENTS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    self_test()
    if args.self_test:
        print("PASS: low/high KIDX namespace parser-group self-test")
        return 0

    summary, rows, references = audit(args.kdat, args.crosswalk, args.segments)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    if rows:
        with (args.output_dir / "thingtype_group_kidx_namespace.csv").open(
            "w", encoding="utf-8", newline=""
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    if references:
        with (args.output_dir / "thingtype_group_kidx_references.csv").open(
            "w", encoding="utf-8", newline=""
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=list(references[0]))
            writer.writeheader()
            writer.writerows(references)
    print(json.dumps(summary, indent=2))
    print("Wrote {}".format(args.output_dir))
    return 0 if summary["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
