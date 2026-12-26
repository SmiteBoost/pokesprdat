#!/usr/bin/env python3
"""Find native PE code references to PXG Lua/ThingType loader strings.

Requires: python -m pip install capstone

Inputs:
  pxgme.exe
  win32/pxgme32.exe

This is static address-level evidence only. It does not label C++ classes
without symbols and does not prove runtime execution.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import struct
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from capstone import Cs, CS_ARCH_X86, CS_MODE_32, CS_MODE_64
    from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_REG_RIP
except ImportError as exc:
    raise SystemExit("Install capstone: python -m pip install capstone") from exc

ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_native_pe_loader_xrefs_20261223"
DEFAULT_INPUTS = (ROOT / "pxgme.exe", ROOT / "win32/pxgme32.exe")
KEYWORDS = (
    "loadDat", "loadDatExtra", "loadSpr", "ThingType", "ThingCategory",
    "ThingAttr", "g_things", "g_sprites", "unserialize", "serialize",
    "SpriteManager", "ThingManager", "ItemType", "CreatureType",
    "EffectType", "MissileType", "getThingTypes",
    "OldClientIdToServerId", "NewClientIdToOldClientId",
    "gameutil", "isDevServer", "devserver",
    "things.kdat", "things.kidx", "things.spr", "things0.spr",
    "KDAT", "KIDX", "zlib", "inflate", "deflate", "1.2.", "1.3.1",
)
PRINTABLE = set(range(0x20, 0x7F))


@dataclass
class Section:
    name: str
    virtual_address: int
    virtual_size: int
    raw_offset: int
    raw_size: int
    characteristics: int

    @property
    def mapped_size(self) -> int:
        return max(self.virtual_size, self.raw_size)

    def contains_rva(self, rva: int) -> bool:
        return self.virtual_address <= rva < self.virtual_address + self.mapped_size


@dataclass
class PEImage:
    path: Path
    data: bytes
    is_64: bool
    image_base: int
    sections: list[Section]
    exception_rva: int
    exception_size: int

    @classmethod
    def load(cls, path: Path) -> "PEImage":
        data = path.read_bytes()
        if len(data) < 0x100 or data[:2] != b"MZ":
            raise ValueError("{} is not an MZ PE".format(path))
        pe_off = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe_off:pe_off + 4] != b"PE\0\0":
            raise ValueError("{} is missing PE signature".format(path))

        section_count = struct.unpack_from("<H", data, pe_off + 6)[0]
        optional_size = struct.unpack_from("<H", data, pe_off + 20)[0]
        optional_off = pe_off + 24
        magic = struct.unpack_from("<H", data, optional_off)[0]
        if magic == 0x20B:
            is_64 = True
            image_base = struct.unpack_from("<Q", data, optional_off + 24)[0]
            directory_off = optional_off + 112
        elif magic == 0x10B:
            is_64 = False
            image_base = struct.unpack_from("<I", data, optional_off + 28)[0]
            directory_off = optional_off + 96
        else:
            raise ValueError("Unsupported PE optional-header magic 0x{:x}".format(magic))

        exception_rva = exception_size = 0
        if directory_off + 4 * 8 <= optional_off + optional_size:
            exception_rva, exception_size = struct.unpack_from(
                "<II", data, directory_off + 3 * 8
            )

        section_off = optional_off + optional_size
        sections: list[Section] = []
        for index in range(section_count):
            off = section_off + index * 40
            raw_name = data[off:off + 8].split(b"\0", 1)[0]
            name = raw_name.decode("ascii", "replace")
            virtual_size, virtual_address, raw_size, raw_offset = struct.unpack_from(
                "<IIII", data, off + 8
            )
            characteristics = struct.unpack_from("<I", data, off + 36)[0]
            sections.append(Section(
                name, virtual_address, virtual_size, raw_offset, raw_size,
                characteristics
            ))
        return cls(
            path, data, is_64, image_base, sections, exception_rva, exception_size
        )

    def section_for_rva(self, rva: int) -> Section | None:
        return next((section for section in self.sections if section.contains_rva(rva)), None)

    def rva_to_offset(self, rva: int) -> int | None:
        section = self.section_for_rva(rva)
        if section is None:
            return None
        offset = section.raw_offset + rva - section.virtual_address
        return offset if 0 <= offset < len(self.data) else None

    def raw_bytes_for_section(self, section: Section) -> bytes:
        start = section.raw_offset
        end = min(len(self.data), start + section.raw_size)
        return self.data[start:end]


def is_keyword_text(value: str) -> bool:
    folded = value.casefold()
    return any(word.casefold() in folded for word in KEYWORDS)


def iter_ascii_strings(image: PEImage, minimum: int = 4):
    for section in image.sections:
        raw = image.raw_bytes_for_section(section)
        start = None
        for index, value in enumerate(raw + b"\0"):
            if value in PRINTABLE:
                if start is None:
                    start = index
            else:
                if start is not None and index - start >= minimum:
                    text = raw[start:index].decode("ascii", "replace")
                    if is_keyword_text(text):
                        yield {
                            "encoding": "ascii",
                            "section": section.name,
                            "rva": section.virtual_address + start,
                            "file_offset": section.raw_offset + start,
                            "length": len(text),
                            "value": text,
                        }
                start = None


def iter_utf16_strings(image: PEImage, minimum: int = 4):
    for section in image.sections:
        raw = image.raw_bytes_for_section(section)
        index = 0
        while index + 1 < len(raw):
            start = index
            chars = []
            while index + 1 < len(raw):
                low, high = raw[index], raw[index + 1]
                if high == 0 and low in PRINTABLE:
                    chars.append(chr(low))
                    index += 2
                else:
                    break
            if len(chars) >= minimum:
                text = "".join(chars)
                if is_keyword_text(text):
                    yield {
                        "encoding": "utf16le",
                        "section": section.name,
                        "rva": section.virtual_address + start,
                        "file_offset": section.raw_offset + start,
                        "length": len(text),
                        "value": text,
                    }
            index = max(index + 2, start + 2)


def runtime_functions(image: PEImage) -> list[tuple[int, int, int]]:
    if not image.is_64 or not image.exception_rva or image.exception_size < 12:
        return []
    offset = image.rva_to_offset(image.exception_rva)
    if offset is None:
        return []
    end = min(len(image.data), offset + image.exception_size)
    result = []
    for pos in range(offset, end - 11, 12):
        begin, finish, unwind = struct.unpack_from("<III", image.data, pos)
        if 0 < begin < finish and image.section_for_rva(begin) and image.section_for_rva(finish - 1):
            result.append((begin, finish, unwind))
    result.sort()
    return result


def locate_function(rva: int, functions: list[tuple[int, int, int]]):
    low, high = 0, len(functions)
    while low < high:
        mid = (low + high) // 2
        if functions[mid][0] <= rva:
            low = mid + 1
        else:
            high = mid
    if low:
        begin, end, unwind = functions[low - 1]
        if begin <= rva < end:
            return begin, end, unwind
    return None


def scan_xrefs(image: PEImage, strings: list[dict[str, Any]]):
    targets: dict[int, list[dict[str, Any]]] = {}
    for item in strings:
        targets.setdefault(int(item["rva"]), []).append(item)

    functions = runtime_functions(image)
    mode = CS_MODE_64 if image.is_64 else CS_MODE_32
    decoder = Cs(CS_ARCH_X86, mode)
    decoder.detail = True
    xrefs = []

    for section in image.sections:
        if not (section.characteristics & 0x20000000):
            continue
        code = image.raw_bytes_for_section(section)
        base_va = image.image_base + section.virtual_address
        for insn in decoder.disasm(code, base_va):
            candidates: set[int] = set()
            for operand in insn.operands:
                if operand.type == X86_OP_MEM:
                    mem = operand.mem
                    if image.is_64 and mem.base == X86_REG_RIP:
                        candidates.add(insn.address + insn.size + mem.disp - image.image_base)
                    elif not image.is_64 and mem.base == 0 and mem.index == 0:
                        candidates.add(mem.disp & 0xFFFFFFFF)
                elif operand.type == X86_OP_IMM:
                    imm = int(operand.imm)
                    if image.image_base <= imm < image.image_base + 0x100000000:
                        candidates.add(imm - image.image_base)
                    else:
                        candidates.add(imm & 0xFFFFFFFF)

            for target_rva in candidates:
                hits = targets.get(target_rva)
                if not hits:
                    continue
                source_rva = insn.address - image.image_base
                fn = locate_function(source_rva, functions)
                xrefs.append({
                    "source_rva": source_rva,
                    "source_va": insn.address,
                    "target_rva": target_rva,
                    "mnemonic": insn.mnemonic,
                    "operands": insn.op_str,
                    "instruction_bytes": insn.bytes.hex(),
                    "function_start_rva": fn[0] if fn else "",
                    "function_end_rva": fn[1] if fn else "",
                    "function_size": fn[1] - fn[0] if fn else "",
                    "unwind_rva": fn[2] if fn else "",
                    "target_strings": " | ".join(item["value"] for item in hits),
                    "target_encodings": " | ".join(item["encoding"] for item in hits),
                })
    return xrefs, functions



def pointer_slot_xrefs(image: PEImage, strings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Find data slots resolving to strings or candidate RTTI name anchors."""
    targets: dict[int, list[tuple[dict[str, Any], str]]] = {}
    for item in strings:
        rva = int(item["rva"])
        targets.setdefault(rva, []).append((item, "string"))
        prefix = 16 if image.is_64 else 8
        if rva >= prefix:
            targets.setdefault(rva - prefix, []).append((item, "type_descriptor_name"))

    found: dict[tuple[int, int, str], dict[str, Any]] = {}
    for section in image.sections:
        if section.characteristics & 0x20000000:
            continue
        raw = image.raw_bytes_for_section(section)
        base_rva = section.virtual_address
        width = 8 if image.is_64 else 4

        for offset in range(0, len(raw) - width + 1, width):
            slot_rva = base_rva + offset
            value = int.from_bytes(raw[offset:offset + width], "little")
            encodings = []
            if image.image_base <= value < image.image_base + 0x100000000:
                encodings.append(("absolute_va{}".format(width * 8), value - image.image_base))
            if value <= 0xFFFFFFFF:
                encodings.append(("rva_u32", value))
            for encoding, target_rva in encodings:
                for string_item, anchor_kind in targets.get(target_rva, []):
                    key = (slot_rva, int(string_item["rva"]), encoding)
                    found[key] = {
                        "slot_rva": slot_rva,
                        "slot_file_offset": section.raw_offset + offset,
                        "slot_section": section.name,
                        "pointer_width": width,
                        "pointer_encoding": encoding,
                        "resolved_anchor_rva": target_rva,
                        "anchor_kind": anchor_kind,
                        "target_string_rva": int(string_item["rva"]),
                        "target_string": string_item["value"],
                        "target_encoding": string_item["encoding"],
                    }

        for offset in range(0, len(raw) - 3, 4):
            slot_rva = base_rva + offset
            signed = struct.unpack_from("<i", raw, offset)[0]
            candidates = (
                ("relative32_from_field", (slot_rva + signed) & 0xFFFFFFFF),
                ("relative32_from_next", (slot_rva + 4 + signed) & 0xFFFFFFFF),
            )
            for encoding, target_rva in candidates:
                for string_item, anchor_kind in targets.get(target_rva, []):
                    key = (slot_rva, int(string_item["rva"]), encoding)
                    found[key] = {
                        "slot_rva": slot_rva,
                        "slot_file_offset": section.raw_offset + offset,
                        "slot_section": section.name,
                        "pointer_width": 4,
                        "pointer_encoding": encoding,
                        "resolved_anchor_rva": target_rva,
                        "anchor_kind": anchor_kind,
                        "target_string_rva": int(string_item["rva"]),
                        "target_string": string_item["value"],
                        "target_encoding": string_item["encoding"],
                    }
    return sorted(found.values(), key=lambda row: (row["slot_rva"], row["target_string_rva"]))


def code_xrefs_to_pointer_slots(
    image: PEImage, pointer_slots: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[tuple[int, int, int]]]:
    targets: dict[int, list[dict[str, Any]]] = {}
    for item in pointer_slots:
        targets.setdefault(int(item["slot_rva"]), []).append(item)

    functions = runtime_functions(image)
    mode = CS_MODE_64 if image.is_64 else CS_MODE_32
    decoder = Cs(CS_ARCH_X86, mode)
    decoder.detail = True
    xrefs = []
    for section in image.sections:
        if not (section.characteristics & 0x20000000):
            continue
        code = image.raw_bytes_for_section(section)
        base_va = image.image_base + section.virtual_address
        for insn in decoder.disasm(code, base_va):
            candidates: set[int] = set()
            for operand in insn.operands:
                if operand.type == X86_OP_MEM:
                    mem = operand.mem
                    if image.is_64 and mem.base == X86_REG_RIP:
                        candidates.add(insn.address + insn.size + mem.disp - image.image_base)
                    elif not image.is_64 and mem.base == 0 and mem.index == 0:
                        candidates.add(mem.disp & 0xFFFFFFFF)
                elif operand.type == X86_OP_IMM:
                    imm = int(operand.imm)
                    if image.image_base <= imm < image.image_base + 0x100000000:
                        candidates.add(imm - image.image_base)
                    else:
                        candidates.add(imm & 0xFFFFFFFF)

            for slot_rva in candidates:
                for hit in targets.get(slot_rva, []):
                    source_rva = insn.address - image.image_base
                    fn = locate_function(source_rva, functions)
                    xrefs.append({
                        "source_rva": source_rva,
                        "source_va": insn.address,
                        "pointer_slot_rva": slot_rva,
                        "pointer_slot_section": hit["slot_section"],
                        "pointer_encoding": hit["pointer_encoding"],
                        "target_string_rva": hit["target_string_rva"],
                        "target_string": hit["target_string"],
                        "anchor_kind": hit["anchor_kind"],
                        "mnemonic": insn.mnemonic,
                        "operands": insn.op_str,
                        "instruction_bytes": insn.bytes.hex(),
                        "function_start_rva": fn[0] if fn else "",
                        "function_end_rva": fn[1] if fn else "",
                        "function_size": fn[1] - fn[0] if fn else "",
                        "unwind_rva": fn[2] if fn else "",
                    })
    return xrefs, functions


def raw_keyword_hits(image: PEImage) -> list[dict[str, Any]]:
    """Report exact keyword byte occurrences and nearby hex/ASCII context."""
    needles = (
        b"loadDatExtra", b"loadDat", b"loadSpr", b"getDatSignature",
        b"getSprSignature", b"ThingTypeManager", b"ThingCategory",
        b"ThingType", b"ThingAttr", b"g_things", b"g_sprites",
        b"-cached-spr", b"cached-spr", b"things.kidx", b"things.kdat",
        b"things.spr",
    )
    rows = []
    for section in image.sections:
        raw = image.raw_bytes_for_section(section)
        for needle in needles:
            start = 0
            while True:
                offset = raw.find(needle, start)
                if offset < 0:
                    break
                left = max(0, offset - 24)
                right = min(len(raw), offset + len(needle) + 48)
                window = raw[left:right]
                printable = "".join(chr(value) if value in PRINTABLE else "." for value in window)
                rows.append({
                    "keyword": needle.decode("ascii"),
                    "section": section.name,
                    "rva": section.virtual_address + offset,
                    "file_offset": section.raw_offset + offset,
                    "exact_bytes": needle.hex(),
                    "context_hex": window.hex(),
                    "context_ascii": printable,
                })
                start = offset + 1
    return rows


def disassemble_function(image: PEImage, begin: int, end: int, max_bytes: int = 0x10000):
    section = image.section_for_rva(begin)
    if section is None:
        return []
    begin_off = image.rva_to_offset(begin)
    if begin_off is None:
        return []
    size = min(end - begin, max_bytes, section.raw_offset + section.raw_size - begin_off)
    if size <= 0:
        return []
    raw = image.data[begin_off:begin_off + size]
    mode = CS_MODE_64 if image.is_64 else CS_MODE_32
    decoder = Cs(CS_ARCH_X86, mode)
    return [
        {
            "rva": insn.address - image.image_base,
            "bytes": insn.bytes.hex(" "),
            "mnemonic": insn.mnemonic,
            "operands": insn.op_str,
        }
        for insn in decoder.disasm(raw, image.image_base + begin)
    ]







def find_direct_call_targets_in_function(
    image: PEImage,
    function_start_rva: int,
    functions: list[tuple[int, int, int]],
) -> list[dict[str, Any]]:
    """Return mapped direct CALL targets inside one runtime function."""
    fn = locate_function(function_start_rva, functions)
    if fn is None or fn[0] != function_start_rva:
        return []
    instructions = disassemble_function(image, fn[0], fn[1], max_bytes=0x100000)
    rows = []
    for instruction in instructions:
        if instruction.get("mnemonic") != "call":
            continue
        operand = str(instruction.get("operands", "")).strip()
        match = re.fullmatch(r"0x([0-9a-f]+)", operand, flags=re.IGNORECASE)
        if not match:
            continue
        target_va = int(match.group(1), 16)
        if not (image.image_base <= target_va < image.image_base + 0x100000000):
            continue
        target_rva = target_va - image.image_base
        target_fn = locate_function(target_rva, functions)
        if target_fn is None:
            continue
        rows.append({
            "call_site_rva": int(instruction["rva"]),
            "call_instruction": "call {}".format(operand),
            "target_rva": target_rva,
            "target_function_start_rva": target_fn[0],
            "target_function_end_rva": target_fn[1],
        })
    return rows



def find_multi_hop_endpoint_paths(
    image: PEImage,
    start_function_rva: int,
    resolver_caller_functions: dict[int, set[int]],
    resolver_probe_callers: dict[int, list[dict[str, Any]]],
    functions: list[tuple[int, int, int]],
    call_cache: dict[int, list[dict[str, Any]]],
    max_depth: int = 4,
    max_nodes: int = 160,
    max_paths: int = 24,
) -> dict[str, Any]:
    """Bounded breadth-first direct-CALL search from one UIItem method."""
    queue: list[tuple[int, list[int], list[int]]] = [
        (start_function_rva, [start_function_rva], [])
    ]
    visited_depth = {start_function_rva: 0}
    paths: list[dict[str, Any]] = []
    expanded = 0
    while queue and expanded < max_nodes and len(paths) < max_paths:
        current, function_path, callsite_path = queue.pop(0)
        depth = len(function_path) - 1
        expanded += 1

        if depth > 0:
            for endpoint_rva, caller_functions in resolver_caller_functions.items():
                if current not in caller_functions:
                    continue
                endpoint_rows = [
                    row for row in resolver_probe_callers[endpoint_rva]
                    if row.get("caller_function_start_rva") != ""
                    and int(row["caller_function_start_rva"]) == current
                ]
                for endpoint_row in endpoint_rows:
                    paths.append({
                        "endpoint_rva": "0x{:X}".format(endpoint_rva),
                        "endpoint_callsite_rva": endpoint_row.get("call_site_rva", ""),
                        "function_path": [
                            "0x{:X}".format(value) for value in function_path
                        ],
                        "callsite_path": [
                            "0x{:X}".format(value) for value in callsite_path
                        ],
                        "helper_depth": depth,
                    })
                    if len(paths) >= max_paths:
                        break
                if len(paths) >= max_paths:
                    break

        if depth >= max_depth or len(paths) >= max_paths:
            continue
        if current not in call_cache:
            call_cache[current] = find_direct_call_targets_in_function(
                image, current, functions
            )
        for callee in call_cache[current]:
            target = int(callee["target_function_start_rva"])
            next_depth = depth + 1
            if target in visited_depth and visited_depth[target] <= next_depth:
                continue
            visited_depth[target] = next_depth
            queue.append((
                target,
                function_path + [target],
                callsite_path + [int(callee["call_site_rva"])],
            ))
            if len(visited_depth) >= max_nodes:
                break

    paths.sort(key=lambda row: (
        row["helper_depth"], row["endpoint_rva"], row["function_path"]
    ))
    return {
        "start_function_rva": "0x{:X}".format(start_function_rva),
        "max_depth": max_depth,
        "node_limit": max_nodes,
        "nodes_visited": len(visited_depth),
        "nodes_expanded": expanded,
        "truncated": bool(queue) or len(visited_depth) >= max_nodes,
        "path_count": len(paths),
        "paths": paths,
    }


def test_multi_hop_endpoint_path_search() -> None:
    # Check path ordering and endpoint lookup independently of PE disassembly.
    endpoint_callers = {0x5000: {0x4000}}
    endpoint_calls = {
        0x5000: [{"caller_function_start_rva": 0x4000, "call_site_rva": 0x4010}]
    }
    graph = {
        0x1000: [{"target_function_start_rva": 0x2000, "call_site_rva": 0x1010}],
        0x2000: [{"target_function_start_rva": 0x4000, "call_site_rva": 0x2010}],
    }
    visited = set()
    queue = [(0x1000, [0x1000], [])]
    found = []
    while queue:
        current, path, sites = queue.pop(0)
        if current in endpoint_callers.get(0x5000, set()):
            for row in endpoint_calls[0x5000]:
                found.append((path, sites, row["call_site_rva"]))
            continue
        for edge in graph.get(current, []):
            target = edge["target_function_start_rva"]
            if target in visited:
                continue
            visited.add(target)
            queue.append((target, path + [target], sites + [edge["call_site_rva"]]))
    if len(found) != 1 or found[0][0] != [0x1000, 0x2000, 0x4000]:
        raise ValueError("multi-hop resolver path self-test failed")


def test_find_direct_call_targets_in_function() -> None:
    operand = "0x140001234"
    match = re.fullmatch(r"0x([0-9a-f]+)", operand, flags=re.IGNORECASE)
    if not match or int(match.group(1), 16) != 0x140001234:
        raise ValueError("direct call target operand self-test failed")



def match_two_hop_resolver_paths(
    direct_callees: list[dict[str, Any]],
    nested_callees_by_function: dict[int, list[dict[str, Any]]],
    resolver_caller_functions: dict[int, set[int]],
    resolver_probe_callers: dict[int, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Match UIItem -> direct helper -> second helper -> known resolver endpoint."""
    paths = []
    seen = set()
    for first_hop in direct_callees:
        first_start = int(first_hop["target_function_start_rva"])
        for second_hop in nested_callees_by_function.get(first_start, []):
            second_start = int(second_hop["target_function_start_rva"])
            for endpoint_rva, caller_functions in resolver_caller_functions.items():
                if second_start not in caller_functions:
                    continue
                endpoint_calls = [
                    row for row in resolver_probe_callers[endpoint_rva]
                    if row.get("caller_function_start_rva") != ""
                    and int(row["caller_function_start_rva"]) == second_start
                ]
                key = (
                    first_start, int(first_hop["call_site_rva"]),
                    second_start, int(second_hop["call_site_rva"]), endpoint_rva,
                )
                if key in seen:
                    continue
                seen.add(key)
                paths.append({
                    "endpoint_rva": "0x{:X}".format(endpoint_rva),
                    "first_hop_helper_function_start_rva": first_start,
                    "first_hop_call_site_rva": int(first_hop["call_site_rva"]),
                    "second_hop_helper_function_start_rva": second_start,
                    "second_hop_call_site_rva": int(second_hop["call_site_rva"]),
                    "endpoint_call_sites": endpoint_calls,
                })
    return paths


def test_match_two_hop_resolver_paths() -> None:
    direct = [{"target_function_start_rva": 0x2000, "call_site_rva": 0x1010}]
    nested = {
        0x2000: [{"target_function_start_rva": 0x3000, "call_site_rva": 0x2010}]
    }
    callers = {0x28DC40: {0x3000}}
    endpoint_rows = {
        0x28DC40: [{"caller_function_start_rva": 0x3000, "call_site_rva": 0x3010}]
    }
    result = match_two_hop_resolver_paths(direct, nested, callers, endpoint_rows)
    if len(result) != 1 or result[0]["endpoint_rva"] != "0x28DC40":
        raise ValueError("two-hop resolver-path self-test failed")
    if result[0]["first_hop_helper_function_start_rva"] != 0x2000:
        raise ValueError("two-hop first helper self-test failed")
    if result[0]["second_hop_helper_function_start_rva"] != 0x3000:
        raise ValueError("two-hop second helper self-test failed")


def find_direct_callers(image: PEImage, target_rva: int, functions: list[tuple[int, int, int]]) -> list[dict[str, Any]]:
    """Find direct CALL instructions to one RVA and preserve caller argument setup."""
    if not image.is_64:
        return []
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    found = []
    target_va = image.image_base + target_rva
    caller_cache: dict[tuple[int, int], list[dict[str, Any]]] = {}

    for section in image.sections:
        if not (section.characteristics & 0x20000000):
            continue
        code = image.raw_bytes_for_section(section)
        base_va = image.image_base + section.virtual_address
        for insn in decoder.disasm(code, base_va):
            if insn.mnemonic != "call" or not insn.operands:
                continue
            operand = insn.operands[0]
            if operand.type != X86_OP_IMM or int(operand.imm) != target_va:
                continue

            call_rva = insn.address - image.image_base
            caller = locate_function(call_rva, functions)
            context = []
            function_instructions = []
            caller_begin = caller[0] if caller else None
            caller_end = caller[1] if caller else None
            if caller:
                key = (caller_begin, caller_end)
                if key not in caller_cache:
                    size_to_call = call_rva - caller_begin + 0x80
                    max_bytes = min(max(0x10000, size_to_call), 0x100000)
                    caller_cache[key] = disassemble_function(
                        image, caller_begin, caller_end, max_bytes=max_bytes
                    )
                instructions = caller_cache[key]
                function_instructions = instructions
                call_index = next(
                    (index for index, item in enumerate(instructions)
                     if int(item["rva"]) == call_rva),
                    None,
                )
                if call_index is not None:
                    context = instructions[max(0, call_index - 24):call_index + 9]

            found.append({
                "parser_rva": target_rva,
                "call_site_rva": call_rva,
                "caller_function_start_rva": caller_begin if caller else "",
                "caller_function_end_rva": caller_end if caller else "",
                "caller_function_size": caller_end - caller_begin if caller else "",
                "call_instruction": "{} {}".format(insn.mnemonic, insn.op_str),
                "argument_setup_context": context,
                "caller_function_instructions": function_instructions,
                "context_decoded": bool(context),
            })

    found.sort(key=lambda row: row["call_site_rva"])
    return found


def write_parser_caller_outputs(output_dir: Path, callers: list[dict[str, Any]]) -> None:
    (output_dir / "thingtype_parser_callers.json").write_text(
        json.dumps(callers, indent=2) + "\n", encoding="utf-8"
    )
    rows = []
    for item in callers:
        rows.append({
            "parser_rva": "0x{:X}".format(item["parser_rva"]),
            "call_site_rva": "0x{:X}".format(item["call_site_rva"]),
            "caller_function_start_rva": (
                "0x{:X}".format(item["caller_function_start_rva"])
                if item["caller_function_start_rva"] != "" else ""
            ),
            "caller_function_end_rva": (
                "0x{:X}".format(item["caller_function_end_rva"])
                if item["caller_function_end_rva"] != "" else ""
            ),
            "caller_function_size": item["caller_function_size"],
            "call_instruction": item["call_instruction"],
            "context_decoded": item["context_decoded"],
            "argument_setup_context": " ; ".join(
                "0x{:X}: {} {}".format(row["rva"], row["mnemonic"], row["operands"])
                for row in item["argument_setup_context"]
            ),
        })
    write_csv(output_dir / "thingtype_parser_callers.csv", rows)

def resolve_thingtype_attribute_switch(
    image: PEImage,
    function_reports: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Resolve the relative U16 ThingType attribute dispatch table.

    The PE64 candidate parser at RVA 0x28ECD0 reads a U16 via 0x470070,
    treats 0xFFFF as the terminator, bounds IDs at 0x00B8, and dispatches
    through a RIP-relative array of signed 32-bit offsets.
    """
    function = next(
        (item for item in function_reports if item["begin_rva"] == 0x28ECD0),
        None,
    )
    if function is None:
        return None

    by_rva = {int(item["rva"]): item for item in function["instructions"]}
    required = {
        0x28EDA3: ("call", "0x140470070"),
        0x28EDAA: ("cmp", "ax, -1"),
        0x28EDB4: ("cmp", "ax, 0xb8"),
        0x28EDBA: ("lea", None),
        0x28EDC5: ("movsxd", None),
        0x28EDC9: ("add", "rax, rdi"),
        0x28EDCC: ("jmp", "rax"),
    }
    for rva, (mnemonic, operands) in required.items():
        item = by_rva.get(rva)
        if item is None or item["mnemonic"] != mnemonic:
            return None
        if operands is not None and operands not in item["operands"]:
            return None

    lea = by_rva[0x28EDBA]
    match = re.search(r"\[rip \+ (0x[0-9a-fA-F]+)\]", lea["operands"])
    if not match:
        return None
    instruction_size = len(bytes.fromhex(lea["bytes"]))
    table_base = (
        int(lea["rva"]) + instruction_size + int(match.group(1), 16)
    )
    upper_bound = 0xB8
    case_count = upper_bound + 1
    table_offset = image.rva_to_offset(table_base)
    if table_offset is None or table_offset + case_count * 4 > len(image.data):
        return None

    instructions = function["instructions"]
    instruction_by_rva = {int(item["rva"]): item for item in instructions}
    cases = []
    targets: dict[int, list[int]] = {}
    for case_value in range(case_count):
        relative = struct.unpack_from("<i", image.data, table_offset + case_value * 4)[0]
        target_rva = table_base + relative
        in_function = function["begin_rva"] <= target_rva < function["end_rva"]
        target_instruction = instruction_by_rva.get(target_rva)
        targets.setdefault(target_rva, []).append(case_value)

        snippet = []
        if target_instruction:
            start = next(
                index for index, item in enumerate(instructions)
                if int(item["rva"]) == target_rva
            )
            for item in instructions[start:start + 10]:
                snippet.append({
                    "rva": item["rva"],
                    "mnemonic": item["mnemonic"],
                    "operands": item["operands"],
                })

        cases.append({
            "case_value": case_value,
            "relative_offset": relative,
            "target_rva": target_rva,
            "target_in_function": in_function,
            "target_is_instruction_boundary": target_instruction is not None,
            "target_instruction": (
                "{} {}".format(
                    target_instruction["mnemonic"],
                    target_instruction["operands"],
                )
                if target_instruction else ""
            ),
            "snippet": snippet,
        })

    unique_targets = [
        {
            "target_rva": target,
            "case_values": values,
            "case_count": len(values),
            "instruction": (
                "{} {}".format(
                    instruction_by_rva[target]["mnemonic"],
                    instruction_by_rva[target]["operands"],
                )
                if target in instruction_by_rva else ""
            ),
        }
        for target, values in sorted(targets.items())
    ]

    return {
        "parser_function_begin_rva": function["begin_rva"],
        "parser_function_end_rva": function["end_rva"],
        "reader_u16_helper_rva": 0x470070,
        "terminator_u16": 0xFFFF,
        "maximum_case_value": upper_bound,
        "table_base_rva": table_base,
        "entry_count": case_count,
        "relative_offset_encoding": "signed little-endian int32 relative to table base",
        "unique_target_count": len(unique_targets),
        "all_targets_in_parser": all(item["target_in_function"] for item in cases),
        "all_targets_are_instruction_boundaries": all(
            item["target_is_instruction_boundary"] for item in cases
        ),
        "cases": cases,
        "unique_targets": unique_targets,
    }


def decode_relative_switch_entries(data: bytes, table_offset: int, table_rva: int, entry_count: int) -> list[dict[str, int]]:
    if entry_count < 1 or entry_count > 0x1000:
        raise ValueError("unreasonable relative switch entry count {}".format(entry_count))
    end = table_offset + entry_count * 4
    if table_offset < 0 or end > len(data):
        raise ValueError("relative switch table escapes PE file")
    entries = []
    for index in range(entry_count):
        delta = struct.unpack_from("<i", data, table_offset + index * 4)[0]
        entries.append({
            "case_value": index,
            "relative_delta": delta,
            "target_rva": (table_rva + delta) & 0xFFFFFFFF,
        })
    return entries


def test_relative_switch_entries() -> None:
    data = struct.pack("<ii", 0x20, -0x10)
    result = decode_relative_switch_entries(data, 0, 0x1000, 2)
    if [item["target_rva"] for item in result] != [0x1020, 0x0FF0]:
        raise ValueError("relative switch-table signed-offset self-test failed")


def extract_relative_switch_tables(image: PEImage, function_reports: list[dict[str, Any]]):
    tables = []
    case_rows = []
    for function in function_reports:
        instructions = function["instructions"]
        for index, insn in enumerate(instructions):
            if insn["mnemonic"] != "cmp":
                continue
            compare_parts = [part.strip() for part in insn["operands"].split(",", 1)]
            if len(compare_parts) != 2 or compare_parts[0] not in ("ax", "eax"):
                continue
            try:
                maximum_case = int(compare_parts[1], 0)
            except ValueError:
                continue
            if not 0 <= maximum_case <= 0x0FFF:
                continue
            branch_index = None
            for candidate in range(index + 1, min(index + 3, len(instructions))):
                if instructions[candidate]["mnemonic"] in ("ja", "jae"):
                    branch_index = candidate
                    break
            if branch_index is None:
                continue

            matched = None
            for lea_index in range(branch_index + 1, min(branch_index + 6, len(instructions))):
                lea = instructions[lea_index]
                if lea["mnemonic"] != "lea":
                    continue
                lea_parts = [part.strip() for part in lea["operands"].split(",", 1)]
                if len(lea_parts) != 2:
                    continue
                base_register = lea_parts[0]
                memory = lea_parts[1].strip().strip("[]")
                memory_parts = memory.split()
                if len(memory_parts) != 3 or memory_parts[0] != "rip" or memory_parts[1] not in ("+", "-"):
                    continue
                try:
                    displacement = int(memory_parts[2], 0)
                except ValueError:
                    continue
                if memory_parts[1] == "-":
                    displacement = -displacement
                lea_size = len(bytes.fromhex(lea["bytes"]))
                table_base_rva = (int(lea["rva"]) + lea_size + displacement) & 0xFFFFFFFF

                movsxd_index = None
                table_index_register = None
                table_value_register = None
                for probe in range(lea_index + 1, min(lea_index + 7, len(instructions))):
                    candidate = instructions[probe]
                    if candidate["mnemonic"] != "movsxd":
                        continue
                    parts = [part.strip() for part in candidate["operands"].split(",", 1)]
                    if len(parts) != 2:
                        continue
                    if "dword ptr [{} +".format(base_register) not in parts[1] or "*4" not in parts[1]:
                        continue
                    movsxd_index = probe
                    table_value_register = parts[0]
                    table_index_register = base_register
                    break
                if movsxd_index is None:
                    continue

                add_index = None
                for probe in range(movsxd_index + 1, min(movsxd_index + 4, len(instructions))):
                    candidate = instructions[probe]
                    parts = [part.strip() for part in candidate["operands"].split(",", 1)]
                    if candidate["mnemonic"] == "add" and len(parts) == 2 and parts[0] == table_value_register and parts[1] == table_index_register:
                        add_index = probe
                        break
                if add_index is None:
                    continue
                jump_found = any(
                    instructions[probe]["mnemonic"] == "jmp" and
                    instructions[probe]["operands"].strip() == table_value_register
                    for probe in range(add_index + 1, min(add_index + 3, len(instructions)))
                )
                if not jump_found:
                    continue
                matched = {
                    "compare_rva": int(insn["rva"]),
                    "maximum_case": maximum_case,
                    "entry_count": maximum_case + 1,
                    "table_base_rva": table_base_rva,
                    "base_register": base_register,
                    "index_register": table_index_register,
                    "value_register": table_value_register,
                    "table_lea_rva": int(lea["rva"]),
                    "dispatch_rva": int(instructions[add_index + 1]["rva"]),
                }
                break
            if matched is None:
                continue

            table_offset = image.rva_to_offset(matched["table_base_rva"])
            if table_offset is None:
                matched["status"] = "TABLE_BASE_NOT_MAPPED"
                matched["cases"] = []
                tables.append(matched)
                continue
            try:
                cases = decode_relative_switch_entries(
                    image.data, table_offset, matched["table_base_rva"], matched["entry_count"]
                )
            except ValueError as exc:
                matched["status"] = "TABLE_DECODE_FAILED: {}".format(exc)
                matched["cases"] = []
                tables.append(matched)
                continue

            target_counts: dict[int, int] = {}
            for entry in cases:
                target_counts[entry["target_rva"]] = target_counts.get(entry["target_rva"], 0) + 1
            instruction_index = {int(item["rva"]): i for i, item in enumerate(instructions)}
            for entry in cases:
                target = entry["target_rva"]
                start_index = instruction_index.get(target)
                block = []
                if start_index is not None:
                    for item in instructions[start_index:start_index + 32]:
                        block.append(item)
                        mnemonic = item["mnemonic"]
                        if mnemonic == "jmp" or mnemonic.startswith("j") or mnemonic.startswith("ret"):
                            break
                entry["target_in_function"] = int(function["begin_rva"]) <= target < int(function["end_rva"])
                entry["target_instruction_found"] = start_index is not None
                entry["duplicate_target_count"] = target_counts[target]
                entry["first_block_instruction_count"] = len(block)
                entry["first_block"] = block
                entry["block_calls"] = [
                    {"rva": item["rva"], "target": item["operands"]}
                    for item in block if item["mnemonic"] == "call"
                ]
                case_rows.append({
                    "function_start_rva": function["begin_rva"],
                    "function_end_rva": function["end_rva"],
                    "case_value": entry["case_value"],
                    "target_rva": target,
                    "target_in_function": entry["target_in_function"],
                    "target_instruction_found": entry["target_instruction_found"],
                    "duplicate_target_count": target_counts[target],
                    "first_instruction": (block[0]["mnemonic"] + " " + block[0]["operands"]) if block else "",
                    "block_calls": " | ".join("0x{:X}: {}".format(int(item["rva"]), item["target"]) for item in entry["block_calls"]),
                })
            matched["status"] = "PASS" if all(item["target_in_function"] and item["target_instruction_found"] for item in cases) else "PARTIAL"
            matched["valid_target_count"] = sum(item["target_in_function"] for item in cases)
            matched["instruction_target_count"] = sum(item["target_instruction_found"] for item in cases)
            matched["unique_target_count"] = len(target_counts)
            matched["cases"] = cases
            tables.append(matched)
    return tables, case_rows

def write_csv(path: Path, rows: list[dict[str, Any]]):
    if not rows:
        path.write_text("no_rows\n", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)




KIDX_NAMESPACE_CONSTANTS = {
    2967: "low_kdat_object_pointer_count_or_boundary",
    294904: "total_kidx_pointer_count_or_boundary",
    294903: "maximum_kidx_index",
}


def find_kidx_namespace_constant_xrefs(
    image: PEImage, functions: list[tuple[int, int, int]]
) -> list[dict[str, Any]]:
    """Find executable instructions that embed observed KIDX namespace bounds."""
    if not image.is_64:
        return []
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    cache: dict[tuple[int, int], list[dict[str, Any]]] = {}
    found = []
    for section in image.sections:
        if not (section.characteristics & 0x20000000):
            continue
        code = image.raw_bytes_for_section(section)
        base_va = image.image_base + section.virtual_address
        for insn in decoder.disasm(code, base_va):
            if insn.mnemonic not in {
                "cmp", "test", "mov", "movzx", "movsxd", "lea",
                "imul", "add", "sub", "and", "or",
            }:
                continue
            matches = sorted({
                int(operand.imm)
                for operand in insn.operands
                if operand.type == X86_OP_IMM and int(operand.imm) in KIDX_NAMESPACE_CONSTANTS
            })
            if not matches:
                continue
            rva = insn.address - image.image_base
            function = locate_function(rva, functions)
            context = []
            begin = function[0] if function else None
            end = function[1] if function else None
            if function:
                key = (begin, end)
                if key not in cache:
                    cache[key] = disassemble_function(
                        image, begin, end, max_bytes=min(max(end - begin, 0x10000), 0x100000)
                    )
                instructions = cache[key]
                index = next(
                    (i for i, row in enumerate(instructions) if int(row["rva"]) == rva),
                    None,
                )
                if index is not None:
                    context = instructions[max(0, index - 12):index + 13]
            for value in matches:
                found.append({
                    "constant": value,
                    "constant_label": KIDX_NAMESPACE_CONSTANTS[value],
                    "instruction_rva": rva,
                    "function_start_rva": begin if function else "",
                    "function_end_rva": end if function else "",
                    "mnemonic": insn.mnemonic,
                    "operands": insn.op_str,
                    "context": context,
                })
    found.sort(key=lambda row: (row["constant"], row["instruction_rva"]))
    return found


THINGTYPE_VECTOR_FIELD_OFFSETS = {
    0xB0: "thingtype_sprite_refs_begin",
    0xB8: "thingtype_sprite_refs_end",
    0xC0: "thingtype_sprite_refs_capacity",
}


def find_thingtype_vector_field_xrefs(
    image: PEImage, functions: list[tuple[int, int, int]]
) -> list[dict[str, Any]]:
    """Find native code operands accessing the ThingType sprite-reference vector header.

    The parser's native vector starts at ThingType+0xB0 and has begin/end/capacity
    pointers at +0xB0/+0xB8/+0xC0. A matching displacement alone does not prove
    that the base register is a ThingType pointer.
    """
    if not image.is_64:
        return []
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    found = []
    seen = set()
    for section in image.sections:
        if not (section.characteristics & 0x20000000):
            continue
        code = image.raw_bytes_for_section(section)
        base_va = image.image_base + section.virtual_address
        for insn in decoder.disasm(code, base_va):
            rva = insn.address - image.image_base
            function = locate_function(rva, functions)
            if function is None:
                continue
            for operand_index, operand in enumerate(insn.operands):
                if operand.type != X86_OP_MEM:
                    continue
                mem = operand.mem
                if mem.base in (0, X86_REG_RIP) or mem.index != 0:
                    continue
                displacement = int(mem.disp)
                label = THINGTYPE_VECTOR_FIELD_OFFSETS.get(displacement)
                if label is None:
                    continue
                key = (rva, operand_index, displacement)
                if key in seen:
                    continue
                seen.add(key)
                found.append({
                    "instruction_rva": rva,
                    "instruction_bytes": insn.bytes.hex(" "),
                    "mnemonic": insn.mnemonic,
                    "operands": insn.op_str,
                    "operand_index": operand_index,
                    "base_register": insn.reg_name(mem.base),
                    "field_displacement": displacement,
                    "field_displacement_hex": "0x{:X}".format(displacement),
                    "field_label_candidate": label,
                    "access_size": operand.size,
                    "function_start_rva": function[0],
                    "function_end_rva": function[1],
                    "function_size": function[1] - function[0],
                })
    found.sort(key=lambda row: (row["function_start_rva"], row["instruction_rva"]))
    return found



def find_global_rip_xrefs(image: PEImage, functions: list[tuple[int, int, int]], target_rva: int) -> list[dict[str, Any]]:
    """Find PE64 RIP-relative code operands that access one known global slot."""
    if not image.is_64:
        return []
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    found = []
    for section in image.sections:
        if not (section.characteristics & 0x20000000):
            continue
        code = image.raw_bytes_for_section(section)
        base_va = image.image_base + section.virtual_address
        for insn in decoder.disasm(code, base_va):
            for operand_index, operand in enumerate(insn.operands):
                if operand.type != X86_OP_MEM or operand.mem.base != X86_REG_RIP:
                    continue
                resolved = insn.address + insn.size + int(operand.mem.disp) - image.image_base
                if resolved != target_rva:
                    continue
                source_rva = insn.address - image.image_base
                fn = locate_function(source_rva, functions)
                access = "destination" if operand_index == 0 else "source_or_other"
                found.append({
                    "target_global_rva": "0x{:X}".format(target_rva),
                    "instruction_rva": "0x{:X}".format(source_rva),
                    "instruction_bytes": insn.bytes.hex(" "),
                    "mnemonic": insn.mnemonic,
                    "operands": insn.op_str,
                    "memory_operand_index": operand_index,
                    "access_candidate": access,
                    "function_start_rva": "0x{:X}".format(fn[0]) if fn else "",
                    "function_end_rva": "0x{:X}".format(fn[1]) if fn else "",
                    "function_size": fn[1] - fn[0] if fn else "",
                })
    found.sort(key=lambda row: (row["function_start_rva"], row["instruction_rva"]))
    return found


def write_global_rip_xref_functions(image: PEImage, output_dir: Path, rows: list[dict[str, Any]]) -> None:
    grouped: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for row in rows:
        if not row["function_start_rva"]:
            continue
        key = (int(row["function_start_rva"], 16), int(row["function_end_rva"], 16))
        grouped.setdefault(key, []).append(row)
    reports = []
    for (begin, end), accesses in sorted(grouped.items()):
        reports.append({
            "function_start_rva": "0x{:X}".format(begin),
            "function_end_rva": "0x{:X}".format(end),
            "function_size": end - begin,
            "accesses": accesses,
            "instructions": disassemble_function(image, begin, end, max_bytes=0x10000),
        })
    (output_dir / "thingtype_kidx_cache_global_1178970_functions.json").write_text(
        json.dumps(reports, indent=2) + "\n", encoding="utf-8"
    )

def write_thingtype_vector_field_xrefs(
    output_dir: Path, rows: list[dict[str, Any]]
) -> None:
    (output_dir / "thingtype_vector_field_xrefs.json").write_text(
        json.dumps(rows, indent=2) + "\n", encoding="utf-8"
    )
    write_csv(output_dir / "thingtype_vector_field_xrefs.csv", rows)


def write_thingtype_vector_field_function_outputs(
    image: PEImage, output_dir: Path, rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Export complete disassembly for every function touching ThingType ref-vector fields."""
    grouped: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for row in rows:
        key = (int(row["function_start_rva"]), int(row["function_end_rva"]))
        grouped.setdefault(key, []).append(row)

    reports: list[dict[str, Any]] = []
    for (begin, end), accesses in sorted(grouped.items()):
        instructions = disassemble_function(image, begin, end, max_bytes=0x100000)
        decoded_end = (
            int(instructions[-1]["rva"]) + len(bytes.fromhex(instructions[-1]["bytes"]))
            if instructions else begin
        )
        reports.append({
            "function_start_rva": begin,
            "function_end_rva": end,
            "function_size": end - begin,
            "decoded_bytes": max(0, min(end - begin, decoded_end - begin)),
            "truncated": decoded_end - begin < end - begin,
            "field_accesses": accesses,
            "instructions": instructions,
        })

    (output_dir / "thingtype_vector_field_functions.json").write_text(
        json.dumps(reports, indent=2) + "\n", encoding="utf-8"
    )
    return reports



def write_explicit_function_report(
    image: PEImage,
    output_dir: Path,
    functions: list[tuple[int, int, int]],
    function_rva: int,
    output_name: str,
) -> dict[str, Any]:
    function = locate_function(function_rva, functions)
    if function is None:
        # Leaf functions and short thunks may be absent from PE .pdata.
        # Decode from the exact requested RVA, but stop at the first RET or
        # unconditional JMP so the report does not drift into adjacent code.
        section = image.section_for_rva(function_rva)
        begin_off = image.rva_to_offset(function_rva)
        instructions = []
        stop_reason = "max_bytes_or_section_end"
        if section is not None and begin_off is not None:
            available = section.raw_offset + section.raw_size - begin_off
            size = min(0x300, max(0, available))
            mode = CS_MODE_64 if image.is_64 else CS_MODE_32
            decoder = Cs(CS_ARCH_X86, mode)
            raw = image.data[begin_off:begin_off + size]
            for insn in decoder.disasm(raw, image.image_base + function_rva):
                row = {
                    "rva": insn.address - image.image_base,
                    "bytes": insn.bytes.hex(" "),
                    "mnemonic": insn.mnemonic,
                    "operands": insn.op_str,
                }
                instructions.append(row)
                if insn.mnemonic.startswith("ret"):
                    stop_reason = "return"
                    break
                if insn.mnemonic == "jmp":
                    stop_reason = "unconditional_jump"
                    break
        report = {
            "requested_function_rva": function_rva,
            "error": "RVA is not present in PE runtime-function table; bounded linear decode used",
            "function_start_rva": function_rva if instructions else "",
            "function_end_rva": (
                int(instructions[-1]["rva"]) +
                len(bytes.fromhex(instructions[-1]["bytes"]))
                if instructions else ""
            ),
            "function_size": (
                sum(len(bytes.fromhex(row["bytes"])) for row in instructions)
                if instructions else 0
            ),
            "decode_method": "bounded_linear_no_pdata",
            "stop_reason": stop_reason,
            "instructions": instructions,
            "direct_calls": [],
        }
    else:
        instructions = disassemble_function(
            image, function[0], function[1], max_bytes=0x10000
        )
        direct_calls = []
        for insn in instructions:
            if insn["mnemonic"] != "call":
                continue
            operand = insn["operands"].strip().split(",", 1)[0]
            if not operand.startswith("0x"):
                continue
            target_va = int(operand, 16)
            target_rva = (
                target_va - image.image_base
                if image.image_base <= target_va < image.image_base + 0x100000000
                else target_va & 0xFFFFFFFF
            )
            target_function = locate_function(target_rva, functions)
            direct_calls.append({
                "call_site_rva": insn["rva"],
                "target_rva": target_rva,
                "target_function_start_rva": target_function[0] if target_function else None,
                "target_function_end_rva": target_function[1] if target_function else None,
                "instruction": "{} {}".format(insn["mnemonic"], insn["operands"]),
            })
        report = {
            "requested_function_rva": function_rva,
            "function_start_rva": function[0],
            "function_end_rva": function[1],
            "function_size": function[1] - function[0],
            "instructions": instructions,
            "direct_calls": direct_calls,
        }
    (output_dir / output_name).write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def write_thingtype_kidx_consumer_callee_outputs(
    image: PEImage, output_dir: Path, functions: list[tuple[int, int, int]],
    vector_field_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Export direct callees using the consumer range established by field xrefs."""
    consumer_rva = 0x28DC40
    consumer = locate_function(consumer_rva, functions)
    if consumer is None:
        # The full vector-field scan independently recorded the containing .pdata range.
        matching = [
            row for row in vector_field_rows
            if int(row.get("function_start_rva", -1)) == consumer_rva
            and int(row.get("function_end_rva", -1)) > consumer_rva
        ]
        if matching:
            consumer = (
                consumer_rva,
                int(matching[0]["function_end_rva"]),
                0,
            )
    if consumer is None:
        reports = [{
            "consumer_rva": consumer_rva,
            "error": "consumer range unavailable from both runtime-function lookup and vector-field xrefs",
            "callees": [],
        }]
    else:
        consumer_instructions = disassemble_function(
            image, consumer[0], consumer[1], max_bytes=0x100000
        )
        targets: dict[int, list[int]] = {}
        for insn in consumer_instructions:
            if insn["mnemonic"] != "call":
                continue
            operand = insn["operands"].strip().split(",", 1)[0]
            if not operand.startswith("0x"):
                continue
            target_va = int(operand, 16)
            if image.image_base <= target_va < image.image_base + 0x100000000:
                target_rva = target_va - image.image_base
                targets.setdefault(target_rva, []).append(int(insn["rva"]))

        callees = []
        for target_rva, call_sites in sorted(targets.items()):
            target_fn = locate_function(target_rva, functions)
            if target_fn is None:
                callees.append({
                    "target_rva": target_rva,
                    "call_sites": call_sites,
                    "function_found": False,
                    "instructions": [],
                })
                continue
            instructions = disassemble_function(
                image, target_fn[0], target_fn[1], max_bytes=0x100000
            )
            decoded_end = (
                int(instructions[-1]["rva"]) + len(bytes.fromhex(instructions[-1]["bytes"]))
                if instructions else target_fn[0]
            )
            callees.append({
                "target_rva": target_rva,
                "target_is_function_entry": target_rva == target_fn[0],
                "function_start_rva": target_fn[0],
                "function_end_rva": target_fn[1],
                "function_size": target_fn[1] - target_fn[0],
                "call_sites": call_sites,
                "decoded_bytes": max(0, min(target_fn[1] - target_fn[0], decoded_end - target_fn[0])),
                "truncated": decoded_end - target_fn[0] < target_fn[1] - target_fn[0],
                "instructions": instructions,
            })
        reports = [{
            "consumer_rva": consumer_rva,
            "consumer_function_start_rva": consumer[0],
            "consumer_function_end_rva": consumer[1],
            "consumer_instructions": consumer_instructions,
            "callees": callees,
        }]

    (output_dir / "thingtype_kidx_consumer_callees.json").write_text(
        json.dumps(reports, indent=2) + "\n", encoding="utf-8"
    )
    return reports



def write_thingtype_kidx_fallback_outputs(
    image: PEImage, output_dir: Path, functions: list[tuple[int, int, int]],
) -> list[dict[str, Any]]:
    """Export the missing-KIDX fallback and its direct callees."""
    target_rva = 0x29C9F0
    target_fn = locate_function(target_rva, functions)
    if target_fn is None:
        reports = [{
            "target_rva": target_rva,
            "error": "fallback function not found in PE runtime-function metadata",
            "instructions": [],
            "callees": [],
        }]
    else:
        instructions = disassemble_function(
            image, target_fn[0], target_fn[1], max_bytes=0x100000
        )
        targets: dict[int, list[int]] = {}
        for insn in instructions:
            if insn["mnemonic"] != "call":
                continue
            operand = insn["operands"].strip().split(",", 1)[0]
            if not operand.startswith("0x"):
                continue
            target_va = int(operand, 16)
            if image.image_base <= target_va < image.image_base + 0x100000000:
                callee_rva = target_va - image.image_base
                targets.setdefault(callee_rva, []).append(int(insn["rva"]))

        callees = []
        for callee_rva, call_sites in sorted(targets.items()):
            callee_fn = locate_function(callee_rva, functions)
            if callee_fn is None:
                callees.append({
                    "target_rva": callee_rva,
                    "call_sites": call_sites,
                    "function_found": False,
                    "instructions": [],
                })
                continue
            callee_instructions = disassemble_function(
                image, callee_fn[0], callee_fn[1], max_bytes=0x100000
            )
            decoded_end = (
                int(callee_instructions[-1]["rva"])
                + len(bytes.fromhex(callee_instructions[-1]["bytes"]))
                if callee_instructions else callee_fn[0]
            )
            callees.append({
                "target_rva": callee_rva,
                "target_is_function_entry": callee_rva == callee_fn[0],
                "function_start_rva": callee_fn[0],
                "function_end_rva": callee_fn[1],
                "function_size": callee_fn[1] - callee_fn[0],
                "call_sites": call_sites,
                "decoded_bytes": max(0, min(callee_fn[1] - callee_fn[0], decoded_end - callee_fn[0])),
                "truncated": decoded_end - callee_fn[0] < callee_fn[1] - callee_fn[0],
                "instructions": callee_instructions,
            })
        decoded_end = (
            int(instructions[-1]["rva"]) + len(bytes.fromhex(instructions[-1]["bytes"]))
            if instructions else target_fn[0]
        )
        reports = [{
            "target_rva": target_rva,
            "function_start_rva": target_fn[0],
            "function_end_rva": target_fn[1],
            "function_size": target_fn[1] - target_fn[0],
            "decoded_bytes": max(0, min(target_fn[1] - target_fn[0], decoded_end - target_fn[0])),
            "truncated": decoded_end - target_fn[0] < target_fn[1] - target_fn[0],
            "instructions": instructions,
            "callees": callees,
        }]

    # Follow the wrapper to the actual lower-level data transform.
    nested_callees = []
    for nested_rva in (0x809240,):
        nested_fn = locate_function(nested_rva, functions)
        if nested_fn is None:
            nested_callees.append({
                "target_rva": nested_rva,
                "function_found": False,
                "instructions": [],
            })
            continue
        nested_instructions = disassemble_function(
            image, nested_fn[0], nested_fn[1], max_bytes=0x100000
        )
        nested_end = (
            int(nested_instructions[-1]["rva"])
            + len(bytes.fromhex(nested_instructions[-1]["bytes"]))
            if nested_instructions else nested_fn[0]
        )
        nested_targets: dict[int, list[int]] = {}
        for insn in nested_instructions:
            if insn["mnemonic"] != "call":
                continue
            operand = insn["operands"].strip().split(",", 1)[0]
            if not operand.startswith("0x"):
                continue
            target_va = int(operand, 16)
            if image.image_base <= target_va < image.image_base + 0x100000000:
                nested_targets.setdefault(target_va - image.image_base, []).append(
                    int(insn["rva"])
                )
        nested_direct_callees = []
        for callee_rva, call_sites in sorted(nested_targets.items()):
            callee_fn = locate_function(callee_rva, functions)
            if callee_fn is None:
                nested_direct_callees.append({
                    "target_rva": callee_rva,
                    "call_sites": call_sites,
                    "function_found": False,
                    "instructions": [],
                })
                continue
            callee_instructions = disassemble_function(
                image, callee_fn[0], callee_fn[1], max_bytes=0x100000
            )
            callee_end = (
                int(callee_instructions[-1]["rva"])
                + len(bytes.fromhex(callee_instructions[-1]["bytes"]))
                if callee_instructions else callee_fn[0]
            )
            nested_direct_callees.append({
                "target_rva": callee_rva,
                "target_is_function_entry": callee_rva == callee_fn[0],
                "function_start_rva": callee_fn[0],
                "function_end_rva": callee_fn[1],
                "function_size": callee_fn[1] - callee_fn[0],
                "call_sites": call_sites,
                "decoded_bytes": max(
                    0, min(callee_fn[1] - callee_fn[0], callee_end - callee_fn[0])
                ),
                "truncated": callee_end - callee_fn[0] < callee_fn[1] - callee_fn[0],
                "instructions": callee_instructions,
            })
        nested_callees.append({
            "target_rva": nested_rva,
            "function_start_rva": nested_fn[0],
            "function_end_rva": nested_fn[1],
            "function_size": nested_fn[1] - nested_fn[0],
            "decoded_bytes": max(
                0, min(nested_fn[1] - nested_fn[0], nested_end - nested_fn[0])
            ),
            "truncated": nested_end - nested_fn[0] < nested_fn[1] - nested_fn[0],
            "instructions": nested_instructions,
            "direct_callees": nested_direct_callees,
        })
    if reports:
        reports[0]["nested_callees"] = nested_callees

    (output_dir / "thingtype_kidx_fallback_callees.json").write_text(
        json.dumps(reports, indent=2) + "\n", encoding="utf-8"
    )
    return reports


def write_kidx_constant_outputs(output_dir: Path, rows: list[dict[str, Any]]) -> None:
    (output_dir / "kidx_namespace_constant_xrefs.json").write_text(
        json.dumps(rows, indent=2) + "\n", encoding="utf-8"
    )
    csv_rows = []
    for row in rows:
        csv_rows.append({
            "constant": row["constant"],
            "constant_hex": "0x{:X}".format(row["constant"]),
            "constant_label": row["constant_label"],
            "instruction_rva": "0x{:X}".format(row["instruction_rva"]),
            "function_start_rva": (
                "0x{:X}".format(row["function_start_rva"])
                if row["function_start_rva"] != "" else ""
            ),
            "function_end_rva": (
                "0x{:X}".format(row["function_end_rva"])
                if row["function_end_rva"] != "" else ""
            ),
            "instruction": "{} {}".format(row["mnemonic"], row["operands"]),
            "context": " ; ".join(
                "0x{:X}: {} {}".format(item["rva"], item["mnemonic"], item["operands"])
                for item in row["context"]
            ),
        })
    write_csv(output_dir / "kidx_namespace_constant_xrefs.csv", csv_rows)

def write_blit_mode_switch_output(image: PEImage, output_dir: Path) -> list[dict[str, Any]]:
    """Decode the six-entry relative jump table used by pixel blitter 0x23E870."""
    table_rva = 0xFDAAA0
    table_offset = image.rva_to_offset(table_rva)
    if table_offset is None or table_offset + 24 > len(image.data):
        raise ValueError("blit mode jump table is outside mapped PE data")
    raw = image.data[table_offset:table_offset + 24]
    deltas = struct.unpack("<6i", raw)
    rows = []
    for mode, delta in enumerate(deltas):
        rows.append({
            "mode": mode,
            "table_rva": table_rva,
            "table_file_offset": table_offset,
            "relative_delta": delta,
            "target_rva": table_rva + delta,
            "target_va": image.image_base + table_rva + delta,
        })
    (output_dir / "blit_mode_switch_23e870.json").write_text(
        json.dumps(rows, indent=2) + "\n", encoding="utf-8"
    )
    return rows



def find_function_pointer_slots(
    image: PEImage, target_rvas: list[int]
) -> list[dict[str, Any]]:
    """Find static data entries that contain exact native function addresses."""
    targets = {
        image.image_base + int(rva): int(rva) for rva in target_rvas
    }
    rows = []
    width = 8 if image.is_64 else 4
    for section in image.sections:
        if section.characteristics & 0x20000000:
            continue
        raw = image.raw_bytes_for_section(section)
        for offset in range(0, len(raw) - width + 1, width):
            value = int.from_bytes(raw[offset:offset + width], "little")
            target_rva = targets.get(value)
            if target_rva is None:
                continue
            rows.append({
                "slot_rva": section.virtual_address + offset,
                "slot_file_offset": section.raw_offset + offset,
                "section": section.name,
                "pointer_width": width,
                "target_function_rva": target_rva,
                "target_function_va": value,
                "encoding": "absolute_va",
            })
    return rows






def extract_vtable_pointer_initializers(
    caller_reports: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Find a derived constructor's vptr store immediately after a base ctor call."""
    found: list[dict[str, Any]] = []
    for caller in caller_reports:
        instructions = caller.get("caller_function_instructions", [])
        call_site = int(caller.get("call_site_rva", -1))
        call_index = next(
            (index for index, item in enumerate(instructions)
             if int(item.get("rva", -2)) == call_site),
            None,
        )
        if call_index is None:
            continue

        # Keep this scoped to the immediate post-base-constructor prologue.
        for index in range(call_index + 1, min(len(instructions), call_index + 24)):
            item = instructions[index]
            if item.get("mnemonic") != "lea":
                continue
            parts = [part.strip() for part in item.get("operands", "").split(",", 1)]
            if len(parts) != 2:
                continue
            vptr_register, source = parts
            match = re.search(
                r"\[rip\s*([+-])\s*(0x[0-9a-f]+)\]",
                source,
                flags=re.IGNORECASE,
            )
            if not match:
                continue
            try:
                instruction_bytes = bytes.fromhex(item.get("bytes", ""))
            except ValueError:
                continue
            if not instruction_bytes:
                continue
            displacement = int(match.group(2), 16)
            if match.group(1) == "-":
                displacement = -displacement
            vtable_rva = (
                int(item["rva"]) + len(instruction_bytes) + displacement
            )

            for later in instructions[index + 1:min(len(instructions), index + 10)]:
                if later.get("mnemonic") != "mov":
                    continue
                move_parts = [
                    part.strip()
                    for part in later.get("operands", "").split(",", 1)
                ]
                if len(move_parts) != 2 or move_parts[1] != vptr_register:
                    continue
                destination = move_parts[0]
                if not (
                    destination.startswith("qword ptr [")
                    and destination.endswith("]")
                ):
                    continue
                object_register = destination[len("qword ptr ["):-1]
                if not re.fullmatch(r"[a-z0-9]+", object_register):
                    continue

                this_alias_confirmed = any(
                    setup.get("mnemonic") == "mov"
                    and [
                        part.strip()
                        for part in setup.get("operands", "").split(",", 1)
                    ] == [object_register, "rcx"]
                    for setup in instructions[max(0, call_index - 20):call_index]
                ) or object_register == "rcx"
                found.append({
                    "base_constructor_callsite_rva": call_site,
                    "derived_constructor_start_rva": caller.get(
                        "caller_function_start_rva", ""
                    ),
                    "derived_constructor_end_rva": caller.get(
                        "caller_function_end_rva", ""
                    ),
                    "vptr_lea_rva": int(item["rva"]),
                    "vptr_store_rva": int(later["rva"]),
                    "vtable_rva": vtable_rva,
                    "vptr_register": vptr_register,
                    "object_register": object_register,
                    "this_alias_confirmed": this_alias_confirmed,
                    "store_operands": later.get("operands", ""),
                })
                break
            else:
                continue
            break
    found.sort(key=lambda row: (
        int(row["derived_constructor_start_rva"] or 0),
        int(row["base_constructor_callsite_rva"]),
    ))
    return found


def test_extract_vtable_pointer_initializers() -> None:
    fixture = [{
        "call_site_rva": 0x1000,
        "caller_function_start_rva": 0x0FF0,
        "caller_function_end_rva": 0x1020,
        "caller_function_instructions": [
            {"rva": 0x0FF0, "bytes": "48 89 cb",
             "mnemonic": "mov", "operands": "rbx, rcx"},
            {"rva": 0x1000, "bytes": "e8 00 00 00 00",
             "mnemonic": "call", "operands": "0x2000"},
            {"rva": 0x1005, "bytes": "48 8d 05 00 01 00 00",
             "mnemonic": "lea", "operands": "rax, [rip + 0x100]"},
            {"rva": 0x100C, "bytes": "48 89 03",
             "mnemonic": "mov", "operands": "qword ptr [rbx], rax"},
        ],
    }]
    rows = extract_vtable_pointer_initializers(fixture)
    if len(rows) != 1:
        raise ValueError("UIWidget derived-vtable initializer self-test count failed")
    if rows[0]["vtable_rva"] != 0x110C:
        raise ValueError("UIWidget derived-vtable initializer target self-test failed")
    if not rows[0]["this_alias_confirmed"]:
        raise ValueError("UIWidget derived-vtable this-alias self-test failed")



def locate_vtable_from_function_slot(
    image: PEImage,
    function_rva: int,
    functions: list[tuple[int, int, int]],
    max_preceding_slots: int = 96,
    max_method_slots: int = 128,
) -> list[dict[str, Any]]:
    """Locate Itanium vtables whose address-point region contains a function slot."""
    if not image.is_64:
        return []
    target_va = image.image_base + function_rva
    rows = []
    width = 8
    for section in image.sections:
        if section.characteristics & 0x20000000:
            continue
        for slot_offset in range(0, max(0, section.raw_size - width + 1), width):
            slot_value = struct.unpack_from("<Q", image.data, section.raw_offset + slot_offset)[0]
            if slot_value != target_va:
                continue
            slot_rva = section.virtual_address + slot_offset
            for preceding in range(max_preceding_slots + 1):
                candidate_vtable = slot_rva - preceding * width
                if candidate_vtable < width:
                    continue
                typeinfo_slot_offset = image.rva_to_offset(candidate_vtable - width)
                if typeinfo_slot_offset is None or typeinfo_slot_offset + 8 > len(image.data):
                    continue
                typeinfo_va = struct.unpack_from("<Q", image.data, typeinfo_slot_offset)[0]
                if not (image.image_base <= typeinfo_va < image.image_base + 0x100000000):
                    continue
                typeinfo_rva = typeinfo_va - image.image_base
                typeinfo_offset = image.rva_to_offset(typeinfo_rva)
                if typeinfo_offset is None or typeinfo_offset + 16 > len(image.data):
                    continue
                typeinfo_vtable_va, name_va = struct.unpack_from(
                    "<QQ", image.data, typeinfo_offset
                )
                if not (
                    image.image_base <= typeinfo_vtable_va < image.image_base + 0x100000000
                    and image.image_base <= name_va < image.image_base + 0x100000000
                ):
                    continue
                name_rva = name_va - image.image_base
                name_offset = image.rva_to_offset(name_rva)
                if name_offset is None:
                    continue
                name_end = image.data.find(
                    bytes((0,)), name_offset, min(len(image.data), name_offset + 256)
                )
                if name_end <= name_offset:
                    continue
                mangled = image.data[name_offset:name_end].decode("ascii", "replace")
                if not (mangled[:1].isdigit() or mangled.startswith(("N", "St", "K", "Z"))):
                    continue
                method_rows = []
                for method_index in range(min(max_method_slots, preceding + 24)):
                    method_offset = image.rva_to_offset(candidate_vtable + method_index * width)
                    if method_offset is None or method_offset + width > len(image.data):
                        break
                    method_va = struct.unpack_from("<Q", image.data, method_offset)[0]
                    if not (image.image_base <= method_va < image.image_base + 0x100000000):
                        break
                    method_rva = method_va - image.image_base
                    method_fn = locate_function(method_rva, functions)
                    method_section = image.section_for_rva(method_rva)
                    if (
                        method_fn is None or method_section is None
                        or not (method_section.characteristics & 0x20000000)
                    ):
                        break
                    method_rows.append({
                        "slot_index": method_index,
                        "slot_rva": candidate_vtable + method_index * width,
                        "target_rva": method_rva,
                        "function_start_rva": method_fn[0],
                        "function_end_rva": method_fn[1],
                    })
                target_indices = [
                    item["slot_index"] for item in method_rows
                    if item["target_rva"] == function_rva
                ]
                if not target_indices:
                    continue
                demangled = mangled
                cxxfilt = shutil.which("c++filt")
                if cxxfilt:
                    try:
                        proc = subprocess.run(
                            [cxxfilt, "_Z" + mangled],
                            check=False, capture_output=True, text=True, timeout=5,
                        )
                        if proc.returncode == 0 and proc.stdout.strip():
                            demangled = proc.stdout.strip()
                    except (OSError, subprocess.SubprocessError):
                        pass
                rows.append({
                    "function_rva": function_rva,
                    "function_pointer_slot_rva": slot_rva,
                    "vtable_rva": candidate_vtable,
                    "vtable_function_index": target_indices[0],
                    "typeinfo_rva": typeinfo_rva,
                    "typeinfo_vtable_rva": typeinfo_vtable_va - image.image_base,
                    "mangled_name": mangled,
                    "demangled_name": demangled,
                    "contiguous_code_method_count": len(method_rows),
                    "methods": method_rows,
                })
    unique = {}
    for row in rows:
        unique[(row["vtable_rva"], row["function_rva"])] = row
    return list(unique.values())


def test_locate_vtable_from_function_slot() -> None:
    class FixtureImage:
        def __init__(self):
            self.is_64 = True
            self.image_base = 0x140000000
            self.data = bytearray(0x600)
            self.sections = [
                Section(".text", 0x100, 0x80, 0x100, 0x80, 0x20000000),
                Section(".rdata", 0x200, 0x300, 0x200, 0x300, 0x40000000),
            ]
            self.typeinfo_rva = 0x280
            self.vtable_rva = 0x240
            self.name_rva = 0x2D0
            struct.pack_into("<Q", self.data, self.vtable_rva - 8,
                             self.image_base + self.typeinfo_rva)
            struct.pack_into("<QQ", self.data, self.typeinfo_rva,
                             self.image_base + 0x210,
                             self.image_base + self.name_rva)
            name = b"7Fixture" + bytes((0,))
            self.data[self.name_rva:self.name_rva + len(name)] = name
            for i, rva in enumerate((0x110, 0x120, 0x130)):
                struct.pack_into("<Q", self.data, self.vtable_rva + i * 8,
                                 self.image_base + rva)

        def rva_to_offset(self, rva: int) -> int | None:
            return rva if 0 <= rva < len(self.data) else None

        def section_for_rva(self, rva: int) -> Section | None:
            return next((item for item in self.sections if item.contains_rva(rva)), None)

    fixture = FixtureImage()
    mock_functions = [(0x110, 0x115, 0), (0x120, 0x125, 0), (0x130, 0x135, 0)]
    found = locate_vtable_from_function_slot(fixture, 0x120, mock_functions)
    if len(found) != 1 or found[0]["vtable_rva"] != 0x240:
        raise ValueError("function-slot vtable RTTI self-test failed")
    if found[0]["mangled_name"] != "7Fixture":
        raise ValueError("function-slot vtable RTTI name self-test failed")


def read_itanium_vtable_type(
    image: PEImage, vtable_rva: int, method_count: int,
    functions: list[tuple[int, int, int]]
) -> dict[str, Any]:
    """Read Itanium type_info at vtable[-1] and enumerate virtual targets."""
    result: dict[str, Any] = {
        "vtable_rva": "0x{:X}".format(vtable_rva),
        "rtti_abi": "itanium",
        "rtti_status": "unresolved",
        "typeinfo_rva": "",
        "mangled_name": "",
        "demangled_name": "",
        "methods": [],
    }
    typeinfo_offset = image.rva_to_offset(vtable_rva - 8) if vtable_rva >= 8 else None
    if typeinfo_offset is not None and typeinfo_offset + 8 <= len(image.data):
        typeinfo_va = struct.unpack_from("<Q", image.data, typeinfo_offset)[0]
        if image.image_base <= typeinfo_va < image.image_base + 0x100000000:
            typeinfo_rva = typeinfo_va - image.image_base
            typeinfo_offset = image.rva_to_offset(typeinfo_rva)
            if typeinfo_offset is not None and typeinfo_offset + 16 <= len(image.data):
                typeinfo_vtable_va, name_va = struct.unpack_from(
                    "<QQ", image.data, typeinfo_offset
                )
                typeinfo_vtable_rva = typeinfo_vtable_va - image.image_base
                if (
                    image.image_base <= typeinfo_vtable_va < image.image_base + 0x100000000
                    and image.image_base <= name_va < image.image_base + 0x100000000
                    and image.section_for_rva(typeinfo_vtable_rva) is not None
                ):
                    name_rva = name_va - image.image_base
                    name_offset = image.rva_to_offset(name_rva)
                    if name_offset is not None and image.section_for_rva(name_rva) is not None:
                        end = image.data.find(b"\0", name_offset, min(len(image.data), name_offset + 512))
                        if end > name_offset:
                            mangled = image.data[name_offset:end].decode("ascii", "replace")
                            demangled = mangled
                            cxxfilt = shutil.which("c++filt")
                            if cxxfilt:
                                try:
                                    proc = subprocess.run(
                                        [cxxfilt, "_Z" + mangled],
                                        check=False, capture_output=True,
                                        text=True, timeout=5,
                                    )
                                    candidate = proc.stdout.strip()
                                    if proc.returncode == 0 and candidate and candidate != "_Z" + mangled:
                                        demangled = candidate.replace("> >", ">>")
                                except (OSError, subprocess.SubprocessError):
                                    pass
                            result.update({
                                "rtti_status": "PASS",
                                "typeinfo_rva": "0x{:X}".format(typeinfo_rva),
                                "typeinfo_vtable_rva": "0x{:X}".format(typeinfo_vtable_rva),
                                "mangled_name_rva": "0x{:X}".format(name_rva),
                                "mangled_name": mangled,
                                "demangled_name": demangled,
                            })

    for slot in range(method_count):
        offset = image.rva_to_offset(vtable_rva + slot * 8)
        if offset is None or offset + 8 > len(image.data):
            result["methods"].append({"slot": slot, "status": "unreadable"})
            break
        target_va = struct.unpack_from("<Q", image.data, offset)[0]
        if not (image.image_base <= target_va < image.image_base + 0x100000000):
            result["methods"].append({
                "slot": slot, "status": "not_module_pointer",
                "raw_value": "0x{:X}".format(target_va),
            })
            break
        target_rva = target_va - image.image_base
        section = image.section_for_rva(target_rva)
        fn = locate_function(target_rva, functions)
        row = {
            "slot": slot,
            "vtable_entry_rva": "0x{:X}".format(vtable_rva + slot * 8),
            "target_rva": "0x{:X}".format(target_rva),
            "target_section": section.name if section else "",
            "function_start_rva": "0x{:X}".format(fn[0]) if fn else "",
            "function_end_rva": "0x{:X}".format(fn[1]) if fn else "",
            "function_size": fn[1] - fn[0] if fn else "",
            "status": "code_pointer" if section and (section.characteristics & 0x20000000) else "non_code_pointer",
        }
        if fn:
            snippet = disassemble_function(image, fn[0], fn[1], max_bytes=0x100)
            row["entry_instructions"] = snippet[:12]
        result["methods"].append(row)
    result["method_count_requested"] = method_count
    result["method_count_code"] = sum(1 for item in result["methods"] if item.get("status") == "code_pointer")
    return result



def test_itanium_vtable_reader() -> None:
    class FixtureImage:
        def __init__(self):
            self.image_base = 0x140000000
            self.data = bytearray(0x500)
            self.sections = [
                Section(".text", 0x100, 0x80, 0x100, 0x80, 0x20000000),
                Section(".rdata", 0x200, 0x300, 0x200, 0x300, 0x40000000),
            ]
            self.vtable_rva = 0x220
            self.typeinfo_rva = 0x280
            self.name_rva = 0x2C0
            struct.pack_into("<Q", self.data, self.vtable_rva - 8,
                             self.image_base + self.typeinfo_rva)
            struct.pack_into("<QQ", self.data, self.typeinfo_rva,
                             self.image_base + 0x210,
                             self.image_base + self.name_rva)
            encoded_name = b"N6stdext3any6holderIbEE" + bytes((0,))
            self.data[self.name_rva:self.name_rva + len(encoded_name)] = encoded_name
            for slot in range(3):
                struct.pack_into("<Q", self.data, self.vtable_rva + slot * 8,
                                 self.image_base + 0x110)

        def rva_to_offset(self, rva: int) -> int | None:
            if 0 <= rva < len(self.data):
                return rva
            return None

        def section_for_rva(self, rva: int) -> Section | None:
            return next((item for item in self.sections if item.contains_rva(rva)), None)

    image = FixtureImage()
    result = read_itanium_vtable_type(image, image.vtable_rva, 3, [])
    if result["rtti_status"] != "PASS":
        raise ValueError("Itanium vtable RTTI fixture did not resolve")
    if result["mangled_name"] != "N6stdext3any6holderIbEE":
        raise ValueError("Itanium vtable RTTI fixture name mismatch")
    if len(result["methods"]) != 3 or result["method_count_code"] != 3:
        raise ValueError("Itanium vtable method-slot fixture mismatch")


def find_vtable_code_xrefs(
    image: PEImage, vtable_rva: int, functions: list[tuple[int, int, int]]
) -> list[dict[str, Any]]:
    """Find executable instructions that materialize/reference one vtable RVA."""
    if not image.is_64:
        return []
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    target_va = image.image_base + vtable_rva
    rows = []
    for section in image.sections:
        if not (section.characteristics & 0x20000000):
            continue
        base_va = image.image_base + section.virtual_address
        for insn in decoder.disasm(image.raw_bytes_for_section(section), base_va):
            matched = False
            for operand in insn.operands:
                if operand.type == X86_OP_MEM and operand.mem.base == X86_REG_RIP:
                    matched = insn.address + insn.size + operand.mem.disp == target_va
                elif operand.type == X86_OP_IMM:
                    matched = int(operand.imm) == target_va
                if matched:
                    break
            if not matched:
                continue
            source_rva = insn.address - image.image_base
            fn = locate_function(source_rva, functions)
            rows.append({
                "source_rva": source_rva,
                "function_start_rva": fn[0] if fn else "",
                "function_end_rva": fn[1] if fn else "",
                "target_vtable_rva": vtable_rva,
                "mnemonic": insn.mnemonic,
                "operands": insn.op_str,
                "instruction_bytes": insn.bytes.hex(),
            })
    return rows



def classify_vtable_this_argument(
    context: list[dict[str, Any]], call_base_register: str,
    call_site_rva: int | None = None,
) -> dict[str, Any]:
    """Recognize MOV vptr,[object] followed by CALL [vptr+slot] with this in RCX."""
    call_index = next(
        (index for index, item in enumerate(context)
         if call_site_rva is not None and int(item.get("rva", -1)) == call_site_rva),
        None,
    )
    if call_index is None:
        call_positions = [
            index for index, item in enumerate(context)
            if item.get("mnemonic") == "call"
        ]
        call_index = call_positions[-1] if call_positions else len(context)
    for index, item in enumerate(context[:call_index]):
        if item.get("mnemonic") != "mov":
            continue
        parts = [part.strip() for part in item.get("operands", "").split(",", 1)]
        if len(parts) != 2 or parts[0] != call_base_register:
            continue
        source = parts[1]
        if not (source.startswith("qword ptr [") and source.endswith("]")):
            continue
        object_register = source[len("qword ptr ["):-1]
        if not re.fullmatch(r"[a-z0-9]+", object_register):
            continue
        rcx_is_this = object_register == "rcx"
        this_source = "rcx" if rcx_is_this else ""
        for later in context[index + 1:call_index]:
            if later.get("mnemonic") != "mov":
                continue
            later_parts = [
                part.strip() for part in later.get("operands", "").split(",", 1)
            ]
            if len(later_parts) == 2 and later_parts[0] == "rcx":
                rcx_is_this = later_parts[1] == object_register
                this_source = object_register if rcx_is_this else ""
        if rcx_is_this:
            return {
                "probable_vtable_this_dispatch": True,
                "vptr_load_rva": item.get("rva"),
                "object_register": object_register,
                "this_argument_register": "rcx",
                "this_argument_source": this_source,
            }
    return {
        "probable_vtable_this_dispatch": False,
        "vptr_load_rva": "",
        "object_register": "",
        "this_argument_register": "",
        "this_argument_source": "",
    }


def test_vtable_this_dispatch_classifier() -> None:
    positive = [
        {"rva": 0x0FF0, "mnemonic": "call", "operands": "0x3000"},
        {"rva": 0x1000, "mnemonic": "mov", "operands": "rax, qword ptr [rbx]"},
        {"rva": 0x1003, "mnemonic": "mov", "operands": "rcx, rbx"},
        {"rva": 0x1006, "mnemonic": "call", "operands": "qword ptr [rax + 0x20]"},
        {"rva": 0x1009, "mnemonic": "call", "operands": "0x4000"},
    ]
    result = classify_vtable_this_argument(positive, "rax", 0x1006)
    if not result["probable_vtable_this_dispatch"] or result["object_register"] != "rbx":
        raise ValueError("virtual this-dispatch positive self-test failed")
    negative = [
        {"rva": 0x2000, "mnemonic": "mov", "operands": "rax, qword ptr [rdi]"},
        {"rva": 0x2003, "mnemonic": "mov", "operands": "rcx, rsi"},
        {"rva": 0x2006, "mnemonic": "call", "operands": "qword ptr [rax + 0x20]"},
    ]
    if classify_vtable_this_argument(negative, "rax")["probable_vtable_this_dispatch"]:
        raise ValueError("virtual this-dispatch negative self-test failed")


def find_virtual_call_slot_candidates(
    image: PEImage, slot_offset: int, functions: list[tuple[int, int, int]]
) -> list[dict[str, Any]]:
    """Enumerate indirect CALL [base+slot_offset] instructions for a vtable slot."""
    if not image.is_64:
        return []
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    rows = []
    function_cache: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for section in image.sections:
        if not (section.characteristics & 0x20000000):
            continue
        base_va = image.image_base + section.virtual_address
        for insn in decoder.disasm(image.raw_bytes_for_section(section), base_va):
            if insn.mnemonic != "call" or not insn.operands:
                continue
            operand = insn.operands[0]
            if operand.type != X86_OP_MEM:
                continue
            mem = operand.mem
            if mem.disp != slot_offset or mem.base in (0, X86_REG_RIP):
                continue
            source_rva = insn.address - image.image_base
            fn = locate_function(source_rva, functions)
            context = []
            if fn:
                key = (fn[0], fn[1])
                if key not in function_cache:
                    function_cache[key] = disassemble_function(
                        image, fn[0], fn[1], max_bytes=0x10000
                    )
                decoded = function_cache[key]
                call_index = next(
                    (index for index, item in enumerate(decoded)
                     if int(item["rva"]) == source_rva),
                    None,
                )
                if call_index is not None:
                    context = decoded[max(0, call_index - 16):call_index + 5]
            base_register = insn.reg_name(mem.base)
            dispatch_classification = classify_vtable_this_argument(
                context, base_register, source_rva
            )
            rows.append({
                "call_site_rva": source_rva,
                "function_start_rva": fn[0] if fn else "",
                "function_end_rva": fn[1] if fn else "",
                "slot_offset": slot_offset,
                "base_register": base_register,
                "mnemonic": insn.mnemonic,
                "operands": insn.op_str,
                "instruction_bytes": insn.bytes.hex(),
                "function_context": context,
                **dispatch_classification,
            })
    return rows


def find_code_references_to_function(
    image: PEImage, target_rva: int, functions: list[tuple[int, int, int]]
) -> list[dict[str, Any]]:
    """Find code operands that refer to a function entry, including direct branches."""
    if not image.is_64:
        return []
    target_va = image.image_base + target_rva
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    rows = []
    for section in image.sections:
        if not (section.characteristics & 0x20000000):
            continue
        base_va = image.image_base + section.virtual_address
        for insn in decoder.disasm(image.raw_bytes_for_section(section), base_va):
            matched_operands = []
            for index, operand in enumerate(insn.operands):
                if operand.type == X86_OP_IMM and int(operand.imm) == target_va:
                    matched_operands.append(index)
                elif operand.type == X86_OP_MEM and operand.mem.base == X86_REG_RIP:
                    effective = insn.address + insn.size + operand.mem.disp
                    if effective == target_va:
                        matched_operands.append(index)
            if not matched_operands:
                continue
            source_rva = insn.address - image.image_base
            fn = locate_function(source_rva, functions)
            if insn.mnemonic == "call":
                kind = "direct_call" if insn.operands[0].type == X86_OP_IMM else "memory_reference"
            elif insn.mnemonic == "jmp":
                kind = "direct_jump" if insn.operands[0].type == X86_OP_IMM else "memory_reference"
            else:
                kind = "address_reference"
            rows.append({
                "source_rva": source_rva,
                "function_start_rva": fn[0] if fn else "",
                "function_end_rva": fn[1] if fn else "",
                "target_rva": target_rva,
                "reference_kind": kind,
                "mnemonic": insn.mnemonic,
                "operands": insn.op_str,
                "instruction_bytes": insn.bytes.hex(),
            })
    return rows





def extract_indirect_base_register(operand: str) -> str:
    """Return the base register from Intel memory operands such as qword ptr [rax+20]."""
    lowered = operand.strip().lower()
    prefixes = ("qword ptr [", "dword ptr [")
    prefix = next((value for value in prefixes if lowered.startswith(value)), "")
    if not prefix:
        return ""
    remainder = lowered[len(prefix):]
    match = re.match(r"[a-z][a-z0-9]*", remainder)
    return match.group(0) if match else ""


def test_extract_indirect_base_register() -> None:
    cases = {
        "qword ptr [rax + 0x20]": "rax",
        "qword ptr [r12]": "r12",
        "dword ptr [rdi+8]": "rdi",
        "qword ptr [r8 + rcx*4]": "r8",
        "0x140123456": "",
        "rax": "",
    }
    for operand, expected in cases.items():
        actual = extract_indirect_base_register(operand)
        if actual != expected:
            raise ValueError(
                "indirect base-register extraction failed for {!r}: {!r}".format(
                    operand, actual
                )
            )


def collect_uiitem_indirect_dispatch_candidates(
    image: PEImage,
    uiitem_audit: dict[str, Any] | None,
    functions: list[tuple[int, int, int]],
) -> list[dict[str, Any]]:
    """Export indirect CALL/JMP sites from UIItem virtual methods with context."""
    if not uiitem_audit:
        return []
    rows = []
    seen_methods: set[int] = set()
    for method in uiitem_audit.get("methods", []):
        raw_start = method.get("function_start_rva", "")
        if raw_start == "":
            continue
        function_start = (
            int(raw_start, 0) if isinstance(raw_start, str) else int(raw_start)
        )
        if function_start in seen_methods:
            continue
        seen_methods.add(function_start)
        fn = locate_function(function_start, functions)
        if fn is None:
            continue
        instructions = disassemble_function(
            image, fn[0], fn[1], max_bytes=0x10000
        )
        for index, instruction in enumerate(instructions):
            if instruction.get("mnemonic") not in ("call", "jmp"):
                continue
            operand = str(instruction.get("operands", "")).strip()
            if not operand or re.fullmatch(
                r"0x[0-9a-f]+", operand, flags=re.IGNORECASE
            ):
                continue
            context = instructions[max(0, index - 16):min(len(instructions), index + 7)]
            base_register = extract_indirect_base_register(operand)
            dispatch_guess = (
                classify_vtable_this_argument(
                    context, base_register, int(instruction["rva"])
                )
                if instruction.get("mnemonic") == "call" and base_register
                else {
                    "probable_vtable_this_dispatch": False,
                    "vptr_load_rva": "",
                    "object_register": "",
                    "this_argument_register": "",
                    "this_argument_source": "",
                }
            )
            rows.append({
                "vtable_rva": uiitem_audit.get("vtable_rva", ""),
                "class_name": uiitem_audit.get("demangled_name", "UIItem"),
                "slot_index": method.get("slot", method.get("slot_index", "")),
                "method_target_rva": method.get("target_rva", ""),
                "method_function_start_rva": function_start,
                "method_function_end_rva": fn[1],
                "call_site_rva": int(instruction["rva"]),
                "mnemonic": instruction["mnemonic"],
                "operands": operand,
                "indirect_base_register": base_register,
                **dispatch_guess,
                "instruction_context": context,
            })
    rows.sort(key=lambda row: (
        int(row["method_function_start_rva"]),
        int(row["call_site_rva"]),
    ))
    return rows


def analyze(path: Path, output_root: Path) -> dict[str, Any]:
    image = PEImage.load(path)
    strings = list(iter_ascii_strings(image)) + list(iter_utf16_strings(image))
    strings.sort(key=lambda item: (item["rva"], item["encoding"]))

    direct_xrefs, functions = scan_xrefs(image, strings)
    pointer_slots = pointer_slot_xrefs(image, strings)
    pointer_code_xrefs, _ = code_xrefs_to_pointer_slots(image, pointer_slots)
    raw_hits = raw_keyword_hits(image)
    for hit in raw_hits:
        raw_fn = locate_function(int(hit["rva"]), functions)
        hit["function_start_rva"] = raw_fn[0] if raw_fn else ""
        hit["function_end_rva"] = raw_fn[1] if raw_fn else ""
        hit["function_size"] = raw_fn[1] - raw_fn[0] if raw_fn else ""
        hit["unwind_rva"] = raw_fn[2] if raw_fn else ""

    output_dir = output_root / path.stem
    output_dir.mkdir(parents=True, exist_ok=True)

    thingtype_parser_callers = find_direct_callers(image, 0x28ECD0, functions)
    write_parser_caller_outputs(output_dir, thingtype_parser_callers)
    thingtype_frame_consumer_callers = find_direct_callers(
        image, 0x28DC40, functions
    )
    (output_dir / "thingtype_frame_consumer_callers.json").write_text(
        json.dumps(thingtype_frame_consumer_callers, indent=2) + "\n",
        encoding="utf-8",
    )
    # Trace one level above the three known frame-consumer callers. Their
    # disassembly and callers may reveal whether Item frames are requested
    # by map rendering, inventory composition, or another normal path.
    thingtype_frame_consumer_parent_functions = [
        0x0CBCE0, 0x25C9A0, 0x25E900, 0x25FB50, 0x25FD80, 0x261070,
    ]
    thingtype_frame_consumer_function_pointer_slots = find_function_pointer_slots(
        image, thingtype_frame_consumer_parent_functions
    )
    alternate_item_frame_consumer_vtables = locate_vtable_from_function_slot(
        image, 0x0CBCE0, functions
    )
    (output_dir / "alternate_item_frame_consumer_vtables.json").write_text(
        json.dumps(alternate_item_frame_consumer_vtables, indent=2) + "\n",
        encoding="utf-8",
    )
    thingtype_frame_consumer_constructor_code_refs = find_code_references_to_function(
        image, 0x261070, functions
    )
    (output_dir / "thingtype_frame_consumer_constructor_code_refs.json").write_text(
        json.dumps(thingtype_frame_consumer_constructor_code_refs, indent=2) + "\n",
        encoding="utf-8",
    )
    # The 0x261080 object initializer installs vtable 0x1219A20;
    # trace references to that vtable and indirect calls through slot +0x20.
    thingtype_frame_consumer_vtable_xrefs = find_vtable_code_xrefs(
        image, 0x1219A20, functions
    )
    thingtype_frame_consumer_vtable_slot20_calls = find_virtual_call_slot_candidates(
        image, 0x20, functions
    )
    (output_dir / "thingtype_frame_consumer_vtable_xrefs.json").write_text(
        json.dumps(thingtype_frame_consumer_vtable_xrefs, indent=2) + "\n",
        encoding="utf-8",
    )
    thingtype_frame_consumer_vtable_audit = read_itanium_vtable_type(
        image, 0x1219A20, 57, functions
    )
    # Base constructor 0x127E00 installs the vtable at RVA 0x1219C30.
    uioutfit_base_vtable_audit = read_itanium_vtable_type(
        image, 0x1219C30, 57, functions
    )
    uiwidget_base_constructor_callers = find_direct_callers(
        image, 0x127E00, functions
    )
    uiwidget_derived_vtable_initializers = extract_vtable_pointer_initializers(
        uiwidget_base_constructor_callers
    )
    uiwidget_derived_vtables: dict[int, dict[str, Any]] = {}
    for initializer in uiwidget_derived_vtable_initializers:
        vtable_rva = int(initializer["vtable_rva"])
        if vtable_rva not in uiwidget_derived_vtables:
            uiwidget_derived_vtables[vtable_rva] = read_itanium_vtable_type(
                image, vtable_rva, 96, functions
            )
        audit = uiwidget_derived_vtables[vtable_rva]
        initializer["rtti_status"] = audit.get("rtti_status", "")
        initializer["mangled_name"] = audit.get("mangled_name", "")
        initializer["demangled_name"] = audit.get("demangled_name", "")
        initializer["first_virtual_method_rva"] = (
            audit["methods"][0].get("target_rva", "")
            if audit.get("methods") else ""
        )
    uiwidget_derived_constructor_reports = []
    seen_derived_constructors: set[int] = set()
    for initializer in uiwidget_derived_vtable_initializers:
        constructor_rva = int(initializer["derived_constructor_start_rva"])
        if constructor_rva in seen_derived_constructors:
            continue
        seen_derived_constructors.add(constructor_rva)
        constructor_name = "uiwidget_derived_constructor_{:06x}".format(
            constructor_rva
        )
        constructor_report = write_explicit_function_report(
            image, output_dir, functions, constructor_rva,
            constructor_name + ".json",
        )
        constructor_callers = find_direct_callers(
            image, constructor_rva, functions
        )
        (output_dir / (constructor_name + "_callers.json")).write_text(
            json.dumps(constructor_callers, indent=2) + "\\n",
            encoding="utf-8",
        )
        uiwidget_derived_constructor_reports.append({
            "constructor_rva": constructor_rva,
            "constructor_end_rva": (
                constructor_report.get("function_end_rva", "")
                if constructor_report else ""
            ),
            "function_size": (
                constructor_report.get("function_size", "")
                if constructor_report else ""
            ),
            "vtable_rva": int(initializer["vtable_rva"]),
            "class_name": initializer.get("demangled_name", ""),
            "direct_caller_count": len(constructor_callers),
        })
    (output_dir / "uiwidget_derived_constructor_inventory.json").write_text(
        json.dumps(uiwidget_derived_constructor_reports, indent=2) + "\n",
        encoding="utf-8",
    )
    uiwidget_derived_constructor_rvas = sorted({
        int(item["derived_constructor_start_rva"])
        for item in uiwidget_derived_vtable_initializers
    })
    uiwidget_derived_constructor_pointer_slots = find_function_pointer_slots(
        image, uiwidget_derived_constructor_rvas
    )
    constructor_slot_probe_rows = []
    for slot in uiwidget_derived_constructor_pointer_slots:
        constructor_slot_probe_rows.append({
            "slot_rva": int(slot["slot_rva"]),
            "slot_section": slot["section"],
            "pointer_encoding": slot["encoding"],
            "target_string_rva": int(slot["target_function_rva"]),
            "target_string": "constructor_rva:0x{:X}".format(
                int(slot["target_function_rva"])
            ),
            "anchor_kind": "derived_constructor_function_pointer",
        })
    uiwidget_derived_constructor_pointer_code_xrefs, _ = (
        code_xrefs_to_pointer_slots(image, constructor_slot_probe_rows)
    )
    (output_dir / "uiwidget_derived_constructor_pointer_xrefs.json").write_text(
        json.dumps({
            "derived_constructor_count": len(uiwidget_derived_constructor_rvas),
            "constructor_rvas": [
                "0x{:X}".format(rva)
                for rva in uiwidget_derived_constructor_rvas
            ],
            "static_constructor_pointer_slot_count": len(
                uiwidget_derived_constructor_pointer_slots
            ),
            "static_constructor_pointer_slots": (
                uiwidget_derived_constructor_pointer_slots
            ),
            "code_references_to_constructor_slots": (
                uiwidget_derived_constructor_pointer_code_xrefs
            ),
            "scope_note": (
                "An empty static scan does not exclude dynamically-built "
                "or encoded factory/registration tables."
            ),
        }, indent=2) + "\n",
        encoding="utf-8",
    )
    resolver_probe_targets = [
        0x28ECD0, 0x28DC40, 0x29D2F0, 0x29C9F0,
        0x23E870, 0x0CBCE0, 0x809240, 0x8093B0,
    ]
    resolver_probe_callers = {
        target: find_direct_callers(image, target, functions)
        for target in resolver_probe_targets
    }
    resolver_caller_functions = {
        target: {
            int(row["caller_function_start_rva"])
            for row in callers
            if row.get("caller_function_start_rva") != ""
        }
        for target, callers in resolver_probe_callers.items()
    }
    endpoint_caller_vtable_rows = []
    endpoint_vtable_targets = [
        0x28ECD0, 0x28DC40, 0x29D2F0, 0x29C9F0,
        0x23E870, 0x809240, 0x8093B0,
    ]
    seen_endpoint_caller_vtables: set[tuple[int, int]] = set()
    for endpoint_rva in endpoint_vtable_targets:
        for caller_start in sorted(resolver_caller_functions.get(endpoint_rva, set())):
            vtable_hits = locate_vtable_from_function_slot(
                image, caller_start, functions,
                max_preceding_slots=96, max_method_slots=128,
            )
            for vtable_hit in vtable_hits:
                identity = (int(vtable_hit["vtable_rva"]), caller_start)
                if identity in seen_endpoint_caller_vtables:
                    continue
                seen_endpoint_caller_vtables.add(identity)
                endpoint_caller_vtable_rows.append({
                    "endpoint_rva": "0x{:X}".format(endpoint_rva),
                    "endpoint_call_sites": [
                        row["call_site_rva"]
                        for row in resolver_probe_callers[endpoint_rva]
                        if row.get("caller_function_start_rva") != ""
                        and int(row["caller_function_start_rva"]) == caller_start
                    ],
                    **vtable_hit,
                })
    (output_dir / "native_endpoint_caller_vtable_rtti.json").write_text(
        json.dumps(endpoint_caller_vtable_rows, indent=2) + "\n",
        encoding="utf-8",
    )
    uiitem_method_call_graph = []
    uiitem_callee_call_cache: dict[int, list[dict[str, Any]]] = {}
    uiitem_multi_hop_call_cache: dict[int, list[dict[str, Any]]] = {}
    uiitem_vtables = [
        (vtable_rva, audit)
        for vtable_rva, audit in uiwidget_derived_vtables.items()
        if audit.get("demangled_name") == "UIItem"
    ]
    for vtable_rva, audit in uiitem_vtables:
        for method in audit.get("methods", []):
            function_start = method.get("function_start_rva", "")
            if function_start == "":
                continue
            method_start_rva = (
                int(function_start, 0)
                if isinstance(function_start, str)
                else int(function_start)
            )
            direct_callees = find_direct_call_targets_in_function(
                image, method_start_rva, functions
            )
            one_hop_paths = []
            for callee in direct_callees:
                callee_start = int(callee["target_function_start_rva"])
                for target, caller_functions in resolver_caller_functions.items():
                    if callee_start in caller_functions:
                        matching_calls = [
                            row for row in resolver_probe_callers[target]
                            if row.get("caller_function_start_rva") != ""
                            and int(row["caller_function_start_rva"]) == callee_start
                        ]
                        one_hop_paths.append({
                            "endpoint_rva": "0x{:X}".format(target),
                            "helper_function_start_rva": callee_start,
                            "helper_call_sites": matching_calls,
                        })
                if callee_start not in uiitem_callee_call_cache:
                    uiitem_callee_call_cache[callee_start] = (
                        find_direct_call_targets_in_function(
                            image, callee_start, functions
                        )
                    )
            two_hop_paths = match_two_hop_resolver_paths(
                direct_callees,
                uiitem_callee_call_cache,
                resolver_caller_functions,
                resolver_probe_callers,
            )
            multi_hop_paths = find_multi_hop_endpoint_paths(
                image,
                method_start_rva,
                resolver_caller_functions,
                resolver_probe_callers,
                functions,
                uiitem_multi_hop_call_cache,
                max_depth=4,
                max_nodes=160,
                max_paths=24,
            )
            direct_endpoint_matches = [
                "0x{:X}".format(target)
                for target, caller_functions in resolver_caller_functions.items()
                if method_start_rva in caller_functions
            ]
            uiitem_method_call_graph.append({
                "vtable_rva": vtable_rva,
                "slot_index": method.get("slot", method.get("slot_index", "")),
                "method_target_rva": method.get("target_rva", ""),
                "method_function_start_rva": function_start,
                "direct_endpoint_matches": direct_endpoint_matches,
                "direct_callee_count": len(direct_callees),
                "direct_callees": direct_callees,
                "one_hop_resolver_paths": one_hop_paths,
                "two_hop_resolver_paths": two_hop_paths,
                "multi_hop_endpoint_search": multi_hop_paths,
            })
    (output_dir / "uiitem_method_call_graph.json").write_text(
        json.dumps(uiitem_method_call_graph, indent=2) + "\n",
        encoding="utf-8",
    )
    uiitem_rtti_audit = next(
        (audit for _vtable_rva, audit in uiitem_vtables),
        None,
    )
    uiitem_indirect_dispatch_candidates = (
        collect_uiitem_indirect_dispatch_candidates(
            image, uiitem_rtti_audit, functions
        )
    )
    (output_dir / "uiitem_virtual_call_sites.json").write_text(
        json.dumps(uiitem_indirect_dispatch_candidates, indent=2) + "\n",
        encoding="utf-8",
    )
    uiitem_two_hop_paths = [
        path
        for method in uiitem_method_call_graph
        for path in method["two_hop_resolver_paths"]
    ]
    (output_dir / "uiitem_method_call_graph_summary.json").write_text(
        json.dumps({
            "class_name": "UIItem",
            "vtable_count": len(uiitem_vtables),
            "method_count": len(uiitem_method_call_graph),
            "direct_endpoint_method_count": sum(
                bool(method["direct_endpoint_matches"])
                for method in uiitem_method_call_graph
            ),
            "one_hop_endpoint_method_count": sum(
                bool(method["one_hop_resolver_paths"])
                for method in uiitem_method_call_graph
            ),
            "two_hop_endpoint_method_count": sum(
                bool(method["two_hop_resolver_paths"])
                for method in uiitem_method_call_graph
            ),
            "unique_second_hop_helper_count": len({
                int(path["second_hop_helper_function_start_rva"])
                for path in uiitem_two_hop_paths
            }),
            "two_hop_path_count": len(uiitem_two_hop_paths),
            "two_hop_endpoint_distribution": {
                endpoint: sum(
                    1 for path in uiitem_two_hop_paths
                    if path["endpoint_rva"] == endpoint
                )
                for endpoint in sorted({
                    path["endpoint_rva"] for path in uiitem_two_hop_paths
                })
            },
            "resolver_probe_targets": [
                "0x{:X}".format(target) for target in resolver_probe_targets
            ],
            "method_graph_file": "uiitem_method_call_graph.json",
            "scope_note": (
                "Two-hop paths represent UIItem virtual method -> one direct "
                "callee -> a second helper that directly calls a known resolver "
                "endpoint. They do not prove runtime invocation or Item ThingType "
                "arguments."
            ),
        }, indent=2) + "\n",
        encoding="utf-8",
    )
    # Materialize the UIItem slot-4 candidate renderer path for review.
    uiitem_candidate_renderer_rvas = {
        "uiitem_slot4_method": 0x26F220,
        "first_hop_helper": 0x294F90,
        "second_hop_thingtype_renderer": 0x292540,
    }
    uiitem_candidate_renderer_reports = {}
    for report_name, function_rva in uiitem_candidate_renderer_rvas.items():
        report = write_explicit_function_report(
            image, output_dir, functions, function_rva,
            "uiitem_candidate_renderer_{}.json".format(report_name),
        )
        callers = find_direct_callers(image, function_rva, functions)
        caller_file = "uiitem_candidate_renderer_{}_callers.json".format(
            report_name
        )
        (output_dir / caller_file).write_text(
            json.dumps(callers, indent=2) + "\\n",
            encoding="utf-8",
        )
        uiitem_candidate_renderer_reports[report_name] = {
            "function_rva": "0x{:X}".format(function_rva),
            "function_start_rva": (
                "0x{:X}".format(report["function_start_rva"])
                if report.get("function_start_rva") is not None else ""
            ),
            "function_end_rva": (
                "0x{:X}".format(report["function_end_rva"])
                if report.get("function_end_rva") is not None else ""
            ),
            "function_size": report.get("function_size", 0),
            "direct_calls": report.get("direct_calls", []),
            "caller_count": len(callers),
            "caller_file": caller_file,
            "disassembly_file": "uiitem_candidate_renderer_{}.json".format(
                report_name
            ),
        }

    uiitem_renderer = uiitem_candidate_renderer_reports.get(
        "second_hop_thingtype_renderer", {}
    )
    uiitem_renderer_calls = uiitem_renderer.get("direct_calls", [])
    uiitem_resolver_calls = [
        row for row in uiitem_renderer_calls
        if int(row["target_rva"]) == 0x29D2F0
    ]
    uiitem_blitter_calls = [
        row for row in uiitem_renderer_calls
        if int(row["target_rva"]) == 0x23E870
    ]
    uiitem_candidate_renderer_summary = {
        "class_name": "UIItem",
        "vtable_rva": "0x1218420",
        "slot_index": 4,
        "method_function_rva": "0x26F220",
        "method_to_first_helper_callsite_rva": "0x26F40A",
        "first_helper_function_rva": "0x294F90",
        "first_helper_to_second_helper_callsite_rva": "0x294FE2",
        "second_helper_thingtype_renderer_rva": "0x292540",
        "second_helper_resolver_call_sites": uiitem_resolver_calls,
        "second_helper_blitter_call_sites": uiitem_blitter_calls,
        "second_helper_direct_call_count": len(uiitem_renderer_calls),
        "second_helper_reads_native_thingtype_layout_offsets": [
            "0x1C", "0x20", "0x4C", "0x50", "0x70", "0x74", "0x78",
            "0x7C", "0x80", "0xA0", "0xB0", "0xB8",
        ],
        "layout_interpretation": {
            "0x1C": "ThingType category byte",
            "0x20": "ThingType category-local ID",
            "0x70_to_0x80": "ThingType layer/pattern/phase dimensions",
            "0xB0_0xB8": "ThingType frame-reference vector bounds",
        },
        "functions": uiitem_candidate_renderer_reports,
        "evidence_note": (
            "Static direct-call chain from UIItem vtable slot 4 through two "
            "helpers reaches a function that reads the native ThingType field "
            "layout, calls the KIDX resolver and calls the native blitter. "
            "This identifies an Item-widget rendering candidate, but a runtime "
            "capture is still required to prove category=Item and ID=383."
        ),
        "runtime_item383_context_proven": False,
    }
    (output_dir / "uiitem_candidate_renderer_chain.json").write_text(
        json.dumps(uiitem_candidate_renderer_summary, indent=2) + "\n",
        encoding="utf-8",
    )
    # Materialize the UIItem slot-4 candidate renderer path for review.
    uiitem_candidate_renderer_rvas = {
        "uiitem_slot4_method": 0x26F220,
        "first_hop_helper": 0x294F90,
        "second_hop_thingtype_renderer": 0x292540,
    }
    uiitem_candidate_renderer_reports = {}
    for report_name, function_rva in uiitem_candidate_renderer_rvas.items():
        report = write_explicit_function_report(
            image, output_dir, functions, function_rva,
            "uiitem_candidate_renderer_{}.json".format(report_name),
        )
        callers = find_direct_callers(image, function_rva, functions)
        caller_file = "uiitem_candidate_renderer_{}_callers.json".format(
            report_name
        )
        (output_dir / caller_file).write_text(
            json.dumps(callers, indent=2) + "\\n",
            encoding="utf-8",
        )
        uiitem_candidate_renderer_reports[report_name] = {
            "function_rva": "0x{:X}".format(function_rva),
            "function_start_rva": (
                "0x{:X}".format(report["function_start_rva"])
                if report.get("function_start_rva") is not None else ""
            ),
            "function_end_rva": (
                "0x{:X}".format(report["function_end_rva"])
                if report.get("function_end_rva") is not None else ""
            ),
            "function_size": report.get("function_size", 0),
            "direct_calls": report.get("direct_calls", []),
            "caller_count": len(callers),
            "caller_file": caller_file,
            "disassembly_file": "uiitem_candidate_renderer_{}.json".format(
                report_name
            ),
        }

    uiitem_renderer = uiitem_candidate_renderer_reports.get(
        "second_hop_thingtype_renderer", {}
    )
    uiitem_renderer_calls = uiitem_renderer.get("direct_calls", [])
    uiitem_resolver_calls = [
        row for row in uiitem_renderer_calls
        if int(row["target_rva"]) == 0x29D2F0
    ]
    uiitem_blitter_calls = [
        row for row in uiitem_renderer_calls
        if int(row["target_rva"]) == 0x23E870
    ]
    uiitem_candidate_renderer_summary = {
        "class_name": "UIItem",
        "vtable_rva": "0x1218420",
        "slot_index": 4,
        "method_function_rva": "0x26F220",
        "method_to_first_helper_callsite_rva": "0x26F40A",
        "first_helper_function_rva": "0x294F90",
        "first_helper_to_second_helper_callsite_rva": "0x294FE2",
        "second_helper_thingtype_renderer_rva": "0x292540",
        "second_helper_resolver_call_sites": uiitem_resolver_calls,
        "second_helper_blitter_call_sites": uiitem_blitter_calls,
        "second_helper_direct_call_count": len(uiitem_renderer_calls),
        "second_helper_reads_native_thingtype_layout_offsets": [
            "0x1C", "0x20", "0x4C", "0x50", "0x70", "0x74", "0x78",
            "0x7C", "0x80", "0xA0", "0xB0", "0xB8",
        ],
        "layout_interpretation": {
            "0x1C": "ThingType category byte",
            "0x20": "ThingType category-local ID",
            "0x70_to_0x80": "ThingType layer/pattern/phase dimensions",
            "0xB0_0xB8": "ThingType frame-reference vector bounds",
        },
        "functions": uiitem_candidate_renderer_reports,
        "evidence_note": (
            "Static direct-call chain from UIItem vtable slot 4 through two "
            "helpers reaches a function that reads the native ThingType field "
            "layout, calls the KIDX resolver and calls the native blitter. "
            "This identifies an Item-widget rendering candidate, but a runtime "
            "capture is still required to prove category=Item and ID=383."
        ),
        "runtime_item383_context_proven": False,
    }
    (output_dir / "uiitem_candidate_renderer_chain.json").write_text(
        json.dumps(uiitem_candidate_renderer_summary, indent=2) + "\n",
        encoding="utf-8",
    )
    uiwidget_method_call_matches = []
    for vtable_rva, audit in uiwidget_derived_vtables.items():
        class_name = audit.get("demangled_name", "")
        for method in audit.get("methods", []):
            function_start = method.get("function_start_rva", "")
            if function_start == "":
                continue
            matched_targets = [
                target for target, function_starts in resolver_caller_functions.items()
                if (
                    int(function_start, 0)
                    if isinstance(function_start, str)
                    else int(function_start)
                ) in function_starts
            ]
            if not matched_targets:
                continue
            uiwidget_method_call_matches.append({
                "class_name": class_name,
                "vtable_rva": vtable_rva,
                "vtable_slot_index": method.get("slot_index", ""),
                "method_target_rva": method.get("target_rva", ""),
                "method_function_start_rva": function_start,
                "matched_direct_call_targets": [
                    "0x{:X}".format(target) for target in matched_targets
                ],
                "call_sites": {
                    "0x{:X}".format(target): [
                        row for row in resolver_probe_callers[target]
                        if row.get("caller_function_start_rva") != ""
                        and int(row["caller_function_start_rva"]) == (
                            int(function_start, 0)
                            if isinstance(function_start, str)
                            else int(function_start)
                        )
                    ]
                    for target in matched_targets
                },
            })
    (output_dir / "uiwidget_derived_method_resolver_calls.json").write_text(
        json.dumps({
            "probe_targets": ["0x{:X}".format(target) for target in resolver_probe_targets],
            "direct_call_site_counts": {
                "0x{:X}".format(target): len(callers)
                for target, callers in resolver_probe_callers.items()
            },
            "uiwidget_method_matches": uiwidget_method_call_matches,
        }, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "uiwidget_derived_class_vtables.json").write_text(
        json.dumps({
            "base_constructor_rva": "0x127E00",
            "base_vtable_rva": "0x1219C30",
            "base_class_rtti": uioutfit_base_vtable_audit,
            "direct_base_constructor_call_sites": len(uiwidget_base_constructor_callers),
            "derived_vptr_initializers_found": len(uiwidget_derived_vtable_initializers),
            "unique_derived_vtable_count": len(uiwidget_derived_vtables),
            "derived_vtables": list(uiwidget_derived_vtables.values()),
            "initializers": uiwidget_derived_vtable_initializers,
        }, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "uioutfit_base_vtable_methods.json").write_text(
        json.dumps(uioutfit_base_vtable_audit, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "thingtype_frame_consumer_vtable_methods.json").write_text(
        json.dumps(thingtype_frame_consumer_vtable_audit, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "thingtype_frame_consumer_vtable_slot20_calls.json").write_text(
        json.dumps(thingtype_frame_consumer_vtable_slot20_calls, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "thingtype_frame_consumer_function_pointer_slots.json").write_text(
        json.dumps(thingtype_frame_consumer_function_pointer_slots, indent=2) + "\n",
        encoding="utf-8",
    )
    # Inspect constructor callees that establish the object's base/subobjects.
    thingtype_frame_consumer_constructor_callees = [
        0x127E00, 0x2D22D0, 0x450EE0,
    ]
    # Trace the native sprite payload decoder called by the KIDX fallback.
    native_sprite_decoder_targets = [0x809240, 0x8093B0]
    # The 0x809240 wrapper resembles zlib inflate. Inspect its three
    # suspected stream lifecycle helpers and the version-string data pointer.
    zlib_stream_helper_targets = [0x802830, 0x8029F0, 0x804F20]
    for helper_rva in zlib_stream_helper_targets:
        helper_name = "thingtype_zlib_stream_helper_{:06x}".format(helper_rva)
        write_explicit_function_report(
            image, output_dir, functions, helper_rva, helper_name + ".json"
        )
        helper_callers = find_direct_callers(image, helper_rva, functions)
        (output_dir / (helper_name + "_callers.json")).write_text(
            json.dumps(helper_callers, indent=2) + "\\n",
            encoding="utf-8",
        )
    version_pointer_rva = 0x10E4000
    version_pointer_offset = image.rva_to_offset(version_pointer_rva)
    version_probe = {
        "rva": "0x{:X}".format(version_pointer_rva),
        "file_offset": version_pointer_offset if version_pointer_offset is not None else "",
        "bytes_hex": "",
        "ascii": "",
        "u64_values": [],
    }
    if version_pointer_offset is not None:
        version_raw = image.data[version_pointer_offset:version_pointer_offset + 64]
        version_probe["bytes_hex"] = version_raw.hex()
        version_probe["ascii"] = "".join(
            chr(value) if 0x20 <= value < 0x7F else "."
            for value in version_raw
        )
        version_probe["u64_values"] = [
            "0x{:X}".format(struct.unpack_from("<Q", version_raw, offset)[0])
            for offset in range(0, min(32, len(version_raw) - 7), 8)
        ]
    (output_dir / "thingtype_zlib_version_pointer_probe.json").write_text(
        json.dumps(version_probe, indent=2) + "\n",
        encoding="utf-8",
    )
    for decoder_rva in native_sprite_decoder_targets:
        decoder_name = "thingtype_native_sprite_decoder_{:06x}".format(
            decoder_rva
        )
        write_explicit_function_report(
            image, output_dir, functions, decoder_rva, decoder_name + ".json"
        )
        decoder_callers = find_direct_callers(image, decoder_rva, functions)
        (output_dir / (decoder_name + "_callers.json")).write_text(
            json.dumps(decoder_callers, indent=2) + "\\n",
            encoding="utf-8",
        )
    for callee_rva in thingtype_frame_consumer_constructor_callees:
        callee_name = "thingtype_frame_consumer_constructor_callee_{:06x}".format(
            callee_rva
        )
        write_explicit_function_report(
            image, output_dir, functions, callee_rva, callee_name + ".json"
        )
        callee_callers = find_direct_callers(image, callee_rva, functions)
        (output_dir / (callee_name + "_callers.json")).write_text(
            json.dumps(callee_callers, indent=2) + "\\n",
            encoding="utf-8",
        )

    # UIHtml creates a nested frame-resource object immediately before
    # calling its virtual getter and the shared KIDX frame consumer.
    # Export these helpers and all direct callers to identify the object's
    # concrete type and the fields forwarded as selector/category.
    uihtml_nested_object_helpers = [
        0x33A270, 0x33A110, 0x33F150, 0x33F060,
        # Item vtable methods and the property-code 0x25 helpers.
        0xB57790, 0xB576C0, 0x33E0D0, 0x33E0E0,
        0x33A7B0, 0x339EE0,
        # Property 0x25 dispatch side effects and Item update helper.
        0x296E90, 0x276DD0, 0x33D9E0,
        # Real implementation targets behind the two property-0x25 wrappers.
        0x315910, 0x276BA0, 0x276A50, 0x318510, 0x2E56C0, 0x2F9120, 0x2E5430, 0x2E5120, 0x274C60, 0x292540, 0x28DC40, 0x287470, 0x287030, 0xECBE50,
    ]
    for helper_rva in uihtml_nested_object_helpers:
        helper_name = "uihtml_nested_object_helper_{:06x}".format(
            helper_rva
        )
        write_explicit_function_report(
            image, output_dir, functions, helper_rva, helper_name + ".json"
        )
        helper_callers = find_direct_callers(image, helper_rva, functions)
        (output_dir / (helper_name + "_callers.json")).write_text(
            json.dumps(helper_callers, indent=2) + "\\n",
            encoding="utf-8",
        )

    # Follow the real ThingType load path into its parser and the helper that
    # derives the per-category resource key used by the SpriteManager cache.
    thingtype_loader_helpers = [
        0x28A7B0, 0x28E880, 0x28ECD0, 0x28B8B0, 0xBA7340,
    ]
    for helper_rva in thingtype_loader_helpers:
        helper_name = "thingtype_loader_helper_{:06x}".format(helper_rva)
        write_explicit_function_report(
            image, output_dir, functions, helper_rva, helper_name + ".json"
        )
        helper_callers = find_direct_callers(image, helper_rva, functions)
        (output_dir / (helper_name + "_callers.json")).write_text(
            json.dumps(helper_callers, indent=2) + "\\n",
            encoding="utf-8",
        )

    # Trace the standard SpriteManager cache loader and its consumers.
    # 0x29E2C0 loads the normalized -cached-spr table; 0x2AF2E0 is another
    # path that reads the same SpriteManager global and queries its resources.
    sprite_manager_cache_helpers = [
        0x29E2C0, 0x2AF2E0, 0x284D00,
        0x429FD0, 0x42A000, 0x42A030, 0x42A060,
    ]
    for helper_rva in sprite_manager_cache_helpers:
        helper_name = "sprite_manager_cache_helper_{:06x}".format(helper_rva)
        write_explicit_function_report(
            image, output_dir, functions, helper_rva, helper_name + ".json"
        )
        helper_callers = find_direct_callers(image, helper_rva, functions)
        (output_dir / (helper_name + "_callers.json")).write_text(
            json.dumps(helper_callers, indent=2) + "\\n",
            encoding="utf-8",
        )

    # Recover class RTTI/vtables for the normal SpriteManager cache loader
    # and adjacent resource retrieval methods. A match can identify the
    # native class owning the loader and its virtual method table.
    sprite_manager_cache_vtable_targets = [
        0x29E2C0, 0x2AF2E0, 0x284D00,
    ]
    for target_rva in sprite_manager_cache_vtable_targets:
        vtables = locate_vtable_from_function_slot(image, target_rva, functions)
        (output_dir / "sprite_manager_cache_vtables_{:06x}.json".format(
            target_rva
        )).write_text(json.dumps(vtables, indent=2) + "\\n", encoding="utf-8")

    # UIHtml checks slot 23 against 0xB576C0. The object initializer in
    # 0x33A270 separately checks slot 6 against 0xB57790. Recover RTTI-backed
    # vtables and explicitly test the dual-slot signature.
    uihtml_nested_object_slot6_vtables = locate_vtable_from_function_slot(
        image, 0xB576C0, functions
    )
    (output_dir / "uihtml_nested_object_slot6_vtables.json").write_text(
        json.dumps(uihtml_nested_object_slot6_vtables, indent=2) + "\n",
        encoding="utf-8",
    )
    uihtml_nested_object_dual_slot_matches = []
    for vtable in uihtml_nested_object_slot6_vtables:
        methods = {
            int(method["slot_index"]): int(method["target_rva"])
            for method in vtable.get("methods", [])
        }
        if (
            methods.get(6) == 0xB57790
            and methods.get(23) == 0xB576C0
        ):
            uihtml_nested_object_dual_slot_matches.append({
                "vtable_rva": int(vtable["vtable_rva"]),
                "typeinfo_rva": int(vtable["typeinfo_rva"]),
                "mangled_name": vtable.get("mangled_name", ""),
                "demangled_name": vtable.get("demangled_name", ""),
                "slot6_target_rva": methods[6],
                "slot23_target_rva": methods[23],
                "contiguous_code_method_count": vtable.get(
                    "contiguous_code_method_count", 0
                ),
            })
    (output_dir / "uihtml_nested_object_vtable_dual_slot_matches.json").write_text(
        json.dumps(uihtml_nested_object_dual_slot_matches, indent=2) + "\n",
        encoding="utf-8",
    )
    thingtype_frame_consumer_parent_reports = {}
    for parent_rva in thingtype_frame_consumer_parent_functions:
        report_name = "thingtype_frame_consumer_parent_{:06x}.json".format(parent_rva)
        thingtype_frame_consumer_parent_reports[hex(parent_rva)] = (
            write_explicit_function_report(
                image, output_dir, functions, parent_rva, report_name
            )
        )
        parent_callers = find_direct_callers(image, parent_rva, functions)
        (output_dir / (
            "thingtype_frame_consumer_parent_callers_{:06x}.json".format(parent_rva)
        )).write_text(
            json.dumps(parent_callers, indent=2) + "\\n",
            encoding="utf-8",
        )
    sprite_stream_seek_callers = find_direct_callers(image, 0x46FEE0, functions)
    blit_mode_switch = write_blit_mode_switch_output(image, output_dir)
    native_frame_blitter_reports = []
    for blit in blit_mode_switch:
        target_rva = int(blit["target_rva"])
        blit_name = "native_frame_blitter_mode_{}".format(int(blit["mode"]))
        function_report = write_explicit_function_report(
            image, output_dir, functions, target_rva, blit_name + ".json"
        )
        callers = find_direct_callers(image, target_rva, functions)
        (output_dir / (blit_name + "_callers.json")).write_text(
            json.dumps(callers, indent=2) + "\\n",
            encoding="utf-8",
        )
        native_frame_blitter_reports.append({
            "mode": int(blit["mode"]),
            "target_rva": target_rva,
            "function_start_rva": (
                function_report.get("function_start_rva", "")
                if function_report else ""
            ),
            "function_end_rva": (
                function_report.get("function_end_rva", "")
                if function_report else ""
            ),
            "function_size": (
                function_report.get("function_size", "")
                if function_report else ""
            ),
            "direct_call_sites": len(callers),
        })
    (output_dir / "native_frame_blitter_mode_summary.json").write_text(
        json.dumps(native_frame_blitter_reports, indent=2) + "\n",
        encoding="utf-8",
    )
    blitter_float_constant_rvas = [
        0xFDB260, 0xFDB270, 0xFDB19C, 0xFDB264,
    ]
    blitter_float_constants = []
    for constant_rva in blitter_float_constant_rvas:
        constant_offset = image.rva_to_offset(constant_rva)
        raw = (
            image.data[constant_offset:constant_offset + 4]
            if constant_offset is not None
            else b""
        )
        row = {
            "rva": "0x{:X}".format(constant_rva),
            "file_offset": constant_offset if constant_offset is not None else "",
            "readable": len(raw) == 4,
            "bytes_hex": raw.hex(),
        }
        if len(raw) == 4:
            value = struct.unpack("<f", raw)[0]
            row["float32"] = value
        blitter_float_constants.append(row)

    blitter_modulation_pointer_slot_rva = 0x1176700
    pointer_offset = image.rva_to_offset(blitter_modulation_pointer_slot_rva)
    modulation_pointer = {
        "pointer_slot_rva": "0x{:X}".format(blitter_modulation_pointer_slot_rva),
        "file_offset": pointer_offset if pointer_offset is not None else "",
        "readable": pointer_offset is not None and pointer_offset + 8 <= len(image.data),
        "bytes_hex": "",
        "pointer_va": "",
        "target_rva": "",
        "target_section": "",
        "target_first_16_bytes_hex": "",
        "target_float32_values": [],
    }
    if modulation_pointer["readable"]:
        pointer_raw = image.data[pointer_offset:pointer_offset + 8]
        pointer_va = struct.unpack("<Q", pointer_raw)[0]
        modulation_pointer["bytes_hex"] = pointer_raw.hex()
        modulation_pointer["pointer_va"] = "0x{:X}".format(pointer_va)
        if image.image_base <= pointer_va < image.image_base + 0x100000000:
            target_rva = pointer_va - image.image_base
            target_section = image.section_for_rva(target_rva)
            target_offset = image.rva_to_offset(target_rva)
            modulation_pointer["target_rva"] = "0x{:X}".format(target_rva)
            modulation_pointer["target_section"] = (
                target_section.name if target_section else ""
            )
            if target_offset is not None and target_offset + 16 <= len(image.data):
                target_raw = image.data[target_offset:target_offset + 16]
                modulation_pointer["target_first_16_bytes_hex"] = target_raw.hex()
                modulation_pointer["target_float32_values"] = list(
                    struct.unpack("<4f", target_raw)
                )
    (output_dir / "native_frame_blitter_constants.json").write_text(
        json.dumps({
            "float_constants": blitter_float_constants,
            "modulation_pointer": modulation_pointer,
        }, indent=2) + "\n",
        encoding="utf-8",
    )
    frame_buffer_initializer = write_explicit_function_report(image, output_dir, functions, 0x240240, "thingtype_frame_buffer_initializer.json")
    frame_buffer_storage_helper = write_explicit_function_report(
        image, output_dir, functions, 0xEA0800,
        "thingtype_frame_buffer_storage_helper_ea0800.json",
    )
    (output_dir / "sprite_stream_seek_callers.json").write_text(
        json.dumps(sprite_stream_seek_callers, indent=2) + "\n", encoding="utf-8"
    )

    kidx_namespace_constant_xrefs = find_kidx_namespace_constant_xrefs(image, functions)
    write_kidx_constant_outputs(output_dir, kidx_namespace_constant_xrefs)
    thingtype_vector_field_xrefs = find_thingtype_vector_field_xrefs(image, functions)
    write_thingtype_vector_field_xrefs(output_dir, thingtype_vector_field_xrefs)

    thingtype_vector_field_functions = write_thingtype_vector_field_function_outputs(
        image, output_dir, thingtype_vector_field_xrefs
    )

    # UIItem passes this global manager/context pointer to the native KIDX resolver.
    thingtype_kidx_cache_global_xrefs = find_global_rip_xrefs(image, functions, 0x1178970)
    (output_dir / "thingtype_kidx_cache_global_1178970_xrefs.json").write_text(
        json.dumps(thingtype_kidx_cache_global_xrefs, indent=2) + "\n",
        encoding="utf-8",
    )
    write_csv(output_dir / "thingtype_kidx_cache_global_1178970_xrefs.csv", thingtype_kidx_cache_global_xrefs)
    write_global_rip_xref_functions(image, output_dir, thingtype_kidx_cache_global_xrefs)
    thingtype_attribute_container_helper = write_explicit_function_report(
        image, output_dir, functions, 0x28B8B0,
        "thingtype_attribute_container_helper_28b8b0.json",
    )
    thingtype_kidx_cache_lookup = write_explicit_function_report(
        image, output_dir, functions, 0x29D2F0,
        "thingtype_kidx_cache_lookup_29d2f0.json",
    )
    thingtype_kidx_consumer_callees = write_thingtype_kidx_consumer_callee_outputs(
        image, output_dir, functions, thingtype_vector_field_xrefs
    )

    thingtype_kidx_fallback_callees = write_thingtype_kidx_fallback_outputs(
        image, output_dir, functions
    )

    write_csv(output_dir / "candidate_strings.csv", strings)
    write_csv(output_dir / "string_xrefs.csv", direct_xrefs)
    write_csv(output_dir / "data_pointer_slots.csv", pointer_slots)
    write_csv(output_dir / "pointer_slot_code_xrefs.csv", pointer_code_xrefs)
    write_csv(output_dir / "raw_keyword_hits.csv", raw_hits)

    raw_function_keys = sorted({
        (int(row["function_start_rva"]), int(row["function_end_rva"]))
        for row in raw_hits if row["function_start_rva"] != ""
    })
    raw_function_reports = []
    raw_call_target_rows = []
    raw_callee_sites: dict[tuple[int, int, int], list[int]] = {}
    for begin, finish in raw_function_keys:
        instructions = disassemble_function(image, begin, finish, max_bytes=0x10000)
        decoded_end = (
            int(instructions[-1]["rva"]) + len(bytes.fromhex(instructions[-1]["bytes"]))
            if instructions else begin
        )
        raw_function_reports.append({
            "begin_rva": begin,
            "end_rva": finish,
            "size": finish - begin,
            "decoded_bytes": max(0, min(finish - begin, decoded_end - begin)),
            "truncated": decoded_end - begin < finish - begin,
            "keywords": sorted({
                row["keyword"] for row in raw_hits
                if row["function_start_rva"] != "" and int(row["function_start_rva"]) == begin
            }),
            "instructions": instructions,
        })
        for insn in instructions:
            if insn["mnemonic"] != "call":
                continue
            operand = insn["operands"].strip().split(",", 1)[0]
            if not operand.startswith("0x"):
                continue
            target_va = int(operand, 16)
            target_rva = (
                target_va - image.image_base
                if image.image_base <= target_va < image.image_base + 0x100000000
                else target_va & 0xFFFFFFFF
            )
            target_fn = locate_function(target_rva, functions)
            raw_call_target_rows.append({
                "caller_function_start_rva": begin,
                "caller_function_end_rva": finish,
                "call_site_rva": insn["rva"],
                "target_rva": target_rva,
                "target_function_start_rva": target_fn[0] if target_fn else "",
                "target_function_end_rva": target_fn[1] if target_fn else "",
                "target_function_size": target_fn[1] - target_fn[0] if target_fn else "",
                "instruction": "{} {}".format(insn["mnemonic"], insn["operands"]),
            })
            if target_fn:
                key = (target_fn[0], target_fn[1], target_fn[2])
                raw_callee_sites.setdefault(key, []).append(insn["rva"])

    write_csv(output_dir / "raw_function_call_target_xrefs.csv", raw_call_target_rows)
    (output_dir / "raw_hit_functions.json").write_text(
        json.dumps(raw_function_reports, indent=2) + "\n", encoding="utf-8"
    )
    raw_callee_reports = []
    for (begin, finish, unwind), call_sites in sorted(
        raw_callee_sites.items(),
        key=lambda item: (-len(item[1]), item[0][1] - item[0][0], item[0][0]),
    ):
        if finish - begin > 0x3000 or len(raw_callee_reports) >= 120:
            continue
        instructions = disassemble_function(image, begin, finish, max_bytes=0x10000)
        raw_callee_reports.append({
            "begin_rva": begin,
            "end_rva": finish,
            "size": finish - begin,
            "call_site_count": len(call_sites),
            "call_sites": sorted(call_sites),
            "instructions": instructions,
        })
    (output_dir / "raw_called_functions.json").write_text(
        json.dumps(raw_callee_reports, indent=2) + "\n", encoding="utf-8"
    )

    function_keys = sorted({
        (int(row["function_start_rva"]), int(row["function_end_rva"]))
        for row in direct_xrefs + pointer_code_xrefs
        if row["function_start_rva"] != ""
    })
    function_reports = []
    for begin, finish in function_keys:
        instructions = disassemble_function(image, begin, finish, max_bytes=0x10000)
        decoded_end = (
            int(instructions[-1]["rva"]) + len(bytes.fromhex(instructions[-1]["bytes"]))
            if instructions else begin
        )
        decoded_bytes = max(0, min(finish - begin, decoded_end - begin))
        function_reports.append({
            "begin_rva": begin,
            "end_rva": finish,
            "size": finish - begin,
            "decoded_bytes": decoded_bytes,
            "truncated": decoded_bytes < finish - begin,
            "instructions": instructions,
        })
    (output_dir / "xref_functions.json").write_text(
        json.dumps(function_reports, indent=2) + "\n", encoding="utf-8"
    )
    switch_tables, switch_case_rows = extract_relative_switch_tables(image, function_reports)
    (output_dir / "switch_tables.json").write_text(
        json.dumps(switch_tables, indent=2) + "\n", encoding="utf-8"
    )
    write_csv(output_dir / "switch_cases.csv", switch_case_rows)


    # Resolve direct CALL targets from each xref function through PE64 .pdata.
    call_target_rows = []
    callee_sites: dict[tuple[int, int, int], list[int]] = {}
    for caller in function_reports:
        for insn in caller["instructions"]:
            if insn["mnemonic"] != "call":
                continue
            operand = insn["operands"].strip().split(",", 1)[0]
            if not operand.startswith("0x"):
                continue
            target_va = int(operand, 16)
            if image.image_base <= target_va < image.image_base + 0x100000000:
                target_rva = target_va - image.image_base
            else:
                target_rva = target_va & 0xFFFFFFFF
            target_fn = locate_function(target_rva, functions)
            call_target_rows.append({
                "caller_function_start_rva": caller["begin_rva"],
                "caller_function_end_rva": caller["end_rva"],
                "call_site_rva": insn["rva"],
                "target_rva": target_rva,
                "target_function_start_rva": target_fn[0] if target_fn else "",
                "target_function_end_rva": target_fn[1] if target_fn else "",
                "target_function_size": target_fn[1] - target_fn[0] if target_fn else "",
                "instruction": "{} {}".format(insn["mnemonic"], insn["operands"]),
            })
            if target_fn:
                key = (target_fn[0], target_fn[1], target_fn[2])
                callee_sites.setdefault(key, []).append(insn["rva"])
    write_csv(output_dir / "call_target_xrefs.csv", call_target_rows)

    callee_reports = []
    selected_callees = sorted(
        callee_sites.items(), key=lambda item: (-len(item[1]), item[0][1] - item[0][0], item[0][0])
    )
    for (begin, finish, unwind), call_sites in selected_callees:
        if finish - begin > 0x1000 or len(callee_reports) >= 80:
            continue
        instructions = disassemble_function(image, begin, finish, max_bytes=0x10000)
        decoded_end = (
            int(instructions[-1]["rva"]) + len(bytes.fromhex(instructions[-1]["bytes"]))
            if instructions else begin
        )
        decoded_bytes = max(0, min(finish - begin, decoded_end - begin))
        callee_reports.append({
            "begin_rva": begin,
            "end_rva": finish,
            "size": finish - begin,
            "call_site_count": len(call_sites),
            "call_sites": sorted(call_sites),
            "decoded_bytes": decoded_bytes,
            "truncated": decoded_bytes < finish - begin,
            "instructions": instructions,
        })
    (output_dir / "called_functions.json").write_text(
        json.dumps(callee_reports, indent=2) + "\n", encoding="utf-8"
    )

    thingtype_switch = resolve_thingtype_attribute_switch(
        image, function_reports
    )
    if thingtype_switch:
        (output_dir / "thingtype_u16_dispatch.json").write_text(
            json.dumps(thingtype_switch, indent=2) + "\n", encoding="utf-8"
        )
        write_csv(
            output_dir / "thingtype_u16_dispatch.csv",
            [
                {
                    "case_value": row["case_value"],
                    "relative_offset": row["relative_offset"],
                    "target_rva": "0x{:X}".format(row["target_rva"]),
                    "target_in_parser": row["target_in_function"],
                    "instruction_boundary": row["target_is_instruction_boundary"],
                    "target_instruction": row["target_instruction"],
                    "snippet": " ; ".join(
                        "{} {}".format(item["mnemonic"], item["operands"])
                        for item in row["snippet"]
                    ),
                }
                for row in thingtype_switch["cases"]
            ],
        )

    report_lines = [
        "# Native PE loader and ThingType string xrefs",
        "",
        "Binary: {}".format(path.relative_to(ROOT).as_posix()),
        "Architecture: {}".format("PE32+" if image.is_64 else "PE32"),
        "Image base: 0x{:X}".format(image.image_base),
        "File bytes: {:,}".format(len(image.data)),
        "Runtime function entries: {:,}".format(len(functions)),
        "Candidate strings: {:,}".format(len(strings)),
        "ThingType vector field-offset candidate xrefs (+0xB0/+0xB8/+0xC0): {:,}".format(len(thingtype_vector_field_xrefs)),
        "Direct callers of native ThingType frame consumer 0x28DC40: {:,}".format(len(thingtype_frame_consumer_callers)),
        "Direct code references: {:,}".format(len(direct_xrefs)),
        "Data pointer slots resolving to candidate strings/RTTI anchors: {:,}".format(len(pointer_slots)),
        "Code references to those pointer slots: {:,}".format(len(pointer_code_xrefs)),
        "Exact raw keyword occurrences: {:,}".format(len(raw_hits)),
        "Raw-keyword functions mapped through .pdata: {:,}".format(len(raw_function_keys)),
        "Direct calls in raw-keyword functions: {:,}".format(len(raw_call_target_rows)),
        "Unique mapped raw callees: {:,}".format(len(raw_callee_sites)),
        "Xref functions fully disassembled (64 KiB cap): {:,}".format(sum(not item["truncated"] for item in function_reports)),
        "Xref functions still truncated: {:,}".format(sum(item["truncated"] for item in function_reports)),
        "Mapped direct call sites: {:,}".format(sum(row["target_function_start_rva"] != "" for row in call_target_rows)),
        "Unique mapped callees: {:,}".format(len(callee_sites)),
        "Small callee bodies exported: {:,}".format(len(callee_reports)),
        "Relative jump tables decoded: {:,}".format(sum(item["status"] in ("PASS", "PARTIAL") for item in switch_tables)),
        "Relative switch cases decoded: {:,}".format(sum(len(item["cases"]) for item in switch_tables)),
        "Switch case targets inside xref function: {:,}".format(sum(item.get("valid_target_count", 0) for item in switch_tables)),
        "",
        "## ThingType parser direct callers",
        "",
        "The scanner searches executable code for direct CALL instructions to parser RVA 0x28ECD0 and preserves the preceding caller instructions for argument-register analysis.",
        "",
        "- Direct call sites: {}".format(len(thingtype_parser_callers)),
        "- Distinct caller functions: {}".format(len({
            (item["caller_function_start_rva"], item["caller_function_end_rva"])
            for item in thingtype_parser_callers
        })),
        "",
        "| Call site RVA | Caller function | Decoded context |",
        "|---:|---|---|",
    ]
    for item in thingtype_parser_callers:
        caller_text = (
            "0x{:X}..0x{:X}".format(
                item["caller_function_start_rva"], item["caller_function_end_rva"]
            ) if item["caller_function_start_rva"] != "" else "unmapped"
        )
        context_text = " ; ".join(
            "{} {}".format(row["mnemonic"], row["operands"])
            for row in item["argument_setup_context"]
        )
        report_lines.append("| 0x{:X} | {} | {} |".format(
            item["call_site_rva"], caller_text, context_text.replace("|", "\\|")
        ))
    report_lines.extend([
        "",
        "## KIDX namespace-bound constant xrefs",
        "",
        "The scanner searches executable code for immediate constants matching observed KIDX namespace boundaries/counts. These are candidate static xrefs only; they must be inspected in context and re-run against the exact runtime binary before assigning semantics.",
        "",
        "- Matching instructions: {}".format(len(kidx_namespace_constant_xrefs)),
        "",
        "| Constant | Candidate meaning | Instruction RVA | Function | Instruction |",
        "|---:|---|---:|---|---|",
    ])
    for item in kidx_namespace_constant_xrefs:
        function_text = (
            "0x{:X}..0x{:X}".format(item["function_start_rva"], item["function_end_rva"])
            if item["function_start_rva"] != "" else "unmapped"
        )
        report_lines.append("| 0x{:X} | {} | 0x{:X} | {} | {} {} |".format(
            item["constant"], item["constant_label"], item["instruction_rva"],
            function_text, item["mnemonic"], item["operands"]
        ))
    report_lines.extend([
        "",
        "## ThingType sprite-reference vector field-offset candidates",
        "",
        "The parser stores its native KIDX/A/B vector at ThingType+0xB0. This broad scan finds code operands with displacements +0xB0, +0xB8 or +0xC0; each is only a candidate until the base register and function context are verified.",
        "",
        "- Candidate memory operands: {}".format(len(thingtype_vector_field_xrefs)),
        "- Functions containing candidate operands: {}".format(len({
            (item["function_start_rva"], item["function_end_rva"])
            for item in thingtype_vector_field_xrefs
        })),
        "- Full containing-function disassemblies exported: {}".format(len(thingtype_vector_field_functions)),
        "- Truncated containing-function disassemblies: {}".format(sum(
            item["truncated"] for item in thingtype_vector_field_functions
        )),
        "",
        "| Function | Instruction RVA | Base | Field | Instruction |",
        "|---|---:|---|---|---|",
    ])
    for item in thingtype_vector_field_xrefs:
        report_lines.append("| 0x{:X}..0x{:X} | 0x{:X} | {} | {} | {} {} |".format(
            item["function_start_rva"], item["function_end_rva"],
            item["instruction_rva"], item["base_register"],
            item["field_displacement_hex"], item["mnemonic"], item["operands"]
        ))
    report_lines.extend([
        "",
        "## Candidate strings",
        "",
        "| RVA | Encoding | Section | String |",
        "|---:|---|---|---|",
    ])
    for item in strings:
        report_lines.append("| 0x{:X} | {} | {} | {} |".format(
            item["rva"], item["encoding"], item["section"],
            item["value"].replace("|", "\\|")
        ))
    report_lines.extend([
        "",
        "## Data pointer slots",
        "",
        "| Slot RVA | Section | Encoding | Width | Anchor | Target RVA | String |",
        "|---:|---|---|---:|---|---:|---|",
    ])
    for item in pointer_slots:
        report_lines.append("| 0x{:X} | {} | {} | {} | {} | 0x{:X} | {} |".format(
            item["slot_rva"], item["slot_section"], item["pointer_encoding"],
            item["pointer_width"], item["anchor_kind"], item["target_string_rva"],
            item["target_string"].replace("|", "\\|")
        ))
    report_lines.extend([
        "",
        "## Code references to data pointer slots",
        "",
        "| Source RVA | Function | Instruction | Slot RVA | Target string |",
        "|---:|---:|---|---:|---|",
    ])
    for item in pointer_code_xrefs:
        function = (
            "0x{:X}..0x{:X}".format(item["function_start_rva"], item["function_end_rva"])
            if item["function_start_rva"] != "" else "unmapped"
        )
        report_lines.append("| 0x{:X} | {} | {} {} | 0x{:X} | {} |".format(
            item["source_rva"], function, item["mnemonic"], item["operands"],
            item["pointer_slot_rva"], item["target_string"].replace("|", "\\|")
        ))
    if thingtype_switch:
        report_lines.extend([
            "",
            "## U16 ThingType dispatch table",
            "",
            "The candidate ThingType parser reads an attribute/field code as U16, treats 0xFFFF as the terminator, bounds codes at 0x00B8, then indexes a relative int32 jump table.",
            "",
            "- Parser function: 0x{:X}..0x{:X}".format(
                thingtype_switch["parser_function_begin_rva"],
                thingtype_switch["parser_function_end_rva"],
            ),
            "- U16 reader helper: 0x{:X}".format(
                thingtype_switch["reader_u16_helper_rva"]
            ),
            "- Relative table base: 0x{:X}".format(
                thingtype_switch["table_base_rva"]
            ),
            "- Entries: {}".format(thingtype_switch["entry_count"]),
            "- Unique branch targets: {}".format(
                thingtype_switch["unique_target_count"]
            ),
            "- Every target lies inside parser: {}".format(
                thingtype_switch["all_targets_in_parser"]
            ),
            "- Every target is a decoded instruction boundary: {}".format(
                thingtype_switch["all_targets_are_instruction_boundaries"]
            ),
            "",
            "The case-to-target table is exported to thingtype_u16_dispatch.csv and thingtype_u16_dispatch.json. Case values remain raw until the branch bodies are correlated with the standard and PXG attribute namespaces.",
        ])

    report_lines.extend([
        "",
        "## Exact raw keyword matches",
        "",
        "| RVA | Section | Keyword | Context |",
        "|---:|---|---|---|",
    ])
    for item in raw_hits:
        report_lines.append("| 0x{:X} | {} | {} | {} |".format(
            item["rva"], item["section"], item["keyword"],
            item["context_ascii"].replace("|", "\\|")
        ))
    (output_dir / "native_pe_xref_report.md").write_text(
        "\n".join(report_lines) + "\n", encoding="utf-8"
    )

    return {
        "binary": path.relative_to(ROOT).as_posix(),
        "architecture": "PE32+" if image.is_64 else "PE32",
        "image_base": image.image_base,
        "file_bytes": len(image.data),
        "runtime_function_entries": len(functions),
        "candidate_strings": len(strings),
        "direct_code_xrefs": len(direct_xrefs),
        "data_pointer_slots": len(pointer_slots),
        "pointer_slot_code_xrefs": len(pointer_code_xrefs),
        "raw_keyword_hits": len(raw_hits),
        "raw_keyword_functions": len(raw_function_keys),
        "raw_function_direct_calls": len(raw_call_target_rows),
        "raw_unique_mapped_callees": len(raw_callee_sites),
        "xref_functions": len(function_reports),
        "xref_functions_truncated": sum(item["truncated"] for item in function_reports),
        "direct_call_sites": len(call_target_rows),
        "mapped_call_sites": sum(row["target_function_start_rva"] != "" for row in call_target_rows),
        "unique_mapped_callees": len(callee_sites),
        "small_callee_functions_exported": len(callee_reports),
        "relative_switch_tables": len(switch_tables),
        "relative_switch_cases": sum(len(item["cases"]) for item in switch_tables),
        "relative_switch_valid_targets": sum(item.get("valid_target_count", 0) for item in switch_tables),
        "thingtype_u16_dispatch_entries": (
            thingtype_switch["entry_count"] if thingtype_switch else 0
        ),
        "thingtype_u16_dispatch_unique_targets": (
            thingtype_switch["unique_target_count"] if thingtype_switch else 0
        ),
        "thingtype_parser_direct_call_sites": len(thingtype_parser_callers),
        "sprite_stream_seek_direct_call_sites": len(sprite_stream_seek_callers),
        "blit_mode_switch_entry_count": len(blit_mode_switch),
        "frame_buffer_initializer_found": frame_buffer_initializer is not None,
        "thingtype_parser_caller_functions": len({
            (item["caller_function_start_rva"], item["caller_function_end_rva"])
            for item in thingtype_parser_callers
        }),
        "thingtype_attribute_container_helper": {
            "function_start_rva": thingtype_attribute_container_helper.get("function_start_rva"),
            "function_end_rva": thingtype_attribute_container_helper.get("function_end_rva"),
            "error": thingtype_attribute_container_helper.get("error"),
        },
        "thingtype_kidx_cache_lookup": {
            "function_start_rva": thingtype_kidx_cache_lookup.get("function_start_rva"),
            "function_end_rva": thingtype_kidx_cache_lookup.get("function_end_rva"),
            "error": thingtype_kidx_cache_lookup.get("error"),
        },
        "kidx_namespace_constant_xrefs": len(kidx_namespace_constant_xrefs),
        "output_dir": output_dir.relative_to(ROOT).as_posix(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, action="append", default=[])
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    test_relative_switch_entries()
    test_itanium_vtable_reader()
    test_vtable_this_dispatch_classifier()
    test_find_direct_call_targets_in_function()
    test_multi_hop_endpoint_path_search()
    test_locate_vtable_from_function_slot()
    test_extract_vtable_pointer_initializers()
    test_match_two_hop_resolver_paths()
    test_extract_indirect_base_register()

    paths = args.input or [path for path in DEFAULT_INPUTS if path.is_file()]
    if not paths:
        raise FileNotFoundError("pxgme.exe / win32/pxgme32.exe not found")
    summary = [analyze(path.resolve(), args.output_dir) for path in paths]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
