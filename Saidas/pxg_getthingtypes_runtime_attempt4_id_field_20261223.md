# getThingTypes attempt 4 — ThingType object ID field recovered

Date: 2026-12-23  
Repository: SmiteBoost/pokesprdat  
Raw capture: `Saidas/pxg_getthingtypes_runtime_capture_attempt4.jsonl`

## Result

**Strong runtime confirmation that the category vector index is stored as the ThingType ID.** The attempt-4 capture contains 86 bounded object samples: Item 22, Creature 22, Effect 22, Missile 20? Correction: exact counts are Item 22, Creature 22, Effect 22, Missile 21 from the JSONL; all samples have 256 readable bytes and no read errors.

For ordinary (non-shared-placeholder) objects, the first 0x28 bytes consistently expose:
- offset `0x1C`: 32-bit category enum
- offset `0x20`: 32-bit numeric ThingType ID

Little-endian values at these offsets match the expected category and sampled vector index.

| Category | Ordinary object samples | Category field mismatches | ID/index mismatches |
|---|---:|---:|---:|
| Item | 13 | 0 | 0 |
| Creature | 21 | 0 | 0 |
| Effect | 21 | 0 | 0 |
| Missile | 20 | 0 | 0 |
| **Total** | **75** | **0** | **0** |

The remaining 11 samples reference the shared placeholder pointer at Item indices 0..99 and index 0 of the other categories. Its memory does not follow the ordinary ThingType field pattern at these offsets, so it must be treated as a special sentinel and excluded from the ID-field comparison.

## Important exact interpretation

The ordinary sampled objects confirm:
`ThingType.category = U32(object + 0x1C)`  
`ThingType.id = U32(object + 0x20)`

For every ordinary sampled object:
`category_field == vector category enum` and `id_field == vector index`.

This validates the category-local index-to-ID relationship at all 75 sampled ordinary objects, including widely distributed positions and the first real Item at index 100. It is not yet an exhaustive memory validation of all 89,157 slots, but it removes the prior ambiguity for the sampled objects and gives a direct field-level basis for building the mapping.

## Capture integrity

- Native getter signature matched at RVA `0x285070`.
- Runtime `getThingTypes(Creature)` return pointer matched `manager + 0x78`.
- All four vector arrays captured: Item 70,401; Creature 11,421; Effect 6,544; Missile 791.
- Every sampled object read returned 256 bytes; zero sample read failures.
- Raw capture contains ready, inventory, and getter-return events.

## Next steps

1. Add a deterministic analyzer mode that extracts U32 category and ID from each sampled object memory block and asserts equality with category/index, while excluding the shared sentinel pointer.
2. Use the confirmed object layout and direct vector indexing to build a full ID inventory. Preserve the placeholder separately; do not serialize the shared sentinel as a normal ThingType.
3. Cross-check category-local IDs against the existing KDAT/KIDX/OldClientId crosswalk and native ThingType serialization before generating a final Redemption DAT.
4. Do not claim that the final DAT or SPR is complete; this capture establishes runtime object identity fields, not the remaining attributes, frame groups, sprite mapping, or final file compatibility.

## Evidence

- [Raw attempt-4 capture](../Saidas/pxg_getthingtypes_runtime_capture_attempt4.jsonl)
- [Capture probe](../pxg_capture_thingtypes_getter.py)
- [Attempt-3 pointer inventory report](../Saidas/pxg_getthingtypes_runtime_attempt3_findings_20261223.md)
