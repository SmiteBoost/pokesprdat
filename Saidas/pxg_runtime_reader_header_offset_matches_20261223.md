# Runtime reader offset correlation: 10 native sprite IDs mapped to exact SPR parents

Date: 2026-12-23

## Result

The existing native capture `pxg_decompress_capture_20261222_222219` contains 14 parser calls for 10 distinct native sprite IDs. The parser's reader-helper trace exposes a file-offset value at the first `READ_U16_CANDIDATE` entry. For each call:

- the first U16 helper's observed RDX value equals the SPR report's `header_offset`;
- the second U16 helper's observed RDX value equals `header_offset + 2`;
- the two U16 return values, XOR-decoded with `0xFACE`, equal the report width and height;
- the U32 return value, XOR-decoded with `0xBABACA11`, equals the report compressed payload size;
- the following buffer-read request length equals that compressed payload size;
- the report's decoded RGBA size equals `width * height * 4`.

The 10 resulting (shard, ordinal) matches are unique when checked against all 45 decrypted SPR shard report CSVs.

## Correlated native IDs

| Native ID | Parser calls | Header offset | Exact parent | Dimensions | Compressed bytes |
|---:|---|---:|---|---:|---:|
| 145360 | 1 | 0x156f4a9 | shard 13 / ordinal 2097 | 17x19 | 469 |
| 145361 | 2 | 0x156f686 | shard 13 / ordinal 2098 | 38x44 | 1666 |
| 145362 | 3 | 0x156fd10 | shard 13 / ordinal 2099 | 52x68 | 2940 |
| 145363 | 4, 5 | 0x1570894 | shard 13 / ordinal 2100 | 54x71 | 2725 |
| 136442 | 6, 13, 14 | 0xe8fab7 | shard 11 / ordinal 6177 | 15x15 | 508 |
| 136443 | 7 | 0xe8fcbb | shard 11 / ordinal 6178 | 16x17 | 539 |
| 137169 | 8 | 0xf62d7f | shard 11 / ordinal 6904 | 17x19 | 683 |
| 137170 | 9 | 0xf63032 | shard 11 / ordinal 6905 | 17x19 | 684 |
| 137171 | 10 | 0xf632e6 | shard 11 / ordinal 6906 | 17x19 | 687 |
| 137172 | 11, 12 | 0xf6359d | shard 11 / ordinal 6907 | 17x19 | 678 |

The 14 parser calls include repeated loads of IDs 145363, 136442 and 137172. Repeats resolve to the same parent offsets.

## Why this is stronger than size/dimension narrowing

Previously, 137169 had one size/dimension candidate (11:6904), while 137172 had three (11:6907, 12:1018, 12:1086). The runtime offset now selects 11:6904 and 11:6907, respectively. Their width, height and compressed size also agree with the live parser reads. This resolves the prior candidate ambiguity without relying on byte-fetch readback from the GitHub connector.

This method maps the native parser's actual selected outer SPR record. It is an independent runtime-to-report join, not a claim that the compressed bytes were re-compared byte-for-byte in this particular pass. The eight IDs previously labeled BYTE_EXACT_UNIQUE retain that stronger status; 137169 and 137172 now have unique runtime header-offset/field matches.

## Reader helper behavior

The runtime dump of the helper candidates shows:
- U16 read advances the reader cursor at object offset +0x48 by two bytes and reads from the data pointer at +0x58.
- U32 read advances the same cursor by four bytes.
- Buffer read consumes the requested byte count from that reader buffer.

The correlation CSV preserves the first and second U16 helper offsets and decoded values. It deliberately omits unrelated/clobbered helper registers.

## Artifact

Machine-readable result:
`Saidas/pxg_runtime_reader_header_offset_matches_20261223.csv`

The CSV has one row per unique native sprite ID, including parser call ID, observed header offset, second U16 offset, decoded width/height/compressed size, matched shard/ordinal, and RGBA-size checks.

## Consequence and remaining blocker

The native-to-outer-record association is now established for all 10 IDs in the capture. This does not decode KIDX interior offsets: those are separate references within compressed parent payloads and still require the native consumer/inflater state or crop/placement interpretation.

No final Redemption 10.98 `things.spr` or `things.dat` has been generated.
