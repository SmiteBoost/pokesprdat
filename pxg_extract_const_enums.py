#!/usr/bin/env python3
"""Extract PXG item-attribute and ThingCategory enums from const.klua.

Run from the repository root:
    py pxg_extract_const_enums.py

The extractor decrypts the generic K resource, validates its size/Adler
envelope, parses LuaJIT v2 bytecode constants and verifies that the relevant
global tables are cloned from literal KGC tables before being assigned.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from pxg_salsa20_8 import transform_generic_resource, validate_generic_envelope

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "assets/modules/gamelib/const.klua"
ATTR_OUTPUT = ROOT / "Saidas/pxg_extended_attribute_ids_20261223.csv"
CATEGORY_OUTPUT = ROOT / "Saidas/pxg_thing_category_ids_20261223.csv"
SUMMARY_OUTPUT = ROOT / "Saidas/pxg_const_enum_summary_20261223.json"
REPORT_OUTPUT = ROOT / "Saidas/pxg_const_enum_audit_20261223.md"

LJ_MAGIC = b"\x1bLJ\x02"
OP_TDUP = 53
OP_GSET = 55

EXPECTED_ATTRIBUTES = {
    "AttachmentDevice": 2,
    "Opacity": 1,
    "HookSide": 83,
    "DisplacementY": 58,
    "DisplacementX": 57,
    "Mask": 45,
    "Visual": 44,
}
EXPECTED_CATEGORIES = {
    "Item": 0,
    "Creature": 1,
    "Effect": 2,
    "Missile": 3,
    "Invalid": 4,
}


class BytecodeError(ValueError):
    pass


class Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    @property
    def remaining(self) -> int:
        return len(self.data) - self.pos

    def take(self, count: int) -> bytes:
        if count < 0 or count > self.remaining:
            raise BytecodeError(
                "read of {} bytes exceeds buffer at {}".format(count, self.pos)
            )
        value = self.data[self.pos:self.pos + count]
        self.pos += count
        return value

    def byte(self) -> int:
        return self.take(1)[0]

    def uleb(self) -> int:
        value = 0
        shift = 0
        for _ in range(5):
            byte = self.byte()
            value |= (byte & 0x7F) << shift
            if byte < 0x80:
                if value > 0xFFFFFFFF:
                    raise BytecodeError("ULEB128 value exceeds 32 bits")
                return value
            shift += 7
        raise BytecodeError("overlong ULEB128")

    def uleb33(self) -> tuple[bool, int]:
        first = self.byte()
        is_number = bool(first & 1)
        value = first >> 1
        if first & 0x80:
            shift = 6
            for _ in range(5):
                byte = self.byte()
                value |= (byte & 0x7F) << shift
                if byte < 0x80:
                    break
                shift += 7
            else:
                raise BytecodeError("overlong ULEB33")
        return is_number, value


def read_ktab(reader: Reader) -> dict[str, Any]:
    array_count = reader.uleb()
    hash_count = reader.uleb()
    if array_count + 2 * hash_count > 100_000:
        raise BytecodeError("unreasonable KGC table size")

    entries: list[Any] = []
    for _ in range(array_count + 2 * hash_count):
        tag = reader.uleb()
        if tag == 0:
            entries.append(None)
        elif tag == 1:
            entries.append(False)
        elif tag == 2:
            entries.append(True)
        elif tag == 3:
            entries.append({"integer": reader.uleb()})
        elif tag == 4:
            entries.append({"number_bits": [reader.uleb(), reader.uleb()]})
        elif tag >= 5:
            entries.append({"string": reader.take(tag - 5).decode("utf-8", "replace")})
        else:
            raise BytecodeError("unknown KTAB tag {}".format(tag))

    return {
        "array_count": array_count,
        "hash_count": hash_count,
        "entries": entries,
    }


def read_kgc(reader: Reader) -> dict[str, Any]:
    tag = reader.uleb()
    if tag >= 5:
        return {"kind": "string", "value": reader.take(tag - 5).decode("utf-8", "replace")}
    if tag == 0:
        return {"kind": "child"}
    if tag == 1:
        return {"kind": "table", "value": read_ktab(reader)}
    if tag in (2, 3):
        return {"kind": "wide", "value": (reader.uleb(), reader.uleb())}
    if tag == 4:
        return {"kind": "complex", "value": tuple(reader.uleb() for _ in range(4))}
    raise BytecodeError("unknown KGC tag {}".format(tag))


def read_proto_body(reader: Reader, chunk_flags: int) -> dict[str, Any]:
    proto_flags = reader.byte()
    params = reader.byte()
    frame_size = reader.byte()
    upvalue_count = reader.byte()
    kgc_count = reader.uleb()
    kn_count = reader.uleb()
    instruction_count = reader.uleb()

    if kgc_count > 100_000 or kn_count > 100_000 or instruction_count > 1_000_000:
        raise BytecodeError("unreasonable LuaJIT prototype counts")

    debug_size = 0
    first_line = line_span = 0
    if not (chunk_flags & 0x02):
        debug_size = reader.uleb()
        if debug_size:
            first_line = reader.uleb()
            line_span = reader.uleb()

    code_bytes = reader.take(instruction_count * 4)
    byte_order = "big" if (chunk_flags & 0x01) else "little"
    instructions = [
        int.from_bytes(code_bytes[offset:offset + 4], byte_order)
        for offset in range(0, len(code_bytes), 4)
    ]

    reader.take(upvalue_count * 2)
    kgc = [read_kgc(reader) for _ in range(kgc_count)]
    knum = []
    for _ in range(kn_count):
        is_number, value = reader.uleb33()
        if is_number:
            knum.append(("number", value, reader.uleb()))
        else:
            knum.append(("integer", value))

    if debug_size:
        reader.take(debug_size)

    return {
        "flags": proto_flags,
        "params": params,
        "frame_size": frame_size,
        "upvalue_count": upvalue_count,
        "kgc": kgc,
        "knum": knum,
        "instructions": instructions,
        "first_line": first_line,
        "line_span": line_span,
    }


def parse_luajit(data: bytes) -> dict[str, Any]:
    reader = Reader(data)
    if reader.take(4) != LJ_MAGIC:
        raise BytecodeError("const.klua is not LuaJIT bytecode v2")

    chunk_flags = reader.uleb()
    if chunk_flags & ~0x0F:
        raise BytecodeError("unsupported LuaJIT chunk flags 0x{:X}".format(chunk_flags))

    chunk_name = b""
    if not (chunk_flags & 0x02):
        chunk_name = reader.take(reader.uleb())

    prototypes = []
    # This module ends exactly after its final prototype; a zero-size
    # terminator is also accepted for compatibility with other LuaJIT dumps.
    while reader.remaining:
        size = reader.uleb()
        if size == 0:
            if reader.remaining:
                raise BytecodeError("bytes follow LuaJIT dump terminator")
            break
        if size > reader.remaining:
            raise BytecodeError("prototype escapes LuaJIT chunk")

        body = Reader(reader.take(size))
        proto = read_proto_body(body, chunk_flags)
        if body.remaining:
            raise BytecodeError(
                "prototype has {} trailing bytes".format(body.remaining)
            )
        prototypes.append(proto)

    if not prototypes:
        raise BytecodeError("LuaJIT dump contains no prototypes")

    return {
        "flags": chunk_flags,
        "chunk_name": chunk_name.decode("utf-8", "replace"),
        "prototypes": prototypes,
    }


def instruction_fields(word: int) -> tuple[int, int, int, int, int]:
    opcode = word & 0xFF
    a = (word >> 8) & 0xFF
    c = (word >> 16) & 0xFF
    b = (word >> 24) & 0xFF
    d = (word >> 16) & 0xFFFF
    return opcode, a, b, c, d


def resolve_literal_global_table(
    proto: dict[str, Any], global_name: str
) -> tuple[dict[str, int], dict[str, int]]:
    kgc = proto["kgc"]
    instructions = proto["instructions"]
    matches = []

    for pc, word in enumerate(instructions):
        opcode, _a, _b, _c, global_d = instruction_fields(word)
        if opcode != OP_GSET:
            continue

        global_index = len(kgc) - 1 - global_d
        if not 0 <= global_index < len(kgc):
            continue
        global_constant = kgc[global_index]
        if global_constant.get("kind") != "string":
            continue
        if global_constant.get("value") != global_name:
            continue
        if pc == 0:
            raise BytecodeError("{} GSET has no preceding TDUP".format(global_name))

        dup_opcode, _a, _b, _c, table_d = instruction_fields(instructions[pc - 1])
        if dup_opcode != OP_TDUP:
            raise BytecodeError(
                "{} GSET is not immediately preceded by TDUP".format(global_name)
            )

        table_index = len(kgc) - 1 - table_d
        if not 0 <= table_index < len(kgc):
            raise BytecodeError("{} TDUP KGC index is invalid".format(global_name))
        table_constant = kgc[table_index]
        if table_constant.get("kind") != "table":
            raise BytecodeError("{} TDUP does not reference a KGC table".format(global_name))

        table = table_constant["value"]
        if table["array_count"] != 0 or table["hash_count"] == 0:
            raise BytecodeError(
                "{} is not a pure string-keyed literal table".format(global_name)
            )

        entries = table["entries"]
        if len(entries) != table["hash_count"] * 2:
            raise BytecodeError("{} literal hash length mismatch".format(global_name))

        values: dict[str, int] = {}
        for index in range(0, len(entries), 2):
            key = entries[index]
            value = entries[index + 1]
            if not isinstance(key, dict) or "string" not in key:
                raise BytecodeError("{} has a non-string key".format(global_name))
            if not isinstance(value, dict) or "integer" not in value:
                raise BytecodeError(
                    "{} has a non-integer value for {}".format(
                        global_name, key.get("string")
                    )
                )
            name = key["string"]
            if name in values:
                raise BytecodeError("{} repeats key {}".format(global_name, name))
            values[name] = int(value["integer"])

        matches.append((
            values,
            {
                "global_set_pc": pc,
                "table_dup_pc": pc - 1,
                "global_kgc_index": global_index,
                "table_kgc_index": table_index,
                "array_count": table["array_count"],
                "hash_count": table["hash_count"],
            },
        ))

    if len(matches) != 1:
        raise BytecodeError(
            "expected exactly one literal {} assignment, found {}".format(
                global_name, len(matches)
            )
        )
    return matches[0]


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError("refusing to write empty enum CSV {}".format(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=list(rows[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    encrypted = SOURCE.read_bytes()
    plaintext = transform_generic_resource(encrypted, SOURCE.name)
    size_ok, adler_ok, size_word, adler_word, expected_adler = (
        validate_generic_envelope(plaintext)
    )
    if not size_ok or not adler_ok:
        raise ValueError(
            "const.klua envelope mismatch: size={} adler={:08x} expected={:08x}".format(
                size_word,
                adler_word & 0xFFFFFFFF,
                expected_adler & 0xFFFFFFFF,
            )
        )

    bytecode = parse_luajit(plaintext[8:])
    if not bytecode["chunk_name"].endswith(SOURCE.name):
        raise ValueError("const.klua bytecode chunk name/basename mismatch")
    if len(bytecode["prototypes"]) != 1:
        raise ValueError(
            "expected one const.klua initializer prototype, found {}".format(
                len(bytecode["prototypes"])
            )
        )

    proto = bytecode["prototypes"][0]
    attributes, attr_meta = resolve_literal_global_table(proto, "AttributesIds")
    categories, category_meta = resolve_literal_global_table(proto, "ThingCategory")

    if attributes != EXPECTED_ATTRIBUTES:
        raise ValueError("AttributesIds changed: {}".format(attributes))
    if categories != EXPECTED_CATEGORIES:
        raise ValueError("ThingCategory changed: {}".format(categories))

    attribute_rows = [
        {"attribute_name": name, "attribute_id": value, **attr_meta}
        for name, value in attributes.items()
    ]
    category_rows = [
        {"category_name": name, "category_id": value, **category_meta}
        for name, value in categories.items()
    ]
    write_csv(ATTR_OUTPUT, attribute_rows)
    write_csv(CATEGORY_OUTPUT, category_rows)

    summary = {
        "source": SOURCE.relative_to(ROOT).as_posix(),
        "encrypted_bytes": len(encrypted),
        "plaintext_bytes": len(plaintext),
        "envelope_size": size_word,
        "envelope_adler32": "{:08x}".format(adler_word),
        "chunk_name": bytecode["chunk_name"],
        "chunk_flags": bytecode["flags"],
        "prototype_count": len(bytecode["prototypes"]),
        "attributes_ids": attributes,
        "attributes_table": attr_meta,
        "thing_category": categories,
        "category_table": category_meta,
        "outputs": [
            ATTR_OUTPUT.relative_to(ROOT).as_posix(),
            CATEGORY_OUTPUT.relative_to(ROOT).as_posix(),
        ],
    }
    SUMMARY_OUTPUT.write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )

    report_lines = [
        "# PXG const.klua enum extraction",
        "",
        "Date: 2026-12-23",
        "",
        "## Decryption and LuaJIT verification",
        "",
        "- Generic resource transform: basename-derived Salsa20/8 from pxg_salsa20_8.py.",
        "- 8-byte output envelope: payload size and Adler-32 both validated.",
        "- LuaJIT bytecode magic: 1B 4C 4A 02.",
        "- The parser found one initializer prototype.",
        "",
        "The extractor follows the bytecode instructions that assign literal KGC tables to globals. Each target global assignment must be a GSET immediately preceded by TDUP referencing a literal KGC table; both table entries and code operands are checked.",
        "",
        "## Extended AttributesIds",
        "",
        "| Attribute | PXG ID |",
        "|---|---:|",
    ]
    for name, value in attributes.items():
        report_lines.append("| {} | {} |".format(name, value))
    report_lines.extend([
        "",
        "These IDs identify the extended attribute names consumed by the PXG Lua item module. They are not yet proven to be standalone KDAT wire tags or standard 10.98 serialized attribute IDs; the bytes that carry these properties in KDAT still need to be mapped.",
        "",
        "## ThingCategory",
        "",
        "| Category | PXG enum |",
        "|---|---:|",
    ])
    for name, value in sorted(categories.items(), key=lambda pair: pair[1]):
        report_lines.append("| {} | {} |".format(name, value))
    report_lines.extend([
        "",
        "The four valid category values match the Redemption category ordering (Item=0, Creature=1, Effect=2, Missile=3); Invalid=4 is a sentinel. This provides the source enum but does not classify individual KDAT objects.",
        "",
        "## Reproduction",
        "",
        "    py pxg_extract_const_enums.py",
        "",
        "## Outputs",
        "",
        "- {}".format(ATTR_OUTPUT.relative_to(ROOT).as_posix()),
        "- {}".format(CATEGORY_OUTPUT.relative_to(ROOT).as_posix()),
        "- {}".format(SUMMARY_OUTPUT.relative_to(ROOT).as_posix()),
        "",
        "## Remaining mapping work",
        "",
        "The extracted enums do not assign a ThingCategory to each object. Next, correlate KDAT object/group records and the decoded client-ID map with this category enum. Do not infer categories from the enum ordering alone.",
    ])
    REPORT_OUTPUT.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print("AttributesIds: {}".format(attributes))
    print("ThingCategory: {}".format(categories))
    print("Output: {}".format(ATTR_OUTPUT))
    print("Output: {}".format(CATEGORY_OUTPUT))
    print("Report: {}".format(REPORT_OUTPUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
