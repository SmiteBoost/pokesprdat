#!/usr/bin/env python3
"""Audit candidate unframed KIDX/A/B lists before the first FF FF group.

Run from the repository root:
    py pxg_audit_kdat_unframed_preamble_refs.py

This deliberately does NOT merge these rows into the definitive FF FF group
reference export. A candidate preamble is recognized only when:
  - the segment has a first structurally valid FF FF group;
  - the first six bytes are not printable ASCII (to reject inline labels);
  - at segment offset +6, at least one consecutive 8-byte tuple resolves to a
    valid sprite KIDX parent and A/B are <= 31.

Runs of two or more entries are stronger candidates than singletons, but the
preamble header grammar and resource semantics remain unknown.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KDAT_PATH = ROOT / "Saidas/pxg_kdat_decrypted/things.kdat"
SEGMENTS_PATH = ROOT / "Saidas/pxg_kdat_object_segments.csv"
KIDX_PATH = ROOT / "Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv"
OBJECTS_PATH = ROOT / "Saidas/pxg_kdat_unframed_preamble_objects_20261223.csv"
REFS_PATH = ROOT / "Saidas/pxg_kdat_unframed_preamble_refs_20261223.csv"
REPORT_PATH = ROOT / "Saidas/pxg_kdat_unframed_preamble_reference_audit_20261223.md"

EXPECTED_SEGMENTS = 2_966
EXPECTED_GROUP_SEGMENTS = 1_188
EXPECTED_CANDIDATE_SEGMENTS = 66
EXPECTED_MULTI_SEGMENTS = 39
EXPECTED_REFERENCE_ROWS = 896
EXPECTED_UNIQUE_KIDX = 754
EXPECTED_UNIQUE_PARENTS = 575


def parse_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_segments(path: Path) -> list[dict[str, object]]:
    rows = []
    for row in parse_csv(path):
        record_offset = int(row["kdat_record_offset"])
        local_start = int(row["local_start"])
        local_end = int(row["local_end"])
        record_size = int(row["record_size"])
        if local_end - local_start != int(row["segment_length"]):
            raise ValueError("Segment length mismatch for object {}".format(
                row["kidx_object_index"]
            ))
        if local_start < 0 or local_end > record_size:
            raise ValueError("Segment escapes physical KDAT record")
        rows.append({
            "object": int(row["kidx_object_index"]),
            "record": int(row["kdat_record_index"]),
            "start": record_offset + local_start,
            "end": record_offset + local_end,
            "local_start": local_start,
            "label": row.get("strings", ""),
        })
    rows.sort(key=lambda value: (int(value["record"]), int(value["local_start"])))
    return rows


def read_sprite_parents(path: Path) -> dict[int, dict[str, int]]:
    parents: dict[int, dict[str, int]] = {}
    for row in parse_csv(path):
        if row.get("status") != "MATCH":
            continue
        kidx = int(row["kidx_index"])
        if kidx < 2_967:
            continue
        if kidx in parents:
            raise ValueError("Duplicate KIDX parent mapping {}".format(kidx))
        parents[kidx] = {
            "shard": int(row["shard"]),
            "ordinal": int(row["ordinal"]),
            "width": int(row["width"]),
            "height": int(row["height"]),
            "compressed_size": int(row["record_size"]),
            "delta_payload": int(row["delta_payload"]),
        }
    if len(parents) != 291_937:
        raise ValueError("Expected 291937 mapped sprite KIDX entries, got {}".format(
            len(parents)
        ))
    return parents


def u16(data: bytes, offset: int) -> int:
    return data[offset] | (data[offset + 1] << 8)


def u32(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset:offset + 4], "little")


def find_first_valid_group(
    data: bytes,
    start: int,
    end: int,
    parents: dict[int, dict[str, int]],
) -> int | None:
    marker = start
    while marker + 9 < end:
        if data[marker] != 0xFF or data[marker + 1] != 0xFF:
            marker += 1
            continue

        width, height = data[marker + 2], data[marker + 3]
        multi = width > 1 or height > 1
        descriptor_length = 8 if multi else 7
        if marker + 2 + descriptor_length > end:
            marker += 1
            continue

        desc = data[marker + 2:marker + 2 + descriptor_length]
        tail = desc[3:8] if multi else desc[2:7]
        layers, pattern_x, pattern_y, pattern_z, phases = tail
        count = (
            width * height * layers * pattern_x *
            pattern_y * pattern_z * phases
        )
        if count < 1 or count > 4096:
            marker += 1
            continue

        refs_start = marker + 2 + descriptor_length
        refs_end = refs_start + count * 8
        if refs_end > end:
            marker += 1
            continue

        valid = True
        for pos in range(refs_start, refs_end, 8):
            if u32(data, pos) not in parents:
                valid = False
                break
        if valid:
            return marker
        marker += 1

    return None


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError("Refusing to write empty output {}".format(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-new-counts", action="store_true")
    args = parser.parse_args()

    data = KDAT_PATH.read_bytes()
    if len(data) != 5_702_099:
        raise ValueError("Unexpected KDAT size {}".format(len(data)))
    segments = read_segments(SEGMENTS_PATH)
    if len(segments) != EXPECTED_SEGMENTS:
        raise ValueError("Unexpected physical segment count {}".format(len(segments)))
    parents = read_sprite_parents(KIDX_PATH)

    object_rows: list[dict[str, object]] = []
    reference_rows: list[dict[str, object]] = []
    all_kidx: set[int] = set()
    all_parents: set[tuple[int, int]] = set()
    run_lengths: Counter[int] = Counter()
    header_patterns: Counter[str] = Counter()
    tail_patterns: Counter[str] = Counter()
    segments_with_first_group = 0
    candidate_segments = 0
    multi_segments = 0
    singleton_segments = 0
    candidate_reference_rows = 0
    contiguous_ascending_segments = 0
    frame_relations: Counter[str] = Counter()

    for segment in segments:
        start = int(segment["start"])
        end = int(segment["end"])
        first_marker = find_first_valid_group(data, start, end, parents)
        if first_marker is None:
            continue
        segments_with_first_group += 1

        header = data[start:start + 6]
        header_hex = header.hex(" ")
        printable_header = any(0x20 <= value <= 0x7E for value in header)
        run_start = start + 6
        pos = run_start
        entries: list[dict[str, object]] = []

        while pos + 8 <= first_marker:
            kidx = u32(data, pos)
            parent = parents.get(kidx)
            if parent is None:
                break
            field_a = u16(data, pos + 4)
            field_b = u16(data, pos + 6)
            if field_a > 31 or field_b > 31:
                break
            entries.append({
                "kidx": kidx,
                "a": field_a,
                "b": field_b,
                "parent": parent,
                "absolute_offset": pos,
            })
            pos += 8

        accepted = bool(entries) and not printable_header
        tail = data[pos:first_marker] if accepted else b""
        tail_hex = tail.hex(" ")
        run_length = len(entries) if accepted else 0

        preamble_kidxs = [int(entry["kidx"]) for entry in entries] if accepted else []
        contiguous_ascending = len(preamble_kidxs) >= 2 and all(
            preamble_kidxs[index] == preamble_kidxs[index - 1] + 1
            for index in range(1, len(preamble_kidxs))
        )
        first_preamble_kidx = preamble_kidxs[0] if preamble_kidxs else 0
        last_preamble_kidx = preamble_kidxs[-1] if preamble_kidxs else 0

        group_width = data[first_marker + 2]
        group_height = data[first_marker + 3]
        group_multi = group_width > 1 or group_height > 1
        group_descriptor_length = 8 if group_multi else 7
        group_descriptor = data[
            first_marker + 2:first_marker + 2 + group_descriptor_length
        ]
        group_tail = group_descriptor[3:8] if group_multi else group_descriptor[2:7]
        (group_layers, group_pattern_x, group_pattern_y,
         group_pattern_z, group_phases) = group_tail
        first_group_ref_count = (
            group_width * group_height * group_layers * group_pattern_x *
            group_pattern_y * group_pattern_z * group_phases
        )
        first_group_first_kidx = u32(
            data, first_marker + 2 + group_descriptor_length
        )
        if not accepted:
            frame_relation = "NO_ACCEPTED_PREAMBLE"
        elif first_group_first_kidx == last_preamble_kidx + 1:
            frame_relation = "NEXT_KIDX_AFTER_PREAMBLE"
        elif first_preamble_kidx <= first_group_first_kidx <= last_preamble_kidx:
            frame_relation = "WITHIN_PREAMBLE_RANGE"
        elif first_group_first_kidx < first_preamble_kidx:
            frame_relation = "BEFORE_PREAMBLE_RANGE"
        else:
            frame_relation = "GAP_AFTER_PREAMBLE"

        confidence = (
            "MULTI_ENTRY_CANDIDATE" if run_length >= 2 else
            "SINGLETON_CANDIDATE" if run_length == 1 else
            "REJECTED_PRINTABLE_HEADER" if printable_header and entries else
            "NO_PREFIX_REFERENCE_RUN"
        )

        object_rows.append({
            "object_index": segment["object"],
            "kdat_record_index": segment["record"],
            "object_label_sample": segment["label"],
            "segment_length": end - start,
            "first_group_marker_offset": first_marker - start,
            "preamble_header_hex": header_hex,
            "preamble_header_has_printable_ascii": int(printable_header),
            "candidate_reference_count": run_length,
            "candidate_run_bytes": run_length * 8,
            "candidate_tail_bytes": len(tail),
            "candidate_tail_hex": tail_hex,
            "first_preamble_kidx": first_preamble_kidx,
            "last_preamble_kidx": last_preamble_kidx,
            "preamble_kidx_contiguous_ascending": int(contiguous_ascending),
            "first_group_first_kidx": first_group_first_kidx,
            "first_group_width": group_width,
            "first_group_height": group_height,
            "first_group_phases": group_phases,
            "first_group_reference_count": first_group_ref_count,
            "first_group_kidx_relation": frame_relation,
            "confidence": confidence,
        })

        if not accepted:
            continue

        candidate_segments += 1
        candidate_reference_rows += run_length
        run_lengths[run_length] += 1
        header_patterns[header_hex] += 1
        tail_patterns[tail_hex] += 1
        if run_length >= 2:
            multi_segments += 1
        else:
            singleton_segments += 1
        if contiguous_ascending:
            contiguous_ascending_segments += 1
        frame_relations[frame_relation] += 1

        for index, entry in enumerate(entries):
            parent = entry["parent"]
            all_kidx.add(int(entry["kidx"]))
            all_parents.add((int(parent["shard"]), int(parent["ordinal"])))
            reference_rows.append({
                "object_index": segment["object"],
                "kdat_record_index": segment["record"],
                "object_label_sample": segment["label"],
                "first_group_marker_offset": first_marker - start,
                "preamble_header_hex": header_hex,
                "confidence": confidence,
                "reference_index": index,
                "preamble_offset": entry["absolute_offset"] - start,
                "kidx_index": entry["kidx"],
                "field_a_raw": entry["a"],
                "field_b_raw": entry["b"],
                "parent_shard": parent["shard"],
                "parent_ordinal": parent["ordinal"],
                "parent_width": parent["width"],
                "parent_height": parent["height"],
                "parent_compressed_size": parent["compressed_size"],
                "parent_delta_payload": parent["delta_payload"],
            })

    if segments_with_first_group != EXPECTED_GROUP_SEGMENTS:
        raise ValueError("Expected {} segments with valid first group, got {}".format(
            EXPECTED_GROUP_SEGMENTS, segments_with_first_group
        ))

    if not args.allow_new_counts:
        expected = (
            candidate_segments, multi_segments, candidate_reference_rows,
            len(all_kidx), len(all_parents)
        )
        wanted = (
            EXPECTED_CANDIDATE_SEGMENTS, EXPECTED_MULTI_SEGMENTS,
            EXPECTED_REFERENCE_ROWS, EXPECTED_UNIQUE_KIDX,
            EXPECTED_UNIQUE_PARENTS
        )
        if expected != wanted:
            raise ValueError("Preamble candidate totals changed: {} != {}".format(
                expected, wanted
            ))

    write_csv(OBJECTS_PATH, object_rows)
    write_csv(REFS_PATH, reference_rows)

    lines = [
        "# KDAT unframed preamble KIDX/A/B reference audit",
        "",
        "Date: 2026-12-23",
        "",
        "## Detection rule and limits",
        "",
        "This scan examines the first valid FF FF frame group in each physical KDAT segment. It checks for a run of 8-byte little-endian tuples starting exactly six bytes after the segment start: U32 sprite KIDX, U16 A, U16 B. A tuple is retained only when the KIDX has a valid outer-sprite mapping and A/B are both <= 31.",
        "",
        "To reduce false positives from inline labels, the six-byte preamble header is rejected if any byte is printable ASCII. This is a conservative candidate rule, not a decoded schema. Runs of two or more entries are stronger than singletons, but none are yet proven to be ThingType sprite lists.",
        "",
        "## Results",
        "",
        "- Physical segments: **{:,}**".format(len(segments)),
        "- Segments with a valid first FF FF group: **{:,}**".format(segments_with_first_group),
        "- Segments with a candidate preamble reference run: **{:,}**".format(candidate_segments),
        "- Runs with at least two entries: **{:,}**".format(multi_segments),
        "- Single-entry runs: **{:,}**".format(singleton_segments),
        "- Total preamble KIDX/A/B entries: **{:,}**".format(candidate_reference_rows),
        "- Distinct KIDX values: **{:,}**".format(len(all_kidx)),
        "- Distinct outer parent sprites: **{:,}**".format(len(all_parents)),
        "- Runs with strictly ascending contiguous KIDX values: **{:,} / {:,}**".format(
            contiguous_ascending_segments, candidate_segments
        ),
        "",
        "## Relation between the preamble list and the first framed group",
        "",
        "| Relation | Segments |",
        "|---|---:|",
    ]
    for relation, count in sorted(frame_relations.items()):
        lines.append("| {} | {:,} |".format(relation, count))

    lines.extend([
        "",
        "The relation compares the first KIDX of the first framed group with the first/last KIDX in the preamble run. An immediate successor suggests the preamble and first group may share an allocated sprite sequence, but this is not universal.",
        "",
        "## Candidate run lengths",
        "",
        "| Entries per preamble | Segments |",
        "|---:|---:|",
    ])
    for run_length, count in sorted(run_lengths.items(), key=lambda item: (-item[0], item[1])):
        lines.append("| {:,} | {:,} |".format(run_length, count))

    lines.extend([
        "",
        "## Common six-byte headers",
        "",
        "| Header hex | Candidate segments |",
        "|---|---:|",
    ])
    for header, count in header_patterns.most_common(30):
        lines.append("| `{}` | {:,} |".format(header, count))

    lines.extend([
        "",
        "## Interpretation",
        "",
        "Object 843 (`items/hoothootd`) has a six-byte header `03 00 00 00 00 00`, two preamble entries (KIDX 205689 and 205690), and first framed-group KIDX 205691 — exactly the next KIDX. Object 1128 (`items/powerGenerator`) has 17 contiguous preamble KIDXs 189181..189197 and first framed-group KIDX 189198.",
        "",
        "Object 476 has the same six-byte header and a run of 520 tuples, but its first framed group begins at KIDX 26299 rather than the immediate successor of the last preamble KIDX. Other examples contain nonzero A/B fields, repeated KIDX values, and opaque metadata tails.",
        "",
        "The scan is not universal. Many segments have no run, some have singleton candidates, and the six-byte header has not been mapped to fields or count semantics. The printable-ASCII exclusion reduces, but does not eliminate, false positives. These entries are therefore stored separately and must not yet be added to the final DAT or assumed to be independent sprites; KIDX deltas can point inside shared DEFLATE parents.",
        "",
        "## Outputs",
        "",
        "- `{}`".format(REFS_PATH.relative_to(ROOT).as_posix()),
        "- `{}`".format(OBJECTS_PATH.relative_to(ROOT).as_posix()),
        "",
        "## Reproduction",
        "",
        "    py pxg_audit_kdat_unframed_preamble_refs.py",
    ])
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("Segments with first group: {}".format(segments_with_first_group))
    print("Candidate preamble segments: {}".format(candidate_segments))
    print("Multi-entry candidate segments: {}".format(multi_segments))
    print("Candidate preamble refs: {}".format(candidate_reference_rows))
    print("Distinct candidate KIDX: {}".format(len(all_kidx)))
    print("Distinct candidate parents: {}".format(len(all_parents)))
    print("Reference CSV: {}".format(REFS_PATH))
    print("Object CSV: {}".format(OBJECTS_PATH))
    print("Report: {}".format(REPORT_PATH))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
