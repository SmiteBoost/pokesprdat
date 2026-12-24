# KDAT A/B field: global consistency and phase/pattern variation

Date: 2026-12-22

## Scope

This analysis uses the **7,606 multi-reference groups** already accepted by
`pxg_scan_kdat_frame_groups.py`, not the singleton candidates. It expands
their **77,931** 8-byte sprite-reference entries into per-KIDX and
per-group/per-KIDX statistics.

## Global results

- Multi-reference groups scanned: **7,606**
- Reference entries: **77,931**
- Distinct KIDX values: **43,385**
- KIDX values with one A/B pair across all occurrences: **42871 (98.8153%)**
- KIDX values with more than one A/B pair: **514**
- KIDX values reused across multiple KDAT objects: **3,447**
- Group/KIDX combinations where the same KIDX has multiple A/B pairs within one group: **436**
- Distinct groups containing at least one such variation: **193**
- Group/KIDX variations in groups with more than one animation phase: **415 / 436 (95.18%)**
- Variations where animation phases are the only non-unit cardinality: **93**
- Variations where animation phases=1 but layer/pattern cardinality is non-unit: **21**

## Concrete phase examples

Object 28 contains groups where all cardinality dimensions are 1 except
`animation_phases=4`. In these four-entry arrays, a KIDX repeats but A/B
changes by entry:

- Marker offset 1323, KIDX 171502:
  `8,6 | 9,6 | 10,6 | 9,6`
- Marker offset 2114, KIDX 171527:
  `8,6 | 8,7 | 8,8 | 8,7`
- Marker offset 1368, KIDX 171503:
  `1,0 | 2,0 | 3,0 | 0,0`

Because width, height, layers and all pattern dimensions equal 1 in these
groups, the four records differ along the animation-phase dimension. This
is direct evidence that A/B can vary per animation phase even when KIDX is
unchanged.

There are also groups with animation_phases=1 and pattern dimensions >1 where
the same KIDX can be listed with different A/B pairs. Therefore the strongest
current interpretation is **per-reference placement/offset data associated
with a pattern or animation phase**, not a fixed property of the KIDX record.

## Independent bounds sample

A separate exact KIDX-to-SPR dimension check currently covers three objects:

- object 843 (`items/hoothootd`): 413/413 references inside referenced parent
  SPR width/height;
- object 2385 (`natal2019 / halloweenEvent`): 116/116;
- object 242 (`Bags`): 108/108.

Total: **637/637** in-bounds coordinate pairs. This is only a sample of three
objects, not a full validation of all 77,931 references.

## Global A/B value range

Across all **77,931** entries in the 7,606 accepted multi-reference groups:
- A: minimum **0**, maximum **31**, distinct values **32**, values above 31: **0**.
- B: minimum **0**, maximum **31**, distinct values **32**, values above 31: **0**.
- Entries with A=B=0: **30,230**.

Both fields use exactly the integer range **0–31** in this manifest. This is consistent with 2D pixel offsets in a 32×32 cell, but does not prove the rendering convention (origin, pivot, crop, or anchor). Per-value counts are in `Saidas/pxg_kdat_sprite_ab_value_histogram_20261222.csv`.

## Native consumer follow-up (2026-12-24)

The native ThingType consumer now shows how A/B affect the actual RGBA composition. It passes the pair to `0x23E870`, which combines them with the destination origin and source/destination dimensions to calculate a clipped copy rectangle. For nonnegative values, A reduces the remaining destination width and B reduces the remaining destination height; negative values shift the start to clip the opposite edge. The routine then copies/composites RGBA pixels using the adjusted coordinates.

Therefore A/B are pixel-space per-reference clipping/offset inputs. They are not direct source crop-origin coordinates, normalized coordinates, or fixed properties of KIDX. The values can vary per phase/pattern because they affect how each reference is clipped during composition.

The full 77,931-entry multi-reference manifest joins to the all-shard KIDX parent map. A naive `A < parent_width` / `B < parent_height` check fails for 1,062 X and 895 Y entries; that test was based on the now-rejected source-crop-origin hypothesis and must not be used as a validity test. The exact high-level convention (trim margin, anchor, or another frame-local offset) remains open; reproduce the native clipping arithmetic rather than assigning a semantic label prematurely.


## Reproducible artifacts

- Script: `pxg_analyze_kdat_sprite_ab.py`
- Per-KIDX summary: `Saidas/pxg_kdat_sprite_ab_per_kidx_20261222.csv`
- Per-group/KIDX variation: `Saidas/pxg_kdat_sprite_ab_variations_20261222.csv`
- Per-object variation summary: `Saidas/pxg_kdat_sprite_ab_object_summary_20261222.csv`
