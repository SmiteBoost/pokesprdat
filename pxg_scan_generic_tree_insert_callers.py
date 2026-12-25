#!/usr/bin/env python3
"""Trace direct callers of generic tree insertion helpers and their argument setup."""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path

from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_IMM, X86_OP_MEM
from pxg_scan_native_pe_loader_xrefs import PEImage, locate_function, runtime_functions

ROOT = Path(__file__).resolve().parent
DEFAULT_IMAGE = ROOT / "pxgme.exe"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_generic_tree_insert_callers_20261224"
# Include compact U16-key wrapper candidates and their allocation/value helpers.
DEFAULT_TARGETS = (0xD121B0, 0xEE1500, 0x21EC30, 0x21ECF0, 0x21F4C0, 0x21E890, 0x21E770, 0xEEF700)


def scan(image_path: Path, targets: tuple[int, ...]) -> dict:
    image = PEImage.load(image_path)
    if not image.is_64:
        raise ValueError("Expected the 64-bit PXG executable")
    functions = runtime_functions(image)
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    rows = []
    for section in image.sections:
        if not (section.characteristics & 0x20000000):
            continue
        base = image.image_base + section.virtual_address
        code = image.raw_bytes_for_section(section)
        decoded = list(decoder.disasm(code, base))
        for i, insn in enumerate(decoded):
            if insn.mnemonic != "call":
                continue
            target_va = None
            if insn.operands and insn.operands[0].type == X86_OP_IMM:
                target_va = int(insn.operands[0].imm)
            if target_va is None or target_va < image.image_base:
                continue
            target_rva = target_va - image.image_base
            if target_rva not in targets:
                continue
            source_rva = insn.address - image.image_base
            fn = locate_function(source_rva, functions)
            context = decoded[max(0, i - 14):min(len(decoded), i + 5)]
            rows.append({
                "source_rva": "0x{:06X}".format(source_rva),
                "function_start_rva": "0x{:06X}".format(fn[0]) if fn else "",
                "function_end_rva": "0x{:06X}".format(fn[1]) if fn else "",
                "target_rva": "0x{:06X}".format(target_rva),
                "context": [{"rva": "0x{:06X}".format(x.address-image.image_base),
                             "bytes": x.bytes.hex(" "), "mnemonic": x.mnemonic,
                             "operands": x.op_str} for x in context],
            })
    return {
        "status": "PASS",
        "image": str(image_path),
        "targets": ["0x{:06X}".format(x) for x in targets],
        "call_count": len(rows),
        "calls": rows,
    }


def self_test() -> None:
    assert 0xD121B0 in DEFAULT_TARGETS and 0xEE1500 in DEFAULT_TARGETS
    assert {0x21EC30, 0x21ECF0, 0x21F4C0, 0x21E890, 0x21E770, 0xEEF700}.issubset(DEFAULT_TARGETS)
    assert len(DEFAULT_TARGETS) == len(set(DEFAULT_TARGETS))
    print("generic tree insertion caller scanner self-test: PASS")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--image", type=Path, default=DEFAULT_IMAGE)
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    ap.add_argument("--targets", default=",".join("0x{:X}".format(x) for x in DEFAULT_TARGETS))
    args = ap.parse_args()
    if args.self_test:
        self_test()
        return 0
    targets = tuple(int(x.strip(), 0) for x in args.targets.split(",") if x.strip())
    result = scan(args.image, targets)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "generic_tree_insert_callers.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8")
    with (args.output_dir / "generic_tree_insert_callers.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["source_rva", "function_start_rva", "function_end_rva", "target_rva", "context"])
        for row in result["calls"]:
            context = " | ".join("{}: {} {}".format(x["rva"], x["mnemonic"], x["operands"]) for x in row["context"])
            w.writerow([row["source_rva"], row["function_start_rva"], row["function_end_rva"], row["target_rva"], context])
    lines = ["# Generic tree insertion helper callers", "",
             "- Image: {}".format(result["image"]),
             "- Targets: {}".format(", ".join(result["targets"])),
             "- Direct call sites: {}".format(result["call_count"]), ""]
    for row in result["calls"]:
        lines += ["## {} -> {}".format(row["source_rva"], row["target_rva"]), "",
                  "Function: {}-{}".format(row["function_start_rva"], row["function_end_rva"]), "",
                  "| RVA | Bytes | Instruction |", "|---|---|---|"]
        for x in row["context"]:
            lines.append("| {} | {} | {} {} |".format(x["rva"], x["bytes"], x["mnemonic"], x["operands"]))
        lines.append("")
    (args.output_dir / "generic_tree_insert_callers.md").write_text("\n".join(lines), encoding="utf-8")
    print("direct insertion-helper calls:", result["call_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
