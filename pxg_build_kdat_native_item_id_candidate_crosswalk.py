#!/usr/bin/env python3
"""Build a cautious KDAT -> clientid -> native Item-ID candidate crosswalk."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KDAT_CANDIDATES = ROOT / "Saidas/pxg_kdat_object_clientid_candidate_20261223.csv"
OLD_TO_NEW = ROOT / "Saidas/pxg_clientid_old_to_new_20261223.csv"
NATIVE_CAPTURE = ROOT / "Saidas/pxg_getthingtypes_runtime_capture_attempt4.jsonl"
OUTPUT = ROOT / "Saidas/pxg_kdat_native_item_id_candidate_crosswalk_20261223.csv"
SUMMARY = ROOT / "Saidas/pxg_kdat_native_item_id_candidate_crosswalk_summary_20261223.json"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def item_vector_count(path: Path) -> int:
    events = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError("invalid JSON at line {}".format(line_no)) from exc
            if event.get("kind") == "getthingtypes_inventory":
                events.append(event)
    if not events:
        raise ValueError("no native getthingtypes inventory in capture")
    inventory = max(events, key=lambda e: sum(
        len(v.get("elements_hex") or "") for v in e.get("vectors", [])
    ))
    vectors = {v.get("category_name"): v for v in inventory.get("vectors", [])}
    item = vectors.get("Item")
    if item is None or item.get("element_count") is None:
        raise ValueError("Item vector missing from native capture")
    return int(item["element_count"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-new-counts", action="store_true")
    args = parser.parse_args()

    item_count = item_vector_count(NATIVE_CAPTURE)
    first_ordinary_item_id = 100
    kdat_rows = read_csv(KDAT_CANDIDATES)
    mapping_rows = read_csv(OLD_TO_NEW)
    old_to_new = {}
    new_to_old = {}
    for row in mapping_rows:
        old_id = int(row["old_client_id"])
        new_id = int(row["new_client_id"])
        if old_id in old_to_new or new_id in new_to_old:
            raise ValueError("clientid mapping is not one-to-one")
        old_to_new[old_id] = new_id
        new_to_old[new_id] = old_id

    all_mapping_outside = [new_id for new_id in new_to_old if not (first_ordinary_item_id <= new_id < item_count)]
    if all_mapping_outside:
        raise ValueError("clientid new IDs outside ordinary native Item range: {}".format(all_mapping_outside[:10]))

    output = []
    mapped = 0
    in_range = 0
    outside = []
    for row in kdat_rows:
        object_index = int(row["kidx_object_index"])
        candidate_old = int(row["candidate_old_client_id"])
        if object_index != candidate_old:
            raise ValueError("KDAT object index != candidate OldClientId")
        new_id = old_to_new.get(candidate_old)
        valid_item_range = (
            new_id is not None and first_ordinary_item_id <= new_id < item_count
        )
        if new_id is not None:
            mapped += 1
            if valid_item_range:
                in_range += 1
            else:
                outside.append((object_index, new_id))
        output.append({
            "kidx_object_index": object_index,
            "candidate_old_client_id": candidate_old,
            "candidate_new_server_id": "" if new_id is None else new_id,
            "native_category_candidate": "Item" if valid_item_range else "",
            "native_item_id_candidate": new_id if valid_item_range else "",
            "item_vector_index_in_ordinary_range": int(valid_item_range),
            "mapping_status": "candidate_join" if new_id is not None else "no_old_to_new_entry",
            "category_assignment_proven": 0,
            "object_to_thingtype_identity_proven": 0,
        })

    if outside:
        raise ValueError("mapped new IDs outside ordinary native Item vector range: {}".format(outside[:10]))
    if not args.allow_new_counts and (len(kdat_rows), mapped, in_range, item_count) != (2966, 2834, 2834, 70401):
        raise ValueError("unexpected baseline counts: rows={}, mapped={}, in_range={}, item_count={}".format(
            len(kdat_rows), mapped, in_range, item_count
        ))

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(output)

    summary = {
        "status": "PASS",
        "kdat_object_rows": len(kdat_rows),
        "clientid_mapping_pairs": len(mapping_rows),
        "clientid_new_ids_inside_native_item_ordinary_range": len(new_to_old) - len(all_mapping_outside),
        "clientid_new_ids_outside_native_item_ordinary_range": len(all_mapping_outside),
        "kdat_candidate_old_to_new_joins": mapped,
        "mapped_ids_inside_native_item_ordinary_range": in_range,
        "mapped_ids_outside_native_item_ordinary_range": len(outside),
        "native_item_vector_slots": item_count,
        "native_item_ordinary_id_range": [first_ordinary_item_id, item_count - 1],
        "unmapped_kdat_object_rows": len(kdat_rows) - mapped,
        "duplicate_old_ids": 0,
        "duplicate_new_ids": 0,
        "interpretation_limits": [
            "The KDAT object index == OldClientId relation remains a candidate crosswalk, supported independently for the sound-labeled subset but not proven for every object.",
            "All mapped new/server IDs fall inside the ordinary native Item vector index range. This is a range-consistency check, not proof that the KDAT object resolves to that exact native ThingType object.",
            "Native category assignment and KDAT-object-to-ThingType identity remain unproven; the output labels Item as a candidate only.",
            "Do not feed this candidate CSV directly to the production DAT writer."
        ]
    }
    SUMMARY.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "csv": str(OUTPUT), "summary": str(SUMMARY), **summary}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
