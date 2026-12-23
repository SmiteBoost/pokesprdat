#!/usr/bin/env python3
"""Byte-exactly match native PXG capture streams to decrypted SPR payloads.

Also resolve KIDX entries by the verified outer parent record (shard,
ordinal). Never join a native sprite ID directly to a KIDX index.

Run from repository root: py pxg_match_native_captures_exact.py
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NATIVE_REPORT = ROOT / "Saidas/pxg_sprite_correlate/decompression_report.json"
REPORT_TEMPLATE = "Saidas/pxg_sprite_decrypted/things{shard}_report.csv"
DATA_TEMPLATE = "Saidas/pxg_sprite_decrypted/things{shard}_decrypted.spr"
CAPTURE_TEMPLATE = "Saidas/pxg_sprite_correlate/sprite_{call_id:06d}_id_{sprite_id}_after.bin"
KIDX_MAPPING = ROOT / "Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv"
OUTPUT = ROOT / "Saidas/pxg_native_capture_exact_matches_20261222.csv"
FIELDS = [
    "call_id", "native_sprite_id", "compressed_size", "decoded_rgba_bytes",
    "capture_file", "capture_length_ok", "rgba_output_ok",
    "size_candidate_count", "exact_match_count", "status", "exact_locations",
    "kidx_parent_entry_count", "kidx_indices_by_parent", "kidx_deltas_by_parent",
    "kidx_parent_links", "kidx_parent_link_status",
    "kidx_in_payload_count", "kidx_header_pointer_count", "kidx_outside_parent_count",
    "kidx_payload_pointer_ids", "kidx_header_pointer_ids", "kidx_outside_pointer_ids",
    "kidx_pointer_range_status",
]


def parse_int(value: str) -> int:
    return int(value, 0)


def load_kidx_by_parent() -> dict[tuple[int, int], list[dict[str, str]]]:
    by_parent: dict[tuple[int, int], list[dict[str, str]]] = defaultdict(list)
    with KIDX_MAPPING.open("r", encoding="utf-8-sig", newline="") as handle:
        for entry in csv.DictReader(handle):
            if entry.get("status") != "MATCH":
                continue
            key = (int(entry["shard"]), int(entry["ordinal"]))
            by_parent[key].append(entry)
    for entries in by_parent.values():
        entries.sort(key=lambda item: int(item["kidx_index"]))
    return by_parent


def main() -> int:
    with NATIVE_REPORT.open("r", encoding="utf-8") as handle:
        native = json.load(handle)["results"]

    kidx_by_parent = load_kidx_by_parent()
    by_size: dict[tuple[int, int], list[dict[str, object]]] = defaultdict(list)
    rows: dict[int, dict[str, object]] = {}
    missing_files = 0
    bad_capture_lengths = 0
    rgba_ok = 0
    rgba_bad = 0

    for capture in native:
        call_id = int(capture["call_id"])
        sprite_id = int(capture["sprite_id"])
        compressed = int(capture["compressed_size"])
        decoded = int(capture["decompressed_size"])
        capture_path = ROOT / CAPTURE_TEMPLATE.format(
            call_id=call_id, sprite_id=sprite_id
        )
        source = capture_path.read_bytes() if capture_path.is_file() else None
        if source is None:
            missing_files += 1
        elif len(source) != compressed:
            bad_capture_lengths += 1

        output_name = str(capture.get("output", "")).replace("\\", "/")
        output_path = ROOT / output_name if output_name else None
        output_ok = False
        if output_path and output_path.is_file():
            raw = output_path.read_bytes()
            output_ok = (
                len(raw) == decoded
                and hashlib.sha256(raw).hexdigest() == capture["sha256"]
            )
        if output_ok:
            rgba_ok += 1
        else:
            rgba_bad += 1

        row: dict[str, object] = {
            "call_id": call_id,
            "native_sprite_id": sprite_id,
            "compressed_size": compressed,
            "decoded_rgba_bytes": decoded,
            "capture_file": capture_path.relative_to(ROOT).as_posix(),
            "capture_length_ok": bool(source is not None and len(source) == compressed),
            "rgba_output_ok": output_ok,
            "size_candidate_count": 0,
            "matches": [],
            "source": source,
        }
        rows[call_id] = row
        by_size[(compressed, decoded)].append(row)

    size_candidates_checked = 0
    for shard in range(45):
        report_path = ROOT / REPORT_TEMPLATE.format(shard=shard)
        if not report_path.is_file():
            raise FileNotFoundError(report_path)
        shard_data = None
        with report_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            for record in reader:
                key = (int(record["compressed_size"]), int(record["decoded_size"]))
                possible = by_size.get(key)
                if not possible:
                    continue
                for row in possible:
                    row["size_candidate_count"] = int(row["size_candidate_count"]) + 1
                    size_candidates_checked += 1
                usable = [row for row in possible if row["source"] is not None]
                if not usable:
                    continue
                if shard_data is None:
                    data_path = ROOT / DATA_TEMPLATE.format(shard=shard)
                    if not data_path.is_file():
                        raise FileNotFoundError(data_path)
                    shard_data = data_path.read_bytes()
                payload_start = parse_int(record["header_offset"]) + 8
                payload_end = payload_start + key[0]
                if payload_start < 0 or payload_end > len(shard_data):
                    continue
                payload = memoryview(shard_data)[payload_start:payload_end]
                for row in usable:
                    source = row["source"]
                    if len(source) == key[0] and payload == source:
                        matches = row["matches"]
                        assert isinstance(matches, list)
                        matches.append({
                            "shard": shard,
                            "ordinal": int(record["ordinal"]),
                            "header": record["header_offset"],
                            "width": int(record["width"]),
                            "height": int(record["height"]),
                        })
        del shard_data

    output_rows = []
    unique_exact = 0
    multiple_exact = 0
    unmatched = 0
    exact_with_kidx = 0
    exact_without_kidx = 0
    for call_id in sorted(rows):
        row = rows[call_id]
        matches = row["matches"]
        assert isinstance(matches, list)
        if len(matches) == 1:
            unique_exact += 1
            status = "BYTE_EXACT_UNIQUE"
        elif len(matches) > 1:
            multiple_exact += 1
            status = "BYTE_EXACT_MULTIPLE"
        else:
            unmatched += 1
            status = "NO_BYTE_EXACT_MATCH"

        locations = []
        all_kidx_entries: list[dict[str, str]] = []
        for match in matches:
            shard = int(match["shard"])
            ordinal = int(match["ordinal"])
            locations.append(
                f'{shard}:{ordinal}:{match["header"]}:{match["width"]}x{match["height"]}'
            )
            all_kidx_entries.extend(kidx_by_parent.get((shard, ordinal), []))

        all_kidx_entries.sort(key=lambda item: (int(item["shard"]), int(item["ordinal"]), int(item["kidx_index"])))
        in_payload = [
            entry for entry in all_kidx_entries
            if 0 <= int(entry["delta_payload"]) < int(entry["record_size"])
        ]
        header_pointers = [
            entry for entry in all_kidx_entries
            if -8 <= int(entry["delta_payload"]) < 0
        ]
        outside_pointers = [
            entry for entry in all_kidx_entries
            if int(entry["delta_payload"]) < -8
            or int(entry["delta_payload"]) >= int(entry["record_size"])
        ]
        if not matches:
            pointer_range_status = "NO_EXACT_PARENT"
        elif not all_kidx_entries:
            pointer_range_status = "NO_KIDX_ENTRY"
        elif len(in_payload) == len(all_kidx_entries):
            pointer_range_status = "ALL_IN_PAYLOAD"
        elif in_payload and header_pointers and not outside_pointers:
            pointer_range_status = "MIXED_PAYLOAD_AND_HEADER"
        elif header_pointers and not in_payload and not outside_pointers:
            pointer_range_status = "ALL_IN_HEADER"
        else:
            pointer_range_status = "HAS_OUTSIDE_PARENT_POINTERS"

        kidx_entries = [
            f'{entry["kidx_index"]}@{entry["delta_payload"]}'
            for entry in all_kidx_entries
        ]
        parent_links = [
            f'{entry["shard"]}:{entry["ordinal"]}={entry["kidx_index"]}@{entry["delta_payload"]}'
            for entry in all_kidx_entries
        ]
        if not matches:
            link_status = "NO_EXACT_PARENT"
        elif all_kidx_entries:
            link_status = "EXACT_PARENT_HAS_KIDX_ENTRIES"
            exact_with_kidx += 1
        else:
            link_status = "EXACT_PARENT_HAS_NO_KIDX_ENTRY"
            exact_without_kidx += 1

        output_rows.append({
            "call_id": row["call_id"],
            "native_sprite_id": row["native_sprite_id"],
            "compressed_size": row["compressed_size"],
            "decoded_rgba_bytes": row["decoded_rgba_bytes"],
            "capture_file": row["capture_file"],
            "capture_length_ok": row["capture_length_ok"],
            "rgba_output_ok": row["rgba_output_ok"],
            "size_candidate_count": row["size_candidate_count"],
            "exact_match_count": len(matches),
            "status": status,
            "exact_locations": ";".join(locations),
            "kidx_parent_entry_count": len(all_kidx_entries),
            "kidx_indices_by_parent": ";".join(kidx_entries),
            "kidx_deltas_by_parent": ";".join(
                f'{entry["shard"]}:{entry["ordinal"]}={entry["delta_payload"]}'
                for entry in all_kidx_entries
            ),
            "kidx_parent_links": ";".join(parent_links),
            "kidx_parent_link_status": link_status,
            "kidx_in_payload_count": len(in_payload),
            "kidx_header_pointer_count": len(header_pointers),
            "kidx_outside_parent_count": len(outside_pointers),
            "kidx_payload_pointer_ids": ";".join(
                f'{entry["kidx_index"]}@{entry["delta_payload"]}'
                for entry in in_payload
            ),
            "kidx_header_pointer_ids": ";".join(
                f'{entry["kidx_index"]}@{entry["delta_payload"]}'
                for entry in header_pointers
            ),
            "kidx_outside_pointer_ids": ";".join(
                f'{entry["kidx_index"]}@{entry["delta_payload"]}'
                for entry in outside_pointers
            ),
            "kidx_pointer_range_status": pointer_range_status,
        })

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(output_rows)

    print(f"Native captures: {len(output_rows)}")
    print(f"Exact unique: {unique_exact}")
    print(f"Exact multiple: {multiple_exact}")
    print(f"No exact match: {unmatched}")
    print(f"Exact parents with KIDX entries: {exact_with_kidx}")
    print(f"Exact parents without KIDX entries: {exact_without_kidx}")
    print(f"KIDX pointers in payloads: {sum(int(row['kidx_in_payload_count']) for row in output_rows)}")
    print(f"KIDX pointers in outer headers: {sum(int(row['kidx_header_pointer_count']) for row in output_rows)}")
    print(f"KIDX pointers outside parent bounds: {sum(int(row['kidx_outside_parent_count']) for row in output_rows)}")
    print(f"Missing capture files: {missing_files}")
    print(f"Bad capture lengths: {bad_capture_lengths}")
    print(f"RGBA SHA256/length passed: {rgba_ok}")
    print(f"RGBA SHA256/length failed: {rgba_bad}")
    print(f"Size-pair candidates checked: {size_candidates_checked}")
    print(f"Output: {OUTPUT}")
    if missing_files or bad_capture_lengths or rgba_bad:
        return 1
    return 0 if unique_exact + multiple_exact > 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
