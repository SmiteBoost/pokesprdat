#!/usr/bin/env python3
"""Inspect LuaJIT bytecode for a selected encrypted PXG module prototype."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from pxg_salsa20_8 import transform_generic_resource, validate_generic_envelope
from pxg_extract_clientid_mappings import parse_luajit, instruction_fields

ROOT = Path(__file__).resolve().parent
TARGET = ROOT / "assets/modules/game_management/animations.klua"
OUTPUT_DIR = ROOT / "Saidas/pxg_luajit_target_disassembly_20261223"

# LuaJIT 2.1 BCDEF order from src/lj_bc.h.
OPCODE_NAMES = (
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
    "JITERL", "LOOP", "ILOOP", "JLOOP", "JMP", "BNOT", "BAND", "BOR",
    "BXOR", "BSHL", "BSHR", "BSAR", "FUNCF", "IFUNCF", "JFUNCF",
    "FUNCV", "IFUNCV", "JFUNCV", "FUNCC", "FUNCCW",
)
KGC_OPERAND_D_OPS = {"ISEQS", "ISNES", "KSTR", "KCDATA", "TDUP", "GGET", "GSET", "FNEW"}
KGC_OPERAND_C_OPS = {"TGETS", "TSETS"}
KNUM_OPERAND_D_OPS = {"ISEQN", "ISNEN", "KNUM"}
# LuaJIT v2.1 BCDEF marks the numeric operand as C for both VN and NV families.
KNUM_OPERAND_C_OPS = {
    "ADDVN", "SUBVN", "MULVN", "DIVVN", "MODVN",
    "ADDNV", "SUBNV", "MULNV", "DIVNV", "MODNV",
}
JUMP_OPS = {"UCLO", "ISNEXT", "FORI", "JFORI", "FORL", "IFORL", "ITERL", "IITERL", "LOOP", "ILOOP", "JMP"}
BCBIAS_J = 0x8000


def describe_constant(value: Any) -> Any:
    if isinstance(value, bytes):
        return {
            "type": "bytes",
            "hex": value.hex(),
            "text": value.decode("utf-8", "replace"),
        }
    if isinstance(value, tuple):
        return [describe_constant(item) for item in value]
    if isinstance(value, list):
        return [describe_constant(item) for item in value]
    if isinstance(value, dict):
        return {key: describe_constant(item) for key, item in value.items()}
    return value


def kgc_text(value: dict[str, Any]) -> str:
    if value.get("kind") == "string":
        raw = value.get("value", b"")
        return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
    if value.get("kind") == "table":
        table = value.get("value", {})
        return "table(array={}, hash={})".format(
            table.get("array_count"), table.get("hash_count")
        )
    return value.get("kind", "unknown")


def inspect_instruction(
    index: int,
    word: int,
    kgc: list[dict[str, Any]],
    knum: list[Any],
) -> dict[str, Any]:
    opcode, a, b, c, d = instruction_fields(word)
    name = OPCODE_NAMES[opcode] if opcode < len(OPCODE_NAMES) else "OP_{}".format(opcode)
    row: dict[str, Any] = {
        "pc": index,
        "word_hex": "{:08x}".format(word),
        "opcode": opcode,
        "name": name,
        "A": a,
        "B": b,
        "C": c,
        "D": d,
        "kgc_mode": "",
        "kgc_operand": "",
        "kgc_index_reverse": "",
        "kgc_value": "",
        "knum_mode": "",
        "knum_operand": "",
        "knum_index_reverse": "",
        "knum_value": "",
        "signed_D": "",
        "jump_offset": "",
        "jump_target": "",
    }

    if name in KGC_OPERAND_D_OPS:
        operand, mode = d, "D"
    elif name in KGC_OPERAND_C_OPS:
        operand, mode = c, "C"
    else:
        operand, mode = None, ""

    if operand is not None:
        constant_index = len(kgc) - 1 - operand
        row["kgc_mode"] = mode
        row["kgc_operand"] = operand
        row["kgc_index_reverse"] = constant_index
        row["kgc_value"] = (
            kgc_text(kgc[constant_index])
            if 0 <= constant_index < len(kgc)
            else "<out of range>"
        )

    if name in KNUM_OPERAND_D_OPS:
        operand, mode = d, "D"
    elif name in KNUM_OPERAND_C_OPS:
        operand, mode = c, "C"
    else:
        operand, mode = None, ""

    if operand is not None:
        constant_index = len(knum) - 1 - operand
        row["knum_mode"] = mode
        row["knum_operand"] = operand
        row["knum_index_reverse"] = constant_index
        row["knum_value"] = (
            json.dumps(describe_constant(knum[constant_index]), ensure_ascii=False)
            if 0 <= constant_index < len(knum)
            else "<out of range>"
        )

    if name == "KSHORT":
        row["signed_D"] = d if d < 0x8000 else d - 0x10000
    if name in JUMP_OPS:
        offset = d - BCBIAS_J
        row["jump_offset"] = offset
        row["jump_target"] = index + 1 + offset
    return row


def decode_upvalue_descriptor(value: int) -> dict[str, Any]:
    local = bool(value & 0x8000)
    immutable = bool(value & 0x4000)
    if local:
        return {
            "raw": value,
            "kind": "parent_local",
            "slot": value & 0x00FF,
            "immutable": immutable,
        }
    return {
        "raw": value,
        "kind": "parent_upvalue",
        "index": value & 0x3FFF,
        "immutable": immutable,
    }


def map_serialized_prototype_tree(
    prototypes: list[dict[str, Any]],
) -> dict[str, Any]:
    """Map parent KGC child constants to flat prototype indexes.

    LuaJIT bcwrite_proto recursively emits child prototypes before the parent.
    Its traversal walks the internal KGC pointer array backwards; because KGC
    bytecode operands reverse-index the parsed KGC list, children are emitted
    in descending parsed KGC index. Reconstruct the post-order sequence back
    from the final root prototype.
    """
    if not prototypes:
        raise ValueError("No prototypes to map")

    root_index = len(prototypes) - 1
    cursor = root_index - 1
    edges: list[dict[str, Any]] = []
    visited: set[int] = {root_index}

    def consume(parent_index: int, current_cursor: int) -> int:
        nonlocal edges, visited
        parent = prototypes[parent_index]
        child_kgc_indexes = [
            index for index, item in enumerate(parent.get("kgc", []))
            if item.get("kind") == "child"
        ]
        # Children are serialized in descending parsed KGC order. Reversing
        # that order reconstructs the final child subtree first.
        for kgc_index in sorted(child_kgc_indexes):
            child_index = current_cursor
            if child_index < 0:
                raise ValueError(
                    "Prototype tree underflow at parent {} KGC {}".format(
                        parent_index, kgc_index
                    )
                )
            if child_index in visited:
                raise ValueError("Prototype {} assigned more than once".format(child_index))
            visited.add(child_index)
            edges.append({
                "parent_prototype_index": parent_index,
                "child_kgc_index": kgc_index,
                "child_prototype_index": child_index,
            })
            current_cursor = consume(child_index, current_cursor - 1)
        return current_cursor

    remaining = consume(root_index, cursor)
    if remaining != -1 or len(visited) != len(prototypes):
        raise ValueError(
            "Prototype tree mismatch: remaining_cursor={}, assigned={}/{}".format(
                remaining, len(visited), len(prototypes)
            )
        )

    return {
        "root_prototype_index": root_index,
        "serialized_child_edges": sorted(
            edges,
            key=lambda item: (
                item["parent_prototype_index"], item["child_kgc_index"]
            ),
        ),
    }


def inspect_module(path: Path, prototype_index: int, include_all: bool = False) -> dict[str, Any]:
    path = path.resolve()
    encrypted = path.read_bytes()
    plaintext = transform_generic_resource(encrypted, path.name)
    size_ok, adler_ok, size_word, adler_word, expected_adler = (
        validate_generic_envelope(plaintext)
    )
    if not size_ok or not adler_ok:
        raise ValueError(
            "Envelope validation failed: size_ok={}, adler_ok={}".format(size_ok, adler_ok)
        )

    bytecode = parse_luajit(plaintext[8:])
    if bytecode["chunk_name"]:
        if not bytecode["chunk_name"].endswith(path.name):
            raise ValueError("Chunk-name mismatch: {!r}".format(bytecode["chunk_name"]))
    elif not (bytecode["flags"] & 0x02):
        raise ValueError("Empty chunk name without stripped-debug flag")
    prototypes = bytecode["prototypes"]
    if not 0 <= prototype_index < len(prototypes):
        raise IndexError(
            "Prototype {} is outside 0..{}".format(prototype_index, len(prototypes) - 1)
        )

    summaries = []
    for index, proto in enumerate(prototypes):
        strings = []
        for kgc_index, constant in enumerate(proto.get("kgc", [])):
            if constant.get("kind") == "string":
                value = constant.get("value", b"")
                strings.append({
                    "kgc_index": kgc_index,
                    "text": value.decode("utf-8", "replace"),
                })
        summaries.append({
            "prototype_index": index,
            "flags": proto.get("flags"),
            "params": proto.get("params"),
            "frame_size": proto.get("frame_size"),
            "upvalue_count": proto.get("upvalue_count"),
            "instruction_count": len(proto.get("instructions", [])),
            "kgc_count": len(proto.get("kgc", [])),
            "string_constants": strings,
            "has_target_terms": any(
                term in item["text"].casefold()
                for item in strings
                for term in (
                    "thingtype", "getthingtypes", "thingcategory", "g_things",
                    "effectid", "missileid", "itemid", "creatureid"
                )
            ),
        })

    proto = prototypes[prototype_index]
    kgc = proto.get("kgc", [])
    knum = proto.get("knum", [])
    constants = [
        {
            "kgc_index": index,
            "kind": value.get("kind"),
            "value": describe_constant(value),
            "text": kgc_text(value),
        }
        for index, value in enumerate(kgc)
    ]
    instructions = [
        inspect_instruction(index, word, kgc, knum)
        for index, word in enumerate(proto.get("instructions", []))
    ]
    keywords = (
        "ThingCategory", "ThingType", "getThingTypes", "g_things",
        "effectId", "missileId", "itemId", "creatureId",
    )
    relevant = [
        row for row in instructions
        if any(keyword.casefold() in row["kgc_value"].casefold() for keyword in keywords)
        or row["kgc_mode"]
        or row["knum_mode"]
        or row["name"] in {"GGET", "GSET", "TGETS", "TSETS", "CALL", "CALLM", "FNEW"}
    ]


    all_prototype_details = []
    if include_all:
        for proto_index, current in enumerate(prototypes):
            current_kgc = current.get("kgc", [])
            current_knum = current.get("knum", [])
            current_instructions = [
                inspect_instruction(index, word, current_kgc, current_knum)
                for index, word in enumerate(current.get("instructions", []))
            ]
            current_constants = []
            for constant_index, value in enumerate(current_kgc):
                current_constants.append({
                    "kgc_index": constant_index,
                    "kind": value.get("kind"),
                    "text": kgc_text(value),
                    "value": describe_constant(value),
                })
            child_indices = [
                item["kgc_index"]
                for item in current_constants
                if item["kind"] == "child"
            ]
            fnew_bindings = [
                {
                    "pc": item["pc"],
                    "kgc_index": item["kgc_index_reverse"],
                    "A": item["A"],
                }
                for item in current_instructions
                if item["name"] == "FNEW"
            ]
            descriptors = list(current.get("upvalue_descriptors", []))
            all_prototype_details.append({
                "prototype_index": proto_index,
                "metadata": {
                    key: current.get(key)
                    for key in (
                        "flags", "params", "frame_size", "upvalue_count",
                        "first_line", "line_span"
                    )
                },
                "instruction_count": len(current_instructions),
                "upvalue_descriptors": descriptors,
                "decoded_upvalue_descriptors": [
                    decode_upvalue_descriptor(value) for value in descriptors
                ],
                "kgc_constants": current_constants,
                "knum_constants": [
                    {"knum_index": index, "value": describe_constant(value)}
                    for index, value in enumerate(current_knum)
                ],
                "child_kgc_indices": child_indices,
                "fnew_bindings": fnew_bindings,
                "instructions": current_instructions,
            })

    prototype_tree = map_serialized_prototype_tree(prototypes)
    return {
        "source_path": path.relative_to(ROOT).as_posix(),
        "prototype_tree": prototype_tree,
        "encrypted_bytes": len(encrypted),
        "plaintext_bytes": len(plaintext),
        "envelope_size": size_word,
        "envelope_adler32": "{:08x}".format(adler_word),
        "computed_adler32": "{:08x}".format(expected_adler),
        "chunk_name": bytecode["chunk_name"],
        "chunk_flags": bytecode["flags"],
        "prototype_count": len(prototypes),
        "selected_prototype": prototype_index,
        "prototype_summaries": summaries,
        "selected_prototype_metadata": {
            key: proto.get(key)
            for key in (
                "flags", "params", "frame_size", "upvalue_count",
                "first_line", "line_span"
            )
        },
        "kgc_constants": constants,
        "knum_constants": [
            {"knum_index": index, "value": describe_constant(value)}
            for index, value in enumerate(knum)
        ],
        "instructions": instructions,
        "relevant_instructions": relevant,
        "all_prototype_details": all_prototype_details,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=TARGET)
    parser.add_argument("--prototype", type=int, default=25)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--all-prototypes", action="store_true")
    parser.add_argument(
        "--output-prefix",
        help="Filename prefix (defaults to the selected input module stem)",
    )
    parser.add_argument(
        "--require-string",
        action="append",
        default=[],
        help="Require this exact KGC string in the selected prototype (repeatable)",
    )
    args = parser.parse_args()

    input_path = args.input.resolve()
    result = inspect_module(input_path, args.prototype, args.all_prototypes)
    selected = result["prototype_summaries"][args.prototype]["string_constants"]
    actual_strings = {item["text"] for item in selected}
    missing_strings = sorted(set(args.require_string) - actual_strings)
    if missing_strings:
        raise ValueError(
            "Prototype {} is missing required KGC strings: {}".format(
                args.prototype, ", ".join(missing_strings)
            )
        )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    prefix = args.output_prefix or args.input.stem
    stem = "{}_proto{}_".format(prefix, args.prototype)
    json_path = args.output_dir / (stem + "disassembly.json")
    csv_path = args.output_dir / (stem + "instructions.csv")
    report_path = args.output_dir / (stem + "disassembly.md")

    json_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    rows = result["instructions"]
    fields = list(rows[0]) if rows else [
        "pc", "word_hex", "opcode", "name", "A", "B", "C", "D",
        "kgc_mode", "kgc_operand", "kgc_index_reverse", "kgc_value",
        "knum_mode", "knum_operand", "knum_index_reverse", "knum_value",
        "signed_D", "jump_offset", "jump_target"
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        "# LuaJIT {} prototype {} disassembly".format(args.input.name, args.prototype),
        "",
        "Source: {}".format(result["source_path"]),
        "Chunk: {}".format(result["chunk_name"]),
        "Encrypted bytes: {}".format(result["encrypted_bytes"]),
        "Envelope size valid: {}".format(result["envelope_size"] == result["plaintext_bytes"] - 8),
        "Envelope Adler-32: {}".format(result["envelope_adler32"]),
        "Prototype count: {}".format(result["prototype_count"]),
        "Selected prototype: {}".format(result["selected_prototype"]),
        "Selected instruction count: {}".format(len(rows)),
        "",
        "## Prototype summaries",
        "",
        "| Proto | Instructions | KGC | Params | Frame | Target terms |",
        "|---:|---:|---:|---:|---:|---|",
    ]
    for item in result["prototype_summaries"]:
        lines.append("| {} | {} | {} | {} | {} | {} |".format(
            item["prototype_index"], item["instruction_count"], item["kgc_count"],
            item["params"], item["frame_size"], "yes" if item["has_target_terms"] else ""
        ))
    lines.extend([
        "",
        "## Selected KGC constants",
        "",
        "| Index | Kind | Value |",
        "|---:|---|---|",
    ])
    for item in result["kgc_constants"]:
        lines.append("| {} | {} | {} |".format(
            item["kgc_index"], item["kind"], item["text"].replace("|", "\\|")
        ))
    lines.extend([
        "",
        "## KNUM constants",
        "",
        "| Index | Value |",
        "|---:|---|",
    ])
    for item in result["knum_constants"]:
        lines.append("| {} | {} |".format(
            item["knum_index"],
            json.dumps(item["value"], ensure_ascii=False).replace("|", "\\|")
        ))
    lines.extend([
        "",
        "## All instructions",
        "",
        "| PC | Word | Opcode | A | B | C | D | KGC mode | KGC | KNUM mode | KNUM | Jump target |",
        "|---:|---|---|---:|---:|---:|---:|---|---|---|---|---:|",
    ])
    for item in rows:
        lines.append("| {} | {} | {} | {} | {} | {} | {} | {}:{} | {} | {}:{} | {} | {} |".format(
            item["pc"], item["word_hex"], item["name"], item["A"], item["B"],
            item["C"], item["D"], item["kgc_mode"], item["kgc_operand"],
            str(item["kgc_value"]).replace("|", "\\|"),
            item["knum_mode"], item["knum_operand"],
            str(item["knum_value"]).replace("|", "\\|"),
            item["jump_target"]
        ))
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if args.all_prototypes:
        all_json = args.output_dir / (prefix + "_all_prototypes.json")
        all_md = args.output_dir / (prefix + "_all_prototypes.md")
        all_csv = args.output_dir / (prefix + "_all_prototypes_instructions.csv")
        all_json.write_text(
            json.dumps(result["all_prototype_details"], indent=2) + "\n",
            encoding="utf-8",
        )

        rows = []
        for proto_detail in result["all_prototype_details"]:
            for instruction in proto_detail["instructions"]:
                rows.append({
                    "prototype_index": proto_detail["prototype_index"],
                    "prototype_first_line": proto_detail["metadata"]["first_line"],
                    "prototype_line_span": proto_detail["metadata"]["line_span"],
                    "prototype_params": proto_detail["metadata"]["params"],
                    "prototype_frame_size": proto_detail["metadata"]["frame_size"],
                    **instruction,
                })
        if rows:
            with all_csv.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(
                    handle, fieldnames=list(rows[0]), lineterminator="\n"
                )
                writer.writeheader()
                writer.writerows(rows)

        all_lines = [
            "# All LuaJIT prototypes: {}".format(args.input.name),
            "",
            "Chunk: {}".format(result["chunk_name"]),
            "Prototype count: {}".format(result["prototype_count"]),
            "All child constants are listed with their KGC indexes.",
            "Child prototype indexes are reconstructed from LuaJIT's recursive post-order serializer.",
            "Upvalue descriptors decode PROTO_UV_LOCAL=0x8000 and PROTO_UV_IMMUTABLE=0x4000.",
            "",
            "## Prototype summary",
            "",
            "| Proto | First line | Span | Instructions | Params | Frame | KGC | Child KGC indexes | Upvalues |",
            "|---:|---:|---:|---:|---:|---:|---:|---|---|",
        ]
        for item in result["all_prototype_details"]:
            meta = item["metadata"]
            all_lines.append("| {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
                item["prototype_index"], meta["first_line"], meta["line_span"],
                item["instruction_count"], meta["params"], meta["frame_size"],
                len(item["kgc_constants"]), ";".join(map(str, item["child_kgc_indices"])),
                json.dumps(item.get("decoded_upvalue_descriptors", []))
            ))
        all_lines.extend([
            "",
            "## Serialized prototype tree edges",
            "",
            "| Parent proto | Parent KGC child index | Child proto |",
            "|---:|---:|---:|",
        ])
        for edge in result["prototype_tree"]["serialized_child_edges"]:
            all_lines.append("| {} | {} | {} |".format(
                edge["parent_prototype_index"],
                edge["child_kgc_index"],
                edge["child_prototype_index"],
            ))
        for item in result["all_prototype_details"]:
            all_lines.extend([
                "",
                "## Prototype {}".format(item["prototype_index"]),
                "",
                "Metadata: {}".format(json.dumps(item["metadata"], sort_keys=True)),
                "Upvalue descriptors: {}".format(
                    json.dumps(item.get("decoded_upvalue_descriptors", []), sort_keys=True)
                ),
                "",
                "### KGC constants",
                "",
                "| KGC index | Kind | Constant |",
                "|---:|---|---|",
            ])
            for constant in item["kgc_constants"]:
                value = constant["value"]
                if constant["kind"] == "table":
                    text_value = json.dumps(value.get("value", {}), ensure_ascii=False)
                else:
                    text_value = constant["text"]
                all_lines.append("| {} | {} | {} |".format(
                    constant["kgc_index"], constant["kind"],
                    str(text_value).replace("|", "\\|")
                ))
            all_lines.extend([
                "",
                "FNEW bindings: {}".format(json.dumps(item["fnew_bindings"])),
                "",
                "### Instructions",
                "",
                "| PC | Opcode | A | B | C | D | KGC index | KGC value | KNUM value | Jump target |",
                "|---:|---|---:|---:|---:|---:|---:|---|---|---:|",
            ])
            for instruction in item["instructions"]:
                all_lines.append("| {} | {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
                    instruction["pc"], instruction["name"], instruction["A"],
                    instruction["B"], instruction["C"], instruction["D"],
                    instruction["kgc_index_reverse"],
                    str(instruction["kgc_value"]).replace("|", "\\|"),
                    str(instruction["knum_value"]).replace("|", "\\|"),
                    instruction["jump_target"],
                ))
        all_md.write_text("\n".join(all_lines) + "\n", encoding="utf-8")
        print("All prototypes JSON: {}".format(all_json))
        print("All prototypes CSV: {}".format(all_csv))
        print("All prototypes report: {}".format(all_md))

    print("Chunk: {}".format(result["chunk_name"]))
    print("Prototypes: {}".format(result["prototype_count"]))
    print("Selected proto {} instructions: {}".format(args.prototype, len(rows)))
    print("Relevant instructions: {}".format(len(result["relevant_instructions"])))
    print("JSON: {}".format(json_path))
    print("CSV: {}".format(csv_path))
    print("Report: {}".format(report_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
