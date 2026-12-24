#!/usr/bin/env python3
"""Join exact-tail KDAT tag candidates to native ThingTypes by frame-vector matches."""
from __future__ import annotations
import argparse, csv, json
from collections import Counter, defaultdict
from pathlib import Path

def read_csv(path):
    with Path(path).open("r", newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def as_int(value):
    try:
        return None if value in (None, "") else int(value)
    except (TypeError, ValueError):
        return None

def native_groups(native_rows, gap_rows):
    gaps = defaultdict(list)
    for gap in gap_rows:
        key = (as_int(gap.get("object_index")), as_int(gap.get("refs_absolute_start")))
        if None not in key:
            gaps[key].append(gap)
    out = []
    for native in native_rows:
        kind = native.get("match_type")
        if kind not in ("EXACT_SINGLE_GROUP_MATCH", "AMBIGUOUS_SINGLE_GROUP_MATCH"):
            continue
        try:
            objects = json.loads(native.get("matched_object_indices_json") or "[]")
            offsets = json.loads(native.get("matched_group_relative_offsets_json") or "[]")
        except (TypeError, json.JSONDecodeError):
            continue
        if len(objects) == 1:
            pairs = [(objects[0], offset) for offset in offsets]
        elif len(objects) == len(offsets):
            pairs = list(zip(objects, offsets))
        else:
            continue
        for obj_raw, offset_raw in pairs:
            obj, offset = as_int(obj_raw), as_int(offset_raw)
            if obj is None or offset is None:
                continue
            for gap in gaps.get((obj, offset), []):
                out.append({
                    "object_index": obj,
                    "group_index_in_object": as_int(gap.get("group_index_in_object")),
                    "category": native.get("category", ""),
                    "thingtype_id": as_int(native.get("thingtype_id")),
                    "match_type": kind,
                    "native_ref_count": as_int(native.get("native_ref_count")),
                    "kdat_animation_phases": as_int(gap.get("animation_phases")),
                    "kdat_sprite_reference_count": as_int(gap.get("sprite_reference_count")),
                })
    return out

def payload_fields(row):
    width, value = as_int(row.get("payload_width")), as_int(row.get("payload_value"))
    raw = value.to_bytes(width, "little") if width and value is not None else b""
    result = {"payload_hex": raw.hex(" ").upper()}
    if width == 1 and raw:
        result["payload_u8_0"] = raw[0]
    if width == 2 and raw:
        result["payload_u16_0"] = int.from_bytes(raw, "little")
    if width == 4 and raw:
        result["payload_u16_0"] = int.from_bytes(raw[:2], "little")
        result["payload_u16_1"] = int.from_bytes(raw[2:], "little")
        if as_int(row.get("native_case")) == 164:
            result["animation_mode_u8"] = raw[0]
            result["animation_wrap_bool"] = int(raw[1] != 0)
            result["animation_delay_u16"] = int.from_bytes(raw[2:], "little")
    return result

def build_rows(candidates, matches):
    by_group = defaultdict(list)
    for match in matches:
        key = (match["object_index"], match["group_index_in_object"])
        if None not in key:
            by_group[key].append(match)
    out = []
    for candidate in candidates:
        if as_int(candidate.get("exact_gap_tail")) != 1:
            continue
        key = (as_int(candidate.get("object_index")), as_int(candidate.get("group_index_in_object")))
        if None in key:
            continue
        for match in by_group.get(key, []):
            row = {
                "native_case": as_int(candidate.get("native_case")),
                "candidate_tag": candidate.get("tag_hex"),
                "native_reader": candidate.get("native_reader"),
                "payload_width": as_int(candidate.get("payload_width")),
                "object_index": key[0],
                "group_index_in_object": key[1],
                "kdat_record_index": as_int(candidate.get("kdat_record_index")),
                "native_category": match["category"],
                "native_thingtype_id": match["thingtype_id"],
                "native_match_type": match["match_type"],
                "native_ref_count": match["native_ref_count"],
                "kdat_animation_phases": match["kdat_animation_phases"],
            }
            row.update(payload_fields(candidate))
            out.append(row)
    return out

def self_test():
    native = [{
        "category": "Item", "thingtype_id": "777",
        "match_type": "EXACT_SINGLE_GROUP_MATCH",
        "matched_object_indices_json": "[5]",
        "matched_group_relative_offsets_json": "[100]",
        "native_ref_count": "4",
    }]
    gaps = [{
        "object_index": "5", "refs_absolute_start": "100",
        "group_index_in_object": "2", "animation_phases": "4",
        "sprite_reference_count": "4",
    }]
    candidates = [{
        "native_case": "164", "tag_hex": "0x00a4",
        "native_reader": "U8+bool-U8+U16", "payload_width": "4",
        "object_index": "5", "group_index_in_object": "2",
        "kdat_record_index": "5", "payload_value": str(0x00640001),
        "exact_gap_tail": "1",
    }]
    out = build_rows(candidates, native_groups(native, gaps))
    assert len(out) == 1 and out[0]["native_thingtype_id"] == 777
    assert (out[0]["animation_mode_u8"], out[0]["animation_wrap_bool"],
            out[0]["animation_delay_u16"]) == (1, 0, 100)
    native[0]["match_type"] = "NO_EXACT_MATCH"
    assert not native_groups(native, gaps)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("candidate-csv", "gap-manifest-csv", "native-crosswalk-csv", "output-csv", "report"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("direct-reader/native ThingType crosswalk self-test: PASS")
        return
    if not all((args.candidate_csv, args.gap_manifest_csv, args.native_crosswalk_csv,
                args.output_csv, args.report)):
        parser.error("all input/output paths are required unless --self-test is used")
    matches = native_groups(read_csv(args.native_crosswalk_csv), read_csv(args.gap_manifest_csv))
    output = build_rows(read_csv(args.candidate_csv), matches)
    fields = list(dict.fromkeys(key for row in output for key in row)) or [
        "native_case", "candidate_tag", "object_index", "native_thingtype_id"
    ]
    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    with args.output_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output)
    candidates = read_csv(args.candidate_csv)
    exact = Counter(as_int(row.get("native_case")) for row in candidates
                    if as_int(row.get("exact_gap_tail")) == 1)
    by_case = defaultdict(list)
    for row in output:
        by_case[row["native_case"]].append(row)
    lines = [
        "# Direct-reader KDAT candidates joined to native ThingTypes", "",
        "Date: 2026-12-24", "",
        "Exact-tail candidates are joined to native ThingTypes through ordered KIDX/A/B frame-vector matches. Ambiguity is retained; this is not a production DAT mapping.", "",
        f"- Native frame groups expanded: {len(matches):,}",
        f"- Joined rows: {len(output):,}",
        f"- Distinct KDAT groups: {len({(r['object_index'], r['group_index_in_object']) for r in output}):,}",
        f"- Distinct ThingType IDs: {len({(r['native_category'], r['native_thingtype_id']) for r in output}):,}", "",
        "| Case | Tag | Exact-tail candidates | Joined rows | KDAT groups | ThingType IDs | Exact | Ambiguous |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for case in sorted(k for k in exact if k is not None):
        group = by_case[case]
        lines.append(
            f"| {case} | 0x{case:04X} | {exact[case]:,} | {len(group):,} | "
            f"{len({(r['object_index'], r['group_index_in_object']) for r in group}):,} | "
            f"{len({r['native_thingtype_id'] for r in group}):,} | "
            f"{sum(r['native_match_type'] == 'EXACT_SINGLE_GROUP_MATCH' for r in group):,} | "
            f"{sum(r['native_match_type'] == 'AMBIGUOUS_SINGLE_GROUP_MATCH' for r in group):,} |"
        )
    lines += [
        "", "## Interpretation limits", "",
        "- Exact KIDX/A/B matching is stronger than numeric ID equality, but the native snapshot is partial: 6,911 object bodies from an 89,055-slot inventory.",
        "- Ambiguous matches are candidate associations, not unique object assignments.",
        "- Same-numbered KDAT tags and fixed-width exact-tail matches are still candidates, not a sequential parser proof.",
        "- Case 164 is independently identified as native Animation. Preserve its mode/bool/delay payload; do not emit it as Redemption Animator until timebase and offset conversion are validated.",
        "- No candidate is approved for the production DAT writer.", "",
        "## Reproduction", "",
        "Run: py pxg_crosswalk_direct_reader_cases.py --self-test",
        "Then provide --candidate-csv, --gap-manifest-csv, --native-crosswalk-csv, --output-csv and --report.",
        "",
        f"CSV: {args.output_csv.as_posix()}",
    ]
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:18]))

if __name__ == "__main__":
    main()
