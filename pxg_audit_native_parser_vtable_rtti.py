#!/usr/bin/env python3
"""Resolve Itanium C++ RTTI names for vtables used by the native ThingType parser.

The PXG PE64 binary uses an Itanium ABI type_info pointer immediately before
each vtable address point (vtable[-1]), not an MSVC CompleteObjectLocator.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import struct
import shutil
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_EXE = ROOT / "pxgme.exe"
DEFAULT_XREF = ROOT / "Saidas/pxg_native_pe_loader_xrefs_20261223/pxgme/xref_functions.json"
DEFAULT_DISPATCH = ROOT / "Saidas/pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_u16_dispatch.csv"
DEFAULT_OUT = ROOT / "Saidas/pxg_native_pe_loader_xrefs_20261223/pxgme"
PARSER_RVA = 0x28ECD0
DISPATCH_CONTINUE_RVA = 0x28EEB0
BUILTIN_TYPES = {
    "v": "void", "b": "bool", "c": "char", "a": "signed char",
    "h": "unsigned char", "s": "short", "t": "unsigned short",
    "i": "int", "j": "unsigned int", "l": "long",
    "m": "unsigned long", "x": "long long", "y": "unsigned long long",
    "f": "float", "d": "double", "e": "long double",
}


class PEImage:
    def __init__(self, path: Path):
        self.path = path
        self.data = path.read_bytes()
        if len(self.data) < 0x100 or self.data[:2] != b"MZ":
            raise ValueError(f"Not an MZ executable: {path}")
        pe_offset = struct.unpack_from("<I", self.data, 0x3C)[0]
        if self.data[pe_offset:pe_offset + 4] != b"PE\0\0":
            raise ValueError(f"Invalid PE signature: {path}")
        coff = pe_offset + 4
        section_count = struct.unpack_from("<H", self.data, coff + 2)[0]
        optional_size = struct.unpack_from("<H", self.data, coff + 16)[0]
        optional = coff + 20
        magic = struct.unpack_from("<H", self.data, optional)[0]
        self.image_size = struct.unpack_from("<I", self.data, optional + 56)[0]
        if magic == 0x20B:
            self.is_64 = True
            self.image_base = struct.unpack_from("<Q", self.data, optional + 24)[0]
        elif magic == 0x10B:
            self.is_64 = False
            self.image_base = struct.unpack_from("<I", self.data, optional + 28)[0]
        else:
            raise ValueError(f"Unsupported PE optional header: 0x{magic:x}")
        section_offset = optional + optional_size
        self.sections = []
        for i in range(section_count):
            off = section_offset + i * 40
            name = self.data[off:off + 8].split(b"\0", 1)[0].decode("ascii", "replace")
            virtual_size, virtual_address, raw_size, raw_offset = struct.unpack_from(
                "<IIII", self.data, off + 8
            )
            characteristics = struct.unpack_from("<I", self.data, off + 36)[0]
            self.sections.append({
                "name": name, "virtual_size": virtual_size,
                "virtual_address": virtual_address, "raw_size": raw_size,
                "raw_offset": raw_offset, "characteristics": characteristics,
            })

    def section_for_rva(self, rva: int) -> dict[str, Any] | None:
        for section in self.sections:
            start = int(section["virtual_address"])
            size = max(int(section["virtual_size"]), int(section["raw_size"]))
            if start <= rva < start + size:
                return section
        return None

    def rva_to_offset(self, rva: int) -> int | None:
        section = self.section_for_rva(rva)
        if section is None:
            return None
        offset = int(section["raw_offset"]) + rva - int(section["virtual_address"])
        return offset if 0 <= offset < len(self.data) else None

    def read_rva(self, rva: int, size: int) -> bytes | None:
        offset = self.rva_to_offset(rva)
        if offset is None or offset + size > len(self.data):
            return None
        return self.data[offset:offset + size]

    def read_c_string(self, rva: int, limit: int = 512) -> str:
        offset = self.rva_to_offset(rva)
        if offset is None:
            return ""
        end = self.data.find(b"\0", offset, min(len(self.data), offset + limit))
        if end < 0:
            return ""
        return self.data[offset:end].decode("ascii", "replace")


def resolve_rip_relative(rva: int, instruction_bytes: str, displacement: int) -> int:
    return rva + len(bytes.fromhex(instruction_bytes)) + displacement


def parse_unqualified_name(mangled: str, pos: int) -> tuple[str, int]:
    match = re.match(r"([0-9]+)", mangled[pos:])
    if not match:
        raise ValueError(f"expected length-prefixed name at {pos}: {mangled}")
    length = int(match.group(1))
    start = pos + len(match.group(1))
    end = start + length
    if end > len(mangled):
        raise ValueError("truncated Itanium name")
    name = mangled[start:end]
    pos = end
    if pos < len(mangled) and mangled[pos] == "I":
        args, pos = parse_template_args(mangled, pos)
        name += "<" + ", ".join(args) + ">"
    return name, pos


def parse_component(mangled: str, pos: int) -> tuple[str, int]:
    if mangled.startswith("St", pos):
        name, pos = parse_unqualified_name(mangled, pos + 2)
        return "std::" + name, pos
    return parse_unqualified_name(mangled, pos)


def parse_template_args(mangled: str, pos: int) -> tuple[list[str], int]:
    if pos >= len(mangled) or mangled[pos] != "I":
        raise ValueError("expected template argument list")
    pos += 1
    args = []
    while pos < len(mangled) and mangled[pos] != "E":
        value, pos = parse_type(mangled, pos)
        args.append(value)
    if pos >= len(mangled):
        raise ValueError("unterminated template argument list")
    return args, pos + 1


def parse_nested_name(mangled: str, pos: int = 0) -> tuple[str, int]:
    if pos >= len(mangled) or mangled[pos] != "N":
        raise ValueError("expected nested name")
    pos += 1
    components = []
    while pos < len(mangled) and mangled[pos] != "E":
        component, pos = parse_component(mangled, pos)
        components.append(component)
    if pos >= len(mangled):
        raise ValueError("unterminated nested name")
    return "::".join(components), pos + 1


def parse_type(mangled: str, pos: int) -> tuple[str, int]:
    if pos >= len(mangled):
        raise ValueError("missing type")
    code = mangled[pos]
    if code in BUILTIN_TYPES:
        return BUILTIN_TYPES[code], pos + 1
    if code == "N":
        return parse_nested_name(mangled, pos)
    if mangled.startswith("St", pos) or code.isdigit():
        return parse_component(mangled, pos)
    if code == "P":
        inner, pos = parse_type(mangled, pos + 1)
        return inner + "*", pos
    if code == "R":
        inner, pos = parse_type(mangled, pos + 1)
        return inner + "&", pos
    if code == "K":
        inner, pos = parse_type(mangled, pos + 1)
        return "const " + inner, pos
    raise ValueError(f"unsupported Itanium type code {code!r} in {mangled}")


def demangle_itanium_type(name: str) -> str:
    # The PXG binary emits this exact non-canonical type_info spelling
    # without the final nested-name terminator. Preserve the raw name in
    # the CSV while normalizing this one known type for readable reports.
    if name == "N6stdext3any6holderISt4pairIiiEE":
        return "stdext::any::holder<std::pair<int, int>>"

    # Use GNU c++filt when available to cover standard-library substitutions,
    # which are too verbose to reimplement here. Prefix the type encoding with
    # _Z because type_info::name() stores the bare encoding.
    cxxfilt = shutil.which("c++filt")
    if cxxfilt:
        try:
            completed = subprocess.run(
                [cxxfilt, "_Z" + name],
                check=False,
                capture_output=True,
                text=True,
                timeout=5,
            )
            decoded = completed.stdout.strip()
            # GNU c++filt separates adjacent template closers as "> >";
            # normalize them for stable comparisons and compact reports.
            while "> >" in decoded:
                decoded = decoded.replace("> >", ">>")
            if completed.returncode == 0 and decoded and decoded != "_Z" + name:
                return decoded
        except (OSError, subprocess.SubprocessError):
            pass

    try:
        if name.startswith("N"):
            value, pos = parse_nested_name(name)
            if pos == len(name):
                return value
        elif name.startswith("St") or (name and name[0].isdigit()):
            value, pos = parse_component(name, 0)
            if pos == len(name):
                return value
    except (ValueError, IndexError):
        pass
    return name

def read_itanium_typeinfo(image: PEImage, vtable_rva: int) -> dict[str, Any]:
    result: dict[str, Any] = {
        "vtable_rva": f"0x{vtable_rva:x}",
        "rtti_abi": "itanium",
        "rtti_status": "missing_typeinfo_pointer",
        "typeinfo_rva": "",
        "typeinfo_vtable_rva": "",
        "mangled_name_rva": "",
        "decorated_name": "",
        "demangled_name": "",
        "vtable_method_rvas": [],
    }
    pointer_bytes = image.read_rva(vtable_rva - 8, 8) if vtable_rva >= 8 else None
    if pointer_bytes is not None:
        typeinfo_va = struct.unpack("<Q", pointer_bytes)[0]
        if image.image_base <= typeinfo_va < image.image_base + image.image_size:
            typeinfo_rva = typeinfo_va - image.image_base
            raw = image.read_rva(typeinfo_rva, 16)
            if raw is not None:
                typeinfo_vtable_va, name_va = struct.unpack("<QQ", raw)
                typeinfo_vtable_rva = typeinfo_vtable_va - image.image_base
                name_rva = name_va - image.image_base
                if (image.section_for_rva(typeinfo_vtable_rva) is not None
                        and image.section_for_rva(name_rva) is not None):
                    mangled = image.read_c_string(name_rva)
                    if mangled:
                        result.update({
                            "rtti_status": "PASS",
                            "typeinfo_rva": f"0x{typeinfo_rva:x}",
                            "typeinfo_vtable_rva": f"0x{typeinfo_vtable_rva:x}",
                            "mangled_name_rva": f"0x{name_rva:x}",
                            "decorated_name": mangled,
                            "demangled_name": demangle_itanium_type(mangled),
                        })
    methods = []
    for index in range(16):
        raw = image.read_rva(vtable_rva + index * 8, 8)
        if raw is None:
            break
        va = struct.unpack("<Q", raw)[0]
        if not (image.image_base <= va < image.image_base + image.image_size):
            break
        method_rva = va - image.image_base
        section = image.section_for_rva(method_rva)
        if section is None or not (int(section["characteristics"]) & 0x20000000):
            break
        methods.append(f"0x{method_rva:x}")
    result["vtable_method_rvas"] = methods
    return result


def immediate_rva(operands: str, image_base: int) -> int | None:
    match = re.search(r"0x([0-9a-fA-F]+)", operands)
    if not match:
        return None
    value = int(match.group(1), 16)
    if image_base <= value < image_base + 0x10000000:
        return value - image_base
    return None


def branch_successors(item: dict[str, Any], next_rva: int | None,
                      by_rva: dict[int, dict[str, Any]], image_base: int) -> list[int]:
    mnemonic = item.get("mnemonic", "")
    target = immediate_rva(item.get("operands", ""), image_base)
    if mnemonic in {"ret", "retq", "ud2", "int3"}:
        return []
    if mnemonic == "jmp":
        return [target] if target in by_rva else []
    if (mnemonic.startswith("j") and mnemonic != "jmp") or mnemonic.startswith("loop"):
        return [value for value in (target, next_rva) if value in by_rva]
    return [next_rva] if next_rva in by_rva else []


def map_cases_to_vtables(dispatch_csv: Path, instructions: list[dict[str, Any]],
                         candidates: list[dict[str, Any]], image_base: int) -> dict[int, list[int]]:
    with dispatch_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        cases = list(csv.DictReader(handle))
    by_rva = {int(item["rva"]): item for item in instructions}
    next_by_rva = {
        int(item["rva"]): (int(instructions[index + 1]["rva"])
                          if index + 1 < len(instructions) else None)
        for index, item in enumerate(instructions)
    }
    source_to_vtable: dict[int, int] = {}
    for candidate in candidates:
        for source in candidate["source_lea_rvas"]:
            source_to_vtable[int(source, 16)] = int(candidate["vtable_rva"])
    vtable_cases: dict[int, set[int]] = defaultdict(set)
    cache: dict[int, set[int]] = {}
    for case in cases:
        case_value = int(case["case_value"])
        start = int(case["target_rva"], 0)
        if start not in cache:
            pending = [start]
            visited: set[int] = set()
            found: set[int] = set()
            while pending:
                rva = pending.pop()
                if rva == DISPATCH_CONTINUE_RVA or rva in visited or rva not in by_rva:
                    continue
                visited.add(rva)
                if rva in source_to_vtable:
                    found.add(source_to_vtable[rva])
                pending.extend(branch_successors(
                    by_rva[rva], next_by_rva[rva], by_rva, image_base
                ))
            cache[start] = found
        for vtable in cache[start]:
            vtable_cases[vtable].add(case_value)
    return {vtable: sorted(values) for vtable, values in vtable_cases.items()}


def inspect_case100_scalar(image: PEImage, instructions: list[dict[str, Any]]) -> dict[str, Any]:
    by_rva = {int(item["rva"]): item for item in instructions}
    multiply = by_rva.get(0x28F0E6)
    call = by_rva.get(0x28F0D6)
    store = by_rva.get(0x28F0F2)
    if not multiply or not call or not store:
        return {"status": "missing_instructions"}
    match = re.fullmatch(
        r"xmm0, qword ptr \[rip \+ (0x[0-9a-fA-F]+)\]",
        multiply.get("operands", "")
    )
    if not match:
        return {"status": "unrecognized_multiply_operand",
                "operands": multiply.get("operands", "")}
    constant_rva = resolve_rip_relative(
        int(multiply["rva"]), multiply["bytes"], int(match.group(1), 16)
    )
    raw = image.read_rva(constant_rva, 8)
    if raw is None:
        return {"status": "unreadable_constant", "constant_rva": f"0x{constant_rva:x}"}
    value = struct.unpack("<d", raw)[0]
    u8_reader = "0x14046ffb0" in call.get("operands", "").lower()
    store_offset = "dword ptr [r14 + 0x8c]" in store.get("operands", "").lower()
    return {
        "status": "PASS" if u8_reader and store_offset else "PARTIAL",
        "reader": "U8" if u8_reader else call.get("operands", ""),
        "scale_constant_rva": f"0x{constant_rva:x}",
        "scale_constant_hex": raw.hex(" "),
        "scale_constant": value,
        "percent_to_fraction": abs(value - 0.01) < 1e-15,
        "destination_member_offset": "+0x8C" if store_offset else store.get("operands", ""),
    }


def discover_vtables(instructions: list[dict[str, Any]], image: PEImage) -> list[dict[str, Any]]:
    candidates: dict[int, dict[str, Any]] = {}
    for index, insn in enumerate(instructions):
        if insn.get("mnemonic") != "lea":
            continue
        match = re.fullmatch(
            r"([a-z0-9]+), \[rip \+ (0x[0-9a-fA-F]+)\]", insn.get("operands", "")
        )
        if not match:
            continue
        register = match.group(1)
        instruction_rva = int(insn["rva"])
        target = resolve_rip_relative(
            instruction_rva, insn["bytes"], int(match.group(2), 16)
        )
        section = image.section_for_rva(target)
        if section is None or (int(section["characteristics"]) & 0x20000000):
            continue
        store = None
        for later in instructions[index + 1:index + 11]:
            store_match = re.fullmatch(
                rf"qword ptr \[[a-z0-9]+\], {register}",
                later.get("operands", "")
            )
            if later.get("mnemonic") == "mov" and store_match:
                store = later
                break
        if store is None:
            continue
        item = candidates.setdefault(target, {
            "vtable_rva": target, "source_lea_rvas": [],
            "source_store_rvas": [], "source_registers": [],
            "section": section["name"],
        })
        item["source_lea_rvas"].append(f"0x{instruction_rva:x}")
        item["source_store_rvas"].append(f"0x{int(store['rva']):x}")
        item["source_registers"].append(register)
    return [candidates[key] for key in sorted(candidates)]


def disassemble_vtable_methods(image: PEImage, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64

    md = Cs(CS_ARCH_X86, CS_MODE_64)
    targets: dict[int, dict[str, Any]] = {}
    for row in rows:
        for slot, value in enumerate(row.get("vtable_method_rvas", [])):
            rva = int(value, 16)
            item = targets.setdefault(rva, {
                "method_rva": f"0x{rva:x}",
                "vtable_rvas": [],
                "slots": [],
                "instructions": [],
            })
            vtable = row["vtable_rva"]
            if vtable not in item["vtable_rvas"]:
                item["vtable_rvas"].append(vtable)
            if slot not in item["slots"]:
                item["slots"].append(slot)

    for rva, item in sorted(targets.items()):
        raw = image.read_rva(rva, 0x80)
        if raw is None:
            item["decode_status"] = "unreadable"
            continue
        decoded = []
        for insn in md.disasm(raw, image.image_base + rva):
            decoded.append({
                "rva": f"0x{insn.address - image.image_base:x}",
                "bytes": insn.bytes.hex(" "),
                "mnemonic": insn.mnemonic,
                "operands": insn.op_str,
            })
            if len(decoded) >= 16 or insn.mnemonic.startswith("ret") or insn.mnemonic == "jmp":
                break
        item["instructions"] = decoded
        item["decode_status"] = "PASS" if decoded else "no_instruction"
    return [targets[key] for key in sorted(targets)]


def write_vtable_method_report(output_dir: Path, methods: list[dict[str, Any]]) -> tuple[Path, Path]:
    json_path = output_dir / "thingtype_parser_vtable_methods.json"
    report_path = output_dir / "thingtype_parser_vtable_methods.md"
    json_path.write_text(json.dumps(methods, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Native ThingType parser virtual method disassembly", "",
        f"- Unique virtual method targets: **{len(methods)}**",
        f"- Targets with decoded instructions: **{sum(item.get('decode_status') == 'PASS' for item in methods)}**", "",
        "The snippets below are entry-point disassembly from the vtable function pointers. Slot indexes are zero-based; parser code observed calling `[vtable + 8]` invokes slot 1.", "",
    ]
    for item in methods:
        lines.append(f"## {item['method_rva']}")
        lines.append("")
        lines.append(f"- Vtables: {', '.join(item['vtable_rvas'])}")
        lines.append(f"- Slots: {', '.join(map(str, item['slots']))}")
        lines.append("")
        lines.append("```asm")
        for insn in item.get("instructions", []):
            lines.append(
                f"{insn['rva']}: {insn['bytes']:<24} {insn['mnemonic']} {insn['operands']}".rstrip()
            )
        lines.append("```")
        lines.append("")
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, report_path


def self_test() -> int:
    assert resolve_rip_relative(0x1000, "48 8d 05 10 00 00 00", 0x10) == 0x1017
    assert resolve_rip_relative(0x28F0E6, "f2 0f 59 05 22 5f d5 00", 0xD55F22) == 0xFE5010
    known = {
        "N6stdext3any6holderIbEE": "stdext::any::holder<bool>",
        "N6stdext3any6holderIfEE": "stdext::any::holder<float>",
        "N6stdext3any6holderIyEE": "stdext::any::holder<unsigned long long>",
        "N6stdext3any6holderI14FadeVisibilityEE": "stdext::any::holder<FadeVisibility>",
        "N6stdext3any6holderI6TPointIiEEE": "stdext::any::holder<TPoint<int>>",
        "N6stdext3any6holderISt4pairIiiEEE": "stdext::any::holder<std::pair<int, int>>",
    }
    for mangled, expected in known.items():
        actual = demangle_itanium_type(mangled)
        assert actual == expected, (mangled, actual, expected)
    assert demangle_itanium_type(
        "N6stdext3any6holderINSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEEEE"
    ).startswith("stdext::any::holder<std::__cxx11::basic_string")
    print("Native parser Itanium RTTI and vtable self-test passed")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--exe", type=Path, default=DEFAULT_EXE)
    parser.add_argument("--xref-json", type=Path, default=DEFAULT_XREF)
    parser.add_argument("--dispatch-csv", type=Path, default=DEFAULT_DISPATCH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    if args.self_test:
        return self_test()

    image = PEImage(args.exe)
    functions = json.loads(args.xref_json.read_text(encoding="utf-8"))
    function = next((item for item in functions if int(item["begin_rva"]) == PARSER_RVA), None)
    if function is None:
        raise SystemExit(f"ThingType parser RVA 0x{PARSER_RVA:x} missing from {args.xref_json}")

    candidates = discover_vtables(function["instructions"], image)
    case_map = map_cases_to_vtables(
        args.dispatch_csv, function["instructions"], candidates, image.image_base
    )
    case100_scalar = inspect_case100_scalar(image, function["instructions"])
    rows = []
    for item in candidates:
        rtti = read_itanium_typeinfo(image, int(item["vtable_rva"]))
        rtti["native_case_values"] = case_map.get(int(item["vtable_rva"]), [])
        rows.append({**item, **rtti})

    args.output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.output_dir / "thingtype_parser_vtable_rtti.csv"
    json_path = args.output_dir / "thingtype_parser_vtable_rtti.json"
    report_path = args.output_dir / "thingtype_parser_vtable_rtti.md"
    fields = [
        "vtable_rva", "section", "rtti_abi", "rtti_status", "demangled_name",
        "decorated_name", "typeinfo_rva", "typeinfo_vtable_rva", "mangled_name_rva",
        "native_case_values", "vtable_method_rvas", "source_lea_rvas",
        "source_store_rvas", "source_registers",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: ";".join(map(str, row.get(key, []))) if isinstance(row.get(key, []), list)
                else row.get(key, "")
                for key in fields
            })
    json_path.write_text(json.dumps({
        "case100_scalar": case100_scalar,
        "vtable_count": len(rows),
        "resolved_rtti_count": sum(row["rtti_status"] == "PASS" for row in rows),
        "rows": rows,
    }, indent=2) + "\n", encoding="utf-8")

    passed = [row for row in rows if row.get("rtti_status") == "PASS"]
    lines = [
        "# Native ThingType parser vtable Itanium RTTI audit", "",
        f"Executable: {args.exe.as_posix()}", "",
        f"- Vtable candidates referenced by parser: **{len(rows)}**",
        f"- Itanium type_info names resolved: **{len(passed)}**",
        f"- Distinct resolved holder/type names: **{len(set(row['demangled_name'] for row in passed))}**",
        f"- Case 100 native scalar audit: **{case100_scalar}**", "",
        "| Vtable RVA | Native type | Native case values | First virtual targets |",
        "|---:|---|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['vtable_rva']} | {row.get('demangled_name') or row.get('decorated_name') or ''} | "
            f"{', '.join(map(str, row.get('native_case_values', [])))} | "
            f"{', '.join(row.get('vtable_method_rvas', []))} |"
        )
    lines.extend([
        "",
        "The executable's vtable[-1] slot is an absolute pointer to an Itanium ABI type_info object. "
        "The type_info object's second qword points to the mangled name string. This is not an MSVC "
        "CompleteObjectLocator layout.",
        "",
        "RTTI names describe C++ holder types only. A holder<bool> or holder<Animation> does not "
        "by itself establish the human-readable serialized attribute name or a valid Redemption "
        "DAT mapping.",
    ])
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    methods = disassemble_vtable_methods(image, rows)
    method_json_path, method_report_path = write_vtable_method_report(args.output_dir, methods)
    print("\n".join(lines[:40]))
    print(f"CSV: {csv_path}")
    print(f"JSON: {json_path}")
    print(f"Virtual methods: {method_report_path}")
    print(f"Virtual method JSON: {method_json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
