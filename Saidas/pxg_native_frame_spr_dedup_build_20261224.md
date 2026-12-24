# Deduplicated native A/B-composed frame SPR build (2026-12-24)

## Result

The native 32x32 frame builder now deduplicates exact RGBA canvases. Every one of the 55,258 KDAT reference rows still has a crosswalk entry, but identical 4,096-byte RGBA canvases share one output SPR ID.

GitHub Actions run: [51636560352](https://github.com/SmiteBoost/pokesprdat/actions/runs/51636560352) — success. The full workflow, including the older partial parent-tile builder, completed successfully.

Artifact:
- Name: `pxg-redemption-1098-native-frame-sprites`
- Artifact ID: `17788592065`
- Output SPR SHA-256: `810e26e5137000b650d8adf231cb295ca0b381a448068844e0e688ef8ed34eea`

## Build totals

| Metric | Result |
|---|---:|
| Accepted KDAT groups | 21,194 |
| Original KIDX/A/B reference rows | 55,258 |
| Distinct native SPR parent records | 29,613 |
| Unique RGBA canvases / output SPR slots | 33,347 |
| Unique nonblank canvases | 33,346 |
| Unique blank canvases | 1 |
| Nonblank RLE records | 33,346 |
| Blank SPR offsets | 1 |
| References reusing an existing canvas ID | 21,911 |
| Blank source references | 407 |
| Empty clipped rectangles | 0 |
| Output SPR size | 74,686,526 bytes |
| Output SPR SHA-256 | `810e26e5137000b650d8adf231cb295ca0b381a448068844e0e688ef8ed34eea` |

The deduplicated SPR is 39.61% smaller than the first non-deduplicated build (123,672,771 bytes) while retaining all 55,258 reference mappings.

## Exact deduplication contract

- The dedup key is SHA-256 over the complete 4,096-byte RGBA canvas.
- If a digest already exists, the builder also compares the full canvas bytes before reusing the sprite ID. A hypothetical hash collision between different canvases fails the build.
- The first occurrence assigns the stable output sprite ID. Later references reuse that ID.
- The reference map has 55,258 rows and records the shared output ID, canvas hash, whether the row is a duplicate, and the first group/reference pair.
- `native_frame_unique_sprite_manifest.csv` has one row per output sprite ID, with the first reference and total reference count.
- The all-transparent canvas is represented by one blank SPR slot; all 407 transparent references map to it.

## Independent validation

The separate `pxg_validate_redemption_spr_artifact.py` validator returned:

- Status: `PASS`.
- Sprite count: 33,347.
- Nonzero offsets: 33,346.
- Blank offsets: 1.
- Valid RLE records: 33,346.
- RLE run pairs: 796,568.
- RLE payload bytes: 74,386,400.
- Decoded RGBA bytes: 136,585,216.
- Offsets strictly increasing: true.
- Last record ends exactly at EOF: true.
- Error count: 0.

The artifact contains:
- `things.spr`
- `native_frame_reference_to_sprite.csv` (55,258 rows)
- `native_frame_unique_sprite_manifest.csv` (33,347 rows)
- `native_frame_spr_report.json`
- `independent_spr_validation.json`

## Reproduction

The build workflow now runs:

```powershell
py pxg_build_native_kdat_frame_sprites.py --self-test
py pxg_build_native_kdat_frame_sprites.py --signature 0x57BBD603 --expected-unique-count 33347
py pxg_validate_redemption_spr_artifact.py Saidas/redemption_1098_native_frames/things.spr --expected-count 33347 --json Saidas/redemption_1098_native_frames/independent_spr_validation.json
```

The deduplication self-test verifies stable IDs, exact duplicate reuse, unique canvases and reference counts. The expected unique count is pinned to 33,347 for this immutable input set; a changed count fails CI and requires review.

## Remaining limits

This is still a diagnostic high-KIDX frame bank, not a final SPR/DAT pair:
- KDAT group IDs are not yet mapped to every native ThingType category/ID.
- Low-KIDX references are excluded pending native resolver validation.
- Exact partial-alpha float32 rounding and channel order still need native pixel-buffer comparison.
- Complete DAT attributes, animation metadata and Redemption runtime validation remain open.

The first non-deduplicated build is preserved as a separate historical artifact (ID `17788841733`) and report `Saidas/pxg_native_frame_spr_build_20261224.md`.
