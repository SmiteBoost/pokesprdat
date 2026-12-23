#!/usr/bin/env python3
"""Extract the PXG old/new client ID crosswalk from encrypted LuaJIT modules.

Run from repository root:
    py pxg_extract_clientid_mappings.py
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from pxg_salsa20_8 import transform_generic_resource, validate_generic_envelope

ROOT = Path(__file__).resolve().parent
INPUTS = (
    ROOT / "assets/modules/gamelib/clientid.klua",
    ROOT / "assets/modules/gamelib/clientid.klua32",
)
OLD_TO_NEW = ROOT / "Saidas/pxg_clientid_old_to_new_20261223.csv"
NEW_TO_OLD = ROOT / "Saidas/pxg_clientid_new_to_old_20261223.csv"
REPORT = ROOT / "Saidas/pxg_clientid_mapping_audit_20261223.md"
SUMMARY = ROOT / "Saidas/pxg_clientid_mapping_summary_20261223.json"

LJ_MAGIC = b"\x1bLJ\x02"
OP_TNEW, OP_TDUP, OP_GGET, OP_GSET = 52, 53, 54, 55
OP_TSETV, OP_CALL, OP_ITERN, OP_ISNEXT = 60, 66, 70, 72
OP_RET0, OP_ITERL = 75, 82


class BytecodeError(ValueError):
    pass


class Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    @property
    def remaining(self) -> int:
        return len(self.data) - self.pos

    def take(self, size: int) -> bytes:
        if size < 0 or size > self.remaining:
            raise BytecodeError("truncated LuaJIT bytecode")
        value = self.data[self.pos:self.pos + size]
        self.pos += size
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
                    raise BytecodeError("ULEB128 exceeds 32 bits")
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


def read_table(reader: Reader) -> dict[str, Any]:
    array_count = reader.uleb()
    hash_count = reader.uleb()
    if array_count + 2 * hash_count > 200_000:
        raise BytecodeError("unreasonable KGC table size")

    entries: list[int | None | tuple[Any, ...]] = []
    for _ in range(array_count + 2 * hash_count):
        tag = reader.uleb()
        if tag == 0:
            entries.append(None)
        elif tag == 1:
            entries.append(("bool", False))
        elif tag == 2:
            entries.append(("bool", True))
        elif tag == 3:
            entries.append(reader.uleb())
        elif tag == 4:
            entries.append(("number", reader.uleb(), reader.uleb()))
        elif tag >= 5:
            entries.append(("string", reader.take(tag - 5)))
        else:
            raise BytecodeError("unknown KTAB constant tag {}".format(tag))

    return {"array_count": array_count, "hash_count": hash_count, "entries": entries}


def read_kgc(reader: Reader) -> dict[str, Any]:
    tag = reader.uleb()
    if tag >= 5:
        return {"kind": "string", "value": reader.take(tag - 5)}
    if tag == 0:
        return {"kind": "child"}
    if tag == 1:
        return {"kind": "table", "value": read_table(reader)}
    if tag in (2, 3):
        return {"kind": "wide", "value": (reader.uleb(), reader.uleb())}
    if tag == 4:
        return {"kind": "complex", "value": tuple(reader.uleb() for _ in range(4))}
    raise BytecodeError("unknown KGC constant tag {}".format(tag))


def read_proto_body(reader: Reader, chunk_flags: int) -> dict[str, Any]:
    proto_flags = reader.byte()
    params = reader.byte()
    frame_size = reader.byte()
    upvalue_count = reader.byte()
    kgc_count = reader.uleb()
    kn_count = reader.uleb()
    instruction_count = reader.uleb()
    if kgc_count > 100_000 or kn_count > 100_000 or instruction_count > 1_000_000:
        raise BytecodeError("unreasonable prototype counts")

    debug_size = 0
    first_line = line_span = 0
    if not (chunk_flags & 0x02):
        debug_size = reader.uleb()
        if debug_size:
            first_line = reader.uleb()
            line_span = reader.uleb()

    code_bytes = reader.take(instruction_count * 4)
    code_order = "big" if (chunk_flags & 0x01) else "little"
    instructions = [
        int.from_bytes(code_bytes[index:index + 4], code_order)
        for index in range(0, len(code_bytes), 4)
    ]
    upvalue_bytes = reader.take(upvalue_count * 2)
    upvalue_order = "big" if (chunk_flags & 0x01) else "little"
    upvalue_descriptors = [
        int.from_bytes(
            upvalue_bytes[index:index + 2], upvalue_order
        )
        for index in range(0, len(upvalue_bytes), 2)
    ]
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
        "upvalue_descriptors": upvalue_descriptors,
        "kgc": kgc,
        "knum": knum,
        "instructions": instructions,
        "first_line": first_line,
        "line_span": line_span,
    }


def parse_luajit(data: bytes) -> dict[str, Any]:
    reader = Reader(data)
    if reader.take(4) != LJ_MAGIC:
        raise BytecodeError("not LuaJIT bytecode v2")
    flags = reader.uleb()
    if flags & ~0x0F:
        raise BytecodeError("unsupported LuaJIT flags 0x{:X}".format(flags))

    chunk_name = b""
    if not (flags & 0x02):
        chunk_name = reader.take(reader.uleb())

    prototypes = []
    while reader.remaining:
        size = reader.uleb()
        if size == 0:
            break
        if size > reader.remaining:
            raise BytecodeError("prototype escapes bytecode chunk")
        body = Reader(reader.take(size))
        proto = read_proto_body(body, flags)
        if body.remaining:
            raise BytecodeError("prototype has {} trailing bytes".format(body.remaining))
        prototypes.append(proto)

    if reader.remaining or not prototypes:
        raise BytecodeError("invalid LuaJIT dump terminator or empty prototype list")
    return {
        "flags": flags,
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


def verify_initializer(proto: dict[str, Any]) -> tuple[list[int | None], dict[str, int]]:
    instructions = proto["instructions"]
    expected_ops = [
        OP_TDUP, OP_GSET, OP_TNEW, OP_GSET, OP_GGET, OP_GGET, OP_CALL,
        OP_ISNEXT, OP_GGET, OP_TSETV, OP_ITERN, OP_ITERL, OP_RET0,
    ]
    decoded = [instruction_fields(word) for word in instructions]
    actual_ops = [item[0] for item in decoded]
    if actual_ops != expected_ops:
        raise BytecodeError("unexpected clientid initializer opcodes: {}".format(actual_ops))

    constants = proto["kgc"]
    expected_strings = [
        b"pairs", b"NewClientIdToOldClientId", b"OldClientIdToServerId"
    ]
    if len(constants) != 4:
        raise BytecodeError("expected four KGC constants")
    if [constants[index].get("value") for index in range(3)] != expected_strings:
        raise BytecodeError("unexpected clientid global/string constants")
    if constants[3].get("kind") != "table":
        raise BytecodeError("fourth KGC constant is not the client ID table")

    # KGC operands index constants from the end: TDUP D=0 uses the table,
    # GSET D=1 creates OldClientIdToServerId and GSET D=2 creates the reverse.
    if decoded[0][4] != 0 or decoded[1][4] != 1 or decoded[3][4] != 2:
        raise BytecodeError("clientid table/global operands changed")
    if decoded[4][4] != 3 or decoded[5][4] != 1 or decoded[8][4] != 2:
        raise BytecodeError("pairs/loop global operands changed")
    if decoded[9][1:4] != (3, 5, 4):
        raise BytecodeError("TSETV operands changed")

    table = constants[3]["value"]
    if table["hash_count"] != 0:
        raise BytecodeError("clientid table unexpectedly uses a hash portion")
    entries = table["entries"]
    if len(entries) != table["array_count"]:
        raise BytecodeError("clientid array entry count mismatch")

    values: list[int | None] = []
    for old_id, value in enumerate(entries, start=1):
        if value is None:
            values.append(None)
        elif isinstance(value, int) and 0 < value <= 0xFFFFFFFF:
            values.append(value)
        else:
            raise BytecodeError(
                "unexpected client ID value at old slot {}".format(old_id)
            )

    return values, {
        "old_id_slots": len(values),
        "mapped_pairs": sum(value is not None for value in values),
        "unmapped_old_ids": sum(value is None for value in values),
    }


def load_mapping(path: Path) -> tuple[list[int | None], dict[str, Any]]:
    encrypted = path.read_bytes()
    plaintext = transform_generic_resource(encrypted, path.name)
    size_ok, adler_ok, size_word, adler_word, expected_adler = (
        validate_generic_envelope(plaintext)
    )
    if not size_ok or not adler_ok:
        raise ValueError(
            "{}: envelope mismatch (size={}, adler={:08x}, expected={:08x})".format(
                path, size_word, adler_word & 0xFFFFFFFF,
                expected_adler & 0xFFFFFFFF
            )
        )

    bytecode = parse_luajit(plaintext[8:])
    if not bytecode["chunk_name"].endswith(path.name):
        raise ValueError("{}: chunk name/basename mismatch".format(path))
    if len(bytecode["prototypes"]) != 1:
        raise ValueError("{}: expected one initializer prototype".format(path))
    values, counts = verify_initializer(bytecode["prototypes"][0])
    return values, {
        "path": path.relative_to(ROOT).as_posix(),
        "blob_bytes": len(encrypted),
        "plaintext_bytes": len(plaintext),
        "envelope_size": size_word,
        "envelope_adler32": "{:08x}".format(adler_word),
        "chunk_name": bytecode["chunk_name"],
        "chunk_flags": bytecode["flags"],
        "prototype_count": len(bytecode["prototypes"]),
        **counts,
    }


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, int]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-missing-32", action="store_true")
    args = parser.parse_args()

    if not INPUTS[0].is_file():
        raise FileNotFoundError(INPUTS[0])
    old_to_new, primary_info = load_mapping(INPUTS[0])
    variant_info = [primary_info]

    if INPUTS[1].is_file():
        second_values, second_info = load_mapping(INPUTS[1])
        if second_values != old_to_new:
            raise ValueError("clientid.klua32 mapping differs from clientid.klua")
        variant_info.append(second_info)
    elif not args.allow_missing_32:
        raise FileNotFoundError(INPUTS[1])

    rows = [
        {"old_client_id": old_id, "new_client_id": new_id}
        for old_id, new_id in enumerate(old_to_new, start=1)
        if new_id is not None
    ]
    if not rows:
        raise ValueError("empty client ID map")

    old_ids = [row["old_client_id"] for row in rows]
    new_ids = [row["new_client_id"] for row in rows]
    if len(old_ids) != len(set(old_ids)):
        raise ValueError("duplicate old client IDs")
    if len(new_ids) != len(set(new_ids)):
        raise ValueError("duplicate new client IDs")

    reverse_rows = sorted(
        (
            {"new_client_id": row["new_client_id"], "old_client_id": row["old_client_id"]}
            for row in rows
        ),
        key=lambda row: row["new_client_id"],
    )
    write_csv(OLD_TO_NEW, ["old_client_id", "new_client_id"], rows)
    write_csv(NEW_TO_OLD, ["new_client_id", "old_client_id"], reverse_rows)

    summary = {
        "date": "2026-12-23",
        "mapped_pairs": len(rows),
        "old_id_slots": len(old_to_new),
        "unmapped_old_ids": len(old_to_new) - len(rows),
        "old_client_id_min": min(old_ids),
        "old_client_id_max": max(old_ids),
        "new_client_id_min": min(new_ids),
        "new_client_id_max": max(new_ids),
        "unique_old_ids": len(set(old_ids)),
        "unique_new_ids": len(set(new_ids)),
        "variants_identical": len(variant_info) == 2,
        "variants": variant_info,
        "outputs": [
            OLD_TO_NEW.relative_to(ROOT).as_posix(),
            NEW_TO_OLD.relative_to(ROOT).as_posix(),
        ],
    }
    SUMMARY.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# PXG client ID crosswalk extracted from clientid.klua",
        "",
        "Date: 2026-12-23",
        "",
        "## Decryption and bytecode validation",
        "",
        "- Generic transform: basename-derived Salsa20/8 key implemented by pxg_salsa20_8.py.",
        "- Both module outputs pass the 8-byte size/Adler-32 envelope validation.",
        "- LuaJIT bytecode signature: 1B 4C 4A 02 (format v2.1).",
        "- The 32-bit and 64-bit module variants are required to yield identical mapping arrays.",
        "",
        "## Mapping semantics",
        "",
        "The initializer contains one 52,794-slot integer array assigned to OldClientIdToServerId. It then iterates the array with pairs and assigns NewClientIdToOldClientId[value] = key.",
        "",
        "The reverse direction is established from the LuaJIT bytecode operands: ITERN produces the iteration key/value in adjacent registers, while TSETV uses RA as source, RB as table, and RC as key. The clientid initializer's TSETV operands are RA=3, RB=5, RC=4, so the new/server ID is the key and the old ID is the value.",
        "",
        "This exports old_client_id -> new_client_id and new_client_id -> old_client_id. It does not assign item/creature/effect/missile categories to the IDs.",
        "",
        "## Verified counts",
        "",
        "- Mapped pairs: **{:,}**".format(len(rows)),
        "- Old ID slots: **{:,}**".format(len(old_to_new)),
        "- Unmapped old IDs (nil slots): **{:,}**".format(len(old_to_new) - len(rows)),
        "- Old ID range: **{}..{}**".format(min(old_ids), max(old_ids)),
        "- New ID range: **{}..{}**".format(min(new_ids), max(new_ids)),
        "- Duplicate old IDs: **0**",
        "- Duplicate new IDs: **0**",
        "",
        "## Source variants",
        "",
    ]
    for item in variant_info:
        lines.append(
            "- {}: {:,} encrypted bytes; {:,} mapped pairs; size {}; Adler-32 {}.".format(
                item["path"], item["blob_bytes"], item["mapped_pairs"],
                item["envelope_size"], item["envelope_adler32"]
            )
        )
    lines.extend([
        "",
        "## Outputs",
        "",
        "- {}".format(OLD_TO_NEW.relative_to(ROOT).as_posix()),
        "- {}".format(NEW_TO_OLD.relative_to(ROOT).as_posix()),
        "- {}".format(SUMMARY.relative_to(ROOT).as_posix()),
        "",
        "## Reproduction",
        "",
        "    py pxg_extract_clientid_mappings.py",
        "",
        "## Interpretation limits",
        "",
        "This is a verified client-ID translation table, not yet a ThingType category map. The next correlation must join these IDs against KDAT segment preambles, object labels and decoded resource groups before final DAT ThingType ordering can be assigned.",
    ])
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("Mapped old/new client ID pairs: {}".format(len(rows)))
    print("Old client ID slots: {}".format(len(old_to_new)))
    print("Unmapped old IDs: {}".format(len(old_to_new) - len(rows)))
    print("Old IDs: {}..{}".format(min(old_ids), max(old_ids)))
    print("New IDs: {}..{}".format(min(new_ids), max(new_ids)))
    print("Output: {}".format(OLD_TO_NEW))
    print("Output: {}".format(NEW_TO_OLD))
    print("Report: {}".format(REPORT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
