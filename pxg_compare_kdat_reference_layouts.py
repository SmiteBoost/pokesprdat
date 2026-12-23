#!/usr/bin/env python3
"""Compare the validated u24 KDAT references with FF FF group references."""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEFAULT_U24 = "Saidas/pxg_kdat_sprite_reference_manifest_20261222.csv"
DEFAULT_GROUP_GLOB = "pxg_kdat_kidx_reference_usage_part*.csv"
DEFAULT_OUTPUT = "Saidas/pxg_kdat_reference_layout_overlap_20261222.csv"
DEFAULT_REPORT = "Saidas/pxg_kdat_reference_layout_comparison_20261222.md"


def read_csv(path: Path):
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--u24", default=DEFAULT_U24)
    parser.add_argument("--group-dir", default="Saidas")
    parser.add_argument("--group-glob", default=DEFAULT_GROUP_GLOB)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    parser.add_argument("--report", default=DEFAULT_REPORT)
    args = parser.parse_args()

    u24_rows = read_csv(ROOT / args.u24)
    group_paths = sorted((ROOT / args.group_dir).glob(args.group_glob))
    if not group_paths:
        parser.error("No group-reference CSV parts found")

    u24: dict[str, dict[str, object]] = {}
    for row in u24_rows:
        key = row["sprite_kidx_u24"]
        item = u24.setdefault(key, {
            "pairs": set(), "rows": 0, "objects": set(),
            "flags": set(), "ranges": set(),
        })
        item["pairs"].add((int(row["field_u16_a"]), int(row["field_u16_b"])))
        item["rows"] = int(item["rows"]) + 1
        item["objects"].add(row["object_index"])
        item["flags"].add(row["flags_byte"])
        delta = int(row["delta_payload"])
        size = int(row["outer_compressed_size"])
        item["ranges"].add(
            "COMPRESSED_PAYLOAD" if 0 <= delta < size
            else "OUTER_HEADER" if -8 <= delta < 0
            else "OUTSIDE_PARENT"
        )

    groups: dict[str, dict[str, object]] = {}
    group_rows = 0
    for path in group_paths:
        for row in read_csv(path):
            group_rows += 1
            key = row["kidx_index"]
            item = groups.setdefault(key, {
                "pairs": set(), "rows": 0, "objects": set(),
            })
            item["pairs"].add((int(row["field_a"]), int(row["field_b"])))
            item["rows"] = int(item["rows"]) + 1
            item["objects"].add(row["object_index"])

    counts: Counter[str] = Counter()
    overlap_rows = []
    for key in sorted(set(u24) & set(groups), key=int):
        u = u24[key]
        g = groups[key]
        upairs = u["pairs"]
        gpairs = g["pairs"]
        same = any(pair in gpairs for pair in upairs)
        reversed_match = any((b, a) in gpairs for a, b in upairs)
        if reversed_match and same:
            relationship = "BOTH_ORIENTATIONS"
        elif reversed_match:
            relationship = "REVERSED_ONLY"
        elif same:
            relationship = "SAME_ONLY"
        else:
            relationship = "NEITHER"
        counts[relationship] += 1
        overlap_rows.append({
            "kidx_index": key,
            "u24_rows": u["rows"],
            "u24_object_count": len(u["objects"]),
            "u24_pairs": ";".join(
                "{},{}".format(a, b) for a, b in sorted(upairs)
            ),
            "u32_group_rows": g["rows"],
            "u32_object_count": len(g["objects"]),
            "u32_group_pairs": ";".join(
                "{},{}".format(a, b) for a, b in sorted(gpairs)
            ),
            "same_orientation_match": "yes" if same else "no",
            "transposed_orientation_match": "yes" if reversed_match else "no",
            "relationship": relationship,
            "u24_pointer_ranges": ";".join(sorted(u["ranges"])),
        })

    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    fields = list(overlap_rows[0])
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(overlap_rows)

    union_count = len(set(u24) | set(groups))
    reversed_total = counts["REVERSED_ONLY"] + counts["BOTH_ORIENTATIONS"]
    pct = reversed_total / len(overlap_rows) * 100 if overlap_rows else 0
    report_lines = [
        "# Cross-format KDAT reference comparison: u24 and FF FF group layouts",
        "",
        "u24 rows: {}".format(len(u24_rows)),
        "u24 distinct KIDX indices: {}".format(len(u24)),
        "FF FF group rows: {}".format(group_rows),
        "FF FF group distinct KIDX indices: {}".format(len(groups)),
        "KIDX overlap: {}".format(len(overlap_rows)),
        "Combined distinct KIDX coverage: {}".format(union_count),
        "KIDX absent from both layouts: {}".format(291937 - union_count),
        "",
        "Overlap relationship counts: {}".format(dict(counts)),
        "Any transposed pair: {} ({:.2f}%)".format(reversed_total, pct),
        "",
        "The result compares all pair values associated with each shared KIDX index. A transposed match may occur in addition to a same-order match when one KIDX is reused by multiple groups or objects.",
        "",
        "The u24 layout stores A/B values in the 1..64 range in the current manifest; the FF FF group layout uses 0..31. Keep the raw values and layout-specific order until native reader behavior confirms semantics.",
    ]
    report = ROOT / args.report
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print("u24 rows: {}".format(len(u24_rows)))
    print("u24 unique KIDX: {}".format(len(u24)))
    print("FF FF rows: {}".format(group_rows))
    print("FF FF unique KIDX: {}".format(len(groups)))
    print("Overlap: {}".format(len(overlap_rows)))
    print("Relationship counts: {}".format(dict(counts)))
    print("Combined distinct KIDX: {}".format(union_count))
    print("Output: {}".format(output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
