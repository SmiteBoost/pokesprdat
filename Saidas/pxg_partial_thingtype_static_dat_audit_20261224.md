# Static partial Item DAT audit (2026-12-24)

## Scope

The partial static Item DAT was generated from the expanded native ThingType → physical KDAT → native-frame SPR crosswalk. It contains only uniquely mapped Item ThingTypes and placeholders for the remaining IDs in the captured Item range.

The binary passed the pinned Redemption 10.98 writer and round-trip validator, and the full build workflow run 51658309014 completed successfully. A separate local DAT/SPR pair parser also passed: 1,928 mapped phase-zero references match the crosswalk, all IDs are in the 33,347-entry SPR bank, 20 blank references point to the single blank SPR record, and no trailing bytes remain. The pair validator is now integrated into CI.

| Metric | Result |
|---|---:|
| Item ID range | 100–7010 |
| Contiguous Item records | 6,911 |
| Mapped Item ThingTypes | 1,323 |
| Unmapped placeholders | 5,588 |
| Full crosswalk references | 3,657 |
| Phase-zero references emitted | 1,928 |
| Unique phase-zero output sprite IDs | 1,534 |
| Blank phase-zero references | 20 |
| Multi-phase ThingTypes reduced to static | 210 |
| Recognized attribute records across unique KDAT groups | 3,385 |
| Attribute assignments across ThingTypes | 3,489 |
| things.dat size | 90,671 bytes |
| things.dat SHA-256 | 10e896f2d19e596934a8446e12d67686bee27266cc5d5671a4d2e1599e369e3a |

## Writer validation

- Status: PASS.
- Signature: 1098.
- Item records: 6,911; max Item ID: 7010.
- Total sprite references parsed: 7,516, including placeholders.
- Parsed bytes: 90,671.
- Trailing bytes: 0.

## Frame-group policy

The source crosswalk preserves the original phase count and all sprite references. The partial DAT intentionally emits only phase zero:

- Select reference rows with phase_index = 0.
- Preserve width, height, layers, pattern_x, pattern_y, and pattern_z.
- Set phases = 1.
- Omit Animator entirely.

This produces a structurally consistent static frame group without guessing the native A4-to-Redemption Animator conversion. The native A4 consumer analysis still leaves async/timebase and exact start-phase semantics unresolved.

## Attribute policy

The builder reads whole_gap_attributes_json from the KDAT attribute suffix audit and emits only recognized standard 10.98 attributes from the parsed prefix. Opaque PXG extension tails are omitted.

The serialized DAT byte is taken from raw_serialized_id, not thing_attr_id. The latter is an internal enum ID. Raw ID 16 is remapped to serialized ID 253 (NoMoveAnimation); other raw serialized IDs are preserved. This matches the pinned writer's payload-width contract for all 3,489 emitted ThingType attribute assignments.

Unique-group parser status:
- 395 groups have a fully parsed standard-attribute-only gap.
- 826 stop at an unknown PXG tag or unrecognized attribute.
- 54 stop at an FF FF extension/nested-group marker.
- 4 have an odd trailing byte.
- 70 groups have no recognized standard attributes.

## Placeholders and limitations

Unmapped Item IDs receive an empty 1x1 frame group referencing sprite ID 0 to preserve the contiguous ID range. These placeholders render blank.

The generated DAT is partial and static:
- It does not include Creature, Effect, or Missile categories.
- It omits animation phases after phase zero.
- It omits opaque PXG extension records and any standard attributes beyond the recognized prefix.
- It still requires runtime validation in Redemption 10.98.

## Published artifacts

All artifacts are from workflow run 51658309014:

- Native-frame SPR artifact: pxg-redemption-1098-native-frame-sprites, ID 17796768431.
- Crosswalk artifact: pxg-partial-thingtype-native-frame-spr-crosswalk, ID 17796973165.
- DAT artifact: pxg-partial-thingtype-static-dat, ID 17798341076.

Download both things.dat and things.spr from their respective artifacts in the same workflow run. The pair manifest is Saidas/pxg_partial_asset_pair_manifest_20261224.json.
