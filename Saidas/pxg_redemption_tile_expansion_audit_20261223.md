# Redemption 32x32 tile expansion feasibility — corrected physical KDAT scan

Date: 2026-12-23

## Supersedes the previous global-pointer audit

The earlier report used the old global-pointer scan (43,321 groups and 113,646 references). That scan crossed physical KDAT record boundaries and is no longer valid.

Use the corrected exporter and the figures below.

## Corrected physical-boundary results

- Physical object segments: **2,966**
- Segments with accepted group candidates: **1,188**
- Accepted FF FF group candidates: **21,194**
- Accepted KIDX/A/B reference rows: **55,258**
- Distinct KIDX indices used: **37,925**
- Distinct outer SPR parents used: **29,613**
- Distinct computed native sprite IDs: **29,613**

## 32x32 expansion model

For each accepted candidate group, compute the maximum tile grid needed by any parent sprite in that group:

`tiles_x = max(ceil(parent_width / 32))`

`tiles_y = max(ceil(parent_height / 32))`

Then the padded DAT sprite-reference count is:

`reference_count * tiles_x * tiles_y`

The corrected result is:

- Parent tile cells if each distinct parent image is tiled once: **68,906**
- Sum of individual per-reference tile cells: **126,802**
- Padded DAT reference slots across groups: **172,697**
- Groups with mixed parent tile-grid sizes: **1,107**
- Largest padded group: **3,136** references
- Groups exceeding the Redemption 4096-reference cap: **0**

| Maximum tile grid | Groups |
|---:|---:|
| 1x1 | 16,219 |
| 2x2 | 2,828 |
| 2x1 | 533 |
| 1x2 | 464 |
| 3x3 | 325 |
| 3x2 | 153 |
| 2x3 | 144 |
| 4x4 | 58 |
| 5x5 | 53 |
| 7x7 | 40 |
| 5x4 | 40 |
| 3x5 | 27 |
| 6x6 | 25 |
| 1x3 | 25 |
| 3x1 | 23 |
| 4x2 | 19 |
| 3x4 | 19 |
| 6x3 | 18 |
| 4x3 | 17 |
| 3x7 | 16 |

## A/B caution

A and B remain raw PXG values. In the corrected accepted-reference set both range from 0 through 31. A simple in-parent crop interpretation is not proven: 753 A values are greater than or equal to their parent width and 702 B values are greater than or equal to their parent height. Preserve the fields without normalization until native rendering semantics are understood.

## Alpha channel

The outer sprite parents decode to RGBA and include partially transparent pixels. A Redemption 10.98 SPR output must preserve alpha and enable or patch GameSpritesAlphaChannel. RGB-only conversion would destroy antialiased edge data.

## Reproduction

Run:

```powershell
py pxg_export_corrected_kdat_sprite_refs.py
```

The corrected export writes:
- `Saidas/pxg_kdat_physical_groups_20261223.csv`
- `Saidas/pxg_kdat_physical_refs_20261223.csv`
- `Saidas/pxg_kdat_physical_export_audit_20261223.md`

Compatibility entry points now redirect old script names to the corrected physical-boundary exporter:
- `pxg_audit_redemption_tile_expansion.py`
- `pxg_resolve_kdat_refs_to_native_sprites.py`

## Interpretation limit

This proves numeric feasibility of a 32x32 tiling strategy under the Redemption reference-count limit. It does not prove tile crop order, A/B anchor behavior, object-to-ThingType identity, category mapping, animation encoding or final DAT semantics. No final SPR/DAT pair is claimed.
