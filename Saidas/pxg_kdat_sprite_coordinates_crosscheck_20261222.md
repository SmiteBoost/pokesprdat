# Cross-validation of KDAT sprite-local coordinate fields

Date: 2026-12-22

## Historical bounds check and corrected interpretation

The original test checked whether A is less than the referenced SPR parent width and B is less than its height. That was a useful hypothesis test, but it is not a valid general constraint now that the native blitter has been disassembled.

Native ThingType consumer `0x28DC40` passes A/B to `0x23E870`. The blitter combines them with destination origin and source/destination dimensions to compute a clipped copy rectangle. For nonnegative A/B, A reduces the remaining destination width and B reduces the remaining destination height; negative values shift the copy start to clip the opposite edge. It then copies/composites RGBA pixels. Thus A/B are pixel-space clipping/offset inputs, not direct source crop-origin coordinates.

The historical 637/637 in-bounds sample across three objects remains a descriptive statistic only; it does not prove crop-origin semantics. A full join of the 77,931-entry multi-reference manifest against the all-shard KIDX parent map resolves all entries, but naive source-origin checks fail for 1,062 X and 895 Y entries. These are not invalid references under the native clipping model. The exact high-level convention (trim margin, anchor, or frame-local offset) remains open.


## Reproduction sources

- Group scanner: `pxg_scan_kdat_frame_groups.py`
- KIDX-to-SPR mapping: `Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv`
- Multi-reference manifest: `Saidas/pxg_kdat_frame_group_manifest_multi_20261222.csv`
