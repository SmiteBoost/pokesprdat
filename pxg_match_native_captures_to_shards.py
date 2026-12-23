#!/usr/bin/env python3
"""Join 500 native sprite captures against all 45 saved SPR shard reports.

This uses compressed and decoded sizes as a candidate key. It is not a byte
identity check and does not decompress shard payloads.
Run from the repository root:
    py pxg_match_native_captures_to_shards.py
"""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NATIVE_REPORT = ROOT / "Saidas/pxg_sprite_correlate/decompression_report.json"
SHARD_REPORTS = [
    ROOT / f"Saidas/pxg_sprite_decrypted/things{i}_report.csv"
    for i in range(45)
]
OUTPUT = ROOT / "Saidas/pxg_native_capture_candidate_locations_20261222.csv"

FIELDS = [
    "call_id", "native_sprite_id", "compressed_size", "decoded_rgba_bytes",
    "candidate_count", "location_status", "dimension_status",
    "candidate_dimensions", "candidate_locations",
]


def main() -> int:
    with NATIVE_REPORT.open("r", encoding="utf-8") as handle:
        native = json.load(handle)["results"]

    index: dict[tuple[int, int], list[dict[str, object]]] = defaultdict(list)
    total_records = 0

    for shard, path in enumerate(SHARD_REPORTS):
        if not path.is_file():
            raise FileNotFoundError(path)
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                key = (int(row["compressed_size"]), int(row["decoded_size"]))
                index[key].append({
                    "shard": shard,
                    "ordinal": int(row["ordinal"]),
                    "header": row["header_offset"],
                    "width": int(row["width"]),
                    "height": int(row["height"]),
                })
                total_records += 1

    rows = []
    for capture in native:
        key = (int(capture["compressed_size"]), int(capture["decompressed_size"]))
        candidates = index.get(key, [])
        dimensions = sorted({
            f'{c["width"]}x{c["height"]}' for c in candidates
        })
        locations = [
            f'{c["shard"]}:{c["ordinal"]}:{c["header"]}:'
            f'{c["width"]}x{c["height"]}'
            for c in candidates
        ]
        rows.append({
            "call_id": capture["call_id"],
            "native_sprite_id": capture["sprite_id"],
            "compressed_size": capture["compressed_size"],
            "decoded_rgba_bytes": capture["decompressed_size"],
            "candidate_count": len(candidates),
            "location_status": (
                "UNIQUE_BY_SIZE_PAIR" if len(candidates) == 1
                else "AMBIGUOUS_BY_SIZE_PAIR" if candidates
                else "NO_MATCH"
            ),
            "dimension_status": (
                "UNIQUE_DIMENSIONS" if len(dimensions) == 1
                else "AMBIGUOUS_DIMENSIONS" if dimensions
                else "NO_DIMENSIONS"
            ),
            "candidate_dimensions": ";".join(dimensions),
            "candidate_locations": ";".join(locations),
        })

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    counts = Counter(row["candidate_count"] for row in rows)
    unique_locations = sum(row["location_status"] == "UNIQUE_BY_SIZE_PAIR" for row in rows)
    unique_dimensions = sum(row["dimension_status"] == "UNIQUE_DIMENSIONS" for row in rows)
    matched = sum(row["candidate_count"] > 0 for row in rows)

    print(f"Native captures: {len(rows)}")
    print(f"Shard records indexed: {total_records}")
    print(f"Captures with candidates: {matched}/{len(rows)}")
    print(f"Unique parent candidates by size pair: {unique_locations}")
    print(f"Unique dimensions: {unique_dimensions}")
    print(f"No candidate: {len(rows) - matched}")
    print(f"Candidate-count histogram: {dict(sorted(counts.items()))}")
    print(f"Output: {OUTPUT}")
    return 0 if matched == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
