#!/usr/bin/env python3
"""Independently validate the partial static Item DAT against its native-frame SPR bank."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_DAT = ROOT / "Saidas/pxg_partial_thingtype_dat_20261224/things.dat"
DEFAULT_SPR = ROOT / "Saidas/redemption_1098_native_frames/things.spr"
DEFAULT_CROSSWALK = ROOT / "Saidas/pxg_partial_thingtype_native_frame_spr_crosswalk_20261224/partial_thingtype_to_native_frame_spr_id_crosswalk.csv"
DEFAULT_ITEM_AUDIT = ROOT / "Saidas/pxg_partial_thingtype_dat_20261224/partial_thingtype_dat_item_audit.csv"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_partial_thingtype_dat_20261224/partial_asset_pair_validation.json"
SPR_SIGNATURE = 0x57BBD603
FIRST_ITEM_ID = 100
LAST_ITEM_ID = 7010
NO_PAYLOAD = (set(range(46)) - {0, 8, 9, 22, 25, 26, 29, 30, 33, 34, 35}) | {101, 253, 254}
FIXED_PAYLOAD = {0: 2, 8: 2, 9: 2, 22: 4, 25: 4, 26: 2, 29: 2, 30: 2, 33: 2, 35: 2}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def read_spr(path: Path) -> tuple[int, list[int], str, int]:
    digest = hashlib.sha256()
    size = path.stat().st_size
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    with path.open("rb") as handle:
        header = handle.read(8)
        if len(header) != 8:
            raise ValueError("truncated SPR header")
        signature, count = struct.unpack("<II", header)
        if signature != SPR_SIGNATURE:
            raise ValueError("unexpected SPR signature 0x{:08X}".format(signature))
        raw = handle.read(count * 4)
        if len(raw) != count * 4:
            raise ValueError("truncated SPR offset table")
    offsets = [struct.unpack_from("<I", raw, i * 4)[0] for i in range(count)]
    return count, offsets, digest.hexdigest(), size


def read_u8(data: bytes, offset: int) -> tuple[int, int]:
    if offset + 1 > len(data):
        raise ValueError("truncated DAT while reading U8 at {}".format(offset))
    return data[offset], offset + 1


def read_u16(data: bytes, offset: int) -> tuple[int, int]:
    if offset + 2 > len(data):
        raise ValueError("truncated DAT while reading U16 at {}".format(offset))
    return struct.unpack_from("<H", data, offset)[0], offset + 2


def read_u32(data: bytes, offset: int) -> tuple[int, int]:
    if offset + 4 > len(data):
        raise ValueError("truncated DAT while reading U32 at {}".format(offset))
    return struct.unpack_from("<I", data, offset)[0], offset + 4


def skip_attribute_payload(data: bytes, offset: int, attr_id: int) -> int:
    if attr_id == 34:
        _, offset = read_u16(data, offset)
        _, offset = read_u16(data, offset)
        _, offset = read_u16(data, offset)
        name_len, offset = read_u16(data, offset)
        if offset + name_len > len(data):
            raise ValueError("truncated Market name payload")
        offset += name_len
        _, offset = read_u16(data, offset)
        _, offset = read_u16(data, offset)
        return offset
    if attr_id in FIXED_PAYLOAD:
        size = FIXED_PAYLOAD[attr_id]
    elif attr_id in NO_PAYLOAD:
        size = 0
    else:
        raise ValueError("unsupported serialized attribute ID {}".format(attr_id))
    if offset + size > len(data):
        raise ValueError("truncated attribute {} payload".format(attr_id))
    return offset + size


def parse_dat_bytes(data: bytes) -> dict:
    if len(data) < 12:
        raise ValueError("DAT header is truncated")
    signature, max_items, max_creatures, max_effects, max_missiles = struct.unpack_from("<IHHHH", data, 0)
    if signature != 1098:
        raise ValueError("unexpected DAT signature {}".format(signature))
    if (max_creatures, max_effects, max_missiles) != (0, 0, 0):
        raise ValueError("unexpected non-Item max IDs in partial DAT")
    item_count = max_items - 99 if max_items else 0
    offset = 12
    parsed_items = []
    total_refs = 0
    for item_id in range(100, max_items + 1):
        attr_count = 0
        while True:
            attr_id, offset = read_u8(data, offset)
            if attr_id == 0xFF:
                break
            offset = skip_attribute_payload(data, offset, attr_id)
            attr_count += 1
            if attr_count >= 255:
                raise ValueError("attribute stream lacks ThingLastAttr terminator for Item {}".format(item_id))
        # The 10.98 Item layout has one implicit frame group and no count byte.
        width, offset = read_u8(data, offset)
        height, offset = read_u8(data, offset)
        real_size = None
        if width > 1 or height > 1:
            real_size, offset = read_u8(data, offset)
        layers, offset = read_u8(data, offset)
        pattern_x, offset = read_u8(data, offset)
        pattern_y, offset = read_u8(data, offset)
        pattern_z, offset = read_u8(data, offset)
        phases, offset = read_u8(data, offset)
        count = width * height * layers * pattern_x * pattern_y * pattern_z * phases
        sprite_ids = []
        for _ in range(count):
            sprite_id, offset = read_u32(data, offset)
            sprite_ids.append(sprite_id)
        total_refs += len(sprite_ids)
        parsed_items.append({
            "id": item_id,
            "attribute_count": attr_count,
            "frame_groups": [{
                "width": width, "height": height, "real_size": real_size,
                "layers": layers, "pattern_x": pattern_x, "pattern_y": pattern_y,
                "pattern_z": pattern_z, "phases": phases, "sprite_ids": sprite_ids,
            }],
        })
    trailing = len(data) - offset
    if trailing != 0:
        raise ValueError("DAT has {} trailing bytes".format(trailing))
    return {
        "signature": signature,
        "max_item_id": max_items,
        "item_count": item_count,
        "items": parsed_items,
        "sprite_reference_count": total_refs,
        "parsed_bytes": offset,
        "file_size": len(data),
        "trailing_bytes": trailing,
    }


def parse_dat(path: Path) -> dict:
    return parse_dat_bytes(path.read_bytes())


def validate_pair(dat_path: Path, spr_path: Path, crosswalk_path: Path, audit_path: Path) -> dict:
    dat = parse_dat(dat_path)
    spr_count, spr_offsets, spr_sha256, spr_size = read_spr(spr_path)
    crosswalk_all = read_csv(crosswalk_path)
    crosswalk = [row for row in crosswalk_all if FIRST_ITEM_ID <= int(row["thingtype_id"]) <= LAST_ITEM_ID]
    audit = read_csv(audit_path)
    expected_rows_by_type: dict[int, list[dict[str, str]]] = collections.defaultdict(list)
    for row in crosswalk:
        if int(row["phase_index"]) == 0:
            expected_rows_by_type[int(row["thingtype_id"])].append(row)
    expected_by_type = {
        tid: [int(row["output_sprite_id"]) for row in sorted(rows, key=lambda x: int(x["reference_index"]))]
        for tid, rows in expected_rows_by_type.items()
    }
    audit_by_type = {int(row["thingtype_id"]): row for row in audit}
    mapped = placeholders = mapped_refs = blank_refs = 0
    unique_mapped_ids: set[int] = set()
    out_of_range_ids: set[int] = set()
    errors = []

    if dat["max_item_id"] != 7010 or dat["item_count"] != 6911:
        errors.append("DAT Item range/count differs from expected captured range 100..7010")
    if len(dat["items"]) != len(audit) or len(audit) != 6911:
        errors.append("DAT item count differs from the 6,911-row item audit")
    if len(crosswalk) != 3657:
        errors.append("crosswalk reference row count differs from expected 3,657")

    for item in dat["items"]:
        tid = item["id"]
        audit_row = audit_by_type.get(tid)
        if audit_row is None:
            errors.append("missing item audit row for {}".format(tid))
            continue
        if len(item["frame_groups"]) != 1:
            errors.append("Item {} does not have exactly one frame group".format(tid))
            continue
        group = item["frame_groups"][0]
        if group["phases"] != 1:
            errors.append("Item {} is not static phase one".format(tid))
        sprite_ids = group["sprite_ids"]
        if item["attribute_count"] != int(audit_row["attribute_count"]):
            errors.append("Item {} attribute count differs from item audit".format(tid))

        if audit_row["status"] == "PLACEHOLDER_UNMAPPED":
            placeholders += 1
            if sprite_ids != [0] or item["attribute_count"] != 0:
                errors.append("placeholder Item {} is not an empty sprite-0 record".format(tid))
            if (group["width"], group["height"], group["layers"], group["pattern_x"], group["pattern_y"], group["pattern_z"]) != (1, 1, 1, 1, 1, 1):
                errors.append("placeholder Item {} has unexpected frame metadata".format(tid))
            continue

        if audit_row["status"] != "MAPPED_STATIC_PHASE_ZERO":
            errors.append("unexpected item audit status for {}: {}".format(tid, audit_row["status"]))
            continue
        mapped += 1
        expected_rows = expected_rows_by_type.get(tid, [])
        expected = expected_by_type.get(tid)
        if expected is None:
            errors.append("mapped Item {} missing phase-zero crosswalk rows".format(tid))
            continue
        if sprite_ids != expected:
            errors.append("Item {} DAT sprite sequence differs from phase-zero crosswalk".format(tid))
        first_crosswalk = expected_rows[0]
        expected_frame = {
            "width": int(first_crosswalk["width"]),
            "height": int(first_crosswalk["height"]),
            "layers": int(first_crosswalk["dat_layers"]),
            "pattern_x": int(first_crosswalk["dat_pattern_x"]),
            "pattern_y": int(first_crosswalk["dat_pattern_y"]),
            "pattern_z": int(first_crosswalk["dat_pattern_z"]),
            "phases": 1,
        }
        if any(group[key] != value for key, value in expected_frame.items()):
            errors.append("Item {} DAT frame-group metadata differs from crosswalk".format(tid))
        mapped_refs += len(sprite_ids)
        for row, sprite_id in zip(expected_rows, sprite_ids):
            if sprite_id == 0:
                errors.append("mapped Item {} unexpectedly references reserved sprite 0".format(tid))
                continue
            if not 1 <= sprite_id <= spr_count:
                out_of_range_ids.add(sprite_id)
                errors.append("Item {} references out-of-range SPR ID {}".format(tid, sprite_id))
                continue
            unique_mapped_ids.add(sprite_id)
            actual_blank = spr_offsets[sprite_id - 1] == 0
            crosswalk_blank = row["spr_record_present"] == "false"
            if actual_blank != crosswalk_blank:
                errors.append("Item {} SPR blank-offset state differs from crosswalk for ID {}".format(tid, sprite_id))
            if actual_blank:
                blank_refs += 1

    blank_ids = sorted({sid for sid in unique_mapped_ids if spr_offsets[sid - 1] == 0})
    if len(expected_by_type) != mapped:
        errors.append("crosswalk mapped ThingType count differs from DAT mapped item count")
    if dat["sprite_reference_count"] != mapped_refs + placeholders:
        errors.append("DAT total sprite reference count differs from mapped + placeholder counts")

    return {
        "status": "PASS" if not errors else "FAIL",
        "dat_signature": dat["signature"],
        "dat_file_size": dat["file_size"],
        "dat_sha256": hashlib.sha256(dat_path.read_bytes()).hexdigest(),
        "dat_parsed_bytes": dat["parsed_bytes"],
        "dat_trailing_bytes": dat["trailing_bytes"],
        "dat_item_count": dat["item_count"],
        "mapped_item_thingtypes": mapped,
        "crosswalk_reference_rows_all_ranges": len(crosswalk_all),
        "crosswalk_reference_rows_emitted_range": len(crosswalk),
        "crosswalk_thingtypes_all_ranges": len({int(row["thingtype_id"]) for row in crosswalk_all}),
        "crosswalk_thingtypes_emitted_range": len(expected_by_type),
        "placeholder_item_records": placeholders,
        "dat_sprite_reference_count_including_placeholders": dat["sprite_reference_count"],
        "mapped_phase_zero_reference_count": mapped_refs,
        "unique_mapped_output_sprite_ids": len(unique_mapped_ids),
        "blank_mapped_sprite_reference_count": blank_refs,
        "blank_mapped_output_sprite_ids": blank_ids,
        "out_of_range_sprite_ids": sorted(out_of_range_ids),
        "spr_signature": "0x{:08X}".format(SPR_SIGNATURE),
        "spr_sprite_count": spr_count,
        "spr_file_size": spr_size,
        "spr_sha256": spr_sha256,
        "errors": errors,
    }


def self_test() -> None:
    header = struct.pack("<IHHHH", 1098, 100, 0, 0, 0)
    attributes = (
        bytes([0]) + struct.pack("<H", 100)
        + bytes([34]) + struct.pack("<HHHH", 1, 2, 3, 3) + b"abc" + struct.pack("<HH", 4, 5)
        + bytes([253, 255])
    )
    frame_group = bytes([1, 1, 1, 1, 1, 1, 1]) + struct.pack("<I", 123)
    parsed = parse_dat_bytes(header + attributes + frame_group)
    item = parsed["items"][0]
    if parsed["item_count"] != 1 or parsed["sprite_reference_count"] != 1:
        raise AssertionError("DAT header/reference self-test failed")
    if item["attribute_count"] != 3 or item["frame_groups"][0]["sprite_ids"] != [123]:
        raise AssertionError("DAT attribute/frame layout self-test failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dat", type=Path, default=DEFAULT_DAT)
    parser.add_argument("--spr", type=Path, default=DEFAULT_SPR)
    parser.add_argument("--crosswalk", type=Path, default=DEFAULT_CROSSWALK)
    parser.add_argument("--item-audit", type=Path, default=DEFAULT_ITEM_AUDIT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print(json.dumps({"status": "PASS", "self_test": "partial DAT/SPR pair validator"}, indent=2))
        return 0
    result = validate_pair(args.dat, args.spr, args.crosswalk, args.item_audit)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
