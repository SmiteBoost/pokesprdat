#!/usr/bin/env python3
"""Verify the post-tag u16 field in all accepted PXG KDAT tagged strings."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "Saidas/pxg_kdat_tagged_strings_20261222.csv"
OUTPUT = ROOT / "Saidas/pxg_kdat_tagged_string_fields_corrected_20261222.csv"
REPORT = ROOT / "Saidas/pxg_kdat_tagged_string_field_audit_20261222.md"

FIELDS = [
    "object_index", "kdat_record_index", "object_local_offset", "absolute_offset",
    "tag_u16", "post_tag_u16", "text_length", "post_tag_minus_text_length",
    "label", "preceding_8_hex_raw", "following_8_hex",
]


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    output_rows = []
    labels: Counter[str] = Counter()
    post_values: Counter[int] = Counter()
    prefix_pairs: set[tuple[int, int]] = set()
    printable_prefix4 = 0
    printable_prefix8 = 0

    with SOURCE.open("r", newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            tag = int(row["tag_hex"], 16)
            post = int(row["category_code"])
            text_length = int(row["text_length"])
            label = row["label"]
            encoded = label.encode("ascii")

            if tag != 0x0090:
                raise ValueError("Unexpected tag at absolute offset {}".format(row["absolute_offset"]))
            if len(encoded) != text_length:
                raise ValueError("Text length mismatch at {}".format(row["absolute_offset"]))
            if post != text_length + 20:
                raise ValueError("Post-tag field is not text_length+20 at {}".format(row["absolute_offset"]))

            raw = bytes(int(value, 16) for value in row["preceding_8_hex"].split())
            if len(raw) != 8:
                raise ValueError("Expected eight context bytes")
            if all(32 <= value <= 126 for value in raw[:4]):
                printable_prefix4 += 1
            if all(32 <= value <= 126 for value in raw):
                printable_prefix8 += 1
            prefix_pairs.add((
                raw[0] | raw[1] << 8,
                raw[2] | raw[3] << 8,
            ))
            labels[label] += 1
            post_values[post] += 1
            output_rows.append({
                "object_index": row["object_index"],
                "kdat_record_index": row["kdat_record_index"],
                "object_local_offset": row["object_local_offset"],
                "absolute_offset": row["absolute_offset"],
                "tag_u16": "0x{:04x}".format(tag),
                "post_tag_u16": post,
                "text_length": text_length,
                "post_tag_minus_text_length": post - text_length,
                "label": label,
                "preceding_8_hex_raw": row["preceding_8_hex"],
                "following_8_hex": row["following_8_hex"],
            })

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(output_rows)

    report_lines = [
        "# KDAT tagged text marker: corrected field audit",
        "",
        "Accepted records: {}".format(len(output_rows)),
        "Distinct labels: {}".format(len(labels)),
        "Post-tag values: {}".format(dict(sorted(post_values.items()))),
        "All post-tag values equal text_length+20: yes",
        "Distinct preceding-context pairs if blindly decoded as u16/u16: {}".format(len(prefix_pairs)),
        "Rows with first four preceding bytes all printable ASCII: {}".format(printable_prefix4),
        "Rows with all eight preceding bytes printable ASCII: {}".format(printable_prefix8),
        "",
        "The old column named category_code is exactly text_length+20 in every",
        "accepted record. It is a length-derived field, not an independent",
        "category ID. The actual category-like value is the ASCII label.",
        "",
        "Preceding eight bytes remain raw context. Object 6 has a Utilities",
        "record preceded by 74 65 6d 2e 90 00 1d 00; the first four bytes are",
        "the ASCII tail 'tem.' from the previous text.",
    ]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(chr(10).join(report_lines) + chr(10), encoding="utf-8")

    print("Tagged records verified: {}".format(len(output_rows)))
    print("Post-tag value = text_length+20: {}".format(len(output_rows)))
    print("Distinct labels: {}".format(len(labels)))
    print("Output: {}".format(OUTPUT))
    print("Report: {}".format(REPORT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
