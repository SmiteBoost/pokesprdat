#!/usr/bin/env python3
"""Audit the first 64 bytes of 200 captured PXG sprite transforms.

Run from repository root:
    py pxg_audit_salsa8_first64_200.py

Only bytes inside the logical compressed buffer length are checked. The
captured 64-byte preview can extend past the end of short buffers.
"""

from __future__ import annotations

import argparse
import csv
import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "Saidas/pxg_sprite_salsa_state_capture/sprite_state_20261220_163430.jsonl"
OUTPUT_CSV = ROOT / "Saidas/pxg_salsa8_first64_200_call_audit_20261222.csv"
REPORT = ROOT / "Saidas/pxg_salsa8_first64_200_call_audit_20261222.md"
MASK32 = 0xFFFFFFFF


def rotl(value: int, shift: int) -> int:
    return ((value << shift) | (value >> (32 - shift))) & MASK32


def add32(left: int, right: int) -> int:
    return (left + right) & MASK32


def state_words(hex_text: str) -> list[int]:
    raw = bytes.fromhex(hex_text)
    if len(raw) < 64:
        raise ValueError("State dump is shorter than 64 bytes")
    return list(struct.unpack("<16I", raw[:64]))


def salsa20_8_block(initial: list[int], block_index: int = 0) -> bytes:
    state = list(initial)
    old_counter = state[8]
    state[8] = (old_counter + block_index) & MASK32
    if state[8] < old_counter:
        state[9] = (state[9] + 1) & MASK32
    x = list(state)
    for _ in range(4):
        x[4] ^= rotl(add32(x[0], x[12]), 7)
        x[8] ^= rotl(add32(x[4], x[0]), 9)
        x[12] ^= rotl(add32(x[8], x[4]), 13)
        x[0] ^= rotl(add32(x[12], x[8]), 18)
        x[9] ^= rotl(add32(x[5], x[1]), 7)
        x[13] ^= rotl(add32(x[9], x[5]), 9)
        x[1] ^= rotl(add32(x[13], x[9]), 13)
        x[5] ^= rotl(add32(x[1], x[13]), 18)
        x[14] ^= rotl(add32(x[10], x[6]), 7)
        x[2] ^= rotl(add32(x[14], x[10]), 9)
        x[6] ^= rotl(add32(x[2], x[14]), 13)
        x[10] ^= rotl(add32(x[6], x[2]), 18)
        x[3] ^= rotl(add32(x[15], x[11]), 7)
        x[7] ^= rotl(add32(x[3], x[15]), 9)
        x[11] ^= rotl(add32(x[7], x[3]), 13)
        x[15] ^= rotl(add32(x[11], x[7]), 18)
        x[1] ^= rotl(add32(x[0], x[3]), 7)
        x[2] ^= rotl(add32(x[1], x[0]), 9)
        x[3] ^= rotl(add32(x[2], x[1]), 13)
        x[0] ^= rotl(add32(x[3], x[2]), 18)
        x[6] ^= rotl(add32(x[5], x[4]), 7)
        x[7] ^= rotl(add32(x[6], x[5]), 9)
        x[4] ^= rotl(add32(x[7], x[6]), 13)
        x[5] ^= rotl(add32(x[4], x[7]), 18)
        x[11] ^= rotl(add32(x[10], x[9]), 7)
        x[8] ^= rotl(add32(x[11], x[10]), 9)
        x[9] ^= rotl(add32(x[8], x[11]), 13)
        x[10] ^= rotl(add32(x[9], x[8]), 18)
        x[12] ^= rotl(add32(x[15], x[14]), 7)
        x[13] ^= rotl(add32(x[12], x[15]), 9)
        x[14] ^= rotl(add32(x[13], x[12]), 13)
        x[15] ^= rotl(add32(x[14], x[13]), 18)
    return struct.pack("<16I", *(add32(x[i], state[i]) for i in range(16)))


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        raise ValueError("No rows to write")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    with STATE_FILE.open("r", encoding="utf-8-sig") as handle:
        events = [json.loads(line) for line in handle if line.strip()]

    before = {
        int(row["sequence"]): row for row in events
        if row.get("event") == "SPRITE_STATE_BEFORE"
    }
    after = {
        int(row["sequence"]): row for row in events
        if row.get("event") == "SPRITE_STATE_AFTER"
    }

    rows = []
    prefix_bytes = prefix_mismatches = prefix_unchanged = 0
    interior_bytes = interior_mismatches = nonempty = empty = zlib_headers = 0

    for sequence in sorted(set(before) & set(after)):
        start = before[sequence]
        finish = after[sequence]
        length = int(start["length"])
        remainder = length % 64
        logical_head = min(length, 64)
        input_head = bytes.fromhex(start["buffer_head"])
        output_head = bytes.fromhex(finish["buffer_head"])
        if len(input_head) < logical_head or len(output_head) < logical_head:
            raise ValueError("Short logical preview for sequence {}".format(sequence))

        initial = state_words(start["state_hex"])
        stream0 = salsa20_8_block(initial, 0)
        block_count = length // 64
        wrap_stream = (
            salsa20_8_block(initial, block_count) if block_count else None
        )
        prefix_bad = prefix_same = interior_bad = 0

        for position in range(min(remainder, logical_head)):
            predicted = input_head[position] ^ stream0[position]
            if wrap_stream is not None:
                predicted ^= wrap_stream[position]
            prefix_bad += predicted != output_head[position]
            prefix_same += input_head[position] == output_head[position]

        for position in range(remainder, logical_head):
            predicted = input_head[position] ^ stream0[position]
            interior_bad += predicted != output_head[position]

        this_prefix = min(remainder, logical_head)
        this_interior = max(0, logical_head - remainder)
        prefix_bytes += this_prefix
        prefix_mismatches += prefix_bad
        prefix_unchanged += prefix_same
        interior_bytes += this_interior
        interior_mismatches += interior_bad
        if this_interior:
            nonempty += 1
        else:
            empty += 1

        header_ok = output_head[:2] == bytes([0x78, 0x01])
        zlib_headers += int(header_ok)

        rows.append({
            "sequence": sequence,
            "sprite_id": start["sprite_id"],
            "compressed_length": length,
            "remainder_mod_64": remainder,
            "logical_head_bytes_checked": logical_head,
            "prefix_bytes_checked": this_prefix,
            "prefix_native_mismatches": prefix_bad,
            "prefix_equal_to_source_bytes": prefix_same,
            "zlib_header_7801": "yes" if output_head[:2] == bytes([0x78, 0x01]) else "no",
            "prefix_after_header_bytes_checked": max(0, this_prefix - 2),
            "prefix_after_header_native_mismatches": sum(
                (
                    input_head[position]
                    ^ stream0[position]
                    ^ (wrap_stream[position] if wrap_stream is not None else 0)
                ) != output_head[position]
                for position in range(2, min(remainder, logical_head))
            ),
            "prefix_after_header_equal_to_source_bytes": sum(
                input_head[position] == output_head[position]
                for position in range(2, min(remainder, logical_head))
            ),
            "interior_start": remainder,
            "interior_end_exclusive": logical_head,
            "interior_bytes_checked": this_interior,
            "interior_salsa_mismatches": interior_bad,
            "output_first_two_hex": output_head[:2].hex(" "),
            "output_starts_with_zlib_7801": "yes" if header_ok else "no",
        })

    if len(rows) != 200:
        raise ValueError("Expected 200 paired calls, found {}".format(len(rows)))
    write_csv(OUTPUT_CSV, rows)

    report_lines = [
        "# PXG Salsa20/8 first-64-byte audit across 200 calls",
        "",
        "Paired before/after calls: {}".format(len(rows)),
        "First-block interior bytes checked: {}".format(interior_bytes),
        "Interior Salsa20/8 mismatches: {}".format(interior_mismatches),
        "Prefix bytes checked: {}".format(prefix_bytes),
        "Prefix bytes differing from native wrap replay: {}".format(prefix_mismatches),
        "Prefix bytes unchanged from input: {}".format(prefix_unchanged),
        "Outputs beginning with zlib header 78 01: {}/{}".format(zlib_headers, len(rows)),
        "",
        "The prefix rule is input XOR block 0, then XOR block floor(length/64)",
        "when at least one complete 64-byte block exists. The interior uses its",
        "normal counter block, and the trailing remainder is unchanged.",
        "The report uses only bytes inside the logical compressed buffer length.",
        "",
        "This checks only the first 64 bytes. Four full-buffer pairs separately",
        "verify the complete transform, including every prefix and tail byte.",
        "CSV: {}".format(OUTPUT_CSV.relative_to(ROOT).as_posix()),
    ]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(chr(10).join(report_lines) + chr(10), encoding="utf-8")

    print("Paired calls: {}".format(len(rows)))
    print("Interior bytes: {}".format(interior_bytes))
    print("Interior mismatches: {}".format(interior_mismatches))
    print("Prefix bytes: {}".format(prefix_bytes))
    print("Prefix native-wrap mismatches: {}".format(prefix_mismatches))
    print("Zlib headers: {}/{}".format(zlib_headers, len(rows)))
    print("CSV: {}".format(OUTPUT_CSV))
    print("Report: {}".format(REPORT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
