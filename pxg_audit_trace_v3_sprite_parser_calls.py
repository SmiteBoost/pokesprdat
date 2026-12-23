#!/usr/bin/env python3
"""Audit sprite-parser transform calls against the 500 native capture sizes.

Important: the trace stores full transform buffers for generic asset-loader
calls, but the parser-origin sprite calls only store buffer pointer and length.
Matching lengths do not identify a native sprite. The output labels all matches
as size-only candidates.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TRACE = ROOT / "Saidas/pxg_kdat_trace_v3_20261220_003950/metadata.jsonl"
NATIVE = ROOT / "Saidas/pxg_sprite_correlate/decompression_report.json"
TRACE_DIR = ROOT / "Saidas/pxg_kdat_trace_v3_20261220_003950"
OUTPUT = ROOT / "Saidas/pxg_trace_v3_native_capture_size_candidates_20261222.csv"
REPORT = ROOT / "Saidas/pxg_trace_v3_sprite_parser_call_audit_20261222.md"


def load_jsonl(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def lcs_pairs(native_sizes: list[int], trace_sizes: list[int]):
    n = len(native_sizes)
    m = len(trace_sizes)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            if native_sizes[i - 1] == trace_sizes[j - 1]:
                dp[i][j] = dp[i - 1][j - 1] + 1
            else:
                dp[i][j] = max(dp[i - 1][j], dp[i][j - 1])

    result = {}
    i, j = n, m
    while i and j:
        if native_sizes[i - 1] == trace_sizes[j - 1] and dp[i][j] == dp[i - 1][j - 1] + 1:
            result[i - 1] = j - 1
            i -= 1
            j -= 1
        elif dp[i - 1][j] >= dp[i][j - 1]:
            i -= 1
        else:
            j -= 1
    return result, dp[n][m]


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    events = load_jsonl(TRACE)
    native_report = json.loads(NATIVE.read_text(encoding="utf-8"))
    transforms = [e for e in events if e.get("type") == "transform_enter"]
    sprite_calls = [e for e in transforms if e.get("callerRva") == "0x29cbce"]
    generic_calls = [e for e in transforms if e.get("callerRva") == "0x4b8be6"]
    other_calls = [e for e in transforms if e not in sprite_calls and e not in generic_calls]
    native = sorted(native_report["results"], key=lambda row: int(row["call_id"]))

    sprite_sizes = [int(e["length"]) for e in sprite_calls]
    native_sizes = [int(e["compressed_size"]) for e in native]
    by_size: dict[int, list[int]] = {}
    for call in sprite_calls:
        by_size.setdefault(int(call["length"]), []).append(int(call["id"]))

    lcs, lcs_length = lcs_pairs(native_sizes, sprite_sizes)
    rows = []
    no_size_match = 0
    multiple_size_match = 0
    missing_transform_files = 0
    for index, capture in enumerate(native):
        size = int(capture["compressed_size"])
        candidates = by_size.get(size, [])
        if not candidates:
            no_size_match += 1
        if len(candidates) > 1:
            multiple_size_match += 1

        lcs_index = lcs.get(index)
        lcs_trace_id = (
            int(sprite_calls[lcs_index]["id"]) if lcs_index is not None else ""
        )
        rows.append({
            "native_capture_call_id": capture["call_id"],
            "native_sprite_id": capture["sprite_id"],
            "compressed_size": size,
            "trace_same_size_candidate_count": len(candidates),
            "trace_same_size_candidate_ids": ";".join(map(str, candidates)),
            "one_lcs_trace_index": lcs_index if lcs_index is not None else "",
            "one_lcs_trace_call_id": lcs_trace_id,
            "lcs_match_basis": "SIZE_ONLY_NOT_IDENTITY" if lcs_index is not None else "NO_LCS_PAIR",
        })

    for call in sprite_calls:
        call_id = int(call["id"])
        before = TRACE_DIR / "call_{:05d}_transform_before.bin".format(call_id)
        after = TRACE_DIR / "call_{:05d}_transform_after.bin".format(call_id)
        if not before.is_file() or not after.is_file():
            missing_transform_files += 1

    fields = list(rows[0])
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    report_lines = [
        "# PXG trace v3: sprite parser transform-call audit",
        "",
        "Trace file: {}".format(TRACE.relative_to(ROOT).as_posix()),
        "Native capture report: {}".format(NATIVE.relative_to(ROOT).as_posix()),
        "",
        "Parser-origin transform calls (caller RVA 0x29CBCE): {}".format(len(sprite_calls)),
        "Generic asset transform calls (caller RVA 0x4B8BE6): {}".format(len(generic_calls)),
        "Other transform calls: {}".format(len(other_calls)),
        "Native capture records: {}".format(len(native)),
        "Distinct compressed sizes in parser-origin calls: {}".format(len(by_size)),
        "Native captures with at least one same-size trace candidate: {}".format(len(native) - no_size_match),
        "Native captures with no same-size trace candidate: {}".format(no_size_match),
        "Native captures with multiple same-size trace candidates: {}".format(multiple_size_match),
        "Longest common ordered size subsequence: {}/{}".format(lcs_length, len(native)),
        "Parser-origin calls missing a transform_before/after binary pair: {}".format(missing_transform_files),
        "",
        "## First four anchors",
        "",
        "| Native sprite ID | Capture size | First parser trace call ID |",
        "|---:|---:|---:|",
        "| 145360 | 469 | 1480 |",
        "| 145361 | 1666 | 1481 |",
        "| 145362 | 2940 | 1482 |",
        "| 145363 | 2725 | 1483 |",
        "",
        "These four native captures were separately byte-exact matched against SPR shard 13 records 2097, 2098, 2099 and 2100. The trace itself only exposes their lengths and buffer pointers, not their complete buffer bytes.",
        "",
        "## Interpretation limits",
        "",
        "The same-size candidate list is not an ID mapping. {} native captures have more than one parser-origin trace call with the same compressed length, and repeated compressed sizes occur in the trace. The longest common subsequence is a deterministic alignment by length only; it is not proof that a particular trace call belongs to a particular native sprite.".format(multiple_size_match),
        "",
        "The trace contains full transform_before/after binaries for the generic asset loader calls. It contains no transform_before/after binary pair for the {} parser-origin sprite calls. The 128-byte intermediate_arg1 snapshots are stream-reader object context, not the full transformed sprite payload.".format(len(sprite_calls)),
        "",
        "This audit therefore confirms the parser-origin call path and establishes length-based correspondence for many sampled sprites, but it does not recover sprite IDs for all calls or decode the interior KIDX offset semantics.",
        "",
        "## Reproduction",
        "",
        "    py pxg_audit_trace_v3_sprite_parser_calls.py",
        "",
        "Output: Saidas/pxg_trace_v3_native_capture_size_candidates_20261222.csv",
        ""
    ]
    REPORT.write_text("\n".join(report_lines), encoding="utf-8")
    print("Sprite parser calls: {}".format(len(sprite_calls)))
    print("Generic asset transforms: {}".format(len(generic_calls)))
    print("Other transforms: {}".format(len(other_calls)))
    print("Native captures: {}".format(len(native)))
    print("Same-size candidates: {}".format(len(native) - no_size_match))
    print("No size candidate: {}".format(no_size_match))
    print("Multiple size candidates: {}".format(multiple_size_match))
    print("Ordered size LCS: {}".format(lcs_length))
    print("Parser transforms missing full binary pairs: {}".format(missing_transform_files))
    print("CSV: {}".format(OUTPUT))
    print("Report: {}".format(REPORT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
