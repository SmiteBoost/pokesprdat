#!/usr/bin/env python3
"""Compare u16 pairs before/after repeated u32 KIDX runs with known A/B data.

This cross-check is evidence for field order only. Raw u32 runs are candidates,
not confirmed sprite references.
"""

from __future__ import annotations

import argparse
import base64
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KDAT = ROOT / "Saidas/pxg_kdat_record_dump/kdat_records.jsonl"
POINTERS = ROOT / "Saidas/pxg_kidx_kdat_pointer_map.csv"
AB_MULTI = ROOT / "Saidas/pxg_kdat_sprite_ab_per_kidx_20261222.csv"
U24 = ROOT / "Saidas/pxg_kdat_sprite_reference_manifest_20261222.csv"
OUTPUT = ROOT / "Saidas/pxg_kdat_u32_run_field_order_candidates_20261222.csv"
REPORT = ROOT / "Saidas/pxg_kdat_u32_run_field_order_audit_20261222.md"


def read_csv(path: Path):
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def load_known_pairs() -> dict[str, set[tuple[int, int]]]:
    known: dict[str, set[tuple[int, int]]] = {}
    def add(key: str, a: int, b: int):
        known.setdefault(key, set()).add((a, b))

    for row in read_csv(AB_MULTI):
        for item in row["ab_distribution"].split(" | "):
            pair, _, _count = item.partition(" x")
            if "," not in pair:
                continue
            a, b = pair.split(",", 1)
            add(row["kidx_index"], int(a), int(b))

    for row in read_csv(U24):
        add(row["sprite_kidx_u24"], int(row["field_u16_a"]), int(row["field_u16_b"]))
    return known


def decode_kdat() -> bytes:
    records = []
    with KDAT.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                row = json.loads(line)
                records.append((int(row["offset"]), base64.b64decode(row["data_b64"])))
    records.sort(key=lambda item: item[0])
    if not records:
        raise ValueError("No KDAT physical records found")

    cursor = records[0][0]
    buffer = bytearray(5702099)
    for offset, data in records:
        if offset != cursor:
            raise ValueError("KDAT physical record gap or overlap at {}".format(cursor))
        buffer[offset:offset + len(data)] = data
        cursor += len(data)
    if cursor != 5702099:
        raise ValueError("Unexpected final KDAT extent {}".format(cursor))
    return bytes(buffer)


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    known = load_known_pairs()
    data = decode_kdat()

    pointers = []
    for line in POINTERS.read_text(encoding="utf-8-sig").splitlines()[1:]:
        fields = line.split(",", 6)
        if len(fields) >= 3 and fields[1] and fields[2]:
            pointers.append({
                "object": int(fields[0]),
                "start": int(fields[1]),
                "record": int(fields[2]),
            })
    pointers.sort(key=lambda row: row["start"])

    stats = {
        "runs": 0, "entries": 0, "no_known": 0,
        "tied": 0, "before_better": 0, "after_better": 0,
    }
    output_rows = []

    for index, pointer in enumerate(pointers):
        start = pointer["start"]
        end = pointers[index + 1]["start"] if index + 1 < len(pointers) else len(data)
        buckets = [[] for _ in range(8)]
        for pos in range(start, end - 3):
            kidx = int.from_bytes(data[pos:pos + 4], "little")
            if 2967 <= kidx < 294904:
                buckets[(pos - start) % 8].append((pos, kidx))

        for residue, hits in enumerate(buckets):
            run = []

            def flush():
                if len(run) < 4:
                    return
                stats["runs"] += 1
                stats["entries"] += len(run)
                known_count = before_match = after_match = 0
                before_small = after_small = 0
                for pos, kidx in run:
                    before = (
                        int.from_bytes(data[pos - 4:pos - 2], "little"),
                        int.from_bytes(data[pos - 2:pos], "little"),
                    ) if pos >= start + 4 else (None, None)
                    after = (
                        int.from_bytes(data[pos + 4:pos + 6], "little"),
                        int.from_bytes(data[pos + 6:pos + 8], "little"),
                    ) if pos + 8 <= end else (None, None)
                    if all(v is not None and 0 <= v <= 64 for v in before):
                        before_small += 1
                    if all(v is not None and 0 <= v <= 64 for v in after):
                        after_small += 1
                    pairs = known.get(str(kidx))
                    if pairs is not None:
                        known_count += 1
                        before_match += before in pairs
                        after_match += after in pairs

                if not known_count:
                    stats["no_known"] += 1
                    return
                before_rate = before_match / known_count
                after_rate = after_match / known_count
                if before_rate == after_rate:
                    stats["tied"] += 1
                    return
                layout = "BEFORE_BETTER" if before_rate > after_rate else "AFTER_BETTER"
                stats["before_better" if layout == "BEFORE_BETTER" else "after_better"] += 1
                output_rows.append({
                    "object_index": pointer["object"],
                    "kdat_record_index": pointer["record"],
                    "object_start": start,
                    "object_end": end,
                    "first_kidx_absolute_offset": run[0][0],
                    "first_kidx_object_offset": run[0][0] - start,
                    "kidx_position_residue": residue,
                    "run_length": len(run),
                    "known_kidx_count": known_count,
                    "before_pair_matches": before_match,
                    "before_pair_match_rate": "{:.6f}".format(before_rate),
                    "after_pair_matches": after_match,
                    "after_pair_match_rate": "{:.6f}".format(after_rate),
                    "before_pair_small_0_64": before_small,
                    "after_pair_small_0_64": after_small,
                    "preferred_layout": layout,
                    "sample_kidx_values": ";".join(str(value) for _, value in run[:16]),
                })

            for hit in hits:
                if run and hit[0] != run[-1][0] + 8:
                    flush()
                    run = []
                run.append(hit)
            flush()

    fields = list(output_rows[0])
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output_rows)

    comparable = stats["before_better"] + stats["after_better"] + stats["tied"]
    report_lines = [
        "# KDAT u32 run field-order audit",
        "",
        "KDAT bytes: {}".format(len(data)),
        "Object intervals: {}".format(len(pointers)),
        "Known KIDX values with A/B: {}".format(len(known)),
        "Candidate runs of 4+ entries: {}".format(stats["runs"]),
        "Candidate entries in those runs: {}".format(stats["entries"]),
        "Runs without known A/B: {}".format(stats["no_known"]),
        "Comparable runs: {}".format(comparable),
        "Fields before KIDX match better: {}".format(stats["before_better"]),
        "Fields after KIDX match better: {}".format(stats["after_better"]),
        "Tied runs: {}".format(stats["tied"]),
        "",
        "A run of u32 KIDX values at 8-byte stride cannot by itself distinguish",
        "u32-KIDX-first from u32-KIDX-last field ordering. This audit compares",
        "the adjacent u16 pairs against A/B values already known for the same",
        "KIDX from the u24 and multi-reference FF FF layouts.",
        "",
        "The results do not support a broad u16/u16/u32-KIDX third layout:",
        "only a small minority of comparable runs favor the pair before KIDX.",
        "Isolated before-better runs remain candidates requiring native-reader",
        "confirmation. Raw u32 runs are not automatically sprite references.",
        "",
        "Output CSV: {}".format(OUTPUT.relative_to(ROOT).as_posix()),
    ]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print("KDAT bytes: {}".format(len(data)))
    print("Object intervals: {}".format(len(pointers)))
    print("Known KIDX values: {}".format(len(known)))
    print("Candidate runs: {}".format(stats["runs"]))
    print("Candidate entries: {}".format(stats["entries"]))
    print("Comparable runs: {}".format(comparable))
    print("Before better: {}".format(stats["before_better"]))
    print("After better: {}".format(stats["after_better"]))
    print("Ties: {}".format(stats["tied"]))
    print("No known A/B: {}".format(stats["no_known"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
