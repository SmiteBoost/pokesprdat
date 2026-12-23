#!/usr/bin/env python3
"""Disassemble selected LuaJIT v2 prototypes from PXG game-management modules."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from typing import Any

from pxg_salsa20_8 import transform_generic_resource, validate_generic_envelope
from pxg_extract_clientid_mappings import parse_luajit, instruction_fields

ROOT = Path(__file__).resolve().parent
INPUTS = (
    "assets/modules/game_management/animations.klua",
    "assets/modules/game_management/animations.klua32",
)
TARGET_PROTOTYPES = (25, 27, 28)
OP_NAMES = (
    "ISLT", "ISGE", "ISLE", "ISGT", "ISEQV", "ISNEV", "ISEQS", "ISNES",
    "ISEQN", "ISNEN", "ISEQP", "ISNEP", "ISTC", "ISFC", "IST", "ISF",
    "ISTYPE", "ISNUM", "MOV", "NOT", "UNM", "LEN",
    "ADDVN", "SUBVN", "MULVN", "DIVVN", "MODVN",
    "ADDNV", "SUBNV", "MULNV", "DIVNV", "MODNV",
    "ADDVV", "SUBVV", "MULVV", "DIVVV", "MODVV", "POW", "CAT",
    "KSTR", "KCDATA", "KSHORT", "KNUM", "KPRI", "KNIL",
    "UGET", "USETV", "USETS", "USETN", "USETP", "UCLO", "FNEW",
    "TNEW", "TDUP", "GGET", "GSET", "TGETV", "TGETS", "TGETB", "TGETR",
    "TSETV", "TSETS", "TSETB", "TSETM", "TSETR",
    "CALLM", "CALL", "CALLMT", "CALLT", "ITERC", "ITERN", "VARG", "ISNEXT",
    "RETM", "RET", "RET0", "RET1",
    "FORI", "JFORI", "FORL", "IFORL", "JFORL",
    "ITERL", "IITERL", "JITERL", "LOOP", "ILOOP", "JLOOP", "JMP",
    "BNOT", "BAND", "BOR", "BXOR", "BSHL", "BSHR", "BSAR",
    "FUNCF", "IFUNCF", "JFUNCF", "FUNCV", "IFUNCV", "JFUNCV", "FUNCC", "FUNCCW",
)
# BCDEF operand metadata: ops with B=___ use the combined 16-bit D field;
# table property lookups/stores with B!=___ use the 8-bit C field.
KGC_D_OPS = {"ISEQS", "ISNES", "KSTR", "KCDATA", "TDUP", "GGET", "GSET", "FNEW"}
KGC_C_OPS = {"TGETS", "TSETS"}
KNUM_D_OPS = {"ISEQN", "ISNEN", "KNUM"}
KNUM_C_OPS = {"ADDVN", "SUBVN", "MULVN", "DIVVN", "MODVN", "ADDNV", "SUBNV", "MULNV", "DIVNV", "MODNV"}
BCBIAS_J = 0x8000
JUMP_OPS = {"UCLO", "ISNEXT", "FORI", "JFORI", "FORL", "IFORL", "ITERL", "IITERL", "LOOP", "ILOOP", "JMP"}
EXPECTED = {
    25: {"ThingCategory", "getThingTypes", "g_things"},
    27: {"setEffectId", "setMissileId"},
    28: {"setEffectId", "setMissileId"},
}


class DisassemblyError(ValueError):
    pass


def as_text(value: Any) -> str | None:
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    if isinstance(value, tuple) and len(value) >= 2 and value[0] == "string":
        return as_text(value[1])
    if isinstance(value, dict) and value.get("kind") == "string":
        return as_text(value.get("value"))
    return None


def json_value(value: Any) -> Any:
    text = as_text(value)
    if text is not None:
        return text
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, tuple):
        return [json_value(item) for item in value]
    if isinstance(value, list):
        return [json_value(item) for item in value]
    if isinstance(value, dict):
        if value.get("kind") == "table":
            inner = value.get("value", {})
            entries = inner.get("entries", []) if isinstance(inner, dict) else []
            array_count = inner.get("array_count", 0) if isinstance(inner, dict) else 0
            hash_count = inner.get("hash_count", 0) if isinstance(inner, dict) else 0
            array = [json_value(item) for item in entries[:array_count]]
            pairs = entries[array_count:array_count + hash_count * 2]
            hashed = [
                {"key": json_value(pairs[i]), "value": json_value(pairs[i + 1])}
                for i in range(0, len(pairs) - 1, 2)
            ]
            return {"array": array, "hash": hashed}
        return {str(key): json_value(item) for key, item in value.items()}
    return repr(value)


def reverse_ref(values: list[Any], operand: int) -> tuple[int, Any] | None:
    index = len(values) - 1 - operand
    return (index, values[index]) if 0 <= index < len(values) else None


def disassemble_instruction(pc: int, word: int, kgc: list[Any], knum: list[Any]) -> dict[str, Any]:
    opcode, a, b, c, d = instruction_fields(word)
    if opcode >= len(OP_NAMES):
        raise DisassemblyError("unknown opcode {} at PC {}".format(opcode, pc))
    name = OP_NAMES[opcode]
    result: dict[str, Any] = {
        "pc": pc, "word": "0x{:08X}".format(word), "opcode": opcode,
        "mnemonic": name, "A": a, "B": b, "C": c, "D": d,
    }
    if name in KGC_D_OPS:
        ref = reverse_ref(kgc, d)
        if ref is not None:
            index, value = ref
            result["KGC_D"] = {"operand": d, "index": index, "value": json_value(value)}
    if name in KGC_C_OPS:
        ref = reverse_ref(kgc, c)
        if ref is not None:
            index, value = ref
            result["KGC_C"] = {"operand": c, "index": index, "value": json_value(value)}
    if name in KNUM_D_OPS:
        ref = reverse_ref(knum, d)
        if ref is not None:
            index, value = ref
            result["KNUM_D"] = {"operand": d, "index": index, "value": json_value(value)}
    if name in KNUM_C_OPS:
        ref = reverse_ref(knum, c)
        if ref is not None:
            index, value = ref
            result["KNUM_C"] = {"operand": c, "index": index, "value": json_value(value)}
    if name == "KSHORT":
        result["signed_D"] = d if d < 0x8000 else d - 0x10000
    if name in JUMP_OPS:
        offset = d - BCBIAS_J
        result["jump_offset"] = offset
        result["jump_target"] = pc + 1 + offset
    if name in ("CALL", "CALLM", "CALLT", "CALLMT", "ITERC", "ITERN"):
        result["call_base_register"] = a
        result["argument_count_field_B"] = b
        result["result_count_field_C"] = c
    return result


def summarize_proto(proto: dict[str, Any], proto_index: int) -> dict[str, Any]:
    kgc = proto.get("kgc", [])
    knum = proto.get("knum", [])
    instructions = [
        disassemble_instruction(pc, word, kgc, knum)
        for pc, word in enumerate(proto.get("instructions", []))
    ]
    strings = []
    tables = []
    for index, constant in enumerate(kgc):
        value = as_text(constant)
        if value is not None:
            strings.append({"kgc_index": index, "value": value})
        elif isinstance(constant, dict) and constant.get("kind") == "table":
            tables.append({"kgc_index": index, "value": json_value(constant)})
    return {
        "prototype_index": proto_index,
        "flags": proto.get("flags"),
        "params": proto.get("params"),
        "frame_size": proto.get("frame_size"),
        "upvalue_count": proto.get("upvalue_count"),
        "instruction_count": len(instructions),
        "kgc_count": len(kgc),
        "knum_count": len(knum),
        "kgc_strings": strings,
        "kgc_tables": tables,
        "knum_constants": [
            {"knum_index": index, "value": json_value(value)}
            for index, value in enumerate(knum)
        ],
        "instructions": instructions,
    }


def read_module(path: Path, root: Path) -> dict[str, Any]:
    encrypted = path.read_bytes()
    plaintext = transform_generic_resource(encrypted, path.name)
    size_ok, adler_ok, size_word, adler_word, expected_adler = validate_generic_envelope(plaintext)
    if not size_ok or not adler_ok:
        raise DisassemblyError("K-resource envelope failed for {}".format(path))
    bytecode = parse_luajit(plaintext[8:])
    relative = path.relative_to(root).as_posix()
    if bytecode["chunk_name"]:
        if not bytecode["chunk_name"].endswith(relative):
            raise DisassemblyError("chunk-name mismatch for {}".format(relative))
    elif not (bytecode["flags"] & 0x02):
        raise DisassemblyError("empty chunk name without stripped-debug flag")
    if len(bytecode["prototypes"]) <= max(TARGET_PROTOTYPES):
        raise DisassemblyError("{} lacks target prototypes".format(relative))
    targets = {
        str(index): summarize_proto(bytecode["prototypes"][index], index)
        for index in TARGET_PROTOTYPES
    }
    return {
        "path": relative, "encrypted_bytes": len(encrypted),
        "plaintext_bytes": len(plaintext), "envelope_size": size_word,
        "envelope_adler32": "{:08x}".format(adler_word),
        "chunk_name": bytecode["chunk_name"], "chunk_flags": bytecode["flags"],
        "total_prototypes": len(bytecode["prototypes"]),
        "target_prototypes": targets,
    }


def self_test(root: Path) -> dict[str, Any]:
    modules = [read_module(root / path, root) for path in INPUTS]
    for module in modules:
        for proto_index, expected in EXPECTED.items():
            proto = module["target_prototypes"][str(proto_index)]
            values = {item["value"] for item in proto["kgc_strings"]}
            missing = expected - values
            if missing:
                raise DisassemblyError("{} proto {} missing anchors {}".format(module["path"], proto_index, sorted(missing)))
            if not proto["instruction_count"]:
                raise DisassemblyError("{} proto {} is empty".format(module["path"], proto_index))
    for proto_index in TARGET_PROTOTYPES:
        a = modules[0]["target_prototypes"][str(proto_index)]
        b = modules[1]["target_prototypes"][str(proto_index)]
        if a["instruction_count"] != b["instruction_count"]:
            raise DisassemblyError("32/64-bit instruction counts differ in proto {}".format(proto_index))
    jump_probe = disassemble_instruction(7, 0x800A0258, [], [])
    if jump_probe.get("jump_offset") != 10 or jump_probe.get("jump_target") != 18:
        raise DisassemblyError("LuaJIT jump-bias self-test failed")

    # BCDEF operand-mode probes: D-only opcodes have B=0; arithmetic
    # ADDVN/ADDNV families both read numeric constants from C.
    probe_kgc = [b"constant-C", b"constant-D", b"unused"]
    probe_knum = [11.0, 22.0, 33.0]
    gget_word = OP_NAMES.index("GGET") | (1 << 16)
    gget_probe = disassemble_instruction(0, gget_word, probe_kgc, probe_knum)
    if gget_probe.get("KGC_D", {}).get("value") != "constant-D" or "KGC_C" in gget_probe:
        raise DisassemblyError("GGET D-field constant self-test failed")

    tgets_word = OP_NAMES.index("TGETS") | (3 << 8) | (7 << 24) | (2 << 16)
    tgets_probe = disassemble_instruction(0, tgets_word, probe_kgc, probe_knum)
    if tgets_probe.get("KGC_C", {}).get("value") != "constant-C" or "KGC_D" in tgets_probe:
        raise DisassemblyError("TGETS C-field constant self-test failed")

    knum_word = OP_NAMES.index("KNUM") | (2 << 8) | (1 << 16)
    knum_probe = disassemble_instruction(0, knum_word, probe_kgc, probe_knum)
    if knum_probe.get("KNUM_D", {}).get("value") != 22.0:
        raise DisassemblyError("KNUM D-field constant self-test failed")

    addnv_word = OP_NAMES.index("ADDNV") | (4 << 8) | (7 << 24) | (2 << 16)
    addnv_probe = disassemble_instruction(0, addnv_word, probe_kgc, probe_knum)
    if addnv_probe.get("KNUM_C", {}).get("value") != 11.0 or "KNUM_B" in addnv_probe:
        raise DisassemblyError("ADDNV C-field constant self-test failed")
    return {
        "status": "PASS",
        "jump_bias_self_test": {
            "word": "0x800A0258",
            "offset": jump_probe["jump_offset"],
            "target_from_pc_7": jump_probe["jump_target"],
        },
        "modules": [
            {
                "path": item["path"],
                "total_prototypes": item["total_prototypes"],
                "targets": {
                    key: {
                        "instructions": value["instruction_count"],
                        "strings": [x["value"] for x in value["kgc_strings"]],
                    }
                    for key, value in item["target_prototypes"].items()
                },
            }
            for item in modules
        ],
    }


def build_report(root: Path, output_dir: Path) -> dict[str, Any]:
    modules = [read_module(root / path, root) for path in INPUTS]
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "pxg_animations_luajit_disassembly_20261223.json"
    md_path = output_dir / "pxg_animations_luajit_disassembly_20261223.md"
    result = {
        "status": "PASS",
        "opcode_reference": "LuaJIT v2.1 src/lj_bc.h BCDEF order",
        "modules": modules,
        "interpretation_limit": "Raw bytecode operands and literals only; not reconstructed Lua source or KDAT wire semantics.",
    }
    json_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# PXG game-management animations LuaJIT disassembly",
        "",
        "Instruction-level output for the 32-bit and 64-bit encrypted module builds.",
        "This is not reconstructed Lua source.",
        "Jump operands use LuaJIT BCBIAS_J=0x8000; constant operands follow BCDEF A/B/C mode metadata.",
    ]
    fence = chr(96) * 3
    for module in modules:
        lines.extend(["", "## " + module["path"], ""])
        for proto_index in TARGET_PROTOTYPES:
            proto = module["target_prototypes"][str(proto_index)]
            lines.extend([
                "### Prototype {}".format(proto_index),
                "",
                "- Instructions: {}".format(proto["instruction_count"]),
                "- KGC constants: {}".format(proto["kgc_count"]),
                "- KNUM constants: {}".format(proto["knum_count"]),
                "",
                "KNUM values:",
            ])
            lines.extend(
                "- KNUM[{}] = {}".format(
                    item["knum_index"],
                    json.dumps(item["value"], ensure_ascii=False)
                )
                for item in proto["knum_constants"]
            )
            lines.extend(["", "KGC strings:"])
            lines.extend("- KGC[{}] = {}".format(x["kgc_index"], x["value"]) for x in proto["kgc_strings"])
            lines.extend(["", fence + "text"])
            for ins in proto["instructions"]:
                annotations = []
                for key in ("KGC_D", "KGC_C", "KNUM_D", "KNUM_C"):
                    if key in ins:
                        annotations.append("{}={}".format(key, json.dumps(ins[key]["value"], ensure_ascii=False)))
                if "signed_D" in ins:
                    annotations.append("signed_D={}".format(ins["signed_D"]))
                if "jump_target" in ins:
                    annotations.append("target={}".format(ins["jump_target"]))
                suffix = " ; " + " | ".join(annotations) if annotations else ""
                lines.append(
                    "{pc:04d} {mnemonic:<8} A={A:3d} B={B:3d} C={C:3d} D={D:5d} {word}{suffix}".format(
                        suffix=suffix, **ins
                    )
                )
            lines.extend([fence, ""])
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "status": "PASS",
        "json": str(json_path),
        "markdown": str(md_path),
        "modules": [
            {
                "path": item["path"],
                "total_prototypes": item["total_prototypes"],
                "target_instruction_counts": {
                    key: value["instruction_count"] for key, value in item["target_prototypes"].items()
                },
            }
            for item in modules
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "Saidas/pxg_animations_luajit_disassembly_20261223")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        result = self_test(args.root.resolve()) if args.self_test else build_report(args.root.resolve(), args.output_dir.resolve())
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, DisassemblyError, ValueError, KeyError, IndexError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
