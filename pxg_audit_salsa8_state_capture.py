#!/usr/bin/env python3
"""Audit PXG sprite Salsa20/8-like state and partial transform replay.

Run from repository root:
    py pxg_audit_salsa8_state_capture.py

This script audits 200 BEFORE/AFTER state pairs and attempts a standard
Salsa20/8 replay against four full transform captures. It intentionally marks
the replay as partial and not a complete PXG decryptor.
"""

from __future__ import annotations

import csv
import json
import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "Saidas/pxg_sprite_salsa_state_capture/sprite_state_20261220_163430.jsonl"
TRANSFORM_LOG = ROOT / "Saidas/pxg_sprite_transform_capture.txt"
SOURCE_DIR = ROOT / "Saidas/pxg_sprite_source_20261220_171508"
STATE_CSV = ROOT / "Saidas/pxg_salsa8_state_capture_audit_20261222.csv"
REPLAY_CSV = ROOT / "Saidas/pxg_salsa8_transform_partial_replay_20261222.csv"
REPORT = ROOT / "Saidas/pxg_salsa8_state_capture_audit_20261222.md"
SPRITE_IDS = (145360, 145361, 145362, 145363)
MASK32 = 0xFFFFFFFF


def load_jsonl(path: Path):
    with path.open("r", encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def state_words(value: str) -> list[int]:
    raw = bytes.fromhex(value)
    if len(raw) < 64:
        raise ValueError("State dump shorter than 64 bytes")
    return list(struct.unpack("<16I", raw[:64]))


def rotl(value: int, shift: int) -> int:
    return ((value << shift) | (value >> (32 - shift))) & MASK32


def add32(left: int, right: int) -> int:
    return (left + right) & MASK32


def salsa20_8_block(initial: list[int], block_index: int) -> bytes:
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


def salsa20_8_replay(source: bytes, initial: list[int]) -> bytes:
    """Replay the native PXG transform, including its prefix wrap pass.

    Full 64-byte blocks are XORed in order. If a remainder exists, the first
    remainder bytes are XORed once more with the next Salsa block after the
    complete blocks have already transformed that prefix. The final remainder
    bytes stay unchanged. For inputs shorter than 64 bytes, the scratch path
    applies block zero once because there was no complete-block pass.
    """
    length = len(source)
    remainder = length % 64
    full_end = length - remainder
    result = bytearray(source)

    for offset in range(0, full_end, 64):
        stream = salsa20_8_block(initial, offset // 64)
        count = min(64, full_end - offset)
        for index in range(count):
            result[offset + index] ^= stream[index]

    if remainder:
        next_block = full_end // 64
        wrap_stream = salsa20_8_block(initial, next_block)
        if full_end == 0:
            for index in range(remainder):
                result[index] ^= wrap_stream[index]
        else:
            for index in range(remainder):
                result[index] ^= wrap_stream[index]

    return bytes(result)


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        raise ValueError("No rows to write: {}".format(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def load_state_pairs():
    events = load_jsonl(STATE_FILE)
    before = {
        int(row["sequence"]): row for row in events
        if row.get("event") == "SPRITE_STATE_BEFORE"
    }
    after = {
        int(row["sequence"]): row for row in events
        if row.get("event") == "SPRITE_STATE_AFTER"
    }
    state_rows = []
    by_sprite = {}

    for sequence, row in sorted(before.items()):
        if sequence not in after:
            continue
        final = after[sequence]
        initial_words = state_words(row["state_hex"])
        final_words = state_words(final["state_hex"])
        key = (
            initial_words[1], initial_words[2], initial_words[3], initial_words[4],
            initial_words[11], initial_words[12], initial_words[13], initial_words[14],
        )
        sigma = (
            initial_words[0], initial_words[5], initial_words[10], initial_words[15],
        )
        blocks = (int(row["length"]) + 63) // 64
        length_xor = (int(row["length"]) ^ 0xBABACA11) & MASK32

        state_rows.append({
            "sequence": sequence,
            "sprite_id": row["sprite_id"],
            "compressed_length": row["length"],
            "rounds": row["rounds"],
            "nonce_word0": "0x{:08x}".format(initial_words[6]),
            "nonce_word1": "0x{:08x}".format(initial_words[7]),
            "counter_before": initial_words[8],
            "counter_high_before": initial_words[9],
            "expected_counter_advance": blocks,
            "counter_after": final_words[8],
            "counter_high_after": final_words[9],
            "counter_rule_match": "yes" if (
                initial_words[8] == 0 and initial_words[9] == 0
                and final_words[8] == blocks and final_words[9] == 0
            ) else "no",
            "nonce0_is_deadbeef": "yes" if initial_words[6] == 0xDEADBEEF else "no",
            "nonce1_matches_size_xor": "yes" if initial_words[7] == length_xor else "no",
            "key_words": ";".join("0x{:08x}".format(value) for value in key),
            "sigma_words": ";".join("0x{:08x}".format(value) for value in sigma),
            "initialized_before": row.get("initialized", ""),
            "initialized_after": final.get("initialized", ""),
        })
        by_sprite.setdefault(int(row["sprite_id"]), row)

    return state_rows, by_sprite


def load_full_outputs() -> dict[int, tuple[int, bytes]]:
    log = TRANSFORM_LOG.read_text(encoding="utf-8-sig", errors="replace")
    pattern = re.compile(
        r"'id':\s*(\d+),\s*'call':\s*\d+,\s*'length':\s*(\d+),"
        r"\s*'bufferHex':\s*'([0-9a-f]+)'"
    )
    outputs = {}
    for match in pattern.finditer(log):
        sprite_id = int(match.group(1))
        length = int(match.group(2))
        output = bytes.fromhex(match.group(3))
        if len(output) == length:
            outputs[sprite_id] = (length, output)
    return outputs


def compare_transforms(by_sprite: dict[int, dict]) -> list[dict]:
    outputs = load_full_outputs()
    rows = []
    for sprite_id in SPRITE_IDS:
        state = by_sprite.get(sprite_id)
        if state is None or sprite_id not in outputs:
            continue

        length, actual = outputs[sprite_id]
        source = (SOURCE_DIR / "sprite_{}_before.bin".format(sprite_id)).read_bytes()
        if len(source) != length:
            raise ValueError("Source size mismatch for sprite {}".format(sprite_id))

        initial = state_words(state["state_hex"])
        candidate = salsa20_8_replay(source, initial)
        remainder = length % 64
        middle_start = remainder
        middle_end = length - remainder

        middle_mismatches = sum(
            candidate[pos] != actual[pos] for pos in range(middle_start, middle_end)
        )
        prefix_candidate_matches = sum(
            candidate[pos] == actual[pos] for pos in range(remainder)
        )
        tail_equal_original = sum(
            source[pos] == actual[pos] for pos in range(middle_end, length)
        )
        tail_candidate_mismatches = sum(
            candidate[pos] != actual[pos] for pos in range(middle_end, length)
        )
        prefix_mismatches = remainder - prefix_candidate_matches

        rows.append({
            "sprite_id": sprite_id,
            "compressed_length": length,
            "remainder_mod_64": remainder,
            "rounds": state["rounds"],
            "salsa8_full_buffer_exact": "yes" if candidate == actual else "no",
            "full_buffer_mismatch_bytes": sum(
                candidate[pos] != actual[pos] for pos in range(length)
            ),
            "prefix_bytes": remainder,
            "prefix_matches_native_wrap": prefix_candidate_matches,
            "prefix_mismatches": prefix_mismatches,
            "middle_region_start": middle_start,
            "middle_region_end_exclusive": middle_end,
            "middle_region_bytes": middle_end - middle_start,
            "salsa8_middle_mismatch_bytes": middle_mismatches,
            "tail_equal_to_original_bytes": tail_equal_original,
            "tail_bytes": remainder,
            "tail_candidate_mismatches": tail_candidate_mismatches,
        })
    return rows


def main() -> int:
    state_rows, by_sprite = load_state_pairs()
    replay_rows = compare_transforms(by_sprite)
    write_csv(STATE_CSV, state_rows)
    write_csv(REPLAY_CSV, replay_rows)

    counter_ok = sum(row["counter_rule_match"] == "yes" for row in state_rows)
    nonce0_ok = sum(row["nonce0_is_deadbeef"] == "yes" for row in state_rows)
    nonce1_ok = sum(row["nonce1_matches_size_xor"] == "yes" for row in state_rows)
    rounds8 = sum(int(row["rounds"]) == 8 for row in state_rows)
    unique_keys = {row["key_words"] for row in state_rows}
    unique_sigmas = {row["sigma_words"] for row in state_rows}
    full_ok = sum(row["salsa8_full_buffer_exact"] == "yes" for row in replay_rows)
    middle_ok = sum(int(row["salsa8_middle_mismatch_bytes"]) == 0 for row in replay_rows)
    prefix_ok = sum(int(row["prefix_mismatches"]) == 0 for row in replay_rows)
    tail_ok = sum(
        int(row["tail_equal_to_original_bytes"]) == int(row["tail_bytes"])
        for row in replay_rows
    )
    middle_total = sum(int(row["middle_region_bytes"]) for row in replay_rows)
    prefix_total = sum(int(row["prefix_bytes"]) for row in replay_rows)

    lines = [
        "# PXG sprite transform: exact Salsa20/8 native replay audit",
        "",
        "Paired state records: {}".format(len(state_rows)),
        "Rounds=8: {}/{}".format(rounds8, len(state_rows)),
        "Nonce word 0 = DEADBEEF: {}/{}".format(nonce0_ok, len(state_rows)),
        "Nonce word 1 = length XOR BABACA11: {}/{}".format(nonce1_ok, len(state_rows)),
        "Counter advance = ceil(length/64): {}/{}".format(counter_ok, len(state_rows)),
        "Unique key states: {}".format(len(unique_keys)),
        "Unique sigma layouts: {}".format(len(unique_sigmas)),
        "",
        "Full native transform exact captures: {}/{}".format(full_ok, len(replay_rows)),
        "Prefix wrap exact captures: {}/{}".format(prefix_ok, len(replay_rows)),
        "Interior exact captures: {}/{}".format(middle_ok, len(replay_rows)),
        "Trailing remainder unchanged: {}/{}".format(tail_ok, len(replay_rows)),
        "Prefix bytes checked: {}".format(prefix_total),
        "Interior bytes checked: {}".format(middle_total),
        "",
        "The prefix is processed in two passes when complete blocks exist:",
        "the first complete Salsa pass transforms the first bytes, then the",
        "scratch path XORs those already-transformed bytes with the next block",
        "at counter floor(length / 64). The trailing remainder is untouched.",
        "For inputs shorter than 64 bytes, the scratch path applies block zero",
        "once because there is no complete-block pass.",
        "",
        "State CSV: {}".format(STATE_CSV.relative_to(ROOT).as_posix()),
        "Replay CSV: {}".format(REPLAY_CSV.relative_to(ROOT).as_posix()),
    ]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("State records: {}".format(len(state_rows)))
    print("Counter rule: {}/{}".format(counter_ok, len(state_rows)))
    print("Full native transform exact: {}/{}".format(full_ok, len(replay_rows)))
    print("Prefix wrap exact: {}/{}".format(prefix_ok, len(replay_rows)))
    print("Salsa20/8 exact interior: {}/{}".format(middle_ok, len(replay_rows)))
    print("Tail unchanged: {}/{}".format(tail_ok, len(replay_rows)))
    print("Report: {}".format(REPORT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
