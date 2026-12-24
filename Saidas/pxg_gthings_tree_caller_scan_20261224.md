# g_things tree caller scan results (2026-12-24)

## Workflow result

The first targeted caller scan completed successfully in [workflow 51672588295](https://github.com/SmiteBoost/pokesprdat/actions/runs/51672588295), commit `c90f1765a5d5d1e969390c1df291eaa286c9dfb3`. Artifact `17804002142`, SHA-256 `5d3a0315fb91ac51d24c718c7cf49f6cf87ec1a464c85b9491d07c2353f97975`.

- 110 RIP-relative references to global pointer slot RVA `0x1178990`.
- 83 functions contain at least one such pointer-slot reference.
- The initial broad displacement scan reported 118 instructions in 11 functions at offsets `+0x208` or `+0x210`.
- 105 of those 118 hits were based on `RSP` and were ordinary local stack-frame references, not accesses to the pointed object. They are false positives for the object-field question.

A follow-up scanner change excludes `RSP` and `RBP` bases. The corrected scan is in [workflow 51674588600](https://github.com/SmiteBoost/pokesprdat/actions/runs/51674588600), commit `c1f2e5e5a3f2671cf97790100bd5abf265bad91b`; it was queued when this report was written. Its result must be checked before using its artifact as final output.

## Remaining non-stack candidates from the first scan

The 13 non-stack hits were:

- `0x28ECD0`: parser reads root/sentinel fields, matching the already established generic attribute lookup path.
- `0x28E770` and `0x295430`: functions form addresses for the sentinel and root fields and call a helper. These are tree-iterator/helper candidates, not demonstrated insertion routines.
- `0x242D00`: offsets `+0x208` and `+0x210` are initialized and incremented using elapsed-counter values from `0x4AC420`; this is not evidence of tree insertion and is likely an unrelated timing structure.
- `0x306A10`: reads a floating-point value at `+0x208`; this is not consistent with the tree sentinel and is an unrelated field collision.

Thus this scan has **not** found a constructor or insertion routine for the skip-size map. The only clearly confirmed tree behavior remains lookup in parser `0x28EDD0` and cleanup in destructor/helper paths.

## Interpretation and next step

The useful narrowing is that the direct global-pointer xref set does not expose an obvious map-population function. The new filtered scan removes stack noise, but register provenance still needs inspection and matching offsets alone are not proof of object identity. Next, inspect helper functions `0x28E770` and `0x295430` and their callees, then inspect the CRT initializer/call graph for the `g_things` constructor. If static initialization remains opaque, the next decisive evidence is a live memory snapshot after the client's data initialization.

No actual per-case U16 key/value entries or skip sizes were recovered. Do not add guessed payload lengths or alter the DAT format from these results.

## Reproduction

- Initial caller scan: [51672588295](https://github.com/SmiteBoost/pokesprdat/actions/runs/51672588295)
- Initial artifact: `17804002142`
- Corrected RSP/RBP-filtered scan: [51674588600](https://github.com/SmiteBoost/pokesprdat/actions/runs/51674588600)
- Scanner: [pxg_scan_gthings_tree_accesses.py](../pxg_scan_gthings_tree_accesses.py)
