# Blank native-frame SPR references (2026-12-24)

## Finding

The native-frame SPR artifact contains exactly one blank output canvas: sprite ID `1854`. Its SHA-256 is the SHA-256 of 4096 zero RGBA bytes, and it accounts for 407 native frame-reference rows across 246 distinct native parent sprite IDs, 281 KIDX indices, and 181 KDAT groups.

The partial static DAT references this blank output sprite 20 times. All 20 references resolve to output sprite ID `1854`; they are not 20 separate missing SPR records.

## Geometry check

The blank reference rows are not explained by a zero-sized or fully clipped rectangle. The artifact's `empty_clipped_references` count is zero. In the 407 rows, blit widths range from 1 to 32 pixels and heights from 1 to 32 pixels; destination coordinates and dimensions produce positive rectangles within the 32x32 output canvas.

Examples include:
- KDAT group 2112, KIDX 9633, native parent 9632: source 30x32, destination (29,27), clipped rectangle 3x5.
- KDAT group 4567, KIDX 16354, native parent 16351: source 32x32, destination (23,23), clipped rectangle 9x9.
- KDAT group 10921, KIDX 44152, native parent 44148: source 352x254, destination (0,17), clipped rectangle 32x15.

Thus the empty outputs are not caused by the clipper rejecting all pixels. The source pixels within the sampled rectangles may be fully transparent, or an upstream pixel extraction/channel/alpha interpretation may be wrong. This artifact alone cannot distinguish those explanations.

## Impact

- The SPR is structurally valid and contains one intentionally encoded blank record at output ID 1854.
- The partial DAT pair validator reports 20 mapped references to that blank sprite and no out-of-range sprite IDs.
- These references will render blank if the native source region is genuinely transparent. If not, the pixel extraction path needs correction before visual validation.

## Evidence

- Native-frame SPR report: `native_frame_spr_report.json` in artifact `17799903808`, run [51663676619](https://github.com/SmiteBoost/pokesprdat/actions/runs/51663676619).
- Native-frame reference mapping: `native_frame_reference_to_sprite.csv` in the same artifact.
- Partial DAT pair validation: `partial_asset_pair_validation.json` in artifact `17798834806`, same run.
- Output SPR SHA-256: `810e26e5137000b650d8adf231cb295ca0b381a448068844e0e688ef8ed34eea`.
- Output DAT SHA-256: `10e896f2d19e596934a8446e12d67686bee27266cc5d5671a4d2e1599e369e3a`.

## Next step

Inspect the corresponding original SPR parent pixel buffers for representative blank references and compare the native source alpha/channel interpretation against a live native render. Do not replace the blank canvas with a guessed sprite.
