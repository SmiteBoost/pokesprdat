#!/usr/bin/env python3
"""Export fragment-aware joins between native ThingType parser intervals and KDAT ranges."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_PARSER = ROOT / "Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv"
DEFAULT_RECORDS = ROOT / "Saidas/pxg_kdat_record_dump/kdat_records.csv"
DEFAULT_SEGMENTS = ROOT / "Saidas/pxg_kdat_object_segments.csv"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_parser_kdat_fragment_export_20261225"


def load_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def parser_intervals(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    result = []
    for row in rows:
        try:
            start = int(row["kdat_offset_start"])
            end = int(row["kdat_offset_end"])
            sequence = int(row["sequence"])
            thingtype_id = int(row["thingtype_id"])
        except (KeyError, TypeError, ValueError):
            continue
        if end <= start:
            raise ValueError(f"Invalid parser interval for sequence {sequence}: {start}..{end}")
        result.append({
            "sequence": sequence,
            "category": row.get("thingtype_category", ""),
            "thingtype_id": thingtype_id,
            "start": start,
            "end": end,
            "length": end - start,
        })
    return sorted(result, key=lambda item: item["sequence"])


def record_ranges(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    result = []
    for row in rows:
        try:
            start = int(row["offset"])
            end = int(row["end"])
            index = int(row["index"])
        except (KeyError, TypeError, ValueError):
            continue
        if end <= start:
            raise ValueError(f"Invalid KDAT record {index}: {start}..{end}")
        result.append({"index": index, "start": start, "end": end})
    return sorted(result, key=lambda item: (item["start"], item["end"], item["index"]))


def segment_ranges(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    result = []
    for row in rows:
        try:
            record_offset = int(row["kdat_record_offset"])
            local_start = int(row["local_start"])
            local_end = int(row["local_end"])
            object_index = int(row["kidx_object_index"])
            record_index = int(row["kdat_record_index"])
        except (KeyError, TypeError, ValueError):
            continue
        start = record_offset + local_start
        end = record_offset + local_end
        if end <= start:
            raise ValueError(f"Invalid object segment {object_index}: {start}..{end}")
        result.append({
            "object_index": object_index,
            "record_index": record_index,
            "start": start,
            "end": end,
        })
    return sorted(result, key=lambda item: (item["start"], item["end"], item["object_index"]))


def intersecting_fragments(
    parsers: list[dict[str, Any]], ranges: list[dict[str, Any]], kind: str
) -> list[dict[str, Any]]:
    output = []
    for parser in parsers:
        for source in ranges:
            start = max(parser["start"], source["start"])
            end = min(parser["end"], source["end"])
            if start >= end:
                continue
            row = {
                "sequence": parser["sequence"],
                "category": parser["category"],
                "thingtype_id": parser["thingtype_id"],
                "parser_start": parser["start"],
                "parser_end": parser["end"],
                "parser_length": parser["length"],
                "fragment_start": start,
                "fragment_end": end,
                "fragment_length": end - start,
                "fragment_offset_in_parser": start - parser["start"],
            }
            if kind == "record":
                row.update({
                    "record_index": source["index"],
                    "record_start": source["start"],
                    "record_end": source["end"],
                    "fragment_offset_in_record": start - source["start"],
                })
            elif kind == "segment":
                row.update({
                    "kidx_object_index": source["object_index"],
                    "kdat_record_index": source["record_index"],
                    "segment_start": source["start"],
                    "segment_end": source["end"],
                    "fragment_offset_in_segment": start - source["start"],
                })
            else:
                raise ValueError(f"Unknown range kind: {kind}")
            output.append(row)
    return sorted(output, key=lambda row: (row["sequence"], row["fragment_start"], row.get("record_index", row.get("kidx_object_index", -1))))


def merged_coverage_length(start: int, end: int, fragments: list[dict[str, Any]]) -> int:
    intervals = sorted(
        (max(start, row["fragment_start"]), min(end, row["fragment_end"]))
        for row in fragments
        if row["fragment_start"] < end and row["fragment_end"] > start
    )
    total = 0
    cursor = start
    for left, right in intervals:
        if right <= cursor:
            continue
        total += right - max(left, cursor)
        cursor = right
    return total


def uncovered_fragments(
    parsers: list[dict[str, Any]], fragments: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Return every uncovered byte interval inside each parser interval."""
    by_sequence: dict[int, list[dict[str, Any]]] = {}
    for fragment in fragments:
        by_sequence.setdefault(fragment["sequence"], []).append(fragment)

    gaps: list[dict[str, Any]] = []
    for parser in parsers:
        rows = sorted(
            by_sequence.get(parser["sequence"], []),
            key=lambda row: (row["fragment_start"], row["fragment_end"]),
        )
        cursor = parser["start"]
        for row in rows:
            left = max(parser["start"], row["fragment_start"])
            right = min(parser["end"], row["fragment_end"])
            if right <= cursor:
                continue
            if left > cursor:
                gaps.append({
                    "sequence": parser["sequence"],
                    "category": parser["category"],
                    "thingtype_id": parser["thingtype_id"],
                    "parser_start": parser["start"],
                    "parser_end": parser["end"],
                    "gap_start": cursor,
                    "gap_end": left,
                    "gap_length": left - cursor,
                })
            cursor = max(cursor, right)
        if cursor < parser["end"]:
            gaps.append({
                "sequence": parser["sequence"],
                "category": parser["category"],
                "thingtype_id": parser["thingtype_id"],
                "parser_start": parser["start"],
                "parser_end": parser["end"],
                "gap_start": cursor,
                "gap_end": parser["end"],
                "gap_length": parser["end"] - cursor,
            })
    return gaps


def summarize(
    parsers: list[dict[str, Any]],
    fragments: list[dict[str, Any]],
    source_key: str,
) -> dict[str, Any]:
    by_sequence: dict[int, list[dict[str, Any]]] = {}
    for fragment in fragments:
        by_sequence.setdefault(fragment["sequence"], []).append(fragment)
    counts: Counter[str] = Counter()
    crossing = 0
    uncovered_bytes = 0
    for parser in parsers:
        rows = by_sequence.get(parser["sequence"], [])
        coverage = merged_coverage_length(parser["start"], parser["end"], rows)
        uncovered = parser["length"] - coverage
        uncovered_bytes += uncovered
        full_containments = sum(
            1
            for row in rows
            if (
                row.get("record_start", row.get("segment_start")) <= parser["start"]
                and parser["end"] <= row.get("record_end", row.get("segment_end"))
            )
        )
        if full_containments == 1:
            status = "unique_full_containment"
        elif coverage:
            status = "partial_overlap"
        else:
            status = "outside_known_segments" if source_key == "segment" else "uncovered_by_records"
        counts[status] += 1
        if len(rows) > 1:
            crossing += 1
    return {
        "parser_interval_count": len(parsers),
        "fragment_count": len(fragments),
        "intervals_with_multiple_fragments": crossing,
        "uncovered_parser_bytes": uncovered_bytes,
        "status_counts": dict(sorted(counts.items())),
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def self_test() -> None:
    parsers = [{
        "sequence": 10, "category": "Item", "thingtype_id": 109,
        "start": 1105, "end": 1200, "length": 95,
    }]
    records = [
        {"index": 2, "start": 235, "end": 1131},
        {"index": 3, "start": 1131, "end": 1830},
    ]
    segments = [{"object_index": 3, "record_index": 3, "start": 1156, "end": 1830}]
    record_fragments = intersecting_fragments(parsers, records, "record")
    segment_fragments = intersecting_fragments(parsers, segments, "segment")
    assert [row["fragment_length"] for row in record_fragments] == [26, 69]
    assert [row["record_index"] for row in record_fragments] == [2, 3]
    assert [row["fragment_length"] for row in segment_fragments] == [44]
    assert summarize(parsers, record_fragments, "record")["status_counts"] == {
        "partial_overlap": 1
    }
    assert summarize(parsers, segment_fragments, "segment")["status_counts"] == {
        "partial_overlap": 1
    }

    gap_parsers = [{
        "sequence": 11, "category": "Item", "thingtype_id": 110,
        "start": 2000, "end": 2100, "length": 100,
    }]
    gap_segments = [
        {"sequence": 11, "fragment_start": 2000, "fragment_end": 2040},
        {"sequence": 11, "fragment_start": 2060, "fragment_end": 2100},
    ]
    gaps = uncovered_fragments(gap_parsers, gap_segments)
    assert [(row["gap_start"], row["gap_end"], row["gap_length"]) for row in gaps] == [
        (2040, 2060, 20)
    ]
    assert uncovered_fragments(gap_parsers, [
        {"sequence": 11, "fragment_start": 2000, "fragment_end": 2100}
    ]) == []
    print("Self-test PASS: record/segment fragments and uncovered parser gaps")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parser-csv", type=Path, default=DEFAULT_PARSER)
    parser.add_argument("--records-csv", type=Path, default=DEFAULT_RECORDS)
    parser.add_argument("--segments-csv", type=Path, default=DEFAULT_SEGMENTS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0

    parsers = parser_intervals(load_rows(args.parser_csv))
    records = record_ranges(load_rows(args.records_csv))
    segments = segment_ranges(load_rows(args.segments_csv))
    record_fragments = intersecting_fragments(parsers, records, "record")
    segment_fragments = intersecting_fragments(parsers, segments, "segment")
    record_summary = summarize(parsers, record_fragments, "record")
    segment_summary = summarize(parsers, segment_fragments, "segment")
    record_gaps = uncovered_fragments(parsers, record_fragments)
    segment_gaps = uncovered_fragments(parsers, segment_fragments)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "parser_record_fragments.csv", record_fragments)
    write_csv(args.output_dir / "parser_segment_fragments.csv", segment_fragments)
    write_csv(args.output_dir / "parser_record_gaps.csv", record_gaps)
    write_csv(args.output_dir / "parser_segment_gaps.csv", segment_gaps)
    summary = {
        "parser_source": str(args.parser_csv),
        "record_source": str(args.records_csv),
        "segment_source": str(args.segments_csv),
        "parser_intervals": len(parsers),
        "records": len(records),
        "segments": len(segments),
        "record_fragments": record_summary,
        "segment_fragments": segment_summary,
        "record_gap_count": len(record_gaps),
        "record_gap_bytes": sum(row["gap_length"] for row in record_gaps),
        "segment_gap_count": len(segment_gaps),
        "segment_gap_bytes": sum(row["gap_length"] for row in segment_gaps),
    }
    (args.output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
