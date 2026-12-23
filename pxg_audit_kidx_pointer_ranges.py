#!/usr/bin/env python3
"""Audit KIDX pointer locations relative to decrypted outer SPR records.

The map's delta_payload can be:
- negative but >= -8: inside the 8-byte outer record header;
- 0 <= delta < compressed_size: inside the compressed payload;
- otherwise: outside the mapped parent range.

This script does not assume that every pointer inside a payload is a sprite
boundary or a standalone compressed stream.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "Saidas" / "pxg_kidx_all_shards_analysis" / "all_shards_mapping.csv"
OUTPUT = ROOT / "Saidas" / "pxg_kidx_parent_pointer_ranges_20261222.csv"


def classify(delta: int, compressed_size: int) -> str:
    if -8 <= delta < 0:
        return "OUTER_HEADER"
    if 0 <= delta < compressed_size:
        return "COMPRESSED_PAYLOAD"
    return "OUTSIDE_PARENT"


def main() -> int:
    by_parent: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    total = 0
    statuses: Counter[str] = Counter()
    ranges: Counter[str] = Counter()
    delta_values: set[int] = set()
    min_delta: int | None = None
    max_delta: int | None = None

    with INPUT.open("r", newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            total += 1
            statuses[row["status"]] += 1
            if row["status"] != "MATCH":
                continue
            delta = int(row["delta_payload"])
            size = int(row["record_size"])
            range_name = classify(delta, size)
            ranges[range_name] += 1
            delta_values.add(delta)
            min_delta = delta if min_delta is None else min(min_delta, delta)
            max_delta = delta if max_delta is None else max(max_delta, delta)
            by_parent[(row["shard"], row["ordinal"])].append({
                **row,
                "pointer_range": range_name,
            })

    fields = [
        "shard", "ordinal", "header_offset", "width", "height",
        "record_size", "kidx_count", "in_payload_count",
        "header_pointer_count", "outside_parent_count", "range_status",
        "kidx_indices", "kidx_deltas",
    ]
    output_rows = []
    multiplicity: Counter[int] = Counter()
    parents_with_multiple = 0
    for (shard, ordinal), entries in sorted(
        by_parent.items(), key=lambda item: (int(item[0][0]), int(item[0][1]))
    ):
        entries.sort(key=lambda row: int(row["kidx_index"]))
        in_payload = [row for row in entries if row["pointer_range"] == "COMPRESSED_PAYLOAD"]
        in_header = [row for row in entries if row["pointer_range"] == "OUTER_HEADER"]
        outside = [row for row in entries if row["pointer_range"] == "OUTSIDE_PARENT"]
        multiplicity[len(entries)] += 1
        if len(entries) > 1:
            parents_with_multiple += 1

        if not outside and not in_header:
            range_status = "ALL_IN_PAYLOAD"
        elif not outside and in_header and in_payload:
            range_status = "MIXED_PAYLOAD_AND_HEADER"
        elif not outside and in_header and not in_payload:
            range_status = "ALL_IN_HEADER"
        else:
            range_status = "HAS_OUTSIDE_POINTERS"

        first = entries[0]
        output_rows.append({
            "shard": shard,
            "ordinal": ordinal,
            "header_offset": first["header_offset"],
            "width": first["width"],
            "height": first["height"],
            "record_size": first["record_size"],
            "kidx_count": len(entries),
            "in_payload_count": len(in_payload),
            "header_pointer_count": len(in_header),
            "outside_parent_count": len(outside),
            "range_status": range_status,
            "kidx_indices": ";".join(row["kidx_index"] for row in entries),
            "kidx_deltas": ";".join(row["delta_payload"] for row in entries),
        })

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output_rows)

    print("KIDX entries: {}".format(total))
    print("KIDX statuses: {}".format(dict(statuses)))
    print("Pointer range counts: {}".format(dict(ranges)))
    print("Unique parent records: {}".format(len(by_parent)))
    print("Parents with multiple KIDX indices: {}".format(parents_with_multiple))
    print("Parent KIDX multiplicity: {}".format(dict(sorted(multiplicity.items()))))
    print("Unique delta values: {}".format(len(delta_values)))
    print("Delta min/max: {} / {}".format(min_delta, max_delta))
    print("Parent summary: {}".format(OUTPUT))
    return 0 if statuses == Counter({"MATCH": total}) else 1


if __name__ == "__main__":
    raise SystemExit(main())
