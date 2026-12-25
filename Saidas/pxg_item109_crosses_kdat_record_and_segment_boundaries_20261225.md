# Item 109 parser interval crosses KDAT record and object-segment boundaries — 2026-12-25

## Finding

Native parser sequence 10 is Item ThingType 109 and consumes KDAT interval [1105,1200), 95 bytes. This interval crosses two different boundaries:

1. KDAT record ordinal 2 ends at absolute offset 1131; record ordinal 3 begins at 1131.
2. The current physical object-segment row for KIDX object index 3 begins at absolute offset 1156 (record 3 local offset 25).

The parser interval therefore consists of:
- [1105,1131): 26 bytes at the tail of record 2;
- [1131,1156): 25 bytes at the beginning of record 3;
- [1156,1200): 44 bytes inside the currently indexed object-3 segment.

This is not merely a metadata overlap: the serialized Item 109 frame-reference array itself crosses these boundaries.

## Item 109 frame-reference layout

The parser payload starts with a 23-byte prefix, followed by nine 8-byte little-endian KIDX references. The references are KIDX 73 through 81:

| Zero-based reference index | KIDX | Absolute byte interval |
|---:|---:|---:|
| 0 | 73 | [1128,1136) |
| 1 | 74 | [1136,1144) |
| 2 | 75 | [1144,1152) |
| 3 | 76 | [1152,1160) |
| 4 | 77 | [1160,1168) |
| 5 | 78 | [1168,1176) |
| 6 | 79 | [1176,1184) |
| 7 | 80 | [1184,1192) |
| 8 | 81 | [1192,1200) |

Two exact split conditions follow:
- KIDX 73 is split by the KDAT record boundary at 1131: its first 3 bytes are in record 2 and its remaining 5 bytes are in record 3.
- KIDX 76 is split by the physical object-3 segment start at 1156: its first 4 bytes are before the segment and its remaining 4 bytes are inside it.

Thus, record ordinal boundaries and current object-segment boundaries are not guaranteed to align with native ThingType parser boundaries or even with individual 8-byte frame-reference entries.

## Evidence

- Parser crosswalk `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv`, sequence 10: Item 109, [1105,1200), 95 bytes, `partial_overlap`, record index 3, segment [1156,1830).
- Record dump `Saidas/pxg_kdat_record_dump/kdat_records.jsonl`:
  - record 2: [235,1131), SHA-256 `24847e17a0db86cb300d99c453ae3a16576d45e5a21e6b395023b09fcb4f8dd8`;
  - record 3: [1131,1830), SHA-256 `32338b15035624bcff5712689cf510ba076a54afcf3677ddbf029692414892b9`.
- Segment manifest `Saidas/pxg_kdat_object_segments.csv`: KIDX object index 3, record index 3, local start 25, absolute start 1156, end 1830.
- Raw bytes across the two record files reconstruct the complete 95-byte Item 109 parser interval exactly.

## Implications

Do not classify parser-to-segment joins solely by full containment in one physical record or one segment. A valid native ThingType may begin in the tail of one KDAT record, continue in another record, and have a frame-reference entry split by an object-segment boundary. The current `partial_overlap` status for Item 109 is a consequence of those boundary differences, not proof of malformed data.

This also means the previous Item 100–108 finding is only one region of a larger continuous parser stream. Its nine intervals are wholly inside record 2, while Item 109 crosses out of it.

## Next steps

1. Audit all parser intervals for crossings of KDAT record boundaries and object-segment boundaries, including crossings inside 8-byte references.
2. Revise the crosswalk model to represent byte-range fragments and preserve parser-entry identity across fragments; do not force one parser interval to one record.
3. Reassess existing `partial_overlap` and `outside_known_segments` classifications with boundary-aware interval joins.
4. Keep KDAT record ordinal, KIDX object index, native ThingType ID, and server Item ID as separate namespaces.

No production SPR/DAT artifact was modified.
