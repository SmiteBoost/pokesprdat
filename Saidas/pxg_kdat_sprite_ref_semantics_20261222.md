# KDAT sprite-reference pattern: validated mapping

Date: 2026-12-22  
Repository: `SmiteBoost/pxgfiles`

## Confirmed result

A conservative scan of KDAT object segments found **26,579** repeated 8-byte entries across **597** object indices. These entries contain:

| Byte offset | Field | Current interpretation |
|---|---|---|
| +0..1 | u16 little-endian | field A; semantics not conclusively identified |
| +2..4 | u24 little-endian | KIDX index |
| +5 | u8 | flags/reserved candidate |
| +6..7 | u16 little-endian | field B; semantics not conclusively identified |

The important verification is that **all 26,579 entries map exactly to the global KIDX-to-SPR mapping**: shard, outer record ordinal, intra-payload offset, compressed record size, width and height all agree. Mapping mismatches: **0**. Distinct KIDX indices represented: **9,809**. Every candidate flags byte is zero: **yes**.

This makes the pattern a validated KDAT-to-KIDX reference structure, rather than an incidental byte pattern. It remains a *conservative subset* of sprite references; completeness of all possible object layouts is not established.

## Raw-byte examples

### Object 2864

KDAT record string: `effects/photographyd`.

At record-local offset 281, the exact bytes are:

```
10 00 8e f3 02 00 12 00
```

Decoded fields: field A = 16, KIDX index = 193422, flags = 0, field B = 18. KIDX 193422 maps to shard 26, outer record 4542, payload delta 4455; outer RGBA dimensions are 65 x 61.

Subsequent entries in this object retain 16 and 18 while referring to image records with different outer dimensions (for example 54 x 54, 119 x 119 and 191 x 191). That rules against interpreting these two fields as the outer image width and height.

### Object 310

KDAT record string: `Held Items`.

At record-local offset 168, the exact bytes are:

```
09 00 47 f6 03 00 09 00
```

Decoded fields: field A = 9, KIDX index = 259655, flags = 0, field B = 9. KIDX 259655 maps to shard 38, outer record 1140, payload delta 79; outer RGBA dimensions are 31 x 30.

The same 9,9 pair repeats in this object across many references whose parent image dimensions vary. Therefore, field A/B are metadata independent of the parent image dimensions. A pivot/anchor/offset interpretation is plausible, but not yet proven by native rendering.

## Interpretation boundary

- Confirmed: 8-byte record shape and KIDX reference position.
- Confirmed: exact KIDX-to-SPR parent-record and payload-offset mapping for every row in this candidate set.
- Not confirmed: whether field A/B are pivots, drawing offsets, crop origins, or another pair of coordinates.
- Not confirmed: whether the candidate scan captures every sprite-reference representation in all 2,966 KDAT object segments.
- Not yet produced: final Redemption-compatible `.dat` and `.spr`.

The full enriched entry list is `Saidas/pxg_kdat_sprite_reference_manifest_20261222.csv`; per-object counts are `Saidas/pxg_kdat_sprite_object_summary_20261222.csv`. Run `py pxg_validate_kdat_sprite_refs.py` from repository root to reproduce mapping checks and regenerate both files.
