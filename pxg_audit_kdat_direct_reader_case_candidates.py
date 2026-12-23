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
    0: {"tag": 0x0000, "payload_width": 2, "reader": "U16", "target_rva": "see-native-fingerprint"},
    9: {"tag": 0x0009, "payload_width": 2, "reader": "U16", "target_rva": "see-native-fingerprint"},
    10: {"tag": 0x000A, "payload_width": 2, "reader": "U16", "target_rva": "see-native-fingerprint"},
    22: {"tag": 0x0016, "payload_width": 4, "reader": "U16x2", "target_rva": "see-native-fingerprint"},
    25: {"tag": 0x0019, "payload_width": 4, "reader": "U16x2", "target_rva": "see-native-fingerprint"},
    26: {"tag": 0x001A, "payload_width": 2, "reader": "U16", "target_rva": "see-native-fingerprint"},
    29: {"tag": 0x001D, "payload_width": 2, "reader": "U16", "target_rva": "see-native-fingerprint"},
    33: {"tag": 0x0021, "payload_width": 2, "reader": "U16", "target_rva": "see-native-fingerprint"},
    100: {"tag": 0x0064, "payload_width": 1, "reader": "U8", "target_rva": "0x28F0D3"},
    104: {"tag": 0x0068, "payload_width": 4, "reader": "U16x2", "target_rva": "see-native-fingerprint"},
    128: {"tag": 0x0080, "payload_width": 4, "reader": "U32", "target_rva": "0x290170"},
    132: {"tag": 0x0084, "payload_width": 4, "reader": "U16x2", "target_rva": "see-native-fingerprint"},
    133: {"tag": 0x0085, "payload_width": 4, "reader": "U16x2", "target_rva": "see-native-fingerprint"},
    156: {"tag": 0x009C, "payload_width": 2, "reader": "U16", "target_rva": "see-native-fingerprint"},
    162: {"tag": 0x00A2, "payload_width": 2, "reader": "U8x2", "target_rva": "see-native-fingerprint"},
    164: {"tag": 0x00A4, "payload_width": 4, "reader": "U8+bool-U8+U16", "target_rva": "0x28F997"},
    168: {"tag": 0x00A8, "payload_width": 1, "reader": "U8", "target_rva": "see-native-fingerprint"},
    173: {"tag": 0x00AD, "payload_width": 4, "reader": "U16x2", "target_rva": "see-native-fingerprint"},
    174: {"tag": 0x00AE, "payload_width": 8, "reader": "U64", "target_rva": "0x290C07"},
    177: {"tag": 0x00B1, "payload_width": 2, "reader": "U16", "target_rva": "see-native-fingerprint"},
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
    # Existing candidates: U8, U32 and U64 exact-tail/truncation cases.
    a = find_occurrences(bytes.fromhex("11 00 64 00 7f"), 100, 1, 2, 3)
    assert len(a) == 1 and a[0]["payload_value"] == 127
    assert a[0]["exact_gap_tail"] == 1 and a[0]["pickupable_then_exact_tail"] == 1
    b = find_occurrences(bytes.fromhex("80 00 78 56 34 12 aa"), 128, 1, 2, 3)
    assert len(b) == 1 and b[0]["payload_value"] == 0x12345678
    assert b[0]["exact_gap_tail"] == 0
    c = find_occurrences(bytes.fromhex("ae 00 01 02"), 174, 1, 2, 3)
    assert len(c) == 1 and c[0]["payload_fits"] == 0 and c[0]["payload_value"] == ""

    # Newly covered simple direct-reader fingerprints.
    d = find_occurrences(bytes.fromhex("a8 00 50"), 168, 1, 2, 3)
    assert len(d) == 1 and d[0]["payload_value"] == 80 and d[0]["exact_gap_tail"] == 1
    e = find_occurrences(bytes.fromhex("a2 00 01 02"), 162, 1, 2, 3)
    assert len(e) == 1 and e[0]["payload_value"] == 0x0201 and e[0]["exact_gap_tail"] == 1
    f = find_occurrences(bytes.fromhex("16 00 34 12 78 56"), 22, 1, 2, 3)
    assert len(f) == 1 and f[0]["payload_value"] == 0x56781234 and f[0]["exact_gap_tail"] == 1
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
        "This audit tests same-numbered KDAT U16 byte-pairs against fixed-width payload estimates from native direct-reader fingerprints. Numeric equality and exact gap-tail alignment are triage evidence, not proof of tag identity.", "",
        "| Native case | Candidate tag | Reader | Width | Occurrences | Payload fits | Exact gap tail | Preceded by Pickupable | Pickupable + exact tail | Distinct object/group pairs |",
        "|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for case_value, info in CASES.items():
        c = totals[case_value]
        lines.append(
            f"| {case_value} | 0x{int(info['tag']):04x} | {info['reader']} | {info['payload_width']} | "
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
        "An exact gap-tail match means the candidate tag plus the fixed-width estimate ends at the next accepted FF FF group boundary. Cases with multiple reader calls are represented by an aggregate fixed-width estimate; conditional branches and nested payload semantics may make that estimate incomplete. Treat this report as a prioritization aid only. Do not map any field to a Redemption attribute from this report alone.", "",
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
