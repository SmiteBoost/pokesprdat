# KDAT A/B versus 32x32 canvas: exploratory cross-check

Date: 2026-12-22

## Result

- Multi-reference frame groups scanned: 7,606
- KIDX reference occurrences scanned: 77,931
- Numeric overlaps with the 500 native capture IDs: 374
- Distinct numeric IDs overlapping: 257
- Distinct overlapping IDs with exactly one size-pair dimension candidate: 216
- Overlapping occurrences with one size-pair dimension candidate: 312
- Those candidates fitting within 32x32 at (A,B): 312/312
- Candidates ending exactly at right edge: 163
- Candidates ending exactly at bottom edge: 144
- Candidates ending at both right and bottom edges: 132

## Example: object 843

The native capture size-pair candidates for the following numeric IDs align with their KDAT A field so that A+width=32:

| Numeric ID | KDAT A,B | Candidate dimensions | A+width |
|---:|---:|---:|---:|
| 205694 | 15,0 | 17x16 | 32 |
| 205695 | 17,0 | 15x16 | 32 |
| 205696 | 19,0 | 13x12 | 32 |

ID 205694 also has a byte-exact complete outer-record match at shard 27, ordinal 9873, dimensions 17x16. The 205695 and 205696 dimensions are size-pair candidates, not byte-exact matches.

## Interpretation and limits

The observed pattern is compatible with A/B being the top-left placement of a variable-size image within a 32x32 cell. It is a useful working hypothesis for preserving transparent margins.

This is not yet a proven crop rule. The numeric join compares a KIDX value to a native capture ID only because the numbers overlap; that equivalence is not established. The dimension candidates come from compressed/decompressed size pairs and are not all byte-exact matches.

A known counterexample prevents treating the numeric IDs as interchangeable: KIDX index 205691 points to shard 27 outer record 9842 at delta 211, while the native capture named 205691 byte-matches the complete payload of outer record 9870. See `pxg_spr_global_id_mapping_20261222.md`.

To confirm the hypothesis, the KIDX pointer must first be resolved to the correct native image, then the decoded RGBA pixels must be compared against the corresponding crop/placement in the 32x32 canvas.

Detailed exploratory rows: `pxg_kdat_frame_xy_32_canvas_crosscheck_20261222.csv`.
