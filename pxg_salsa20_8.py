#!/usr/bin/env python3
"""Exact PXG Salsa20/8 buffer transform for generic K resources and sprites.

Generic resource key:
    SHA256(basename UTF-8).hexdigest()[:32].encode("ascii")

Sprite key/state:
    Fixed 32-byte key recovered from native state capture.
    nonce word 0 = 0xDEADBEEF
    nonce word 1 = compressed_length XOR 0xBABACA11

The PXG buffer transform has a native prefix-wrap pass:
- XOR all complete 64-byte blocks in order.
- If at least one complete block exists, XOR the first remainder bytes once
  more with the next Salsa block (counter q=floor(length/64)).
- If length < 64, apply block zero once to the whole buffer.
- Preserve the final remainder bytes.

Examples:
    py pxg_salsa20_8.py generic encrypted.klua --output decrypted.klua.bin
    py pxg_salsa20_8.py sprite sprite_145360_before.bin --output sprite_145360.z
    py pxg_salsa20_8.py sprite sprite_145360_before.bin --zlib-decompress --output sprite_145360.raw
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
import zlib
from pathlib import Path

MASK32 = 0xFFFFFFFF
MASK64 = 0xFFFFFFFFFFFFFFFF
SIGMA = (0x61707865, 0x3320646E, 0x79622D32, 0x6B206574)
SPRITE_KEY = bytes.fromhex(
    "f87055e183222c97f2539b131e98a4fd"
    "4608a75095f80683c8f991ea06094599"
)


def rotl(value: int, shift: int) -> int:
    return ((value << shift) | (value >> (32 - shift))) & MASK32


def add32(left: int, right: int) -> int:
    return (left + right) & MASK32


def key_from_basename(basename: str) -> bytes:
    """Derive the generic K-resource 32-byte ASCII hexadecimal key."""
    if not basename or "/" in basename or "\\" in basename:
        raise ValueError("Pass a filename basename, not a full path.")
    digest_hex = hashlib.sha256(basename.encode("utf-8")).hexdigest()
    return digest_hex[:32].encode("ascii")


def salsa20_8_block(
    key: bytes,
    nonce0: int = 0,
    nonce1: int = 0,
    counter: int = 0,
) -> bytes:
    """Generate one standard Salsa20/8 64-byte keystream block."""
    if len(key) != 32:
        raise ValueError("Salsa20/8 key must be exactly 32 bytes.")

    key_words = struct.unpack("<8I", key)
    counter &= MASK64
    state = [
        SIGMA[0],
        key_words[0],
        key_words[1],
        key_words[2],
        key_words[3],
        SIGMA[1],
        nonce0 & MASK32,
        nonce1 & MASK32,
        counter & MASK32,
        (counter >> 32) & MASK32,
        SIGMA[2],
        key_words[4],
        key_words[5],
        key_words[6],
        key_words[7],
        SIGMA[3],
    ]
    x = list(state)

    for _ in range(4):
        # Column rounds.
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

        # Row rounds.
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

    return struct.pack(
        "<16I",
        *(add32(x[index], state[index]) for index in range(16)),
    )


def transform_buffer(
    data: bytes,
    key: bytes,
    nonce0: int = 0,
    nonce1: int = 0,
    counter: int = 0,
) -> bytes:
    """Apply the exact native PXG Salsa20/8 buffer transform."""
    length = len(data)
    remainder = length % 64
    full_end = length - remainder
    result = bytearray(data)

    # Native main loop: process each complete block.
    for offset in range(0, full_end, 64):
        block_index = offset // 64
        stream = salsa20_8_block(
            key, nonce0, nonce1, (counter + block_index) & MASK64
        )
        for index in range(64):
            result[offset + index] ^= stream[index]

    # Native scratch pass: wrap the beginning of the buffer through the next
    # Salsa block. With q==0, there was no complete-block pass, so block zero
    # is applied only once. With q>0, the prefix has already seen block zero.
    if remainder:
        next_block = full_end // 64
        stream = salsa20_8_block(
            key, nonce0, nonce1, (counter + next_block) & MASK64
        )
        for index in range(remainder):
            result[index] ^= stream[index]

    return bytes(result)


def transform_generic_resource(data: bytes, basename: str) -> bytes:
    """Transform a generic K resource using its basename-derived key."""
    return transform_buffer(data, key_from_basename(basename))


def transform_sprite(data: bytes) -> bytes:
    """Transform one compressed sprite record using the sprite state rules."""
    nonce0 = 0xDEADBEEF
    nonce1 = (len(data) ^ 0xBABACA11) & MASK32
    return transform_buffer(data, SPRITE_KEY, nonce0, nonce1)


def validate_generic_envelope(output: bytes) -> tuple[bool, bool, int, int, int]:
    """Return size/checksum validation and observed/expected header values."""
    if len(output) < 8:
        return False, False, -1, -1, -1
    size_word, adler_word = struct.unpack_from("<II", output, 0)
    expected_size = len(output) - 8
    expected_adler = zlib.adler32(output[8:]) & MASK32
    return (
        size_word == expected_size,
        adler_word == expected_adler,
        size_word,
        adler_word,
        expected_adler,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("generic", "sprite"))
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--basename", help="Override generic resource basename")
    parser.add_argument(
        "--strip-envelope",
        action="store_true",
        help="For generic resources, validate and remove the 8-byte output envelope",
    )
    parser.add_argument(
        "--zlib-decompress",
        action="store_true",
        help="For sprites, decompress the resulting zlib stream",
    )
    args = parser.parse_args()

    if not args.input.is_file():
        print("error: input file not found: {}".format(args.input), file=sys.stderr)
        return 2

    data = args.input.read_bytes()
    if args.mode == "generic":
        basename = args.basename or args.input.name
        output = transform_generic_resource(data, basename)
        size_ok, adler_ok, size_word, adler_word, expected_adler = (
            validate_generic_envelope(output)
        )
        if not size_ok or not adler_ok:
            print(
                "error: generic envelope validation failed "
                "(size={} expected={}, adler={:08x} expected={:08x})".format(
                    size_word,
                    len(output) - 8,
                    adler_word & MASK32,
                    expected_adler & MASK32,
                ),
                file=sys.stderr,
            )
            return 3
        if args.strip_envelope:
            output = output[8:]
    else:
        output = transform_sprite(data)
        if args.zlib_decompress:
            try:
                output = zlib.decompress(output)
            except zlib.error as exc:
                print("error: sprite zlib decompression failed: {}".format(exc), file=sys.stderr)
                return 4

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(output)
    print("input_bytes: {}".format(len(data)))
    print("output_bytes: {}".format(len(output)))
    print("output: {}".format(args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
