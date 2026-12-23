#!/usr/bin/env python3
"""Audit KDAT gap-tail candidates for native direct-reader ThingType cases."""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_MANIFEST = ROOT / "Saidas/pxg_kdat_true_group_gap_manifest_20261223.csv"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_kdat_direct_reader_case_candidates_20261223.csv"
DEFAULT_REPORT = ROOT / "Saidas/pxg_kdat_direct_reader_case_candidates_20261223.md"

# These widths come from the native ThingType parser reader helpers:
# case 100: U8 (0x46FFB0), case 128: U32 (0x470130), case 174: U64 (0x470240).
CASES = {
    100: {"tag": 0x0064, "payload_width": 1, "reader": "U8", "target_rva": "0x28F0D3"},
    128: {"tag": 0x0080, "payload_width": 4, "reader": "U32", "target_rva": "0x290170"},
    174: {"tag": 0x00AE, "payload_width": 8, "reader": "U64", "target_rva": "0x290C07"},
}
PICKUPABLE = b"\x11\x00"


def find_occurrences(gap: bytes, case_value: int, object_index: int,
                     group_index: int, record_index: int) -> list[dict[str, object]]:
    info = CASES[case_value]
    tag = int(info["tag"])
    width = int(info["payload_width"])
    rows: list[dict[str, object]] = []
    for offset in range(max(0, len(gap) - 1)):
        if gap[offset:offset + 2] != tag.to_bytes(2, "little"):
            continue
        payload_start = offset + 2
        payload_end = payload_start + width
        fits = payload_end <= len(gap)
        exact_tail = fits and payload_end == len(gap)
        value = int.from_bytes(gap[payload_start:payload_end], "little") if fits else None
        preceded = offset >= 2 and gap[offset - 2:offset] == PICKUPABLE
        rows.append({
            "object_index": object_index,
            "group_index_in_object": group_index,
            "kdat_record_index": record_index,
            "native_case": case_value,
            "tag_hex": f"0x{tag:04x}",
            "native_target_rva": info["target_rva"],
            "native_reader": info["reader"],
            "payload_width": width,
            "tag_offset_in_gap": offset,
            "payload_fits": int(fits),
            "payload_value": value if value is not None else "",
            "exact_gap_tail": int(exact_tail),
            "preceded_by_pickupable": int(preceded),
            "pickupable_then_exact_tail": int(preceded and exact_tail),
            "bytes_after_payload": len(gap) - payload_end if fits else "",
        })
    return rows


def self_test() -> int:
    # Case 100: U8 payload, exact tail.
    a = find_occurrences(bytes.fromhex("11 00 64 00 7f"), 100, 1, 2, 3)
    assert len(a) == 1 and a[0]["payload_value"] == 127
    assert a[0]["exact_gap_tail"] == 1 and a[0]["pickupable_then_exact_tail"] == 1
    # Case 128: U32 payload with bytes after it.
    b = find_occurrences(bytes.fromhex("80 00 78 56 34 12 aa"), 128, 1, 2, 3)
    assert len(b) == 1 and b[0]["payload_value"] == 0x12345678
    assert b[0]["exact_gap_tail"] == 0
    # Case 174: truncated U64 payload must not be read as a value.
    c = find_occurrences(bytes.fromhex("ae 00 01 02"), 174, 1, 2, 3)
    assert len(c) == 1 and c[0]["payload_fits"] == 0 and c[0]["payload_value"] == ""
    print("Native direct-reader KDAT candidate audit self-test passed")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()
    if args.self_test:
        return self_test()

    rows: list[dict[str, object]] = []
    totals = {case: Counter() for case in CASES}
    tail_values = {case: Counter() for case in CASES}
    pairs = {case: set() for case in CASES}
    with args.manifest.open("r", encoding="utf-8-sig", newline="") as handle:
        for group in csv.DictReader(handle):
            gap = bytes.fromhex(group["gap_hex"]) if group["gap_hex"] else b""
            for case_value in CASES:
                found = find_occurrences(
                    gap, case_value, int(group["object_index"]),
                    int(group["group_index_in_object"]), int(group["kdat_record_index"])
                )
                for row in found:
                    rows.append(row)
                    c = totals[case_value]
                    c["occurrences"] += 1
                    c["payload_fits"] += int(row["payload_fits"])
                    c["exact_gap_tail"] += int(row["exact_gap_tail"])
                    c["preceded_by_pickupable"] += int(row["preceded_by_pickupable"])
                    c["pickupable_then_exact_tail"] += int(row["pickupable_then_exact_tail"])
                    pairs[case_value].add((row["object_index"], row["group_index_in_object"]))
                    if row["exact_gap_tail"]:
                        tail_values[case_value][row["payload_value"]] += 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0]) if rows else [
        "object_index", "group_index_in_object", "kdat_record_index", "native_case"
    ]
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        "# Native direct-reader case candidates in physical KDAT gaps", "",
        "Date: 2026-12-23", "",
        "The native switch table identifies the reader widths below. This audit tests the same-numbered KDAT U16 byte-pairs as candidates; numeric equality alone is not proof of tag identity.", "",
        "| Native case | Candidate tag | Reader | Occurrences | Payload fits | Exact gap tail | Preceded by Pickupable | Pickupable + exact tail | Distinct object/group pairs |",
        "|---:|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for case_value, info in CASES.items():
        c = totals[case_value]
        lines.append(
            f"| {case_value} | 0x{int(info['tag']):04x} | {info['reader']} | "
            f"{c['occurrences']:,} | {c['payload_fits']:,} | {c['exact_gap_tail']:,} | "
            f"{c['preceded_by_pickupable']:,} | {c['pickupable_then_exact_tail']:,} | "
            f"{len(pairs[case_value]):,} |"
        )
    lines.extend(["", "## Exact-tail payload values", ""])
    for case_value, info in CASES.items():
        values = tail_values[case_value]
        lines.append(f"### Case {case_value} / 0x{int(info['tag']):04x} ({info['reader']})")
        lines.append("")
        lines.append("Top exact-tail values: " + (
            ", ".join(f"`{value}` ({count})" for value, count in values.most_common(20))
            if values else "none"
        ))
        lines.append("")
    lines.extend([
        "## Interpretation boundary", "",
        "An exact gap-tail match means the candidate tag plus the native reader width ends at the next accepted FF FF group boundary. This is stronger than finding the two bytes anywhere in a gap, but remains a candidate association until corroborated by native object layout/consumer evidence and repeated KDAT patterns. Do not map any field to a Redemption attribute from this report alone.", "",
        "Reproduction:", "",
        "```powershell",
        "py pxg_audit_kdat_true_intergroup_gaps.py",
        "py pxg_audit_kdat_direct_reader_case_candidates.py --self-test",
        "py pxg_audit_kdat_direct_reader_case_candidates.py",
        "```", "",
        f"CSV: {args.output.as_posix()}",
    ])
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:15]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
