#!/usr/bin/env python3
"""Scan KDAT for 32-bit KIDX values and repeated 8-byte reference candidates.

Run from repository root:
    py pxg_scan_kdat_u32_sprite_refs.py

The scan is deliberately conservative about interpretation: it reports
valid KIDX-valued u32 fields and same-residue 8-byte-stride runs. A numeric
hit outside a repeated run is not asserted to be a sprite reference.
"""
from __future__ import annotations

import base64
import bisect
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KIDX_MAP = ROOT / "Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv"
POINTER_MAP = ROOT / "Saidas/pxg_kidx_kdat_pointer_map.csv"
KDAT_DUMP = ROOT / "Saidas/pxg_kdat_record_dump/kdat_records.jsonl"
OBJECT_OUT = ROOT / "Saidas/pxg_kdat_u32_ref_object_summary_20261222.csv"
RECORD_OUT = ROOT / "Saidas/pxg_kdat_u32_ref_record_summary_20261222.csv"
REPORT_OUT = ROOT / "Saidas/pxg_kdat_u32_ref_scan_summary_20261222.md"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> int:
    map_rows = read_csv(KIDX_MAP)
    valid_kidx = {
        int(row["kidx_index"])
        for row in map_rows
        if 2967 <= int(row["kidx_index"]) < 294904
        and row["status"] == "MATCH"
    }

    pointer_rows = read_csv(POINTER_MAP)
    starts = sorted(
        (int(row["decoded_offset"]), int(row["kidx_index"]), row.get("strings", ""))
        for row in pointer_rows
        if row.get("decoded_offset", "").strip()
    )
    start_offsets = [item[0] for item in starts]

    object_stats: dict[int, dict[str, object]] = {}
    record_rows: list[dict[str, object]] = []
    all_raw_ids: set[int] = set()
    all_run_ids: set[int] = set()
    records_scanned = 0
    total_bytes = 0
    raw_hits_total = 0
    raw_run2_total = 0
    object_run4_total = 0
    object_run8_total = 0

    with KDAT_DUMP.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            data = base64.b64decode(record["data_b64"])
            base_offset = int(record["offset"])
            records_scanned += 1
            total_bytes += len(data)

            # Partition possible u32 KIDX hits by absolute byte-position residue.
            by_residue: list[list[tuple[int, int, int | None]]] = [
                [] for _ in range(8)
            ]
            raw_hits = 0
            for pos in range(0, len(data) - 3):
                kidx = int.from_bytes(data[pos:pos + 4], "little")
                if kidx not in valid_kidx:
                    continue
                owner_pos = bisect.bisect_right(start_offsets, base_offset + pos) - 1
                owner = starts[owner_pos] if owner_pos >= 0 else None
                owner_id = owner[1] if owner else None
                by_residue[pos % 8].append((pos, kidx, owner_id))
                raw_hits += 1
                all_raw_ids.add(kidx)

            record_stat = {
                "record": int(record["index"]),
                "record_size": len(data),
                "raw_u32_hits": raw_hits,
                "run_entries_2plus": 0,
                "run_entries_4plus": 0,
                "run_entries_8plus": 0,
                "run_count_4plus": 0,
                "unique_kidx_in_runs": set(),
            }
            per_object: dict[int, dict[str, object]] = defaultdict(
                lambda: {
                    "entries2": 0, "entries4": 0, "entries8": 0,
                    "runs4": 0, "max_run": 0, "unique": set(),
                    "records": set(), "strings": "",
                }
            )

            for hits in by_residue:
                run: list[tuple[int, int, int | None]] = []

                def flush_run() -> None:
                    nonlocal raw_run2_total, object_run4_total, object_run8_total
                    if len(run) < 2:
                        return
                    record_stat["run_entries_2plus"] += len(run)
                    raw_run2_total += len(run)
                    for _, kidx, _ in run:
                        record_stat["unique_kidx_in_runs"].add(kidx)
                        all_run_ids.add(kidx)

                    segment: list[tuple[int, int, int | None]] = []

                    def flush_segment() -> None:
                        nonlocal object_run4_total, object_run8_total
                        if len(segment) >= 2 and segment[0][2] is not None:
                            owner_id = int(segment[0][2])
                            stat = per_object[owner_id]
                            stat["entries2"] += len(segment)
                            stat["max_run"] = max(int(stat["max_run"]), len(segment))
                            stat["records"].add(int(record["index"]))
                            for _, kidx, _ in segment:
                                stat["unique"].add(kidx)
                            if len(segment) >= 4:
                                stat["entries4"] += len(segment)
                                stat["runs4"] += 1
                                record_stat["run_entries_4plus"] += len(segment)
                                record_stat["run_count_4plus"] += 1
                                object_run4_total += len(segment)
                            if len(segment) >= 8:
                                stat["entries8"] += len(segment)
                                record_stat["run_entries_8plus"] += len(segment)
                                object_run8_total += len(segment)
                        segment.clear()

                    for item in run:
                        if segment and item[2] != segment[0][2]:
                            flush_segment()
                        segment.append(item)
                    flush_segment()
                    run.clear()

                for hit in hits:
                    if run and hit[0] != run[-1][0] + 8:
                        flush_run()
                    run.append(hit)
                flush_run()

            for owner_id, stat in per_object.items():
                # The object index is stable; fetch the matching pointer string.
                if owner_id not in object_stats:
                    object_stats[owner_id] = {
                        "object_index": owner_id,
                        "object_string_sample": "",
                        "run_entries_2plus": 0,
                        "run_entries_4plus": 0,
                        "run_entries_8plus": 0,
                        "run_count_4plus": 0,
                        "max_run_length": 0,
                        "unique_kidx": set(),
                        "physical_records": set(),
                    }
                total = object_stats[owner_id]
                total["run_entries_2plus"] += int(stat["entries2"])
                total["run_entries_4plus"] += int(stat["entries4"])
                total["run_entries_8plus"] += int(stat["entries8"])
                total["run_count_4plus"] += int(stat["runs4"])
                total["max_run_length"] = max(
                    int(total["max_run_length"]), int(stat["max_run"])
                )
                total["unique_kidx"].update(stat["unique"])
                total["physical_records"].update(stat["records"])

            record_stat["unique_kidx_in_runs"] = len(record_stat["unique_kidx_in_runs"])
            record_rows.append(record_stat)

    # Add display strings from the object pointer map.
    string_by_object = {item[1]: item[2] for item in starts}
    object_rows = []
    for owner_id, stat in object_stats.items():
        raw_strings = string_by_object.get(owner_id, "").replace('"', "")
        labels = []
        for token in raw_strings.split(" | "):
            if token and token not in labels:
                labels.append(token)
        object_rows.append({
            "object_index": owner_id,
            "object_string_sample": " | ".join(labels[:5])[:140],
            "run_entries_2plus": stat["run_entries_2plus"],
            "run_entries_4plus": stat["run_entries_4plus"],
            "run_entries_8plus": stat["run_entries_8plus"],
            "run_count_4plus": stat["run_count_4plus"],
            "max_run_length": stat["max_run_length"],
            "unique_kidx_in_runs": len(stat["unique_kidx"]),
            "physical_records_covered": len(stat["physical_records"]),
        })
    object_rows.sort(key=lambda row: int(row["run_entries_4plus"]), reverse=True)
    record_rows.sort(key=lambda row: int(row["record"]))

    object_fields = [
        "object_index", "object_string_sample", "run_entries_2plus",
        "run_entries_4plus", "run_entries_8plus", "run_count_4plus",
        "max_run_length", "unique_kidx_in_runs", "physical_records_covered",
    ]
    record_fields = [
        "record", "record_size", "raw_u32_hits", "run_entries_2plus",
        "run_entries_4plus", "run_entries_8plus", "run_count_4plus",
        "unique_kidx_in_runs",
    ]

    def write_rows(path: Path, fields: list[str], rows: list[dict[str, object]]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=fields)
            writer.writeheader()
            for row in rows:
                writer.writerow({
                    key: len(value) if isinstance(value, set) else value
                    for key, value in row.items()
                })

    write_rows(OBJECT_OUT, object_fields, object_rows)
    write_rows(RECORD_OUT, record_fields, record_rows)

    object4 = sum(int(row["run_entries_4plus"]) for row in object_rows)
    object8 = sum(int(row["run_entries_8plus"]) for row in object_rows)
    objects4 = sum(int(row["run_entries_4plus"]) > 0 for row in object_rows)
    report = f"""# KDAT u32 sprite-reference scan

Records scanned: {records_scanned}
KDAT bytes scanned: {total_bytes}
Valid sprite KIDX indices: {len(valid_kidx)}
Raw u32 KIDX-valued hits: {raw_hits_total}
Distinct KIDX indices found in raw hits: {len(all_raw_ids)}
Entries in any same-residue 8-byte run (length >=2): {raw_run2_total}
Entries in object-assigned 8-byte runs of length >=4: {object4}
Entries in object-assigned 8-byte runs of length >=8: {object8}
Distinct KIDX indices observed in runs: {len(all_run_ids)}
Objects with any >=2 run: {len(object_rows)}
Objects with >=4 runs: {objects4}

The output is a candidate inventory. A KIDX-valued 32-bit integer by itself is
not a confirmed sprite reference; repeated 8-byte-stride structure is the
stronger indicator. Object ownership uses the nearest preceding KDAT object
pointer's absolute decoded offset.
"""
    REPORT_OUT.write_text(report, encoding="utf-8")

    print(f"Records scanned: {records_scanned}")
    print(f"KDAT bytes: {total_bytes}")
    print(f"Raw u32 hits: {raw_hits_total}")
    print(f"Distinct raw KIDX values: {len(all_raw_ids)}")
    print(f"8-byte run entries >=2: {raw_run2_total}")
    print(f"Object-assigned entries >=4: {object4}")
    print(f"Object-assigned entries >=8: {object8}")
    print(f"Objects with runs: {len(object_rows)}")
    print(f"Objects with >=4 runs: {objects4}")
    print(f"Output: {OBJECT_OUT}")
    print(f"Output: {RECORD_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
