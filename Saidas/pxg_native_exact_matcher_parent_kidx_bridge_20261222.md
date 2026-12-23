# Full native-capture exact matcher: parent-based KIDX bridge

Date: 2026-12-22

## What changed

`pxg_match_native_captures_exact.py` now does two operations in one pass:

1. It compares the full post-transform compressed bytes from each of the 500 native capture records against every same-size candidate outer payload in the 45 decrypted SPR shards. A hit is accepted only on byte equality, not only dimensions or compressed length.
2. For every exact outer parent (`shard`, `ordinal`), it looks up all KIDX rows in `Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv` with that same parent. It never uses the native sprite ID as a KIDX key.

New output columns:

- `kidx_parent_entry_count`: number of KIDX indices which point to the exact matched parent record.
- `kidx_indices_by_parent`: KIDX index and compressed-payload delta pairs.
- `kidx_deltas_by_parent`: the per-parent delta values.
- `kidx_parent_links`: explicit `shard:ordinal=kidx@delta` associations.
- `kidx_parent_link_status`: whether an exact parent has KIDX entries.

## Reproduction

From the repository root, with the complete `Saidas` folders present:

    py pxg_match_native_captures_exact.py
    py pxg_verify_native_spr_matches.py

The first script writes `Saidas/pxg_native_capture_exact_matches_20261222.csv`. The second independently reopens each exact payload, checks the encrypted header fields after XOR decoding, compares the full compressed bytes, inflates zlib, checks `width * height * 4`, and recomputes the parent-based KIDX links.

## Current proven sample

The first four captures were independently byte-compared in this session:

| Native ID | Exact parent | Dimensions | KIDX entries on parent |
|---:|---|---:|---|
| 145360 | shard 13 / record 2097 | 17x19 | 145375 at delta 440 |
| 145361 | shard 13 / record 2098 | 38x44 | none in current map |
| 145362 | shard 13 / record 2099 | 52x68 | 145376 at 231; 145377 at 2915 |
| 145363 | shard 13 / record 2100 | 54x71 | none in current map |

For native ID 145363, the alternative size-pair candidate shard 18 / record 472 was rejected: its payload first differs at byte offset 4.

## Execution boundary

The 500-record full matcher and verifier have been updated in GitHub but have not been run against the user's complete local checkout in this session. The four sample matches above are already confirmed byte for byte. Do not assume the rest of the 500 have been matched until the generated report is committed and checked.

Even after the exact parent map is complete, KIDX interior offsets still need interpretation. Tests have already shown that sample deltas are inside a single continuous DEFLATE block, not standalone zlib streams or direct RGBA offsets. The new exact matcher establishes parent associations; it does not yet reconstruct sprite rectangles or produce a finished SPR/DAT.

## KIDX pointer-range guard

The full KIDX map contains 291,937 pointers across 219,922 parent records. Of these, 291,298 have deltas inside the compressed payload; 639 have deltas from -8 through -1 and therefore point into the 8-byte outer header; zero are outside the parent record interval. The matcher now reports these categories separately:

- `kidx_in_payload_count` / `kidx_payload_pointer_ids`
- `kidx_header_pointer_count` / `kidx_header_pointer_ids`
- `kidx_outside_parent_count` / `kidx_outside_pointer_ids`
- `kidx_pointer_range_status`

The verifier independently recomputes the classifications from the parent mapping. The header pointers must not be treated as zlib bytes. Also, even an in-payload pointer has not yet been shown to be a valid sprite start: the five test deltas are inside a single continuous DEFLATE block.