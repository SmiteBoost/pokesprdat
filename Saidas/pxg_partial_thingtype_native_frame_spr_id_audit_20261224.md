# Partial ThingType to native-frame SPR ID crosswalk (2026-12-24)

## Result

The 258 Item ThingTypes with strict native-to-KDAT physical-group matches were joined to the existing native A/B-composed frame SPR map. Every reference was revalidated across three sources:

1. The native ThingType frame-reference vector.
2. The corrected physical KDAT reference export.
3. `native_frame_reference_to_sprite.csv` from the validated native-frame SPR artifact.

The join checks the exact ordered `(KIDX, A, B)` tuple and the native parent sprite ID for every reference. All **2,365 of 2,365 references passed**, with zero physical-reference tuple mismatches and zero SPR-map mismatches.

| Metric | Result |
|---|---:|
| Native ThingTypes verified | 258 |
| Physical KDAT groups | 256 |
| Reference rows | 2,365 |
| Unique native parent sprite IDs | 1,397 |
| Unique output SPR IDs | 2,357 |
| Unique output SPR IDs with records | 2,338 |
| Unique output SPR IDs with zero offsets | 19 |
| Exact native/KDAT matches absent from physical export | 233 |

The source SPR is `things.spr` from artifact `pxg-redemption-1098-native-frame-sprites` (artifact ID `17788841733`, workflow run `51635556444`). Its SHA-256 is `903d856b24d6e868ff4be033db21eefaeff74e84465acdfccf01b1288ff97061`, signature `0x57BBD603`, and sprite count 55,258. Its independent validation passed with 54,851 nonblank records, 407 blank offsets and zero errors.

## Shared groups and blank output IDs

Two physical KDAT groups are referenced by two native ThingTypes each:
- Group 1004: ThingTypes 4721 and 4733.
- Group 994: ThingTypes 4722 and 4734.

These shared groups account for eight repeated crosswalk rows; the same output SPR IDs are correctly reused rather than duplicated.

Nineteen distinct output IDs used by this subset have zero offsets in the SPR file: `29662, 29663, 35927, 35928, 35929, 35935, 35936, 35938, 36739–36743, 37265–37270`. They are preserved and explicitly marked as blank in the crosswalk, not treated as parser failures. They need visual/runtime review before any final DAT uses them.

## Reproduction and CI

The generator is `pxg_crosswalk_partial_thingtypes_to_native_frame_spr.py`. It is designed to run in the same build job that creates `native_frame_reference_to_sprite.csv` and `things.spr`. It verifies:
- unique exact ThingType-to-KDAT group ownership;
- exact ordered KIDX/A/B equality against physical KDAT references;
- exact KIDX/A/B and native-parent-ID equality against the native-frame SPR map;
- output sprite ID bounds and blank/nonblank status from the actual SPR offset table.

The output artifact is `pxg-partial-thingtype-native-frame-spr-crosswalk`, containing the row-level CSV and summary JSON.

## Limits

This is a verified partial ThingType-to-SPR-ID bridge, not a complete reconstruction:
- only 258 Item ThingTypes are mapped;
- 233 other exact manifest matches are not present in the corrected physical export;
- 234 signatures remain ambiguous and 6,186 have no exact single-group match;
- Creature, Effect and Missile ordinary objects are not covered by the partial getter snapshot;
- complete DAT attributes, animation metadata and runtime validation in Redemption remain outstanding;
- source SPR report still lists partial-alpha float rounding and exact channel order as unverified pixel details.

Do not label the current `.spr/.dat` pair final or client-ready.
