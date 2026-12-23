#!/usr/bin/env python3
"""Find KDAT tagged, length-prefixed ASCII text fields.

Run from repository root:
    py pxg_scan_kdat_tagged_strings.py

Accepted layout:
    u16 tag 0x0090 | u16 code | u16 byte_length | ASCII | NUL
Only mapped object pointers with physical KDAT record mappings are scanned.
"""
from __future__ import annotations

import base64
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
POINTERS = ROOT / "Saidas/pxg_kidx_kdat_pointer_map.csv"
KDAT_JSONL = ROOT / "Saidas/pxg_kdat_record_dump/kdat_records.jsonl"
OCC_OUT = ROOT / "Saidas/pxg_kdat_tagged_strings_20261222.csv"
SUMMARY_OUT = ROOT / "Saidas/pxg_kdat_tagged_string_summary_20261222.csv"
REPORT_OUT = ROOT / "Saidas/pxg_kdat_tagged_strings_20261222.md"


def read_pointers(path: Path) -> list[dict[str, int]]:
    rows: list[dict[str, int]] = []
    # Only numeric columns are read: the historical strings column has
    # malformed quoting and is irrelevant to interval boundaries.
    for line in path.read_text(encoding="utf-8-sig").splitlines()[1:]:
        fields = line.split(",", 3)
        if len(fields) < 3 or not fields[2].strip():
            continue
        try:
            rows.append({
                "object": int(fields[0]),
                "start": int(fields[1]),
                "record": int(fields[2]),
            })
        except ValueError:
            continue
    rows.sort(key=lambda row: row["start"])
    starts = [row["start"] for row in rows]
    if len(starts) != len(set(starts)):
        raise ValueError("Duplicate mapped KDAT object offsets")
    return rows


def main() -> int:
    pointers = read_pointers(POINTERS)
    records = []
    with KDAT_JSONL.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                row = json.loads(line)
                records.append((
                    int(row["offset"]),
                    base64.b64decode(row["data_b64"]),
                ))
    if not records:
        raise ValueError("No KDAT records found")
    kdat_end = max(offset + len(blob) for offset, blob in records)
    kdat = bytearray(kdat_end)
    for offset, blob in records:
        kdat[offset:offset + len(blob)] = blob

    rows: list[dict[str, object]] = []
    candidates = tagged = printable = 0
    for index, pointer in enumerate(pointers):
        start = pointer["start"]
        end = pointers[index + 1]["start"] if index + 1 < len(pointers) else kdat_end
        for pos in range(start + 4, end - 3):
            length = int.from_bytes(kdat[pos:pos + 2], "little")
            if not 2 <= length <= 96 or pos + 2 + length >= end:
                continue
            candidates += 1
            if kdat[pos - 4:pos - 2] != b"\x90\x00":
                continue
            tagged += 1
            if kdat[pos + 2 + length] != 0:
                continue
            raw = kdat[pos + 2:pos + 2 + length]
            if any(byte < 0x20 or byte > 0x7E for byte in raw):
                continue
            text = raw.decode("ascii")
            if sum(ch.isalpha() for ch in text) < 3:
                continue
            printable += 1
            code = int.from_bytes(kdat[pos - 2:pos], "little")
            rows.append({
                "object_index": pointer["object"],
                "kdat_record_index": pointer["record"],
                "object_local_offset": pos - start,
                "absolute_offset": pos,
                "tag": "0x0090",
                "category_code": code,
                "category_code_hex": f"0x{code:04x}",
                "text_length": length,
                "label": text,
                "preceding_8_hex": bytes(kdat[max(start, pos - 8):pos]).hex(" "),
                "following_8_hex": bytes(kdat[pos + 3 + length:min(end, pos + 3 + length + 8)]).hex(" "),
            })

    summary: dict[str, dict[str, object]] = {}
    for row in rows:
        label = str(row["label"])
        if label not in summary:
            summary[label] = {
                "category_code": row["category_code"],
                "category_code_hex": row["category_code_hex"],
                "label": label,
                "occurrences": 0,
                "objects": set(),
                "records": set(),
                "example_object": row["object_index"],
                "example_record": row["kdat_record_index"],
                "example_offset": row["object_local_offset"],
                "preceding_8_hex": row["preceding_8_hex"],
            }
        item = summary[label]
        if int(item["category_code"]) != int(row["category_code"]):
            raise ValueError(f"Inconsistent code for label {label!r}")
        item["occurrences"] = int(item["occurrences"]) + 1
        item["objects"].add(row["object_index"])
        item["records"].add(row["kdat_record_index"])

    summary_rows = []
    for item in summary.values():
        summary_rows.append({
            key: len(value) if isinstance(value, set) else value
            for key, value in item.items()
        })
    summary_rows.sort(key=lambda row: (int(row["category_code"]), str(row["label"])))
    occurrence_fields = list(rows[0])
    summary_fields = [
        "category_code", "category_code_hex", "label", "occurrences",
        "objects", "records", "example_object", "example_record",
        "example_offset", "preceding_8_hex",
    ]

    def write(path: Path, fields: list[str], values: list[dict[str, object]]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(values)

    write(OCC_OUT, occurrence_fields, rows)
    write(SUMMARY_OUT, summary_fields, summary_rows)
    report = f"""# KDAT tagged text scan

Mapped object intervals: {len(pointers)}
Physical KDAT records: {len(records)}
KDAT absolute span: {kdat_end}
Candidate u16-length strings checked: {candidates}
Tag 0x0090 hits: {tagged}
Accepted printable tagged labels: {printable}
Unique labels: {len(summary_rows)}

Accepted structure:
u16 tag 0x0090 | u16 category code | u16 byte length | printable ASCII | NUL

The category code is a data field, not yet equated to an OTClient attribute ID.
See the occurrence and per-label summary CSVs.
"""
    REPORT_OUT.write_text(report, encoding="utf-8")
    print(f"Mapped object intervals: {len(pointers)}")
    print(f"Tagged strings: {len(rows)}")
    print(f"Unique labels: {len(summary_rows)}")
    print(f"Tag 0x0090 hits: {tagged}")
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
