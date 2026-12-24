# Partial native Item to Redemption SPR sprite crosswalk

Date: 2026-12-24

## Result

A direct exact-sequence join was performed between:

1. The partial native ThingType/KDAT crosswalk from workflow #235 (artifact `pxg-partial-thingtype-kdat-crosswalk`, artifact ID `17791557335`, SHA-256 `3c2ddc9b8c2adba5170f64b4b9b7c6c9ae2f0656dcc705417bc9fd06b93b4c23`).
2. The native A/B-composed frame SPR map from workflow #51636560352 (artifact `pxg-redemption-1098-native-frame-sprites`, artifact ID `17788592065`, SHA-256 `902d8f95f92c69cc40061939e0b520e928f6882b15cef3bc3e69fba2bf0ee44f`).

The join uses the same canonical signature as `pxg_crosswalk_native_thingtypes_to_kdat_groups.py`: ordered ASCII tuples `kidx,a,b` separated by semicolons. Each candidate match is re-hashed and its reference count/order is checked before output sprite IDs are accepted.

- Native exact single-group matches considered: **491**
- ThingTypes with a unique physical frame-group match: **258**
- Unique physical groups: **256**
- Two physical groups are each reused by two native ThingTypes with identical exact reference sequences:
  - group 1004: Item IDs 4721 and 4733
  - group 994: Item IDs 4722 and 4734
- Exact native matches not present in the current physical frame export: **233**
- Ambiguous physical matches: **0**
- Rejected matches: **0**
- Verified frame-reference rows: **2,365**
- Unique output sprite IDs used: **1,501** (IDs 1–31,398)
- References whose RGBA canvas is deduplicated against an earlier canvas: **872**
- Phase counts: 250 ThingTypes with one phase; 8 with two phases.
- All 2,365 references use high KIDX values (>=2967).

## What this establishes

For 258 native Item ThingTypes, we now have a direct mapping from native frame-vector index to the 1-based sprite ID in the already-built partial Redemption 10.98 SPR. This connects the native ThingType ID inventory to the actual reconstructed SPR sprite bank, rather than stopping at native PXG parent sprite IDs.

The frame order is preserved exactly as the native KIDX/A/B vector order. A/B remain the signed destination offsets already established by the native blitter analysis. Repeated output sprite IDs are expected because the SPR builder deduplicates exact 32x32 RGBA canvases.

## Limits

- The 233 missing exact matches are absent from the current physical frame export; this does not prove they are absent from KDAT.
- The 258 ThingTypes are only the subset with a unique physical group bridge in the current artifacts.
- This crosswalk does not yet provide complete DAT attributes, all PXG extension semantics, or the remaining ThingType categories.
- The source SPR is the validated 33,347-sprite diagnostic native-frame bank, not a complete final SPR.
- Partial-alpha channel rounding and exact channel order still need native pixel-buffer verification.
- No final `.dat` or load-tested `.spr/.dat` pair is claimed.

## Reproduction

Run the new script with the two source CSVs extracted from the named workflow artifacts:

```powershell
py pxg_build_native_item_sprite_crosswalk.py --self-test
py pxg_build_native_item_sprite_crosswalk.py `
  --native-crosswalk <path-to-pxg_native_thingtype_kdat_group_crosswalk_partial_20261224.csv> `
  --native-frame-map <path-to-native_frame_reference_to_sprite.csv> `
  --output-csv Saidas/pxg_native_item_to_redemption_sprite_crosswalk_20261224.csv `
  --summary-json Saidas/pxg_native_item_to_redemption_sprite_crosswalk_summary_20261224.json
```

The generated CSV is the partial DAT sprite-reference crosswalk. It is deliberately not promoted to a complete DAT manifest.
