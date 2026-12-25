#!/usr/bin/env python3
"""Batch-decrypt verified PXG generic K resources from a client folder.

This tool intentionally does not rewrite the outer thingsN.spr shard format.
Sprite payloads require the native record/index mapping; applying the sprite
transform to an entire shard would corrupt it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from pxg_salsa20_8 import transform_generic_resource, validate_generic_envelope

GENERIC_EXTENSIONS = {".kdat", ".kidx", ".klua", ".klua32", ".klmod"}


def decrypt_file(source: Path, destination: Path) -> dict:
    raw = source.read_bytes()
    decoded = transform_generic_resource(raw, source.name)
    size_ok, adler_ok, size_word, adler_word, expected_adler = validate_generic_envelope(decoded)
    if not size_ok or not adler_ok:
        raise ValueError(
            "generic envelope mismatch: size={} expected={}, adler={:08x} expected={:08x}".format(
                size_word, len(decoded) - 8, adler_word & 0xFFFFFFFF,
                expected_adler & 0xFFFFFFFF
            )
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(decoded)
    return {
        "source": str(source),
        "output": str(destination),
        "input_bytes": len(raw),
        "output_bytes": len(decoded),
        "sha256_input": hashlib.sha256(raw).hexdigest(),
        "sha256_output": hashlib.sha256(decoded).hexdigest(),
        "envelope_size_valid": size_ok,
        "envelope_adler32_valid": adler_ok,
        "status": "DECRYPTED_VALIDATED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client_folder", type=Path)
    parser.add_argument("-o", "--output", type=Path, default=Path("pxg_decrypted"))
    parser.add_argument("--include-modules", action="store_true",
                        help="Also process .klua/.klua32/.klmod resources")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        from pxg_salsa20_8 import key_from_basename, transform_buffer
        import zlib
        import struct
        plain = b"PXG generic resource self-test" * 7
        envelope = struct.pack("<II", len(plain), zlib.adler32(plain) & 0xFFFFFFFF) + plain
        key = key_from_basename("things.kdat")
        encrypted = transform_buffer(envelope, key)
        recovered = transform_generic_resource(encrypted, "things.kdat")
        if recovered != envelope:
            raise SystemExit("self-test failed")
        print("SELF_TEST=PASS")
        return 0

    root = args.client_folder.resolve()
    output = args.output.resolve()
    if not root.is_dir():
        parser.error("client_folder must be an existing directory")
    if output == root or root in output.parents:
        parser.error("output folder cannot be inside the input folder")
    extensions = {".kdat", ".kidx"}
    if args.include_modules:
        extensions |= {".klua", ".klua32", ".klmod"}

    candidates = sorted(p for p in root.rglob("*")
                        if p.is_file() and p.suffix.lower() in extensions
                        and output not in p.parents)
    if not candidates:
        print("No verified generic resources found.", file=sys.stderr)
        return 2

    report = {"input_folder": str(root), "output_folder": str(output),
              "files": [], "skipped_sprite_shards": True}
    failures = 0
    for source in candidates:
        relative = source.relative_to(root)
        destination = output / relative
        try:
            row = decrypt_file(source, destination)
            report["files"].append(row)
            print("[OK] {} -> {} ({} bytes)".format(relative, destination, row["output_bytes"]))
        except Exception as exc:
            failures += 1
            report["files"].append({"source": str(source), "status": "FAILED", "error": str(exc)})
            print("[FAIL] {}: {}".format(relative, exc), file=sys.stderr)

    output.mkdir(parents=True, exist_ok=True)
    report_path = output / "decrypt_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Validated: {}".format(sum(x.get("status") == "DECRYPTED_VALIDATED" for x in report["files"])))
    print("Failed: {}".format(failures))
    print("SPR shards: not modified; native record extraction still required.")
    print("Report: {}".format(report_path))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
