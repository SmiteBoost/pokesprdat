#!/usr/bin/env python3
"""Analyze the two u16 values stored beside each KDAT sprite KIDX reference.

Run from repository root:
    py pxg_analyze_kdat_frame_ab_fields.py

The native ThingType consumer passes A/B to blitter 0x23E870 as signed
horizontal/vertical destination offsets. This script summarizes the observed
KDAT value distribution; it does not validate the pixel blend or final SPR.
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEFAULT_GLOB = "pxg_kdat_kidx_reference_usage_part*.csv"
DEFAULT_OUTPUT_DIR = "Saidas"
DEFAULT_REPORT = "Saidas/pxg_kdat_frame_ab_field_analysis_20261222.md"


def read_rows(paths: list[Path]):
    expected = None
    for path in paths:
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ValueError("Missing CSV header: {}".format(path))
            if expected is None:
                expected = reader.fieldnames
            elif reader.fieldnames != expected:
                raise ValueError("CSV schema mismatch: {}".format(path))
            for row in reader:
                yield row


def write_csv(path: Path, rows: list[dict[str, object]], fields: list[str]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", default="Saidas")
    parser.add_argument("--input-glob", default=DEFAULT_GLOB)
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--report", default=DEFAULT_REPORT)
    parser.add_argument("--expected-rows", type=int, default=113646)
    args = parser.parse_args()

    input_dir = ROOT / args.input_dir
    paths = sorted(input_dir.glob(args.input_glob))
    if not paths:
        parser.error("No input CSV parts found in {}".format(input_dir))

    pair_counts: Counter[tuple[int, int]] = Counter()
    a_counts: Counter[int] = Counter()
    b_counts: Counter[int] = Counter()
    range_counts: Counter[str] = Counter()
    group_kind_counts: Counter[str] = Counter()
    object_counts: Counter[int] = Counter()
    samples: list[dict[str, object]] = []
    total = 0
    both_zero = 0
    both_nonzero = 0
    exactly_one_zero = 0
    invalid = 0
    min_a = 1 << 30
    min_b = 1 << 30
    max_a = -1
    max_b = -1

    for row in read_rows(paths):
        total += 1
        a = int(row["field_a"])
        b = int(row["field_b"])
        group_count = int(row["group_reference_count"])
        object_id = int(row["object_index"])
        if not (0 <= a <= 31 and 0 <= b <= 31):
            invalid += 1

        pair_counts[(a, b)] += 1
        a_counts[a] += 1
        b_counts[b] += 1
        range_counts[row["parent_pointer_range"]] += 1
        group_kind_counts["single" if group_count == 1 else "multi"] += 1
        object_counts[object_id] += 1

        if a == 0 and b == 0:
            both_zero += 1
        elif a != 0 and b != 0:
            both_nonzero += 1
        else:
            exactly_one_zero += 1

        min_a = min(min_a, a)
        max_a = max(max_a, a)
        min_b = min(min_b, b)
        max_b = max(max_b, b)

        if object_id in (838, 843):
            samples.append({
                "object_index": object_id,
                "kdat_record_index": row["kdat_record_index"],
                "group_marker_offset": row["group_marker_offset"],
                "group_reference_count": group_count,
                "reference_index": row["reference_index"],
                "kidx_index": row["kidx_index"],
                "field_a": a,
                "field_b": b,
                "parent_shard": row["parent_shard"],
                "parent_ordinal": row["parent_ordinal"],
                "parent_delta_payload": row["parent_delta_payload"],
                "parent_width": row["parent_width"],
                "parent_height": row["parent_height"],
                "parent_pointer_range": row["parent_pointer_range"],
            })

    if total == 0:
        raise ValueError("No reference rows were read")

    output_dir = ROOT / args.output_dir
    pair_path = output_dir / "pxg_kdat_frame_ab_pair_frequency_20261222.csv"
    hist_path = output_dir / "pxg_kdat_frame_ab_value_histogram_20261222.csv"
    sample_path = output_dir / "pxg_kdat_frame_ab_samples_20261222.csv"
    report_path = ROOT / args.report

    pair_rows = [
        {"field_a": a, "field_b": b, "occurrences": count}
        for (a, b), count in pair_counts.most_common()
    ]
    histogram_rows = [
        {"value": value, "field_a_occurrences": a_counts[value],
         "field_b_occurrences": b_counts[value]}
        for value in range(32)
    ]
    sample_rows = sorted(
        samples,
        key=lambda row: (
            int(row["object_index"]),
            int(row["group_marker_offset"]),
            int(row["reference_index"]),
        ),
    )

    write_csv(pair_path, pair_rows, ["field_a", "field_b", "occurrences"])
    write_csv(hist_path, histogram_rows, [
        "value", "field_a_occurrences", "field_b_occurrences"
    ])
    write_csv(sample_path, sample_rows, [
        "object_index", "kdat_record_index", "group_marker_offset",
        "group_reference_count", "reference_index", "kidx_index",
        "field_a", "field_b", "parent_shard", "parent_ordinal",
        "parent_delta_payload", "parent_width", "parent_height",
        "parent_pointer_range",
    ])

    top_pairs = pair_counts.most_common(20)
    lines = [
        "# KDAT reference fields A/B: value-domain analysis",
        "",
        "Date: 2026-12-22",
        "",
        "## Coverage",
        "",
        "- Input parts: {}".format(len(paths)),
        "- Reference rows: **{}**".format(total),
        "- Objects represented: **{}**".format(len(object_counts)),
        "- Distinct (A, B) pairs: **{}** of 1024 possible pairs in a 32x32 domain".format(
            len(pair_counts)
        ),
        "- Field A range: **{}..{}**".format(min_a, max_a),
        "- Field B range: **{}..{}**".format(min_b, max_b),
        "- Rows outside 0..31 in either field: **{}**".format(invalid),
        "- Both fields zero: **{}**".format(both_zero),
        "- Both fields nonzero: **{}**".format(both_nonzero),
        "- Exactly one field zero: **{}**".format(exactly_one_zero),
        "- Parent pointer locations: {}".format(dict(range_counts)),
        "- Single-reference rows: **{}**".format(group_kind_counts["single"]),
        "- Multi-reference rows: **{}**".format(group_kind_counts["multi"]),
        "",
        "## Most frequent pairs",
        "",
        "| A | B | Occurrences |",
        "|---:|---:|---:|",
    ]
    for (a, b), count in top_pairs:
        lines.append("| {} | {} | {} |".format(a, b, count))

    lines.extend([
        "",
        "## Interpretation",
        "",
        "Across all accepted references, both fields are always in the range 0..31. Native consumer 0x28DC40 passes the two U32 fields to blitter 0x23E870, which treats A as a signed horizontal destination offset and B as a signed vertical destination offset. Negative offsets skip source pixels; positive offsets move the destination origin; the source/destination rectangle is clipped to the ThingType canvas. These are not source crop coordinates.",
        "",
        "The outer parent width/height are independent of the destination canvas: example parent shard 27 / ordinal 8738 is 5x32, with accepted references (A,B)=(0,20) and (20,0). Values larger than parent dimensions are valid destination placements and should not be rejected as out-of-bounds crop origins. Geometry is reproduced by pxg_native_blit_geometry.py.",
        "",
        "Object 838 contributes {} accepted references; object 843 contributes {}. The sample CSV preserves every accepted reference in those two objects, together with its parent record and pointer delta.".format(
            object_counts.get(838, 0), object_counts.get(843, 0)
        ),
        "",
        "## Reproduction",
        "",
        "    py pxg_analyze_kdat_frame_ab_fields.py",
        "",
        "Outputs:",
        "- {}".format(pair_path.relative_to(ROOT).as_posix()),
        "- {}".format(hist_path.relative_to(ROOT).as_posix()),
        "- {}".format(sample_path.relative_to(ROOT).as_posix()),
        "- {}".format(report_path.relative_to(ROOT).as_posix()),
        "",
        "The script analyzes accepted group references only. It does not scan raw four-byte occurrences or claim that A/B semantics are fully decoded.",
        "",
    ])
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")

    print("Input parts: {}".format(len(paths)))
    print("Reference rows: {}".format(total))
    print("Distinct A/B pairs: {}".format(len(pair_counts)))
    print("A range: {}..{}".format(min_a, max_a))
    print("B range: {}..{}".format(min_b, max_b))
    print("Out-of-range rows: {}".format(invalid))
    print("Object 838 references: {}".format(object_counts.get(838, 0)))
    print("Object 843 references: {}".format(object_counts.get(843, 0)))
    print("Pair frequencies: {}".format(pair_path))
    print("Value histogram: {}".format(hist_path))
    print("Samples: {}".format(sample_path))
    print("Report: {}".format(report_path))

    if total != args.expected_rows or invalid:
        print("[WARNING] Expected row count or value domain mismatch")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
