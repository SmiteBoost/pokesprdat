#!/usr/bin/env python3
"""Build a native-sprite inventory without confusing native IDs with KIDX indices.

Native sprite IDs are never used as keys into the KIDX map. KIDX rows are
resolved only through explicit references in the native-capture link manifest.
Size-pair locations are kept as candidates, not promoted to exact matches.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def load_source_events(path: Path) -> dict[str, dict[str, object]]:
    result: dict[str, dict[str, object]] = {}
    with path.open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("event") != "SPRITE_SOURCE" or not isinstance(event.get("id"), int):
                continue
            key = str(event["id"])
            item = result.setdefault(key, {"count": 0, "lengths": set(), "phases": set()})
            item["count"] = int(item["count"]) + 1
            if isinstance(event.get("length"), int):
                item["lengths"].add(event["length"])
            if isinstance(event.get("phase"), str):
                item["phases"].add(event["phase"])
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", default="Saidas/pxg_sprite_correlate/decompression_report.json")
    parser.add_argument("--candidates", default="Saidas/pxg_native_capture_candidate_locations_20261222.csv")
    parser.add_argument("--links", default="Saidas/pxg_native_capture_kdat_links_20261222.csv")
    parser.add_argument("--mapping", default="Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv")
    parser.add_argument("--source", default="Saidas/pxg_sprite_source_20261220_171508/metadata.jsonl")
    parser.add_argument("--out", default="Saidas/pxg_500_sprite_inventory_safe_20261222.csv")
    args = parser.parse_args()
    report_path = ROOT / args.report
    candidates = {row['native_sprite_id']: row for row in read_csv(ROOT / args.candidates)}
    links = {row['native_sprite_id']: row for row in read_csv(ROOT / args.links)}
    mapping = {row['kidx_index']: row for row in read_csv(ROOT / args.mapping)}
    source = load_source_events(ROOT / args.source)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    fields = [
        "call_id", "native_sprite_id", "compressed_bytes", "rgba_bytes", "rgba_sha256",
        "source_capture_present", "source_capture_events", "source_capture_lengths",
        "source_capture_phases", "dimension_candidate_status", "dimensions_by_size_pair_only",
        "parent_candidate_count_by_size_pair", "parent_candidates_by_size_pair",
        "capture_parent_shard", "capture_parent_ordinal", "capture_kdat_link_status",
        "linked_kidx_ids", "linked_kidx_parent_records", "linked_kidx_ref_count",
        "linked_kidx_map_complete", "linked_kidx_refs_match_capture_parent",
        "kdat_object_indices", "kdat_object_labels", "rgba_file",
    ]
    output_rows = []
    for capture in report.get("results", []):
        native_id = str(capture["sprite_id"])
        candidate = candidates.get(native_id, {})
        link = links.get(native_id, {})
        source_event = source.get(native_id, {})
        ref_ids = [value for value in link.get("kidx_reference_ids", "").split(";") if value]
        mapped_refs = [(ref_id, mapping[ref_id]) for ref_id in ref_ids if ref_id in mapping]
        map_complete = bool(ref_ids) and len(mapped_refs) == len(ref_ids)
        refs_match = map_complete and all(
            row["shard"] == link.get("shard")
            and row["ordinal"] == link.get("outer_record_ordinal")
            for _, row in mapped_refs
        )
        output_rows.append({
            "call_id": capture.get("call_id", ""),
            "native_sprite_id": native_id,
            "compressed_bytes": capture.get("compressed_size", ""),
            "rgba_bytes": capture.get("decompressed_size", ""),
            "rgba_sha256": capture.get("sha256", ""),
            "source_capture_present": "yes" if source_event else "no",
            "source_capture_events": source_event.get("count", 0),
            "source_capture_lengths": ";".join(map(str, sorted(source_event.get("lengths", set())))),
            "source_capture_phases": ";".join(sorted(source_event.get("phases", set()))),
            "dimension_candidate_status": candidate.get("dimension_status", ""),
            "dimensions_by_size_pair_only": candidate.get("candidate_dimensions", ""),
            "parent_candidate_count_by_size_pair": candidate.get("candidate_count", ""),
            "parent_candidates_by_size_pair": candidate.get("candidate_locations", ""),
            "capture_parent_shard": link.get("shard", ""),
            "capture_parent_ordinal": link.get("outer_record_ordinal", ""),
            "capture_kdat_link_status": link.get("link_status", "NO_CAPTURE_LINK_ROW"),
            "linked_kidx_ids": ";".join(ref_ids),
            "linked_kidx_parent_records": ";".join(
                f"{ref_id}@{row['shard']}:{row['ordinal']}"
                for ref_id, row in mapped_refs
            ),
            "linked_kidx_ref_count": len(ref_ids),
            "linked_kidx_map_complete": "yes" if map_complete else ("no" if ref_ids else "not_applicable"),
            "linked_kidx_refs_match_capture_parent": "yes" if refs_match else ("no" if ref_ids else "not_applicable"),
            "kdat_object_indices": link.get("kdat_object_indices", ""),
            "kdat_object_labels": link.get("kdat_object_labels", ""),
            "rgba_file": capture.get("output", "").replace("\\", "/"),
        })
    output_path = ROOT / args.out
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output_rows)
    print(f'Native captures: {len(output_rows)}')
    parent_links = sum(bool(row["capture_parent_ordinal"]) for row in output_rows)
    captures_with_refs = sum(int(row["linked_kidx_ref_count"]) > 0 for row in output_rows)
    refs_match_parent = sum(row["linked_kidx_refs_match_capture_parent"] == "yes" for row in output_rows)
    print(f"Capture-parent links in manifest: {parent_links}")
    print(f"Captures with explicit KIDX refs: {captures_with_refs}")
    print(f"Refs resolving to mapped parent: {refs_match_parent}")
    print(f"Inventory: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
