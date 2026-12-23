#!/usr/bin/env python3
"""Scan mapped KDAT object intervals for frame-group candidate blocks.

Run from repository root:
    py pxg_scan_kdat_frame_groups.py

The scanner accepts a block only when its group cardinality matches the exact
number of following 8-byte entries and every u32 entry resolves to a valid
sprite KIDX index. It excludes the unresolved object pointer with no KDAT
record mapping. Prefix/attribute semantics remain intentionally undecoded.
"""
from __future__ import annotations

import base64
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KDAT_JSONL = ROOT / "Saidas/pxg_kdat_record_dump/kdat_records.jsonl"
POINTER_MAP = ROOT / "Saidas/pxg_kidx_kdat_pointer_map.csv"
KIDX_MAP = ROOT / "Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv"
GROUP_OUT = ROOT / "Saidas/pxg_kdat_frame_group_manifest_20261222.csv"
MULTI_OUT = ROOT / "Saidas/pxg_kdat_frame_group_manifest_multi_20261222.csv"
OBJECT_OUT = ROOT / "Saidas/pxg_kdat_frame_group_object_summary_20261222.csv"
REPORT_OUT = ROOT / "Saidas/pxg_kdat_frame_group_scan_20261222.md"


def read_pointers(path: Path) -> list[dict[str, object]]:
    rows = []
    # Only the first numeric columns are needed; the labels column may contain
    # malformed quotes or embedded newlines in this historical CSV.
    for line in path.read_text(encoding="utf-8-sig").splitlines()[1:]:
        fields = line.split(",", 6)
        if len(fields) < 3 or not fields[2].strip():
            continue
        try:
            object_id = int(fields[0])
            start = int(fields[1])
            record_id = int(fields[2])
        except ValueError:
            continue
        labels = fields[6] if len(fields) > 6 else ""
        labels = " ".join(labels.replace('"', "").split())[:140]
        rows.append({
            "object": object_id,
            "start": start,
            "record": record_id,
            "labels": labels,
        })
    rows.sort(key=lambda row: int(row["start"]))
    starts = [int(row["start"]) for row in rows]
    if len(starts) != len(set(starts)):
        raise ValueError("Duplicate mapped KDAT object pointer offsets")
    return rows


def write_csv(path: Path, rows: list[dict[str, object]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    with KIDX_MAP.open("r", encoding="utf-8-sig", newline="") as handle:
        valid_kidx = {
            int(row["kidx_index"])
            for row in csv.DictReader(handle)
            if 2967 <= int(row["kidx_index"]) < 294904
            and row["status"] == "MATCH"
        }

    pointers = read_pointers(POINTER_MAP)
    records = []
    with KDAT_JSONL.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                row = json.loads(line)
                records.append((
                    int(row["offset"]),
                    base64.b64decode(row["data_b64"]),
                ))
    records.sort(key=lambda item: item[0])
    if not records:
        raise ValueError("No KDAT physical records were loaded")

    kdat_end = max(offset + len(data) for offset, data in records)
    kdat = bytearray(kdat_end)
    for offset, data in records:
        kdat[offset:offset + len(data)] = data

    groups: list[dict[str, object]] = []
    objects: dict[int, dict[str, object]] = defaultdict(lambda: {
        "record": -1, "labels": "", "group_blocks": 0,
        "sprite_references": 0, "single_reference_groups": 0,
        "multi_reference_groups": 0, "nonunit_groups": 0,
        "max_group_size": 0,
    })
    invalid_candidates = 0
    overflow_candidates = 0

    for index, pointer in enumerate(pointers):
        start = int(pointer["start"])
        end = int(pointers[index + 1]["start"]) if index + 1 < len(pointers) else kdat_end
        marker = start

        while marker + 8 < end:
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

            real_size = desc[2] if nonunit else ""
            if nonunit:
                layers, px, py, pz, phases = desc[3:8]
            else:
                layers, px, py, pz, phases = desc[2:7]

            count = width * height * layers * px * py * pz * phases
            if count < 1 or count > 4096:
                overflow_candidates += 1
                marker += 1
                continue

            refs_start = marker + 2 + desc_len
            refs_end = refs_start + count * 8
            if refs_end > end:
                marker += 1
                continue

            entries = []
            valid = True
            for pos in range(refs_start, refs_end, 8):
                sprite_kidx = int.from_bytes(kdat[pos:pos + 4], "little")
                field_a = int.from_bytes(kdat[pos + 4:pos + 6], "little")
                field_b = int.from_bytes(kdat[pos + 6:pos + 8], "little")
                if sprite_kidx not in valid_kidx:
                    valid = False
                    break
                entries.append(f"{sprite_kidx}:{field_a},{field_b}")

            if not valid:
                invalid_candidates += 1
                marker += 1
                continue

            label = str(pointer["labels"])
            groups.append({
                "object_index": pointer["object"],
                "kdat_record_index": pointer["record"],
                "object_label_sample": label,
                "object_start": start,
                "object_end": end,
                "marker_offset": marker - start,
                "absolute_marker": marker,
                "width": width,
                "height": height,
                "real_size": real_size,
                "layers": layers,
                "pattern_x": px,
                "pattern_y": py,
                "pattern_z": pz,
                "animation_phases": phases,
                "sprite_reference_count": count,
                "valid_sprite_references": count,
                "refs_absolute_start": refs_start,
                "refs_absolute_end": refs_end,
                "wrapper_prefix_hex": bytes(kdat[max(start, marker - 8):marker]).hex(" "),
                "sprite_entries": ";".join(entries),
                "confidence": (
                    "MULTI_REFERENCE_BLOCK" if count >= 2
                    else "SINGLE_REFERENCE_CANDIDATE"
                ),
            })

            aggregate = objects[int(pointer["object"])]
            aggregate["record"] = int(pointer["record"])
            aggregate["labels"] = label
            aggregate["group_blocks"] += 1
            aggregate["sprite_references"] += count
            aggregate["max_group_size"] = max(
                int(aggregate["max_group_size"]), count
            )
            if count == 1:
                aggregate["single_reference_groups"] += 1
            else:
                aggregate["multi_reference_groups"] += 1
            if nonunit:
                aggregate["nonunit_groups"] += 1

            marker = refs_end

    object_rows = [{
        "object_index": object_id,
        "kdat_record_index": item["record"],
        "object_label_sample": item["labels"],
        "group_blocks": item["group_blocks"],
        "sprite_references": item["sprite_references"],
        "single_reference_groups": item["single_reference_groups"],
        "multi_reference_groups": item["multi_reference_groups"],
        "nonunit_groups": item["nonunit_groups"],
        "max_group_size": item["max_group_size"],
    } for object_id, item in objects.items()]
    object_rows.sort(key=lambda row: int(row["group_blocks"]), reverse=True)

    group_fields = list(groups[0])
    object_fields = list(object_rows[0])
    multi_rows = [
        row for row in groups if int(row["sprite_reference_count"]) >= 2
    ]
    write_csv(GROUP_OUT, groups, group_fields)
    write_csv(MULTI_OUT, multi_rows, group_fields)
    write_csv(OBJECT_OUT, object_rows, object_fields)

    reference_total = sum(int(row["sprite_reference_count"]) for row in groups)
    multi_references = sum(
        int(row["sprite_reference_count"]) for row in multi_rows
    )
    report = f"""# KDAT frame-group scan (corrected)

Physical KDAT records: {len(records)}
Absolute KDAT span: {kdat_end}
Mapped KDAT object intervals: {len(pointers)}
Valid sprite KIDX indices: {len(valid_kidx)}
Accepted groups: {len(groups)}
Sprite references: {reference_total}
Multi-reference groups: {len(multi_rows)}
References in multi-reference groups: {multi_references}
Single-reference candidates: {len(groups) - len(multi_rows)}
Objects with groups: {len(object_rows)}
Groups with width or height > 1: {sum(int(r["nonunit_groups"]) for r in object_rows)}
Rejected invalid-KIDX candidates: {invalid_candidates}
Rejected zero/oversize products: {overflow_candidates}

Layout candidate:
FF FF | width | height | [realSize if width/height > 1] |
layers | patternX | patternY | patternZ | animationPhases |
N * (u32 KIDX | u16 field A | u16 field B)

The seven logical group fields predict the exact number of following
8-byte entries, and every accepted u32 entry resolves to the valid sprite
KIDX table. Single-reference groups remain lower-confidence candidates.

Prefix/attribute bytes, category mapping, optional realSize, animation
payloads, and the semantics of fields A/B are not fully decoded.
"""

    REPORT_OUT.write_text(report, encoding="utf-8")
    print(f"Mapped object intervals: {len(pointers)}")
    print(f"Physical KDAT records: {len(records)}")
    print(f"Accepted groups: {len(groups)}")
    print(f"Sprite references: {reference_total}")
    print(f"Multi-reference groups: {len(multi_rows)}")
    print(f"Objects with groups: {len(object_rows)}")
    print(f"Rejected invalid KIDX candidates: {invalid_candidates}")
    print(f"Rejected zero/oversize products: {overflow_candidates}")
    return 0 if groups else 1


if __name__ == "__main__":
    raise SystemExit(main())
