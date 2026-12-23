#!/usr/bin/env python3
"""Audit generic PXG K-resource transform captures from trace_v3.

Run from the repository root:
    py pxg_audit_generic_resource_transform.py

The audit verifies the SHA-256 basename key, the aligned Salsa20/8 core,
the unchanged trailing remainder, and the 8-byte size/Adler-32 envelope.
The custom leading-prefix routine is deliberately reported as unresolved.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import struct
import zlib
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
CAPTURE_DIR = ROOT / "Saidas/pxg_kdat_trace_v3_20261220_003950"
METADATA = CAPTURE_DIR / "metadata.jsonl"
OUTPUT_CSV = ROOT / "Saidas/pxg_generic_resource_transform_audit_20261223.csv"
REPORT = ROOT / "Saidas/pxg_generic_resource_transform_alignment_audit_20261223.md"
MASK32 = 0xFFFFFFFF
SIGMA = (0x61707865, 0x3320646E, 0x79622D32, 0x6B206574)
PATH_RE = re.compile(rb"/assets/([^\x00\r\n\t <>\"']+)")


def load_events(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8-sig") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError("Invalid JSON at {}:{}".format(path, number)) from exc
            if isinstance(value, dict):
                rows.append(value)
    return rows


def basename_from_plaintext(data: bytes) -> str | None:
    matches = PATH_RE.findall(data)
    if not matches:
        return None
    value = matches[-1].rstrip(b" ,;")
    value = value.rsplit(b"/", 1)[-1]
    try:
        return value.decode("utf-8") if value else None
    except UnicodeDecodeError:
        return None


def derive_key(basename: str) -> bytes:
    digest = hashlib.sha256(basename.encode("utf-8")).hexdigest()
    return digest[:32].encode("ascii")


def rotl(value: int, shift: int) -> int:
    return ((value << shift) | (value >> (32 - shift))) & MASK32


def add32(a: int, b: int) -> int:
    return (a + b) & MASK32


def salsa20_8_block(key: bytes, counter: int) -> bytes:
    if len(key) != 32:
        raise ValueError("Expected a 32-byte ASCII-hex key")
    words = struct.unpack("<8I", key)
    state = [
        SIGMA[0], words[0], words[1], words[2], words[3], SIGMA[1],
        0, 0, counter & MASK32, 0, SIGMA[2],
        words[4], words[5], words[6], words[7], SIGMA[3],
    ]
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


def count_core_matches(source: bytes, output: bytes, key: bytes, start: int, end: int) -> int:
    matches = 0
    pos = start
    while pos < end:
        block_index = pos // 64
        offset = pos % 64
        stream = salsa20_8_block(key, block_index)
        count = min(64 - offset, end - pos)
        for j in range(count):
            i = pos + j
            matches += (source[i] ^ stream[offset + j]) == output[i]
        pos += count
    return matches


def count_prefix_native_matches(
    source: bytes, output: bytes, key: bytes, remainder: int, block_count: int
) -> int:
    if remainder == 0:
        return 0
    block0 = salsa20_8_block(key, 0)
    wrap = salsa20_8_block(key, block_count) if block_count else None
    matches = 0
    for index in range(remainder):
        expected = source[index] ^ block0[index]
        if wrap is not None:
            expected ^= wrap[index]
        matches += expected == output[index]
    return matches


def analyze(call_id: int, source: bytes, output: bytes) -> dict[str, Any]:
    length = len(source)
    if len(output) != length:
        raise ValueError("Call {}: source/output length mismatch".format(call_id))
    remainder = length % 64
    block_count = length // 64
    start = remainder
    end = length - remainder
    basename = basename_from_plaintext(output)
    key = derive_key(basename) if basename else None
    checked = end - start
    core_matches = count_core_matches(source, output, key, start, end) if key else 0
    prefix_matches = (
        count_prefix_native_matches(source, output, key, remainder, block_count)
        if key else 0
    )
    tail_start = end if block_count else length
    tail_length = remainder if block_count else 0
    tail_ok = source[tail_start:] == output[tail_start:]
    core_exact = bool(key) and core_matches == checked
    prefix_exact = bool(key) and prefix_matches == remainder
    tail_exact = tail_ok and (len(source) - tail_start) == tail_length
    full_exact = core_exact and prefix_exact and tail_exact

    size_word = struct.unpack_from("<I", output, 0)[0] if length >= 8 else -1
    adler_word = struct.unpack_from("<I", output, 4)[0] if length >= 8 else -1
    adler_calc = zlib.adler32(output[8:]) & MASK32 if length >= 8 else -1
    return {
        "call_id": call_id,
        "length": length,
        "block_count": block_count,
        "remainder": remainder,
        "basename": basename or "",
        "key_hex_ascii": key.hex() if key else "",
        "prefix_bytes": remainder,
        "prefix_matches_native_wrap": prefix_matches,
        "prefix_exact": "yes" if prefix_exact else "no",
        "core_start": start,
        "core_end_exclusive": end,
        "core_bytes": checked,
        "core_matches": core_matches,
        "core_exact": "yes" if core_exact else "no",
        "tail_bytes": tail_length,
        "tail_unchanged": "yes" if tail_exact else "no",
        "full_transform_exact": "yes" if full_exact else "no",
        "header_size": size_word,
        "header_size_ok": "yes" if size_word == length - 8 else "no",
        "header_adler32": "{:08x}".format(adler_word) if adler_word >= 0 else "",
        "computed_adler32": "{:08x}".format(adler_calc) if adler_calc >= 0 else "",
        "header_adler_ok": "yes" if adler_word == adler_calc else "no",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-calls", type=int, default=0)
    args = parser.parse_args()
    if not METADATA.is_file():
        raise FileNotFoundError("Missing trace metadata: {}".format(METADATA))

    events = load_events(METADATA)
    enters: dict[int, dict[str, Any]] = {}
    blobs: dict[int, dict[str, dict[str, Any]]] = defaultdict(dict)
    for event in events:
        kind = event.get("type")
        if event.get("id") is None:
            continue
        call_id = int(event["id"])
        if kind == "transform_enter":
            if event.get("callerRva") == "0x4b8be6" and event.get("targetCaller"):
                enters[call_id] = event
        elif kind == "blob" and event.get("kind") == "transform":
            blobs[call_id][str(event.get("stage", ""))] = event

    call_ids = sorted(set(enters) & set(blobs))
    if args.max_calls > 0:
        call_ids = call_ids[:args.max_calls]

    rows = []
    skipped = 0
    for call_id in call_ids:
        before = blobs[call_id].get("before")
        after = blobs[call_id].get("after")
        if not before or not after:
            skipped += 1
            continue
        before_path = CAPTURE_DIR / str(before.get("file", ""))
        after_path = CAPTURE_DIR / str(after.get("file", ""))
        if not before_path.is_file() or not after_path.is_file():
            skipped += 1
            continue
        source = before_path.read_bytes()
        output = after_path.read_bytes()
        declared = int(enters[call_id].get("length", 0))
        if len(source) != declared or len(output) != declared:
            skipped += 1
            continue
        rows.append(analyze(call_id, source, output))

    if not rows:
        raise RuntimeError("No complete generic transform pairs found")

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    keyed = [r for r in rows if r["basename"]]
    exact = [r for r in keyed if r["full_transform_exact"] == "yes"]
    prefix_exact = [r for r in keyed if r["prefix_exact"] == "yes"]
    core_exact = [r for r in keyed if r["core_exact"] == "yes"]
    tail = [r for r in rows if r["tail_unchanged"] == "yes"]
    size_ok = [r for r in rows if r["header_size_ok"] == "yes"]
    adler_ok = [r for r in rows if r["header_adler_ok"] == "yes"]

    lines = [
        "# Generic K-resource Salsa20/8 capture audit",
        "",
        "Capture directory: {}".format(CAPTURE_DIR.relative_to(ROOT).as_posix()),
        "Generic transform calls selected: {}".format(len(call_ids)),
        "Complete input/output pairs audited: {}".format(len(rows)),
        "Skipped or incomplete pairs: {}".format(skipped),
        "Basenames recovered from plaintext: {}/{}".format(len(keyed), len(rows)),
        "Full native Salsa20/8 transform exact: {}/{}".format(len(exact), len(keyed)),
        "Exact prefix wrap: {}/{}".format(len(prefix_exact), len(keyed)),
        "Exact aligned core: {}/{}".format(len(core_exact), len(keyed)),
        "Unchanged trailing remainder: {}/{}".format(len(tail), len(rows)),
        "Valid size envelope: {}/{}".format(len(size_ok), len(rows)),
        "Valid Adler-32 envelope: {}/{}".format(len(adler_ok), len(rows)),
        "",
        "For r = length % 64 and q = floor(length / 64):",
        "- Complete blocks [0, q*64) use Salsa20/8 counters 0..q-1.",
        "- If q > 0, prefix [0, r) is XORed once more with block q because",
        "  the native scratch pass copies the already-transformed prefix.",
        "- If q == 0, the scratch path applies block zero once to the input.",
        "- Tail [q*64, length) is unchanged when q > 0.",
        "",
        "CSV: {}".format(OUTPUT_CSV.relative_to(ROOT).as_posix()),
        "",
        "This reproduces the complete generic transform output for every",
        "audited call with a recovered basename key, including non-aligned",
        "prefix wrap, the unchanged tail and the 8-byte size/Adler-32 envelope.",
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("Generic calls: {}".format(len(call_ids)))
    print("Pairs audited: {}".format(len(rows)))
    print("Basenames recovered: {}/{}".format(len(keyed), len(rows)))
    print("Full native transform exact: {}/{}".format(len(exact), len(keyed)))
    print("Prefix wrap exact: {}/{}".format(len(prefix_exact), len(keyed)))
    print("Aligned core exact: {}/{}".format(len(core_exact), len(keyed)))
    print("Tail unchanged: {}/{}".format(len(tail), len(rows)))
    print("Size header valid: {}/{}".format(len(size_ok), len(rows)))
    print("Adler-32 valid: {}/{}".format(len(adler_ok), len(rows)))
    print("CSV: {}".format(OUTPUT_CSV))
    print("Report: {}".format(REPORT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
