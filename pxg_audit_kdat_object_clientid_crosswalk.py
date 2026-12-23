#!/usr/bin/env python3
"""Audit a candidate join between KDAT object indices and clientid old IDs.

Run from the repository root:
    py pxg_audit_kdat_object_clientid_crosswalk.py

IMPORTANT: this is a candidate join, not a proven ThingType ID assignment.
The KDAT object index is joined to the old-client-ID column only to test
numeric alignment. The result must not yet be used as a final DAT category map.
"""
from __future__ import annotations

import argparse
import csv
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEGMENTS = ROOT / "Saidas/pxg_kdat_object_segments.csv"
OLD_TO_NEW = ROOT / "Saidas/pxg_clientid_old_to_new_20261223.csv"
OUTPUT = ROOT / "Saidas/pxg_kdat_object_clientid_candidate_20261223.csv"
SOUND_OUTPUT = ROOT / "Saidas/pxg_kdat_object_clientid_sound_crosswalk_20261223.csv"
SOUND_DIR = ROOT / "assets/sounds/items"
REPORT = ROOT / "Saidas/pxg_kdat_object_clientid_crosswalk_audit_20261223.md"

EXPECTED_SEGMENTS = 2_966
EXPECTED_MAPPED = 2_834
EXPECTED_ITEM_PATH_ROWS = 106
EXPECTED_MAPPED_ITEM_PATH_ROWS = 92


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError("Refusing to write empty output {}".format(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=list(rows[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


def sound_candidates(value: str) -> list[str]:
    """Return conservative filename stems for KDAT item-sound labels."""
    value = value.strip().casefold().rstrip(" ,;|.")
    candidates = [value]
    for candidate in list(candidates):
        if candidate.endswith("d") and len(candidate) > 1:
            candidates.append(candidate[:-1])
        if candidate.endswith("f") and len(candidate) > 1:
            candidates.append(candidate[:-1])
        without_digits = re.sub(r"\d+$", "", candidate)
        if without_digits and without_digits != candidate:
            candidates.append(without_digits)
            if without_digits.endswith("d") and len(without_digits) > 1:
                candidates.append(without_digits[:-1])
    return list(dict.fromkeys(candidates))


def extract_sound_refs(
    label: str,
    sound_stems: set[str],
) -> list[tuple[str, str]]:
    """Find items/... labels and resolve their likely .kogg basename."""
    found: list[tuple[str, str]] = []
    for match in re.finditer(r"items/([A-Za-z0-9_,<>.-]+)", label, flags=re.IGNORECASE):
        token = match.group(1).rstrip(" ,;|.")
        matched = next(
            (candidate for candidate in sound_candidates(token) if candidate in sound_stems),
            "",
        )
        found.append((token, matched))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-new-counts", action="store_true")
    args = parser.parse_args()

    mapping = {}
    for row in read_rows(OLD_TO_NEW):
        old_id = int(row["old_client_id"])
        new_id = int(row["new_client_id"])
        if old_id in mapping:
            raise ValueError("duplicate old client ID {}".format(old_id))
        mapping[old_id] = new_id

    segments = read_rows(SEGMENTS)
    if not SOUND_DIR.is_dir():
        raise FileNotFoundError("missing sound directory {}".format(SOUND_DIR))
    sound_stems = {
        path.stem.casefold() for path in SOUND_DIR.glob("*.kogg") if path.is_file()
    }
    if len(segments) != EXPECTED_SEGMENTS:
        raise ValueError("unexpected KDAT segment count {}".format(len(segments)))

    seen = set()
    output_rows: list[dict[str, object]] = []
    unmapped = []
    item_path_rows = mapped_item_path_rows = 0
    mapped_nonempty_labels = 0
    sound_reference_rows: list[dict[str, object]] = []
    sound_token_counts: Counter[str] = Counter()
    sound_matched_rows = mapped_sound_rows = unmapped_sound_rows = 0
    mapped_sound_matched_rows = unmapped_sound_matched_rows = 0
    unmapped_sound_object_ids: set[int] = set()

    for segment in segments:
        object_index = int(segment["kidx_object_index"])
        if object_index in seen:
            raise ValueError("duplicate KDAT object index {}".format(object_index))
        seen.add(object_index)

        # This is deliberately a candidate interpretation:
        # KIDX object index == OldClientId.
        candidate_new_id = mapping.get(object_index)
        label = segment.get("strings", "")
        contains_item_path = bool(re.search(r"items/", label, flags=re.IGNORECASE))
        if contains_item_path:
            item_path_rows += 1
            if candidate_new_id is not None:
                mapped_item_path_rows += 1

        for sound_label, sound_stem in extract_sound_refs(label, sound_stems):
            sound_token_counts[sound_label] += 1
            mapped = candidate_new_id is not None
            sound_reference_rows.append({
                "kidx_object_index": object_index,
                "kdat_record_index": int(segment["kdat_record_index"]),
                "candidate_old_client_id": object_index,
                "candidate_new_client_id": (
                    candidate_new_id if candidate_new_id is not None else ""
                ),
                "clientid_map_entry_present": int(mapped),
                "items_path_label": "items/" + sound_label,
                "normalized_sound_stem": sound_stem,
                "sound_file_present": int(bool(sound_stem)),
            })
            if sound_stem:
                sound_matched_rows += 1
                if mapped:
                    mapped_sound_matched_rows += 1
                else:
                    unmapped_sound_matched_rows += 1
            if mapped:
                mapped_sound_rows += 1
            else:
                unmapped_sound_rows += 1
                unmapped_sound_object_ids.add(object_index)
        if label and candidate_new_id is not None:
            mapped_nonempty_labels += 1
        if candidate_new_id is None:
            unmapped.append(object_index)

        output_rows.append({
            "kidx_object_index": object_index,
            "kdat_record_index": int(segment["kdat_record_index"]),
            "candidate_old_client_id": object_index,
            "candidate_new_client_id": (
                candidate_new_id if candidate_new_id is not None else ""
            ),
            "clientid_map_entry_present": int(candidate_new_id is not None),
            "contains_items_path_label": int(contains_item_path),
            "object_label_sample": label,
        })

    object_ids = sorted(seen)
    missing_object_indices = sorted(set(range(object_ids[0], object_ids[-1] + 1)) - seen)
    below_map_start = [value for value in unmapped if value < 103]
    internal_holes = [value for value in unmapped if value >= 103]

    if not args.allow_new_counts and (
        object_ids[0] != 0 or object_ids[-1] != 2966 or missing_object_indices != [2]
    ):
        raise ValueError("KDAT object-index range or missing slot changed: {}".format(
            (object_ids[0], object_ids[-1], missing_object_indices)
        ))

    if not args.allow_new_counts:
        if len(output_rows) != EXPECTED_SEGMENTS:
            raise ValueError("KDAT object row total changed")
        if sum(row["clientid_map_entry_present"] for row in output_rows) != EXPECTED_MAPPED:
            raise ValueError("candidate mapped-object count changed")
        if item_path_rows != EXPECTED_ITEM_PATH_ROWS:
            raise ValueError("items/ label row count changed")
        if mapped_item_path_rows != EXPECTED_MAPPED_ITEM_PATH_ROWS:
            raise ValueError("mapped items/ label row count changed")

    write_csv(OUTPUT, output_rows)
    if sound_reference_rows:
        write_csv(SOUND_OUTPUT, sound_reference_rows)

    if not args.allow_new_counts:
        if len(sound_reference_rows) != 245:
            raise ValueError(
                "items/ sound-reference occurrence count changed: {}".format(
                    len(sound_reference_rows)
                )
            )
        if sound_matched_rows < 240:
            raise ValueError(
                "items/ sound-file match count fell below verified baseline: {}".format(sound_matched_rows)
            )
        if mapped_sound_rows != 218 or unmapped_sound_rows != 27:
            raise ValueError(
                "mapped/unmapped sound-reference counts changed: {}/{}".format(
                    mapped_sound_rows, unmapped_sound_rows
                )
            )
        if mapped_sound_matched_rows != 213 or unmapped_sound_matched_rows != 27:
            raise ValueError(
                "mapped/unmapped sound-file matches changed: {}/{}".format(
                    mapped_sound_matched_rows, unmapped_sound_matched_rows
                )
            )
        if any(value >= 103 for value in unmapped_sound_object_ids):
            raise ValueError(
                "an unmapped sound-reference object is at/above map start: {}".format(
                    sorted(unmapped_sound_object_ids)
                )
            )

    examples = {169, 170, 296, 343, 843, 1128, 476, 857, 1460, 2105, 2365}
    example_rows = [
        row for row in output_rows if int(row["kidx_object_index"]) in examples
    ]
    lines = [
        "# Candidate KDAT object-index to client-ID crosswalk audit",
        "",
        "Date: 2026-12-23",
        "",
        "## Detection being tested",
        "",
        "This audit tests the candidate equality KDAT kidx_object_index == OldClientId. Where the old-ID lookup exists, it emits the corresponding new/server ID from clientid.klua.",
        "",
        "This is only a numeric crosswalk test. It does not prove that a KDAT object is a final ThingType, that the ID belongs to the item category, or that the mapped value is the correct DAT ID. The CSV column names intentionally retain the word candidate.",
        "",
        "## Counts",
        "",
        "- KDAT object-segment rows: **{:,}**".format(len(output_rows)),
        "- Distinct KDAT object indices: **{:,}**".format(len(seen)),
        "- Object-index range: **{}..{}**".format(object_ids[0], object_ids[-1]),
        "- Missing indices inside that range: **{}**".format(
            ", ".join(map(str, missing_object_indices)) or "none"
        ),
        "- Candidate joins with an old-to-new entry: **{:,}**".format(
            len(output_rows) - len(unmapped)
        ),
        "- Candidate joins without an old-to-new entry: **{:,}**".format(len(unmapped)),
        "- Unmapped indices below old-ID map start (103): **{:,}**".format(len(below_map_start)),
        "- Unmapped indices at or above 103: **{:,}**".format(len(internal_holes)),
        "- Segment labels containing an items/ path: **{:,}**".format(item_path_rows),
        "- Those items/ labels with candidate map entries: **{:,}**".format(mapped_item_path_rows),
        "- Non-empty labels with candidate map entries: **{:,}**".format(mapped_nonempty_labels),
        "",
        "### Unmapped IDs at/above 103",
        "",
        ", ".join(map(str, internal_holes)) or "none",
        "",
        "## Independent item-sound path cross-check",
        "",
        "- assets/sounds/items sound files available: **{:,}**".format(len(sound_stems)),
        "- items/... path occurrences in KDAT object labels: **{:,}**".format(len(sound_reference_rows)),
        "- Distinct items/... path tokens: **{:,}**".format(len(sound_token_counts)),
        "- Path occurrences matched to a real .kogg stem after suffix normalization: **{:,}/{:,}**".format(sound_matched_rows, len(sound_reference_rows)),
        "- Distinct path tokens matched to a sound file: **{:,}/{:,}**".format(
            len({row["items_path_label"].casefold() for row in sound_reference_rows if row["normalized_sound_stem"]}),
            len(sound_token_counts)
        ),
        "- Path occurrences with a candidate old-client-ID map entry: **{:,}/{:,}**".format(mapped_sound_rows, len(sound_reference_rows)),
        "- Mapped sound paths with a matching .kogg: **{:,}/{:,}**".format(mapped_sound_matched_rows, mapped_sound_rows),
        "- Unmapped sound paths with a matching .kogg: **{:,}/{:,}**".format(unmapped_sound_matched_rows, unmapped_sound_rows),
        "- Unmapped path occurrences: **{:,}**, across objects **{}**; all are below ID 103.".format(
            unmapped_sound_rows, ", ".join(map(str, sorted(unmapped_sound_object_ids)))
        ),
        "",
        "Examples with an independently present sound resource:",
        "- KDAT object 843 -> candidate OldClientId 843 -> new/server 7911; items/hoothootd resolves to hoothoot.kogg.",
        "- KDAT object 1128 -> candidate OldClientId 1128 -> new/server 918; items/powerGenerator resolves to powerGenerator.kogg.",
        "- KDAT object 169 -> candidate OldClientId 169 -> new/server 1094; items/gazerd and items/jumpfishd resolve to gazer.kogg and jumpfish.kogg.",
        "- KDAT object 296 -> candidate OldClientId 296 -> new/server 7644; items/clonetubed resolves to clonetube.kogg.",
        "- KDAT object 343 -> candidate OldClientId 343 -> new/server 7691; items/clonetubed resolves to clonetube.kogg.",
        "",
        "This supports the object-index/OldClientId alignment because the same KDAT records name sound assets that exist independently in the client tree. It still does not prove that every KDAT record is a ThingType or recover Item/Creature/Effect/Missile categories.",
        "",
        "## Sample candidate joins",
        "",
        "| KDAT object | KDAT record | Label sample | Candidate old ID | Candidate new/server ID |",
        "|---:|---:|---|---:|---:|",
    ]
    for row in example_rows:
        lines.append(
            "| {kidx_object_index} | {kdat_record_index} | {label} | "
            "{candidate_old_client_id} | {candidate_new_client_id} |".format(
                label=str(row["object_label_sample"]).replace("|", "\\|"), **row
            )
        )

    lines.extend([
        "",
        "Examples worth validating independently:",
        "- Object 843, label items/hoothootd: candidate 843 -> 7911.",
        "- Object 1128, label items/powerGenerator: candidate 1128 -> 918.",
        "- Object 476, label Books / Items / Furnitures / Bags: candidate 476 -> 461.",
        "",
        "## Interpretation and limitations",
        "",
        "The overlap is substantial (2,834 of 2,966 object indices) and the examples above are plausible resource-to-ID candidates. The segment index range begins at 0 and spans the low IDs where the client-ID map is mostly populated from 103 onward. This alignment makes the join worth further testing, but it is not independent proof: many integer IDs in this range have an entry in the client map simply because the mapping array is dense.",
        "",
        "The exceptions are significant. Some objects with items/ labels have no client-ID entry (for example object 11, items/headbuttreed); there are 30 internal map holes at or above 103; and one KDAT object index is absent from the segment manifest. These can be non-ThingType resources, shared resources, reserved IDs, or evidence that object index is not always the ThingType ID.",
        "",
        "Do not feed this candidate crosswalk directly into the DAT writer. To promote it to a confirmed mapping, independently validate multiple objects through decoded KDAT headers/group structure or native client/runtime references, and separately recover the DAT category for each ID.",
        "",
        "## Output",
        "",
        "- {}".format(OUTPUT.relative_to(ROOT).as_posix()),
        "- {}".format(SOUND_OUTPUT.relative_to(ROOT).as_posix()),
        "",
        "## Reproduction",
        "",
        "    py pxg_audit_kdat_object_clientid_crosswalk.py",
    ])
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("KDAT object rows: {}".format(len(output_rows)))
    print("Candidate map joins: {}".format(len(output_rows) - len(unmapped)))
    print("No map entry: {}".format(len(unmapped)))
    print("Items path labels: {} ({} joined)".format(
        item_path_rows, mapped_item_path_rows
    ))
    print("Sound references: {} ({} resolve to .kogg files)".format(
        len(sound_reference_rows), sound_matched_rows
    ))
    print("Sound-reference ID joins: {} mapped, {} unmapped".format(
        mapped_sound_rows, unmapped_sound_rows
    ))
    print("Matching sound files: {} mapped, {} unmapped".format(
        mapped_sound_matched_rows, unmapped_sound_matched_rows
    ))
    print("Sound crosswalk CSV: {}".format(SOUND_OUTPUT))
    print("Candidate CSV: {}".format(OUTPUT))
    print("Report: {}".format(REPORT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
