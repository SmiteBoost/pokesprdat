# Parser-to-KDAT record boundary audit — 2026-12-25

## Scope

Compared all 4,687 parser intervals in `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv` against all 2,967 physical KDAT records in `Saidas/pxg_kdat_record_dump/kdat_records.csv`, using half-open byte intervals [start,end). Separately compared the same parser intervals with the 2,966 rows in `Saidas/pxg_kdat_object_segments.csv`.

## Results

### Physical KDAT records

- 2,967 record intervals are contiguous and non-overlapping when sorted by physical offset.
- Their combined covered range is [235, 5,702,099), matching the end of the 5,702,099-byte decrypted KDAT.
- The first 235 bytes [0,235) are outside this physical record sequence.
- All 4,687 parser intervals overlap the physical record sequence; none are outside its coverage.
- 4,564 parser intervals are fully contained in exactly one physical record.
- 123 parser intervals cross exactly one physical record boundary. All 123 are Item category intervals.
- No parser interval crosses more than one record boundary.

Item 109 is a concrete example: parser interval [1105,1200) crosses record boundary 1131. Its 95-byte ThingType payload includes a nine-entry KIDX vector; KIDX 73 itself is split by the record boundary.

### Existing object-segment map

The 2,966 segment rows classify the 4,687 parser intervals as:

| Mapping status | Count |
|---|---:|
| `unique_full_containment` | 2,336 |
| `partial_overlap` | 193 |
| `outside_known_segments` | 2,158 |
| Total | 4,687 |

These counts reproduce the existing crosswalk's status distribution. A parser interval can be valid and fully covered by physical KDAT records while still being partial or outside the current object-segment map. Therefore `outside_known_segments` must not be interpreted as absent from the KDAT file, and `partial_overlap` must not automatically be interpreted as malformed.

## Interpretation

The physical record dump and the logical parser stream describe different boundaries. Physical records tile the KDAT byte range from offset 235 to EOF, but 123 parser intervals cross from one physical record into the next. In at least Item 109, a fixed-width 8-byte KIDX entry itself crosses that boundary. The current object-segment manifest introduces another independent boundary layer, which can also split an 8-byte reference.

A robust join must therefore be byte-range based and support a parser interval composed of fragments from adjacent physical records and/or object segments. It must preserve parser invocation identity, category/ThingType ID, cursor range, and reference-entry offsets. It must not force a one-parser-entry-to-one-record or one-parser-entry-to-one-segment relationship.

## Reproduction

The audit is reproducible from the three source CSVs listed above by:
1. parsing all parser [start,end) intervals;
2. sorting physical record [offset,end) intervals by offset;
3. checking record coverage, containment and crossed record boundaries;
4. repeating overlap checks against absolute object-segment intervals `record_offset + local_start/end`.

## Limits and next steps

- The 123 crossing intervals are all Item category; this result does not prove the same behavior for Creature, Effect or Missile parser inputs.
- This audit does not assign KDAT record ownership to KIDX objects or establish server Item IDs.
- It does not resolve KIDX 2's runtime image lookup.
- Next, build a fragment-aware interval export and specifically track each 8-byte reference across both record and segment boundaries. Preserve all original source manifests and production SPR/DAT files unchanged.
