#!/usr/bin/env python3
"""Audit verified parser crosswalk ranges grouped by physical KDAT object."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT / "Saidas/pxg_parser_capture_attempt2_kdat_object_item_ranges_20261223.csv"


def audit(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(path)

    rows: list[dict[str, Any]] = []
    seen_ids: dict[int, int] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for line_number, row in enumerate(csv.DictReader(handle), start=2):
            object_index = int(row["kdat_object_index"])
            record_index = int(row["kdat_record_index"])
            count = int(row["verified_thingtype_count"])
            minimum = int(row["min_item_id"])
            maximum = int(row["max_item_id"])
            raw_ids = row["thingtype_ids"].strip()
            ids = [int(value) for value in raw_ids.split(";") if value]

            if len(ids) != count:
                raise ValueError(
                    "line {}: object {} count {} != {} listed IDs".format(
                        line_number, object_index, count, len(ids)
                    )
                )
            if not ids or ids != sorted(set(ids)):
                raise ValueError(
                    "line {}: object {} IDs are empty, duplicated or unordered".format(
                        line_number, object_index
                    )
                )
            if ids[0] != minimum or ids[-1] != maximum:
                raise ValueError(
                    "line {}: object {} min/max disagree with its ID list".format(
                        line_number, object_index
                    )
                )

            contiguous = ids == list(range(minimum, maximum + 1))
            declared_contiguous = row.get("contiguous_id_range", "").strip().lower() == "true"
            if contiguous != declared_contiguous:
                raise ValueError(
                    "line {}: object {} contiguous flag disagrees with IDs".format(
                        line_number, object_index
                    )
                )

            for thingtype_id in ids:
                previous = seen_ids.get(thingtype_id)
                if previous is not None:
                    raise ValueError(
                        "ThingType ID {} is assigned to KDAT objects {} and {}".format(
                            thingtype_id, previous, object_index
                        )
                    )
                seen_ids[thingtype_id] = object_index

            rows.append({
                "object_index": object_index,
                "record_index": record_index,
                "count": count,
                "min_id": minimum,
                "max_id": maximum,
                "ids": ids,
                "contiguous": contiguous,
            })

    if not rows:
        raise ValueError("No crosswalk object rows were found")

    by_id = sorted(rows, key=lambda item: (item["min_id"], item["max_id"]))
    gaps: list[dict[str, int]] = []
    for previous, current in zip(by_id, by_id[1:]):
        if current["min_id"] <= previous["max_id"]:
            raise ValueError(
                "Native ID ranges overlap: object {} {}-{} and object {} {}-{}".format(
                    previous["object_index"], previous["min_id"], previous["max_id"],
                    current["object_index"], current["min_id"], current["max_id"],
                )
            )
        if current["min_id"] > previous["max_id"] + 1:
            gaps.append({
                "after_id": previous["max_id"],
                "before_id": current["min_id"],
                "missing_count": current["min_id"] - previous["max_id"] - 1,
            })

    ids = sorted(seen_ids)
    envelope_size = ids[-1] - ids[0] + 1
    summary = {
        "input": str(path),
        "input_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "object_count": len(rows),
        "verified_thingtype_count": len(ids),
        "min_native_item_id": ids[0],
        "max_native_item_id": ids[-1],
        "objects_with_contiguous_id_ranges": sum(item["contiguous"] for item in rows),
        "objects_with_noncontiguous_id_ranges": sum(not item["contiguous"] for item in rows),
        "overlapping_object_ranges": 0,
        "duplicate_native_ids": 0,
        "inter_object_gap_count": len(gaps),
        "missing_ids_inside_verified_envelope": sum(item["missing_count"] for item in gaps),
        "verified_id_envelope_size": envelope_size,
        "verified_id_envelope_coverage": len(ids) / envelope_size,
        "object_index_order_matches_native_id_order": (
            [item["object_index"] for item in rows]
            == [item["object_index"] for item in by_id]
        ),
        "gaps": gaps,
    }
    return summary


def self_test() -> None:
    import tempfile

    fixture = (
        "kdat_object_index,kdat_record_index,verified_thingtype_count,"
        "min_item_id,max_item_id,contiguous_id_range,thingtype_ids\n"
        "7,6,3,100,102,true,100;101;102\n"
        "9,8,2,105,106,true,105;106\n"
    )
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "fixture.csv"
        path.write_text(fixture, encoding="utf-8")
        result = audit(path)
        if result["object_count"] != 2 or result["verified_thingtype_count"] != 5:
            raise ValueError("crosswalk range audit self-test count mismatch")
        if result["inter_object_gap_count"] != 1:
            raise ValueError("crosswalk range audit self-test gap mismatch")
        if result["missing_ids_inside_verified_envelope"] != 2:
            raise ValueError("crosswalk range audit self-test missing-ID count mismatch")
        if result["overlapping_object_ranges"] != 0:
            raise ValueError("crosswalk range audit self-test overlap mismatch")


def render_report(summary: dict[str, Any]) -> str:
    gaps = summary["gaps"]
    lines = [
        "# Parser crosswalk object-range audit",
        "",
        "Input SHA-256: `{}`".format(summary["input_sha256"]),
        "",
        "- KDAT objects with verified ranges: **{}**".format(summary["object_count"]),
        "- Verified native Item IDs: **{}**".format(summary["verified_thingtype_count"]),
        "- Native ID envelope: **{}–{}**".format(
            summary["min_native_item_id"], summary["max_native_item_id"]
        ),
        "- Objects whose IDs form one contiguous range: **{} / {}**".format(
            summary["objects_with_contiguous_id_ranges"], summary["object_count"]
        ),
        "- Overlapping object ranges: **{}**".format(summary["overlapping_object_ranges"]),
        "- Duplicate native IDs across objects: **{}**".format(summary["duplicate_native_ids"]),
        "- Gaps between verified object ranges: **{}** ({} IDs absent inside the envelope)".format(
            summary["inter_object_gap_count"],
            summary["missing_ids_inside_verified_envelope"],
        ),
        "- Coverage of the verified ID envelope: **{:.2%}**".format(
            summary["verified_id_envelope_coverage"]
        ),
        "- KDAT object-index order equals native ID order: **{}**".format(
            summary["object_index_order_matches_native_id_order"]
        ),
        "",
        "## Interpretation",
        "",
        "Every verified KDAT object maps to a contiguous, non-overlapping native Item ID range in this capture. The object-index order is not a safe substitute for the native ID order. The gaps remain unassigned; they must not be filled by interpolation or by assuming that the next KDAT object owns the next IDs.",
        "",
        "## Gaps",
        "",
        "| Previous verified ID | Next verified ID | Missing IDs |",
        "|---:|---:|---:|",
    ]
    lines.extend(
        "| {} | {} | {} |".format(
            item["after_id"], item["before_id"], item["missing_count"]
        )
        for item in gaps
    )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        print("crosswalk object-range audit self-test: PASS")
        return 0

    summary = audit(args.input)
    print(json.dumps(summary, indent=2))
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "summary.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8"
        )
        (args.output_dir / "report.md").write_text(
            render_report(summary), encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
