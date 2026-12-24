# Expanded partial ThingType-to-native-frame SPR crosswalk (2026-12-24)

## Result

The expanded crosswalk indexes all 21,194 groups in the corrected physical KDAT export, rather than only the older 7,606-row group manifest. It maps 1,323 Item ThingTypes to one exact physical KDAT group and then to the validated native-frame SPR bank.

Every emitted reference is checked across four representations:

1. The native ThingType frame-reference vector.
2. The corrected physical KDAT reference list.
3. The native-frame SPR reference map, including native parent sprite ID.
4. The derived phase/layer/pattern coordinates in the native-frame SPR map.

All 3,657 references passed with zero native-reference CSV mismatches, zero physical tuple mismatches, zero SPR-map mismatches, zero coordinate mismatches, and zero output-ID range errors.

| Metric | Result |
|---|---:|
| Native Item ThingType candidates | 6,911 |
| Physical KDAT groups indexed | 21,194 |
| Physical KDAT reference rows | 55,258 |
| Native-frame SPR sprite IDs | 33,347 |
| ThingTypes with one exact physical group | 1,323 |
| Ambiguous ThingTypes | 371 |
| Exact-vector metadata mismatches | 2 |
| No exact physical vector match | 5,215 |
| Verified reference rows | 3,657 |
| Unique physical groups | 1,279 |
| Unique native parent sprite IDs | 2,333 |
| Unique output SPR IDs | 2,563 |
| Nonblank output SPR IDs | 2,562 |
| Blank output SPR IDs | 1 |

The only blank output ID in this expanded subset is 1854. It is preserved and marked blank, not treated as a parser error.

## Corrected native field order

A 120-permutation audit found one unique best mapping between the raw candidate fields and physical KDAT fields. The best mapping yields 1,323 unique ThingType/group matches; the second-best permutation yields 1,315.

| Raw native snapshot field | Physical KDAT / DAT field |
|---|---|
| layers | pattern_x |
| pattern_x | pattern_y |
| pattern_y | pattern_z |
| pattern_z | animation_phases (phases) |
| animation_phases | layers |

For DAT construction, the aliases are therefore:

- dat_layers = native animation_phases
- dat_pattern_x = native layers
- dat_pattern_y = native pattern_x
- dat_pattern_z = native pattern_y
- dat_phases = native pattern_z

The candidate builder's decode_reference_index now uses this mapping. All 3,657 coordinate tuples match the independent native-frame SPR map. This fixes the previous phase/layer/pattern index interpretation without changing the captured ordered KIDX/A/B vectors.

## Coverage and unresolved candidates

The previous 258 physically joinable ThingType matches are all preserved with the same object, KDAT record, and marker key. The legacy manifest had 491 exact ThingType/group matches; 233 of those have no corresponding row in the corrected physical export. The expanded physical pass adds 1,065 verified ThingTypes beyond the previous 258.

- 371 ThingTypes have multiple physical groups with the same exact ordered vector and matching metadata. Candidate group IDs and physical offsets are preserved in ambiguous_thingtype_physical_group_candidates.csv.
- ThingTypes 1491 and 1495 both have an exact vector candidate at physical group 20740, but the five metadata fields do not match the unique mapping. They remain unresolved in thingtype_physical_group_metadata_mismatches.csv.
- 5,215 candidate ThingTypes have no exact physical KIDX/A/B vector match in the current export.

There are 41 shared physical groups, representing 44 additional ThingType assignments. These are intentional shared mappings; output sprite IDs are reused.

## Animation diagnostics

The expanded subset contains 87 unique physical groups with an exact six-byte A4 tail record (93 ThingType assignments). The captured fields are retained as diagnostics only:

- Mode U8 counts across those assignments: 0 = 67, 1 = 26.
- Boolean byte: true for all 93 assignments.
- The ThingType U32 at +0x59 is zero for 1,321 mapped ThingTypes and the 0x00FFFFFF sentinel for two; no valid nonzero offset was observed.
- A4 delays and phase counts are included in the generated summary and row-level crosswalk.

The native A4 consumer analysis supports an animation-related role, but async/timebase equivalence and the complete Redemption Animator conversion remain unresolved. The crosswalk does not serialize Animator metadata.

## Static partial Item DAT

The builder pxg_build_partial_thingtype_dat.py consumes the verified crosswalk and the KDAT standard-attribute prefix audit. The generated DAT passed the pinned Redemption 10.98 writer and round-trip validator.

| Metric | Result |
|---|---:|
| Mapped Item ThingTypes | 1,323 |
| Placeholder Item IDs | 5,588 |
| Item records (IDs 100–7010) | 6,911 |
| Phase-zero sprite references | 1,928 |
| Unique phase-zero output sprite IDs | 1,534 |
| Blank phase-zero references | 20 |
| Multi-phase ThingTypes emitted as static | 210 |
| Recognized attributes across unique KDAT groups | 3,385 |
| Attribute assignments across ThingTypes | 3,489 |
| things.dat size | 90,671 bytes |
| things.dat SHA-256 | 10e896f2d19e596934a8446e12d67686bee27266cc5d5671a4d2e1599e369e3a |

Writer validation:
- Status: PASS.
- Signature: 1098.
- Item records: 6,911; max Item ID: 7010.
- Total sprite references parsed: 7,516 (includes placeholder references).
- Parsed bytes: 90,671; trailing bytes: 0.

The DAT uses phase zero only. For any original multi-phase group, the emitted frame group has phases=1 and references only rows whose phase_index is zero. This deliberately avoids guessing the Animator contract.

Attribute serialization uses raw_serialized_id as the 10.98 serialized byte, except raw ID 16 which maps to serialized ID 253 (NoMoveAnimation). The audit's thing_attr_id is an internal enum ID and is not the serialized byte. The emitted attributes are limited to recognized standard attributes from the parsed prefix; opaque PXG extension tails are omitted.

## Published artifacts

The full build workflow run 51658309014 completed successfully. All three artifacts below are from that run:

- Native-frame SPR: pxg-redemption-1098-native-frame-sprites, artifact ID 17796768431. Signature 0x57BBD603, 33,347 sprite IDs, 33,346 nonblank, one blank record. SHA-256: 810e26e5137000b650d8adf231cb295ca0b381a448068844e0e688ef8ed34eea.
- ThingType/KDAT/SPR crosswalk: pxg-partial-thingtype-native-frame-spr-crosswalk, artifact ID 17796973165.
- Static partial Item DAT: pxg-partial-thingtype-static-dat, artifact ID 17798341076. Contains things.dat, the JSON input, item audit, and summary.

The DAT must be paired with things.spr from the native-frame SPR artifact of the same workflow run. An independent local pair validator parsed the DAT, compared all mapped phase-zero sprite sequences to the crosswalk, checked every sprite ID against the SPR offset table, and passed with zero errors. Its repeatable CI step is now part of the build workflow (run 51659418957 queued). The pair manifest is Saidas/pxg_partial_asset_pair_manifest_20261224.json.

## Reproduction

    python pxg_crosswalk_partial_thingtypes_to_native_frame_spr.py --self-test
    python pxg_crosswalk_partial_thingtypes_to_native_frame_spr.py
    python pxg_build_partial_thingtype_dat.py --self-test
    python pxg_build_partial_thingtype_dat.py

## Limits

This is not a complete PXG DAT or final client-ready asset pair:

- Only 1,323 Item ThingTypes have unique exact mappings.
- 5,588 Item IDs are placeholders in the partial DAT.
- 371 ambiguous and two metadata-mismatch ThingTypes are not guessed.
- The DAT is static phase zero; animation is omitted.
- Opaque PXG extension attributes are not serialized.
- Creature, Effect, and Missile categories are not included.
- The pair still requires runtime validation in Redemption 10.98.
