#!/usr/bin/env python3
"""Verify exact native capture matches and their parent-based KIDX links.

Run from repository root:
    py pxg_match_native_captures_exact.py
    py pxg_verify_native_spr_matches.py
"""

from __future__ import annotations

import argparse
import csv
import struct
import zlib
from collections import defaultdict
from pathlib import Path


DEFAULT_MANIFEST = "Saidas/pxg_native_capture_exact_matches_20261222.csv"
DEFAULT_MAPPING = "Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv"


def parse_int(value: str) -> int:
    return int(value, 0)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def load_mapping(path: Path) -> dict[tuple[str, str], list[dict[str, str]]]:
    result: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for entry in read_csv(path):
        if entry.get("status") != "MATCH":
            continue
        result[(entry["shard"], entry["ordinal"])].append(entry)
    for entries in result.values():
        entries.sort(key=lambda row: int(row["kidx_index"]))
    return result


def parse_locations(value: str) -> list[dict[str, object]]:
    locations = []
    for part in value.split(";"):
        if not part:
            continue
        shard_text, ordinal_text, header_text, dims = part.split(":", 3)
        width_text, height_text = dims.lower().split("x", 1)
        locations.append({
            "shard": shard_text,
            "ordinal": ordinal_text,
            "header": parse_int(header_text),
            "width": int(width_text),
            "height": int(height_text),
        })
    return locations


def verify(root: Path, manifest: Path, mapping_path: Path) -> int:
    mapping = load_mapping(mapping_path)
    total_rows = 0
    exact_rows = 0
    parents_checked = 0
    failures: list[tuple[str, str]] = []

    for row in read_csv(manifest):
        total_rows += 1
        sprite_id = row["native_sprite_id"]
        try:
            if row["status"] == "NO_BYTE_EXACT_MATCH":
                continue

            locations = parse_locations(row["exact_locations"])
            if not locations:
                raise ValueError("exact match status has no exact_locations")

            capture_path = root / row["capture_file"]
            captured = capture_path.read_bytes()
            compressed_size = int(row["compressed_size"])
            decoded_size = int(row["decoded_rgba_bytes"])
            if len(captured) != compressed_size:
                raise ValueError("capture byte length differs from manifest")

            expected_kidx = []
            for location in locations:
                shard = str(location["shard"])
                ordinal = str(location["ordinal"])
                header_offset = int(location["header"])
                width = int(location["width"])
                height = int(location["height"])
                shard_path = (
                    root / "Saidas" / "pxg_sprite_decrypted"
                    / ("things" + shard + "_decrypted.spr")
                )
                spr = shard_path.read_bytes()

                if header_offset < 0 or header_offset + 8 > len(spr):
                    raise ValueError("header outside shard " + shard)

                enc_width, enc_height, enc_size = struct.unpack_from(
                    "<HHI", spr, header_offset
                )
                stored_width = enc_width ^ 0xFACE
                stored_height = enc_height ^ 0xFACE
                stored_size = enc_size ^ 0xBABACA11
                if (stored_width, stored_height, stored_size) != (
                    width, height, compressed_size
                ):
                    raise ValueError("header mismatch at " + shard + ":" + ordinal)

                payload_start = header_offset + 8
                payload = spr[payload_start:payload_start + compressed_size]
                if len(payload) != compressed_size:
                    raise ValueError("truncated parent payload at " + shard + ":" + ordinal)
                if payload != captured:
                    raise ValueError("byte mismatch at " + shard + ":" + ordinal)

                try:
                    rgba = zlib.decompress(payload)
                except zlib.error as exc:
                    raise ValueError(
                        "zlib failure at " + shard + ":" + ordinal + ": " + str(exc)
                    ) from exc

                if len(rgba) != width * height * 4:
                    raise ValueError("RGBA size mismatch at " + shard + ":" + ordinal)
                if len(rgba) != decoded_size:
                    raise ValueError("decoded byte count differs at " + shard + ":" + ordinal)

                parents_checked += 1
                expected_kidx.extend(mapping.get((shard, ordinal), []))

            expected_kidx.sort(
                key=lambda item: (
                    int(item["shard"]),
                    int(item["ordinal"]),
                    int(item["kidx_index"])
                )
            )
            expected_links = ";".join(
                "{}:{}={}@{}".format(
                    item["shard"], item["ordinal"],
                    item["kidx_index"], item["delta_payload"]
                )
                for item in expected_kidx
            )
            if row.get("kidx_parent_links", "") != expected_links:
                raise ValueError("KIDX parent links differ from recomputed mapping")
            if int(row.get("kidx_parent_entry_count", "0")) != len(expected_kidx):
                raise ValueError("KIDX parent entry count mismatch")

            in_payload = [
                item for item in expected_kidx
                if 0 <= int(item["delta_payload"]) < int(item["record_size"])
            ]
            header_pointers = [
                item for item in expected_kidx
                if -8 <= int(item["delta_payload"]) < 0
            ]
            outside_pointers = [
                item for item in expected_kidx
                if int(item["delta_payload"]) < -8
                or int(item["delta_payload"]) >= int(item["record_size"])
            ]
            if not locations:
                range_status = "NO_EXACT_PARENT"
            elif not expected_kidx:
                range_status = "NO_KIDX_ENTRY"
            elif len(in_payload) == len(expected_kidx):
                range_status = "ALL_IN_PAYLOAD"
            elif in_payload and header_pointers and not outside_pointers:
                range_status = "MIXED_PAYLOAD_AND_HEADER"
            elif header_pointers and not in_payload and not outside_pointers:
                range_status = "ALL_IN_HEADER"
            else:
                range_status = "HAS_OUTSIDE_PARENT_POINTERS"

            expected_payload_ids = ";".join(
                "{}@{}".format(item["kidx_index"], item["delta_payload"])
                for item in in_payload
            )
            expected_header_ids = ";".join(
                "{}@{}".format(item["kidx_index"], item["delta_payload"])
                for item in header_pointers
            )
            expected_outside_ids = ";".join(
                "{}@{}".format(item["kidx_index"], item["delta_payload"])
                for item in outside_pointers
            )
            range_fields = (
                ("kidx_in_payload_count", len(in_payload)),
                ("kidx_header_pointer_count", len(header_pointers)),
                ("kidx_outside_parent_count", len(outside_pointers)),
            )
            for field, expected_count in range_fields:
                if int(row.get(field, "-1")) != expected_count:
                    raise ValueError(field + " mismatch")
            if row.get("kidx_payload_pointer_ids", "") != expected_payload_ids:
                raise ValueError("KIDX in-payload pointer list mismatch")
            if row.get("kidx_header_pointer_ids", "") != expected_header_ids:
                raise ValueError("KIDX header pointer list mismatch")
            if row.get("kidx_outside_pointer_ids", "") != expected_outside_ids:
                raise ValueError("KIDX outside pointer list mismatch")
            if row.get("kidx_pointer_range_status", "") != range_status:
                raise ValueError("KIDX pointer range status mismatch")

            exact_rows += 1
            print(
                "[OK] native {}: {} exact parent(s), {} KIDX entries".format(
                    sprite_id, len(locations), len(expected_kidx)
                )
            )
        except Exception as exc:
            failures.append((sprite_id, str(exc)))
            print("[FAIL] native {}: {}".format(sprite_id, exc))

    print()
    print("Manifest rows: {}".format(total_rows))
    print("Exact rows verified: {}".format(exact_rows))
    print("Exact parent payloads verified: {}".format(parents_checked))
    if failures:
        print("Failures:")
        for sprite_id, reason in failures:
            print("  {}: {}".format(sprite_id, reason))
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Repository root")
    parser.add_argument("--manifest", default=DEFAULT_MANIFEST)
    parser.add_argument("--mapping", default=DEFAULT_MAPPING)
    args = parser.parse_args()

    root = Path(args.root).resolve()
    manifest = (root / args.manifest).resolve()
    mapping = (root / args.mapping).resolve()
    if not manifest.is_file():
        parser.error("Manifest not found: " + str(manifest))
    if not mapping.is_file():
        parser.error("KIDX mapping not found: " + str(mapping))
    return verify(root, manifest, mapping)


if __name__ == "__main__":
    raise SystemExit(main())
