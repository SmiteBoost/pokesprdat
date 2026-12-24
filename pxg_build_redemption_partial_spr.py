#!/usr/bin/env python3
"""Build a partial Redemption 10.98 SPR from PXG KDAT-referenced RGBA parents.

Prerequisites (run from repository root):
    py pxg_export_corrected_kdat_sprite_refs.py
    py pxg_build_redemption_partial_spr.py

The output is deliberately a partial parent-tile SPR plus crosswalks.
It does not produce things.dat or final ThingType frame sprites: full
ThingType ID/category ownership, KDAT object expansion and frame composition
are still incomplete. A/B semantics are known as signed destination offsets,
but this parent-only atlas does not apply them.

Tiling convention:
  - fixed 32x32 pixels;
  - each full parent image is padded to a multiple-of-32 canvas;
  - the source image is bottom-right aligned on that canvas;
  - DAT tile indices are emitted with bottom-right first (w=0,h=0), matching
    the legacy ThingType draw/index convention in the target OTClient source.

The bottom-right source alignment remains provisional. The native client
resolves KIDX to a full outer SPR parent record; it does not use the interior
KIDX delta as a crop coordinate. Use the CSV crosswalk and compare composed
ThingType frames with runtime appearance before treating output as final.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import struct
import sys
import tempfile
import zlib
from pathlib import Path
from typing import Iterable, Iterator

ROOT = Path(__file__).resolve().parent
REFS_DEFAULT = ROOT / "Saidas/pxg_kdat_physical_refs_20261223.csv"
SHARD_AUDIT_DEFAULT = ROOT / "Saidas/pxg_spr_full_validation_20261222.csv"
SOURCE_DIR_DEFAULT = ROOT / "Saidas/pxg_sprite_decrypted"
OUTPUT_DIR_DEFAULT = ROOT / "Saidas/redemption_1098_partial"
TILE_SIZE = 32
TILE_PIXELS = TILE_SIZE * TILE_SIZE
RGBA_BYTES = TILE_PIXELS * 4

WIDTH_XOR = 0xFACE
HEIGHT_XOR = 0xFACE
SIZE_XOR = 0xBABACA11
SHARD_PREFIX_SIZE = 4

EXPECTED_PARENT_COUNT = 29_613
EXPECTED_TILE_COUNT = 68_906
EXPECTED_OUTER_RECORDS = 294_858
EXPECTED_REF_ROWS = 55_258


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(path)
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_shard_audit(path: Path) -> tuple[list[int], list[int]]:
    rows = [
        row for row in read_csv(path)
        if row.get("shard", "").isdigit()
    ]
    rows.sort(key=lambda row: int(row["shard"]))
    if len(rows) != 45:
        raise ValueError("Expected 45 validated SPR shard rows")

    prefix = [0]
    counts = []
    for expected, row in enumerate(rows):
        shard = int(row["shard"])
        count = int(row["records"])
        if shard != expected:
            raise ValueError("Missing or reordered shard {}".format(expected))
        if row.get("status") != "PASS" or int(row["failed_checks"]) != 0:
            raise ValueError("Shard {} did not pass the SPR audit".format(shard))
        if int(row["zlib_ok_records"]) != count or int(row["size_ok_records"]) != count:
            raise ValueError("Shard {} has inconsistent report counts".format(shard))
        counts.append(count)
        prefix.append(prefix[-1] + count)

    if prefix[-1] != EXPECTED_OUTER_RECORDS:
        raise ValueError(
            "Expected {} outer records, got {}".format(
                EXPECTED_OUTER_RECORDS, prefix[-1]
            )
        )
    return counts, prefix


def load_referenced_parents(
    refs_path: Path,
    prefix: list[int],
) -> tuple[list[dict[str, int]], int]:
    rows = read_csv(refs_path)
    if len(rows) != EXPECTED_REF_ROWS:
        raise ValueError(
            "Expected {} corrected KDAT refs; got {}. Run the corrected KDAT exporter first.".format(
                EXPECTED_REF_ROWS, len(rows)
            )
        )

    parents: dict[tuple[int, int], dict[str, int]] = {}
    for row in rows:
        shard = int(row["parent_shard"])
        ordinal = int(row["parent_ordinal"])
        native_id = int(row["native_sprite_id"])
        width = int(row["parent_width"])
        height = int(row["parent_height"])
        compressed = int(row["parent_compressed_size"])

        if not 0 <= shard < 45:
            raise ValueError("Invalid parent shard {}".format(shard))
        if not 0 <= ordinal < prefix[shard + 1] - prefix[shard]:
            raise ValueError("Invalid parent ordinal {} in shard {}".format(ordinal, shard))
        expected_native_id = 1 + prefix[shard] + ordinal
        if native_id != expected_native_id:
            raise ValueError(
                "Native sprite ID mismatch: {} != {} for shard {}, ordinal {}".format(
                    native_id, expected_native_id, shard, ordinal
                )
            )
        if width <= 0 or height <= 0 or compressed <= 0:
            raise ValueError("Invalid parent dimensions or compressed length")

        key = (shard, ordinal)
        value = {
            "shard": shard,
            "ordinal": ordinal,
            "native_sprite_id": native_id,
            "width": width,
            "height": height,
            "compressed_size": compressed,
        }
        previous = parents.get(key)
        if previous is not None and previous != value:
            raise ValueError("Conflicting metadata for parent {}".format(key))
        parents[key] = value

    parent_rows = sorted(parents.values(), key=lambda value: value["native_sprite_id"])
    tile_count = sum(
        ((row["width"] + TILE_SIZE - 1) // TILE_SIZE)
        * ((row["height"] + TILE_SIZE - 1) // TILE_SIZE)
        for row in parent_rows
    )
    return parent_rows, tile_count


def is_decrypted_shard(path: Path) -> bool:
    """Check that the first outer record is a complete ZLIB RGBA image."""
    try:
        with path.open("rb") as handle:
            shard_prefix = handle.read(SHARD_PREFIX_SIZE)
            if len(shard_prefix) != SHARD_PREFIX_SIZE:
                return False
            header = handle.read(8)
            if len(header) != 8:
                return False
            width = struct.unpack_from("<H", header, 0)[0] ^ WIDTH_XOR
            height = struct.unpack_from("<H", header, 2)[0] ^ HEIGHT_XOR
            compressed_size = struct.unpack_from("<I", header, 4)[0] ^ SIZE_XOR
            if width <= 0 or height <= 0 or compressed_size <= 0:
                return False
            compressed = handle.read(compressed_size)
            if len(compressed) != compressed_size:
                return False
        rgba = zlib.decompress(compressed)
        return len(rgba) == width * height * 4
    except (OSError, struct.error, zlib.error, OverflowError):
        return False


def source_path(source_dir: Path, shard: int) -> Path:
    """Select a decrypted shard, never an encrypted source just because it exists."""
    candidates = [
        source_dir / "things{}_decrypted.spr".format(shard),
        source_dir / "things{}.spr".format(shard),
        ROOT / "Saidas/pxg_sprite_decrypted/things{}_decrypted.spr".format(shard),
        ROOT / "assets/things/things{}.spr".format(shard),
    ]
    seen = set()
    existing = []
    for candidate in candidates:
        key = candidate.resolve()
        if key in seen:
            continue
        seen.add(key)
        if not candidate.is_file():
            continue
        existing.append(candidate)
        if is_decrypted_shard(candidate):
            return candidate

    if existing:
        raise ValueError(
            "No ZLIB-valid decrypted source shard found for things{}.spr. "
            "Rejected: {}".format(
                shard, ", ".join(str(path) for path in existing)
            )
        )
    raise FileNotFoundError(candidates[0])


def read_outer_shard(path: Path, expected_records: int) -> list[dict[str, int]]:
    data = path.read_bytes()
    if len(data) < SHARD_PREFIX_SIZE:
        raise ValueError("{}: truncated 4-byte shard prefix".format(path))
    shard_prefix = data[:SHARD_PREFIX_SIZE]
    records: list[dict[str, int]] = []
    pos = SHARD_PREFIX_SIZE

    while pos < len(data):
        if pos + 8 > len(data):
            raise ValueError("{}: truncated outer header at 0x{:X}".format(path, pos))

        width = struct.unpack_from("<H", data, pos)[0] ^ WIDTH_XOR
        height = struct.unpack_from("<H", data, pos + 2)[0] ^ HEIGHT_XOR
        compressed = struct.unpack_from("<I", data, pos + 4)[0] ^ SIZE_XOR
        payload = pos + 8
        end = payload + compressed

        if width <= 0 or height <= 0:
            raise ValueError("{}: invalid dimensions at 0x{:X}".format(path, pos))
        if compressed <= 0 or end > len(data):
            raise ValueError("{}: invalid compressed length at 0x{:X}".format(path, pos))

        records.append({
            "header_offset": pos,
            "payload_offset": payload,
            "end_offset": end,
            "width": width,
            "height": height,
            "compressed_size": compressed,
        })
        pos = end

    if pos != len(data):
        raise ValueError("{}: shard has trailing bytes".format(path))
    if len(records) != expected_records:
        raise ValueError(
            "{}: expected {} records, found {}".format(
                path, expected_records, len(records)
            )
        )
    return records


def read_parent_rgba(
    path: Path,
    record: dict[str, int],
    expected_parent: dict[str, int],
) -> bytes:
    if record["width"] != expected_parent["width"]:
        raise ValueError("Parent width mismatch: {}".format(expected_parent["native_sprite_id"]))
    if record["height"] != expected_parent["height"]:
        raise ValueError("Parent height mismatch: {}".format(expected_parent["native_sprite_id"]))
    if record["compressed_size"] != expected_parent["compressed_size"]:
        raise ValueError("Parent compressed-size mismatch: {}".format(expected_parent["native_sprite_id"]))

    with path.open("rb") as handle:
        handle.seek(record["payload_offset"])
        compressed = handle.read(record["compressed_size"])
    if len(compressed) != record["compressed_size"]:
        raise ValueError("Short compressed read for native sprite {}".format(
            expected_parent["native_sprite_id"]
        ))

    try:
        rgba = zlib.decompress(compressed)
    except zlib.error as exc:
        raise ValueError(
            "ZLIB failure for native sprite {}: {}".format(
                expected_parent["native_sprite_id"], exc
            )
        ) from exc

    expected = record["width"] * record["height"] * 4
    if len(rgba) != expected:
        raise ValueError(
            "RGBA size mismatch for native sprite {}: {} != {}".format(
                expected_parent["native_sprite_id"], len(rgba), expected
            )
        )
    return rgba


def make_bottom_right_tile(
    rgba: bytes,
    width: int,
    height: int,
    tile_x_count: int,
    tile_y_count: int,
    tile_w: int,
    tile_h: int,
) -> bytes:
    """Return one 32x32 tile; tile_w=0,tile_h=0 denotes bottom-right."""
    canvas_width = tile_x_count * TILE_SIZE
    canvas_height = tile_y_count * TILE_SIZE
    pad_left = canvas_width - width
    pad_top = canvas_height - height

    grid_x = tile_x_count - 1 - tile_w
    grid_y = tile_y_count - 1 - tile_h
    canvas_x0 = grid_x * TILE_SIZE
    canvas_y0 = grid_y * TILE_SIZE

    out = bytearray(RGBA_BYTES)
    for y in range(TILE_SIZE):
        source_y = canvas_y0 + y - pad_top
        if source_y < 0 or source_y >= height:
            continue
        for x in range(TILE_SIZE):
            source_x = canvas_x0 + x - pad_left
            if source_x < 0 or source_x >= width:
                continue
            src = (source_y * width + source_x) * 4
            dst = (y * TILE_SIZE + x) * 4
            out[dst:dst + 4] = rgba[src:src + 4]
    return bytes(out)


def encode_rgba_runs(rgba: bytes) -> bytes | None:
    if len(rgba) != RGBA_BYTES:
        raise ValueError("A target SPR tile must be exactly {} RGBA bytes".format(RGBA_BYTES))

    output = bytearray()
    position = 0
    while position < TILE_PIXELS:
        transparent = 0
        while position < TILE_PIXELS and rgba[position * 4 + 3] == 0:
            transparent += 1
            position += 1

        colored_start = position
        while position < TILE_PIXELS and rgba[position * 4 + 3] != 0:
            position += 1
        colored = position - colored_start

        if transparent == 0 and colored == 0:
            raise ValueError("RLE encoder made no progress")
        output.extend(struct.pack("<HH", transparent, colored))
        if colored:
            start = colored_start * 4
            end = (colored_start + colored) * 4
            output.extend(rgba[start:end])

    if len(output) > 0xFFFF:
        raise ValueError("SPR pixel data exceeds the U16 byte-length field")
    if len(output) == 4 and output[0:4] == b"\x00\x04\x00\x00":
        return None
    return bytes(output)


def make_spr_record(rgba: bytes) -> bytes | None:
    data = encode_rgba_runs(rgba)
    if data is None:
        return None
    # The target reader skips this legacy RGB color key; alpha/RLE carries visibility.
    return b"\x00\x00\x00" + struct.pack("<H", len(data)) + data


def decode_rgba_runs(data: bytes) -> bytes:
    output = bytearray()
    cursor = 0
    while cursor + 4 <= len(data) and len(output) < RGBA_BYTES:
        transparent, colored = struct.unpack_from("<HH", data, cursor)
        cursor += 4

        current_pixels = len(output) // 4
        if current_pixels + transparent + colored > TILE_PIXELS:
            raise ValueError("RLE run exceeds the 32x32 target")
        output.extend(b"\x00" * (transparent * 4))

        colored_bytes = colored * 4
        if cursor + colored_bytes > len(data):
            raise ValueError("RLE colored run exceeds the record")
        output.extend(data[cursor:cursor + colored_bytes])
        cursor += colored_bytes

    if len(output) != RGBA_BYTES or cursor != len(data):
        raise ValueError("RLE record did not consume exactly 1,024 RGBA pixels")
    return bytes(output)


def normalize_rgba(rgba: bytes) -> bytes:
    out = bytearray(rgba)
    for offset in range(0, len(out), 4):
        if out[offset + 3] == 0:
            out[offset:offset + 4] = b"\x00\x00\x00\x00"
    return bytes(out)


def write_spr_file(
    path: Path,
    sprite_count: int,
    sprites: Iterable[tuple[int, bytes | None]],
    signature: int,
) -> dict[str, int]:
    if not 0 <= signature <= 0xFFFFFFFF:
        raise ValueError("SPR signature must fit U32")
    if not 0 <= sprite_count <= 0xFFFFFFFF:
        raise ValueError("SPR sprite count must fit U32")

    table_start = 8
    data_start = table_start + sprite_count * 4
    path.parent.mkdir(parents=True, exist_ok=True)

    records = blank = 0
    expected_id = 1
    with path.open("w+b") as handle:
        handle.write(struct.pack("<II", signature, sprite_count))
        handle.write(b"\x00" * (sprite_count * 4))
        if handle.tell() != data_start:
            raise RuntimeError("Unexpected SPR offset-table size")

        for sprite_id, rgba in sprites:
            if sprite_id != expected_id:
                raise ValueError(
                    "Sprite stream is not contiguous: got {}, expected {}".format(
                        sprite_id, expected_id
                    )
                )
            if rgba is not None:
                record = make_spr_record(rgba)
            else:
                record = None

            if record is None:
                blank += 1
            else:
                record_offset = handle.tell()
                if record_offset > 0xFFFFFFFF:
                    raise ValueError("SPR output exceeds U32 address space")
                handle.seek(table_start + (sprite_id - 1) * 4)
                handle.write(struct.pack("<I", record_offset))
                handle.seek(record_offset)
                handle.write(record)
                records += 1
            expected_id += 1

        if expected_id - 1 != sprite_count:
            raise ValueError(
                "Sprite stream ended at {}, expected {}".format(
                    expected_id - 1, sprite_count
                )
            )
        handle.flush()
        os.fsync(handle.fileno())

    return {
        "sprites": sprite_count,
        "records": records,
        "blank_sprites": blank,
        "file_size": path.stat().st_size,
        "data_start": data_start,
    }


def validate_spr_file(path: Path, expected_signature: int, expected_count: int) -> dict[str, int]:
    file_size = path.stat().st_size
    records = blank = 0
    table_end = 8 + expected_count * 4
    if file_size < table_end:
        raise ValueError("SPR is shorter than its header and offset table")

    with path.open("rb") as handle:
        header = handle.read(8)
        signature, count = struct.unpack("<II", header)
        if signature != expected_signature or count != expected_count:
            raise ValueError("SPR header mismatch")
        previous_end = table_end

        for sprite_id in range(1, count + 1):
            handle.seek(8 + (sprite_id - 1) * 4)
            raw = handle.read(4)
            if len(raw) != 4:
                raise ValueError("Truncated sprite offset table")
            offset = struct.unpack("<I", raw)[0]
            if offset == 0:
                blank += 1
                continue
            if offset < table_end or offset < previous_end or offset + 5 > file_size:
                raise ValueError("Invalid/overlapping sprite offset {}".format(offset))

            handle.seek(offset)
            header = handle.read(5)
            if len(header) != 5:
                raise ValueError("Truncated sprite record {}".format(sprite_id))
            pixel_size = struct.unpack_from("<H", header, 3)[0]
            payload = handle.read(pixel_size)
            if len(payload) != pixel_size:
                raise ValueError("Short pixel payload for sprite {}".format(sprite_id))
            try:
                decode_rgba_runs(payload)
            except ValueError as exc:
                raise ValueError(
                    "SPR RLE validation failed for sprite {} at offset {} "
                    "(pixel_size={}, payload_prefix={}): {}".format(
                        sprite_id,
                        offset,
                        pixel_size,
                        payload[:24].hex(),
                        exc,
                    )
                ) from exc
            previous_end = offset + 5 + pixel_size
            records += 1

    return {
        "sprites": expected_count,
        "records": records,
        "blank_sprites": blank,
        "file_size": file_size,
    }


def build_tiles(
    parents: list[dict[str, int]],
    source_dir: Path,
    shard_counts: list[int],
    sprite_map_writer: csv.DictWriter,
) -> Iterator[tuple[int, bytes]]:
    records_by_shard: dict[int, list[dict[str, int]]] = {}
    paths_by_shard: dict[int, Path] = {}
    for parent in parents:
        shard = parent["shard"]
        if shard not in records_by_shard:
            path = source_path(source_dir, shard)
            paths_by_shard[shard] = path
            records_by_shard[shard] = read_outer_shard(path, shard_counts[shard])

    next_sprite_id = 1
    for parent in parents:
        shard = parent["shard"]
        ordinal = parent["ordinal"]
        record = records_by_shard[shard][ordinal]
        source = read_parent_rgba(paths_by_shard[shard], record, parent)

        width = parent["width"]
        height = parent["height"]
        tiles_x = (width + TILE_SIZE - 1) // TILE_SIZE
        tiles_y = (height + TILE_SIZE - 1) // TILE_SIZE
        pad_left = tiles_x * TILE_SIZE - width
        pad_top = tiles_y * TILE_SIZE - height

        for tile_h in range(tiles_y):
            for tile_w in range(tiles_x):
                sprite_id = next_sprite_id
                rgba = make_bottom_right_tile(
                    source, width, height, tiles_x, tiles_y, tile_w, tile_h
                )
                sprite_map_writer.writerow({
                    "new_sprite_id": sprite_id,
                    "native_sprite_id": parent["native_sprite_id"],
                    "parent_shard": shard,
                    "parent_ordinal": ordinal,
                    "parent_width": width,
                    "parent_height": height,
                    "tile_w_from_bottom_right": tile_w,
                    "tile_h_from_bottom_right": tile_h,
                    "tile_grid_width": tiles_x,
                    "tile_grid_height": tiles_y,
                    "source_grid_x_from_left": tiles_x - 1 - tile_w,
                    "source_grid_y_from_top": tiles_y - 1 - tile_h,
                    "pad_left": pad_left,
                    "pad_top": pad_top,
                    "source_anchor": "bottom-right-provisional",
                })
                yield sprite_id, rgba
                next_sprite_id += 1


def self_test() -> dict[str, int]:
    def sample(seed: int, alpha_mode: int) -> bytes:
        out = bytearray(RGBA_BYTES)
        for pixel in range(TILE_PIXELS):
            offset = pixel * 4
            out[offset] = (pixel * 13 + seed) & 255
            out[offset + 1] = (pixel * 7 + seed * 3) & 255
            out[offset + 2] = (pixel * 5 + seed * 11) & 255
            if alpha_mode == 0:
                alpha = 255
            elif alpha_mode == 1:
                alpha = 0 if pixel % 2 else 128
            elif alpha_mode == 2:
                alpha = 0
            else:
                alpha = (pixel * 17 + seed) & 255
            out[offset + 3] = alpha
        return bytes(out)

    test_images = [
        sample(1, 0),
        sample(2, 1),
        sample(3, 2),
        sample(4, 3),
        None,
    ]
    with tempfile.TemporaryDirectory(prefix="pxg_spr_selftest_") as temp_dir:
        path = Path(temp_dir) / "selftest.spr"
        write_spr_file(
            path,
            len(test_images),
            ((index + 1, image) for index, image in enumerate(test_images)),
            0x1098,
        )
        stats = validate_spr_file(path, 0x1098, len(test_images))

        with path.open("rb") as handle:
            for sprite_id, expected in enumerate(test_images, start=1):
                handle.seek(8 + (sprite_id - 1) * 4)
                offset = struct.unpack("<I", handle.read(4))[0]
                expected_is_blank = (
                    expected is None or encode_rgba_runs(expected) is None
                )
                if expected_is_blank:
                    if offset != 0:
                        raise ValueError(
                            "Self-test blank sprite {} has nonzero offset".format(sprite_id)
                        )
                    continue
                if offset == 0:
                    raise ValueError(
                        "Self-test nonblank sprite {} has zero offset".format(sprite_id)
                    )
                handle.seek(offset)
                color_key = handle.read(3)
                size = struct.unpack("<H", handle.read(2))[0]
                decoded = decode_rgba_runs(handle.read(size))
                if decoded != normalize_rgba(expected):
                    raise ValueError("SPR RLE round-trip mismatch at id {}".format(sprite_id))
                if color_key != b"\x00\x00\x00":
                    raise ValueError("Unexpected self-test color key")

        # Validate source selection independently of repository binary assets.
        source_probe = Path(temp_dir) / "source_probe"
        source_probe.mkdir()
        compressed = zlib.compress(test_images[0])
        header = struct.pack(
            "<HHI",
            32 ^ WIDTH_XOR,
            32 ^ HEIGHT_XOR,
            len(compressed) ^ SIZE_XOR,
        )
        shard_prefix = b"\xA5\x5A\xC3\x3C"
        valid_source = source_probe / "things7_decrypted.spr"
        invalid_source = source_probe / "things7.spr"
        valid_source.write_bytes(shard_prefix + header + compressed)
        corrupted = bytes([compressed[0] ^ 0xFF]) + compressed[1:]
        invalid_source.write_bytes(shard_prefix + header + corrupted)
        if not is_decrypted_shard(valid_source):
            raise ValueError("Self-test rejected a valid ZLIB RGBA source shard")
        if is_decrypted_shard(invalid_source):
            raise ValueError("Self-test accepted a transformed/non-ZLIB source shard")
        if source_path(source_probe, 7) != valid_source:
            raise ValueError("Self-test source selector did not prefer the decrypted shard")

        stats["source_shard_validation"] = "PASS"
        stats["source_candidates_checked"] = 2
        return stats


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--refs", type=Path, default=REFS_DEFAULT)
    parser.add_argument("--shard-audit", type=Path, default=SHARD_AUDIT_DEFAULT)
    parser.add_argument("--source-dir", type=Path, default=SOURCE_DIR_DEFAULT)
    parser.add_argument("--out-dir", type=Path, default=OUTPUT_DIR_DEFAULT)
    parser.add_argument("--signature", default="0x57BBD603")
    parser.add_argument("--allow-new-counts", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        print(json.dumps(self_test(), indent=2))
        return 0

    signature = int(args.signature, 0)
    shard_counts, prefix = read_shard_audit(args.shard_audit)
    parents, tile_count = load_referenced_parents(args.refs, prefix)

    if not args.allow_new_counts:
        if len(parents) != EXPECTED_PARENT_COUNT:
            raise ValueError("Unexpected referenced parent count {}".format(len(parents)))
        if tile_count != EXPECTED_TILE_COUNT:
            raise ValueError("Unexpected output tile count {}".format(tile_count))

    parent_tile_map: dict[tuple[int, int], dict[str, object]] = {}
    next_tile_id = 1
    for parent in parents:
        tiles_x = (parent["width"] + TILE_SIZE - 1) // TILE_SIZE
        tiles_y = (parent["height"] + TILE_SIZE - 1) // TILE_SIZE
        parent_tile_map[(parent["shard"], parent["ordinal"])] = {
            "first_sprite_id": next_tile_id,
            "tiles_x": tiles_x,
            "tiles_y": tiles_y,
        }
        next_tile_id += tiles_x * tiles_y
    if next_tile_id - 1 != tile_count:
        raise ValueError("Parent tile-ID crosswalk count mismatch")

    reference_rows = read_csv(args.refs)
    if len(reference_rows) != EXPECTED_REF_ROWS:
        raise ValueError("Unexpected corrected KDAT reference row count")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    spr_path = args.out_dir / "things.spr"
    map_path = args.out_dir / "native_parent_to_redemption_tiles.csv"
    ref_map_path = args.out_dir / "kdat_reference_to_redemption_tiles.csv"
    report_path = args.out_dir / "spr_export_report.json"
    spr_tmp = spr_path.with_suffix(".spr.tmp")
    map_tmp = map_path.with_suffix(".csv.tmp")
    ref_map_tmp = ref_map_path.with_suffix(".csv.tmp")

    with map_tmp.open("w", encoding="utf-8", newline="") as map_handle:
        fields = [
            "new_sprite_id", "native_sprite_id", "parent_shard", "parent_ordinal",
            "parent_width", "parent_height", "tile_w_from_bottom_right",
            "tile_h_from_bottom_right", "tile_grid_width", "tile_grid_height",
            "source_grid_x_from_left", "source_grid_y_from_top", "pad_left",
            "pad_top", "source_anchor",
        ]
        map_writer = csv.DictWriter(map_handle, fieldnames=fields)
        map_writer.writeheader()
        sprite_stats = write_spr_file(
            spr_tmp,
            tile_count,
            build_tiles(parents, args.source_dir, shard_counts, map_writer),
            signature,
        )

    validated = validate_spr_file(spr_tmp, signature, tile_count)
    if sprite_stats["records"] != validated["records"]:
        raise ValueError("SPR writer/validator record counts disagree")

    reference_fields = list(reference_rows[0])
    extra_fields = [
        "output_parent_first_sprite_id",
        "output_parent_tiles_x",
        "output_parent_tiles_y",
        "output_tile_ids_bottom_right_order",
        "output_tile_count",
        "output_mapping_scope",
    ]
    with ref_map_tmp.open("w", encoding="utf-8", newline="") as ref_map_handle:
        ref_writer = csv.DictWriter(
            ref_map_handle, fieldnames=reference_fields + extra_fields
        )
        ref_writer.writeheader()
        for row in reference_rows:
            key = (int(row["parent_shard"]), int(row["parent_ordinal"]))
            assignment = parent_tile_map.get(key)
            if assignment is None:
                raise ValueError("No output tile assignment for KDAT parent {}".format(key))
            tiles_x = int(assignment["tiles_x"])
            tiles_y = int(assignment["tiles_y"])
            first_id = int(assignment["first_sprite_id"])
            tile_ids = [
                first_id + tile_h * tiles_x + tile_w
                for tile_h in range(tiles_y)
                for tile_w in range(tiles_x)
            ]
            output_row = dict(row)
            output_row.update({
                "output_parent_first_sprite_id": first_id,
                "output_parent_tiles_x": tiles_x,
                "output_parent_tiles_y": tiles_y,
                "output_tile_ids_bottom_right_order": ";".join(
                    str(value) for value in tile_ids
                ),
                "output_tile_count": len(tile_ids),
                "output_mapping_scope": "PARENT_TILES_ONLY_FRAME_COMPOSITION_PENDING",
            })
            ref_writer.writerow(output_row)

    os.replace(spr_tmp, spr_path)
    os.replace(map_tmp, map_path)
    os.replace(ref_map_tmp, ref_map_path)

    report = {
        "status": "PARTIAL_SPR_VALIDATED",
        "date": "2026-12-23",
        "format": "legacy 10.98 SPR, U32 sprite count/offsets, RGBA RLE",
        "source_dir": str(args.source_dir),
        "reference_manifest": str(args.refs),
        "native_parent_count": len(parents),
        "output_sprite_count": tile_count,
        "output_sprite_records": validated["records"],
        "blank_sprite_offsets": validated["blank_sprites"],
        "spr_signature": signature,
        "spr_file_size": validated["file_size"],
        "tile_size": TILE_SIZE,
        "source_anchor": "bottom-right-provisional",
        "source_shard_prefix_bytes": SHARD_PREFIX_SIZE,
        "source_first_record_offset": SHARD_PREFIX_SIZE,
        "alpha_channel_required": True,
        "game_feature_ids": {
            "GameSpritesU32": 18,
            "GameSpritesAlphaChannel": 56,
        },
        "map_csv": str(map_path),
        "kdat_reference_map_csv": str(ref_map_path),
        "kidx_semantics": (
            "Each KDAT reference resolves to its full outer SPR parent through the native "
            "(stream_index, outer_record_header_offset) mapping. KIDX aliases to the same "
            "parent share the same full parent image; the interior pointer delta is not a crop."
        ),
        "remaining_limit": (
            "This is a partial parent-tile atlas, not finalized ThingType frame sprites or DAT. "
            "It does not compose parent images using the native phase-fastest ThingType index "
            "order and signed A/B destination offsets, and it does not resolve all ThingType "
            "IDs/categories or low-KIDX object expansion. Mode 4 is confirmed as straight-alpha "
            "source-over; frame-buffer zero-fill and channel/alpha byte order still need validation. "
            "Bottom-right source alignment remains provisional for this diagnostic parent atlas."
        ),
    }
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("Referenced native parents: {}".format(len(parents)))
    print("Output sprite IDs: {}".format(tile_count))
    print("Nonblank RLE records: {}".format(validated["records"]))
    print("Blank sprite offsets: {}".format(validated["blank_sprites"]))
    print("SPR bytes: {}".format(validated["file_size"]))
    print("SPR: {}".format(spr_path))
    print("Parent tile map: {}".format(map_path))
    print("KDAT reference tile map: {}".format(ref_map_path))
    print("Report: {}".format(report_path))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print("[ERROR] {}".format(exc), file=sys.stderr)
        raise SystemExit(1)
