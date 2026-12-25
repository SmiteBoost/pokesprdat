#!/usr/bin/env python3
"""Disassemble g_things tree iterator helpers and their direct callees."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_IMM

from pxg_scan_native_pe_loader_xrefs import PEImage, locate_function, runtime_functions

ROOT = Path(__file__).resolve().parent
DEFAULT_IMAGE = ROOT / "pxgme.exe"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_gthings_tree_helpers_20261225"
FOCUS_RVAS = (0x28E770, 0x295430, 0x2851B0, 0x2B9F20, 0x28A7B0, 0x287470, 0x28CAD0, 0x21EC30, 0x21ECF0, 0x21F4C0, 0x21E890, 0x21E770, 0xEEF700, 0x28ECD0, 0x46FF70)


def self_test() -> None:
    assert FOCUS_RVAS == (0x28E770, 0x295430, 0x2851B0, 0x2B9F20, 0x28A7B0, 0x287470, 0x28CAD0, 0x21EC30, 0x21ECF0, 0x21F4C0, 0x21E890, 0x21E770, 0xEEF700, 0x28ECD0, 0x46FF70)
    print("g_things tree helper disassembler self-test: PASS")


def disassemble_function(image: PEImage, decoder: Cs, functions: list, start_rva: int) -> dict[str, Any] | None:
    fn = locate_function(start_rva, functions)
    if fn is None:
        return None
    section = image.section_for_rva(fn[0])
    offset = image.rva_to_offset(fn[0])
    if section is None or offset is None or fn[1] - fn[0] > 0x20000:
        return None
    section_end = min(len(image.data), section.raw_offset + section.raw_size)
    end = min(section_end, offset + fn[1] - fn[0])
    instructions = []
    call_targets = set()
    for insn in decoder.disasm(image.data[offset:end], image.image_base + fn[0]):
        row = {
            "rva": "0x{:06X}".format(insn.address - image.image_base),
            "bytes": insn.bytes.hex(" "),
            "mnemonic": insn.mnemonic,
            "operands": insn.op_str,
        }
        instructions.append(row)
        if insn.mnemonic == "call" and insn.operands and insn.operands[0].type == X86_OP_IMM:
            target_va = int(insn.operands[0].imm)
            if image.image_base <= target_va < image.image_base + 0x10000000:
                call_targets.add(target_va - image.image_base)
    return {
        "start_rva": "0x{:06X}".format(fn[0]),
        "end_rva": "0x{:06X}".format(fn[1]),
        "size": fn[1] - fn[0],
        "instructions": instructions,
        "direct_call_target_rvas": ["0x{:06X}".format(x) for x in sorted(call_targets)],
    }


def scan(image_path: Path) -> dict[str, Any]:
    image = PEImage.load(image_path)
    if not image.is_64:
        raise ValueError("The native target is a 64-bit PE")
    functions = runtime_functions(image)
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True

    primary = []
    callees = set()
    for rva in FOCUS_RVAS:
        result = disassemble_function(image, decoder, functions, rva)
        if result is None:
            raise RuntimeError("No runtime-function entry for 0x{:X}".format(rva))
        primary.append(result)
        callees.update(int(x, 16) for x in result["direct_call_target_rvas"])

    callee_results = []
    for rva in sorted(callees):
        if any(int(x["start_rva"], 16) == rva for x in primary):
            continue
        result = disassemble_function(image, decoder, functions, rva)
        if result is not None:
            callee_results.append(result)
    return {
        "status": "PASS",
        "image": str(image_path),
        "focus_functions": primary,
        "direct_callees": callee_results,
        "direct_call_target_count": len(callees),
        "disassembled_callee_count": len(callee_results),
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
    (args.output_dir / "gthings_tree_helpers.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    lines = [
        "# g_things tree helper disassembly", "",
        "- Focus functions: {}".format(", ".join("0x{:X}".format(x) for x in FOCUS_RVAS)),
        "- Direct call targets: {}".format(result["direct_call_target_count"]),
        "- Callees disassembled: {}".format(result["disassembled_callee_count"]),
    ]
    for group_name, group in (("Focus functions", result["focus_functions"]), ("Direct callees", result["direct_callees"])):
        for fn in group:
            lines += ["", "## {}: {}-{}".format(group_name, fn["start_rva"], fn["end_rva"]), "", "| RVA | Bytes | Instruction |", "|---|---|---|"]
            for insn in fn["instructions"]:
                lines.append("| {} | {} | {} {} |".format(insn["rva"], insn["bytes"], insn["mnemonic"], insn["operands"]))
            lines.append("")
    (args.output_dir / "gthings_tree_helpers.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:8]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
