#!/usr/bin/env python3
"""Validate native PXG sprite transform and decompression captures.

Run from the repository root:
    py pxg_validate_native_sprite_capture.py --capture-dir pxg_decompress_capture_YYYYMMDD_HHMMSS

All joins use parserCallId and exact bytes. Equal sizes alone are never
considered proof that two buffers are the same sprite.

When present, IV initializer registers and seed are recorded and checked
separately from decoder integrity. The exact SPR matcher later compares R8,
R15 and RSI with the byte-exact parent's compressed size, width and height.
"""

from __future__ import annotations

import argparse
import csv
import json
import zlib
from collections import defaultdict
from pathlib import Path
from typing import Any


def load_jsonl(path: Path) -> tuple[list[dict[str, Any]], int]:
    events: list[dict[str, Any]] = []
    malformed = 0
    with path.open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                malformed += 1
                continue
            if isinstance(value, dict):
                events.append(value)
            else:
                malformed += 1
    return events, malformed


def read_bytes(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except OSError:
        return None


def join_values(values: list[object]) -> str:
    return ";".join(str(value) for value in values)


def parse_register(value: object) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    text = str(value).strip()
    try:
        return int(text, 0)
    except ValueError:
        return int(text, 16)


def analyze(capture_dir: Path, events: list[dict[str, Any]]):
    parser_events: dict[int, dict[str, Any]] = {}
    iv_initializers: dict[int, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    transforms: dict[int, dict[str, dict[str, Any]]] = {}
    decompressors: dict[int, dict[str, dict[str, Any]]] = {}
    skipped: dict[str, int] = defaultdict(int)

    for event in events:
        kind = str(event.get("event", ""))
        if kind.endswith("_SKIPPED"):
            skipped[kind] += 1

        parser_id = event.get("parserCallId")
        if kind == "PARSER_ENTER" and parser_id is not None:
            parser_events[int(parser_id)] = event

        if kind in ("SPRITE_IV_INIT_ENTER", "SPRITE_IV_INIT_LEAVE") and parser_id is not None:
            iv_initializers[int(parser_id)][kind].append(event)

        if kind.startswith("SPRITE_TRANSFORM_"):
            transform_id = event.get("transformId")
            if transform_id is not None:
                transforms.setdefault(int(transform_id), {})[kind] = event

        if kind.startswith("DECOMPRESS_"):
            call_id = event.get("callId")
            if call_id is not None:
                decompressors.setdefault(int(call_id), {})[kind] = event

    by_parser_transform: dict[int, list[tuple[int, dict[str, Any]]]] = defaultdict(list)
    by_parser_decompress: dict[int, list[tuple[int, dict[str, Any]]]] = defaultdict(list)

    for transform_id, bundle in transforms.items():
        source = bundle.get("SPRITE_TRANSFORM_ENTER") or bundle.get("SPRITE_TRANSFORM_AFTER") or {}
        parser_id = source.get("parserCallId")
        if parser_id is not None:
            by_parser_transform[int(parser_id)].append((transform_id, bundle))

    for call_id, bundle in decompressors.items():
        source = bundle.get("DECOMPRESS_ENTER") or bundle.get("DECOMPRESS_INPUT") or {}
        parser_id = source.get("parserCallId")
        if parser_id is not None:
            by_parser_decompress[int(parser_id)].append((call_id, bundle))

    parser_ids = sorted(set(parser_events) | set(by_parser_transform) | set(by_parser_decompress))
    totals: dict[str, int] = defaultdict(int)
    totals["parser_calls"] = len(parser_ids)
    totals["transform_calls"] = len(transforms)
    totals["decompress_calls"] = len(decompressors)
    output_rows: list[dict[str, Any]] = []

    for parser_id in parser_ids:
        parser_event = parser_events.get(parser_id, {})
        sprite_id = parser_event.get("spriteId", "")
        transform_items = sorted(by_parser_transform.get(parser_id, []))
        decompress_items = sorted(by_parser_decompress.get(parser_id, []))
        iv_bundle = iv_initializers.get(parser_id, {})
        iv_enter_events = iv_bundle.get("SPRITE_IV_INIT_ENTER", [])
        iv_leave_events = iv_bundle.get("SPRITE_IV_INIT_LEAVE", [])
        iv_enter = iv_enter_events[0] if iv_enter_events else {}
        iv_leave = iv_leave_events[-1] if iv_leave_events else {}
        iv_registers = iv_enter.get("registers", {}) or {}
        iv_r8 = parse_register(iv_registers.get("r8"))
        iv_rsi = parse_register(iv_registers.get("rsi"))
        iv_r15 = parse_register(iv_registers.get("r15"))
        iv_r10 = parse_register(iv_registers.get("r10"))
        iv_expected_r10 = (iv_r8 ^ 0xBABACA11) & 0xFFFFFFFF if iv_r8 is not None else None
        iv_expected_seed = (
            (0xDEADBEEF).to_bytes(4, "little") + iv_expected_r10.to_bytes(4, "little")
        ).hex() if iv_expected_r10 is not None else ""
        iv_seed_hex = str(iv_enter.get("seedHex") or "").lower()
        iv_r10_match = iv_r10 == iv_expected_r10 if iv_r10 is not None and iv_expected_r10 is not None else None
        iv_seed_match = iv_seed_hex == iv_expected_seed if iv_seed_hex and iv_expected_seed else None
        transform_declared_lengths = [
            int(bundle.get("SPRITE_TRANSFORM_ENTER", {}).get("length", 0) or 0)
            for _, bundle in transform_items
        ]
        transform_declared_lengths = [value for value in transform_declared_lengths if value > 0]
        iv_r8_transform_match = (
            iv_r8 in transform_declared_lengths
            if iv_r8 is not None and transform_declared_lengths
            else None
        )
        decompress_declared_lengths = [
            int(bundle.get("DECOMPRESS_ENTER", {}).get("srcLength", 0) or 0)
            for _, bundle in decompress_items
        ]
        decompress_declared_lengths = [
            value for value in decompress_declared_lengths if value > 0
        ]
        iv_r8_decompress_match = (
            iv_r8 in decompress_declared_lengths
            if iv_r8 is not None and decompress_declared_lengths
            else None
        )

        transform_before_names: list[str] = []
        transform_after_names: list[str] = []
        transform_before_sizes: list[int] = []
        transform_after_sizes: list[int] = []
        transform_after_buffers: list[tuple[int, bytes]] = []
        transform_length_errors: list[int] = []

        for transform_id, bundle in transform_items:
            enter = bundle.get("SPRITE_TRANSFORM_ENTER", {})
            current_sprite = enter.get("spriteId", sprite_id)
            declared_size = int(enter.get("length", 0) or 0)
            before_path = capture_dir / (
                "transform_{:06d}_parser_{:06d}_sprite_{}_before.bin".format(
                    transform_id, parser_id, current_sprite
                )
            )
            after_path = capture_dir / (
                "transform_{:06d}_parser_{:06d}_sprite_{}_after.bin".format(
                    transform_id, parser_id, current_sprite
                )
            )
            before = read_bytes(before_path)
            after = read_bytes(after_path)

            if before is None:
                totals["missing_transform_before"] += 1
                transform_before_names.append("")
            else:
                totals["transform_before_files"] += 1
                transform_before_names.append(before_path.name)
                transform_before_sizes.append(len(before))
                if declared_size and len(before) != declared_size:
                    transform_length_errors.append(transform_id)

            if after is None:
                totals["missing_transform_after"] += 1
                transform_after_names.append("")
            else:
                totals["transform_after_files"] += 1
                transform_after_names.append(after_path.name)
                transform_after_sizes.append(len(after))
                transform_after_buffers.append((transform_id, after))
                if declared_size and len(after) != declared_size:
                    transform_length_errors.append(transform_id)

        decompress_input_names: list[str] = []
        decompress_output_names: list[str] = []
        decompress_input_buffers: list[tuple[int, bytes]] = []
        decompress_output_buffers: list[tuple[int, bytes]] = []
        decompress_statuses: list[int] = []
        decompress_capacities: list[int] = []
        decompress_recorded_lengths: list[int] = []
        zlib_equal_calls: list[int] = []
        decompress_integrity_ok_calls: list[int] = []
        zlib_states: list[str] = []
        input_equal_transform_calls: list[int] = []

        for call_id, bundle in decompress_items:
            enter = bundle.get("DECOMPRESS_ENTER", {})
            leave = bundle.get("DECOMPRESS_LEAVE", {})
            current_sprite = enter.get("spriteId", sprite_id)
            input_path = capture_dir / (
                "decompress_{:06d}_parser_{:06d}_sprite_{}_input.bin".format(
                    call_id, parser_id, current_sprite
                )
            )
            output_path = capture_dir / (
                "decompress_{:06d}_parser_{:06d}_sprite_{}_output.bin".format(
                    call_id, parser_id, current_sprite
                )
            )
            source = read_bytes(input_path)
            native_output = read_bytes(output_path)

            if source is None:
                totals["missing_decompress_input"] += 1
                decompress_input_names.append("")
            else:
                totals["decompress_input_files"] += 1
                decompress_input_names.append(input_path.name)
                decompress_input_buffers.append((call_id, source))
                expected_src = int(enter.get("srcLength", 0) or 0)
                if expected_src and len(source) != expected_src:
                    zlib_states.append("INPUT_LENGTH_MISMATCH")
                else:
                    try:
                        inflater = zlib.decompressobj()
                        inflated = inflater.decompress(source) + inflater.flush()
                        complete = (
                            inflater.eof
                            and not inflater.unused_data
                            and not inflater.unconsumed_tail
                        )
                        if not complete:
                            zlib_states.append("ZLIB_STREAM_INCOMPLETE")
                        elif native_output is None:
                            zlib_states.append("ZLIB_COMPLETE_NATIVE_OUTPUT_MISSING")
                        elif inflated == native_output:
                            zlib_states.append("ZLIB_NATIVE_OUTPUT_EXACT")
                            zlib_equal_calls.append(call_id)
                            totals["zlib_native_output_equal"] += 1
                        else:
                            zlib_states.append("ZLIB_NATIVE_OUTPUT_MISMATCH")
                    except zlib.error:
                        zlib_states.append("INPUT_NOT_STANDALONE_ZLIB")
            if native_output is None:
                totals["missing_decompress_output"] += 1
                decompress_output_names.append("")
            else:
                totals["decompress_output_files"] += 1
                decompress_output_names.append(output_path.name)
                decompress_output_buffers.append((call_id, native_output))

            status = leave.get("status")
            status_value = int(status) if status is not None else None
            if status_value is not None:
                decompress_statuses.append(status_value)
                if status_value != 0:
                    zlib_states.append("DECODER_STATUS_NONZERO")
            else:
                zlib_states.append("DECODER_STATUS_MISSING")

            capacity = enter.get("dstCapacity")
            capacity_value = int(capacity) if capacity is not None else None
            if capacity_value is not None:
                decompress_capacities.append(capacity_value)
            else:
                zlib_states.append("DESTINATION_CAPACITY_MISSING")

            actual = leave.get("outputLength")
            actual_value = int(actual) if actual is not None else None
            if actual_value is not None:
                decompress_recorded_lengths.append(actual_value)
            else:
                zlib_states.append("RECORDED_OUTPUT_LENGTH_MISSING")

            output_file_length_ok = (
                native_output is not None
                and actual_value is not None
                and len(native_output) == actual_value
            )
            capacity_length_ok = (
                actual_value is not None
                and capacity_value is not None
                and actual_value == capacity_value
            )
            if native_output is not None and actual_value is not None and len(native_output) != actual_value:
                zlib_states.append("RECORDED_OUTPUT_LENGTH_MISMATCH")
            if actual_value is not None and capacity_value is not None and actual_value != capacity_value:
                zlib_states.append("OUTPUT_LENGTH_DIFFERS_FROM_CAPACITY")
            if (
                status_value == 0
                and output_file_length_ok
                and capacity_length_ok
            ):
                decompress_integrity_ok_calls.append(call_id)
                totals["decompress_integrity_ok"] += 1

        for call_id, source in decompress_input_buffers:
            if any(source == transformed for _, transformed in transform_after_buffers):
                input_equal_transform_calls.append(call_id)
        totals["transform_after_equals_decompress_input"] += len(input_equal_transform_calls)

        if transform_length_errors:
            validation = "TRANSFORM_LENGTH_MISMATCH"
        elif decompress_items and zlib_equal_calls:
            all_decompressors_equal = len(zlib_equal_calls) == len(decompress_items)
            all_integrity_ok = len(decompress_integrity_ok_calls) == len(decompress_items)
            all_transform_inputs_match = len(input_equal_transform_calls) == len(decompress_items)
            if all_decompressors_equal and all_integrity_ok and all_transform_inputs_match:
                validation = "TRANSFORM_INPUT_AND_ZLIB_OUTPUT_VERIFIED"
            elif all_decompressors_equal and all_integrity_ok:
                validation = "ZLIB_OUTPUT_VERIFIED_TRANSFORM_INPUT_NOT_MATCHED"
            elif all_decompressors_equal:
                validation = "ZLIB_OUTPUT_VERIFIED_STATUS_OR_LENGTH_UNCONFIRMED"
            else:
                validation = "PARTIAL_DECOMPRESSOR_VERIFICATION"
        elif decompress_items:
            validation = "DECOMPRESSOR_NOT_VERIFIED"
        elif transform_items:
            validation = "TRANSFORM_CAPTURE_ONLY"
        else:
            validation = "PARSER_EVENT_WITHOUT_CAPTURED_STAGE"

        totals["validation_" + validation] += 1
        output_rows.append({
            "parser_call_id": parser_id,
            "native_sprite_id": sprite_id,
            "parser_arg0": parser_event.get("arg0", ""),
            "parser_arg1": parser_event.get("arg1", ""),
            "parser_arg3": parser_event.get("arg3", ""),
            "parser_arg4": parser_event.get("arg4", ""),
            "parser_arg5": parser_event.get("arg5", ""),
            "parser_arg6": parser_event.get("arg6", ""),
            "parser_arg7": parser_event.get("arg7", ""),
            "iv_init_count": len(iv_enter_events),
            "iv_init_return_count": len(iv_leave_events),
            "iv_r8_compressed_length": iv_r8 if iv_r8 is not None else "",
            "iv_rsi_height": iv_rsi if iv_rsi is not None else "",
            "iv_r15_width": iv_r15 if iv_r15 is not None else "",
            "iv_r10_hex": "0x{:08x}".format(iv_r10) if iv_r10 is not None else "",
            "iv_expected_r10_hex": "0x{:08x}".format(iv_expected_r10) if iv_expected_r10 is not None else "",
            "iv_r10_matches_r8_xor_babaca11": (
                "yes" if iv_r10_match else "no" if iv_r10_match is False else "unknown"
            ),
            "iv_seed_hex": iv_seed_hex,
            "iv_expected_seed_hex": iv_expected_seed,
            "iv_seed_matches_expected": (
                "yes" if iv_seed_match else "no" if iv_seed_match is False else "unknown"
            ),
            "iv_r8_matches_transform_length": (
                "yes" if iv_r8_transform_match else "no" if iv_r8_transform_match is False else "unknown"
            ),
            "iv_r8_matches_decompress_input_length": (
                "yes" if iv_r8_decompress_match else "no" if iv_r8_decompress_match is False else "unknown"
            ),
            "iv_state_before_hex": iv_enter.get("stateBeforeHex", ""),
            "iv_state_after_hex": iv_leave.get("stateAfterHex", ""),
            "transform_count": len(transform_items),
            "transform_ids": join_values([item[0] for item in transform_items]),
            "transform_before_files": join_values(transform_before_names),
            "transform_after_files": join_values(transform_after_names),
            "transform_before_lengths": join_values(transform_before_sizes),
            "transform_after_lengths": join_values(transform_after_sizes),
            "transform_length_error_ids": join_values(sorted(set(transform_length_errors))),
            "decompress_count": len(decompress_items),
            "decompress_call_ids": join_values([item[0] for item in decompress_items]),
            "decompress_input_files": join_values(decompress_input_names),
            "decompress_output_files": join_values(decompress_output_names),
            "decompress_input_lengths": join_values([len(item[1]) for item in decompress_input_buffers]),
            "decompress_output_lengths": join_values([len(item[1]) for item in decompress_output_buffers]),
            "destination_capacities": join_values(decompress_capacities),
            "recorded_output_lengths": join_values(decompress_recorded_lengths),
            "decompress_statuses": join_values(decompress_statuses),
            "decompress_integrity_ok_calls": join_values(decompress_integrity_ok_calls),
            "transform_after_equals_decompress_input_calls": join_values(input_equal_transform_calls),
            "zlib_output_equals_native_calls": join_values(zlib_equal_calls),
            "zlib_checks": join_values(zlib_states),
            "validation_status": validation,
        })

    return output_rows, dict(totals), dict(skipped)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-dir", required=True)
    parser.add_argument("--csv", default="validation_by_parser_call.csv")
    parser.add_argument("--report", default="validation_report.md")
    args = parser.parse_args()

    capture_dir = Path(args.capture_dir).resolve()
    metadata = capture_dir / "metadata.jsonl"
    if not metadata.is_file():
        parser.error("metadata.jsonl not found: {}".format(metadata))

    events, malformed = load_jsonl(metadata)
    rows, totals, skipped = analyze(capture_dir, events)
    csv_path = capture_dir / args.csv
    report_path = capture_dir / args.report

    if rows:
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        fields = list(rows[0])
        with csv_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    fully_verified = totals.get("validation_TRANSFORM_INPUT_AND_ZLIB_OUTPUT_VERIFIED", 0)
    zlib_only = totals.get("validation_ZLIB_OUTPUT_VERIFIED_TRANSFORM_INPUT_NOT_MATCHED", 0)
    report_lines = [
        "# Native sprite transform/decompression validation",
        "",
        "Capture directory: {}".format(capture_dir),
        "JSONL events: {}".format(len(events)),
        "Malformed JSONL lines: {}".format(malformed),
        "ParserCallId groups: {}".format(totals.get("parser_calls", 0)),
        "Transform calls: {}".format(totals.get("transform_calls", 0)),
        "Candidate decoder calls: {}".format(totals.get("decompress_calls", 0)),
        "",
        "## Buffer files",
        "",
        "- Transform-before files: {}".format(totals.get("transform_before_files", 0)),
        "- Transform-after files: {}".format(totals.get("transform_after_files", 0)),
        "- Decompress-input files: {}".format(totals.get("decompress_input_files", 0)),
        "- Decompress-output files: {}".format(totals.get("decompress_output_files", 0)),
        "- Missing transform-before files: {}".format(totals.get("missing_transform_before", 0)),
        "- Missing transform-after files: {}".format(totals.get("missing_transform_after", 0)),
        "- Missing decompress-input files: {}".format(totals.get("missing_decompress_input", 0)),
        "- Missing decompress-output files: {}".format(totals.get("missing_decompress_output", 0)),
        "",
        "## Byte-level validation",
        "",
        "- Parser calls with transform-after == decoder-input, complete zlib equality, successful decoder status and matching destination/output lengths: {}".format(fully_verified),
        "- Parser calls with Python-zlib == native-output but no transform/input match and valid decoder status/length: {}".format(zlib_only),
        "- Decoder calls with status=0 and actual output length equal to both native output file size and destination capacity: {}".format(totals.get("decompress_integrity_ok", 0)),
        "- Transform-after buffers equal to a decoder input: {}".format(totals.get("transform_after_equals_decompress_input", 0)),
        "- Decoder outputs equal to independent zlib output: {}".format(totals.get("zlib_native_output_equal", 0)),
        "- Parser calls with IV initializer event: {}".format(
            sum(1 for row in rows if int(row.get("iv_init_count", 0) or 0) > 0)
        ),
        "- Parser calls where IV R10 and seed match R8-derived expectation: {}".format(
            sum(1 for row in rows if row["iv_r10_matches_r8_xor_babaca11"] == "yes" and row["iv_seed_matches_expected"] == "yes")
        ),
        "- Parser calls where IV R8 matches transform input length: {}".format(
            sum(1 for row in rows if row["iv_r8_matches_transform_length"] == "yes")
        ),
        "- Parser calls where IV R8 matches native decoder-input length: {}".format(
            sum(1 for row in rows if row["iv_r8_matches_decompress_input_length"] == "yes")
        ),
        "- Skipped capture events: {}".format(skipped),
        "",
        "## Status counts",
    ]
    for key, value in sorted(totals.items()):
        if key.startswith("validation_"):
            report_lines.append("- {}: {}".format(key.removeprefix("validation_"), value))
    report_lines.extend([
        "",
        "A TRANSFORM_INPUT_AND_ZLIB_OUTPUT_VERIFIED result confirms three exact checks for the same parserCallId: transform-after bytes equal decoder-input bytes, decoder-input is a complete zlib stream, and independent Python zlib output equals the native decoder output.",
        "",
        "A length match alone is never accepted as identity. This report uses parserCallId and byte equality.",
        "",
        "IV checks are separate from decoder validation. For each parserCallId, the report records R8/R15/RSI/R10, the 8-byte seed and state snapshots from the IV initializer. R10 should equal R8 XOR 0xBABACA11 and the seed should equal LE32(0xDEADBEEF) followed by LE32(R10). R15/RSI are cross-checked against the exact SPR parent later by the matcher.",
        "",
        "Detailed table: {}".format(csv_path.name),
    ])
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print("ParserCallId groups: {}".format(totals.get("parser_calls", 0)))
    print("Transform calls: {}".format(totals.get("transform_calls", 0)))
    print("Decoder calls: {}".format(totals.get("decompress_calls", 0)))
    print("Fully verified parser calls: {}".format(fully_verified))
    print("Zlib-only verified parser calls: {}".format(zlib_only))
    print("CSV: {}".format(csv_path))
    print("Report: {}".format(report_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
