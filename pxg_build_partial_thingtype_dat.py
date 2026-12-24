#!/usr/bin/env python3
"""Build a structurally valid static 10.98 DAT for verified partial Item ThingTypes."""
from __future__ import annotations

import argparse
import collections
import csv
import json
import struct
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_CROSSWALK = ROOT / "Saidas/pxg_partial_thingtype_native_frame_spr_crosswalk_20261224/partial_thingtype_to_native_frame_spr_id_crosswalk.csv"
DEFAULT_ATTRIBUTES = ROOT / "Saidas/pxg_kdat_attribute_suffixes_20261223.csv"
DEFAULT_OUTPUT_DIR = ROOT / "Saidas/pxg_partial_thingtype_dat_20261224"
FIRST_ITEM_ID = 100
LAST_ITEM_ID = 7010
DAT_SIGNATURE = 1098


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def target_serialized_attribute_id(attribute: dict[str, Any]) -> int:
    raw_id = int(attribute["raw_serialized_id"])
    # thing_attr_id is an internal enum ID, not the serialized DAT byte.
    # The raw NoMoveAnimation case is the one observed remap to serialized ID 253.
    return 253 if raw_id == 16 else raw_id


def encode_attribute_payload(attribute: dict[str, Any]) -> str:
    payload_bytes = int(attribute.get("payload_bytes", 0))
    value = attribute.get("value")
    if isinstance(value, dict):
        name = str(value.get("name", "")).encode("utf-8")
        expected = 12 + len(name)
        if payload_bytes != expected:
            raise ValueError("Market attribute payload length does not match its name")
        return (
            struct.pack(
                "<HHHH", int(value["category"]), int(value["trade_as"]),
                int(value["show_as"]), len(name),
            ) + name + struct.pack("<HH", int(value["restrict_vocation"]), int(value["required_level"]))
        ).hex()
    if payload_bytes == 0:
        if value is not None:
            raise ValueError("attribute with zero payload has a value")
        return ""
    if payload_bytes == 2:
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFFFF:
            raise ValueError("2-byte attribute value is not U16")
        return struct.pack("<H", value).hex()
    if payload_bytes == 4:
        if isinstance(value, list) and len(value) == 2:
            if any(isinstance(x, bool) or not isinstance(x, int) or not 0 <= x <= 0xFFFF for x in value):
                raise ValueError("4-byte attribute pair contains a non-U16 value")
            return struct.pack("<HH", value[0], value[1]).hex()
        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 0xFFFFFFFF:
            return struct.pack("<I", value).hex()
        raise ValueError("4-byte attribute value is not a U16 pair or U32")
    raise ValueError("unsupported recognized attribute payload size {}".format(payload_bytes))


def build_document(
    crosswalk_rows: list[dict[str, str]],
    attribute_rows: list[dict[str, str]],
    first_item_id: int = FIRST_ITEM_ID,
    last_item_id: int = LAST_ITEM_ID,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    attrs_by_group = {int(row["group_id"]): row for row in attribute_rows}
    refs_by_type: dict[int, list[dict[str, str]]] = collections.defaultdict(list)
    for row in crosswalk_rows:
        if row.get("category") != "Item":
            raise ValueError("partial DAT builder only accepts Item ThingTypes")
        refs_by_type[int(row["thingtype_id"])].append(row)
    for rows in refs_by_type.values():
        rows.sort(key=lambda row: int(row["reference_index"]))

    items: list[dict[str, Any]] = []
    item_audit: list[dict[str, Any]] = []
    all_crosswalk_thingtype_ids = set(refs_by_type)
    mapped_ids = {tid for tid in all_crosswalk_thingtype_ids if first_item_id <= tid <= last_item_id}
    out_of_range_ids = sorted(all_crosswalk_thingtype_ids - mapped_ids)
    in_range_crosswalk_rows = [row for row in crosswalk_rows if first_item_id <= int(row["thingtype_id"]) <= last_item_id]
    attribute_id_counts: collections.Counter[int] = collections.Counter()
    attribute_status_counts: collections.Counter[str] = collections.Counter()
    phase0_reference_count = 0
    static_multiphase_count = 0
    blank_static_reference_count = 0
    unique_static_sprite_ids: set[int] = set()

    for thingtype_id in range(first_item_id, last_item_id + 1):
        rows = refs_by_type.get(thingtype_id)
        if not rows:
            items.append({
                "id": thingtype_id,
                "attributes": [],
                "frame_groups": [{
                    "width": 1, "height": 1, "layers": 1,
                    "pattern_x": 1, "pattern_y": 1, "pattern_z": 1,
                    "phases": 1, "sprite_ids": [0],
                }],
            })
            item_audit.append({
                "thingtype_id": thingtype_id,
                "status": "PLACEHOLDER_UNMAPPED",
                "group_id": "",
                "dat_phases": 0,
                "static_sprite_count": 1,
                "attribute_count": 0,
                "attribute_parse_status": "not_applicable",
            })
            continue

        group_ids = {int(row["group_id"]) for row in rows}
        if len(group_ids) != 1:
            raise ValueError("ThingType {} maps to multiple physical groups".format(thingtype_id))
        group_id = next(iter(group_ids))
        first = rows[0]
        invariant_fields = (
            "width", "height", "dat_layers", "dat_pattern_x", "dat_pattern_y",
            "dat_pattern_z", "dat_phases", "reference_count",
        )
        for row in rows:
            if any(row[field] != first[field] for field in invariant_fields):
                raise ValueError("ThingType {} has inconsistent frame-group metadata".format(thingtype_id))

        original_phases = int(first["dat_phases"])
        phase0 = [row for row in rows if int(row["phase_index"]) == 0]
        expected_static_count = (
            int(first["width"]) * int(first["height"]) * int(first["dat_layers"])
            * int(first["dat_pattern_x"]) * int(first["dat_pattern_y"]) * int(first["dat_pattern_z"])
        )
        if len(phase0) != expected_static_count:
            raise ValueError(
                "ThingType {} phase-0 refs {} != expected {}".format(
                    thingtype_id, len(phase0), expected_static_count
                )
            )
        sprite_ids = [int(row["output_sprite_id"]) for row in phase0]
        if len(set(int(row["reference_index"]) for row in phase0)) != len(phase0):
            raise ValueError("ThingType {} has duplicate phase-0 reference indices".format(thingtype_id))
        phase0_reference_count += len(sprite_ids)
        if original_phases > 1:
            static_multiphase_count += 1
        for row, sprite_id in zip(phase0, sprite_ids):
            unique_static_sprite_ids.add(sprite_id)
            if row["spr_record_present"] != "true":
                blank_static_reference_count += 1

        attribute_source = attrs_by_group.get(group_id)
        if attribute_source is None:
            attributes: list[dict[str, Any]] = []
            parse_status = "missing_attribute_audit_row"
            attribute_status_counts[parse_status] += 1
        else:
            raw_attributes = json.loads(attribute_source.get("whole_gap_attributes_json", "[]"))
            attributes = []
            for raw in raw_attributes:
                attr_id = target_serialized_attribute_id(raw)
                payload_hex = encode_attribute_payload(raw)
                attributes.append({"id": attr_id, "payload_hex": payload_hex})
                attribute_id_counts[attr_id] += 1
            parse_status = attribute_source.get("whole_gap_stop_kind", "unknown")
            attribute_status_counts[parse_status] += 1

        frame_group: dict[str, Any] = {
            "width": int(first["width"]),
            "height": int(first["height"]),
            "layers": int(first["dat_layers"]),
            "pattern_x": int(first["dat_pattern_x"]),
            "pattern_y": int(first["dat_pattern_y"]),
            "pattern_z": int(first["dat_pattern_z"]),
            # Static DAT deliberately retains only phase zero; no Animator is guessed.
            "phases": 1,
            "sprite_ids": sprite_ids,
        }
        if frame_group["width"] > 1 or frame_group["height"] > 1:
            frame_group["real_size"] = int(first["real_size"])
        items.append({"id": thingtype_id, "attributes": attributes, "frame_groups": [frame_group]})
        item_audit.append({
            "thingtype_id": thingtype_id,
            "status": "MAPPED_STATIC_PHASE_ZERO",
            "group_id": group_id,
            "dat_phases": original_phases,
            "static_sprite_count": len(sprite_ids),
            "attribute_count": len(attributes),
            "attribute_parse_status": parse_status,
        })

    document = {
        "signature": DAT_SIGNATURE,
        "items": items,
        "creatures": [],
        "effects": [],
        "missiles": [],
    }
    summary = {
        "status": "READY_FOR_WRITER_VALIDATION",
        "dat_signature": DAT_SIGNATURE,
        "first_item_id": first_item_id,
        "last_item_id": last_item_id,
        "item_records": len(items),
        "mapped_item_thingtypes": len(mapped_ids),
        "crosswalk_item_thingtypes_all_ranges": len(all_crosswalk_thingtype_ids),
        "crosswalk_item_thingtypes_outside_emitted_range": len(out_of_range_ids),
        "crosswalk_out_of_range_thingtype_id_min": min(out_of_range_ids) if out_of_range_ids else None,
        "crosswalk_out_of_range_thingtype_id_max": max(out_of_range_ids) if out_of_range_ids else None,
        "placeholder_item_records": len(items) - len(mapped_ids),
        "static_phase_zero_reference_count": phase0_reference_count,
        "unique_static_output_sprite_ids": len(unique_static_sprite_ids),
        "blank_static_sprite_reference_count": blank_static_reference_count,
        "mapped_multiphase_items_rendered_static": static_multiphase_count,
        "full_crosswalk_reference_rows": len(crosswalk_rows),
        "emitted_range_crosswalk_reference_rows": len(in_range_crosswalk_rows),
        "out_of_range_crosswalk_reference_rows": len(crosswalk_rows) - len(in_range_crosswalk_rows),
        "recognized_attribute_count": sum(attribute_id_counts.values()),
        "recognized_attribute_id_counts": dict(sorted(attribute_id_counts.items())),
        "attribute_parse_status_counts": dict(sorted(attribute_status_counts.items())),
        "attribute_serialization_policy": "Use raw_serialized_id as the 10.98 serialized ID, except raw 16 maps to 253 (NoMoveAnimation). thing_attr_id is an internal enum ID and is not written.",
        "attribute_policy": "Emit only recognized 10.98 standard attributes from each group's parsed prefix; opaque PXG extension tails are omitted.",
        "animation_policy": "Static phase-zero snapshot only. For groups with phases > 1, retain only phase_index=0 and write phases=1; no Animator fields are guessed.",
        "placeholder_policy": "Unmapped Item IDs receive an empty 1x1 frame group referencing sprite ID 0 so the DAT ID range remains contiguous.",
        "limitations": [
            "This is a partial static Item DAT, not the complete PXG DAT.",
            "Unmapped Item IDs are placeholders and will render blank.",
            "Multi-phase groups are reduced to phase zero; animation is intentionally omitted.",
            "Opaque PXG metadata tails and any standard attributes beyond the parsed prefix are not serialized.",
            "Creature, Effect and Missile ThingTypes are not included.",
            "The DAT must be paired with the native-frame SPR artifact from the same build run.",
        ],
    }
    return document, summary, item_audit


def self_test() -> None:
    sample = [{
        "category": "Item", "thingtype_id": "100", "group_id": "1", "reference_index": "0",
        "width": "1", "height": "1", "real_size": "", "dat_layers": "1",
        "dat_pattern_x": "1", "dat_pattern_y": "1", "dat_pattern_z": "1", "dat_phases": "2",
        "reference_count": "2", "phase_index": "0", "output_sprite_id": "42", "spr_record_present": "true",
    }, {
        "category": "Item", "thingtype_id": "100", "group_id": "1", "reference_index": "1",
        "width": "1", "height": "1", "real_size": "", "dat_layers": "1",
        "dat_pattern_x": "1", "dat_pattern_y": "1", "dat_pattern_z": "1", "dat_phases": "2",
        "reference_count": "2", "phase_index": "1", "output_sprite_id": "43", "spr_record_present": "true",
    }]
    sample.append({
        "category": "Item", "thingtype_id": "8000", "group_id": "2", "reference_index": "0",
        "width": "1", "height": "1", "real_size": "", "dat_layers": "1",
        "dat_pattern_x": "1", "dat_pattern_y": "1", "dat_pattern_z": "1", "dat_phases": "1",
        "reference_count": "1", "phase_index": "0", "output_sprite_id": "99", "spr_record_present": "true",
    })
    attr = [{"group_id": "1", "whole_gap_attributes_json": '[{"raw_serialized_id":0,"thing_attr_id":0,"value":100,"payload_bytes":2}]', "whole_gap_stop_kind": "end_of_gap"}]
    document, summary, audit = build_document(sample, attr, 100, 101)
    item = document["items"][0]
    if item["frame_groups"][0]["phases"] != 1 or item["frame_groups"][0]["sprite_ids"] != [42]:
        raise AssertionError("static phase-zero selection self-test failed")
    if item["attributes"] != [{"id": 0, "payload_hex": "6400"}]:
        raise AssertionError("attribute payload encoding self-test failed")
    if [target_serialized_attribute_id({"raw_serialized_id": value}) for value in (16, 34, 35, 254)] != [253, 34, 35, 254]:
        raise AssertionError("KDAT raw to serialized attribute ID mapping self-test failed")
    if summary["placeholder_item_records"] != 1 or audit[1]["status"] != "PLACEHOLDER_UNMAPPED":
        raise AssertionError("contiguous placeholder self-test failed")
    if summary["mapped_item_thingtypes"] != 1 or summary["crosswalk_item_thingtypes_all_ranges"] != 2:
        raise AssertionError("emitted-range mapped ThingType count self-test failed")
    if summary["crosswalk_item_thingtypes_outside_emitted_range"] != 1 or summary["out_of_range_crosswalk_reference_rows"] != 1:
        raise AssertionError("out-of-range crosswalk accounting self-test failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--crosswalk", type=Path, default=DEFAULT_CROSSWALK)
    parser.add_argument("--attribute-suffixes", type=Path, default=DEFAULT_ATTRIBUTES)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--first-item-id", type=int, default=FIRST_ITEM_ID)
    parser.add_argument("--last-item-id", type=int, default=LAST_ITEM_ID)
    parser.add_argument("--json-only", action="store_true", help="Write JSON/audit only; skip binary DAT writer import")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print(json.dumps({"status": "PASS", "self_test": "partial static ThingType DAT input"}, indent=2))
        return 0

    document, summary, item_audit = build_document(
        read_csv(args.crosswalk), read_csv(args.attribute_suffixes),
        args.first_item_id, args.last_item_id,
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.output_dir / "partial_thingtype_dat_input.json"
    audit_path = args.output_dir / "partial_thingtype_dat_item_audit.csv"
    summary_path = args.output_dir / "partial_thingtype_dat_summary.json"
    dat_path = args.output_dir / "things.dat"
    json_path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    with audit_path.open("w", newline="", encoding="utf-8") as handle:
        fields = list(item_audit[0]) if item_audit else ["thingtype_id", "status", "group_id", "dat_phases", "static_sprite_count", "attribute_count", "attribute_parse_status"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(item_audit)

    if not args.json_only:
        import pxg_write_redemption_1098_dat as dat_writer
        data = dat_writer.serialize_dat(document)
        validation = dat_writer.validate_dat_bytes(data)
        dat_path.write_bytes(data)
        summary["writer_validation"] = validation
        summary["dat_file_size"] = len(data)
        summary["status"] = "PASS" if validation.get("status") == "PASS" else "REVIEW_REQUIRED"
    else:
        summary["status"] = "JSON_READY_BINARY_NOT_BUILT"
    summary["json_input"] = str(json_path)
    summary["item_audit"] = str(audit_path)
    if not args.json_only:
        summary["dat_output"] = str(dat_path)
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": summary["status"],
        "item_records": summary["item_records"],
        "mapped_item_thingtypes": summary["mapped_item_thingtypes"],
        "placeholder_item_records": summary["placeholder_item_records"],
        "static_phase_zero_reference_count": summary["static_phase_zero_reference_count"],
        "recognized_attribute_count": summary["recognized_attribute_count"],
        "output_dir": str(args.output_dir),
        "dat_file_size": summary.get("dat_file_size"),
    }, indent=2))
    return 0 if summary["status"] in ("PASS", "JSON_READY_BINARY_NOT_BUILT") else 1


if __name__ == "__main__":
    raise SystemExit(main())
