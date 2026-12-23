#!/usr/bin/env python3
"""Rebuild LuaJIT prototype parent/child links and FNEW closure captures.

Run from the repository root:
    py pxg_reconstruct_luajit_proto_tree.py
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from pxg_salsa20_8 import transform_generic_resource, validate_generic_envelope
from pxg_extract_clientid_mappings import instruction_fields, parse_luajit

ROOT = Path(__file__).resolve().parent
MODULES = (ROOT / "assets/init.klua", ROOT / "assets/init.klua32")
OUTPUT_DIR = ROOT / "Saidas/pxg_init_proto_tree_20261223"

OP_FNEW = 51
OP_KSTR = 39
OP_KSHORT = 41
OP_MOV = 18
OP_UGET = 45
OP_CAT = 37
OP_GGET = 54
OP_TGETS = 57
OP_TDUP = 53
OP_TNEW = 52
OP_CALL = 66
PROTO_UV_LOCAL = 0x8000
PROTO_UV_IMMUTABLE = 0x4000

OP_NAMES = (
    "ISLT", "ISGE", "ISLE", "ISGT", "ISEQV", "ISNEV", "ISEQS", "ISNES",
    "ISEQN", "ISNEN", "ISEQP", "ISNEP", "ISTC", "ISFC", "IST", "ISF",
    "ISTYPE", "ISNUM", "MOV", "NOT", "UNM", "LEN", "ADDVN", "SUBVN",
    "MULVN", "DIVVN", "MODVN", "ADDNV", "SUBNV", "MULNV", "DIVNV",
    "MODNV", "ADDVV", "SUBVV", "MULVV", "DIVVV", "MODVV", "POW", "CAT",
    "KSTR", "KCDATA", "KSHORT", "KNUM", "KPRI", "KNIL", "UGET", "USETV",
    "USETS", "USETN", "USETP", "UCLO", "FNEW", "TNEW", "TDUP", "GGET",
    "GSET", "TGETV", "TGETS", "TGETB", "TGETR", "TSETV", "TSETS",
    "TSETB", "TSETM", "TSETR", "CALLM", "CALL", "CALLMT", "CALLT",
    "ITERC", "ITERN", "VARG", "ISNEXT", "RETM", "RET", "RET0", "RET1",
    "FORI", "JFORI", "FORL", "IFORL", "JFORL", "ITERL", "IITERL",
    "JITERL", "LOOP", "ILOOP", "JLOOP", "JMP", "FUNCF", "IFUNCF",
    "JFUNCF", "FUNCV", "IFUNCV", "JFUNCV", "FUNCC", "FUNCCW",
)
DEST_A_OPS = {
    OP_MOV, OP_KSTR, OP_KSHORT, 42, 43, 44, OP_UGET, OP_FNEW, 52, 53,
    OP_GGET, 56, OP_TGETS, 58, 59, OP_CALL, *range(22, 39),
}


class ProtoTreeError(ValueError):
    pass


def constant_string(proto: dict[str, Any], d: int) -> str | None:
    kgc = proto.get("kgc", [])
    index = len(kgc) - 1 - d
    if not 0 <= index < len(kgc):
        return None
    item = kgc[index]
    if item.get("kind") == "string":
        value = item.get("value")
        return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)
    return None


def strings_in_proto(proto: dict[str, Any]) -> list[str]:
    values = []
    for item in proto.get("kgc", []):
        if item.get("kind") == "string":
            value = item.get("value")
            values.append(value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value))
    return values


def plain_constant(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    if isinstance(value, tuple):
        return [plain_constant(item) for item in value]
    if isinstance(value, list):
        return [plain_constant(item) for item in value]
    if isinstance(value, dict):
        return {key: plain_constant(item) for key, item in value.items()}
    return value


def reconstruct_tree(prototypes: list[dict[str, Any]]) -> dict[str, Any]:
    stack: list[int] = []
    children: dict[int, dict[int, int]] = {i: {} for i in range(len(prototypes))}
    parent: dict[int, tuple[int, int]] = {}

    # lj_bcwrite.c serializes child prototypes first, visiting child KGC
    # references in reverse storage order. lj_bcread.c then reads KGC entries
    # forward and pops one prototype for every KGC_CHILD marker.
    for proto_index, proto in enumerate(prototypes):
        for kgc_index, constant in enumerate(proto.get("kgc", [])):
            if constant.get("kind") != "child":
                continue
            if not stack:
                raise ProtoTreeError(
                    "KGC child underflow at proto {} KGC {}".format(proto_index, kgc_index)
                )
            child_index = stack.pop()
            if child_index in parent:
                raise ProtoTreeError("prototype {} attached more than once".format(child_index))
            children[proto_index][kgc_index] = child_index
            parent[child_index] = (proto_index, kgc_index)
        stack.append(proto_index)

    if len(stack) != 1:
        raise ProtoTreeError("expected one root after stack reconstruction, found {}".format(stack))
    root_index = stack[0]
    if root_index != len(prototypes) - 1:
        raise ProtoTreeError(
            "root is proto {}, expected last serialized proto {}".format(root_index, len(prototypes) - 1)
        )
    if len(parent) != len(prototypes) - 1:
        raise ProtoTreeError(
            "tree has {} parent edges for {} non-root prototypes".format(len(parent), len(prototypes) - 1)
        )
    return {"root_index": root_index, "children": children, "parent": parent}


def decode_instruction(word: int, pc: int, proto: dict[str, Any]) -> dict[str, Any]:
    opcode, a, b, c, d = instruction_fields(word)
    name = OP_NAMES[opcode] if opcode < len(OP_NAMES) else "OP{}".format(opcode)
    row = {
        "pc": pc, "word": "{:08x}".format(word), "opcode_id": opcode,
        "opcode": name, "A": a, "B": b, "C": c, "D": d,
    }
    if opcode == OP_KSTR:
        row["literal"] = constant_string(proto, d)
    elif opcode == OP_GGET:
        row["global"] = constant_string(proto, d)
    elif opcode == OP_TGETS:
        row["field"] = constant_string(proto, c)
    elif opcode in (OP_FNEW, OP_TDUP):
        kgc_index = len(proto.get("kgc", [])) - 1 - d
        row["kgc_index"] = kgc_index
        constant = proto.get("kgc", [])[kgc_index] if 0 <= kgc_index < len(proto.get("kgc", [])) else None
        row["kgc_kind"] = constant.get("kind") if constant else None
        if opcode == OP_TDUP and constant and constant.get("kind") == "table":
            row["table_constant"] = plain_constant(constant.get("value"))
    return row


def resolve_register_writer(
    proto_index: int,
    register: int,
    before_pc: int,
    prototypes: list[dict[str, Any]],
    max_depth: int = 8,
) -> dict[str, Any]:
    proto = prototypes[proto_index]
    instructions = proto.get("instructions", [])
    for pc in range(min(before_pc, len(instructions)) - 1, -1, -1):
        word = instructions[pc]
        opcode, a, b, c, d = instruction_fields(word)
        if opcode not in DEST_A_OPS or a != register:
            continue
        instruction = decode_instruction(word, pc, proto)
        result: dict[str, Any] = {
            "proto": proto_index, "register": register, "writer": instruction,
        }
        if opcode == OP_KSTR:
            result["resolved_value"] = constant_string(proto, d)
        elif opcode == OP_KSHORT:
            result["resolved_value"] = d if d < 0x8000 else d - 0x10000
        elif opcode == OP_UGET:
            result["resolved_value"] = {"kind": "parent_upvalue", "index": d}
        elif opcode == OP_TDUP:
            kgc_index = len(proto.get("kgc", [])) - 1 - d
            constant = proto.get("kgc", [])[kgc_index] if 0 <= kgc_index < len(proto.get("kgc", [])) else None
            if constant and constant.get("kind") == "table":
                result["resolved_value"] = {
                    "kind": "table_constant",
                    "kgc_index": kgc_index,
                    "value": plain_constant(constant.get("value")),
                }
        elif opcode == OP_TNEW:
            result["resolved_value"] = {
                "kind": "new_table",
                "array_hint": b,
                "hash_hint": c,
            }
        elif opcode == OP_MOV and max_depth > 0:
            result["source_trace"] = resolve_register_writer(
                proto_index, b, pc, prototypes, max_depth - 1
            )
        elif opcode == OP_CAT and max_depth > 0:
            result["left_trace"] = resolve_register_writer(
                proto_index, b, pc, prototypes, max_depth - 1
            )
            result["right_trace"] = resolve_register_writer(
                proto_index, c, pc, prototypes, max_depth - 1
            )
            left = result["left_trace"].get("resolved_value")
            right = result["right_trace"].get("resolved_value")
            if isinstance(left, str) and isinstance(right, str):
                result["resolved_value"] = left + right
        elif opcode == OP_GGET:
            result["resolved_value"] = {"kind": "global", "name": constant_string(proto, d)}
        elif opcode == OP_TGETS:
            result["resolved_value"] = {
                "kind": "table_field", "name": constant_string(proto, c),
                "table_register": b,
            }
        elif opcode == OP_CALL:
            result["resolved_value"] = {
                "kind": "call_result", "call_base": a,
                "result_count_plus_one": b, "argument_count_plus_one": c,
            }
        return result
    return {
        "proto": proto_index, "register": register, "writer": None,
        "resolved_value": "no prior tracked writer",
    }


def analyze_module(path: Path) -> dict[str, Any]:
    encrypted = path.read_bytes()
    plaintext = transform_generic_resource(encrypted, path.name)
    size_ok, adler_ok, size_word, adler_word, _expected_adler = validate_generic_envelope(plaintext)
    if not size_ok or not adler_ok:
        raise ProtoTreeError("{}: generic resource envelope mismatch".format(path))

    dump = parse_luajit(plaintext[8:])
    if not dump["chunk_name"].endswith(path.name):
        raise ProtoTreeError("{}: chunk name mismatch".format(path))

    prototypes = dump["prototypes"]
    tree = reconstruct_tree(prototypes)
    root_index = tree["root_index"]
    parent_map = tree["parent"]
    child_map = tree["children"]
    fnew_edges: list[dict[str, Any]] = []

    for parent_index, proto in enumerate(prototypes):
        for pc, word in enumerate(proto.get("instructions", [])):
            opcode, a, _b, _c, d = instruction_fields(word)
            if opcode != OP_FNEW:
                continue
            kgc_index = len(proto.get("kgc", [])) - 1 - d
            child_index = child_map[parent_index].get(kgc_index)
            if child_index is None:
                raise ProtoTreeError(
                    "FNEW proto {} PC {} points at non-child KGC {}".format(parent_index, pc, kgc_index)
                )
            fnew_edges.append({
                "parent_proto": parent_index, "child_proto": child_index,
                "parent_kgc_index": kgc_index, "pc": pc,
                "destination_register": a,
            })

    fnew_by_child: dict[int, list[dict[str, Any]]] = {}
    for edge in fnew_edges:
        fnew_by_child.setdefault(edge["child_proto"], []).append(edge)

    closure_rows = []
    target_terms = {
        "loadSpr", "loadDat", "loadDatExtra",
        "setupCustomAssetsPath", "setupCustomThingsPath",
        "getCustomAssetsPath", "getCustomThingsPath",
        "addCustomAssetsPath", "addCustomThingsPath",
        "removeCustomAssetsPath", "removeCustomThingsPath",
    }
    for child_index, proto in enumerate(prototypes):
        proto_strings = strings_in_proto(proto)
        found = sorted(target_terms.intersection(proto_strings))
        if not found:
            continue
        parent = parent_map.get(child_index)
        edges = fnew_by_child.get(child_index, [])
        descriptors = proto.get("upvalue_descriptors", [])
        uv0 = None
        if descriptors:
            raw = int(descriptors[0])
            uv0 = {
                "raw_u16": raw,
                "is_local_register": bool(raw & PROTO_UV_LOCAL),
                "is_immutable": bool(raw & PROTO_UV_IMMUTABLE),
                "index": raw & 0xFF,
            }

        creation_sites = []
        for edge in edges:
            parent_index = edge["parent_proto"]
            pc = edge["pc"]
            site = {
                **edge,
                "parent_upvalue_count": prototypes[parent_index].get("upvalue_count", 0),
                "instructions_before_fnew": [
                    decode_instruction(prototypes[parent_index]["instructions"][at], at, prototypes[parent_index])
                    for at in range(max(0, pc - 8), pc)
                ],
            }
            if uv0 and uv0["is_local_register"]:
                site["captured_register_trace"] = resolve_register_writer(
                    parent_index, uv0["index"], pc, prototypes
                )
            elif uv0:
                site["inherited_parent_upvalue"] = uv0["index"]
            creation_sites.append(site)

        closure_rows.append({
            "prototype_index": child_index, "prototype_strings": proto_strings,
            "matched_function_names": found,
            "parent": (
                {"prototype_index": parent[0], "parent_kgc_index": parent[1]} if parent else None
            ),
            "upvalue_count": proto.get("upvalue_count", 0),
            "upvalue_descriptors": descriptors, "upvalue0": uv0,
            "creation_sites": creation_sites,
        })

    prototype_rows = []
    for proto_index, proto in enumerate(prototypes):
        parent = parent_map.get(proto_index)
        child_rows = [
            {"kgc_index": kgc_index, "prototype_index": child_index}
            for kgc_index, child_index in sorted(child_map[proto_index].items())
        ]
        prototype_rows.append({
            "prototype_index": proto_index, "is_root": proto_index == root_index,
            "parent": (
                {"prototype_index": parent[0], "parent_kgc_index": parent[1]} if parent else None
            ),
            "children": child_rows,
            "params": proto.get("params"), "frame_size": proto.get("frame_size"),
            "upvalue_count": proto.get("upvalue_count"),
            "upvalue_descriptors": proto.get("upvalue_descriptors", []),
            "instruction_count": len(proto.get("instructions", [])),
            "string_constants": strings_in_proto(proto),
        })

    return {
        "module": path.relative_to(ROOT).as_posix(),
        "encrypted_bytes": len(encrypted), "plaintext_bytes": len(plaintext),
        "envelope_size": size_word, "envelope_adler32": "{:08x}".format(adler_word),
        "chunk_name": dump["chunk_name"], "chunk_flags": dump["flags"],
        "prototype_count": len(prototypes), "root_prototype": root_index,
        "prototype_tree": prototype_rows, "fnew_edges": fnew_edges,
        "target_closures": closure_rows,
    }


def self_test() -> int:
    # Serialized order: child for KGC slot 1, then child for slot 0, parent,
    # then a root that captures the parent. The reader pops in KGC order.
    prototypes = [
        {"kgc": []}, {"kgc": []},
        {"kgc": [{"kind": "child"}, {"kind": "child"}]},
        {"kgc": [{"kind": "child"}]},
    ]
    tree = reconstruct_tree(prototypes)
    expected = {
        "root_index": 3,
        "children": {0: {}, 1: {}, 2: {0: 1, 1: 0}, 3: {0: 2}},
        "parent": {1: (2, 0), 0: (2, 1), 2: (3, 0)},
    }
    if tree != expected:
        raise ProtoTreeError("prototype tree self-test mismatch: {}".format(tree))

    descriptor = PROTO_UV_LOCAL | PROTO_UV_IMMUTABLE | 7
    if not (descriptor & PROTO_UV_LOCAL) or (descriptor & 0xFF) != 7:
        raise ProtoTreeError("upvalue descriptor self-test failed")
    print("LuaJIT prototype tree self-test passed")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()

    results = [analyze_module(path) for path in MODULES]
    a, b = results
    if a["root_prototype"] != b["root_prototype"]:
        raise ProtoTreeError("64/32-bit root prototype indices differ")
    if a["prototype_count"] != b["prototype_count"]:
        raise ProtoTreeError("64/32-bit prototype counts differ")

    def signature(result: dict[str, Any]):
        return [
            (
                row["prototype_index"],
                row["matched_function_names"],
                row["parent"]["prototype_index"] if row["parent"] else None,
            )
            for row in result["target_closures"]
        ]

    if signature(a) != signature(b):
        raise ProtoTreeError("64/32-bit loader closure parent map differs")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for result in results:
        path = OUTPUT_DIR / (Path(result["module"]).name + ".json")
        path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# PXG init LuaJIT prototype tree and loader closure captures",
        "",
        "Date: 2026-12-23",
        "",
        "## Method",
        "",
        "LuaJIT's bytecode writer recursively serializes child prototypes before their parent. It visits child references in reverse KGC storage order; the reader processes KGC entries forward and pops a prototype for each KGC_CHILD marker. This audit reproduces that stack operation to recover parent/child edges.",
        "",
        "Upvalue descriptors follow upstream LuaJIT src/lj_obj.h and src/lj_func.c: bit 0x8000 marks a local-register capture; bit 0x4000 marks immutability; the low byte is the local register slot or parent-upvalue index.",
        "",
        "## Root and loader closures",
        "",
    ]
    for result in results:
        lines.extend([
            "### {}".format(result["module"]), "",
            "- Prototypes: {}".format(result["prototype_count"]),
            "- Recovered root prototype: {}".format(result["root_prototype"]),
            "- Envelope Adler-32: {}".format(result["envelope_adler32"]), "",
        ])
        for loader in result["target_closures"]:
            lines.extend([
                "#### Prototype {}: {}".format(
                    loader["prototype_index"], ", ".join(loader["matched_function_names"])
                ), "",
                "- Parent: {}".format(loader["parent"]["prototype_index"] if loader["parent"] else "root/none"),
                "- Parent KGC child slot: {}".format(loader["parent"]["parent_kgc_index"] if loader["parent"] else "n/a"),
                "- Upvalue 0: {}".format(json.dumps(loader["upvalue0"], sort_keys=True)),
            ])
            if not loader["creation_sites"]:
                lines.append("- FNEW creation site: not found")
            for site in loader["creation_sites"]:
                lines.append(
                    "- FNEW in parent proto {} PC {} -> child proto {}; destination R{}.".format(
                        site["parent_proto"], site["pc"], site["child_proto"], site["destination_register"]
                    )
                )
                if "captured_register_trace" in site:
                    lines.append(
                        "  - Captured-register last writer: {}".format(
                            json.dumps(site["captured_register_trace"], sort_keys=True)
                        )
                    )
                elif "inherited_parent_upvalue" in site:
                    lines.append("  - Inherits parent upvalue {}.".format(site["inherited_parent_upvalue"]))
            lines.append("")

    lines.extend([
        "## Interpretation limits", "",
        "A local upvalue descriptor identifies the parent register captured at the FNEW site. The last-writer trace is a static provenance hint, not a full virtual-machine execution. If the register was assigned by a CALL or table lookup, the trace preserves that unresolved producer instead of guessing its return value.",
        "",
        "The closure tree identifies both the loader prefixes and the parent-local option tables captured by the custom path setup functions. TDUP-backed tables are emitted with their literal entries. It does not by itself prove the native file extension or how g_things.loadDat parses KDAT; those remain separate native-loader questions.",
        "",
        "## Reproduction", "",
        "    py pxg_reconstruct_luajit_proto_tree.py --self-test",
        "    py pxg_reconstruct_luajit_proto_tree.py", "",
        "Outputs:",
        "",
        "- Saidas/pxg_init_proto_tree_20261223/init.klua.json",
        "- Saidas/pxg_init_proto_tree_20261223/init.klua32.json",
        "- Saidas/pxg_init_proto_tree_20261223/pxg_init_proto_tree_20261223.md",
    ])
    (OUTPUT_DIR / "pxg_init_proto_tree_20261223.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )

    print("64-bit root prototype: {}".format(a["root_prototype"]))
    print("32-bit root prototype: {}".format(b["root_prototype"]))
    for result in results:
        for loader in result["target_closures"]:
            print(
                "{} proto {} {} -> parent {}, upvalue0 {}".format(
                    result["module"], loader["prototype_index"],
                    ",".join(loader["matched_function_names"]),
                    loader["parent"]["prototype_index"] if loader["parent"] else None,
                    loader["upvalue0"],
                )
            )
    print("Output: {}".format(OUTPUT_DIR))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
