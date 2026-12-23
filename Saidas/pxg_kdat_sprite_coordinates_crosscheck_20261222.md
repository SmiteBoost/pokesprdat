# Cross-validation of KDAT sprite-local coordinate fields

Date: 2026-12-22

## Hypothesis tested

Each accepted 8-byte KDAT frame-group entry has the observed layout:

`u32 KIDX | u16 A | u16 B`

The test checked whether A is less than the referenced SPR parent-record width and B is less than its height. Dimensions were joined by the exact KIDX index against `Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv`.

## Results

| KDAT object | Object label | Groups | Entries | KIDX range | Valid KIDX mappings | A/B within parent SPR bounds |
|---|---|---:|---:|---:|---:|---:|
| 843 | `items/hoothootd` | 80 | 413 | 169231–205982 | 413/413 | 413/413 |
| 2385 | `natal2019 / halloweenEvent` | 7 | 116 | 45097–126838 | 116/116 | 116/116 |
| 242 | `Bags` | 9 | 108 | 184706–203280 | 108/108 | 108/108 |
| **Total** | **3 objects** | **96** | **637** | — | **637/637** | **637/637** |

No out-of-bounds coordinate pair was found in this three-object sample.

The event object also validates group cardinality with two layers:
- object 2385 includes three groups with fields `width=1, height=1, layers=2, patternX=4, patternY=1, patternZ=1, phases=3`;
- each has exactly `1*1*2*4*1*1*3 = 24` entries;
- the three blocks contain 72 references total.

Other accepted event blocks contain 12, 4, 16 and 12 references, matching the same cardinality product.

## Additional A/B range check

Across all 77,931 entries in the multi-reference manifest, A and B both range from 0 to 31, with exactly 32 distinct values per field and no values above 31. This is consistent with pixel-space positions within a 32×32 cell, but the coordinate convention is not proven.

## Interpretation boundary

The bounds test supports interpreting A/B as coordinates associated with the referenced SPR image. It does not establish whether they mean drawing origin, pivot, crop origin, per-phase shift, anchor, or another pixel-space value. These semantics require native rendering/parser confirmation.

This is **not** a blanket validation of all 77,931 multi-reference entries; it covers the three named object intervals only.

## Reproduction sources

- Group scanner: `pxg_scan_kdat_frame_groups.py`
- KIDX-to-SPR mapping: `Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv`
- Multi-reference manifest: `Saidas/pxg_kdat_frame_group_manifest_multi_20261222.csv`
