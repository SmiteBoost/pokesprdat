#!/usr/bin/env python3
"""Validate native ThingType case-144 (0x0090) payloads against KDAT gaps."""
from __future__ import annotations
import argparse, csv
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "Saidas/pxg_kdat_true_group_gap_manifest_20261223.csv"
OUTPUT = ROOT / "Saidas/pxg_kdat_case144_native_payloads_20261223.csv"
REPORT = ROOT / "Saidas/pxg_kdat_case144_native_payload_audit_20261223.md"

def u16(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset:offset + 2], "little")

def decode_case144(data: bytes, offset: int) -> dict[str, Any] | None:
    if offset < 0 or offset + 6 > len(data) or u16(data, offset) != 0x0090:
        return None
    declared_size, text_length = u16(data, offset + 2), u16(data, offset + 4)
    text_start, text_end = offset + 6, offset + 6 + text_length
    tail_end = text_end + 18
    if declared_size != text_length + 20 or tail_end > len(data):
        return None
    raw_text = data[text_start:text_end]
    if not raw_text or any(value < 0x20 or value > 0x7E for value in raw_text):
        return None
    tail = data[text_end:tail_end]
    a, b = tail[16], tail[17]
    return {
        "declared_size": declared_size, "text_length": text_length,
        "label": raw_text.decode("ascii"),
        "value_a_u64": int.from_bytes(tail[:8], "little"),
        "value_b_u64": int.from_bytes(tail[8:16], "little"),
        "flag_a_raw": a, "flag_b_raw": b,
        "flag_a_bool": int(a != 0), "flag_b_bool": int(b != 0),
        "first_u64_low_byte": tail[0], "record_end": tail_end,
    }

def self_test() -> int:
    record = (bytes.fromhex("90 00 1a 00 06 00") + b"Addons"
        + (0x1122334455667788).to_bytes(8, "little")
        + (0x8877665544332211).to_bytes(8, "little") + bytes((0, 2)))
    d = decode_case144(record, 0)
    assert d is not None and d["label"] == "Addons" and d["declared_size"] == 26
    assert d["value_a_u64"] == 0x1122334455667788
    assert d["value_b_u64"] == 0x8877665544332211
    assert d["flag_a_bool"] == 0 and d["flag_b_bool"] == 1
    assert d["record_end"] == len(record)
    assert decode_case144(record[:-1], 0) is None
    print("Native ThingAttr case 144 payload self-test passed")
    return 0

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    if args.self_test:
        return self_test()

    rows, labels = [], Counter()
    candidates = size_matches = printable = tail_fits = accepted = 0
    first_u64_low_zero = value_a_nonzero = value_b_nonzero = 0
    flag_a_values, flag_b_values = Counter(), Counter()
    group_keys = set()
    with args.manifest.open("r", encoding="utf-8-sig", newline="") as handle:
        for gr in csv.DictReader(handle):
            gap = bytes.fromhex(gr["gap_hex"]) if gr["gap_hex"] else b""
            for off in range(max(0, len(gap) - 1)):
                if gap[off:off + 2] != b"\x90\x00":
                    continue
                candidates += 1
                if off + 6 > len(gap):
                    continue
                declared, text_len = u16(gap, off + 2), u16(gap, off + 4)
                if declared == text_len + 20:
                    size_matches += 1
                text_end = off + 6 + text_len
                if text_end > len(gap):
                    continue
                raw = gap[off + 6:text_end]
                if raw and all(0x20 <= x <= 0x7e for x in raw):
                    printable += 1
                if text_end + 18 > len(gap):
                    continue
                tail_fits += 1
                d = decode_case144(gap, off)
                if d is None:
                    continue
                accepted += 1
                first_u64_low_zero += int(d["first_u64_low_byte"] == 0)
                value_a_nonzero += int(d["value_a_u64"] != 0)
                value_b_nonzero += int(d["value_b_u64"] != 0)
                flag_a_values[d["flag_a_raw"]] += 1
                flag_b_values[d["flag_b_raw"]] += 1
                labels[d["label"]] += 1
                group_keys.add((int(gr["object_index"]), int(gr["group_index_in_object"])))
                rows.append({
                    "object_index": gr["object_index"], "kdat_record_index": gr["kdat_record_index"],
                    "group_index_in_object": gr["group_index_in_object"], "first_group": gr["first_group"],
                    "marker_offset": gr["marker_offset"], "gap_length": len(gap), "tag_offset_in_gap": off,
                    "declared_size": d["declared_size"], "text_length": d["text_length"], "label": d["label"],
                    "value_a_u64": d["value_a_u64"], "value_b_u64": d["value_b_u64"],
                    "flag_a_raw": d["flag_a_raw"], "flag_a_bool": d["flag_a_bool"],
                    "flag_b_raw": d["flag_b_raw"], "flag_b_bool": d["flag_b_bool"],
                    "record_end_at_gap_tail": int(d["record_end"] == len(gap)),
                })
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0]) if rows else ["object_index", "kdat_record_index", "group_index_in_object"]
    with args.output.open("w", encoding="utf-8", newline="") as h:
        w = csv.DictWriter(h, fieldnames=fields); w.writeheader(); w.writerows(rows)
    tail_count = sum(int(r["record_end_at_gap_tail"]) for r in rows)
    lines = [
        "# KDAT native ThingAttr case-144 (0x0090) payload audit", "",
        "Native PE64 case 144 targets RVA 0x28FB9C and reads U16 size, U16-length-prefixed string, U64, U64, U8->bool, U8->bool.",
        "Wire layout: 90 00 | u16_size | u16_text_length | text | u64 | u64 | bool_u8 | bool_u8.",
        "The native size equals text_length + 20 (two-byte string length plus 18-byte tail).", "",
        f"- Raw 0x0090 candidates: {candidates:,}",
        f"- Size equation matches: {size_matches:,}",
        f"- Printable non-empty strings: {printable:,}",
        f"- Candidates with 18-byte tail available: {tail_fits:,}",
        f"- Fully decoded native records: {accepted:,}",
        f"- Distinct object/group pairs: {len(group_keys):,}",
        f"- First U64 low byte zero: {first_u64_low_zero:,}/{accepted:,}",
        f"- Non-zero first U64: {value_a_nonzero:,}; second U64: {value_b_nonzero:,}",
        f"- Records ending at gap boundary: {tail_count:,}",
        f"- First bool raw values: {dict(sorted(flag_a_values.items()))}",
        f"- Second bool raw values: {dict(sorted(flag_b_values.items()))}", "",
        "| Label | Count |", "|---|---:|",
    ]
    lines.extend(f"| {label} | {count:,} |" for label, count in labels.most_common(30))
    lines.extend(["", "Interpretation: the field widths and size equation structurally match the native handler. The meanings of both U64 fields and both flags remain unknown; do not map them to Redemption fields yet.",
        "The older tagged-string scanner's required zero byte immediately after text is actually the low byte of the first U64 under this layout, not a NUL terminator. This audit measures that selection bias.",
        "", "Reproduction: run pxg_audit_kdat_true_intergroup_gaps.py, then pxg_audit_kdat_native_case144.py --self-test and pxg_audit_kdat_native_case144.py.",
        f"CSV: {args.output}"])
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:20]))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
