# Decoder capture candidate audit (2026-12-23)

## Scope

Audited the committed native decoder capture `pxg_decompress_capture_20261222_222219` against the existing all-500 size-pair candidate manifest `Saidas/pxg_native_capture_candidate_locations_20261222.csv` and earlier byte-exact evidence.

The capture validation CSV contains 14 parser calls. All 14 have complete standalone ZLIB inputs, native status 0, exact Python/native RGBA output agreement, and matching output capacities. This audit does not claim new byte-exact parent matches: the candidate manifest filters by compressed size and decoded RGBA length, not compressed-byte identity.

## Candidate audit

| Parser calls | Native IDs | Candidate parents | Evidence / status |
|---|---|---:|---|
| 1 | 145360 | 1 | shard 13, ordinal 2097; previously byte-exact confirmed |
| 2 | 145361 | 1 | shard 13, ordinal 2098; size-pair candidate only in this audit |
| 3 | 145362 | 1 | shard 13, ordinal 2099; size-pair candidate only in this audit |
| 4–5 | 145363 | 2 | shard 13 ordinal 2100 or shard 18 ordinal 472; prior direct byte test rejected shard 18 and confirmed shard 13 |
| 6, 13–14 | 136442 | 3 | prior independent byte-exact test confirms shard 11, ordinal 6177; alternatives were rejected by byte mismatch |
| 7 | 136443 | 1 | shard 11, ordinal 6178; size-pair candidate only |
| 8 | 137169 | 1 | shard 11, ordinal 6904; size-pair candidate only |
| 9 | 137170 | 2 | prior independent byte-exact test confirms shard 11, ordinal 6905; alternative rejected |
| 10 | 137171 | 3 | shard 11 ordinal 6906, shard 11 ordinal 6918, or shard 21 ordinal 2730; unresolved by size alone |
| 11–12 | 137172 | 3 | shard 11 ordinal 6907, shard 12 ordinal 1018, or shard 12 ordinal 1086; unresolved by size alone |

Repeated parser calls for 145363, 136442 and 137172 should be deduplicated by exact compressed bytes and parser call metadata, not treated as distinct sprite assets.

## What this establishes

- The 14 decoder inputs have matching compressed-size and RGBA-size candidates in the existing 500-capture candidate manifest.
- 145360–145363 are localized to shard 13; the 145363 ambiguity is already resolved by a prior byte-exact comparison.
- 136442 and 137170 have prior independent byte-exact parent confirmations.
- 136443 and 137169 each have one size-pair candidate, but still require byte-exact confirmation.
- 137171 and 137172 remain ambiguous and require byte-exact comparison.
- A size-pair candidate is not proof of identity. Do not join native sprite IDs numerically to KIDX indices.

## Next exact operation

Run `pxg_match_parser_capture_to_spr.py` on the local checkout, where all 45 decrypted shard binaries and the capture directory are present. The script compares complete compressed bytes and attaches KIDX rows only through the exact parent `(shard, ordinal)`.

Expected outputs:
- `Saidas/pxg_parser_compressed_exact_spr_matches_20261223.csv`
- `Saidas/pxg_parser_compressed_exact_spr_matches_20261223.md`

These output files were not present on the repository default branch at audit time. No new exact match is claimed here.
