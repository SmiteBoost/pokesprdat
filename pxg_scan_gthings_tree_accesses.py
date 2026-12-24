#!/usr/bin/env python3
"""Find g_things tree-field accesses in functions that load the global manager."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from capstone import Cs, CS_ARCH_X86, CS_MODE_64, CS_AC_READ, CS_AC_WRITE
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_REG_RIP, X86_REG_RBP, X86_REG_RSP

from pxg_scan_native_pe_loader_xrefs import (
    PEImage,
    locate_function,
    runtime_functions,
)

ROOT = Path(__file__).resolve().parent
DEFAULT_IMAGE = ROOT / "pxgme.exe"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_gthings_tree_accesses_20261224"
GLOBAL_POINTER_RVA = 0x1178990
TREE_OFFSETS = {0x208: "tree_header_sentinel", 0x210: "tree_root"}


def rip_target_rva(address: int, size: int, displacement: int, image_base: int) -> int:
    return address + size + displacement - image_base


def access_label(access: int) -> str:
    labels = []
    if access & CS_AC_READ:
        labels.append("read")
    if access & CS_AC_WRITE:
        labels.append("write")
    return "+".join(labels) if labels else "unknown"


def is_object_base_register(register_id: int) -> bool:
    return register_id not in (X86_REG_RSP, X86_REG_RBP)


def self_test() -> None:
    assert rip_target_rva(0x14028EDD0, 7, 0x00EE9BB9, 0x140000000) == GLOBAL_POINTER_RVA
    assert access_label(CS_AC_READ) == "read"
    assert access_label(CS_AC_WRITE) == "write"
    assert access_label(CS_AC_READ | CS_AC_WRITE) == "read+write"
    assert is_object_base_register(1)
    assert not is_object_base_register(X86_REG_RSP)
    assert not is_object_base_register(X86_REG_RBP)
    print("g_things tree access scanner self-test: PASS")


def scan(image_path: Path) -> dict[str, Any]:
    image = PEImage.load(image_path)
    if not image.is_64:
        raise ValueError("The native target is a 64-bit PE")

    functions = runtime_functions(image)
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True

    pointer_xrefs = []
    caller_ranges: dict[int, tuple[int, int, int]] = {}
    for section in image.sections:
        if not (section.characteristics & 0x20000000):
            continue
        base_va = image.image_base + section.virtual_address
        for insn in decoder.disasm(image.raw_bytes_for_section(section), base_va):
            fn = locate_function(insn.address - image.image_base, functions)
            if fn is None:
                continue
            for operand in insn.operands:
                if operand.type != X86_OP_MEM or operand.mem.base != X86_REG_RIP:
                    continue
                target = rip_target_rva(insn.address, insn.size, operand.mem.disp, image.image_base)
                if target != GLOBAL_POINTER_RVA:
                    continue
                pointer_xrefs.append({
                    "source_rva": "0x{:06X}".format(insn.address - image.image_base),
                    "function_start_rva": "0x{:06X}".format(fn[0]),
                    "mnemonic": insn.mnemonic,
                    "operands": insn.op_str,
                })
                caller_ranges[fn[0]] = fn

    access_rows = []
    hit_functions = []
    for fn_start, fn in sorted(caller_ranges.items()):
        section = image.section_for_rva(fn[0])
        offset = image.rva_to_offset(fn[0])
        if section is None or offset is None or fn[1] - fn[0] > 0x20000:
            continue
        section_end = min(len(image.data), section.raw_offset + section.raw_size)
        end = min(section_end, offset + fn[1] - fn[0])
        instructions = list(decoder.disasm(image.data[offset:end], image.image_base + fn[0]))
        hits = []
        for index, insn in enumerate(instructions):
            for operand_index, operand in enumerate(insn.operands):
                if operand.type != X86_OP_MEM or not is_object_base_register(operand.mem.base):
                    continue
                disp = int(operand.mem.disp)
                if disp not in TREE_OFFSETS:
                    continue
                hit = {
                    "rva": "0x{:06X}".format(insn.address - image.image_base),
                    "offset": "0x{:X}".format(disp),
                    "field": TREE_OFFSETS[disp],
                    "base_register": insn.reg_name(operand.mem.base),
                    "index_register": insn.reg_name(operand.mem.index),
                    "scale": operand.mem.scale,
                    "access": access_label(operand.access),
                    "mnemonic": insn.mnemonic,
                    "operands": insn.op_str,
                    "bytes": insn.bytes.hex(" "),
                    "operand_index": operand_index,
                }
                hits.append(hit)
                access_rows.append({
                    "function_start_rva": "0x{:06X}".format(fn[0]),
                    "function_end_rva": "0x{:06X}".format(fn[1]),
                    **hit,
                })
        if hits:
            windows = []
            hit_indices = []
            for index, insn in enumerate(instructions):
                if any(hit["rva"] == "0x{:06X}".format(insn.address - image.image_base) for hit in hits):
                    hit_indices.append(index)
            included = set()
            for index in hit_indices:
                included.update(range(max(0, index - 6), min(len(instructions), index + 7)))
            for index in sorted(included):
                insn = instructions[index]
                windows.append({
                    "rva": "0x{:06X}".format(insn.address - image.image_base),
                    "bytes": insn.bytes.hex(" "),
                    "mnemonic": insn.mnemonic,
                    "operands": insn.op_str,
                })
            hit_functions.append({
                "start_rva": "0x{:06X}".format(fn[0]),
                "end_rva": "0x{:06X}".format(fn[1]),
                "size": fn[1] - fn[0],
                "hits": hits,
                "context_instructions": windows,
            })

    return {
        "status": "PASS",
        "image": str(image_path),
        "global_pointer_rva": "0x{:06X}".format(GLOBAL_POINTER_RVA),
        "pointer_xref_count": len(pointer_xrefs),
        "pointer_caller_function_count": len(caller_ranges),
        "pointer_xrefs": pointer_xrefs,
        "tree_field_access_count": len(access_rows),
        "functions_with_tree_field_accesses": hit_functions,
        "tree_field_accesses": access_rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--image", type=Path, default=DEFAULT_IMAGE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0

    result = scan(args.image)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "gthings_tree_accesses.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    fields = [
        "function_start_rva", "function_end_rva", "rva", "offset", "field",
        "base_register", "index_register", "scale", "access", "mnemonic",
        "operands", "bytes", "operand_index",
    ]
    with (args.output_dir / "gthings_tree_accesses.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(result["tree_field_accesses"])

    lines = [
        "# g_things tree-field access scan", "",
        "- Image: {}".format(result["image"]),
        "- Global pointer slot RVA: {}".format(result["global_pointer_rva"]),
        "- Pointer-slot xrefs: {}".format(result["pointer_xref_count"]),
        "- Caller functions: {}".format(result["pointer_caller_function_count"]),
        "- Tree-field accesses: {}".format(result["tree_field_access_count"]),
        "- Functions with tree-field accesses: {}".format(len(result["functions_with_tree_field_accesses"])),
        "",
        "| Function | Instruction RVA | Field | Access | Instruction |",
        "|---|---|---|---|---|",
    ]
    for row in result["tree_field_accesses"]:
        lines.append("| {} | {} | {} ({}) | {} | {} {} |".format(
            row["function_start_rva"], row["rva"], row["field"], row["offset"],
            row["access"], row["mnemonic"], row["operands"]
        ))
    for fn in result["functions_with_tree_field_accesses"]:
        lines += [
            "", "## Function {}-{}".format(fn["start_rva"], fn["end_rva"]), "",
            "Tree-field hits: {}".format(json.dumps(fn["hits"], sort_keys=True)),
            "", "| RVA | Bytes | Instruction |", "|---|---|---|",
        ]
        for insn in fn["context_instructions"]:
            lines.append("| {} | {} | {} {} |".format(
                insn["rva"], insn["bytes"], insn["mnemonic"], insn["operands"]
            ))
    lines += [
        "",
        "This scan follows every function with a RIP-relative load of the g_things global pointer slot, then searches its disassembly for accesses at object offsets +0x208 and +0x210. Stack-frame references based on RSP/RBP are excluded because matching local stack offsets are not object-field accesses. Register provenance is not proven for every remaining displacement; a candidate write is not by itself proof of a tree insertion.",
        "",
    ]
    (args.output_dir / "gthings_tree_accesses.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )
    print("\n".join(lines[:12]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
