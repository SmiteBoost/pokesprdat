#!/usr/bin/env python3
"""Find code references to the native ThingType attribute skip-size map."""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path

from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_REG_RIP
from pxg_scan_native_pe_loader_xrefs import PEImage, locate_function, runtime_functions

ROOT = Path(__file__).resolve().parent
DEFAULT_IMAGE = ROOT / "pxgme.exe"
DEFAULT_GLOBAL_RVA = 0x1178990
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_native_attribute_skip_map_xrefs_20261224"

def rip_target_rva(address: int, size: int, displacement: int, image_base: int) -> int:
    return address + size + displacement - image_base


def raw_backed_offset(image: PEImage, rva: int) -> int | None:
    """Return a file offset only when the RVA is covered by raw section data."""
    section = image.section_for_rva(rva)
    if section is None:
        return None
    delta = rva - section.virtual_address
    if delta < 0 or delta >= section.raw_size:
        return None
    offset = section.raw_offset + delta
    return offset if 0 <= offset < len(image.data) else None


def describe_section(image: PEImage, rva: int | None) -> dict | None:
    if rva is None:
        return None
    section = image.section_for_rva(rva)
    if section is None:
        return None
    return {
        "name": section.name,
        "virtual_address": "0x{:X}".format(section.virtual_address),
        "virtual_size": "0x{:X}".format(section.virtual_size),
        "raw_offset": "0x{:X}".format(section.raw_offset),
        "raw_size": "0x{:X}".format(section.raw_size),
        "characteristics": "0x{:08X}".format(section.characteristics),
        "executable": bool(section.characteristics & 0x20000000),
    }


def self_test() -> None:
    assert rip_target_rva(0x14028EDD0, 7, 0x00EE9BB9, 0x140000000) == DEFAULT_GLOBAL_RVA
    class SectionStub:
        virtual_address = 0x13AF000
        raw_offset = 0
        raw_size = 0
    class ImageStub:
        sections = [SectionStub()]
        data = bytes(0x200000)
        def section_for_rva(self, rva):
            sec = self.sections[0]
            return sec if sec.virtual_address <= rva < sec.virtual_address + 0xC6020 else None
    assert raw_backed_offset(ImageStub(), 0x13B6C40) is None
    print("native attribute skip-map xref self-test: PASS")

def scan(image_path: Path, global_rva: int) -> dict:
    image = PEImage.load(image_path)
    if not image.is_64:
        raise ValueError("The ThingType parser target is the 64-bit PE")
    functions = runtime_functions(image)
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    global_offset = raw_backed_offset(image, global_rva)
    initial_bytes = image.data[global_offset:global_offset + 8] if global_offset is not None else b""
    initial_qword = int.from_bytes(initial_bytes, "little") if len(initial_bytes) == 8 else None
    pointer_rva = None
    if initial_qword is not None and image.image_base <= initial_qword < image.image_base + 0x10000000:
        pointer_rva = initial_qword - image.image_base
    targets = {global_rva: "global_map_pointer_slot"}
    if pointer_rva is not None:
        for field_offset in range(0, 0x300, 8):
            targets[pointer_rva + field_offset] = "g_things_field_0x{:03X}".format(field_offset)
        targets[pointer_rva] = "g_things_object_base"
        targets[pointer_rva + 0x208] = "embedded_tree_sentinel_field"
        targets[pointer_rva + 0x210] = "embedded_tree_root_field"
    rows = []
    call_xrefs = []
    call_targets = {0x21EC30: "u16_tree_insert_21EC30", 0x21ECF0: "u16_tree_insert_21ECF0", 0x21E890: "u16_tree_search_21E890", 0x21F4C0: "string_tree_insert_21F4C0"}
    for section in image.sections:
        if not (section.characteristics & 0x20000000):
            continue
        code = image.raw_bytes_for_section(section)
        base_va = image.image_base + section.virtual_address
        for insn in decoder.disasm(code, base_va):
            source_rva = insn.address - image.image_base
            fn = locate_function(source_rva, functions)
            if insn.mnemonic == "call" and insn.operands and insn.operands[0].type == X86_OP_IMM:
                call_target_va = int(insn.operands[0].imm)
                if image.image_base <= call_target_va < image.image_base + 0x10000000:
                    call_target_rva = call_target_va - image.image_base
                    if call_target_rva in call_targets:
                        call_xrefs.append({
                            "source_rva": "0x{:06X}".format(source_rva),
                            "function_start_rva": "0x{:06X}".format(fn[0]) if fn else "",
                            "function_end_rva": "0x{:06X}".format(fn[1]) if fn else "",
                            "target_rva": "0x{:06X}".format(call_target_rva),
                            "target_label": call_targets[call_target_rva],
                            "mnemonic": insn.mnemonic,
                            "operands": insn.op_str,
                        })
            for index, operand in enumerate(insn.operands):
                target = None
                if operand.type == X86_OP_MEM and operand.mem.base == X86_REG_RIP:
                    target = rip_target_rva(insn.address, insn.size, operand.mem.disp, image.image_base)
                elif operand.type == X86_OP_IMM:
                    value = int(operand.imm)
                    if image.image_base <= value < image.image_base + 0x10000000:
                        target = value - image.image_base
                if target not in targets:
                    continue
                rows.append({
                    "source_rva": "0x{:06X}".format(source_rva),
                    "function_start_rva": "0x{:06X}".format(fn[0]) if fn else "",
                    "function_end_rva": "0x{:06X}".format(fn[1]) if fn else "",
                    "target_rva": "0x{:06X}".format(target),
                    "target_label": targets[target],
                    "operand_index": index,
                    "mnemonic": insn.mnemonic,
                    "operands": insn.op_str,
                    "bytes": insn.bytes.hex(" "),
                })
    object_dump = b""
    object_fields = []
    pointer_section = describe_section(image, pointer_rva)
    referenced_functions = []
    seen_functions = set()
    function_starts = set()
    for row in call_xrefs:
        if row["function_start_rva"]:
            function_starts.add(int(row["function_start_rva"], 16))
    for row in rows:
        if row["target_label"] == "global_map_pointer_slot" or not row["function_start_rva"]:
            continue
        function_starts.add(int(row["function_start_rva"], 16))
    # Include the two Lua callbacks registered by g_things for loadDat/loadDatExtra.
    # Include load callbacks, ThingType string-map helper, loader parser, global-map mode reader, and manager initializer.
    for explicit_rva in (0x28EDD0, 0x2849A0, 0x28A7B0, 0x287470, 0x28CAD0, 0x285760, 0x28E880, 0x46FF70, 0x46FEE0, 0x7DE8E4, 0x2921B0, 0x2924B0, 0x292540, 0x287290, 0x46F640, 0x45C700, 0x45A440, 0x242D00, 0x2B9F20, 0x21EC30, 0x21ECF0, 0x21F4C0, 0xEE1500, 0xD121B0):
        fn = locate_function(explicit_rva, functions)
        if fn:
            function_starts.add(fn[0])
    for fn_start in sorted(function_starts):
        if fn_start in seen_functions:
            continue
        seen_functions.add(fn_start)
        fn = locate_function(fn_start, functions)
        if not fn:
            continue
        fn_offset = image.rva_to_offset(fn[0])
        fn_section = image.section_for_rva(fn[0])
        if fn_offset is None or fn_section is None or fn[1] - fn[0] > 0x10000:
            continue
        raw_end = min(len(image.data), fn_section.raw_offset + fn_section.raw_size)
        fn_end_offset = min(raw_end, fn_offset + fn[1] - fn[0])
        instructions = []
        for insn in decoder.disasm(image.data[fn_offset:fn_end_offset], image.image_base + fn[0]):
            instructions.append({
                "rva": "0x{:06X}".format(insn.address - image.image_base),
                "bytes": insn.bytes.hex(" "),
                "mnemonic": insn.mnemonic,
                "operands": insn.op_str,
            })
        referenced_functions.append({
            "start_rva": "0x{:06X}".format(fn[0]),
            "end_rva": "0x{:06X}".format(fn[1]),
            "size": fn[1] - fn[0],
            "section": describe_section(image, fn[0]),
            "instructions": instructions,
        })
    # Some small native helpers have direct call targets but no .pdata entry.
    # Disassemble bounded raw-backed windows for these targets; do not label them
    # complete functions or infer boundaries from the window end.
    unregistered_ranges = []
    raw_windows = (
        (0x2924B0, 0x90, "loadKeys_record_helper"),
        (0x46FEE0, 0x90, "stream_position_advance_helper"),
        (0x7DE8E4, 0x100, "stream_backing_position_helper"),
        (0x45A440, 0x100, "resource_open_helper"),
        (0x45C700, 0x100, "resource_read_helper"),
    )
    for start_rva, max_size, label in raw_windows:
        start_offset = raw_backed_offset(image, start_rva)
        section = image.section_for_rva(start_rva)
        if start_offset is None or section is None:
            unregistered_ranges.append({"start_rva": "0x{:06X}".format(start_rva), "label": label, "status": "not_raw_backed", "instructions": []})
            continue
        available = min(max_size, section.raw_size - (start_rva - section.virtual_address), len(image.data) - start_offset)
        raw = image.data[start_offset:start_offset + available]
        instructions = [{
            "rva": "0x{:06X}".format(insn.address - image.image_base),
            "bytes": insn.bytes.hex(" "),
            "mnemonic": insn.mnemonic,
            "operands": insn.op_str,
        } for insn in decoder.disasm(raw, image.image_base + start_rva)]
        unregistered_ranges.append({"start_rva": "0x{:06X}".format(start_rva), "size": available, "label": label, "status": "bounded_window_not_function_boundary", "instructions": instructions})
    if pointer_rva is not None:
        object_offset = raw_backed_offset(image, pointer_rva)
        if object_offset is not None:
            object_dump = image.data[object_offset:object_offset + 0x240]
            for field_offset in range(0, min(len(object_dump), 0x240), 8):
                value = int.from_bytes(object_dump[field_offset:field_offset + 8], "little")
                object_fields.append({"offset": "0x{:03X}".format(field_offset), "qword": "0x{:016X}".format(value)})
    return {
        "status": "PASS",
        "image": str(image_path),
        "image_base": "0x{:X}".format(image.image_base),
        "global_map_rva": "0x{:06X}".format(global_rva),
        "global_map_initial_bytes": initial_bytes.hex(" "),
        "global_map_initial_qword": "0x{:X}".format(initial_qword) if initial_qword is not None else None,
        "global_map_initial_pointer_rva": "0x{:06X}".format(pointer_rva) if pointer_rva is not None else None,
        "global_map_pointer_section": pointer_section,
        "global_map_object_dump_status": "file_backed" if object_dump else "not_file_backed",
        "global_map_object_dump_hex": object_dump.hex(" "),
        "global_map_object_qwords": object_fields,
        "referenced_functions": referenced_functions,
        "unregistered_code_windows": unregistered_ranges,
        "reference_count": len(rows),
        "references": rows,
        "call_xref_count": len(call_xrefs),
        "call_xrefs": call_xrefs,
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--image", type=Path, default=DEFAULT_IMAGE)
    parser.add_argument("--global-rva", type=lambda value: int(value, 0), default=DEFAULT_GLOBAL_RVA)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    result = scan(args.image, args.global_rva)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.output_dir / "native_attribute_skip_map_xrefs.json"
    csv_path = args.output_dir / "native_attribute_skip_map_xrefs.csv"
    report_path = args.output_dir / "native_attribute_skip_map_xrefs.md"
    json_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    fields = ["source_rva", "function_start_rva", "function_end_rva", "target_rva", "target_label", "operand_index", "mnemonic", "operands", "bytes"]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(result["references"])
    lines = [
        "# Native attribute skip-map code references", "",
        "- Image: {}".format(result["image"]),
        "- Global map RVA: {}".format(result["global_map_rva"]),
        "- Initial bytes: {}".format(result["global_map_initial_bytes"]),
        "- Initial qword: {}".format(result["global_map_initial_qword"]),
        "- Initial pointer RVA: {}".format(result["global_map_initial_pointer_rva"]),
        "- Pointer target section: {}".format(result["global_map_pointer_section"]),
        "- Object dump status: {}".format(result["global_map_object_dump_status"]),
        "- Object dump bytes: {}".format(len(bytes.fromhex(result["global_map_object_dump_hex"])) if result["global_map_object_dump_hex"] else 0),
        "- Code references: {}".format(result["reference_count"]), "",
        "| Source RVA | Function | Target | Label | Instruction |", "|---|---|---|---|---|",
    ]
    for row in result["references"]:
        lines.append("| {} | {}-{} | {} | {} | {} {} |".format(
            row["source_rva"], row["function_start_rva"], row["function_end_rva"],
            row["target_rva"], row["target_label"], row["mnemonic"], row["operands"]))
    lines += ["", "## Direct-call xrefs to U16 tree candidates", "", "| Call RVA | Caller | Target | Label | Instruction |", "|---|---|---|---|---|"]
    for row in result["call_xrefs"]:
        lines.append("| {} | {}-{} | {} | {} | {} {} |".format(row["source_rva"], row["function_start_rva"], row["function_end_rva"], row["target_rva"], row["target_label"], row["mnemonic"], row["operands"]))
    lines += ["", "## Pointed object qwords", "", "| Offset | Qword |", "|---|---|"]
    for field in result["global_map_object_qwords"]:
        lines.append("| {} | {} |".format(field["offset"], field["qword"]))
    for fn in result["referenced_functions"]:
        lines += ["", "## Function {}-{}".format(fn["start_rva"], fn["end_rva"]), "", "Section: {}".format(fn["section"]), "", "| RVA | Bytes | Instruction |", "|---|---|---|"]
        for insn in fn["instructions"]:
            lines.append("| {} | {} | {} {} |".format(insn["rva"], insn["bytes"], insn["mnemonic"], insn["operands"]))
    for window in result["unregistered_code_windows"]:
        lines += ["", "## Bounded code window {} ({})".format(window["start_rva"], window["label"]), "", "Status: {}".format(window["status"]), "", "| RVA | Bytes | Instruction |", "|---|---|---|"]
        for insn in window["instructions"]:
            lines.append("| {} | {} | {} {} |".format(insn["rva"], insn["bytes"], insn["mnemonic"], insn["operands"]))
    lines += ["", "The pointer target section and complete containing functions are included to distinguish executable code from data and inspect initialization candidates. Object bytes are emitted only when the target RVA is covered by raw section data; a .bss target is explicitly reported as not_file_backed and has no usable on-disk object bytes. A reference is not proof that a function initializes the map; inspect the containing function before assigning semantics.", ""]
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:16]))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
