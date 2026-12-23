#!/usr/bin/env python3
"""Decode standard 10.98 ThingType attribute prefixes inside KDAT gaps.

Prerequisite:
    py pxg_audit_kdat_true_intergroup_gaps.py
Then run:
    py pxg_decode_kdat_attribute_prefixes.py

Unrecognized PXG extension bytes are preserved verbatim.
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "Saidas/pxg_kdat_true_group_gap_manifest_20261223.csv"
OUTPUT = ROOT / "Saidas/pxg_kdat_attribute_prefixes_20261223.csv"
SUMMARY = ROOT / "Saidas/pxg_kdat_attribute_prefix_summary_20261223.csv"
REPORT = ROOT / "Saidas/pxg_kdat_attribute_prefix_audit_20261223.md"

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

        if raw == 34:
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
    if not INPUT.exists():
        raise FileNotFoundError(
            "Run pxg_audit_kdat_true_intergroup_gaps.py first: {}".format(INPUT)
        )

    output_rows = []
    stop_counts: Counter[tuple[str, str]] = Counter()
    attribute_counts: Counter[str] = Counter()
    sequence_counts: Counter[str] = Counter()
    total = empty = nonempty = complete_nonempty = 0
    partial_with_attributes = no_known_prefix = malformed = duplicate_rows = 0

    with INPUT.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            total += 1
            gap = bytes.fromhex(row["gap_hex"]) if row["gap_hex"] else b""
            decoded = decode_gap(gap)
            attrs = decoded["attributes"]
            names = [item["name"] for item in attrs]

            if gap:
                nonempty += 1
                if decoded["full_attribute_only"]:
                    complete_nonempty += 1
                elif attrs:
                    partial_with_attributes += 1
                else:
                    no_known_prefix += 1
            else:
                empty += 1

            if decoded["malformed"]:
                malformed += 1
            if decoded["duplicate_attr_ids"]:
                duplicate_rows += 1
            for item in attrs:
                attribute_counts[str(item["name"])] += 1
            if names:
                sequence_counts[" + ".join(names)] += 1

            stop_key = (str(decoded["stop_kind"]), str(decoded["stop_code"]))
            stop_counts[stop_key] += 1

            output_rows.append({
                "object_index": row["object_index"],
                "kdat_record_index": row["kdat_record_index"],
                "object_label_sample": row["object_label_sample"],
                "group_index_in_object": row["group_index_in_object"],
                "first_group": row["first_group"],
                "marker_offset": row["marker_offset"],
                "animation_phases": row["animation_phases"],
                "group_width": row["width"],
                "group_height": row["height"],
                "sprite_reference_count": row["sprite_reference_count"],
                "gap_length": len(gap),
                "gap_hex": gap.hex(" "),
                "attribute_count": decoded["attribute_count"],
                "attributes_json": json.dumps(attrs, ensure_ascii=False),
                "attribute_names": " | ".join(names),
                "bytes_consumed": decoded["bytes_consumed"],
                "stop_kind": decoded["stop_kind"],
                "stop_code": decoded["stop_code"],
                "duplicate_attr_ids": " | ".join(
                    str(item) for item in decoded["duplicate_attr_ids"]
                ),
                "malformed": int(decoded["malformed"]),
                "tail_hex": decoded["tail_hex"],
            })

    write_csv(OUTPUT, output_rows, list(output_rows[0]))
    summary_rows = []
    for name, count in attribute_counts.most_common():
        summary_rows.append({"kind": "attribute", "key": name, "occurrences": count})
    for name, count in sequence_counts.most_common():
        summary_rows.append({
            "kind": "recognized_attribute_sequence",
            "key": name,
            "occurrences": count,
        })
    for (kind, code), count in stop_counts.most_common():
        summary_rows.append({
            "kind": "stop",
            "key": f"{kind}:{code}",
            "occurrences": count,
        })
    write_csv(SUMMARY, summary_rows, ["kind", "key", "occurrences"])

    lines = [
        "# KDAT ThingType attribute-prefix decoding audit",
        "",
        "Date: 2026-12-23",
        "",
        "## Result",
        "",
        f"- Accepted group-gap rows: **{total:,}**",
        f"- Empty gaps: **{empty:,}**",
        f"- Non-empty gaps: **{nonempty:,}**",
        f"- Complete non-empty standard attribute-only gaps: **{complete_nonempty:,}**",
        f"- Gaps with recognized standard attributes followed by opaque PXG data: **{partial_with_attributes:,}**",
        f"- Non-empty gaps without a recognized leading attribute: **{no_known_prefix:,}**",
        f"- Gaps with truncated/odd payloads: **{malformed:,}**",
        f"- Rows with repeated recognized attributes: **{duplicate_rows:,}**",
        "",
        "The raw KDAT attribute codes use the 10.10+/10.98 mapping in ThingType::unserialize: serialized 16 maps to NoMoveAnimation; serialized 35 maps to DefaultAction; serialized 254 maps to Usable; other values above 16 are decremented by one.",
        "",
        "## Most frequent decoded attributes",
        "",
        "| Attribute | Occurrences |",
        "|---|---:|",
    ]
    for name, count in attribute_counts.most_common(30):
        lines.append(f"| {name} | {count:,} |")
    lines.extend([
        "",
        "## Most frequent complete attribute-only sequences",
        "",
        "| Sequence | Count |",
        "|---|---:|",
    ])
    for sequence, count in sequence_counts.most_common(30):
        lines.append(f"| {sequence} | {count:,} |")
    lines.extend([
        "",
        "## PXG extensions remain opaque",
        "",
        "After the recognized standard attribute prefix, common non-standard markers include 0x0067, 0x0086, 0x0090, 0x00A4, and 0xFFFF. The 0x0090 marker is associated with category-like strings such as Foods, Addons, Furnitures, and Utilities. The 0x00A4 record has a strong correlation with multi-phase groups. These bytes are retained raw and are not serialized as standard ThingType attributes.",
        "",
        "## Interpretation limits",
        "",
        "This establishes the presence and partial grammar of standard 10.98 ThingType attributes inside KDAT gaps. It does not establish whether every accepted FF FF group is a complete ThingType, which item/outfit/effect/missile ID it belongs to, or how all PXG extension records map to standard categories and animation data. A complete DAT writer still needs these mappings and validated sprite extraction/placement.",
        "",
        "## Reproduction",
        "",
        "Run the exact-gap audit first, then this parser:",
        "",
        "    py pxg_audit_kdat_true_intergroup_gaps.py",
        "    py pxg_decode_kdat_attribute_prefixes.py",
        "",
        "Outputs:",
        "",
        f"- {OUTPUT.relative_to(ROOT).as_posix()}",
        f"- {SUMMARY.relative_to(ROOT).as_posix()}",
    ])
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Gap rows: {total}; nonempty: {nonempty}; empty: {empty}")
    print(f"Complete attribute-only gaps: {complete_nonempty}")
    print(f"Recognized attribute prefixes with opaque tails: {partial_with_attributes}")
    print(f"Nonempty without known leading attributes: {no_known_prefix}")
    print(f"Malformed rows: {malformed}; duplicate attribute rows: {duplicate_rows}")
    print(f"CSV: {OUTPUT}")
    print(f"Report: {REPORT}")
    return 0 if total else 1


if __name__ == "__main__":
    raise SystemExit(main())
