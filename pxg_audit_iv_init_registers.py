#!/usr/bin/env python3
"""Cross-check PXG IV initializer registers against known native SPR parents.

Run from repository root:
    py pxg_audit_iv_init_registers.py

This audits the existing IV_INIT_ENTRY log and independently recorded capture
and SPR dimensions. Exact native ID -> parent pairs are limited to four
previously byte-exact matched captures from SPR shard 13.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG = ROOT / "Saidas/pxg_sprite_transform_capture.txt"
CAPTURE_REPORT = ROOT / "Saidas/pxg_sprite_correlate/decompression_report.json"
SPR_REPORT = ROOT / "Saidas/pxg_sprite_decrypted/things13_report.csv"
OUTPUT = ROOT / "Saidas/pxg_iv_init_register_correlation_20261222.csv"
REPORT = ROOT / "Saidas/pxg_iv_init_register_correlation_20261222.md"
EXACT_SHARD13_ORDINALS = {
    145360: 2097,
    145361: 2098,
    145362: 2099,
    145363: 2100,
}


def payload_blocks(text: str):
    pattern = re.compile(
        r"message:\s*\{'type':\s*'send',\s*'payload':\s*\{([\s\S]*?)\}\}\s*data:\s*None"
    )
    for match in pattern.finditer(text):
        block = match.group(1)
        if "'event': 'IV_INIT_ENTRY'" in block:
            yield block


def string_field(block: str, name: str) -> str:
    match = re.search(r"'{}':\s*'([^']*)'".format(re.escape(name)), block)
    if not match:
        raise ValueError("Missing {} in IV_INIT_ENTRY".format(name))
    return match.group(1)


def int_field(block: str, name: str) -> int:
    return int(string_field(block, name), 16)


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()

    text = LOG.read_text(encoding="utf-8-sig", errors="replace")
    captures = json.loads(CAPTURE_REPORT.read_text(encoding="utf-8"))
    capture_by_id = {int(row["sprite_id"]): row for row in captures["results"]}

    with SPR_REPORT.open("r", newline="", encoding="utf-8-sig") as handle:
        spr_by_ordinal = {
            int(row["ordinal"]): row for row in csv.DictReader(handle)
        }

    rows = []
    for event_index, block in enumerate(payload_blocks(text), 1):
        id_match = re.search(r"'id':\s*(\d+)", block)
        if not id_match:
            raise ValueError("Missing sprite ID in IV_INIT_ENTRY")
        sprite_id = int(id_match.group(1))
        if sprite_id not in EXACT_SHARD13_ORDINALS:
            continue

        r8 = int_field(block, "r8")
        rsi = int_field(block, "rsi")
        r15 = int_field(block, "r15")
        r10 = int_field(block, "r10")
        iv_bytes = string_field(block, "ivBytes").lower()

        capture = capture_by_id.get(sprite_id)
        ordinal = EXACT_SHARD13_ORDINALS[sprite_id]
        spr = spr_by_ordinal[ordinal]
        expected_r10 = (r8 ^ 0xBABACA11) & 0xFFFFFFFF
        expected_iv = bytes.fromhex("efbeadde") + expected_r10.to_bytes(4, "little")
        expected_rgba = int(spr["width"]) * int(spr["height"]) * 4

        rows.append({
            "event_index": event_index,
            "sprite_id": sprite_id,
            "parser_r8_length": r8,
            "capture_compressed_size": capture["compressed_size"] if capture else "",
            "r8_matches_capture": "yes" if capture and r8 == int(capture["compressed_size"]) else "no",
            "r10_hex": "0x{:08x}".format(r10),
            "expected_r10_hex": "0x{:08x}".format(expected_r10),
            "r10_matches_r8_xor_babaca11": "yes" if r10 == expected_r10 else "no",
            "rsi_height": rsi,
            "r15_width": r15,
            "spr_shard": 13,
            "spr_ordinal": ordinal,
            "spr_width": int(spr["width"]),
            "spr_height": int(spr["height"]),
            "rsi_matches_spr_height": "yes" if rsi == int(spr["height"]) else "no",
            "r15_matches_spr_width": "yes" if r15 == int(spr["width"]) else "no",
            "native_decompressed_rgba_bytes": capture["decompressed_size"] if capture else "",
            "expected_rgba_bytes": expected_rgba,
            "rgba_size_matches_spr_dimensions": (
                "yes" if capture and expected_rgba == int(capture["decompressed_size"]) else "no"
            ),
            "iv_bytes_hex": iv_bytes,
            "expected_iv_hex": expected_iv.hex(),
            "iv_matches_deadbeef_plus_r10": "yes" if iv_bytes == expected_iv.hex() else "no",
        })

    if len(rows) != 5:
        raise ValueError("Expected five captured IV init events, found {}".format(len(rows)))

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    checks = [
        "r8_matches_capture",
        "r10_matches_r8_xor_babaca11",
        "rsi_matches_spr_height",
        "r15_matches_spr_width",
        "rgba_size_matches_spr_dimensions",
        "iv_matches_deadbeef_plus_r10",
    ]
    report_lines = [
        "# IV initializer register correlation",
        "",
        "IV_INIT_ENTRY events: {}".format(len(rows)),
        "Unique native sprite IDs: {}".format(len({row["sprite_id"] for row in rows})),
    ]
    for check in checks:
        passed = sum(row[check] == "yes" for row in rows)
        report_lines.append("{}: {}/{}".format(check, passed, len(rows)))
    report_lines.extend([
        "",
        "Observed mapping:",
        "- R8 = compressed length",
        "- R15 = outer SPR width",
        "- RSI = outer SPR height",
        "- R10 = R8 XOR 0xBABACA11",
        "- IV bytes = little-endian 0xDEADBEEF followed by little-endian R10",
        "",
        "These five events cover four previously byte-exact matched native-to-SPR parent pairs on shard 13. They validate the IV initializer arguments but do not explain the complete partial-prefix transform.",
        "",
        "CSV: {}".format(OUTPUT.relative_to(ROOT).as_posix()),
    ])
    REPORT.write_text(chr(10).join(report_lines) + chr(10), encoding="utf-8")

    print("IV init events: {}".format(len(rows)))
    for check in checks:
        passed = sum(row[check] == "yes" for row in rows)
        print("{}: {}/{}".format(check, passed, len(rows)))
    print("CSV: {}".format(OUTPUT))
    print("Report: {}".format(REPORT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
