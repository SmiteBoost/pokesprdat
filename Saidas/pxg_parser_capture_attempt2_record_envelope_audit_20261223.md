# Parser-consumed KDAT ranges versus complete KIDX-derived offset envelopes

Date: 2026-12-23
Repository: `SmiteBoost/pokesprdat`

## Purpose

The attempt-2 crosswalk classified 2,158 parser-consumed ranges as `outside_known_segments`. That means the range did not fit inside or overlap a segment inferred from KIDX object pointers. It does **not** mean the bytes are outside a physical KDAT record.

This audit compares each exact parser-consumed interval against the complete KDAT offset-envelope table, including records that contain no KIDX pointer.

## Inputs and method

- `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv` (4,687 parser rows).
- `Saidas/pxg_kdat_record_dump/kdat_records.csv` (2,967 KDAT offset envelopes; columns `index, offset, end, size, sha256, strings`).
- `Saidas/pxg_kdat_object_segments.csv` (2,966 KIDX-derived segments; used only for the segment-status cross-tab).

For each parser row, the consumed interval is:
`[kdat_offset_start, kdat_offset_end)`.

Record membership is evaluated against the complete KDAT offset envelope:
`[offset, end)`.

The full record CSV is essential. Reconstructing record envelopes from the KIDX segment CSV omits records that have no KIDX pointer, and falsely classifies their parser bytes as having no KDAT offset envelope.

## Results

All 4,687 parser-consumed intervals are accounted for by the full physical record table:

| Physical record relationship | Calls |
|---|---:|
| Entire interval contained in exactly one physical record | 4,564 |
| Interval crosses a physical record boundary | 123 |
| No intersecting physical record | 0 |

Cross-tab against the previous KIDX-segment classification:

| Segment mapping status | Inside one record | Crosses record boundaries | Total |
|---|---:|---:|---:|
| `unique_full_containment` | 2,336 | 0 | 2,336 |
| `partial_overlap` | 90 | 103 | 193 |
| `outside_known_segments` | 2,138 | 20 | 2,158 |
| **Total** | **4,564** | **123** | **4,687** |

This corrects the earlier provisional record-envelope audit, which reconstructed envelopes only from KIDX segment rows and therefore omitted physical records without KIDX pointers. The earlier count of 1,229 no-record intervals was an artifact of that incomplete record table and must not be used.

## Important examples

The first nine parser calls (Item IDs 100–108), previously outside all known KIDX segments, are all contained in physical KDAT record index 2, whose byte range is `[235, 1131)`. They are not outside physical records.

Representative boundary-crossing intervals include:
- Item 109: `[1105, 1200)`, crossing record 2 `[235,1131)` and record 3 `[1131,1830)`.
- Item 132: `[1820,1849)`, crossing record 3 and record 4.
- Item 180: `[3471,3818)`, crossing record 6 and record 7.

The 123 cross-boundary calls are therefore real parser-consumption intervals that cross the record-dump boundaries. The available evidence does not yet explain whether the native parser intentionally consumes framing/prefix bytes from adjacent records, whether the record dump's segmentation corresponds to a different logical layer, or whether the parser's cursor interval includes bytes that should be interpreted outside a single object record.


## Further refinement: why 2,138 calls are outside KIDX-derived segments

Joining the complete record table to the KIDX segment manifest shows:

- 2,238 of 2,967 physical records contain at least one KIDX-derived segment.
- 729 physical records contain no KIDX-derived segment.
- The 2,138 `outside_known_segments` parser calls split exactly into:
  - **909 calls** inside 63 records that do contain KIDX segments. Every one of these 909 intervals lies entirely **before the first KIDX-derived segment** in its physical record. None are after the final segment or in a gap between segments.
  - **1,229 calls** inside 28 physical records that contain no KIDX-derived segment at all.

Important terminology limit: the 2,967-row dump is built from 2,967 unique KDAT offsets recovered through KIDX, and its `[offset,end)` ranges are envelopes between those offsets. These are not independently proven native ThingType record boundaries. The 909 prefix observations show that the KIDX-derived sprite-reference segments begin later than the native parser's consumed range in those envelopes, but do not by themselves prove the entire envelope is one ThingType. In records that do contain KIDX references, the parser can consume a prefix before the first KIDX pointer-derived segment. Records without any KIDX pointer can still contain many parser calls. This is consistent with KIDX pointers describing sprite-reference subregions rather than the complete ThingType serialization, but that semantic interpretation remains a hypothesis until the native parser's field reads and KIDX pointer semantics are traced together.

The first nine Item IDs 100–108 are in record 2 `[235,1131)`, one of the 28 records with no KIDX-derived segment. IDs 133–136 are in record 4 before its first KIDX segment, which begins at offset 1993; IDs 168–178 are in record 6 before its first KIDX segment, which begins at offset 3454.

The 123 boundary-crossing calls have consumed-length distribution: minimum 17 bytes, median 73 bytes, maximum 819 bytes. They need separate investigation; do not automatically classify them as malformed records.

## Interpretation and limits

1. Keep the existing 2,336 strict KDAT-segment → Item ThingType mappings unchanged. They remain the only rows promoted by the strict KIDX-segment rule.
2. The other 2,138 no-segment calls are physically located inside known records, but record membership alone does not identify a KIDX object or prove semantic ownership.
3. Do not promote the 90 partial-but-in-record calls to object mappings without resolving why parser consumption crosses KIDX-derived segment boundaries.
4. Do not split or merge KDAT records based only on the 123 cross-boundary parser intervals. First validate what the KIDX-derived offset envelopes represent and compare them with native parser consumption semantics.
5. This audit covers only the attempt-2 capture: Item IDs 100–4,786. It does not establish complete Item coverage or any Creature/Effect/Missile mappings.

## Next technical step

Investigate the 123 cross-record intervals and 193 KIDX-segment partial overlaps, prioritizing examples where the parser consumes across a boundary by only a few bytes versus large spans. Compare the native parser caller's intended record boundaries with the record-dump format. For the 2,138 in-record/no-segment calls, identify whether the corresponding record has no KIDX pointer or whether a pointer exists but its inferred segment begins/ends elsewhere. No new client capture is required for this offline analysis.

## Reproduction

Join the parser crosswalk's `kdat_offset_start/end` against every `offset/end` row in `Saidas/pxg_kdat_record_dump/kdat_records.csv` (KIDX-derived offset envelopes, not independently proven native record framing). Separately cross-tab against `kdat_segment_mapping_status`. Use half-open interval logic: `record.offset <= parser.start && parser.end <= record.end` for full containment, and `record.offset < parser.end && record.end > parser.start` for intersection.
