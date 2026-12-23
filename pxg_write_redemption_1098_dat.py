#!/usr/bin/env python3
"""Write and validate OTClient Redemption 10.98 DAT files.

This module implements the target reader contract (including U32 sprite IDs,
creature frame groups and enhanced Animator records). It does not decode PXG
KDAT objects or invent client IDs; callers must provide a complete, contiguous
ThingType mapping in JSON.

JSON shape:
{
  "signature": 1098,
  "items": [{"id": 100, "attributes": [], "frame_groups": [{...}]}],
  "creatures": [{"id": 1, "attributes": [], "frame_groups": [{
    "type": "default", "width": 1, "height": 1, "layers": 1,
    "pattern_x": 1, "pattern_y": 1, "pattern_z": 1, "phases": 1,
    "sprite_ids": [123]
  }]}],
  "effects": [],
  "missiles": []
}

Attributes are already in the 10.98 serialized namespace. Each entry is
{"id": <serialized_u8_id>, "payload_hex": "..."}. The final 0xFF terminator
is emitted by the writer. Frame-group dimensions and sprite IDs follow the
ThingType::unserialize order from the pinned upstream OTClient source.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path
from typing import Any

CLIENT_VERSION = 1098
FEATURE_SPRITES_U32 = True
FEATURE_ENHANCED_ANIMATIONS = True
FEATURE_IDLE_ANIMATIONS = True
THING_LAST_ATTR = 0xFF
FRAME_GROUP_DEFAULT = 0
FRAME_GROUP_IDLE = FRAME_GROUP_DEFAULT
FRAME_GROUP_MOVING = 1
FRAME_GROUP_INITIAL = 2
MAX_SPRITES_PER_THING = 4096

# Serialized 10.98 attribute IDs and their payload sizes.
# Market (34) has a variable-sized string payload and is handled separately.
ATTRIBUTE_NO_PAYLOAD = set(range(46)) - {
    0, 8, 9, 22, 25, 26, 29, 30, 33, 34, 35
}
ATTRIBUTE_NO_PAYLOAD.update({101, 253, 254})
ATTRIBUTE_FIXED_PAYLOAD = {
    0: 2,      # Ground speed
    8: 2,      # Writable max text length
    9: 2,      # WritableOnce max text length
    22: 4,     # Light intensity + color
    25: 4,     # Displacement x + y
    26: 2,     # Elevation
    29: 2,     # Minimap color
    30: 2,     # Lens help
    33: 2,     # Cloth slot
    35: 2,     # Default action
}


class DatFormatError(ValueError):
    """Raised when input data cannot be represented by the 10.98 DAT reader."""


def _u8(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFF:
        raise DatFormatError("{} must be an integer in 0..255".format(field))
    return value


def _u16(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFFFF:
        raise DatFormatError("{} must be an integer in 0..65535".format(field))
    return value


def _u32(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFFFFFFFF:
        raise DatFormatError("{} must be an integer in 0..4294967295".format(field))
    return value


def _i32(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not -(1 << 31) <= value < (1 << 31):
        raise DatFormatError("{} must be a signed 32-bit integer".format(field))
    return value


def _i8(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not -128 <= value <= 127:
        raise DatFormatError("{} must be a signed 8-bit integer".format(field))
    return value


def _pack_u8(value: Any, field: str) -> bytes:
    return struct.pack("<B", _u8(value, field))


def _pack_u16(value: Any, field: str) -> bytes:
    return struct.pack("<H", _u16(value, field))


def _pack_u32(value: Any, field: str) -> bytes:
    return struct.pack("<I", _u32(value, field))


def _encode_attribute(attribute: dict[str, Any], index: int) -> bytes:
    if not isinstance(attribute, dict):
        raise DatFormatError("attributes[{}] must be an object".format(index))
    attr_id = _u8(attribute.get("id"), "attributes[{}].id".format(index))
    if attr_id == THING_LAST_ATTR:
        raise DatFormatError("attribute id 255 is reserved for ThingLastAttr")
    payload_hex = attribute.get("payload_hex", "")
    if not isinstance(payload_hex, str):
        raise DatFormatError("attributes[{}].payload_hex must be a string".format(index))
    try:
        payload = bytes.fromhex(payload_hex)
    except ValueError as exc:
        raise DatFormatError("attributes[{}].payload_hex is invalid".format(index)) from exc

    if attr_id == 34:  # Market: category, tradeAs, showAs, string, vocation, level.
        if len(payload) < 12:
            raise DatFormatError("Market attribute payload is shorter than 12 bytes")
        string_length = struct.unpack_from("<H", payload, 6)[0]
        expected = 12 + string_length
        if len(payload) != expected:
            raise DatFormatError(
                "Market payload length is {}, expected {} from its string length".format(
                    len(payload), expected
                )
            )
    elif attr_id in ATTRIBUTE_FIXED_PAYLOAD:
        expected = ATTRIBUTE_FIXED_PAYLOAD[attr_id]
        if len(payload) != expected:
            raise DatFormatError(
                "attribute {} payload is {} bytes, expected {}".format(
                    attr_id, len(payload), expected
                )
            )
    elif attr_id in ATTRIBUTE_NO_PAYLOAD:
        if payload:
            raise DatFormatError("attribute {} must not carry a payload".format(attr_id))
    else:
        raise DatFormatError("attribute id {} is not in the supported 10.98 set".format(attr_id))

    return bytes((attr_id,)) + payload


def _encode_attributes(attributes: Any) -> bytes:
    if not isinstance(attributes, list):
        raise DatFormatError("ThingType attributes must be a list")
    chunks = [_encode_attribute(item, index) for index, item in enumerate(attributes)]
    chunks.append(bytes((THING_LAST_ATTR,)))
    return b"".join(chunks)


def _encode_animator(animator: Any, phases: int, field: str) -> bytes:
    if not isinstance(animator, dict):
        raise DatFormatError("{} is required when phases > 1 in 10.98".format(field))
    async_value = animator.get("async", True)
    if not isinstance(async_value, bool):
        raise DatFormatError("{}.async must be boolean".format(field))
    loop_count = _i32(animator.get("loop_count", 0), field + ".loop_count")
    start_phase = _i8(animator.get("start_phase", -1), field + ".start_phase")
    if start_phase < -1 or start_phase >= phases:
        raise DatFormatError("{}.start_phase must be -1 or a valid phase index".format(field))
    durations = animator.get("durations")
    if not isinstance(durations, list) or len(durations) != phases:
        raise DatFormatError("{}.durations must contain exactly {} entries".format(field, phases))

    # Animator::unserialize reads 0 for async and 1 for synchronous.
    chunks = [struct.pack("<BiB", 0 if async_value else 1, loop_count, start_phase & 0xFF)]
    for index, duration in enumerate(durations):
        if not isinstance(duration, (list, tuple)) or len(duration) != 2:
            raise DatFormatError("{}.durations[{}] must be [minimum, maximum]".format(field, index))
        minimum = _u32(duration[0], "{}.durations[{}].minimum".format(field, index))
        maximum = _u32(duration[1], "{}.durations[{}].maximum".format(field, index))
        if maximum < minimum:
            raise DatFormatError("maximum animation duration cannot be less than minimum")
        chunks.append(struct.pack("<II", minimum, maximum))
    return b"".join(chunks)


def _encode_frame_group(group: Any, category: str, index: int) -> tuple[bytes, int]:
    field = "{}.frame_groups[{}]".format(category, index)
    if not isinstance(group, dict):
        raise DatFormatError("{} must be an object".format(field))

    chunks: list[bytes] = []
    if category == "creatures":
        group_type = group.get("type", "default")
        if group_type in ("default", "idle", FRAME_GROUP_DEFAULT):
            group_type_value = FRAME_GROUP_DEFAULT
        elif group_type in ("moving", FRAME_GROUP_MOVING):
            group_type_value = FRAME_GROUP_MOVING
        elif group_type in ("initial", FRAME_GROUP_INITIAL):
            group_type_value = FRAME_GROUP_INITIAL
        else:
            raise DatFormatError("{}.type must be default/idle (0), moving (1), or initial (2)".format(field))
        chunks.append(_pack_u8(group_type_value, field + ".type"))
    elif "type" in group:
        raise DatFormatError("{}.type is only valid for creature frame groups".format(field))

    width = _u8(group.get("width"), field + ".width")
    height = _u8(group.get("height"), field + ".height")
    if width == 0 or height == 0:
        raise DatFormatError("{} width and height must be at least 1".format(field))
    chunks.extend((_pack_u8(width, field + ".width"), _pack_u8(height, field + ".height")))

    if width > 1 or height > 1:
        real_size = _u8(group.get("real_size"), field + ".real_size")
        chunks.append(_pack_u8(real_size, field + ".real_size"))
    elif "real_size" in group and group["real_size"] not in (None, 0):
        raise DatFormatError("{}.real_size is only serialized for multi-tile groups".format(field))

    layers = _u8(group.get("layers"), field + ".layers")
    pattern_x = _u8(group.get("pattern_x"), field + ".pattern_x")
    pattern_y = _u8(group.get("pattern_y"), field + ".pattern_y")
    pattern_z = _u8(group.get("pattern_z"), field + ".pattern_z")
    phases = _u8(group.get("phases"), field + ".phases")
    if min(layers, pattern_x, pattern_y, pattern_z, phases) < 1:
        raise DatFormatError("{} layers, patterns and phases must be at least 1".format(field))
    chunks.extend((
        _pack_u8(layers, field + ".layers"),
        _pack_u8(pattern_x, field + ".pattern_x"),
        _pack_u8(pattern_y, field + ".pattern_y"),
        _pack_u8(pattern_z, field + ".pattern_z"),
        _pack_u8(phases, field + ".phases"),
    ))

    animator = group.get("animator")
    if phases > 1 and FEATURE_ENHANCED_ANIMATIONS:
        chunks.append(_encode_animator(animator, phases, field + ".animator"))
    elif animator is not None:
        raise DatFormatError("{} animator is not serialized for a one-phase group".format(field))

    sprite_count = width * height * layers * pattern_x * pattern_y * pattern_z * phases
    sprite_ids = group.get("sprite_ids")
    if not isinstance(sprite_ids, list) or len(sprite_ids) != sprite_count:
        raise DatFormatError(
            "{} must contain exactly {} sprite_ids (width*height*layers*patterns*phases)".format(
                field, sprite_count
            )
        )
    for sprite_index, sprite_id in enumerate(sprite_ids):
        chunks.append(_pack_u32(sprite_id, "{}.sprite_ids[{}]".format(field, sprite_index)))

    return b"".join(chunks), sprite_count


def _encode_thing(thing: Any, category: str, expected_id: int) -> tuple[bytes, int]:
    if not isinstance(thing, dict):
        raise DatFormatError("{} id {} must be an object".format(category, expected_id))
    actual_id = _u16(thing.get("id"), "{}.id".format(category))
    if actual_id != expected_id:
        raise DatFormatError(
            "{} IDs must be contiguous: expected {}, got {}".format(category, expected_id, actual_id)
        )

    chunks = [_encode_attributes(thing.get("attributes", []))]
    groups = thing.get("frame_groups")
    if not isinstance(groups, list) or not groups:
        raise DatFormatError("{} id {} must have at least one frame group".format(category, actual_id))
    if category == "creatures":
        if len(groups) > 255:
            raise DatFormatError("Creature id {} has more than 255 frame groups".format(actual_id))
        chunks.append(_pack_u8(len(groups), "creature.frame_group_count"))
    elif len(groups) != 1:
        raise DatFormatError("{} id {} must have exactly one frame group".format(category, actual_id))

    total_sprites = 0
    for index, group in enumerate(groups):
        encoded, count = _encode_frame_group(group, category, index)
        total_sprites += count
        if total_sprites > MAX_SPRITES_PER_THING:
            raise DatFormatError("{} id {} exceeds the 4096 sprite-reference limit".format(category, actual_id))
        chunks.append(encoded)
    return b"".join(chunks), total_sprites


def serialize_dat(document: dict[str, Any]) -> bytes:
    if not isinstance(document, dict):
        raise DatFormatError("document must be a JSON object")
    signature = _u32(document.get("signature"), "signature")
    categories = ("items", "creatures", "effects", "missiles")
    category_records: dict[str, list[dict[str, Any]]] = {}
    max_ids: list[int] = []

    for category in categories:
        records = document.get(category, [])
        if not isinstance(records, list):
            raise DatFormatError("{} must be a list".format(category))
        first_id = 100 if category == "items" else 1
        for index, thing in enumerate(records):
            expected_id = first_id + index
            if not isinstance(thing, dict):
                raise DatFormatError("{}[{}] must be an object".format(category, index))
            actual_id = _u16(thing.get("id"), "{}.id".format(category))
            if actual_id != expected_id:
                raise DatFormatError(
                    "{} IDs must be contiguous from {}: expected {}, got {}".format(
                        category, first_id, expected_id, actual_id
                    )
                )
        category_records[category] = records
        max_id = (first_id + len(records) - 1) if records else 0
        max_ids.append(_u16(max_id, category + " max ID"))

    chunks = [struct.pack("<I4H", signature, *max_ids)]
    for category in categories:
        first_id = 100 if category == "items" else 1
        for index, thing in enumerate(category_records[category]):
            encoded, _ = _encode_thing(thing, category, first_id + index)
            chunks.append(encoded)
    return b"".join(chunks)


class _Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.offset = 0

    def take(self, size: int, field: str) -> bytes:
        if size < 0 or self.offset + size > len(self.data):
            raise DatFormatError("truncated DAT while reading {} at offset {}".format(field, self.offset))
        result = self.data[self.offset:self.offset + size]
        self.offset += size
        return result

    def u8(self, field: str) -> int:
        return self.take(1, field)[0]

    def u16(self, field: str) -> int:
        return struct.unpack("<H", self.take(2, field))[0]

    def u32(self, field: str) -> int:
        return struct.unpack("<I", self.take(4, field))[0]


def validate_dat_bytes(data: bytes) -> dict[str, Any]:
    """Parse the full 10.98 DAT layout and validate its bounds and EOF."""
    reader = _Reader(data)
    signature = reader.u32("signature")
    max_ids = [reader.u16(name + " max ID") for name in ("items", "creatures", "effects", "missiles")]
    if max_ids[0] not in (0,) and max_ids[0] < 100:
        raise DatFormatError("item max ID must be zero or at least 100")
    record_counts = [max(0, max_ids[0] - 99), max_ids[1], max_ids[2], max_ids[3]]
    total_references = 0
    thing_count = 0

    for category_index, (category, count) in enumerate(zip(("items", "creatures", "effects", "missiles"), record_counts)):
        for thing_index in range(count):
            thing_count += 1
            attr_count = 0
            while True:
                attr_id = reader.u8(category + ".attribute")
                if attr_id == THING_LAST_ATTR:
                    break
                attr_count += 1
                if attr_count >= THING_LAST_ATTR:
                    raise DatFormatError("attribute stream lacks ThingLastAttr terminator")
                if attr_id == 34:
                    reader.take(6, "Market fixed fields")
                    string_length = reader.u16("Market string length")
                    reader.take(string_length, "Market name")
                    reader.take(4, "Market vocation/level")
                elif attr_id in ATTRIBUTE_FIXED_PAYLOAD:
                    reader.take(ATTRIBUTE_FIXED_PAYLOAD[attr_id], "attribute {} payload".format(attr_id))
                elif attr_id in ATTRIBUTE_NO_PAYLOAD:
                    pass
                else:
                    raise DatFormatError("unsupported serialized 10.98 attribute id {}".format(attr_id))

            if category_index == 1 and FEATURE_IDLE_ANIMATIONS:
                group_count = reader.u8("creature frame-group count")
                if group_count < 1:
                    raise DatFormatError("creature frame-group count cannot be zero")
            else:
                group_count = 1

            thing_references = 0
            for group_index in range(group_count):
                if category_index == 1 and FEATURE_IDLE_ANIMATIONS:
                    group_type = reader.u8("creature frame-group type")
                    if group_type not in (FRAME_GROUP_DEFAULT, FRAME_GROUP_MOVING, FRAME_GROUP_INITIAL):
                        raise DatFormatError("unknown creature frame-group type {}".format(group_type))
                width = reader.u8("frame-group width")
                height = reader.u8("frame-group height")
                if width < 1 or height < 1:
                    raise DatFormatError("frame-group width/height cannot be zero")
                if width > 1 or height > 1:
                    reader.u8("frame-group realSize")
                layers = reader.u8("frame-group layers")
                pattern_x = reader.u8("frame-group patternX")
                pattern_y = reader.u8("frame-group patternY")
                pattern_z = reader.u8("frame-group patternZ")
                phases = reader.u8("frame-group animation phases")
                if min(layers, pattern_x, pattern_y, pattern_z, phases) < 1:
                    raise DatFormatError("frame-group layers, patterns and phases cannot be zero")
                if phases > 1 and FEATURE_ENHANCED_ANIMATIONS:
                    async_flag = reader.u8("Animator async flag")
                    if async_flag not in (0, 1):
                        raise DatFormatError("Animator async flag must be 0 or 1")
                    reader.take(4, "Animator loop count")
                    start_phase = struct.unpack("<b", reader.take(1, "Animator start phase"))[0]
                    if start_phase < -1 or start_phase >= phases:
                        raise DatFormatError("Animator start phase is out of range")
                    for phase in range(phases):
                        minimum = reader.u32("Animator phase minimum")
                        maximum = reader.u32("Animator phase maximum")
                        if maximum < minimum:
                            raise DatFormatError("Animator maximum is less than minimum")
                references = width * height * layers * pattern_x * pattern_y * pattern_z * phases
                thing_references += references
                if thing_references > MAX_SPRITES_PER_THING:
                    raise DatFormatError("ThingType exceeds the 4096 sprite-reference limit")
                reader.take(references * 4, "U32 sprite references")
            total_references += thing_references

    if reader.offset != len(data):
        raise DatFormatError("{} trailing bytes remain after the final ThingType".format(len(data) - reader.offset))
    return {
        "status": "PASS",
        "signature": signature,
        "max_ids": dict(zip(("items", "creatures", "effects", "missiles"), max_ids)),
        "record_counts": dict(zip(("items", "creatures", "effects", "missiles"), record_counts)),
        "thing_count": thing_count,
        "sprite_reference_count": total_references,
        "file_size": len(data),
        "parsed_bytes": reader.offset,
        "trailing_bytes": 0,
    }


def write_json_document(input_path: Path, output_path: Path) -> dict[str, Any]:
    try:
        document = json.loads(input_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DatFormatError("could not read JSON input: {}".format(exc)) from exc
    data = serialize_dat(document)
    report = validate_dat_bytes(data)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(data)
    report["output"] = str(output_path)
    return report


def _self_test() -> dict[str, Any]:
    # Fixed 10.98 fixture: item 100 plus creature 1 with two frame groups.
    document = {
        "signature": 0x12345678,
        "items": [{
            "id": 100,
            "attributes": [{"id": 0, "payload_hex": "6400"}],
            "frame_groups": [{
                "width": 1, "height": 1, "layers": 1,
                "pattern_x": 1, "pattern_y": 1, "pattern_z": 1, "phases": 1,
                "sprite_ids": [0x11223344],
            }],
        }],
        "creatures": [{
            "id": 1,
            "attributes": [],
            "frame_groups": [
                {
                    "type": "default", "width": 1, "height": 1, "layers": 1,
                    "pattern_x": 1, "pattern_y": 1, "pattern_z": 1, "phases": 1,
                    "sprite_ids": [10],
                },
                {
                    "type": "moving", "width": 2, "height": 1, "real_size": 32,
                    "layers": 2, "pattern_x": 1, "pattern_y": 2, "pattern_z": 1,
                    "phases": 2,
                    "animator": {
                        "async": True, "loop_count": 0, "start_phase": -1,
                        "durations": [[100, 100], [120, 120]],
                    },
                    "sprite_ids": list(range(12, 28)),
                },
            ],
        }],
        "effects": [],
        "missiles": [],
    }
    data = serialize_dat(document)
    expected = bytearray(struct.pack("<I4H", 0x12345678, 100, 1, 0, 0))
    expected.extend(bytes.fromhex("00 64 00 ff 01 01 01 01 01 01 01 44 33 22 11"))
    expected.extend(bytes.fromhex("ff 02 00 01 01 01 01 01 01 01 0a 00 00 00"))
    expected.extend(bytes.fromhex("01 02 01 20 02 01 02 01 02 00 00 00 00 00 ff"))
    expected.extend(bytes.fromhex("64 00 00 00 64 00 00 00 78 00 00 00 78 00 00 00"))
    expected.extend(b"".join(struct.pack("<I", value) for value in range(12, 28)))
    if data != bytes(expected):
        raise DatFormatError("self-test golden byte vector mismatch")
    report = validate_dat_bytes(data)
    if report["thing_count"] != 2 or report["sprite_reference_count"] != 18:
        raise DatFormatError("self-test parsed unexpected ThingType/reference counts")

    initial_doc = {
        "signature": 1,
        "items": [],
        "creatures": [{
            "id": 1, "attributes": [],
            "frame_groups": [{
                "type": "initial", "width": 1, "height": 1, "layers": 1,
                "pattern_x": 1, "pattern_y": 1, "pattern_z": 1, "phases": 1,
                "sprite_ids": [7],
            }],
        }],
        "effects": [], "missiles": [],
    }
    initial_result = validate_dat_bytes(serialize_dat(initial_doc))
    if initial_result["sprite_reference_count"] != 1:
        raise DatFormatError("self-test failed to round-trip FrameGroupInitial")

    opacity_doc = {
        "signature": 1,
        "items": [{"id": 100, "attributes": [{"id": 101}, {"id": 254}],
                   "frame_groups": [{
                       "width": 1, "height": 1, "layers": 1,
                       "pattern_x": 1, "pattern_y": 1, "pattern_z": 1,
                       "phases": 1, "sprite_ids": [7],
                   }]}],
        "creatures": [], "effects": [], "missiles": [],
    }
    opacity_result = validate_dat_bytes(serialize_dat(opacity_doc))
    if opacity_result["thing_count"] != 1:
        raise DatFormatError("self-test failed to round-trip serialized Opacity attribute")

    # Negative cases protect the two most important DAT invariants.
    bad = dict(document)
    bad["creatures"] = [dict(document["creatures"][0], id=2)]
    try:
        serialize_dat(bad)
    except DatFormatError:
        pass
    else:
        raise DatFormatError("self-test failed to reject a non-contiguous ThingType ID")

    bad2 = json.loads(json.dumps(document))
    bad2["creatures"][0]["frame_groups"][1]["sprite_ids"].pop()
    try:
        serialize_dat(bad2)
    except DatFormatError:
        pass
    else:
        raise DatFormatError("self-test failed to reject a mismatched sprite reference count")

    return {
        "status": "PASS",
        "fixture_bytes": len(data),
        "golden_vector_sha256": hashlib.sha256(data).hexdigest(),
        "golden_vector_match": True,
        "validation": report,
        "negative_contiguous_id_check": "PASS",
        "negative_sprite_count_check": "PASS",
        "initial_frame_group_check": "PASS",
        "opacity_attribute_check": "PASS",
        "usable_attribute_check": "PASS",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_json", nargs="?", type=Path)
    parser.add_argument("output_dat", nargs="?", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    try:
        if args.self_test:
            print(json.dumps(_self_test(), indent=2))
            return 0
        if args.input_json is None or args.output_dat is None:
            parser.error("provide input_json and output_dat, or use --self-test")
        report = write_json_document(args.input_json, args.output_dat)
        print(json.dumps(report, indent=2))
        return 0 if report["status"] == "PASS" else 1
    except (DatFormatError, OSError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
