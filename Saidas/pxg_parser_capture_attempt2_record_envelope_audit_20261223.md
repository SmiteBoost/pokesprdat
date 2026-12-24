# Parser-consumed KDAT ranges versus physical record boundaries

Date: 2026-12-23
Repository: `SmiteBoost/pokesprdat`

## Purpose

The attempt-2 crosswalk classified 2,158 parser-consumed ranges as `outside_known_segments`. That label means the range did not fit inside or overlap a segment inferred from KIDX object pointers. It does **not** mean the bytes are outside every physical KDAT record.

This audit compares each exact parser-consumed interval against physical KDAT record envelopes reconstructed from the existing segment manifest.

## Inputs and method

- `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv` (4,687 parser rows).
- `Saidas/pxg_kdat_object_segments.csv` (2,966 KIDX-derived segments).

For each segment row, the physical record envelope is:
`[kdat_record_offset, kdat_record_offset + record_size)`.

For each parser row, the consumed interval is:
`[kdat_offset_start, kdat_offset_end)`.

Record envelopes are deduplicated by `kdat_record_index`. The audit assigns:
- `inside_record`: the complete parser interval is contained in exactly one known physical record envelope;
- `cross_record`: the interval intersects known record envelopes but is not fully contained in one;
- `no_record`: no indexed record envelope intersects the interval.

These are envelope-membership labels, not claims about KDAT grammar or semantic object ownership.

## Results

| Segment mapping status | Inside one record | Crosses record envelopes | No record envelope | Total |
|---|---:|---:|---:|---:|
| `unique_full_containment` | 2,336 | 0 | 0 | 2,336 |
| `partial_overlap` | 90 | 103 | 0 | 193 |
| `outside_known_segments` | 909 | 20 | 1,229 | 2,158 |
| **Total** | **3,335** | **123** | **1,229** | **4,687** |

Important refinement: 909 of the 2,158 ranges previously called `outside_known_segments` are nevertheless fully inside a known physical KDAT record. Another 20 intersect known record envelopes across a boundary. Therefore, absence of a KIDX-derived segment is not equivalent to absence of a KDAT physical record.

The 193 partial segment overlaps are also informative: 90 are inside one physical record envelope, while 103 cross record envelopes. This suggests that the KIDX pointer-derived segment boundaries do not always coincide with native parser-consumption boundaries. It does not yet prove whether this is due to wrapper prefixes/suffixes, multiple serialized Things sharing a record, record framing, or an error in the current segment model.

## Interpretation and limits

1. Keep the existing 2,336 strict KDAT-segment → Item ThingType mappings unchanged. They remain the only rows promoted by the current strict segment rule.
2. Do not promote the 909 in-record / no-segment rows to object mappings. Physical record membership alone does not identify the KIDX object or prove semantic ownership.
3. Do not split or merge KDAT records based only on the 123 cross-record parser intervals. First verify the record-dump parser's coordinate system and record-envelope construction.
4. The 1,229 `no_record` rows are not necessarily invalid bytes. They may lie in unindexed record types, preamble/container areas, or gaps omitted by the current record-dump input. The present inputs cannot distinguish these possibilities.
5. This audit covers only the attempt-2 capture: Item IDs 100–4,786. It does not establish complete Item coverage or any Creature/Effect/Missile mappings.

## Next technical step

Recover the complete physical record interval table directly from the KDAT record dump (not from the segment CSV), including records that contain no KIDX pointer. Then classify every parser-consumed range against that independent table and inspect representative boundary-crossing cases. In parallel, inspect why the first nine parser calls (IDs 100–108) begin before the first known segment/record envelope in the current index.

## Reproduction

The counts above were computed by joining the two committed CSVs using the interval definitions in this report. No new client capture is required.
