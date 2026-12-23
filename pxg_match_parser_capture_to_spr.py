#!/usr/bin/env python3
"""Byte-exactly match parser-origin compressed buffers to decrypted SPR parents.

Run after pxg_validate_native_sprite_capture.py:
    py pxg_match_parser_capture_to_spr.py --capture-dir pxg_decompress_capture_YYYYMMDD_HHMMSS

The preferred source is transform-after. If that hook did not fire, the
validated native decoder input is used as a fallback. Decoder inputs are only
eligible after the validator confirms a complete standalone ZLIB stream and
exact equality with native RGBA output. Every parent match is still a full
byte-for-byte comparison; size and dimensions only filter candidates.

The native sprite ID is never treated as a KIDX index. KIDX rows are attached
only by the exact matched SPR parent (shard, ordinal).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import struct
import zlib
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEFAULT_VALIDATION = "validation_by_parser_call.csv"
REPORT_TEMPLATE = "Saidas/pxg_sprite_decrypted/things{shard}_report.csv"
DATA_TEMPLATE = "Saidas/pxg_sprite_decrypted/things{shard}_decrypted.spr"
KIDX_MAPPING = ROOT / "Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv"
DEFAULT_OUTPUT = "Saidas/pxg_parser_compressed_exact_spr_matches_20261223.csv"
DEFAULT_REPORT = "Saidas/pxg_parser_compressed_exact_spr_matches_20261223.md"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError("No output rows to write")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def load_kidx_by_parent(path: Path) -> dict[tuple[int, int], list[dict[str, str]]]:
    result: dict[tuple[int, int], list[dict[str, str]]] = defaultdict(list)
    for row in read_csv(path):
        if row.get("status") != "MATCH":
            continue
        key = (int(row["shard"]), int(row["ordinal"]))
        result[key].append(row)
    for entries in result.values():
        entries.sort(key=lambda row: int(row["kidx_index"]))
    return result


def split_names(value: str) -> list[str]:
    return [part for part in value.split(";") if part]


def transform_id_from_name(name: str) -> int | None:
    match = re.match(r"transform_(\d+)_parser_", name)
    return int(match.group(1)) if match else None


def capture_sequence_from_name(name: str) -> int | None:
    match = re.match(r"(?:transform|decompress)_(\d+)_parser_", name)
    return int(match.group(1)) if match else None


def classify_pointer(delta: int, compressed_size: int) -> str:
    if 0 <= delta < compressed_size:
        return "COMPRESSED_PAYLOAD"
    if -8 <= delta < 0:
        return "OUTER_HEADER"
    return "OUTSIDE_PARENT"


def optional_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    text = str(value).strip()
    try:
        return int(text, 0)
    except ValueError:
        return int(text, 16)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-dir", required=True)
    parser.add_argument("--validation-csv", default=DEFAULT_VALIDATION)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    parser.add_argument("--report", default=DEFAULT_REPORT)
    parser.add_argument("--first-shard", type=int, default=0)
    parser.add_argument("--last-shard", type=int, default=44)
    args = parser.parse_args()

    capture_dir = Path(args.capture_dir).resolve()
    validation_path = capture_dir / args.validation_csv
    if not validation_path.is_file():
        parser.error("Validation CSV not found: {}".format(validation_path))

    validation_rows = read_csv(validation_path)
    capture_rows: list[dict[str, object]] = []
    missing_transform_files = 0
    invalid_zlib_inputs = 0

    for row in validation_rows:
        parser_call_id = int(row["parser_call_id"])
        sprite_id = row.get("native_sprite_id", "")
        iv_r8 = optional_int(row.get("iv_r8_compressed_length"))
        iv_rsi = optional_int(row.get("iv_rsi_height"))
        iv_r15 = optional_int(row.get("iv_r15_width"))
        iv_r10 = optional_int(row.get("iv_r10_hex"))
        iv_seed = str(row.get("iv_seed_hex") or "").lower()
        iv_r10_status = row.get("iv_r10_matches_r8_xor_babaca11", "unknown")
        iv_seed_status = row.get("iv_seed_matches_expected", "unknown")
        transform_names = split_names(row.get("transform_after_files", ""))
        source_files = [(name, "transform_after") for name in transform_names]
        if not source_files:
            source_files = [
                (name, "decompress_input")
                for name in split_names(row.get("decompress_input_files", ""))
            ]

        for name, source_stage in source_files:
            path = capture_dir / name
            if not path.is_file():
                missing_transform_files += 1
                continue
            compressed = path.read_bytes()
            try:
                inflater = zlib.decompressobj()
                rgba = inflater.decompress(compressed) + inflater.flush()
                zlib_complete = (
                    inflater.eof
                    and not inflater.unused_data
                    and not inflater.unconsumed_tail
                )
            except zlib.error:
                rgba = b""
                zlib_complete = False
                invalid_zlib_inputs += 1

            capture_rows.append({
                "parser_call_id": parser_call_id,
                "native_sprite_id": sprite_id,
                "transform_id": transform_id_from_name(name),
                "capture_sequence_id": capture_sequence_from_name(name),
                "capture_stage": source_stage,
                "capture_file": name,
                "compressed": compressed,
                "compressed_size": len(compressed),
                "decoded_rgba": rgba,
                "decoded_rgba_bytes": len(rgba),
                "rgba_sha256": hashlib.sha256(rgba).hexdigest() if zlib_complete else "",
                "zlib_complete": zlib_complete,
                "iv_r8_compressed_length": iv_r8,
                "iv_rsi_height": iv_rsi,
                "iv_r15_width": iv_r15,
                "iv_r10_hex": iv_r10,
                "iv_seed_hex": iv_seed,
                "iv_r10_matches_r8_xor_babaca11": iv_r10_status,
                "iv_seed_matches_expected": iv_seed_status,
            })

    if not capture_rows:
        parser.error(
            "No usable transform-after or decoder-input buffers found in validation CSV"
        )

    by_size: dict[int, list[dict[str, object]]] = defaultdict(list)
    for row in capture_rows:
        by_size[int(row["compressed_size"])].append(row)

    kidx_by_parent = load_kidx_by_parent(KIDX_MAPPING)
    output_state: dict[int, dict[str, object]] = {}
    size_candidates_checked = 0

    for shard in range(args.first_shard, args.last_shard + 1):
        report_path = ROOT / REPORT_TEMPLATE.format(shard=shard)
        data_path = ROOT / DATA_TEMPLATE.format(shard=shard)
        if not report_path.is_file():
            raise FileNotFoundError(report_path)

        shard_data: bytes | None = None
        for record in read_csv(report_path):
            compressed_size = int(record["compressed_size"])
            possible = by_size.get(compressed_size)
            if not possible:
                continue

            for capture in possible:
                capture["size_candidate_count"] = int(capture.get("size_candidate_count", 0)) + 1
                size_candidates_checked += 1

            usable = [row for row in possible if row["zlib_complete"]]
            if not usable:
                continue
            if shard_data is None:
                if not data_path.is_file():
                    raise FileNotFoundError(data_path)
                shard_data = data_path.read_bytes()

            header_offset = int(record["header_offset"], 0)
            payload_start = header_offset + 8
            payload_end = payload_start + compressed_size
            if header_offset < 0 or payload_end > len(shard_data):
                continue

            encoded_width, encoded_height, encoded_size = struct.unpack_from(
                "<HHI", shard_data, header_offset
            )
            header_width = encoded_width ^ 0xFACE
            header_height = encoded_height ^ 0xFACE
            header_size = encoded_size ^ 0xBABACA11
            if (
                header_width != int(record["width"])
                or header_height != int(record["height"])
                or header_size != compressed_size
            ):
                continue

            payload = memoryview(shard_data)[payload_start:payload_end]

            for capture in usable:
                source = capture["compressed"]
                if len(source) != compressed_size or payload != source:
                    continue

                width = int(record["width"])
                height = int(record["height"])
                raw_size_matches = len(capture["decoded_rgba"]) == width * height * 4
                parent = {
                    "shard": shard,
                    "ordinal": int(record["ordinal"]),
                    "header": record["header_offset"],
                    "header_offset": header_offset,
                    "width": width,
                    "height": height,
                    "compressed_size": compressed_size,
                    "decoded_size_matches_parent": raw_size_matches,
                }
                matches = capture.setdefault("matches", [])
                assert isinstance(matches, list)
                matches.append(parent)

        del shard_data

    output_rows: list[dict[str, object]] = []
    unique_matches = 0
    multiple_matches = 0
    dimension_disambiguated_matches = 0
    dimension_mismatch_rows = 0
    unmatched = 0
    exact_parents_with_kidx = 0
    exact_parents_without_kidx = 0
    payload_pointer_count = 0
    header_pointer_count = 0
    outside_pointer_count = 0
    iv_parent_checks_ok = 0
    iv_parent_checks_bad = 0
    iv_missing_on_exact_parent = 0

    for capture in capture_rows:
        matches = capture.get("matches", [])
        assert isinstance(matches, list)
        valid_matches = [
            match for match in matches
            if bool(match.get("decoded_size_matches_parent"))
        ]
        invalid_dimension_matches = [
            match for match in matches
            if not bool(match.get("decoded_size_matches_parent"))
        ]

        if len(valid_matches) == 1 and len(matches) == 1:
            status = "BYTE_EXACT_UNIQUE"
            unique_matches += 1
        elif len(valid_matches) == 1 and len(matches) > 1:
            status = "BYTE_EXACT_UNIQUE_AFTER_RGBA_DIMENSION_CHECK"
            dimension_disambiguated_matches += 1
        elif len(valid_matches) > 1 and len(valid_matches) == len(matches):
            status = "BYTE_EXACT_MULTIPLE"
            multiple_matches += 1
        elif len(valid_matches) > 1:
            status = "BYTE_EXACT_MULTIPLE_WITH_DIMENSION_MISMATCH"
            multiple_matches += 1
        elif matches:
            status = "BYTE_EXACT_RGBA_DIMENSION_MISMATCH"
            dimension_mismatch_rows += 1
        else:
            status = "NO_BYTE_EXACT_MATCH"
            unmatched += 1

        all_entries: list[dict[str, str]] = []
        locations = []
        parent_dims_match = []
        pointer_links = []
        payload_refs = []
        header_refs = []
        outside_refs = []
        for match in matches:
            shard = int(match["shard"])
            ordinal = int(match["ordinal"])
            parent_key = "{}:{}".format(shard, ordinal)
            locations.append(
                "{}:{}:{}:{}x{}".format(
                    shard, ordinal, match["header"], match["width"], match["height"]
                )
            )
            parent_dims_match.append(
                parent_key if match["decoded_size_matches_parent"]
                else parent_key + ":DECODED_SIZE_MISMATCH"
            )

        # KIDX entries are attached only to exact parents whose decoded RGBA
        # byte count agrees with width * height * 4.
        iv_parent_results = []
        iv_values_present = (
            capture.get("iv_r8_compressed_length") is not None
            and capture.get("iv_r15_width") is not None
            and capture.get("iv_rsi_height") is not None
            and capture.get("iv_r10_hex") is not None
            and bool(capture.get("iv_seed_hex"))
        )
        iv_formula_ok = (
            capture.get("iv_r10_matches_r8_xor_babaca11") == "yes"
            and capture.get("iv_seed_matches_expected") == "yes"
        )

        for match in valid_matches:
            shard = int(match["shard"])
            ordinal = int(match["ordinal"])
            parent_iv_r8_ok = (
                iv_values_present
                and int(capture["iv_r8_compressed_length"]) == int(match["compressed_size"])
            )
            parent_iv_r15_ok = (
                iv_values_present
                and int(capture["iv_r15_width"]) == int(match["width"])
            )
            parent_iv_rsi_ok = (
                iv_values_present
                and int(capture["iv_rsi_height"]) == int(match["height"])
            )
            parent_iv_r10_ok = capture.get("iv_r10_matches_r8_xor_babaca11") == "yes"
            parent_iv_seed_ok = capture.get("iv_seed_matches_expected") == "yes"
            parent_iv_ok = (
                parent_iv_r8_ok
                and parent_iv_r15_ok
                and parent_iv_rsi_ok
                and parent_iv_r10_ok
                and parent_iv_seed_ok
            )
            iv_parent_results.append({
                "parent": "{}:{}".format(shard, ordinal),
                "r8": parent_iv_r8_ok,
                "r15": parent_iv_r15_ok,
                "rsi": parent_iv_rsi_ok,
                "r10": parent_iv_r10_ok,
                "seed": parent_iv_seed_ok,
                "ok": parent_iv_ok,
            })
            entries = kidx_by_parent.get((shard, ordinal), [])
            all_entries.extend(entries)
            for entry in entries:
                index = entry["kidx_index"]
                delta = int(entry["delta_payload"])
                size = int(entry["record_size"])
                classification = classify_pointer(delta, size)
                link = "{}:{}={}@{}".format(shard, ordinal, index, delta)
                pointer_links.append(link)
                if classification == "COMPRESSED_PAYLOAD":
                    payload_refs.append("{}@{}".format(index, delta))
                    payload_pointer_count += 1
                elif classification == "OUTER_HEADER":
                    header_refs.append("{}@{}".format(index, delta))
                    header_pointer_count += 1
                else:
                    outside_refs.append("{}@{}".format(index, delta))
                    outside_pointer_count += 1

        if valid_matches and all_entries:
            exact_parents_with_kidx += 1
        elif valid_matches:
            exact_parents_without_kidx += 1

        if valid_matches:
            if not iv_values_present:
                iv_missing_on_exact_parent += 1
                iv_parent_status = "IV_METADATA_MISSING"
            elif iv_parent_results and all(item["ok"] for item in iv_parent_results):
                iv_parent_checks_ok += 1
                iv_parent_status = "IV_MATCHES_EXACT_PARENT"
            else:
                iv_parent_checks_bad += 1
                iv_parent_status = "IV_PARENT_MISMATCH"
        else:
            iv_parent_status = "NO_DIMENSION_VALID_PARENT"

        output_rows.append({
            "parser_call_id": capture["parser_call_id"],
            "native_sprite_id": capture["native_sprite_id"],
            "transform_id": capture["transform_id"] if capture["transform_id"] is not None else "",
            "capture_sequence_id": capture["capture_sequence_id"] if capture["capture_sequence_id"] is not None else "",
            "capture_stage": capture["capture_stage"],
            "capture_file": capture["capture_file"],
            "compressed_size": capture["compressed_size"],
            "decoded_rgba_bytes": capture["decoded_rgba_bytes"],
            "rgba_sha256": capture["rgba_sha256"],
            "zlib_complete": capture["zlib_complete"],
            "iv_r8_compressed_length": capture.get("iv_r8_compressed_length"),
            "iv_r15_width": capture.get("iv_r15_width"),
            "iv_rsi_height": capture.get("iv_rsi_height"),
            "iv_r10_hex": (
                "0x{:08x}".format(int(capture["iv_r10_hex"]))
                if capture.get("iv_r10_hex") is not None else ""
            ),
            "iv_seed_hex": capture.get("iv_seed_hex", ""),
            "iv_expected_seed_hex": (
                "efbeadde" + (
                    (int(capture["iv_r8_compressed_length"]) ^ 0xBABACA11) & 0xFFFFFFFF
                ).to_bytes(4, "little").hex()
                if capture.get("iv_r8_compressed_length") is not None else ""
            ),
            "iv_r10_matches_r8_xor_babaca11": capture.get("iv_r10_matches_r8_xor_babaca11", "unknown"),
            "iv_seed_matches_expected": capture.get("iv_seed_matches_expected", "unknown"),
            "iv_exact_parent_checks": ";".join(
                "{}:R8={}:R15={}:RSI={}:R10={}:SEED={}".format(
                    item["parent"],
                    "yes" if item["r8"] else "no",
                    "yes" if item["r15"] else "no",
                    "yes" if item["rsi"] else "no",
                    "yes" if item["r10"] else "no",
                    "yes" if item["seed"] else "no",
                )
                for item in iv_parent_results
            ),
            "iv_exact_parent_status": iv_parent_status,
            "size_candidate_count": capture.get("size_candidate_count", 0),
            "exact_match_count": len(matches),
            "dimension_valid_match_count": len(valid_matches),
            "dimension_mismatch_match_count": len(invalid_dimension_matches),
            "status": status,
            "exact_locations": ";".join(locations),
            "exact_parent_decoded_sizes": ";".join(parent_dims_match),
            "kidx_parent_entry_count": len(all_entries),
            "kidx_parent_links": ";".join(pointer_links),
            "kidx_payload_pointer_count": len(payload_refs),
            "kidx_payload_pointer_ids": ";".join(payload_refs),
            "kidx_header_pointer_count": len(header_refs),
            "kidx_header_pointer_ids": ";".join(header_refs),
            "kidx_outside_pointer_count": len(outside_refs),
            "kidx_outside_pointer_ids": ";".join(outside_refs),
        })

    output_path = ROOT / args.output
    report_path = ROOT / args.report
    write_csv(output_path, output_rows)

    report_lines = [
        "# Parser-origin compressed buffers matched to decrypted SPR parents",
        "",
        "Capture directory: {}".format(capture_dir),
        "Compressed source buffers examined: {}".format(len(capture_rows)),
        "Source stages: {}".format(
            "; ".join(
                "{}={}".format(stage, sum(1 for row in capture_rows if row["capture_stage"] == stage))
                for stage in sorted({row["capture_stage"] for row in capture_rows})
            )
        ),
        "Missing source files: {}".format(missing_transform_files),
        "Inputs that did not inflate as complete zlib streams: {}".format(invalid_zlib_inputs),
        "SPR size candidates checked: {}".format(size_candidates_checked),
        "",
        "## Exact matching",
        "",
        "- Byte-exact unique parent matches with valid RGBA dimensions: {}".format(unique_matches),
        "- Byte-exact matches disambiguated by RGBA dimensions: {}".format(dimension_disambiguated_matches),
        "- Byte-exact multiple parent matches with valid RGBA dimensions: {}".format(multiple_matches),
        "- Byte-exact matches with no dimension-valid parent: {}".format(dimension_mismatch_rows),
        "- No byte-exact parent match: {}".format(unmatched),
        "- Exact dimension-valid parents with KIDX entries: {}".format(exact_parents_with_kidx),
        "- Exact parents without KIDX entries: {}".format(exact_parents_without_kidx),
        "- Transform captures with an exact parent and all IV registers/seed matching it: {}".format(iv_parent_checks_ok),
        "- Transform captures with an exact parent but IV metadata mismatch: {}".format(iv_parent_checks_bad),
        "- Transform captures with an exact parent but missing IV metadata: {}".format(iv_missing_on_exact_parent),
        "",
        "## KIDX pointers on exact parents",
        "",
        "- KIDX entries whose deltas land inside compressed payloads: {}".format(payload_pointer_count),
        "- KIDX entries whose deltas land inside outer headers: {}".format(header_pointer_count),
        "- KIDX entries outside parent bounds: {}".format(outside_pointer_count),
        "",
        "KIDX links are attached only through exact parent (shard, ordinal). The native sprite ID is never used as a KIDX lookup key.",
        "Source selection prefers transform-after; if absent, decoder-input is used after independent ZLIB/native-RGBA validation. The parent match itself remains byte-for-byte.",
        "IV metadata is a separate validation: R8 must equal parent compressed size, R15 parent width, RSI parent height, and R10/seed must satisfy the captured 0xBABACA11/0xDEADBEEF formulas.",
        "Every compressed buffer is compared byte-for-byte. Size equality only narrows candidates.",
        "",
        "CSV: {}".format(output_path.relative_to(ROOT).as_posix()),
        "",
    ]
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(report_lines), encoding="utf-8")

    print("Compressed source buffers: {}".format(len(capture_rows)))
    print("Byte-exact unique, RGBA-valid: {}".format(unique_matches))
    print("Dimension-disambiguated matches: {}".format(dimension_disambiguated_matches))
    print("Byte-exact multiple, RGBA-valid: {}".format(multiple_matches))
    print("Byte-exact but RGBA dimensions invalid: {}".format(dimension_mismatch_rows))
    print("No exact match: {}".format(unmatched))
    print("KIDX payload/header/outside: {}/{}/{}".format(
        payload_pointer_count, header_pointer_count, outside_pointer_count
    ))
    print("Source stages: {}".format(
        "; ".join(
            "{}={}".format(stage, sum(1 for row in capture_rows if row["capture_stage"] == stage))
            for stage in sorted({row["capture_stage"] for row in capture_rows})
        )
    ))
    print("CSV: {}".format(output_path))
    print("Report: {}".format(report_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
