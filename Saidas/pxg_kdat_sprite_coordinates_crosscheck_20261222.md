# Cross-validation of KDAT sprite-local coordinate fields

Date: 2026-12-22

## Historical bounds check and corrected interpretation

The original test checked whether A is less than the referenced SPR parent width and B is less than its height. That was based on the now-rejected source-crop-origin hypothesis and is not a valid general constraint.

Native ThingType consumer `0x28DC40` passes A/B to `0x23E870`. For this caller, source origin is `(0,0)` and the destination is the ThingType-sized frame canvas. The blitter computes destination start `(max(A,0), max(B,0))` and source start `(max(-A,0), max(-B,0))`, then clips to source and destination bounds. Therefore A is the horizontal destination offset (X), B the vertical destination offset (Y), both in pixel units. Positive values move the parent image right/down; negative values clip the leading source edge.

The historical 637/637 in-bounds sample across three objects is only a descriptive statistic and does not prove crop-origin semantics. A full join of the 77,931-entry multi-reference manifest against the all-shard KIDX parent map resolves all entries; naive parent-width/height checks fail for 1,062 X and 895 Y entries because A/B are destination offsets. This is not evidence of invalid references.


## Reproduction sources

- Group scanner: `pxg_scan_kdat_frame_groups.py`
- KIDX-to-SPR mapping: `Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv`
- Multi-reference manifest: `Saidas/pxg_kdat_frame_group_manifest_multi_20261222.csv`
