#!/usr/bin/env python3
"""Audit parser-consumed KDAT ranges against KIDX-derived offset envelopes."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def build_audit(crosswalk: list[dict[str, str]], envelopes: list[dict[str, str]],
                segments: list[dict[str, str]]) -> dict:
    envelope_rows = []
    envelope_by_index = {}
    for row in envelopes:
        item = {
            "index": int(row["index"]),
            "start": int(row["offset"]),
            "end": int(row["end"]),
        }
        if item["end"] <= item["start"]:
            raise ValueError(f"Invalid KDAT envelope: {item}")
        if item["index"] in envelope_by_index:
            raise ValueError(f"Duplicate KDAT envelope index: {item['index']}")
        envelope_rows.append(item)
        envelope_by_index[item["index"]] = item

    segments_by_record: dict[int, list[dict[str, int]]] = defaultdict(list)
    for row in segments:
        record_index = int(row["kdat_record_index"])
        record_offset = int(row["kdat_record_offset"])
        segments_by_record[record_index].append({
            "start": record_offset + int(row["local_start"]),
            "end": record_offset + int(row["local_end"]),
            "object_index": int(row["kidx_object_index"]),
        })
    for values in segments_by_record.values():
        values.sort(key=lambda item: item["start"])

    relationship_counts = Counter()
    crosswalk_relationship = defaultdict(Counter)
    outside_detail = Counter()
    crossing_lengths = []
    interval_rows = []

    for row in crosswalk:
        start = int(row["kdat_offset_start"])
        end = int(row["kdat_offset_end"])
        if end <= start:
            raise ValueError(f"Invalid parser interval in sequence {row['sequence']}")
        contained = [e for e in envelope_rows if e["start"] <= start and end <= e["end"]]
        intersecting = [e for e in envelope_rows if e["start"] < end and e["end"] > start]

        if len(contained) == 1:
            relation = "inside_one_envelope"
            envelope_index = contained[0]["index"]
        elif len(intersecting) > 1:
            relation = "crosses_envelope_boundaries"
            envelope_index = None
            crossing_lengths.append(end - start)
        elif not intersecting:
            relation = "outside_all_envelopes"
            envelope_index = None
        else:
            relation = "ambiguous_envelope_overlap"
            envelope_index = None

        segment_status = row["segment_mapping_status"]
        relationship_counts[relation] += 1
        crosswalk_relationship[segment_status][relation] += 1

        if segment_status == "outside_known_segments" and relation == "inside_one_envelope":
            record_segments = segments_by_record.get(envelope_index, [])
            if not record_segments:
                outside_detail["record_has_no_kidx_segment"] += 1
            elif end <= record_segments[0]["start"]:
                outside_detail["before_first_kidx_segment"] += 1
            else:
                outside_detail["unexpected_in_record_position"] += 1

        interval_rows.append({
            "sequence": int(row["sequence"]),
            "thingtype_id": int(row["thingtype_id"]),
            "segment_status": segment_status,
            "envelope_relation": relation,
            "envelope_index": envelope_index,
            "consumed_bytes": end - start,
        })

    if crossing_lengths:
        crossing_summary = {
            "count": len(crossing_lengths),
            "min_bytes": min(crossing_lengths),
            "median_bytes": median(crossing_lengths),
            "max_bytes": max(crossing_lengths),
        }
    else:
        crossing_summary = {"count": 0}

    records_with_segments = len(segments_by_record)
    total = len(envelope_rows)
    return {
        "status": "PASS" if (
            relationship_counts["inside_one_envelope"] +
            relationship_counts["crosses_envelope_boundaries"] == len(crosswalk)
            and not relationship_counts["outside_all_envelopes"]
            and not relationship_counts["ambiguous_envelope_overlap"]
            and not outside_detail["unexpected_in_record_position"]
        ) else "REVIEW",
        "parser_interval_count": len(crosswalk),
        "kdat_offset_envelope_count": total,
        "records_with_kidx_segments": records_with_segments,
        "records_without_kidx_segments": total - records_with_segments,
        "envelope_relationship_counts": dict(relationship_counts),
        "segment_status_cross_tab": {
            key: dict(value) for key, value in sorted(crosswalk_relationship.items())
        },
        "outside_known_segments_detail": dict(outside_detail),
        "crossing_interval_lengths": crossing_summary,
        "interpretation_limit": (
            "The [offset,end) ranges are derived from unique KIDX offsets. "
            "They are not independently proven native ThingType record boundaries. "
            "Record-envelope membership does not prove KIDX object ownership."
        ),
        "interval_rows": interval_rows,
    }


def self_test() -> None:
    crosswalk = [
        {"sequence": "1", "thingtype_id": "100", "kdat_offset_start": "10",
         "kdat_offset_end": "20", "segment_mapping_status": "outside_known_segments"},
        {"sequence": "2", "thingtype_id": "101", "kdat_offset_start": "20",
         "kdat_offset_end": "24", "segment_mapping_status": "outside_known_segments"},
        {"sequence": "3", "thingtype_id": "102", "kdat_offset_start": "29",
         "kdat_offset_end": "31", "segment_mapping_status": "partial_overlap"},
    ]
    envelopes = [
        {"index": "0", "offset": "0", "end": "20"},
        {"index": "1", "offset": "20", "end": "40"},
    ]
    segments = [
        {"kdat_record_index": "1", "kdat_record_offset": "20",
         "local_start": "5", "local_end": "20", "kidx_object_index": "7"},
    ]
    result = build_audit(crosswalk, envelopes, segments)
    assert result["envelope_relationship_counts"] == {
        "inside_one_envelope": 2, "crosses_envelope_boundaries": 1
    }
    assert result["outside_known_segments_detail"] == {
        "record_has_no_kidx_segment": 1, "before_first_kidx_segment": 1
    }
    assert result["status"] == "PASS"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--crosswalk", type=Path, default=Path(
        "Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv"))
    parser.add_argument("--envelopes", type=Path, default=Path(
        "Saidas/pxg_kdat_record_dump/kdat_records.csv"))
    parser.add_argument("--segments", type=Path, default=Path(
        "Saidas/pxg_kdat_object_segments.csv"))
    parser.add_argument("--output", type=Path, default=Path(
        "Saidas/pxg_parser_capture_attempt2_offset_envelope_audit_20261223.json"))
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    self_test()
    if args.self_test:
        print("PASS: synthetic KDAT offset-envelope audit")
        return 0

    result = build_audit(
        read_csv(args.crosswalk), read_csv(args.envelopes), read_csv(args.segments)
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items()
                      if key != "interval_rows"}, indent=2))
    print(f"Wrote {args.output}")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
