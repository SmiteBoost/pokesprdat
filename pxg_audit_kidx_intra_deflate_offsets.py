#!/usr/bin/env python3
"""Audit what KIDX payload deltas mean inside compressed outer SPR records.

Each KIDX index is mapped to a parent outer record. This script checks the
full zlib payload, the decompressed prefix at the KIDX delta, and whether the
suffix beginning at that delta is itself a standalone zlib stream.
"""

from __future__ import annotations

import argparse
import csv
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def parse_int(value: str) -> int:
    return int(value, 0)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--links", default="Saidas/pxg_native_capture_kdat_links_20261222.csv")
    parser.add_argument("--mapping", default="Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv")
    parser.add_argument("--spr-dir", default="Saidas/pxg_sprite_decrypted")
    parser.add_argument("--out", default="Saidas/pxg_kidx_intra_deflate_offset_audit_20261222.csv")
    args = parser.parse_args()
    mapping = {row['kidx_index']: row for row in read_csv(ROOT / args.mapping)}
    links = read_csv(ROOT / args.links)
    shard_cache: dict[str, bytes] = {}
    parent_cache: dict[tuple[str, int], tuple[bytes, int, int, bytes]] = {}
    output_rows: list[dict[str, object]] = []
    missing_mapping = 0
    invalid_parents = 0
    for link in links:
        native_id = link["native_sprite_id"]
        refs = [value for value in link["kidx_reference_ids"].split(";") if value]
        for kidx_id in refs:
            row = mapping.get(kidx_id)
            if row is None:
                missing_mapping += 1
                continue
            shard = row["shard"]
            header_offset = parse_int(row["header_offset"])
            payload_offset = parse_int(row["payload_offset"])
            compressed_size = int(row["record_size"])
            delta = int(row["delta_payload"])
            key = (shard, header_offset)
            if shard not in shard_cache:
                spr_path = ROOT / args.spr_dir / f"things{shard}_decrypted.spr"
                shard_cache[shard] = spr_path.read_bytes()
            spr = shard_cache[shard]
            if key not in parent_cache:
                if header_offset < 0 or header_offset + 8 > len(spr):
                    invalid_parents += 1
                    continue
                enc_w, enc_h, enc_size = struct.unpack_from('<HHI', spr, header_offset)
                width = enc_w ^ 0xFACE
                height = enc_h ^ 0xFACE
                size = enc_size ^ 0xBABACA11
                if size != compressed_size or payload_offset != header_offset + 8:
                    invalid_parents += 1
                    continue
                payload = spr[payload_offset:payload_offset + size]
                if len(payload) != size:
                    invalid_parents += 1
                    continue
                try:
                    inflater = zlib.decompressobj()
                    rgba = inflater.decompress(payload) + inflater.flush()
                except zlib.error:
                    invalid_parents += 1
                    continue
                single_stream = inflater.eof and not inflater.unused_data and not inflater.unconsumed_tail
                parent_cache[key] = (payload, width, height, rgba)
                parent_cache[(shard, header_offset, 'single')] = (b'', int(single_stream), 0, b'')
            if key not in parent_cache:
                continue
            payload, width, height, rgba = parent_cache[key]
            single_stream = bool(parent_cache.get((shard, header_offset, 'single'), (b'', 0, 0, b''))[1])
            if delta < 0 or delta >= len(payload):
                prefix_output_bytes = -1
                suffix_is_zlib = False
            else:
                prefix_inflater = zlib.decompressobj()
                try:
                    prefix_output_bytes = len(prefix_inflater.decompress(payload[:delta]))
                except zlib.error:
                    prefix_output_bytes = -1
                try:
                    zlib.decompress(payload[delta:])
                    suffix_is_zlib = True
                except zlib.error:
                    suffix_is_zlib = False
            output_rows.append({
                "native_capture_id": native_id,
                "kidx_index": kidx_id,
                "shard": shard,
                "outer_record_ordinal": row["ordinal"],
                "header_offset": row["header_offset"],
                "payload_offset": row["payload_offset"],
                "kidx_delta_payload": delta,
                "outer_width": width,
                "outer_height": height,
                "compressed_bytes": len(payload),
                "decoded_rgba_bytes": len(rgba),
                "expected_rgba_bytes": width * height * 4,
                "rgba_size_matches_header": "yes" if len(rgba) == width * height * 4 else "no",
                "full_zlib_single_stream": "yes" if single_stream else "no",
                "prefix_output_bytes_at_kidx_delta": prefix_output_bytes,
                "prefix_output_mod4": prefix_output_bytes % 4 if prefix_output_bytes >= 0 else "",
                "suffix_is_standalone_zlib": "yes" if suffix_is_zlib else "no",
            })
    fields = list(output_rows[0]) if output_rows else []
    output = ROOT / args.out
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output_rows)
    print(f"KIDX references audited: {len(output_rows)}")
    print(f"Missing KIDX mappings: {missing_mapping}")
    print(f"Invalid parent records: {invalid_parents}")
    print(f"Output: {output}")
    return 0 if output_rows and not invalid_parents and not missing_mapping else 1


if __name__ == "__main__":
    raise SystemExit(main())
