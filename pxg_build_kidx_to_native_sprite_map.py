#!/usr/bin/env python3
"""Resolve every PXG KIDX entry to its global native outer-sprite ID.

The resolver deliberately joins by (shard, outer record ordinal), never by
numeric equality between a KIDX index and a native sprite ID.

Run from repository root:
    py pxg_build_kidx_to_native_sprite_map.py
"""

from __future__ import annotations

import csv
import struct
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KIDX_MAP = ROOT / "Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv"
SHARD_AUDIT = ROOT / "Saidas/pxg_spr_full_validation_20261222.csv"
NATIVE_SAMPLES = ROOT / "Saidas/pxg_spr_global_id_mapping_20261222.csv"
OUTPUT = ROOT / "Saidas/pxg_kidx_to_native_sprite_map_20261223.csv"
REPORT = ROOT / "Saidas/pxg_kidx_to_native_sprite_map_20261223.md"

FIELDS = [
    "kidx_index", "native_sprite_id", "shard", "outer_ordinal",
    "outer_header_offset", "payload_offset", "delta_payload",
    "parent_compressed_size", "parent_width", "parent_height",
    "parent_pointer_range", "native_mapping_slot", "native_stream_index",
    "native_record_header_offset", "native_mapping_entry_hex",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> int:
    shard_rows = [
        row for row in read_csv(SHARD_AUDIT)
        if row.get("shard", "").isdigit()
    ]
    shard_rows.sort(key=lambda row: int(row["shard"]))
    if len(shard_rows) != 45:
        raise ValueError("Expected exactly 45 shard rows, got {}".format(len(shard_rows)))

    prefix = [0]
    for expected_shard, row in enumerate(shard_rows):
        shard = int(row["shard"])
        records = int(row["records"])
        if shard != expected_shard:
            raise ValueError("Missing or reordered shard {}".format(expected_shard))
        if row.get("status") != "PASS" or int(row["failed_checks"]) != 0:
            raise ValueError("Shard {} audit is not PASS".format(shard))
        prefix.append(prefix[-1] + records)

    if prefix[-1] != 294858:
        raise ValueError("Unexpected outer record total: {}".format(prefix[-1]))

    rows = [
        row for row in read_csv(KIDX_MAP)
        if row.get("status") == "MATCH"
    ]
    output = []
    parent_counts: Counter[tuple[int, int]] = Counter()
    pointer_ranges: Counter[str] = Counter()
    seen_kidx = set()

    for row in rows:
        kidx = int(row["kidx_index"])
        shard = int(row["shard"])
        ordinal = int(row["ordinal"])
        delta = int(row["delta_payload"])
        size = int(row["record_size"])
        width = int(row["width"])
        height = int(row["height"])
        header_offset = int(row["header_offset"], 0)

        if kidx <= 0:
            raise ValueError("Native SpriteManager uses KIDX-1; invalid KIDX {}".format(kidx))
        if not 0 <= header_offset <= 0xFFFFFFFF:
            raise ValueError("KIDX {} has non-U32 record header offset".format(kidx))

        if kidx in seen_kidx:
            raise ValueError("Duplicate KIDX index {}".format(kidx))
        seen_kidx.add(kidx)
        if not 0 <= shard < 45:
            raise ValueError("Invalid shard for KIDX {}".format(kidx))
        if not 0 <= ordinal < int(shard_rows[shard]["records"]):
            raise ValueError("Invalid outer ordinal for KIDX {}".format(kidx))

        if 0 <= delta < size:
            pointer_range = "COMPRESSED_PAYLOAD"
        elif -8 <= delta < 0:
            pointer_range = "OUTER_HEADER"
        else:
            raise ValueError(
                "KIDX {} points outside its parent record: delta={}, size={}".format(
                    kidx, delta, size
                )
            )

        native_id = 1 + prefix[shard] + ordinal
        parent_counts[(shard, ordinal)] += 1
        pointer_ranges[pointer_range] += 1
        output.append({
            "kidx_index": kidx,
            "native_sprite_id": native_id,
            "shard": shard,
            "outer_ordinal": ordinal,
            "outer_header_offset": row["header_offset"],
            "payload_offset": row["payload_offset"],
            "delta_payload": delta,
            "parent_compressed_size": size,
            "parent_width": width,
            "parent_height": height,
            "parent_pointer_range": pointer_range,
            "native_mapping_slot": kidx - 1,
            "native_stream_index": shard,
            "native_record_header_offset": header_offset,
            "native_mapping_entry_hex": struct.pack("<II", shard, header_offset).hex(),
        })

    output.sort(key=lambda row: int(row["kidx_index"]))
    if len(output) != 291937:
        raise ValueError("Expected 291937 mapped KIDX rows, got {}".format(len(output)))

    # Independent native-capture cross-check. These are direct byte-exact
    # native-to-outer-record samples, not KIDX numeric-ID comparisons.
    native_samples = read_csv(NATIVE_SAMPLES)
    mismatches = []
    for row in native_samples:
        shard = int(row["shard"])
        ordinal = int(row["record_ordinal"])
        expected = int(row["expected_native_sprite_id"])
        calculated = 1 + prefix[shard] + ordinal
        if calculated != expected:
            mismatches.append((expected, calculated, shard, ordinal))
    if len(native_samples) != 20 or mismatches:
        raise ValueError(
            "Native sample validation failed: samples={}, mismatches={}".format(
                len(native_samples), mismatches[:5]
            )
        )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(output)

    alias_histogram = Counter(parent_counts.values())
    multi_alias_parents = sum(
        count for aliases, count in alias_histogram.items() if aliases > 1
    )
    report = [
        "# Complete KIDX to native sprite ID resolver",
        "",
        "Date: 2026-12-23",
        "",
        "## Resolution rule",
        "",
        "A KIDX index is not itself a native sprite ID. Each KIDX maps to an outer SPR record by the exact (shard, ordinal) pair. The native sprite ID is then:",
        "",
        "`native_sprite_id = 1 + sum(record_count of all preceding shards) + outer_ordinal`",
        "",
        "This is an indirect join through the owning outer record, not a numeric KIDX/native-ID equality.",
        "",
        "## Validation",
        "",
        "- Shards: {}".format(len(shard_rows)),
        "- Outer SPR records: {}".format(prefix[-1]),
        "- Mapped KIDX rows: {}".format(len(output)),
        "- Distinct outer parents / resolved native IDs: {}".format(len(parent_counts)),
        "- KIDX rows pointing inside compressed payloads: {}".format(pointer_ranges["COMPRESSED_PAYLOAD"]),
        "- KIDX rows pointing into outer headers: {}".format(pointer_ranges["OUTER_HEADER"]),
        "- KIDX rows outside parent bounds: 0",
        "- Direct native-to-parent sample rows independently checked: {}".format(len(native_samples)),
        "- Native sample formula mismatches: 0",
        "",
        "## KIDX aliases per outer sprite",
        "",
        "A parent can have more than one KIDX entry. The complete distribution is:",
        "",
    ]
    for aliases, parents in sorted(alias_histogram.items()):
        report.append("- {} KIDX entr{}: {} outer sprites".format(
            aliases, "y" if aliases == 1 else "ies", parents
        ))
    report.extend([
        "",
        "- Outer sprites with multiple KIDX aliases: {}".format(multi_alias_parents),
        "- Extra alias rows beyond one per parent: {}".format(
            len(output) - len(parent_counts)
        ),
        "",
        "This is why a one-to-one KIDX-to-sprite assumption is incorrect. The resolver maps aliases to the same native sprite ID when they share the same outer parent.",
        "",
        "## Output",
        "",
        "- `{}`".format(OUTPUT.relative_to(ROOT).as_posix()),
        "",
        "## Native SpriteManager mapping layout",
        "",
        "The native fallback indexes its mapping vector at `KIDX - 1`. Each 8-byte entry is little-endian `<U32 stream_index, U32 outer_record_header_offset>`. The added columns `native_mapping_slot`, `native_stream_index`, `native_record_header_offset` and `native_mapping_entry_hex` encode this exact runtime layout. `stream_index` is the zero-based SPR shard index. The record offset is the outer record header, because the native consumer seeks there and immediately reads the outer SPR header.",
        "",
        "The raw KIDX pointer may lie inside the compressed payload, but the native cache normalizes it to the owning parent record header. It is not a crop coordinate.",
        "",
        "## Scope",
        "",
        "This resolves each mapped KIDX to the native SpriteManager stream/record entry and native sprite ID. The writer that initially creates the `-cached-spr` normalized offset cache from the raw KIDX table is still not identified. This does not yet decode the full KDAT attribute grammar or emit final Redemption frames/DAT.",
        "",
        "Reproduce with:",
        "",
        "    py pxg_build_kidx_to_native_sprite_map.py",
        "",
    ])
    REPORT.write_text("\n".join(report), encoding="utf-8")

    print("Outer SPR records: {}".format(prefix[-1]))
    print("Mapped KIDX rows: {}".format(len(output)))
    print("Distinct outer parents: {}".format(len(parent_counts)))
    print("Pointer ranges: {}".format(dict(pointer_ranges)))
    print("Native samples validated: {}".format(len(native_samples)))
    print("Alias histogram: {}".format(dict(sorted(alias_histogram.items()))))
    print("CSV: {}".format(OUTPUT))
    print("Report: {}".format(REPORT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
