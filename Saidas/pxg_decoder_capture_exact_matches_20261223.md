# Exact parent matches from the 2026-12-22 native decoder capture

Date: 2026-12-23

## Method

Compared the complete ZLIB input bytes saved for the new native decoder calls against the compressed payload slices in decrypted SPR shards. For each candidate parent, the comparison used the exact byte range beginning at `header_offset + 8`; compressed length and decoded RGBA length were not accepted as proof by themselves.

The binary artifacts were read from the repository at the exact committed paths. Base64 transport output was normalized for line wrapping before comparison. The relevant full shard data and per-shard reports were loaded for shards 11, 13, 18 and 21.

## Results

Eight distinct native IDs were confirmed by a unique byte-exact parent in the tested candidate shards:

| Native ID | Exact parent | Dimensions | KIDX entries on exact parent |
|---:|---|---:|---|
| 145360 | shard 13 / ordinal 2097 | 17x19 | 145375 @ delta 440 |
| 145361 | shard 13 / ordinal 2098 | 38x44 | none |
| 145362 | shard 13 / ordinal 2099 | 52x68 | 145376 @ 231; 145377 @ 2915 |
| 145363 | shard 13 / ordinal 2100 | 54x71 | none |
| 136442 | shard 11 / ordinal 6177 | 15x15 | 136455 @ 405 |
| 136443 | shard 11 / ordinal 6178 | 16x17 | 136456 @ 366 |
| 137170 | shard 11 / ordinal 6905 | 17x19 | 137182 @ 163; 137183 @ 463 |
| 137171 | shard 11 / ordinal 6906 | 17x19 | 137184 @ 644 |

The exact byte comparisons newly add 145361, 145362, 136443 and 137171 to the earlier confirmed set. Previously documented exact matches 145360, 145363, 136442 and 137170 were independently reproduced.

## Unresolved calls

- 137169: not confirmed in this audit. The committed capture artifact has a Git tree size of 683 bytes, but the binary-fetch transport returned a decoded buffer inconsistent with that size (1019 bytes after normalization). This is a transport/readback integrity issue, not evidence of a non-match.
- 137172: not confirmed in this audit for the same reason; the committed artifact's tree size is 678 bytes, while the binary-fetch transport returned 1006 bytes. Its three size-pair candidates therefore remain unresolved pending a reliable byte readback or local matcher run.

The repeated parser observations for 145363 and 136442 do not create additional distinct assets. The repeated 137172 observations also remain one unresolved native ID.

## KIDX interpretation boundary

The KIDX rows above are attached only through the exact parent key (shard, ordinal). They are not joined by numeric equality with the native ID. The deltas are physical offsets inside the parent record; the existing DEFLATE audit shows that sample interior offsets are inside one continuous DEFLATE block, not independent ZLIB streams. This report does not infer crop rectangles or convert deltas directly to RGBA offsets.

## Next stage

1. Resolve reliable binary readback for 137169 and 137172, then run the full 14-call matcher.
2. Use the exact parent links as known test vectors for a native-reader experiment that explains how KIDX interior pointers select image regions or decoder state.
3. Only after that interpretation is validated, implement the PXG-to-standard SPR exporter and complete KDAT attribute decoding / DAT writer.

No final Redemption `.spr` or `.dat` is produced by this audit.
