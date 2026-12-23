# PXG trace v3: sprite parser transform-call audit

Date: 2026-12-22

## Confirmed call classification

- Total transform calls: 2,529.
- Parser-origin sprite calls (caller RVA `0x29CBCE`): **1,013**.
- Generic asset-loader calls (caller RVA `0x4B8BE6`): **1,508**.
- Other caller (`0x4B8E76`): **8**.
- Native capture report entries: **500**.

The parser-origin call lengths range from 47 to 6,952 bytes (median 759; 555 distinct lengths). These calls are distinct from generic asset transforms, which must not be mixed into SPR reconstruction.

## Comparison with the 500 native captures

- 496/500 native capture compressed sizes occur at least once in the parser-origin trace.
- Four native capture sizes do not occur in the 1,013 parser-origin trace calls.
- 210 native captures have multiple trace calls with the same size (up to 16 candidates).
- A deterministic longest common subsequence over ordered sizes is 474/500.

| Native sprite ID | Capture size | First parser trace call ID |
|---:|---:|---:|
| 145360 | 469 | 1480 |
| 145361 | 1666 | 1481 |
| 145362 | 2940 | 1482 |
| 145363 | 2725 | 1483 |

The first four native captures are independently byte-exact against shard 13 records 2097–2100. The first four parser-origin trace calls have the same ordered compressed lengths. The trace itself does not store the full transformed buffers for those calls, so this is not a byte-exact trace-to-capture join.

## Capture gap

The trace stores full `transform_before/after` binary pairs for the 1,508 generic asset-loader transforms. It stores no such binary pair for the 1,013 parser-origin sprite transforms. The 128-byte `intermediate_arg1` snapshots are stream-reader object context, not the complete transformed sprite payload.

Therefore the trace conclusively identifies the parser-origin decode call path and its compressed input lengths, but it does not establish the native sprite ID for every trace call, nor the meaning of KIDX interior offsets. The next runtime capture must hook the parser and save the actual buffer passed to the transform/decompressor together with the parser's sprite ID. The committed `pxg_decompress_capture.py` captures the parser ID and candidate decompressor input/output; it should be run against the local PXG process.

## Reproduction

    py pxg_audit_trace_v3_sprite_parser_calls.py

Outputs:
- `Saidas/pxg_trace_v3_native_capture_size_candidates_20261222.csv`
- `Saidas/pxg_trace_v3_sprite_parser_call_audit_20261222.md`
