#!/usr/bin/env python3
"""Inspect the static bound-method object used by g_things:getThingTypes.

The target is pinned to the PXG PE build documented in the native
getThingTypes registration audit. This audit only reads the executable.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT / "pxgme.exe"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_getthingtypes_binding_target_20261223"

REGISTRATION_FUNCTION_RVA = 0x285FD0
GETTER_NAME_PART_A_RVA = 0x28658D
GETTER_NAME_PART_B_RVA = 0x2865A4
OWNER_NAME_RVA = 0x2865B3
BOUND_OBJECT_LEA_RVA = 0x2865C2
WRAPPER_CALL_RVA = 0x2865F8
BOUND_OBJECT_RVA = 0x285070
WRAPPER_RVA = 0xBED310
IMAGE_BASE_EXPECTED = 0x140000000

GETTER_NAME_PART_A = 0x676E696854746567
GETTER_NAME_PART_B = 0x7365707954676E69
OWNER_NAME_VALUE = 0x73676E6968745F67


def decode_pointer_candidate(value: int, image_base: int) -> dict[str, Any]:
    """Classify a qword as a possible image VA or RVA without dereferencing it."""
    if image_base <= value < image_base + 0x100000000:
        return {
            "value": "0x{:016X}".format(value),
            "kind": "image_va",
            "rva": "0x{:X}".format(value - image_base),
        }
    if 0 < value < 0x100000000:
        return {
            "value": "0x{:016X}".format(value),
            "kind": "possible_rva_or_scalar",
            "rva": "0x{:X}".format(value),
        }
    return {
        "value": "0x{:016X}".format(value),
        "kind": "not_a_direct_image_pointer",
        "rva": None,
    }


def test_pointer_candidate_decoder() -> None:
    image_base = 0x140000000
    absolute = decode_pointer_candidate(image_base + 0x1234, image_base)
    relative = decode_pointer_candidate(0x1234, image_base)
    scalar = decode_pointer_candidate(0x1400000000, image_base)
    if absolute["kind"] != "image_va" or absolute["rva"] != "0x1234":
        raise ValueError("absolute-VA pointer classification failed")
    if relative["kind"] != "possible_rva_or_scalar":
        raise ValueError("RVA candidate classification failed")
    if scalar["kind"] != "not_a_direct_image_pointer":
        raise ValueError("non-pointer classification failed")


def parse_rip_relative_target(instruction: dict[str, Any]) -> int:
    if instruction.get("mnemonic") != "lea":
        raise ValueError("bound-object locator is not a LEA")
    match = re.search(r"\[rip\s*([+-])\s*(0x[0-9a-fA-F]+)\]", instruction.get("operands", ""))
    if not match:
        raise ValueError("could not parse RIP-relative LEA operand")
    displacement = int(match.group(2), 16)
    if match.group(1) == "-":
        displacement = -displacement
    size = len(bytes.fromhex(instruction["bytes"]))
    return int(instruction["rva"]) + size + displacement


def describe_section(image: native.PEImage, rva: int) -> dict[str, Any] | None:
    section = image.section_for_rva(rva)
    if section is None:
        return None
    return {
        "name": section.name,
        "virtual_address": "0x{:X}".format(section.virtual_address),
        "virtual_size": section.virtual_size,
        "raw_offset": "0x{:X}".format(section.raw_offset),
        "raw_size": section.raw_size,
        "characteristics": "0x{:08X}".format(section.characteristics),
    }


def disassemble_target(
    image: native.PEImage,
    target_rva: int,
    functions: list[tuple[int, int, int]],
) -> dict[str, Any] | None:
    import pxg_scan_native_pe_loader_xrefs as native
    function = native.locate_function(target_rva, functions)
    if function is None:
        return None
    begin, end, unwind = function
    instructions = native.disassemble_function(image, begin, min(end, begin + 0x180), max_bytes=0x180)
    return {
        "begin_rva": "0x{:X}".format(begin),
        "end_rva": "0x{:X}".format(end),
        "unwind_rva": "0x{:X}".format(unwind),
        "instructions": instructions,
    }


def audit(path: Path, output_dir: Path) -> dict[str, Any]:
    import pxg_scan_native_pe_loader_xrefs as native
    image = native.PEImage.load(path)
    if not image.is_64:
        raise ValueError("getThingTypes target audit requires the pinned PE64 executable")
    if image.image_base != IMAGE_BASE_EXPECTED:
        raise ValueError("unexpected image base 0x{:X}".format(image.image_base))

    functions = native.runtime_functions(image)
    registration_fn = native.locate_function(BOUND_OBJECT_LEA_RVA, functions)
    if registration_fn is None or registration_fn[0] != REGISTRATION_FUNCTION_RVA:
        raise ValueError(
            "registration function mismatch: expected 0x{:X}, got {}".format(
                REGISTRATION_FUNCTION_RVA,
                None if registration_fn is None else "0x{:X}".format(registration_fn[0]),
            )
        )

    instructions = native.disassemble_function(
        image, registration_fn[0], registration_fn[1], max_bytes=0x4000
    )
    by_rva = {int(row["rva"]): row for row in instructions}
    required = {
        GETTER_NAME_PART_A_RVA: ("movabs", "0x{:x}".format(GETTER_NAME_PART_A)),
        GETTER_NAME_PART_B_RVA: ("movabs", "0x{:x}".format(GETTER_NAME_PART_B)),
        OWNER_NAME_RVA: ("movabs", "0x{:x}".format(OWNER_NAME_VALUE)),
        BOUND_OBJECT_LEA_RVA: ("lea", None),
        WRAPPER_CALL_RVA: ("call", "0x{:x}".format(image.image_base + WRAPPER_RVA)),
    }
    for rva, (mnemonic, operand_fragment) in required.items():
        row = by_rva.get(rva)
        if row is None or row["mnemonic"] != mnemonic:
            raise ValueError("expected {} instruction missing at RVA 0x{:X}".format(mnemonic, rva))
        if operand_fragment and operand_fragment not in row["operands"].lower():
            raise ValueError("instruction operand mismatch at RVA 0x{:X}".format(rva))

    resolved_object_rva = parse_rip_relative_target(by_rva[BOUND_OBJECT_LEA_RVA])
    if resolved_object_rva != BOUND_OBJECT_RVA:
        raise ValueError(
            "bound-method object moved: expected 0x{:X}, got 0x{:X}".format(
                BOUND_OBJECT_RVA, resolved_object_rva
            )
        )

    object_offset = image.rva_to_offset(resolved_object_rva)
    if object_offset is None:
        raise ValueError("bound-method object RVA is not backed by file bytes")
    object_bytes = image.data[object_offset:object_offset + 64]
    if len(object_bytes) < 16:
        raise ValueError("bound-method object region is truncated")

    qwords = []
    for offset in range(0, len(object_bytes) - 7, 8):
        value = struct.unpack_from("<Q", object_bytes, offset)[0]
        candidate = decode_pointer_candidate(value, image.image_base)
        candidate["offset"] = "0x{:X}".format(offset)
        target_rva = None
        if candidate["kind"] == "image_va":
            target_rva = value - image.image_base
        elif candidate["kind"] == "possible_rva_or_scalar":
            target_rva = value
        if target_rva is not None:
            target_fn = disassemble_target(image, target_rva, functions)
            if target_fn is not None:
                candidate["resolved_function"] = target_fn
            candidate["target_section"] = describe_section(image, target_rva)
        qwords.append(candidate)

    containing_fn = disassemble_target(image, resolved_object_rva, functions)
    result = {
        "status": "PASS",
        "binary": path.name,
        "binary_size": len(image.data),
        "binary_sha1": hashlib.sha1(image.data).hexdigest(),
        "image_base": "0x{:X}".format(image.image_base),
        "registration_function": {
            "begin_rva": "0x{:X}".format(registration_fn[0]),
            "end_rva": "0x{:X}".format(registration_fn[1]),
        },
        "getter_registration": {
            "method_name": "getThingTypes",
            "owner": "g_things",
            "bound_object_lea_rva": "0x{:X}".format(BOUND_OBJECT_LEA_RVA),
            "bound_object_rva": "0x{:X}".format(resolved_object_rva),
            "wrapper_call_rva": "0x{:X}".format(WRAPPER_CALL_RVA),
            "wrapper_target_rva": "0x{:X}".format(WRAPPER_RVA),
        },
        "bound_object": {
            "file_offset": "0x{:X}".format(object_offset),
            "section": describe_section(image, resolved_object_rva),
            "bytes_hex_64": object_bytes.hex(),
            "qwords": qwords,
            "object_address_is_inside_runtime_function": containing_fn is not None,
            "containing_runtime_function": containing_fn,
        },
        "interpretation_limit": (
            "A qword that resembles a VA/RVA is only a candidate until its storage "
            "representation is established. No pointer-to-member adjustment or "
            "getter body is inferred solely from raw bytes."
        ),
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "getthingtypes_bound_object.json"
    md_path = output_dir / "getthingtypes_bound_object.md"
    json_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# getThingTypes bound-method object audit",
        "",
        "- Binary: {} ({} bytes)".format(path.name, len(image.data)),
        "- SHA-1: {}".format(result["binary_sha1"]),
        "- Registration: 0x{:X}..0x{:X}".format(registration_fn[0], registration_fn[1]),
        "- Getter object: RVA 0x{:X}".format(resolved_object_rva),
        "- Wrapper: RVA 0x{:X}".format(WRAPPER_RVA),
        "",
        "## Raw 64-byte object region",
        "",
        object_bytes.hex(),
        "",
        "## Qword candidates",
        "",
        "| Object offset | Raw qword | Classification | Target section | Resolved function |",
        "|---:|---:|---|---|---|",
    ]
    for item in qwords:
        resolved = item.get("resolved_function")
        target_section = item.get("target_section") or {}
        lines.append("| {} | {} | {} | {} | {} |".format(
            item["offset"],
            item["value"],
            item["kind"],
            target_section.get("name", ""),
            (
                "{}..{}".format(resolved["begin_rva"], resolved["end_rva"])
                if resolved else ""
            ),
        ))
    lines.extend([
        "",
        "## Interpretation limit",
        "",
        result["interpretation_limit"],
    ])
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result["json"] = str(json_path)
    result["markdown"] = str(md_path)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            test_pointer_candidate_decoder()
            print(json.dumps({"status": "PASS", "self_test": "pointer candidate decoder"}, indent=2))
            return 0
        result = audit(args.input.resolve(), args.output_dir.resolve())
    except (OSError, ValueError, struct.error, KeyError, IndexError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
