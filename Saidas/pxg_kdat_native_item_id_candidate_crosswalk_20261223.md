# KDAT to native Item ID candidate crosswalk

Date: 2026-12-23  
Builder: `pxg_build_kdat_native_item_id_candidate_crosswalk.py`

## Result

A deterministic range-consistency check joined the existing KDAT object-index/OldClientId candidate crosswalk to the verified `clientid.klua` old-to-new map, then compared all 51,242 mapped new/server IDs, and the KDAT subset, with the live native Item vector bounds from getThingTypes attempt 4.

- KDAT object segments: 2,966.
- Existing KDAT object-index == OldClientId candidate joins: 2,834.
- Verified old-to-new client ID pairs: 51,242, one-to-one.
- Native Item vector slots: 70,401.
- Ordinary native Item vector ID range: 100–70,400.
- Mapped KDAT new/server IDs outside that ordinary Item range: **0 / 2,834**.
- Across the full clientid map, new/server IDs outside that range: **0 / 51,242**.
- Duplicate new/server IDs in the clientid map: 0.

This is a useful consistency result: every mapped KDAT candidate resolves to a numeric ID that is valid within the ordinary native Item vector index range.

## Why this is not yet a proven category/identity mapping

The test does not dereference a KDAT object's native ThingType pointer, nor does it show that a particular KDAT record is installed at the corresponding Item vector index. The existing `kidx_object_index == OldClientId` relation is still a candidate for all objects; independent sound-resource evidence supports only a subset. The fact that all mapped new IDs fit inside the Item vector's broad numeric range is necessary for an Item mapping, but is not sufficient proof by itself.

Therefore the output uses `native_category_candidate=Item` only as a candidate label and explicitly sets:
- `category_assignment_proven=0`
- `object_to_thingtype_identity_proven=0`

Do not feed this CSV directly into the production DAT writer.


Generated crosswalk CSV and summary have now also been committed for immediate use by parallel work: `Saidas/pxg_kdat_native_item_id_candidate_crosswalk_20261223.csv` and `Saidas/pxg_kdat_native_item_id_candidate_crosswalk_summary_20261223.json`. The CSV contains all 2,966 KDAT rows and retains the explicit unproven flags.

## Reproduction

```powershell
py pxg_build_kdat_native_item_id_candidate_crosswalk.py
```

Outputs:
- `Saidas/pxg_kdat_native_item_id_candidate_crosswalk_20261223.csv`
- `Saidas/pxg_kdat_native_item_id_candidate_crosswalk_summary_20261223.json`

The script fails closed if any mapped new/server ID falls outside the ordinary native Item range or if the baseline counts change unexpectedly.

## Next decisive test

Capture native ThingType loading/registration at the point where a parsed KDAT object is assigned to a category vector entry, or capture the relevant native lookup call with both category and numeric ID. The decisive evidence must connect a specific KDAT object index/OldClientId to the actual native `ThingType(category, id)` object. Numeric range overlap alone cannot close that identity gap.

