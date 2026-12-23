#!/usr/bin/env python3
"""Scan KDAT group candidates using exact physical object-segment bounds.

Run from repository root:
    py pxg_audit_kdat_true_intergroup_gaps.py

KIDX entries can point to several segments inside one physical KDAT record.
A segment ends at the next pointer in that same record, or the record end.
Never use the next pointer globally because that can cross record bounds.
"""
from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KDAT_PATH = ROOT / "Saidas/pxg_kdat_decrypted/things.kdat"
SEGMENTS_PATH = ROOT / "Saidas/pxg_kdat_object_segments.csv"
KIDX_MAP_PATH = ROOT / "Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv"
GAP_MANIFEST_PATH = ROOT / "Saidas/pxg_kdat_true_group_gap_manifest_20261223.csv"
GAP_SUMMARY_PATH = ROOT / "Saidas/pxg_kdat_true_intergroup_gap_summary_20261223.csv"
TAG_PATH = ROOT / "Saidas/pxg_kdat_true_intergroup_tags_20261223.csv"
REPORT_PATH = ROOT / "Saidas/pxg_kdat_true_intergroup_gap_audit_20261223.md"


def read_segments(path: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            record_offset = int(row["kdat_record_offset"])
            local_start = int(row["local_start"])
            local_end = int(row["local_end"])
            record_size = int(row["record_size"])
            segment_length = int(row["segment_length"])
            if local_end - local_start != segment_length:
                raise ValueError(
                    "Segment length mismatch for KIDX object "
                    + row["kidx_object_index"]
                )
            if local_start < 0 or local_end > record_size:
                raise ValueError(
                    "Segment escapes physical record for KIDX object "
                    + row["kidx_object_index"]
                )
            rows.append({
                "object": int(row["kidx_object_index"]),
                "record": int(row["kdat_record_index"]),
                "record_offset": record_offset,
                "local_start": local_start,
                "local_end": local_end,
                "record_size": record_size,
                "start": record_offset + local_start,
                "end": record_offset + local_end,
                "label": row.get("strings", ""),
            })
    rows.sort(key=lambda row: (int(row["record"]), int(row["local_start"])))
    return rows


def read_valid_kidx(path: Path) -> set[int]:
    result: set[int] = set()
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("status") == "MATCH":
                result.add(int(row["kidx_index"]))
    if not result:
        raise ValueError("No valid KIDX entries loaded")
    return result


def write_csv(path: Path, rows: list[dict[str, object]],
              fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def u16(data: bytes, offset: int) -> int:
    return data[offset] | (data[offset + 1] << 8)


def main() -> int:
    kdat = KDAT_PATH.read_bytes()
    if len(kdat) != 5_702_099:
        raise ValueError(f"Unexpected KDAT length: {len(kdat)}")

    segments = read_segments(SEGMENTS_PATH)
    valid_kidx = read_valid_kidx(KIDX_MAP_PATH)
    groups: list[dict[str, object]] = []
    tags: list[dict[str, object]] = []
    invalid_candidates = 0
    invalid_cardinality = 0
    segments_with_groups: set[int] = set()

    for segment in segments:
        object_start = int(segment["start"])
        object_end = int(segment["end"])
        if object_start < 0 or object_end > len(kdat) or object_end <= object_start:
            raise ValueError(
                f"Invalid absolute segment bounds for object {segment['object']}"
            )

        marker = object_start
        previous_end = object_start
        group_index = 0

        while marker + 8 < object_end:
            if kdat[marker:marker + 2] != b"\xff\xff":
                marker += 1
                continue

            width, height = kdat[marker + 2], kdat[marker + 3]
            nonunit = width > 1 or height > 1
            desc_len = 8 if nonunit else 7
            desc = kdat[marker + 2:marker + 2 + desc_len]
            if len(desc) != desc_len:
                marker += 1
                continue

            if nonunit:
                real_size = desc[2]
                layers, px, py, pz, phases = desc[3:8]
            else:
                real_size = ""
                layers, px, py, pz, phases = desc[2:7]

            count = width * height * layers * px * py * pz * phases
            if count < 1 or count > 4096:
                invalid_cardinality += 1
                marker += 1
                continue

            refs_start = marker + 2 + desc_len
            refs_end = refs_start + count * 8
            if refs_end > object_end:
                marker += 1
                continue

            valid = True
            for pos in range(refs_start, refs_end, 8):
                sprite_kidx = int.from_bytes(kdat[pos:pos + 4], "little")
                if sprite_kidx not in valid_kidx:
                    valid = False
                    break
            if not valid:
                invalid_candidates += 1
                marker += 1
                continue

            gap = kdat[previous_end:marker]
            first_group = group_index == 0
            row = {
                "object_index": segment["object"],
                "kdat_record_index": segment["record"],
                "object_label_sample": segment["label"],
                "object_start": object_start,
                "object_end": object_end,
                "group_index_in_object": group_index,
                "first_group": int(first_group),
                "marker_offset": marker - object_start,
                "absolute_marker": marker,
                "gap_length": len(gap),
                "gap_hex": gap.hex(" "),
                "width": width,
                "height": height,
                "real_size": real_size,
                "layers": layers,
                "pattern_x": px,
                "pattern_y": py,
                "pattern_z": pz,
                "animation_phases": phases,
                "sprite_reference_count": count,
                "refs_absolute_start": refs_start,
                "refs_absolute_end": refs_end,
            }
            groups.append(row)
            segments_with_groups.add(int(segment["object"]))

            for offset in range(max(0, len(gap) - 5)):
                if u16(gap, offset) != 0x0090:
                    continue
                post_tag = u16(gap, offset + 2)
                text_length = u16(gap, offset + 4)
                text_start = offset + 6
                text_end = text_start + text_length
                if text_end > len(gap):
                    continue
                raw_text = gap[text_start:text_end]
                printable = all(32 <= value <= 126 for value in raw_text)
                tags.append({
                    "object_index": segment["object"],
                    "kdat_record_index": segment["record"],
                    "first_group_gap": int(first_group),
                    "marker_offset": marker - object_start,
                    "gap_length": len(gap),
                    "tag_offset_in_gap": offset,
                    "post_tag_value": post_tag,
                    "text_length": text_length,
                    "post_tag_equals_length_plus_20": int(
                        post_tag == text_length + 20
                    ),
                    "printable_ascii": int(printable),
                    "label": raw_text.decode("ascii", errors="replace"),
                    "gap_prefix_hex": gap[max(0, offset - 12):offset].hex(" "),
                })

            previous_end = refs_end
            marker = refs_end
            group_index += 1

    inter = [row for row in groups if int(row["first_group"]) == 0]
    gap_counts: Counter[tuple[int, str]] = Counter()
    examples: dict[tuple[int, str], list[str]] = defaultdict(list)
    for row in inter:
        gap_hex = str(row["gap_hex"])
        key = (int(row["gap_length"]), gap_hex)
        gap_counts[key] += 1
        if len(examples[key]) < 5:
            examples[key].append(
                f'{row["object_index"]}@{row["marker_offset"]}'
            )

    summary_rows = [{
        "gap_kind": "intergroup",
        "gap_length": length,
        "gap_hex": gap_hex,
        "occurrences": count,
        "examples_object_at_offset": ";".join(examples[(length, gap_hex)]),
    } for (length, gap_hex), count in gap_counts.most_common()]

    write_csv(GAP_MANIFEST_PATH, groups, list(groups[0]))
    write_csv(GAP_SUMMARY_PATH, summary_rows, [
        "gap_kind", "gap_length", "gap_hex", "occurrences",
        "examples_object_at_offset",
    ])
    write_csv(TAG_PATH, tags, list(tags[0]) if tags else [])

    printable_tags = [row for row in tags if int(row["printable_ascii"]) == 1]
    length_matches = [
        row for row in tags
        if int(row["post_tag_equals_length_plus_20"]) == 1
    ]
    labels = Counter(str(row["label"]) for row in printable_tags)
    a4_tail = a4_multi = a4_single = 0
    for row in groups:
        gap = bytes.fromhex(str(row["gap_hex"])) if row["gap_hex"] else b""
        if len(gap) >= 6 and gap[-6:-4] == b"\xa4\x00":
            a4_tail += 1
            if int(row["animation_phases"]) > 1:
                a4_multi += 1
            else:
                a4_single += 1

    top_gaps = gap_counts.most_common(20)
    lines = [
        "# KDAT exact inter-group gap audit",
        "",
        "Date: 2026-12-23",
        "",
        "## Coverage using physical segment boundaries",
        "",
        f"- KDAT bytes: **{len(kdat):,}**",
        f"- Physical KDAT object segments: **{len(segments):,}**",
        f"- Segments containing accepted groups: **{len(segments_with_groups):,}**",
        f"- Accepted FF FF group candidates: **{len(groups):,}**",
        f"- First-group prefixes: **{len(groups) - len(inter):,}**",
        f"- Exact inter-group gaps: **{len(inter):,}**",
        f"- Accepted sprite-reference slots: **{sum(int(row['sprite_reference_count']) for row in groups):,}**",
        f"- Rejected invalid-KIDX candidates: **{invalid_candidates:,}**",
        f"- Rejected zero/oversize cardinalities: **{invalid_cardinality:,}**",
        "",
        "The parser now uses pxg_kdat_object_segments.csv. Each KIDX object segment ends at the next pointer in the same physical record, or at that record's end. It never crosses into the following physical KDAT record.",
        "",
        "## Most frequent exact inter-group gaps",
        "",
        "| Count | Length | Exact bytes |",
        "|---:|---:|---|",
    ]
    for (length, gap_hex), count in top_gaps:
        lines.append(f"| {count:,} | {length} | {gap_hex or '(empty)'} |")

    lines.extend([
        "",
        "## Tagged text marker 0x0090",
        "",
        f"- Candidate records inside exact gaps: **{len(tags):,}**",
        f"- Printable ASCII payloads: **{len(printable_tags):,}**",
        f"- Records where post-tag value equals text length + 20: **{len(length_matches):,}**",
        "",
        "| Occurrences | Label |",
        "|---:|---|",
    ])
    for label, count in labels.most_common(20):
        lines.append(f"| {count:,} | {label or '(empty)'} |")

    lines.extend([
        "",
        "## 0x00A4 animation-tail correlation",
        "",
        f"- Six-byte A4 00 | u16 | u16 records at the exact end of a gap: **{a4_tail:,}**",
        f"- Preceding a group with more than one phase: **{a4_multi:,}**",
        f"- Preceding a one-phase group: **{a4_single:,}**",
        "",
        "This is a strong animation/group-configuration lead, but the two u16 field meanings and standard Animator serialization remain unproven.",
        "",
        "## Critical correction to earlier scans",
        "",
        "The previous scanner bounded each pointer interval by the next KIDX pointer globally. This was wrong when the next pointer belonged to a later physical record. Example: KIDX object 843 begins at local offset 5076 in physical record 842 and its true segment ends at local offset 5295 (the record end), not at the next global pointer in physical record 844. The previous scan crossed a physical-record boundary and overcounted group candidates.",
        "",
        "The exact-gap manifest and all downstream audits must be regenerated using this corrected script. Previous 43,321-group and 113,646-reference totals are superseded by the physical-segment scan.",
        "",
        "## Interpretation limits",
        "",
        "Accepted FF FF groups are validated by group cardinality and every u32 reference resolving to a valid sprite KIDX. This does not yet prove that every candidate equals one final ThingType. Group-to-client-ID/category mapping, PXG extension semantics, A/B placement, animation serialization and variable-size RGBA sprite layout remain open.",
        "",
        "## Reproduction",
        "",
        "    py pxg_audit_kdat_true_intergroup_gaps.py",
        "    py pxg_decode_kdat_attribute_prefixes.py",
        "    py pxg_audit_kdat_a4_animation_tail.py",
        "",
        "Outputs:",
        "",
        GAP_MANIFEST_PATH.relative_to(ROOT).as_posix(),
        GAP_SUMMARY_PATH.relative_to(ROOT).as_posix(),
        TAG_PATH.relative_to(ROOT).as_posix(),
    ])
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"KDAT bytes: {len(kdat)}")
    print(f"Physical object segments: {len(segments)}")
    print(f"Segments with accepted groups: {len(segments_with_groups)}")
    print(f"Accepted groups: {len(groups)}")
    print(f"Inter-group gaps: {len(inter)}")
    print(f"Sprite-reference slots: {sum(int(row['sprite_reference_count']) for row in groups)}")
    print(f"0x0090 candidates: {len(tags)}; printable: {len(printable_tags)}")
    print(f"0x00A4 exact tail records: {a4_tail}; multi-phase: {a4_multi}")
    return 0 if groups else 1


if __name__ == "__main__":
    raise SystemExit(main())
