#!/usr/bin/env python3
"""Audit KDAT candidates for native zero-payload ThingType cases 103 and 134."""
from __future__ import annotations
import argparse
import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_MANIFEST = ROOT / "Saidas/pxg_kdat_true_group_gap_manifest_20261223.csv"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_kdat_native_zero_payload_cases_20261223.csv"
DEFAULT_REPORT = ROOT / "Saidas/pxg_kdat_native_zero_payload_case_audit_20261223.md"
CASES = {
    103: {"tag": 0x0067, "target_rva": "0x28ee50"},
    134: {"tag": 0x0086, "target_rva": "0x28ee50"},
}


def u16(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset:offset + 2], "little")


def find_occurrences(gap: bytes, case_value: int) -> list[dict[str, object]]:
    tag = CASES[case_value]["tag"]
    rows = []
    for offset in range(max(0, len(gap) - 1)):
        if u16(gap, offset) != tag:
            continue
        rows.append({
            "case_value": case_value,
            "tag_hex": f"0x{tag:04x}",
            "target_rva": CASES[case_value]["target_rva"],
            "tag_offset_in_gap": offset,
            "is_gap_tail": int(offset + 2 == len(gap)),
            "preceded_by_pickupable": int(
                offset >= 2 and gap[offset - 2:offset] == b"\x11\x00"
            ),
            "pickupable_then_gap_tail": int(
                offset >= 2 and gap[offset - 2:offset] == b"\x11\x00"
                and offset + 2 == len(gap)
            ),
            "prefix_hex": gap[max(0, offset - 8):offset].hex(" "),
            "suffix_hex": gap[offset + 2:].hex(" "),
        })
    return rows


def self_test() -> int:
    a = find_occurrences(bytes.fromhex("11 00 67 00"), 103)
    assert len(a) == 1 and a[0]["is_gap_tail"] == 1
    assert a[0]["pickupable_then_gap_tail"] == 1
    b = find_occurrences(bytes.fromhex("11 00 86 00 01 02"), 134)
    assert len(b) == 1 and b[0]["is_gap_tail"] == 0
    assert b[0]["preceded_by_pickupable"] == 1
    assert find_occurrences(bytes.fromhex("11 00 67"), 103) == []
    print("Native zero-payload KDAT tag audit self-test passed")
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

    totals: dict[int, Counter[str]] = {case: Counter() for case in CASES}
    distinct_groups: dict[int, set[tuple[int, int]]] = {case: set() for case in CASES}
    rows: list[dict[str, object]] = []
    with args.manifest.open("r", encoding="utf-8-sig", newline="") as handle:
        for group in csv.DictReader(handle):
            gap = bytes.fromhex(group["gap_hex"]) if group["gap_hex"] else b""
            for case_value in CASES:
                for occurrence in find_occurrences(gap, case_value):
                    totals[case_value]["occurrences"] += 1
                    totals[case_value]["gap_tail"] += int(occurrence["is_gap_tail"])
                    totals[case_value]["preceded_by_pickupable"] += int(
                        occurrence["preceded_by_pickupable"]
                    )
                    totals[case_value]["pickupable_then_gap_tail"] += int(
                        occurrence["pickupable_then_gap_tail"]
                    )
                    distinct_groups[case_value].add((
                        int(group["object_index"]), int(group["group_index_in_object"])
                    ))
                    rows.append({
                        "object_index": group["object_index"],
                        "kdat_record_index": group["kdat_record_index"],
                        "group_index_in_object": group["group_index_in_object"],
                        "first_group": group["first_group"],
                        "gap_length": len(gap),
                        **occurrence,
                    })

    args.output.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0]) if rows else [
        "object_index", "kdat_record_index", "group_index_in_object", "case_value"
    ]
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        "# KDAT candidates for native zero-payload ThingType cases 103 and 134",
        "",
        "Date: 2026-12-23",
        "",
        "## Native control-flow evidence",
        "",
        "Cases 103 (0x0067) and 134 (0x0086) both target RVA 0x28EE50 in the native ThingType parser. That handler indexes an internal pointer array, allocates a 16-byte node, writes an internal byte value 1 at node offset +8, installs a vtable pointer, and optionally calls a virtual method on the previous node. The handler does not call any stream readers and does not advance the KDAT input cursor before returning to the parser loop. Thus these case handlers consume no serialized payload bytes; their semantic flag names and downstream meaning remain unknown.",
        "",
        "| Native case | KDAT tag | Occurrences | At exact gap tail | Preceded by Pickupable | Pickupable + tag ending gap | Distinct object/group pairs |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for case_value, info in CASES.items():
        counter = totals[case_value]
        lines.append(
            f"| {case_value} | 0x{int(info['tag']):04x} | {counter['occurrences']:,} | "
            f"{counter['gap_tail']:,} | {counter['preceded_by_pickupable']:,} | "
            f"{counter['pickupable_then_gap_tail']:,} | {len(distinct_groups[case_value]):,} |"
        )
    lines.extend([
        "",
        "The sequence 11 00 is the 10.98 serialized attribute for Pickupable. Exact gap-tail suffixes are particularly useful because the native handlers consume only the U16 tag and immediately continue to the next U16 selector.",
        "",
        "## Interpretation boundary",
        "",
        "The combination of native zero-payload control flow and repeated KDAT Pickupable + tag gap-tail patterns strongly supports associating 0x0067 with case 103 and 0x0086 with case 134. This proves zero-byte payload shape for these parser cases, not the human-readable semantic names of the flags. Preserve the identities separately until their internal flag slots and consumers are traced. Do not invent Redemption 10.98 standard attributes for them.",
        "",
        "## Reproduction",
        "",
        "py pxg_audit_kdat_true_intergroup_gaps.py",
        "py pxg_audit_kdat_native_zero_payload_cases.py --self-test",
        "py pxg_audit_kdat_native_zero_payload_cases.py",
        "",
        f"CSV: {args.output.as_posix()}",
    ])
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:22]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
