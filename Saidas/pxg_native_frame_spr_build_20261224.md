# Native A/B-composed partial frame SPR build (2026-12-24)

## Result

A new diagnostic Redemption 10.98 SPR was built from the corrected high-KIDX KDAT reference export using the native ThingType blit geometry instead of the old provisional bottom-right parent tiling.

GitHub Actions run: [51635556444](https://github.com/SmiteBoost/pokesprdat/actions/runs/51635556444) — success.

Artifact:
- Name: `pxg-redemption-1098-native-frame-sprites`
- Artifact ID: `17788841733`
- Download: GitHub Actions run above, Artifacts section.
- Output SPR SHA-256: `903d856b24d6e868ff4be033db21eefaeff74e84465acdfccf01b1288ff97061`

## Build totals

| Metric | Result |
|---|---:|
| Accepted KDAT frame groups | 21,194 |
| Accepted KIDX/A/B references | 55,258 |
| Distinct native SPR parent records | 29,613 |
| Parent atlas tiles deliberately not emitted | 68,906 |
| Output SPR sprite slots | 55,258 |
| Nonblank RLE records | 54,851 |
| Blank offsets | 407 |
| References clipped to an empty rectangle | 0 |
| SPR file size | 123,672,771 bytes |
| SPR SHA-256 | `903d856b24d6e868ff4be033db21eefaeff74e84465acdfccf01b1288ff97061` |

All 21,194 accepted groups in this export are 1x1. The builder rejects other group dimensions rather than silently applying 32x32 geometry to a multi-tile group.

## Native composition implemented

For each accepted reference row, the builder:

1. Resolves KIDX to its full outer SPR parent record using the corrected parent/shard mapping. The interior KIDX payload delta is retained in the map but is not used as a crop coordinate.
2. Converts raw U16 A/B values to signed 16-bit pixel offsets.
3. Creates a zero-filled 32x32 RGBA destination canvas.
4. Uses native blitter geometry with source origin (0,0), A as horizontal X, B as vertical Y, and clipping against the 32x32 destination.
5. Copies nonzero-alpha source pixels into the transparent canvas. Fully transparent source pixels remain zero.
6. Writes one contiguous Redemption 10.98 SPR slot per KDAT reference and emits a crosswalk from group/reference index to output sprite ID.

The implementation reuses the independently tested SPR RLE writer and native geometry helper. It does not use the previous bottom-right padding assumption.

## Independent validation

The separate `pxg_validate_redemption_spr_artifact.py` validator returned:

- Status: `PASS`.
- Sprite count: 55,258.
- Nonzero offsets: 54,851.
- Blank offsets: 407.
- Valid RLE records: 54,851.
- RLE run pairs: 1,264,630.
- Decoded RGBA bytes: 224,669,696.
- Offsets strictly increasing: true.
- Last record ends exactly at EOF: true.
- Error count: 0.

The generated report and validator JSON are included in artifact `17788841733`, along with `native_frame_reference_to_sprite.csv`.

## Exact-canvas duplicate analysis

A post-build decode of all 55,258 slots and SHA-256 comparison of the 4,096-byte RGBA canvases found:

| Metric | Result |
|---|---:|
| Unique RGBA canvases, including blank | 33,347 |
| Unique nonblank canvases | 33,346 |
| Duplicate reference slots beyond first occurrence | 21,911 |
| Distinct hashes occurring more than once | 8,916 |
| Largest multiplicity | 407 (the all-transparent canvas) |

This means the current 55,258-slot build can be reduced to 33,347 unique sprite slots while retaining a complete 55,258-row reference-to-sprite crosswalk. Deduplication is not applied in this first build; it is the next safe optimization because identical decoded RGBA canvases can share a target SPR ID.

## What is still not final

- The map keys are KDAT `group_id` and `reference_index`; they are not yet mapped to every native ThingType category/ID.
- This export includes only groups whose references resolve through the high-KIDX SPR-parent namespace. Low-KIDX object expansion is deliberately excluded.
- Exact native float32 rounding for partial-alpha pixels has not been compared against a captured native pixel buffer.
- Exact channel order still needs a native pixel-buffer or visual runtime comparison.
- DAT attributes, complete animation metadata and the final ThingType-to-group assignment remain incomplete.
- The artifact has passed structural SPR validation, not a full Redemption runtime/visual test.

Do not rename this artifact as a final `things.spr`, and do not pair it with a production `things.dat` yet.

## Reproduction

The build workflow performs these steps from the checked-in repository inputs:

```powershell
py pxg_export_corrected_kdat_sprite_refs.py
py pxg_build_native_kdat_frame_sprites.py --self-test
py pxg_build_native_kdat_frame_sprites.py --signature 0x57BBD603
py pxg_validate_redemption_spr_artifact.py Saidas/redemption_1098_native_frames/things.spr --expected-count 55258 --json Saidas/redemption_1098_native_frames/independent_spr_validation.json
```

The CI workflow is `.github/workflows/pxg-build-partial-spr.yml`. The native frame artifact is uploaded separately as `pxg-redemption-1098-native-frame-sprites`.
