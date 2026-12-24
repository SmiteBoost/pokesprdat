#!/usr/bin/env python3
"""Parse the known PXG records at the end of a physical KDAT group gap.

The standard 10.98 attribute prefix is decoded with the existing audited
reader. Known PXG records are then consumed sequentially from that exact
boundary. Unknown bytes are never scanned for signatures or discarded.
"""
from __future__ import annotations

import argparse
import csv
import json
import struct
from pathlib import Path
from typing import Any

from pxg_decode_kdat_attribute_prefixes import decode_gap

INPUT = Path(__file__).resolve().parent / "Saidas/pxg_kdat_true_intergroup_gap_manifest_20261223.csv"
OUTPUT = Path(__file__).resolve().parent / "Saidas/pxg_kdat_sequential_gap_parse_20261224.jsonl"

TAG_ZERO_PAYLOAD = {0x0067, 0x0086}
TAG_CASE100_OPACITY = 0x0064
TAG_CASE144_MARKET_DATA = 0x0090
TAG_CASE164_ANIMATION = 0x00A4


class ParseError(ValueError):
    pass


def _u16(data: bytes, offset: int) -> int:
    return struct.unpack_from("<H", data, offset)[0]


def parse_pxg_records(data: bytes, start: int) -> dict[str, Any]:
    """Consume only a contiguous sequence of recognized records at start."""
    offset = start
    records: list[dict[str, Any]] = []
    stop_reason = "end_of_gap"

    while offset < len(data):
        record_start = offset
        if len(data) - offset < 2:
            stop_reason = "unknown_or_short_tail"
            break
        tag = _u16(data, offset)

        if tag in TAG_ZERO_PAYLOAD:
            offset += 2
            records.append({
                "tag": tag, "kind": "native_zero_payload_case",
                "native_case": 103 if tag == 0x0067 else 134,
                "payload_hex": "",
                "offset": record_start, "length": 2,
            })
            continue

        if tag == TAG_CASE100_OPACITY:
            if len(data) - offset < 3:
                stop_reason = "truncated_case100_u8"
                break
            value = data[offset + 2]
            offset += 3
            records.append({
                "tag": tag, "kind": "opacity_percentage",
                "native_case": 100, "raw_u8": value,
                "normalized_float": value * 0.01,
                "payload_hex": data[record_start + 2:offset].hex(),
                "offset": record_start, "length": 3,
                "semantic_status": "native_member_0x8C_confirmed; target_DAT_mapping_not_confirmed",
            })
            continue

        if tag == TAG_CASE144_MARKET_DATA:
            if len(data) - offset < 4:
                stop_reason = "truncated_case144_header"
                break
            size = _u16(data, offset + 2)
            text_len_pos = offset + 4
            if len(data) - text_len_pos < 2:
                stop_reason = "truncated_case144_string_length"
                break
            text_len = _u16(data, text_len_pos)
            expected_size = text_len + 20
            total_length = 2 + 2 + expected_size
            if size != expected_size:
                stop_reason = "case144_size_equation_mismatch"
                break
            if len(data) - offset < total_length:
                stop_reason = "truncated_case144_record"
                break
            text_start = offset + 6
            text_end = text_start + text_len
            tail = data[text_end:text_end + 18]
            if len(tail) != 18:
                stop_reason = "truncated_case144_tail"
                break
            u64_a, u64_b = struct.unpack_from("<QQ", tail, 0)
            flag_a, flag_b = tail[16], tail[17]
            offset += total_length
            records.append({
                "tag": tag, "kind": "market_data_opaque",
                "native_case": 144, "declared_size": size,
                "label_length": text_len,
                "label_hex": data[text_start:text_end].hex(),
                "label_utf8": data[text_start:text_end].decode("utf-8", errors="replace"),
                "value_u64_a": u64_a, "value_u64_b": u64_b,
                "flag_a_raw": flag_a, "flag_b_raw": flag_b,
                "payload_hex": data[record_start + 2:offset].hex(),
                "offset": record_start, "length": total_length,
                "semantic_status": "fields_preserved; U64_and_flags_semantics_unresolved",
            })
            continue

        if tag == TAG_CASE164_ANIMATION:
            if len(data) - offset < 6:
                stop_reason = "truncated_case164_record"
                break
            first_u8, bool_raw, value_u16 = struct.unpack_from("<BBH", data, offset + 2)
            offset += 6
            records.append({
                "tag": tag, "kind": "animation_related_opaque",
                "native_case": 164, "field_u8": first_u8,
                "field_bool_raw": bool_raw, "field_bool": bool(bool_raw),
                "field_u16": value_u16,
                "payload_hex": data[record_start + 2:offset].hex(),
                "offset": record_start, "length": 6,
                "semantic_status": "native_widths_confirmed; units_and_animator_mapping_unresolved",
            })
            continue

        stop_reason = "unrecognized_tag"
        break

    return {
        "records": records,
        "bytes_consumed": offset - start,
        "next_offset": offset,
        "tail_hex": data[offset:].hex(),
        "stop_reason": stop_reason,
    }


def parse_gap(gap: bytes) -> dict[str, Any]:
    standard = decode_gap(gap)
    start = int(standard["bytes_consumed"])
    extensions = parse_pxg_records(gap, start)
    return {
        "standard_attributes": standard["attributes"],
        "standard_bytes_consumed": start,
        "standard_stop_kind": standard["stop_kind"],
        "standard_malformed": standard["malformed"],
        "pxg_records": extensions["records"],
        "pxg_bytes_consumed": extensions["bytes_consumed"],
        "total_bytes_consumed": start + extensions["bytes_consumed"],
        "unparsed_tail_hex": extensions["tail_hex"],
        "extension_stop_reason": extensions["stop_reason"],
        "fully_consumed": start + extensions["bytes_consumed"] == len(gap),
    }


def self_test() -> None:
    # Standard attribute (Ground speed) + opacity + both zero-payload flags +
    # MarketData + Animation record. Unknown trailing bytes must remain intact.
    label = b"Foods"
    market = struct.pack("<HHH", 0x0090, len(label) + 20, len(label))
    market += label + struct.pack("<QQBB", 0, 1200, 1, 0)
    sample = (
        struct.pack("<HHH", 0, 150, 0x0064) + bytes([80])
        + struct.pack("<HH", 0x0067, 0x0086)
        + market + struct.pack("<HBBH", 0x00A4, 1, 1, 150)
        + b"\x34\x12\x99"
    )
    parsed = parse_gap(sample)
    assert len(parsed["standard_attributes"]) == 1
    assert [r["tag"] for r in parsed["pxg_records"]] == [
        0x0064, 0x0067, 0x0086, 0x0090, 0x00A4
    ]
    assert parsed["pxg_records"][0]["normalized_float"] == 0.8
    assert parsed["pxg_records"][3]["label_utf8"] == "Foods"
    assert parsed["pxg_records"][3]["value_u64_b"] == 1200
    assert parsed["pxg_records"][4]["field_bool"] is True
    assert parsed["unparsed_tail_hex"] == "341299"
    assert not parsed["fully_consumed"]

    truncated = parse_pxg_records(b"\x64\x00", 0)
    assert truncated["records"] == []
    assert truncated["stop_reason"] == "truncated_case100_u8"
    mismatch = parse_pxg_records(b"\x90\x00\x01\x00\x00\x00", 0)
    assert mismatch["records"] == []
    assert mismatch["stop_reason"] == "case144_size_equation_mismatch"

    # A recognized-looking tag inside unknown bytes is not searched or decoded.
    opaque = parse_pxg_records(b"\x55\x55\x64\x00\x50", 0)
    assert opaque["records"] == []
    assert opaque["tail_hex"] == "5555640050"
    print("Self-test PASS: sequential parsing, truncation, and opaque-tail preservation")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--input", type=Path, default=INPUT)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if not args.input.is_file():
        raise FileNotFoundError(
            "Run pxg_audit_kdat_true_intergroup_gaps.py first: {}".format(args.input)
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    total = full = partial = malformed = 0
    record_counts: dict[str, int] = {}
    stop_counts: dict[str, int] = {}
    with args.input.open("r", encoding="utf-8-sig", newline="") as source, args.output.open(
        "w", encoding="utf-8", newline="\\n"
    ) as destination:
        for row in csv.DictReader(source):
            gap_hex = row.get("gap_hex", "")
            gap = bytes.fromhex(gap_hex) if gap_hex else b""
            parsed = parse_gap(gap)
            result = {
                "object_index": row.get("object_index"),
                "kdat_record_index": row.get("kdat_record_index"),
                "group_index_in_object": row.get("group_index_in_object"),
                "marker_offset": row.get("marker_offset"),
                "gap_length": len(gap),
                **parsed,
            }
            destination.write(json.dumps(result, ensure_ascii=False) + "\\n")
            total += 1
            full += int(parsed["fully_consumed"])
            partial += int(bool(parsed["pxg_records"]) and not parsed["fully_consumed"])
            malformed += int(bool(parsed["standard_malformed"]))
            stop = str(parsed["extension_stop_reason"])
            stop_counts[stop] = stop_counts.get(stop, 0) + 1
            for record in parsed["pxg_records"]:
                key = "0x{:04X}".format(record["tag"])
                record_counts[key] = record_counts.get(key, 0) + 1

    print("Gap rows: {}".format(total))
    print("Fully consumed: {}; with parsed records + opaque tail: {}; malformed standard prefix: {}".format(
        full, partial, malformed
    ))
    print("PXG records: {}".format(json.dumps(record_counts, sort_keys=True)))
    print("Stop reasons: {}".format(json.dumps(stop_counts, sort_keys=True)))
    print("JSONL: {}".format(args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
