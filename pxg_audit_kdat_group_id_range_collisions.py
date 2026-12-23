#!/usr/bin/env python3
"""Test the rejected hypothesis that KDAT groups allocate contiguous ThingType IDs.

Run after the physical KDAT group export:
    py pxg_audit_kdat_group_id_range_collisions.py

For each KDAT object with a ClientID mapping, this tests the hypothetical
range [new_server_id, new_server_id + group_count - 1]. Any other mapped object
starting inside that interval is a collision. The range is a hypothesis only;
this tool must never be used to generate final DAT IDs.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
GROUPS = ROOT / "Saidas/pxg_kdat_physical_groups_20261223.csv"
CLIENT_IDS = ROOT / "Saidas/pxg_clientid_old_to_new_20261223.csv"
OUTPUT = ROOT / "Saidas/pxg_kdat_group_id_range_collisions_20261223.csv"
REPORT = ROOT / "Saidas/pxg_kdat_group_id_range_collision_audit_20261223.md"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError("No rows to write")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    if not GROUPS.is_file():
        raise FileNotFoundError("missing {}".format(GROUPS))
    if not CLIENT_IDS.is_file():
        raise FileNotFoundError("missing {}".format(CLIENT_IDS))

    groups = read_csv(GROUPS)
    mappings = read_csv(CLIENT_IDS)

    old_to_new: dict[int, int] = {}
    new_to_old: dict[int, int] = {}
    for row in mappings:
        old_id = int(row["old_client_id"])
        new_id = int(row["new_client_id"])
        if old_id in old_to_new or new_id in new_to_old:
            raise ValueError("duplicate ClientID mapping")
        old_to_new[old_id] = new_id
        new_to_old[new_id] = old_id

    group_counts: dict[int, int] = defaultdict(int)
    group_record_ids: dict[int, set[int]] = defaultdict(set)
    for row in groups:
        object_id = int(row["object_index"])
        group_counts[object_id] += 1
        group_record_ids[object_id].add(int(row["kdat_record_index"]))

    candidate_rows: list[dict[str, Any]] = []
    # Restrict the comparison universe to KDAT objects that actually have at
    # least one accepted physical FF FF group. The full ClientID map contains
    # many unrelated IDs outside the KDAT object set.
    mapped_group_starts = {
        old_to_new[object_id]
        for object_id in group_counts
        if object_id in old_to_new
    }
    for object_id, count in sorted(group_counts.items()):
        if object_id not in old_to_new:
            continue
        start = old_to_new[object_id]
        end = start + count - 1
        collisions = sorted(
            other for other in mapped_group_starts
            if start <= other <= end and other != start
        )
        candidate_rows.append({
            "kdat_object_index": object_id,
            "kdat_record_indices": ";".join(map(str, sorted(group_record_ids[object_id]))),
            "candidate_old_client_id": object_id,
            "candidate_new_server_id": start,
            "kdat_group_count": count,
            "hypothetical_range_start": start,
            "hypothetical_range_end": end,
            "other_mapped_object_starts_inside_range": len(collisions),
            "colliding_old_client_ids": ";".join(str(new_to_old[value]) for value in collisions),
            "colliding_new_server_ids": ";".join(map(str, collisions)),
            "hypothesis_status": "COLLISION" if collisions else "NO_COLLISION_OBSERVED",
        })

    intervals = sorted(
        (
            int(row["hypothetical_range_start"]),
            int(row["hypothetical_range_end"]),
            int(row["kdat_object_index"]),
        )
        for row in candidate_rows
    )
    active: list[tuple[int, int, int]] = []
    pairwise_overlaps = 0
    for interval in intervals:
        start, end, object_id = interval
        active = [previous for previous in active if previous[1] >= start]
        pairwise_overlaps += len(active)
        active.append(interval)

    ranges_with_other_starts = sum(
        int(row["other_mapped_object_starts_inside_range"]) > 0
        for row in candidate_rows
    )
    total_other_starts_inside = sum(
        int(row["other_mapped_object_starts_inside_range"])
        for row in candidate_rows
    )
    group_count_total = sum(int(row["kdat_group_count"]) for row in candidate_rows)
    collision_rows = sum(row["hypothesis_status"] == "COLLISION" for row in candidate_rows)

    write_csv(OUTPUT, candidate_rows)

    example_ids = [169, 170, 296, 343, 843, 1128, 476, 857, 1460, 2105, 2365]
    example_lines = []
    by_object = {int(row["kdat_object_index"]): row for row in candidate_rows}
    for object_id in example_ids:
        row = by_object.get(object_id)
        if row is None:
            example_lines.append("- Object {}: no mapped group range.".format(object_id))
            continue
        example_lines.append(
            "- Object {}: new/server ID {}, {} groups, hypothetical range {}..{}; {} colliding starts.".format(
                object_id,
                row["candidate_new_server_id"],
                row["kdat_group_count"],
                row["hypothetical_range_start"],
                row["hypothetical_range_end"],
                row["other_mapped_object_starts_inside_range"],
            )
        )

    lines = [
        "# KDAT group-to-ThingType contiguous ID allocation test",
        "",
        "Date: 2026-12-23",
        "",
        "## Hypothesis tested",
        "",
        "For each KDAT object, test whether its group_index_in_segment entries could occupy a contiguous DAT ID range beginning at the ClientID new/server ID:",
        "",
        "[new_server_id, new_server_id + kdat_group_count - 1]",
        "",
        "This is a negative falsification test, not a DAT ID generator.",
        "",
        "## Results",
        "",
        "- Physical FF FF group rows: **{:,}**".format(len(groups)),
        "- KDAT objects with at least one accepted group: **{:,}**".format(len(group_counts)),
        "- Grouped objects with ClientID mappings: **{:,}**".format(len(candidate_rows)),
        "- Groups across mapped grouped objects: **{:,}**".format(group_count_total),
        "- Hypothetical ranges containing another group-bearing mapped object start: **{:,}/{:,}**".format(
            ranges_with_other_starts, len(candidate_rows)
        ),
        "- Other group-bearing mapped object starts falling inside those ranges: **{:,}**".format(
            total_other_starts_inside
        ),
        "- Pairwise overlaps among hypothetical ranges: **{:,}**".format(pairwise_overlaps),
        "- Rows marked COLLISION: **{:,}**".format(collision_rows),
        "",
        "## Corrected example object counts",
        "",
    ]
    lines.extend(example_lines)
    lines.extend([
        "",
        "## Conclusion",
        "",
        "The contiguous allocation hypothesis is REJECTED. A KDAT object's group count cannot safely be used to allocate new_server_id + group_index as final DAT ThingType IDs: many hypothetical ranges contain IDs that already belong to other mapped KDAT objects.",
        "",
        "This does not prove that a KDAT object is one ThingType, nor that each FF FF group is a child ThingType. It only rejects this simple contiguous-ID interpretation. A separate KDAT group-to-ThingType index/lookup or native conversion routine is still needed.",
        "",
        "In particular, KDAT group blocks may be internal animation/appearance subrecords, variants, layers or other resource descriptors. Their exact DAT-level ownership remains open.",
        "",
        "## Reproduction",
        "",
        "py pxg_audit_kdat_true_intergroup_gaps.py",
        "py pxg_extract_clientid_mappings.py",
        "py pxg_audit_kdat_group_id_range_collisions.py",
        "",
        "Output: {}".format(OUTPUT.relative_to(ROOT).as_posix()),
    ])
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("physical groups: {}".format(len(groups)))
    print("grouped KDAT objects: {}".format(len(group_counts)))
    print("mapped grouped objects: {}".format(len(candidate_rows)))
    print("mapped groups: {}".format(group_count_total))
    print("ranges with other starts: {}/{}".format(ranges_with_other_starts, len(candidate_rows)))
    print("pairwise overlaps: {}".format(pairwise_overlaps))
    print("report: {}".format(REPORT))
    print("csv: {}".format(OUTPUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
