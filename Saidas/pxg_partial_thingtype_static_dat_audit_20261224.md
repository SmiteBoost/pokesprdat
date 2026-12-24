# Static partial Item DAT audit (2026-12-24)

## Scope

A partial static Item DAT builder was added after the expanded native ThingType → physical KDAT → native-frame SPR crosswalk. It consumes only ThingTypes with a unique exact KDAT group match and a fully verified output SPR reference map.

Local input generation passed structural checks before binary writer validation:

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
- It is not a final client-ready DAT until the binary writer validation and Redemption runtime checks pass.

## CI

The builder and workflow are committed in c843e485323eba02e19bb3b01bdb34966395fe17. Build workflow run 51658309014 is executing the expanded crosswalk, DAT generation, and the pinned Redemption 10.98 writer round-trip validation. The output artifact is configured as pxg-partial-thingtype-static-dat.
