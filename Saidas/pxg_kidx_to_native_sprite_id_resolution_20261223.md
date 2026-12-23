# Complete KIDX to native sprite ID resolution

Date: 2026-12-23
Repository: `SmiteBoost/pxgfiles`

## Discovery

KIDX indices are not native sprite IDs, but every valid KIDX entry already has an exact owning outer SPR record: (shard, ordinal). The native sprite ID of that outer record is its one-based global order across all 45 shards:

```text
native_sprite_id = 1 + sum(record_count for shards before this shard) + outer_ordinal
```

This is an indirect join through the exact outer parent. It does not equate the KIDX number with the native ID.

## Full-map validation

A fresh join of the committed global KIDX map and the 45-shard validation summary produced:

- Outer SPR records: 294,858.
- Valid KIDX entries: 291,937.
- Every KIDX maps to an in-range (shard, ordinal) parent: 291,937/291,937.
- Distinct outer parents referenced by KIDX: 219,922.
- Distinct resolved native sprite IDs: 219,922.
- KIDX pointers inside compressed payloads: 291,298.
- KIDX pointers inside outer headers: 639.
- KIDX pointers outside their parent record: 0.

The direct native-to-parent global-ID manifest independently validates the formula on all 20 byte-exact native capture samples: 20/20 match, zero mismatches.

A second cross-check uses `pxg_native_capture_kdat_links_20261222.csv`: all 16 linked native capture rows with KIDX references resolve every listed KIDX to the same (shard, ordinal) as the native capture, and the calculated global ID equals the captured native sprite ID: 16/16 pass.

## KIDX aliasing

Multiple KIDX indices can resolve to one native sprite ID. The observed distribution by outer parent is:

| KIDX entries for one parent | Outer parents |
|---:|---:|
| 1 | 148,306 |
| 2 | 71,243 |
| 3 | 348 |
| 4 | 24 |
| 5 | 1 |

Therefore a one-to-one KIDX/native-ID assumption is incorrect. The correct resolution key is the owning outer parent.

## KDAT references resolved

Cross-joining all accepted KDAT reference rows against the complete KIDX resolver gives:

- Accepted KDAT references: 113,646.
- Resolved references: 113,646.
- Missing KIDX mappings: 0.
- KDAT objects represented: 1,709.
- Distinct native sprite IDs used by accepted KDAT references: 57,741.
- References landing in parent payloads: 113,360.
- References landing in parent headers: 286.

The maximum number of accepted KDAT references resolving to one native sprite ID is 858. The original KIDX and A/B fields must remain in the output; this resolution only adds the parent native ID.

## Reproducible scripts added

1. `py pxg_build_kidx_to_native_sprite_map.py`
   - Reads the global KIDX map, shard record counts, and 20 direct native sample mappings.
   - Writes `Saidas/pxg_kidx_to_native_sprite_map_20261223.csv`.
2. `py pxg_resolve_kdat_refs_to_native_sprites.py`
   - Reads the six accepted KDAT reference-usage parts and the map above.
   - Writes `Saidas/pxg_kdat_kidx_to_native_sprite_refs_20261223.csv`.

Run them in that order from the repository root.

## What this unlocks, and what remains

This closes the KIDX-to-native-sprite-ID bridge for every accepted reference row. It is sufficient to populate sprite IDs in those KDAT group candidates without guessing or comparing numeric IDs.

It does not explain the KIDX interior payload delta, the A/B field semantics, the full attribute grammar between groups, or the exact serialization needed for a standard Redemption 10.98 SPR/DAT pair. In particular, the 639 header pointers and 286 accepted KDAT references to those pointers remain explicitly classified rather than silently discarded.

The repository already contains the 45 binary outer shards under `assets/things/things0.spr` through `things44.spr`, plus `assets/things/things.kdat` and `things.kidx`. Their sizes agree with the previously audited decrypted data set. These are the inputs for the next sprite writer stage.
