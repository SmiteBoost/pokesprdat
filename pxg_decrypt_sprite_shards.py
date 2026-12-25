#!/usr/bin/env python3
"""Decrypt PXG thingsN.spr shards record-by-record using the verified native transform.

The shard prefix (4 bytes) and each 8-byte record header are preserved.
Only each compressed sprite payload is transformed. Every record must inflate
to exactly width * height * 4 bytes before the output shard is accepted.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path

from pxg_salsa20_8 import transform_sprite

WIDTH_XOR = 0xFACE
LENGTH_XOR = 0xBABACA11
MAX_DIMENSION = 8192
MAX_COMPRESSED = 16 * 1024 * 1024


def decode_shard_bytes(data: bytes, source_name: str = "<memory>") -> tuple[bytes, list[dict]]:
    if len(data) < 12:
        raise ValueError("shard too small")
    output = bytearray(data[:4])
    offset = 4
    rows: list[dict] = []
    ordinal = 0

    while offset < len(data):
        if offset + 8 > len(data):
            raise ValueError("truncated record header at 0x{:x}".format(offset))
        encoded_width, encoded_height, encoded_length = struct.unpack_from("<HHI", data, offset)
        width = encoded_width ^ WIDTH_XOR
        height = encoded_height ^ WIDTH_XOR
        compressed_length = encoded_length ^ LENGTH_XOR

        if not (1 <= width <= MAX_DIMENSION and 1 <= height <= MAX_DIMENSION):
            raise ValueError("invalid dimensions at record {} offset 0x{:x}: {}x{}".format(
                ordinal, offset, width, height))
        if not (1 <= compressed_length <= MAX_COMPRESSED):
            raise ValueError("invalid compressed length at record {} offset 0x{:x}: {}".format(
                ordinal, offset, compressed_length))
        payload_start = offset + 8
        payload_end = payload_start + compressed_length
        if payload_end > len(data):
            raise ValueError("truncated payload at record {} offset 0x{:x}".format(ordinal, offset))

        encrypted_payload = data[payload_start:payload_end]
        decoded_payload = transform_sprite(encrypted_payload)
        inflater = zlib.decompressobj()
        try:
            rgba = inflater.decompress(decoded_payload) + inflater.flush()
        except zlib.error as exc:
            raise ValueError("ZLIB failure at record {}: {}".format(ordinal, exc)) from exc

        expected_rgba = width * height * 4
        if not inflater.eof or inflater.unused_data or inflater.unconsumed_tail:
            raise ValueError("incomplete or trailing ZLIB data at record {}".format(ordinal))
        if len(rgba) != expected_rgba:
            raise ValueError("RGBA size mismatch at record {}: {} != {}".format(
                ordinal, len(rgba), expected_rgba))

        output.extend(data[offset:payload_start])
        output.extend(decoded_payload)
        rows.append({
            "ordinal": ordinal,
            "header_offset": offset,
            "width": width,
            "height": height,
            "compressed_size": compressed_length,
            "decoded_size": len(rgba),
            "rgba_sha256": hashlib.sha256(rgba).hexdigest(),
            "zlib_valid": True,
            "status": "DECRYPTED_VALIDATED",
        })
        offset = payload_end
        ordinal += 1

    if offset != len(data) or not rows:
        raise ValueError("shard ended at unexpected offset or contains no records")
    return bytes(output), rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client_folder", type=Path)
    parser.add_argument("-o", "--output", type=Path, default=Path("pxg_spr_decrypted"))
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        import os
        raw = os.urandom(17 * 19 * 4)
        compressed = zlib.compress(raw)
        encrypted = transform_sprite(compressed)
        header = struct.pack("<HHI", 17 ^ WIDTH_XOR, 19 ^ WIDTH_XOR,
                             len(encrypted) ^ LENGTH_XOR)
        sample = b"PXG0" + header + encrypted
        recovered, rows = decode_shard_bytes(sample)
        if recovered != b"PXG0" + header + compressed or len(rows) != 1:
            raise SystemExit("self-test failed")
        print("SELF_TEST=PASS")
        return 0

    root = args.client_folder.resolve()
    output_root = args.output.resolve()
    if not root.is_dir():
        parser.error("client_folder must be an existing directory")
    if output_root == root or root in output_root.parents:
        parser.error("output folder cannot be inside the input folder")

    shards = sorted(root.rglob("things*.spr"))
    shards = [p for p in shards if output_root not in p.parents]
    if not shards:
        print("No thingsN.spr shards found.", file=sys.stderr)
        return 2

    report = {"input_folder": str(root), "output_folder": str(output_root),
              "shards": [], "status": "PASS"}
    failures = 0
    for source in shards:
        relative = source.relative_to(root)
        destination = output_root / relative
        try:
            raw = source.read_bytes()
            decoded, rows = decode_shard_bytes(raw, str(source))
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(decoded)
            report["shards"].append({
                "source": str(source), "output": str(destination),
                "input_bytes": len(raw), "output_bytes": len(decoded),
                "sha256_input": hashlib.sha256(raw).hexdigest(),
                "sha256_output": hashlib.sha256(decoded).hexdigest(),
                "record_count": len(rows), "records": rows,
                "status": "DECRYPTED_VALIDATED",
            })
            print("[OK] {}: {} sprite records".format(relative, len(rows)))
        except Exception as exc:
            failures += 1
            report["shards"].append({"source": str(source), "status": "FAILED",
                                     "error": str(exc)})
            print("[FAIL] {}: {}".format(relative, exc), file=sys.stderr)

    output_root.mkdir(parents=True, exist_ok=True)
    report["status"] = "PASS" if failures == 0 else "PARTIAL"
    report_path = output_root / "sprite_decrypt_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Shards: {}".format(len(shards)))
    print("Failed: {}".format(failures))
    print("Report: {}".format(report_path))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
