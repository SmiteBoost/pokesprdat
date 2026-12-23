# Corrected KDAT to native sprite reference export

Date: 2026-12-23

## Physical-boundary validation

The new exporter reads the raw decrypted KDAT and the exact physical object-segment manifest. It never bounds a KIDX object by the next pointer globally.

- Decrypted KDAT bytes: **5,702,099**
- Physical object segments: **2,966**
- Segments with accepted groups: **1,188**
- Accepted FF FF group candidates: **21,194**
- Accepted 8-byte KIDX/A/B reference rows: **55,258**
- Candidates rejected due to an unmapped KIDX: **6,050**
- Candidates rejected due to zero/oversized cardinality: **9,690**

The accepted candidate test requires a structurally valid group descriptor, a cardinality from 1 through 4096, the full reference array to stay inside the same physical segment, and every 32-bit KIDX in the array to resolve to a valid outer SPR parent.

## KIDX to native sprite resolution

- All-shard KIDX parent mappings available: **291,937**
- Distinct KIDX indices used by accepted groups: **37,925**
- Distinct outer parents used: **29,613**
- Distinct computed native sprite IDs: **29,613**

The native sprite ID is calculated as:

`native_sprite_id = 1 + preceding_shard_record_prefix + outer_ordinal`

The reference CSV retains raw KIDX, A, B, parent shard/ordinal, parent dimensions, compressed-size, intra-payload delta, pointer range and the computed native ID. A/B are not normalized or interpreted as X/Y.

## 32x32 legacy SPR expansion feasibility

Assuming each referenced variable-size parent image is tiled into 32x32 cells and every group shares a single padded tile grid:

- Parent tile cells if each distinct outer parent is tiled once: **68,906**
- Sum of per-reference individual tile cells: **126,802**
- DAT sprite-reference slots after padding each group to its largest parent tile grid: **172,697**
- Groups containing more than one parent tile-grid size: **1,107**
- Largest group after padding: **3,136** reference slots
- Groups over Redemption's 4096 reference limit: **0**

The largest groups still fit the legacy ThingType reference limit in this numeric model. This does not establish crop/anchor order or that each accepted FF FF candidate is a final ThingType.

### Group max-grid distribution

| Grid | Groups |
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

## A/B handling

Across the 55,258 accepted references:
- Maximum raw A: **31**
- Maximum raw B: **31**
- A values not less than their parent image width: **753**
- B values not less than their parent image height: **702**

The check is not proof that A/B are supposed to be bounded by image dimensions. It shows that interpreting them as plain crop coordinates within the variable-size parent does not work universally. They remain raw placement metadata.

## Exports and reproduction

Run from the repository root:

```powershell
py pxg_export_corrected_kdat_sprite_refs.py
```

The script writes:
- `Saidas/pxg_kdat_physical_groups_20261223.csv`
- `Saidas/pxg_kdat_physical_refs_20261223.csv`
- `Saidas/pxg_kdat_physical_export_audit_20261223.md`

## Remaining blockers

This exporter resolves KDAT references to native sprite parents and proves numeric tile-grid feasibility only. The following remain unresolved:

1. KDAT resource/object to final client ThingType ID and category mapping.
2. Full PXG extension grammar and boundaries for each accepted group.
3. Semantics of A/B placement values.
4. Exact variable-size parent image crop/tiling order and transparent padding.
5. 0x00A4 animation metadata mapping to the 10.98 Animator format.
6. RGBA SPR writer validation in an OTClient build with alpha-channel support.
7. Complete DAT serializer and client-ID category/count crosswalk.
8. Runtime validation of final SPR/DAT in Redemption.

No final things.spr or things.dat pair is claimed by this audit.
