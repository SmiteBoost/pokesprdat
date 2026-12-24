#!/usr/bin/env python3
"""Audit the final eight bytes before corrected KDAT FF FF group markers.

Prerequisite:
    py pxg_export_corrected_kdat_sprite_refs.py

Run:
    py pxg_audit_kdat_attribute_suffixes.py

The input is the corrected physical-boundary group manifest. The script parses
both the complete metadata gap and its final eight bytes as widened U16
10.10+/10.98 ThingType attribute records. Unknown PXG tags remain opaque.
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "Saidas/pxg_kdat_physical_groups_20261223.csv"
OUTPUT = ROOT / "Saidas/pxg_kdat_attribute_suffixes_20261223.csv"
SUMMARY = ROOT / "Saidas/pxg_kdat_attribute_suffix_summary_20261223.csv"
REPORT = ROOT / "Saidas/pxg_kdat_attribute_suffix_audit_20261223.md"

ATTR_NAMES = {
    0: "Ground", 1: "GroundBorder", 2: "OnBottom", 3: "OnTop",
    4: "Container", 5: "Stackable", 6: "ForceUse", 7: "MultiUse",
    8: "Writable", 9: "WritableOnce", 10: "FluidContainer", 11: "Splash",
    12: "NotWalkable", 13: "NotMoveable", 14: "BlockProjectile",
    15: "NotPathable", 16: "Pickupable", 17: "Hangable", 18: "HookSouth",
    19: "HookEast", 20: "Rotateable", 21: "Light", 22: "DontHide",
    23: "Translucent", 24: "Displacement", 25: "Elevation",
    26: "LyingCorpse", 27: "AnimateAlways", 28: "MinimapColor",
    29: "LensHelp", 30: "FullGround", 31: "Look", 32: "Cloth",
    33: "Market", 34: "Usable", 35: "Wrapable", 36: "Unwrapable",
    37: "TopEffect", 38: "UpgradeClassification", 39: "WearOut",
    40: "ClockExpire", 41: "Expire", 42: "ExpireStop", 43: "Podium",
    44: "DecoKit", 100: "Opacity", 251: "DefaultAction",
    252: "FloorChange", 253: "NoMoveAnimation",
}
PAYLOAD_LENGTH = {
    0: 2, 8: 2, 9: 2, 22: 4, 25: 4, 26: 2,
    29: 2, 30: 2, 33: 2, 35: 2,
}


def u16(data: bytes, offset: int) -> int:
    return data[offset] | (data[offset + 1] << 8)


def map_1098_attribute(raw: int) -> tuple[int, str] | None:
    if raw == 16:
        mapped = 253
    elif raw == 254:
        mapped = 34
    elif raw == 35:
        mapped = 251
    else:
        mapped = raw - 1 if raw > 16 else raw
    name = ATTR_NAMES.get(mapped)
    return (mapped, name) if name else None


def decode_gap(gap: bytes) -> dict[str, object]:
    offset = 0
    attrs: list[dict[str, object]] = []
    duplicates: list[int] = []
    seen: set[int] = set()
    stop_kind = "end_of_gap"
    stop_code: int | str = ""
    malformed = False

    while offset < len(gap):
        if offset + 2 > len(gap):
            stop_kind = "odd_trailing_byte"
            stop_code = gap[offset]
            malformed = True
            break

        raw = u16(gap, offset)
        if raw == 0xFFFF:
            stop_kind, stop_code = "ff_ff_extension_or_nested_group", raw
            break
        if raw == 0x00FF:
            stop_kind, stop_code = "standard_attr_terminator", raw
            offset += 2
            break

        mapped = map_1098_attribute(raw)
        if mapped is None:
            stop_kind, stop_code = "unknown_pxg_tag_or_attribute", raw
            break

        attr_id, name = mapped
        if attr_id in seen:
            duplicates.append(attr_id)
        seen.add(attr_id)
        attr_offset = offset
        offset += 2
        payload_len = PAYLOAD_LENGTH.get(raw, 0)
        value: object = None

        if raw == 34:  # Market, including its variable-length name
            if offset + 8 > len(gap):
                stop_kind, stop_code, malformed = "truncated_market_header", raw, True
                break
            string_length = u16(gap, offset + 6)
            payload_len = 12 + string_length
            if offset + payload_len > len(gap):
                stop_kind, stop_code, malformed = "truncated_market_payload", raw, True
                break
            name_start = offset + 8
            market_name = gap[name_start:name_start + string_length].decode(
                "utf-8", errors="replace"
            )
            vocation_offset = name_start + string_length
            value = {
                "category": u16(gap, offset),
                "trade_as": u16(gap, offset + 2),
                "show_as": u16(gap, offset + 4),
                "name": market_name,
                "restrict_vocation": u16(gap, vocation_offset),
                "required_level": u16(gap, vocation_offset + 2),
            }
        elif payload_len == 2:
            if offset + 2 > len(gap):
                stop_kind, stop_code, malformed = "truncated_u16_payload", raw, True
                break
            value = u16(gap, offset)
        elif payload_len == 4:
            if offset + 4 > len(gap):
                stop_kind, stop_code, malformed = "truncated_u32_payload", raw, True
                break
            value = [u16(gap, offset), u16(gap, offset + 2)]

        attrs.append({
            "raw_serialized_id": raw,
            "thing_attr_id": attr_id,
            "name": name,
            "value": value,
            "payload_bytes": payload_len,
            "gap_offset": attr_offset,
        })
        offset += payload_len

    return {
        "attributes": attrs,
        "attribute_count": len(attrs),
        "bytes_consumed": offset,
        "tail_hex": gap[offset:].hex(" "),
        "stop_kind": stop_kind,
        "stop_code": stop_code,
        "duplicate_attr_ids": duplicates,
        "malformed": malformed,
        "full_attribute_only": offset == len(gap) and not malformed,
    }


def write_csv(path: Path, rows: list[dict[str, object]],
              fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    if not INPUT.is_file():
        raise FileNotFoundError(
            "Run pxg_export_corrected_kdat_sprite_refs.py first: {}".format(INPUT)
        )

    output_rows: list[dict[str, object]] = []
    suffix_counts: Counter[str] = Counter()
    suffix_attributes: Counter[str] = Counter()
    cross_counts: Counter[tuple[str, str]] = Counter()
    rows_total = with_eight = suffix_valid = suffix_invalid = zero_suffix = 0
    whole_complete = whole_partial = whole_no_prefix = whole_empty = whole_malformed = 0
    suffix_valid_whole_complete = 0
    suffix_valid_whole_partial = 0
    suffix_valid_whole_no_prefix = 0

    with INPUT.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            rows_total += 1
            gap_hex = row.get("metadata_gap_hex", "").strip()
            gap = bytes.fromhex(gap_hex) if gap_hex else b""
            whole = decode_gap(gap)

            if not gap:
                whole_empty += 1
            elif whole["full_attribute_only"]:
                whole_complete += 1
            elif whole["attribute_count"]:
                whole_partial += 1
            else:
                whole_no_prefix += 1
            if whole["malformed"]:
                whole_malformed += 1

            suffix = gap[-8:] if len(gap) >= 8 else b""
            suffix_decoded = decode_gap(suffix) if suffix else {
                "attributes": [],
                "attribute_count": 0,
                "bytes_consumed": 0,
                "tail_hex": "",
                "stop_kind": "gap_shorter_than_eight",
                "stop_code": "",
                "duplicate_attr_ids": [],
                "malformed": False,
                "full_attribute_only": False,
            }
            suffix_hex = suffix.hex(" ")
            suffix_ok = bool(suffix) and bool(suffix_decoded["full_attribute_only"])
            suffix_is_zero = bool(suffix) and not any(suffix)

            if len(gap) >= 8:
                with_eight += 1
                suffix_counts[suffix_hex] += 1
                if suffix_is_zero:
                    zero_suffix += 1
                if suffix_ok:
                    suffix_valid += 1
                    if whole["full_attribute_only"]:
                        suffix_valid_whole_complete += 1
                    elif whole["attribute_count"]:
                        suffix_valid_whole_partial += 1
                    else:
                        suffix_valid_whole_no_prefix += 1
                else:
                    suffix_invalid += 1

                cross_key = (
                    "complete" if whole["full_attribute_only"] else
                    "partial" if whole["attribute_count"] else "no_prefix",
                    "suffix_valid" if suffix_ok else "suffix_invalid",
                )
                cross_counts[cross_key] += 1
                for attr in suffix_decoded["attributes"]:
                    suffix_attributes[str(attr["name"])] += 1

            output_rows.append({
                "group_id": row.get("group_id", ""),
                "object_index": row.get("object_index", ""),
                "kdat_record_index": row.get("kdat_record_index", ""),
                "group_index_in_segment": row.get("group_index_in_segment", ""),
                "first_group_in_segment": row.get("first_group_in_segment", ""),
                "metadata_gap_length": len(gap),
                "metadata_gap_hex": gap.hex(" "),
                "whole_gap_attribute_count": whole["attribute_count"],
                "whole_gap_full_attribute_only": int(bool(whole["full_attribute_only"])),
                "whole_gap_stop_kind": whole["stop_kind"],
                "whole_gap_stop_code": whole["stop_code"],
                "whole_gap_attributes_json": json.dumps(
                    whole["attributes"], ensure_ascii=False
                ),
                "whole_gap_tail_hex": whole["tail_hex"],
                "suffix8_hex": suffix_hex,
                "suffix8_all_zero": int(suffix_is_zero),
                "suffix8_full_attribute_only": int(suffix_ok),
                "suffix8_stop_kind": suffix_decoded["stop_kind"],
                "suffix8_attributes_json": json.dumps(
                    suffix_decoded["attributes"], ensure_ascii=False
                ),
            })

    fields = list(output_rows[0]) if output_rows else []
    write_csv(OUTPUT, output_rows, fields)

    summary_rows: list[dict[str, object]] = []
    overall = [
        ("groups", rows_total),
        ("groups_with_gap_at_least_8_bytes", with_eight),
        ("suffix8_valid_as_10_98_attributes", suffix_valid),
        ("suffix8_invalid_or_extension_tail", suffix_invalid),
        ("all_zero_suffix8", zero_suffix),
        ("whole_gap_complete_attribute_only", whole_complete),
        ("whole_gap_attributes_then_opaque_tail", whole_partial),
        ("whole_gap_without_recognized_leading_attributes", whole_no_prefix),
        ("empty_gap", whole_empty),
        ("malformed_whole_gap", whole_malformed),
        ("suffix_valid_and_whole_gap_complete", suffix_valid_whole_complete),
        ("suffix_valid_and_whole_gap_partial", suffix_valid_whole_partial),
        ("suffix_valid_and_whole_gap_no_prefix", suffix_valid_whole_no_prefix),
    ]
    for key, value in overall:
        summary_rows.append({"kind": "overall", "key": key, "count": value})
    for (whole_kind, suffix_kind), value in cross_counts.most_common():
        summary_rows.append({
            "kind": "whole_gap_vs_suffix8",
            "key": "{}|{}".format(whole_kind, suffix_kind),
            "count": value,
        })
    for suffix, value in suffix_counts.most_common():
        parsed = decode_gap(bytes.fromhex(suffix)) if suffix else decode_gap(b"")
        names = " + ".join(item["name"] for item in parsed["attributes"])
        summary_rows.append({
            "kind": "suffix8_pattern",
            "key": "{} [{}]".format(suffix, names),
            "count": value,
        })
    for name, value in suffix_attributes.most_common():
        summary_rows.append({
            "kind": "suffix8_attribute",
            "key": name,
            "count": value,
        })
    write_csv(SUMMARY, summary_rows, ["kind", "key", "count"])

    valid_patterns = []
    for suffix, count in suffix_counts.most_common():
        if not suffix:
            continue
        parsed = decode_gap(bytes.fromhex(suffix))
        if parsed["full_attribute_only"]:
            valid_patterns.append((
                suffix,
                count,
                " + ".join(item["name"] for item in parsed["attributes"]),
            ))
        if len(valid_patterns) >= 30:
            break

    lines = [
        "# Corrected KDAT attribute-suffix audit",
        "",
        "Date: 2026-12-23",
        "",
        "## Coverage",
        "",
        "- Corrected KDAT candidate groups: **{:,}**".format(rows_total),
        "- Groups whose metadata gap has at least 8 bytes: **{:,}**".format(with_eight),
        "- Empty metadata gaps: **{:,}**".format(whole_empty),
        "",
        "The parser uses the physical-boundary group manifest produced by "
        "`pxg_export_corrected_kdat_sprite_refs.py`. It preserves both the whole "
        "metadata gap and the final eight bytes immediately before the group marker.",
        "",
        "## Final-eight-byte test",
        "",
        "- Final 8-byte suffixes that parse completely as widened 10.98 attributes: **{:,} / {:,} ({:.2f}%)**".format(
            suffix_valid, with_eight, 100.0 * suffix_valid / with_eight if with_eight else 0.0
        ),
        "- Suffixes that do not parse completely as standard attributes: **{:,}**".format(suffix_invalid),
        "- All-zero suffixes: **{:,}**".format(zero_suffix),
        "",
        "The KDAT wrapper stores attribute IDs and U16 payloads as little-endian U16 fields. The interpretation below applies the 10.10+/10.98 attribute remapping to those widened IDs; it does not mean that these bytes are already in the byte-oriented DAT serialization layout.",
        "",
        "## Relationship to whole-gap parsing",
        "",
        "- Whole gaps fully parse as standard attributes only: **{:,}**".format(whole_complete),
        "- Whole gaps start with recognized attributes then stop at opaque data: **{:,}**".format(whole_partial),
        "- Whole gaps have no recognized leading standard attribute: **{:,}**".format(whole_no_prefix),
        "- Malformed/truncated whole gaps: **{:,}**".format(whole_malformed),
        "",
        "Among the valid final-eight-byte suffixes:",
        "- Whole gap is fully attribute-only: **{:,}**".format(suffix_valid_whole_complete),
        "- Whole gap has a recognized attribute prefix then opaque tail: **{:,}**".format(suffix_valid_whole_partial),
        "- Whole gap has no recognized leading attributes: **{:,}**".format(suffix_valid_whole_no_prefix),
        "",
        "This confirms that the final bytes before many groups are themselves valid attribute substreams, including groups whose preceding gap also contains PXG tags or nested records. The suffix is not a replacement for parsing the complete gap.",
        "",
        "## Most frequent complete suffix patterns",
        "",
        "| Final 8 bytes | Count | 10.98 interpretation |",
        "|---|---:|---|",
    ]
    for suffix, count, names in valid_patterns:
        lines.append("| `{}` | {:,} | {} |".format(suffix, count, names))
    lines.extend([
        "",
        "## Important cautions",
        "",
        "- All-zero 8-byte suffixes parse as two zero-valued Ground records under the generic grammar, but most occur in gaps that contain opaque data. Treat them as likely padding/neutral wrapper bytes until context confirms otherwise.",
        "- Some suffixes begin with known attributes and then end at PXG markers such as 0x0067, 0x0086 or 0x00A4; these are not complete standard suffixes.",
        "- This audit does not prove that an accepted FF FF block is a final ThingType or identify its client ID/category.",
        "- A/B placement is independently resolved as signed pixel-space destination offsets by native blitter 0x23E870; this attribute-suffix audit does not parse those fields. It still does not decode 0x00A4 animation metadata.",
        "",
        "## Outputs",
        "",
        "- `{}`".format(OUTPUT.relative_to(ROOT).as_posix()),
        "- `{}`".format(SUMMARY.relative_to(ROOT).as_posix()),
        "",
        "## Reproduction",
        "",
        "    py pxg_export_corrected_kdat_sprite_refs.py",
        "    py pxg_audit_kdat_attribute_suffixes.py",
    ])
    REPORT.write_text("\\n".join(lines) + "\\n", encoding="utf-8")

    print("Corrected groups: {}".format(rows_total))
    print("Groups with >=8-byte gaps: {}".format(with_eight))
    print("Valid attribute suffixes: {}".format(suffix_valid))
    print("Output: {}".format(OUTPUT))
    print("Summary: {}".format(SUMMARY))
    print("Report: {}".format(REPORT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
