# Partial static Redemption 10.98 DAT/SPR pair validation

Date: 2026-12-24

## Build and independent validation

GitHub Actions run 51659418957 completed successfully. The build produced a partial static Item DAT and validated it against the native-frame SPR bank from the same run.

| Artifact | Result |
|---|---:|
| DAT signature | 1098 |
| DAT size | 90,671 bytes |
| DAT SHA-256 | 10e896f2d19e596934a8446e12d67686bee27266cc5d5671a4d2e1599e369e3a |
| SPR signature | 0x57BBD603 |
| SPR sprite IDs | 33,347 |
| SPR size | 74,686,526 bytes |
| SPR SHA-256 | 810e26e5137000b650d8adf231cb295ca0b381a448068844e0e688ef8ed34eea |
| DAT parser bytes consumed | 90,671 |
| DAT trailing bytes | 0 |
| Independent DAT/SPR pair validation | PASS, zero errors |

The independent validator checked every mapped Item's phase-zero sprite sequence and frame metadata against the exact native ThingType/KDAT crosswalk, checked SPR ID bounds and blank-offset state, and verified the placeholder layout.

## Coverage

- Item IDs emitted: 100..7010 (6,911 records).
- Unique mapped Item ThingTypes: 1,323.
- Empty placeholder Item records: 5,588.
- Full crosswalk references: 3,657.
- Static phase-zero references written: 1,928.
- Unique output sprite IDs used by mapped records: 1,534.
- Blank mapped references: 20, all sharing blank output sprite ID 1854.
- 210 mapped multi-phase items were deliberately reduced to phase zero and written as static phase-one records.
- Creature, Effect and Missile records: not included.

## Crosswalk expansion and field-order result

The latest crosswalk tests 120 field permutations and reports a unique best mapping. It finds 1,323 unique metadata-compatible physical group matches, 371 ambiguous matches, two single-vector metadata mismatches and 5,215 native ThingTypes without an exact vector match. It adds 1,065 verified mappings beyond the earlier legacy physical subset (258 overlapping legacy matches).

Native-to-DAT field mapping used by the builder:

- DAT layers = native animation_phases.
- DAT pattern X = native layers.
- DAT pattern Y = native pattern_x.
- DAT pattern Z = native pattern_y.
- DAT phases = native pattern_z.

Every emitted reference is rechecked against the ordered KIDX/A/B native vector, physical KDAT reference and native-frame SPR map. The crosswalk reports zero native-reference, physical-tuple, SPR-map, coordinate or output-ID-range mismatches.

## Attribute policy and limits

The builder emits only recognized 10.98 standard attributes from each group's parsed metadata-gap prefix. It writes raw serialized IDs, with raw 16 mapped to serialized ID 253 (NoMoveAnimation); the separate thing_attr_id field is an internal enum and is not serialized.

- Recognized attributes emitted: 3,489.
- Group parse outcomes: 405 complete attribute-only gaps, 858 recognized prefixes followed by an unknown PXG tag/attribute, 56 FF FF extension/nested-group stops, and 4 odd trailing-byte stops.
- Opaque PXG tails are omitted; standard attributes beyond the recognized prefix are not emitted.
- This pair validator checks structural parsing, sprite sequence/metadata consistency and SPR bounds. It does not prove visual fidelity, semantic correctness of every attribute prefix, complete client-ID coverage or in-client loadability.

## Artifacts

- Workflow run: 51659418957.
- Static DAT artifact: pxg-partial-thingtype-static-dat, ID 17797278401.
- Native-frame SPR artifact: pxg-redemption-1098-native-frame-sprites, ID 17797083497.
- ThingType/KDAT/SPR crosswalk artifact: pxg-partial-thingtype-native-frame-spr-crosswalk, ID 17796454854.

This is the first independently validated partial static Item DAT/SPR pair in the current workflow. It is not a complete PXG asset pair: 5,588 Item IDs are placeholders, animations are omitted, and Creature/Effect/Missile categories are absent.


## Addendum: full native ID-space vs emitted Item range (2026-12-24)

A later expanded crosswalk run now contains 6,557 reference rows for 3,293 unique Item ThingTypes over IDs 115..13,401. The DAT documented above emits only IDs 100..7,010. Within that emitted range, the crosswalk contains exactly 3,657 reference rows for 1,323 ThingTypes; 1,970 ThingTypes (2,900 reference rows) are above the emitted maximum and are not part of this DAT.

Thus the original coverage numbers (1,323 mapped Items, 5,588 placeholders) remain the correct emitted-DAT counts. The earlier phrase "1,323 unique metadata-compatible physical group matches" refers to the emitted range, not the entire native Item namespace. The expanded crosswalk adds a wider native ID inventory but does not silently extend the DAT's declared Item range.


## Important identity caveat

The native ThingType/KDAT frame-vector match does not prove that the native ThingType ID is the final server Item ID for the matched KDAT object. The current DAT writes the native ThingType ID as its Item record ID, so this remains an experimental identity assumption. A separate candidate KDAT object-index/OldClientId to clientid.klua new/server ID mapping is not proven for general objects; 818 numeric comparisons against candidate native Item IDs yielded zero equal values, but the underlying object-to-ThingType identity is also unproven. Structural pair validation does not close this ID namespace gap. Do not treat the DAT as production-safe until runtime registration or lookup evidence proves the KDAT object -> ThingType(category,id) -> server Item ID relationship.
