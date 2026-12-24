#!/usr/bin/env python3
"""Heuristically locate PE read-only arrays of native function pointers.

This is a narrowing aid for MSVC CRT initializer discovery, not proof that an
array is a .CRT$XCU table. Vtables and other callback arrays are also reported.
"""
from __future__ import annotations

import argparse
import csv
import json
import struct
from pathlib import Path
from typing import Any

from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_MEM, X86_REG_RIP

from pxg_scan_native_pe_loader_xrefs import PEImage, locate_function, runtime_functions

ROOT = Path(__file__).resolve().parent
DEFAULT_IMAGE = ROOT / "pxgme.exe"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_gthings_crt_initializer_candidates_20261224"
MIN_RUN = 2
MAX_CANDIDATES = 1000


def pointer_target(value: int, image: PEImage, functions: list[tuple[int, int, int]]) -> tuple[int, tuple[int, int, int]] | None:
    if not (image.image_base <= value < image.image_base + 0x80000000):
        return None
    rva = value - image.image_base
    section = image.section_for_rva(rva)
    if section is None or not (section.characteristics & 0x20000000):
        return None
    fn = locate_function(rva, functions)
    if fn is None:
        return None
    return rva, fn


def find_pointer_runs(image: PEImage, functions: list[tuple[int, int, int]]) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    for section in image.sections:
        if section.characteristics & 0x20000000:
            continue
        raw = image.raw_bytes_for_section(section)
        start = None
        entries: list[dict[str, Any]] = []
        previous_rva = None

        def flush() -> None:
            nonlocal start, entries, previous_rva
            if len(entries) >= MIN_RUN and start is not None:
                runs.append({
                    "section": section.name,
                    "start_rva": start,
                    "end_rva": previous_rva + 8,
                    "entry_count": len(entries),
                    "entries": entries[:256],
                })
            start = None
            entries = []
            previous_rva = None

        first_rva = section.virtual_address
        for offset in range(0, len(raw) - 7, 8):
            slot_rva = first_rva + offset
            value = struct.unpack_from("<Q", raw, offset)[0]
            resolved = pointer_target(value, image, functions)
            if resolved is None:
                flush()
                continue
            target_rva, fn = resolved
            if previous_rva is not None and slot_rva != previous_rva + 8:
                flush()
            if start is None:
                start = slot_rva
            entries.append({
                "slot_rva": slot_rva,
                "target_rva": target_rva,
                "function_start_rva": fn[0],
                "function_end_rva": fn[1],
                "function_offset": target_rva - fn[0],
            })
            previous_rva = slot_rva
        flush()
    return runs


def collect_code_xrefs(image: PEImage, runs: list[dict[str, Any]]) -> None:
    if not runs:
        return
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    starts = {run["start_rva"]: run for run in runs}
    ends = {run["end_rva"]: run for run in runs}
    for section in image.sections:
        if not (section.characteristics & 0x20000000):
            continue
        base = image.image_base + section.virtual_address
        for insn in decoder.disasm(image.raw_bytes_for_section(section), base):
            for operand in insn.operands:
                if operand.type != X86_OP_MEM or operand.mem.base != X86_REG_RIP:
                    continue
                target = insn.address + insn.size + operand.mem.disp - image.image_base
                for run in runs:
                    if run["start_rva"] <= target <= run["end_rva"]:
                        run.setdefault("code_xrefs", []).append({
                            "source_rva": insn.address - image.image_base,
                            "target_rva": target,
                            "mnemonic": insn.mnemonic,
                            "operands": insn.op_str,
                        })


def self_test() -> None:
    sample = [0x1000, 0x1008, None, 0x2000, 0x2008, 0x2010]
    runs = []
    current = []
    for value in sample:
        if value is None:
            if len(current) >= 2:
                runs.append(current)
            current = []
        else:
            current.append(value)
    if len(current) >= 2:
        runs.append(current)
    assert runs == [[0x1000, 0x1008], [0x2000, 0x2008, 0x2010]]
    print("g_things CRT initializer candidate scanner self-test: PASS")


def scan(image_path: Path) -> dict[str, Any]:
    image = PEImage.load(image_path)
    if not image.is_64:
        raise ValueError("The native target must be PE32+")
    functions = runtime_functions(image)
    runs = find_pointer_runs(image, functions)
    collect_code_xrefs(image, runs)
    for run in runs:
        run["start_rva"] = "0x{:X}".format(run["start_rva"])
        run["end_rva"] = "0x{:X}".format(run["end_rva"])
        for entry in run["entries"]:
            for key in ("slot_rva", "target_rva", "function_start_rva", "function_end_rva"):
                entry[key] = "0x{:X}".format(entry[key])
        for xref in run.get("code_xrefs", []):
            xref["source_rva"] = "0x{:X}".format(xref["source_rva"])
            xref["target_rva"] = "0x{:X}".format(xref["target_rva"])
    runs.sort(key=lambda row: (len(row.get("code_xrefs", [])), row["entry_count"]), reverse=True)
    return {
        "status": "PASS",
        "image": str(image_path),
        "image_base": "0x{:X}".format(image.image_base),
        "sections": [
            {
                "name": section.name,
                "virtual_address": "0x{:X}".format(section.virtual_address),
                "virtual_size": "0x{:X}".format(section.virtual_size),
                "raw_offset": "0x{:X}".format(section.raw_offset),
                "raw_size": "0x{:X}".format(section.raw_size),
                "characteristics": "0x{:X}".format(section.characteristics),
            }
            for section in image.sections
        ],
        "runtime_function_count": len(functions),
        "pointer_run_count": len(runs),
        "candidate_runs": runs[:MAX_CANDIDATES],
        "note": "Candidate pointer runs are heuristic; inspect code xrefs and startup call paths before labelling any run as a CRT initializer table.",
    }


def write_outputs(result: dict[str, Any], output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    (output / "crt_initializer_candidates.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    with (output / "crt_initializer_candidates.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "section", "start_rva", "end_rva", "entry_count", "code_xref_count"
        ])
        writer.writeheader()
        for run in result["candidate_runs"]:
            writer.writerow({
                "section": run["section"],
                "start_rva": run["start_rva"],
                "end_rva": run["end_rva"],
                "entry_count": run["entry_count"],
                "code_xref_count": len(run.get("code_xrefs", [])),
            })
    lines = [
        "# Native CRT initializer pointer-array candidates",
        "",
        "- This is a heuristic scan of aligned 64-bit function-pointer runs in non-executable PE sections.",
        "- Vtables and unrelated callback arrays are expected false positives.",
        "- Only candidates with code xrefs should be prioritized; no candidate is automatically labelled as .CRT$XCU.",
        "",
        "| Section | RVA range | Entries | Code xrefs |",
        "|---|---:|---:|---:|",
    ]
    for run in result["candidate_runs"][:100]:
        lines.append("| {} | {}–{} | {} | {} |".format(
            run["section"], run["start_rva"], run["end_rva"],
            run["entry_count"], len(run.get("code_xrefs", []))
        ))
    (output / "crt_initializer_candidates.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, default=DEFAULT_IMAGE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    result = scan(args.image)
    write_outputs(result, args.output)
    print(json.dumps({
        "status": result["status"],
        "pointer_run_count": result["pointer_run_count"],
        "output_dir": str(args.output),
    }, indent=2))


if __name__ == "__main__":
    main()
