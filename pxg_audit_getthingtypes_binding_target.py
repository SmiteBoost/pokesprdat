#!/usr/bin/env python3
"""Audit the native g_things:getThingTypes getter implementation.

The historical filename is retained for workflow compatibility. RVA 0x285070
is executable code (the getter), not a static bound-method data object.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT / "pxgme.exe"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_getthingtypes_binding_target_20261223"

REGISTRATION_FUNCTION_RVA = 0x285FD0
GETTER_NAME_PART_A_RVA = 0x28658D
GETTER_NAME_PART_B_RVA = 0x2865A4
OWNER_NAME_RVA = 0x2865B3
GETTER_LEA_RVA = 0x2865C2
WRAPPER_CALL_RVA = 0x2865F8
GETTER_RVA = 0x285070
GETTER_RETURN_RVA = 0x285098
WRAPPER_RVA = 0xBED310
IMAGE_BASE_EXPECTED = 0x140000000
EXECUTE_CHARACTERISTIC = 0x20000000

GETTER_NAME_PART_A = 0x676E696854746567
GETTER_NAME_PART_B = 0x7365707954676E69
OWNER_NAME_VALUE = 0x73676E6968745F67


def category_vector_offset(category: int) -> int | None:
    """Return the ThingTypeManager member offset for a valid category."""
    if isinstance(category, bool) or not isinstance(category, int):
        return None
    if category < 0 or category > 3:
        return None
    return 0x60 + category * 0x18


def test_category_vector_offsets() -> None:
    expected = [0x60, 0x78, 0x90, 0xA8]
    actual = [category_vector_offset(category) for category in range(4)]
    if actual != expected:
        raise ValueError("category vector offset formula mismatch")
    for invalid in (-1, 4, 255, True, "1"):
        if category_vector_offset(invalid) is not None:
            raise ValueError("invalid category accepted: {!r}".format(invalid))


def parse_rip_relative_target(instruction: dict[str, Any]) -> int:
    if instruction.get("mnemonic") != "lea":
        raise ValueError("getter locator is not a LEA")
    match = re.search(
        r"\[rip\s*([+-])\s*(0x[0-9a-fA-F]+)\]",
        instruction.get("operands", ""),
    )
    if not match:
        raise ValueError("could not parse RIP-relative LEA operand")
    displacement = int(match.group(2), 16)
    if match.group(1) == "-":
        displacement = -displacement
    size = len(bytes.fromhex(instruction["bytes"]))
    return int(instruction["rva"]) + size + displacement


def require_instruction(
    instructions: dict[int, dict[str, Any]],
    rva: int,
    mnemonic: str,
    operand_fragment: str | None = None,
) -> dict[str, Any]:
    row = instructions.get(rva)
    if row is None:
        raise ValueError("instruction missing at RVA 0x{:X}".format(rva))
    if row.get("mnemonic", "").lower() != mnemonic:
        raise ValueError(
            "expected {} at RVA 0x{:X}, got {}".format(
                mnemonic, rva, row.get("mnemonic")
            )
        )
    if operand_fragment is not None:
        actual = "".join(row.get("operands", "").lower().split())
        expected = "".join(operand_fragment.lower().split())
        if expected not in actual:
            raise ValueError(
                "operand mismatch at RVA 0x{:X}: expected {!r}, got {!r}".format(
                    rva, operand_fragment, row.get("operands", "")
                )
            )
    return row


def section_description(image: Any, rva: int) -> dict[str, Any] | None:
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


def audit(path: Path, output_dir: Path) -> dict[str, Any]:
    import pxg_scan_native_pe_loader_xrefs as native

    image = native.PEImage.load(path)
    if not image.is_64:
        raise ValueError("getThingTypes audit requires the pinned PE64 executable")
    if image.image_base != IMAGE_BASE_EXPECTED:
        raise ValueError("unexpected image base 0x{:X}".format(image.image_base))

    functions = native.runtime_functions(image)
    registration_fn = native.locate_function(GETTER_LEA_RVA, functions)
    if registration_fn is None or registration_fn[0] != REGISTRATION_FUNCTION_RVA:
        raise ValueError("getThingTypes registration function mismatch")

    registration_instructions = native.disassemble_function(
        image, registration_fn[0], registration_fn[1], max_bytes=0x4000
    )
    registration_by_rva = {
        int(row["rva"]): row for row in registration_instructions
    }
    registration_checks = {
        GETTER_NAME_PART_A_RVA: ("movabs", "0x{:x}".format(GETTER_NAME_PART_A)),
        GETTER_NAME_PART_B_RVA: ("movabs", "0x{:x}".format(GETTER_NAME_PART_B)),
        OWNER_NAME_RVA: ("movabs", "0x{:x}".format(OWNER_NAME_VALUE)),
        GETTER_LEA_RVA: ("lea", None),
        WRAPPER_CALL_RVA: (
            "call",
            "0x{:x}".format(image.image_base + WRAPPER_RVA),
        ),
    }
    for rva, (mnemonic, operand) in registration_checks.items():
        require_instruction(registration_by_rva, rva, mnemonic, operand)

    resolved_getter_rva = parse_rip_relative_target(
        registration_by_rva[GETTER_LEA_RVA]
    )
    if resolved_getter_rva != GETTER_RVA:
        raise ValueError(
            "getter target mismatch: expected 0x{:X}, got 0x{:X}".format(
                GETTER_RVA, resolved_getter_rva
            )
        )

    getter_section = image.section_for_rva(resolved_getter_rva)
    if getter_section is None:
        raise ValueError("getter RVA has no PE section")
    if not (getter_section.characteristics & EXECUTE_CHARACTERISTIC):
        raise ValueError("getter RVA is not in an executable PE section")

    getter_fn = native.locate_function(resolved_getter_rva, functions)
    if getter_fn is None or getter_fn[0] != GETTER_RVA:
        raise ValueError("could not resolve getter runtime function")

    getter_instructions = native.disassemble_function(
        image, getter_fn[0], getter_fn[1], max_bytes=0x180
    )
    getter_by_rva = {int(row["rva"]): row for row in getter_instructions}

    getter_checks = {
        0x28507A: ("movzx", "edi,dl"),
        0x28507D: ("cmp", "dl,3"),
        0x285080: ("ja", "0x1402850a0"),
        0x285082: ("movzx", "edx,dl"),
        0x285085: ("lea", "rax,[rdx+rdx*2]"),
        0x285089: ("lea", "rax,[rcx+rax*8+0x60]"),
        GETTER_RETURN_RVA: ("ret", None),
    }
    for rva, (mnemonic, operand) in getter_checks.items():
        require_instruction(getter_by_rva, rva, mnemonic, operand)

    offsets = {
        "Item": category_vector_offset(0),
        "Creature": category_vector_offset(1),
        "Effect": category_vector_offset(2),
        "Missile": category_vector_offset(3),
    }
    result = {
        "status": "PASS",
        "binary": path.name,
        "binary_size": len(image.data),
        "binary_sha1": hashlib.sha1(image.data).hexdigest(),
        "image_base": "0x{:X}".format(image.image_base),
        "registration": {
            "function_begin_rva": "0x{:X}".format(registration_fn[0]),
            "function_end_rva": "0x{:X}".format(registration_fn[1]),
            "getter_name_part_a_rva": "0x{:X}".format(GETTER_NAME_PART_A_RVA),
            "getter_name_part_b_rva": "0x{:X}".format(GETTER_NAME_PART_B_RVA),
            "owner_name_rva": "0x{:X}".format(OWNER_NAME_RVA),
            "getter_lea_rva": "0x{:X}".format(GETTER_LEA_RVA),
            "resolved_getter_rva": "0x{:X}".format(resolved_getter_rva),
            "wrapper_call_rva": "0x{:X}".format(WRAPPER_CALL_RVA),
            "wrapper_target_rva": "0x{:X}".format(WRAPPER_RVA),
        },
        "getter": {
            "function_begin_rva": "0x{:X}".format(getter_fn[0]),
            "function_end_rva": "0x{:X}".format(getter_fn[1]),
            "section": section_description(image, resolved_getter_rva),
            "calling_convention": "Windows x64 member-function ABI",
            "this_register": "RCX",
            "category_argument": "DL",
            "return_register": "RAX",
            "return_semantics": "address of const vector<shared_ptr<ThingType>>&",
            "formula": "this + 0x60 + category * 0x18",
            "valid_category_max": 3,
            "invalid_category_branch_rva": "0x2850A0",
            "return_instruction_rva": "0x{:X}".format(GETTER_RETURN_RVA),
        },
        "category_vector_offsets": [
            {"category": name, "enum": index, "this_offset": "0x{:X}".format(offset)}
            for index, (name, offset) in enumerate(offsets.items())
        ],
        "validated_instructions": {
            "0x{:X}".format(rva): {
                "mnemonic": row["mnemonic"],
                "operands": row.get("operands", ""),
                "bytes": row.get("bytes", ""),
            }
            for rva, row in getter_by_rva.items()
            if rva in getter_checks
        },
        "limits": [
            "No runtime vector elements or ThingType IDs were captured.",
            "The 0x18 member stride does not prove the STL vector field layout.",
            "No KDAT object/group to ThingType ID crosswalk is established.",
            "This result does not produce a complete SPR or DAT pair.",
        ],
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "getthingtypes_getter.json"
    md_path = output_dir / "getthingtypes_getter.md"
    json_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# getThingTypes native getter implementation",
        "",
        "- Binary: {} ({} bytes)".format(path.name, len(image.data)),
        "- Raw binary SHA-1: {}".format(result["binary_sha1"]),
        "- Registration function: 0x{:X}..0x{:X}".format(
            registration_fn[0], registration_fn[1]
        ),
        "- Getter implementation: RVA 0x{:X}..0x{:X}".format(
            getter_fn[0], getter_fn[1]
        ),
        "- Getter section: {}".format(getter_section.name),
        "- Category formula: this + 0x60 + category * 0x18",
        "",
        "| Category | Enum | Vector member offset |",
        "|---|---:|---:|",
    ]
    for item in result["category_vector_offsets"]:
        lines.append(
            "| {} | {} | {} |".format(
                item["category"], item["enum"], item["this_offset"]
            )
        )
    lines.extend([
        "",
        "## Validated instructions",
        "",
        "| RVA | Instruction |",
        "|---:|---|",
    ])
    for rva in sorted(getter_checks):
        row = getter_by_rva[rva]
        lines.append(
            "| 0x{:X} | {} {} |".format(
                rva, row["mnemonic"], row.get("operands", "")
            )
        )
    lines.extend([
        "",
        "## Interpretation limits",
        "",
    ])
    lines.extend("- " + item for item in result["limits"])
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
            test_category_vector_offsets()
            print(json.dumps({
                "status": "PASS",
                "self_test": "ThingCategory vector offsets",
                "offsets": ["0x60", "0x78", "0x90", "0xA8"],
            }, indent=2))
            return 0
        result = audit(args.input.resolve(), args.output_dir.resolve())
    except (OSError, ValueError, KeyError, IndexError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
