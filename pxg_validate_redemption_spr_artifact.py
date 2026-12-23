#!/usr/bin/env python3
"""Independently validate a legacy 10.98 U32/RGBA SPR file."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

EXPECTED_SIGNATURE = 0x57BBD603
EXPECTED_PIXELS = 32 * 32
BYTES_PER_PIXEL = 4


def validate_spr(path: Path, expected_count: int | None = None) -> dict[str, object]:
    data = path.read_bytes()
    if len(data) < 8:
        raise ValueError("File is shorter than the 8-byte SPR header")
    signature, sprite_count = struct.unpack_from("<II", data, 0)
    if signature != EXPECTED_SIGNATURE:
        raise ValueError("Unexpected SPR signature: 0x{:08X}".format(signature))
    if expected_count is not None and sprite_count != expected_count:
        raise ValueError("Unexpected sprite count: {} != {}".format(sprite_count, expected_count))
    table_end = 8 + sprite_count * 4
    if table_end > len(data):
        raise ValueError("Sprite offset table extends beyond end of file")

    offsets = struct.unpack_from("<{}I".format(sprite_count), data, 8)
    nonzero = [(i + 1, offset) for i, offset in enumerate(offsets) if offset]
    errors: list[dict[str, object]] = []
    valid_records = payload_bytes = total_runs = decoded_bytes = 0

    for index, (sprite_id, offset) in enumerate(nonzero):
        next_offset = nonzero[index + 1][1] if index + 1 < len(nonzero) else len(data)

        def fail(reason: str, **details: object) -> None:
            errors.append({"sprite_id": sprite_id, "reason": reason, **details})

        if offset < table_end:
            fail("offset_points_into_header_or_table", offset=offset, table_end=table_end)
            continue
        if next_offset > len(data) or offset + 5 > next_offset:
            fail("record_header_out_of_bounds", offset=offset, next_offset=next_offset)
            continue

        # Legacy SPR record: RGB key (3 bytes), U16 RLE payload length.
        payload_length = struct.unpack_from("<H", data, offset + 3)[0]
        start = offset + 5
        end = start + payload_length
        if end > next_offset:
            fail("pixel_payload_out_of_bounds", declared_length=payload_length,
                 available=next_offset - start)
            continue

        cursor = start
        pixels = run_count = 0
        error = None
        while cursor < end:
            if cursor + 4 > end:
                error = "truncated_rle_run_header"
                break
            transparent, colored = struct.unpack_from("<HH", data, cursor)
            cursor += 4
            if transparent + colored == 0:
                error = "zero_length_rle_run"
                break
            pixels += transparent + colored
            if pixels > EXPECTED_PIXELS:
                error = "rle_pixel_count_exceeds_1024"
                break
            colored_bytes = colored * BYTES_PER_PIXEL
            if cursor + colored_bytes > end:
                error = "colored_rgba_run_exceeds_payload"
                break
            cursor += colored_bytes
            run_count += 1

        if error:
            fail(error, cursor=cursor, payload_end=end, pixels=pixels)
        elif cursor != end:
            fail("rle_cursor_did_not_end_at_payload_boundary", cursor=cursor, payload_end=end)
        elif pixels != EXPECTED_PIXELS:
            fail("rle_did_not_decode_to_1024_pixels", pixels=pixels)
        elif end != next_offset:
            fail("unexpected_gap_between_sprite_records", payload_end=end, next_offset=next_offset)
        else:
            valid_records += 1
            payload_bytes += payload_length
            total_runs += run_count
            decoded_bytes += EXPECTED_PIXELS * BYTES_PER_PIXEL

    offsets_sorted = all(a[1] < b[1] for a, b in zip(nonzero, nonzero[1:]))
    if not offsets_sorted:
        errors.append({"reason": "nonzero_offsets_not_strictly_increasing"})

    last_end = None
    if nonzero:
        last_offset = nonzero[-1][1]
        if table_end <= last_offset and last_offset + 5 <= len(data):
            last_length = struct.unpack_from("<H", data, last_offset + 3)[0]
            last_end = last_offset + 5 + last_length

    return {
        "status": "PASS" if not errors else "FAIL",
        "file": str(path),
        "file_size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "signature": "0x{:08X}".format(signature),
        "sprite_count": sprite_count,
        "offset_table_end": table_end,
        "nonzero_offsets": len(nonzero),
        "blank_offsets": sprite_count - len(nonzero),
        "valid_rle_records": valid_records,
        "rle_run_pairs": total_runs,
        "rle_payload_bytes": payload_bytes,
        "decoded_rgba_bytes": decoded_bytes,
        "offsets_strictly_increasing": offsets_sorted,
        "last_record_end": last_end,
        "last_record_ends_at_eof": last_end == len(data),
        "error_count": len(errors),
        "errors": errors[:50],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spr", type=Path, help="Path to the SPR file")
    parser.add_argument("--expected-count", type=int, default=None)
    parser.add_argument("--json", type=Path, help="Optional JSON report path")
    args = parser.parse_args()
    try:
        result = validate_spr(args.spr, args.expected_count)
    except (OSError, ValueError, struct.error) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, indent=2))
        return 1
    output = json.dumps(result, indent=2)
    print(output)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(output + "\n", encoding="utf-8")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
