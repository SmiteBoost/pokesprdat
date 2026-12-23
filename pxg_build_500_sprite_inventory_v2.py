#!/usr/bin/env python3
# Build a conservative inventory for native sprite captures and KIDX candidates.
# KIDX index is NOT assumed to equal sprite_id.

import argparse
import csv
import json
from pathlib import Path
from collections import defaultdict

def load_mapping(path):
    rows = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            try:
                for key in ("kidx_index", "ordinal", "record_size", "width", "height"):
                    row[key + "_n"] = int(row[key], 0) if key in ("record_size", "width", "height") else int(row[key])
                row["offset_n"] = int(row["offset"], 16)
                row["header_offset_n"] = int(row["header_offset"], 16)
                row["payload_offset_n"] = int(row["payload_offset"], 16)
                row["delta_payload_n"] = int(row["delta_payload"])
            except (KeyError, ValueError):
                continue
            rows.append(row)
    return rows

def load_source(path):
    data = defaultdict(lambda: {"events": 0, "lengths": set()})
    if not path.exists():
        return data
    with path.open("r", encoding="utf-8-sig") as f:
        for line in f:
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if obj.get("event") == "SPRITE_SOURCE" and isinstance(obj.get("id"), int):
                e = data[obj["id"]]
                e["events"] += 1
                if isinstance(obj.get("length"), int):
                    e["lengths"].add(obj["length"])
    return data

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
    p.add_argument("--report", default="Saidas/pxg_sprite_correlate/decompression_report.json")
    p.add_argument("--mapping", default="Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv")
    p.add_argument("--source", default="Saidas/pxg_sprite_source_20261220_171713/metadata.jsonl")
    p.add_argument("--out", default="Saidas/pxg_sprite_candidate_inventory.csv")
    a = p.parse_args()
    root = Path(a.root)
    report = json.loads((root / a.report).read_text(encoding="utf-8"))
    mapping = load_mapping(root / a.mapping)
    source = load_source(root / a.source)

    by_dims = defaultdict(list)
    by_size = defaultdict(list)
    for row in mapping:
        by_dims[(row["width_n"], row["height_n"])].append(row)
        by_size[row["record_size_n"]].append(row)

    fields = ["sprite_id", "call_id", "compressed_bytes", "rgba_bytes", "rgba_sha256",
              "native_capture_events", "native_capture_lengths", "inferred_width", "inferred_height",
              "dimension_candidates", "exact_record_size_candidates", "candidate_kidx_rows"]
    output = []
    for item in report.get("results", []):
        sid = int(item["sprite_id"])
        rgba = int(item["decompressed_size"])
        dims = []
        if rgba % 4 == 0:
            pixels = rgba // 4
            for w in range(1, 513):
                if pixels % w == 0 and pixels // w <= 512:
                    h = pixels // w
                    dims.append((w, h))
        cap = source.get(sid, {})
        # Exact width/height candidates are deliberately retained as candidates, not asserted matches.
        drows = []
        for d in dims:
            drows.extend(by_dims.get(d, []))
        srows = by_size.get(int(item["compressed_size"]), [])
        candidates = []
        seen = set()
        for row in drows + srows:
            k = row["kidx_index_n"]
            if k in seen:
                continue
            seen.add(k)
            candidates.append(
                f'kidx={k};shard={row["shard"]};offset={row["offset"]};'
                f'parent={row["ordinal"]};payload={row["payload_offset"]};'
                f'delta={row["delta_payload"]};record_size={row["record_size"]};'
                f'dims={row["width"]}x{row["height"]}'
            )
        output.append({
            "sprite_id": sid,
            "call_id": item.get("call_id", ""),
            "compressed_bytes": item.get("compressed_size", ""),
            "rgba_bytes": rgba,
            "rgba_sha256": item.get("sha256", ""),
            "native_capture_events": cap.get("events", 0),
            "native_capture_lengths": ";".join(map(str, sorted(cap.get("lengths", set())))),
            "inferred_width": "",
            "inferred_height": "",
            "dimension_candidates": ";".join(f"{w}x{h}" for w, h in dims),
            "exact_record_size_candidates": ";".join(str(x["kidx_index_n"]) for x in srows),
            "candidate_kidx_rows": " || ".join(candidates),
        })
    out = root / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(output)
    print(f"Sprites: {len(output)}")
    print(f"Output: {out}")
    print("NOTE: candidates are not confirmed sprite-to-KIDX links.")

if __name__ == "__main__":
    main()
