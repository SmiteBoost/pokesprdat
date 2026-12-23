#!/usr/bin/env python3
"""Inspect 0x00A4 records in exact KDAT group gaps.

Run after pxg_audit_kdat_true_intergroup_gaps.py:
    py pxg_audit_kdat_a4_animation_tail.py

A marker is called a tail candidate only when its 6-byte record ends exactly
at the next accepted FF FF group marker.
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "Saidas/pxg_kdat_true_group_gap_manifest_20261223.csv"
OCCURRENCES = ROOT / "Saidas/pxg_kdat_a4_occurrences_20261223.csv"
SUMMARY = ROOT / "Saidas/pxg_kdat_a4_tail_summary_20261223.csv"
REPORT = ROOT / "Saidas/pxg_kdat_a4_animation_tail_audit_20261223.md"


def write_csv(path: Path, rows: list[dict[str, object]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def decode_native_case164_payload(payload: bytes) -> tuple[int, int, bool, int]:
    """Decode the native ThingAttr case 164 payload: U8, bool-U8, U16."""
    if len(payload) != 4:
        raise ValueError("case 164 payload must contain exactly four bytes")
    first_u8 = payload[0]
    second_u8_raw = payload[1]
    second_u8_bool = second_u8_raw != 0
    final_u16 = int.from_bytes(payload[2:4], "little")
    return first_u8, second_u8_raw, second_u8_bool, final_u16


def self_test() -> int:
    assert decode_native_case164_payload(bytes.fromhex("01 00 28 00")) == (1, 0, False, 40)
    assert decode_native_case164_payload(bytes.fromhex("00 01 3c 00")) == (0, 1, True, 60)
    print("Native ThingAttr case 164 payload self-test passed")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()

    occurrences: list[dict[str, object]] = []
    tail_counter: Counter[tuple[int, int, bool, int]] = Counter()
    phase_tail: Counter[str] = Counter()

    with INPUT.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            gap = bytes.fromhex(row["gap_hex"])
            phases = int(row["animation_phases"])
            for offset in range(max(0, len(gap) - 5)):
                if gap[offset] != 0xA4 or gap[offset + 1] != 0x00:
                    continue
                payload = gap[offset + 2:offset + 6]
                value_a = int.from_bytes(payload[:2], "little")
                value_b = int.from_bytes(payload[2:], "little")
                native_u8_0, native_u8_1_raw, native_u8_1_bool, native_u16 = (
                    decode_native_case164_payload(payload)
                )
                is_tail = offset + 6 == len(gap)
                record = {
                    "object_index": row["object_index"],
                    "kdat_record_index": row["kdat_record_index"],
                    "object_label_sample": row["object_label_sample"],
                    "marker_offset": row["marker_offset"],
                    "gap_length": len(gap),
                    "tag_offset_in_gap": offset,
                    "animation_phases": phases,
                    # Legacy composite retained for backwards comparison only.
                    "field_a_u16_legacy_composite": value_a,
                    "field_b_u16": value_b,
                    "native_case164_u8_0": native_u8_0,
                    "native_case164_u8_1_raw": native_u8_1_raw,
                    "native_case164_u8_1_bool": int(native_u8_1_bool),
                    "native_case164_u16": native_u16,
                    "six_byte_record_at_gap_tail": int(is_tail),
                    "bytes_after_record": len(gap) - offset - 6,
                }
                occurrences.append(record)
                if is_tail:
                    tail_counter[(phases, native_u8_0, native_u8_1_bool, native_u16)] += 1
                    phase_tail["phases_gt_1" if phases > 1 else "phase_1"] += 1

    fields = list(occurrences[0]) if occurrences else []
    write_csv(OCCURRENCES, occurrences, fields)

    summary_rows = [
        {
            "animation_phases": phases,
            "native_case164_u8_0": u8_0,
            "native_case164_u8_1_bool": int(u8_1_bool),
            "native_case164_u16": value_u16,
            "occurrences": count,
        }
        for (phases, u8_0, u8_1_bool, value_u16), count in tail_counter.most_common()
    ]
    write_csv(SUMMARY, summary_rows, [
        "animation_phases", "native_case164_u8_0",
        "native_case164_u8_1_bool", "native_case164_u16", "occurrences"
    ])

    tail_count = sum(tail_counter.values())
    lines = [
        "# KDAT 0x00A4 tail-record audit",
        "",
        "Date: 2026-12-23",
        "",
        f"- Total 0x00A4 candidate occurrences in exact gaps: **{len(occurrences):,}**",
        f"- Six-byte records ending exactly at the next FF FF group: **{tail_count:,}**",
        f"- Tail records before groups with more than one phase: **{phase_tail['phases_gt_1']:,}**",
        f"- Tail records before one-phase groups: **{phase_tail['phase_1']:,}**",
        f"- Non-tail occurrences inside larger gap data: **{len(occurrences) - tail_count:,}**",
        "",
        "## Most frequent tail records",
        "",
        "| Phases | Native U8 #1 | Native bool U8 #2 | Native U16 | Count |",
        "|---:|---:|---:|---:|---:|",
    ]
    for row in summary_rows[:30]:
        lines.append(
            f"| {row['animation_phases']} | {row['native_case164_u8_0']} | "
            f"{row['native_case164_u8_1_bool']} | {row['native_case164_u16']} | "
            f"{row['occurrences']:,} |"
        )
    lines.extend([
        "",
        "## Interpretation boundary",
        "",
        "The native PE64 ThingType U16 dispatch table identifies 0x00A4 (case 164) as a real attribute case. In the parser at RVA 0x28ECD0, case 164 targets RVA 0x28F997 and reads U8 (helper 0x46FFB0), U8 (0x46FFB0), then U16 (0x470070). The second U8 is normalized to boolean with TEST/SETNE before storage. Its exact six-byte wire layout is therefore `A4 00 | u8 | bool-u8 | u16`, matching the KDAT record length exactly.",
        "",
        "The previous `field_a_u16` was only a little-endian composite of the first two payload bytes; it is not one native U16 field. The previous `field_b_u16` is the final native U16. The script now emits the native field interpretation and retains the old composite only as a compatibility column in the occurrence CSV.",
        "",
        "The phase correlation is calculated from the corrected physical-segment manifest; earlier global-pointer totals are superseded. A total of 1,345 / 1,369 exact-tail records precede groups with more than one phase. This supports an animation-related role, but does not name the attribute or establish units/semantics of its U8/U8/U16 fields.",
        "",
        "This is not yet a decoded standard Redemption Animator record. Do not copy these values directly into the Redemption Animator structure without a semantic conversion.",
        "The 0x00A4 byte pair also occurs inside larger gap regions, so searching for the bytes alone is not a parser. The exact tail-position constraint is the stronger signal.",
        "",
        "## Reproduction",
        "",
        "```powershell",
        "py pxg_audit_kdat_true_intergroup_gaps.py",
        "py pxg_audit_kdat_a4_animation_tail.py --self-test",
        "py pxg_audit_kdat_a4_animation_tail.py",
        "```",
        "",
        "Outputs:",
        "",
        f"- `{OCCURRENCES.relative_to(ROOT).as_posix()}`",
        f"- `{SUMMARY.relative_to(ROOT).as_posix()}`",
    ])
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"0x00A4 occurrences: {len(occurrences)}")
    print(f"Tail records: {tail_count}")
    print(f"Tail with phases > 1: {phase_tail['phases_gt_1']}")
    print(f"Tail with phase 1: {phase_tail['phase_1']}")
    return 0 if occurrences else 1


if __name__ == "__main__":
    raise SystemExit(main())
