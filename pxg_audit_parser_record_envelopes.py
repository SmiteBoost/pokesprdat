#!/usr/bin/env python3
"""Audit native parser-consumed KDAT intervals against the complete record dump."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--crosswalk", type=Path, default=Path("Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv"))
    parser.add_argument("--records", type=Path, default=Path("Saidas/pxg_kdat_record_dump/kdat_records.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("Saidas/pxg_parser_record_envelope_audit"))
    args = parser.parse_args()

    parser_rows = read_csv(args.crosswalk)
    record_rows = read_csv(args.records)
    records = sorted(
        ({"index": int(row["index"]), "start": int(row["offset"]), "end": int(row["end"])} for row in record_rows),
        key=lambda row: (row["start"], row["end"], row["index"]),
    )

    gaps = []
    overlaps = []
    for previous, current in zip(records, records[1:]):
        delta = current["start"] - previous["end"]
        if delta > 0:
            gaps.append({"after_record": previous["index"], "before_record": current["index"], "start": previous["end"], "end": current["start"], "length": delta})
        elif delta < 0:
            overlaps.append({"record_a": previous["index"], "record_b": current["index"], "overlap_bytes": -delta})

    starts = [record["start"] for record in records]
    output_rows = []
    counts = Counter()
    by_segment_status = defaultdict(Counter)
    for row in parser_rows:
        start = int(row["kdat_offset_start"])
        end = int(row["kdat_offset_end"])
        if end <= start:
            raise ValueError(f"Invalid consumed interval for sequence {row.get('sequence')}: [{start}, {end})")

        # A parser interval is short relative to the record table. Find all
        # records that intersect it; record boundaries are half-open.
        intersecting = [
            record for record in records
            if record["start"] < end and start < record["end"]
        ]
        containing = [record for record in intersecting if record["start"] <= start and end <= record["end"]]
        if len(containing) == 1:
            classification = "inside_one_record"
        elif len(containing) > 1:
            classification = "ambiguous_multiple_containment"
        elif intersecting:
            classification = "crosses_record_boundary"
        else:
            classification = "outside_record_dump"

        counts[classification] += 1
        segment_status = row.get("segment_mapping_status", "")
        by_segment_status[segment_status][classification] += 1
        output_rows.append({
            "sequence": row.get("sequence", ""),
            "thingtype_category": row.get("thingtype_category", ""),
            "thingtype_id": row.get("thingtype_id", ""),
            "kdat_offset_start": start,
            "kdat_offset_end": end,
            "consumed_bytes": end - start,
            "segment_mapping_status": segment_status,
            "record_envelope_status": classification,
            "record_indices": ";".join(str(record["index"]) for record in intersecting),
            "record_count": len(intersecting),
            "contained_record_index": containing[0]["index"] if len(containing) == 1 else "",
        })

    args.output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.output_dir / "parser_record_envelope_crosswalk.csv"
    fields = list(output_rows[0]) if output_rows else []
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output_rows)

    summary = {
        "parser_rows": len(parser_rows),
        "physical_record_count": len(records),
        "record_coverage": {
            "min_offset": records[0]["start"] if records else None,
            "max_end": records[-1]["end"] if records else None,
            "gap_count": len(gaps),
            "gap_bytes": sum(item["length"] for item in gaps),
            "overlap_count": len(overlaps),
            "overlap_bytes": sum(item["overlap_bytes"] for item in overlaps),
        },
        "parser_interval_classification": dict(counts),
        "by_previous_segment_mapping_status": {
            key: dict(value) for key, value in sorted(by_segment_status.items())
        },
        "record_gaps": gaps,
        "record_overlaps": overlaps,
        "output_csv": str(csv_path),
    }
    json_path = args.output_dir / "summary.json"
    json_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
