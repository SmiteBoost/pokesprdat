# Partial ThingType-to-physical-sprite crosswalk audit (2026-12-24)

## Result

The successful partial getter-snapshot pipeline produced 6,911 complete native ThingType frame vectors and an exact KIDX/A/B comparison against 7,606 KDAT frame-group rows. The resulting match classes were:

| Match class | ThingTypes |
|---|---:|
| `EXACT_SINGLE_GROUP_MATCH` | 491 |
| `AMBIGUOUS_SINGLE_GROUP_MATCH` | 234 |
| `NO_EXACT_MATCH` | 6,186 |

A second, stricter join was performed from the 491 exact single-group matches into the corrected physical KDAT export. The join key is `(object_index, kdat_record_index, refs_absolute_start)`, where the physical export's `group_marker_absolute + 9` equals the manifest's `refs_absolute_start`. For each joined group, the complete ordered `(KIDX, A, B)` sequence was compared again against the native ThingType frame-reference vector.

- 258 ThingTypes joined to a physical group.
- All 258 passed exact ordered tuple validation; zero tuple mismatches.
- 233 additional exact manifest matches were not present in the corrected physical export and remain unresolved.
- The verified subset contains 2,365 reference rows and 1,397 distinct native sprite IDs.
- All currently verified rows are Item ThingTypes; the captured partial snapshot only covers Item IDs 100–7,010.

The reproducible output is `Saidas/pxg_partial_thingtype_physical_sprite_audit_20261224/partial_thingtype_native_sprite_crosswalk.csv`, with summary JSON alongside it. The generator is `pxg_audit_partial_crosswalk_to_physical_sprites.py`.

## Interpretation

This is the first direct, independently rechecked bridge from a subset of native ThingType IDs to physical KDAT groups and then to native sprite IDs. It is suitable as a verified input for subsequent pixel reconstruction experiments for these 258 Item ThingTypes.

It is **not** a complete `.spr` or `.dat` reconstruction:
- 6,186 native ThingTypes have no exact single-group signature in the current KDAT group manifest.
- 234 signatures match multiple KDAT groups and must remain ambiguous.
- 233 exact single-group matches could not be joined to the corrected physical export.
- The 1,397 native sprite IDs still require pixel/crop extraction and validation.
- DAT attributes, animation metadata, and the other three ThingType categories are not covered by this partial snapshot.

The 410 candidate Item-ID comparisons in the KDAT candidate crosswalk also produced zero equality matches. This reinforces that native ThingType IDs must not be copied directly from candidate KDAT/legacy ID fields.

## Reproduction

Run the candidate snapshot and KDAT group crosswalk steps first, then:

```powershell
py pxg_audit_partial_crosswalk_to_physical_sprites.py
```

The script requires:
- `Saidas/pxg_thingtype_frame_reference_partial_analysis_20261224/thingtype_frame_references.csv`
- `Saidas/pxg_native_thingtype_kdat_group_crosswalk_partial_20261224.csv`
- `Saidas/pxg_kdat_physical_groups_20261223.csv`
- `Saidas/pxg_kdat_physical_refs_20261223.csv`

Its self-test verifies a positive exact mapping and rejects a deliberately altered A/B tuple.
