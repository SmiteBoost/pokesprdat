# Native sprite transform + decompression capture

Date: 2026-12-22

## Purpose

Trace_v3 isolated 1,013 parser-origin sprite transform calls at RVA 0x29CBCE, but it did not save the corresponding transform buffers. It saved transform bytes for generic asset-loader calls instead. The current collector captures parser-origin buffers with the native sprite ID and a unique parserCallId.

## Hooks

- Parser entry: module RVA 0x29C9F0. Argument 2 is recorded as the native sprite ID; each invocation receives a unique parserCallId.
- Sprite stream transform: module RVA 0x4BA2D0. While a parser invocation is active on the same thread, the collector records args[0..3], captures the mutable buffer at arg1 with length arg2 before the call, and captures it again after the call.
- Candidate post-transform decoder: module RVA 0x8093B0. While a parser invocation is active, the collector records the four arguments, captures decoder input, destination capacity, return status, actual output length and native output bytes.
- Candidate reader helpers at 0x470070, 0x470130 and 0x46FCA0 are retained as diagnostics associated with the active parserCallId.

Transform and decoder hooks are filtered to active parser calls. Generic asset-loader transforms are not mixed into the sprite captures.

## Run on the PXG PC

With the PXG client running, from the folder containing the repository:

    py pxg_decompress_capture.py --process pxgme.exe

Load/open the sprite assets, then stop with Ctrl+C. The script prints its timestamped output folder.

## Step 1: validate the transform and decoder

Run, replacing the folder with the exact folder printed by the collector:

    py pxg_validate_native_sprite_capture.py --capture-dir pxg_decompress_capture_YYYYMMDD_HHMMSS

The validator writes two files into that capture folder:

- validation_by_parser_call.csv
- validation_report.md

The strongest successful status is TRANSFORM_INPUT_AND_ZLIB_OUTPUT_VERIFIED. It means, for every decoder call belonging to that parserCallId:

1. transform-after bytes are byte-for-byte equal to decoder-input bytes;
2. decoder input is a complete zlib stream with no trailing data;
3. independent Python zlib output is byte-for-byte equal to the native decoder output;
4. native decoder status is zero;
5. the recorded output length equals both the destination capacity and the saved native output file length.

ZLIB_OUTPUT_VERIFIED_TRANSFORM_INPUT_NOT_MATCHED confirms only the zlib/native-output comparison and successful output-length checks. ZLIB_OUTPUT_VERIFIED_STATUS_OR_LENGTH_UNCONFIRMED must not be treated as a full pass. A length-only match is never accepted as proof.

The decoder at 0x8093B0 must not be labelled zlib uncompress until the byte-level checks pass repeatedly.

## Step 2: match captured sprites against all 45 decrypted SPR shards

After the validator has produced validation_by_parser_call.csv, run:

    py pxg_match_parser_capture_to_spr.py --capture-dir pxg_decompress_capture_YYYYMMDD_HHMMSS

The matcher prefers a captured transform-after buffer. If there is no transform-after buffer for a parserCallId, it falls back to the captured DECOMPRESS_INPUT buffer. The fallback is eligible only when the validator has independently established a complete standalone ZLIB stream, native decoder status 0, exact native RGBA output equality, and output length equal to both destination capacity and saved output length. In either case, the matcher requires the entire compressed byte string to equal an outer SPR payload byte-for-byte, then checks the encrypted outer header and verifies width * height * 4 decoded bytes.

The script writes:

- Saidas/pxg_parser_compressed_exact_spr_matches_20261223.csv
- Saidas/pxg_parser_compressed_exact_spr_matches_20261223.md

For a candidate record, it first validates the 8-byte outer header by reversing the width/height XOR 0xFACE and compressed-size XOR 0xBABACA11 fields. It then accepts a match only when the entire captured compressed payload equals the outer SPR payload byte-for-byte. It also confirms the captured zlib output has width * height * 4 bytes.

For every exact parent, KIDX indices are joined by exact (shard, ordinal) identity. The native sprite ID is never used as a KIDX index. KIDX pointers inside the outer header (-8..-1) are listed separately from pointers inside compressed payload bytes.

## Step 3: expected artifacts to preserve

Keep the following together in the capture folder:

- metadata.jsonl
- transform_*_before.bin and transform_*_after.bin
- decompress_*_input.bin and decompress_*_output.bin
- validation_by_parser_call.csv
- validation_report.md

The two SPR match outputs should also be copied/committed under Saidas in the repository. The metadata and binary filenames contain both parserCallId and native sprite ID so repeated loads do not merge accidentally.

## Existing evidence

Trace_v3 contains 1,013 parser-origin transform calls at caller RVA 0x29CBCE, 1,508 generic asset-loader transforms and 8 other calls. The first four parser-origin lengths (469, 1666, 2940, 2725) match the sizes of older native captures 145360–145363; those older captures are independently byte-exact against shard13 records2097–2100. The trace itself did not save the full parser-origin buffers, so this ordered size match does not identify the remaining native IDs.

## Current limitation

No final .spr or .dat has been generated yet. The new capture must be run on the user's PXG PC. After the runtime output is available, the validation and exact matcher scripts can establish the native transform, the true decompressor signature, and the exact SPR parent for each captured sprite.

## Additional IV initialization and parser-stack capture

The latest collector also hooks the IV/state initializer at RVA `0x4BA2B0` and disassembles its entry. For each parserCallId it records:
- the two-pointer initializer arguments;
- the 8-byte seed supplied to the initializer;
- the 80-byte state before and after initialization;
- caller registers R8, RSI, R15 and R10 (when available).

`PARSER_ENTER` now records args 0 through 7, including the stack arguments consumed by the parser. Static disassembly shows it uses the seventh/eighth parser arguments as a stream-reader pointer/flag; preserving them is useful to reconstruct where the KDAT cursor advances.

## Salsa-shaped state evidence (offline captures)

The committed 200-pair state capture audit shows 200/200 calls use 8 rounds, nonce word 0 = 0xDEADBEEF, nonce word 1 = compressed_length XOR 0xBABACA11, and a block counter that starts at zero and advances by ceil(compressed_length/64). The 256-bit key words and Salsa sigma constants are identical across all 200 samples.

A standard Salsa20/8 replay was tested against four complete transform outputs (IDs 145360–145363). It reproduces the interior region exactly in all four samples (7,560 bytes total). The first `length mod 64` bytes do not match the standard stream, while the final `length mod 64` bytes remain unchanged from the input. Thus this is strong evidence for a Salsa20/8-compatible interior core, but **not** a complete PXG transform implementation.

Audit artifacts:
- `pxg_audit_salsa8_state_capture.py`
- `Saidas/pxg_salsa8_state_capture_audit_20261222.csv`
- `Saidas/pxg_salsa8_transform_partial_replay_20261222.csv`
- `Saidas/pxg_salsa8_state_capture_audit_20261222.md`

The unresolved prefix path is the immediate next reverse-engineering target. Do not use the partial Salsa20/8 replay as a full decryptor.
## Latest collector refinement

The collector now also snapshots the full 80-byte transform state at RVA 0x4BA2D0 before and after the transform call (`stateBeforeHex` and `stateAfterHex`). It expands the transform entry disassembly to up to 512 instructions and the IV initializer disassembly to up to 180 instructions.

This is intended to expose any state changes or helper calls associated with the special leading partial-prefix path. The state and buffer snapshots are associated with the same parserCallId and transformId.
## IV initializer register mapping confirmed on four exact SPR matches

Five existing IV_INIT_ENTRY calls (four unique native sprite IDs; 145363 was captured twice) have been compared against the native inflate report and byte-exact shard13 SPR parents 2097–2100. All five events satisfy R8=compressed length, R15=outer SPR width, RSI=outer SPR height, R10=(R8 XOR 0xBABACA11), and IV bytes = LE32(0xDEADBEEF)||LE32(R10). Native RGBA output length also equals width*height*4 for all samples.

Reproducible audit: `pxg_audit_iv_init_registers.py`, `Saidas/pxg_iv_init_register_correlation_20261222.csv`, `Saidas/pxg_iv_init_register_correlation_20261222.md`.
## IV initializer validation is now part of the capture pipeline

`pxg_validate_native_sprite_capture.py` groups `SPRITE_IV_INIT_ENTER/LEAVE` events by `parserCallId`. It records the IV seed and state snapshots plus R8, RSI, R15 and R10 from the saved caller register context. It checks:

- `R10 == R8 XOR 0xBABACA11`;
- seed bytes `ef be ad de || LE32(R10)`;
- R8 matches one of the transform input lengths under the same parserCallId.

The validator CSV includes `iv_init_count`, `iv_r8_compressed_length`, `iv_rsi_height`, `iv_r15_width`, `iv_r10_hex`, `iv_seed_hex`, expected values, formula statuses and the before/after state snapshots.

`pxg_match_parser_capture_to_spr.py` carries these fields into the exact payload match and compares them against each dimension-valid outer SPR parent:
- R8 against the exact parent compressed size;
- R15 against the parent width;
- RSI against the parent height;
- R10 and seed against the captured formulas.

The matcher exports `iv_exact_parent_checks` and `iv_exact_parent_status`. `IV_MATCHES_EXACT_PARENT` means all register/seed checks agree with the exact byte-matched parent. Missing IV metadata is reported separately as `IV_METADATA_MISSING`; it does not automatically invalidate the independent transform/zlib byte checks. These checks are diagnostics and do not replace exact payload comparison.

## Live capture result: decoder-input path verified (2026-12-22 22:22)

Capture folder: `pxg_decompress_capture_20261222_222219`.

The capture contains 233 valid JSONL events, 14 parserCallId groups, 14 decoder calls, 14 decoder inputs and 14 native decoder outputs. It contains zero calls to the currently hooked `0x4BA2D0` routine, so there are no transform-before/after files in this run.

All 14 calls passed the independent decoder checks: the input is a complete standalone ZLIB stream; Python zlib output equals the native output byte-for-byte; native status is zero; output length equals the destination capacity and saved output file length. All 14 IV events also passed R10 and seed formula checks. The captured IV R8 equals the decoder source length for all 14 parser calls; the updated validator reports this as `iv_r8_matches_decompress_input_length`.

The 14 calls represent 10 distinct native sprite IDs: 145360, 145361, 145362, 145363, 136442, 136443, 137169, 137170, 137171 and 137172. IDs 145363, 136442 and 137172 were repeated. The updated matcher uses decoder-input buffers as a fallback source when transform-after is absent. This allows exact byte matching against the 45 SPR shards without claiming that hook `0x4BA2D0` captured the sprite transform.

The matching run against the local 45 decrypted SPR binaries has not yet been executed; exact parent (shard, ordinal) matches and KIDX links are still pending. No final Redemption `.spr/.dat` have been generated.
