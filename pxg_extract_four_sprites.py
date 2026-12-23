#!/usr/bin/env python3
# Extract and validate the four native PXG sprite captures.
# Uses only the Python standard library.

import argparse
import hashlib
import json
import re
import struct
import urllib.request
import zlib
from pathlib import Path

DEFAULT_URL = (
    "https://raw.githubusercontent.com/SmiteBoost/pxgfiles/main/"
    "Saidas/pxg_sprite_transform_capture.txt"
)

TARGETS = {
    145360: (17, 19),
    145361: (38, 44),
    145362: (52, 68),
    145363: (54, 71),
}

EXPECTED_COMPRESSED = {
    145360: 469,
    145361: 1666,
    145362: 2940,
    145363: 2725,
}


def read_log(path, url):
    if path:
        raw = Path(path).read_bytes()
        source = str(path)
    else:
        request = urllib.request.Request(
            url, headers={"User-Agent": "PXG-Sprite-Extractor/1.0"}
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
        source = url

    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
        encoding = "utf-16 (BOM)"
    elif raw.count(b"\x00") > len(raw) // 10:
        text = raw.decode("utf-16-le")
        encoding = "utf-16-le"
    else:
        text = raw.decode("utf-8-sig")
        encoding = "utf-8"

    return raw, text, source, encoding


def extract_buffers(text):
    pattern = re.compile(
        r"'id':\s*(\d+).*?'bufferHex':\s*'([0-9a-fA-F]+)'"
        r".*?'event':\s*'TRANSFORM_AFTER'",
        re.DOTALL,
    )

    found = {}
    duplicates = {}
    for match in pattern.finditer(text):
        sprite_id = int(match.group(1))
        if sprite_id not in TARGETS:
            continue

        payload = bytes.fromhex(match.group(2))
        duplicates[sprite_id] = duplicates.get(sprite_id, 0) + 1

        previous = found.get(sprite_id)
        if previous is not None and previous != payload:
            raise RuntimeError(
                f"Sprite {sprite_id}: captures repetidas possuem bytes diferentes"
            )
        found[sprite_id] = payload

    missing = sorted(set(TARGETS) - set(found))
    if missing:
        raise RuntimeError(f"Buffers ausentes no log: {missing}")

    return found, duplicates


def png_chunk(kind, data):
    body = kind + data
    return (
        struct.pack(">I", len(data))
        + body
        + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
    )


def write_png(path, width, height, rgba):
    expected = width * height * 4
    if len(rgba) != expected:
        raise ValueError(
            f"RGBA invalido: {len(rgba)} bytes; esperado {expected}"
        )

    stride = width * 4
    scanlines = bytearray()
    for y in range(height):
        scanlines.append(0)
        start = y * stride
        scanlines.extend(rgba[start:start + stride])

    png = (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", struct.pack(">IIBBBBB",
            width, height, 8, 6, 0, 0, 0))
        + png_chunk(b"IDAT", zlib.compress(bytes(scanlines), 9))
        + png_chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--log",
        help="Local transform log. If omitted, downloads the GitHub file.",
    )
    parser.add_argument("--out", default="pxg_pngs")
    parser.add_argument("--url", default=DEFAULT_URL)
    args = parser.parse_args()

    raw, text, source, encoding = read_log(args.log, args.url)
    print("Source:", source)
    print("Encoding:", encoding)
    print("Raw bytes:", len(raw))
    print("Decoded chars:", len(text))

    found, duplicate_counts = extract_buffers(text)
    output_dir = Path(args.out)
    output_dir.mkdir(parents=True, exist_ok=True)

    report = {
        "source": source,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "encoding": encoding,
        "sprites": [],
    }

    for sprite_id in sorted(TARGETS):
        width, height = TARGETS[sprite_id]
        compressed = found[sprite_id]
        expected_compressed = EXPECTED_COMPRESSED[sprite_id]

        if len(compressed) != expected_compressed:
            raise RuntimeError(
                f"Sprite {sprite_id}: compressed={len(compressed)}, "
                f"expected={expected_compressed}"
            )
        if not compressed.startswith(b"\x78"):
            raise RuntimeError(
                f"Sprite {sprite_id}: ZLIB header inesperado "
                f"{compressed[:4].hex()}"
            )

        rgba = zlib.decompress(compressed)
        expected_rgba = width * height * 4
        if len(rgba) != expected_rgba:
            raise RuntimeError(
                f"Sprite {sprite_id}: RGBA={len(rgba)}, "
                f"expected={expected_rgba} ({width}x{height}x4)"
            )

        png_path = output_dir / f"sprite_{sprite_id}.png"
        write_png(png_path, width, height, rgba)

        entry = {
            "id": sprite_id,
            "width": width,
            "height": height,
            "compressed_bytes": len(compressed),
            "rgba_bytes": len(rgba),
            "rgba_sha256": hashlib.sha256(rgba).hexdigest(),
            "png": str(png_path),
            "capture_occurrences": duplicate_counts[sprite_id],
            "status": "VALID",
        }
        report["sprites"].append(entry)

        print(
            f"[OK] {sprite_id}: {width}x{height}, "
            f"{len(compressed)} compressed -> {len(rgba)} RGBA, "
            f"{png_path}"
        )

    report_path = output_dir / "validation_report.json"
    report_path.write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print("Report:", report_path)
    print("All four sprites passed ZLIB and RGBA size validation.")


if __name__ == "__main__":
    main()
