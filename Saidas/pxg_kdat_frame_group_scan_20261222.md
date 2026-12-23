# KDAT frame-group scan (corrected)

Date: 2026-12-22

## Scope

- Physical KDAT records loaded: **2,967**
- Absolute KDAT span reconstructed: **5,702,099 bytes**
- Valid KDAT object pointers (mapped to a physical KDAT record): **2,966**
- Unresolved KIDX object pointer excluded: index 2, offset 4 (no KDAT record mapping)
- Valid sprite KIDX indices used: **291,937**

## Accepted frame-group candidates

- Groups accepted: **43,321**
- Sprite-reference entries: **113,646**
- Multi-reference groups (2+): **7,606**
- References in multi-reference groups: **77,931**
- Single-reference candidates (lower confidence): **35,715**
- Objects with accepted groups: **1,709**
- Groups with width or height > 1: **0**
- Candidate markers rejected due to invalid KIDX: **12,893**
- Candidate markers rejected due to zero/oversize dimension product: **18,386**

Accepted headers match the candidate layout:

`FF FF | width | height | [realSize if width/height > 1] | layers | patternX | patternY | patternZ | animationPhases | N * (u32 KIDX | u16 A | u16 B)`

For every accepted block, the product of the seven logical cardinality fields (width, height, layers, patterns X/Y/Z, phases) exactly equals the number of 8-byte entries, and every u32 value resolves to a valid sprite KIDX index.

The seven fields align with standard ThingType group cardinality:
- Pokemon object 55: animationPhases=15 produces 15 references.
- Bags object 242: patternX=4, patternY=4 produces 16; 6x6 produces 36.
- items/hoothootd object 843: 3x2 produces 6; 4x2 produces 8; 3x3 produces 9.
- Event object 2385: layers=2, patternX=4, animationPhases=3 produces 24.

## Gaps between group blocks

There are **41,612** inter-group gaps: **1,477** have zero length; largest gap is **12,884 bytes**. Frequent lengths include:
- 4 bytes: 10,670 occurrences; sample `11 00 86 00`
- 12 bytes: 5,258 occurrences; sample `00 00 64 00 0e 00 1d 00 81 00 1f 00`
- 6 bytes: 3,604 occurrences; sample `02 00 0e 00 86 00`
- 2 bytes: 3,476 occurrences; sample `11 00`
- 8 bytes: 3,269 occurrences; sample `01 00 0e 00 1d 00 81 00`
- 10 bytes: 1,869 occurrences; sample `05 00 11 00 a4 00 00 01 fa 00`
- 34 bytes: 1,677 occurrences; sample `07 00 11 00 90 00 1a 00 06 00 41 64 64 6f 6e 73 00 00 00 00 00 00 00 00 00 00 00 00 00 00 `
- 0 bytes: 1,477 occurrences
- 14 bytes: 1,278 occurrences; sample `03 00 0e 00 19 00 ff ff 00 00 1d 00 ba 00`
- 40 bytes: 662 occurrences; sample `11 00 1a 00 08 00 90 00 1e 00 0a 00 46 75 72 6e 69 74 75 72 65 73 00 00 00 00 00 00 00 00 `
- 16 bytes: 569 occurrences; sample `02 00 0d 00 0e 00 16 00 03 00 c8 00 1d 00 72 00`
- 35 bytes: 452 occurrences; sample `05 00 07 00 11 00 90 00 19 00 05 00 46 6f 6f 64 73 00 00 00 00 00 00 00 00 00 00 00 00 00 `
- 18 bytes: 341 occurrences; sample `00 00 64 00 0e 00 16 00 04 00 c1 00 1d 00 c0 00 1f 00`
- 36 bytes: 341 occurrences; sample `05 00 07 00 11 00 90 00 1a 00 06 00 41 64 64 6f 6e 73 00 00 00 00 00 00 00 00 00 00 00 00 `
- 38 bytes: 317 occurrences; sample `05 00 07 00 11 00 86 00 90 00 1a 00 06 00 53 74 6f 6e 65 73 00 00 00 00 00 00 00 00 00 00 `

These gap bytes are not a single fixed wrapper: examples contain short 16-bit values, nested group headers, numeric metadata and length-prefixed text such as `Foods` and `Utilities`. This is the next area to parse for DAT attributes. The bytes have not yet been assigned to Redemption attribute IDs.

## Artifacts

- Reproducible scanner: `pxg_scan_kdat_frame_groups.py`
- Multi-reference manifest: `Saidas/pxg_kdat_frame_group_manifest_multi_20261222.csv`
- Per-object summary: `Saidas/pxg_kdat_frame_group_object_summary_20261222.csv`

The scanner also writes the full group manifest locally to `Saidas/pxg_kdat_frame_group_manifest_20261222.csv`.

## Limitations

- This scan confirms candidate arrays and their KIDX references, not a full parse of the prefix/attribute grammar.
- All accepted width and height values are 1; the optional realSize branch is not validated.
- The two u16 fields after each u32 KIDX remain unlabeled fields A/B. Pivot or drawing-offset semantics are plausible, not confirmed by rendering.
- A final Redemption `.dat` has not been generated.
