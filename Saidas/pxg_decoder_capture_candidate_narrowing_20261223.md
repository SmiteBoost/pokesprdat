# Candidate narrowing for native IDs 137169 and 137172

Date: 2026-12-23

## New evidence

The two previously unresolved decoder calls are now narrowed using all 45 decrypted SPR shard reports. This is a metadata candidate filter, not a byte-exact match.

The native capture report `Saidas/pxg_sprite_correlate/decompression_report.json` independently records:

| Native ID | Compressed bytes | Native RGBA bytes | RGBA dimensions implied by byte count |
|---:|---:|---:|---:|
| 137169 | 683 | 1292 | 17x19 |
| 137172 | 678 | 1292 | 17x19 |

The capture output artifacts are committed as:
- `pxg_decompress_capture_20261222_222219/decompress_000008_parser_000008_sprite_137169_input.bin`
- `pxg_decompress_capture_20261222_222219/decompress_000008_parser_000008_sprite_137169_output.bin`
- `pxg_decompress_capture_20261222_222219/decompress_000011_parser_000011_sprite_137172_input.bin`
- `pxg_decompress_capture_20261222_222219/decompress_000011_parser_000011_sprite_137172_output.bin`

Their Git blob IDs equal the corresponding files under `Saidas/pxg_sprite_correlate` (input = `*_after.bin`; output = `decompressed/*.raw`). This establishes that the capture and correlation directories contain the same committed binary blobs; the earlier inconsistent readback was a transport/encoding issue, not evidence that the underlying files differ.

## All-shard candidate filter

All 45 `thingsN_report.csv` files were checked for records whose width, height, compressed size and decoded size match the native calls.

- **137169 (683 bytes, 17x19, 1292 decoded):** exactly one metadata candidate across all 45 shards: shard 11 / ordinal 6904 / header `0xf62d7f`.
- **137172 (678 bytes, 17x19, 1292 decoded):** three metadata candidates across all 45 shards:
  - shard 11 / ordinal 6907 / header `0xf6359d`;
  - shard 12 / ordinal 1018 / header `0x692588`;
  - shard 12 / ordinal 1086 / header `0x69f6c5`.

The two known exact neighbors are:
- shard 11 / ordinal 6905: native ID 137170, 684 bytes, 17x19;
- shard 11 / ordinal 6906: native ID 137171, 687 bytes, 17x19.

Thus the strongest candidate sequence is four consecutive 17x19 records in shard 11, ordinals 6904–6907. The first and last still require complete compressed-payload byte comparison; ordinal adjacency is supporting evidence only.

## KIDX parent join

The all-shard KIDX map attaches KIDX 137181 to candidate parent shard 11 / ordinal 6904 at payload delta 9. The known exact neighbors retain:
- shard 11 / ordinal 6905: KIDX 137182 @ 163 and 137183 @ 463;
- shard 11 / ordinal 6906: KIDX 137184 @ 644.

No KIDX row was found for shard 11 / ordinal 6907 in the mapping file. No KIDX rows were found for the two shard-12 alternatives in this check. These are parent joins from the mapping table, not proof of KIDX semantics or image crop coordinates.

## What is and is not proven

- The native decoder successfully produced complete 1292-byte RGBA outputs for both IDs; the native decompression report says 500/500 captures succeeded with no errors.
- 137169 has one unique size+dimension candidate across all 45 shards.
- 137172 has three size+dimension candidates; the shard-11 ordinal-6907 sequence is compelling but not yet unique.
- **Neither new parent is promoted to BYTE_EXACT_UNIQUE** until the complete ZLIB input is compared against the complete compressed payload at each candidate parent.
- No final Redemption `.spr` or `.dat` has been produced.

## Reproduction

Run the existing full matcher locally against the committed capture:
```powershell
py pxg_match_parser_capture_to_spr.py --capture-dir pxg_decompress_capture_20261222_222219
```
It checks the full compressed payload bytes and then joins KIDX rows only by the exact parent `(shard, ordinal)`. Expected output paths:
- `Saidas/pxg_parser_compressed_exact_spr_matches_20261223.csv`
- `Saidas/pxg_parser_compressed_exact_spr_matches_20261223.md`

This run does not require a new Frida capture.
