# Expanded native direct-reader candidate scan in KDAT physical gaps

Date: 2026-12-23
Branch: `main`

## Scope and method

This scan extends the earlier native cases 100, 128 and 174 audit to 20 direct-reader cases for which the native switch fingerprint provides a fixed-width estimate. For each case, it searches physical KDAT inter-group gaps for the same-numbered little-endian U16 tag, then tests whether the estimated payload ends exactly at the next accepted `FF FF` group boundary.

**This is a candidate scan, not a sequential KDAT parse.** Same-number tag equality does not prove the tag mapping. For multi-reader cases (`U16x2`, `U8x2`, and case 164), the total width is only an aggregate estimate; branch conditions and nested payloads may alter the actual grammar. No new Redemption attribute mapping is approved by these counts.

Source evidence:
- GitHub Actions artifact `pxg-kdat-native-case-attribute-audit`, ID `17711371952`, from successful workflow run `51447230859`.
- Expanded scan reproduced by Python workflow run [#26 / 51449763779](https://github.com/SmiteBoost/pokesprdat/actions/runs/51449763779), commit `a35e16a6800a9e3f1efa31074450067b6dd9d0f4`; artifact `pxg-kdat-native-case-attribute-audit`, ID `17711557161` (contains the regenerated 20-case CSV and report).
- Input manifest: `pxg_kdat_true_group_gap_manifest_20261223.csv` (7,759,574 bytes; SHA-256 `c1500d8fc88e4e32d7f70489d450a0a60adf1cf3c2f1d0eb2e5afe5a4d40dc67`).
- Native reader fingerprints: `Saidas/pxg_native_thingtype_case_reader_fingerprints_20261223.md`.
- Reproduction code: `pxg_audit_kdat_direct_reader_case_candidates.py` (expanded candidate set and self-tests).

## Results

| Native case | Candidate tag | Reader estimate | Width | Occurrences | Exact gap tails | Objects with exact tails |
|---:|---:|---|---:|---:|---:|---:|
| 0 | `0x0000` | U16 | 2 | 181,566 | 2,887 | 510 |
| 9 | `0x0009` | U16 | 2 | 5,489 | 10 | 8 |
| 10 | `0x000A` | U16 | 2 | 5,222 | 15 | 8 |
| 22 | `0x0016` | U16 × 2 | 4 | 5,072 | 76 | 29 |
| 25 | `0x0019` | U16 × 2 | 4 | 9,243 | 402 | 90 |
| 26 | `0x001A` | U16 | 2 | 6,333 | 764 | 96 |
| 29 | `0x001D` | U16 | 2 | 12,376 | 1,245 | 173 |
| 33 | `0x0021` | U16 | 2 | 2,746 | 2 | 2 |
| 100 | `0x0064` | U8 | 1 | 4,260 | 246 | 58 |
| 104 | `0x0068` | U16 × 2 | 4 | 1,763 | 368 | 120 |
| 128 | `0x0080` | U32 | 4 | 33 | 0 | 0 |
| 132 | `0x0084` | U16 × 2 | 4 | 57 | 0 | 0 |
| 133 | `0x0085` | U16 × 2 | 4 | 42 | 0 | 0 |
| 156 | `0x009C` | U16 | 2 | 103 | 0 | 0 |
| 162 | `0x00A2` | U8 × 2 | 2 | 155 | 3 | 1 |
| 164 | `0x00A4` | U8 + bool-U8 + U16 | 4 | 4,082 | 1,369 | 357 |
| 168 | `0x00A8` | U8 | 1 | 45 | 0 | 0 |
| 173 | `0x00AD` | U16 × 2 | 4 | 48 | 0 | 0 |
| 174 | `0x00AE` | U64 | 8 | 17 | 0 | 0 |
| 177 | `0x00B1` | U16 | 2 | 124 | 0 | 0 |

## New leads worth prioritizing

### Case 29 / candidate tag `0x001D`

- 1,245 exact-tail matches across 173 object indices.
- Payload values: 186 (451), 129 (435), 12 (152), 86 (59), 180 (34), 215 (28), 210 (20), 78 (20), 40 (12), 114 (9).
- 118 objects have multiple matching groups; 91 of those are internally value-consistent and 27 contain mixed values.
- This is the largest new non-zero-tag single-U16 candidate in this scan. Its semantic name and conversion remain unknown.

### Case 26 / candidate tag `0x001A`

- 764 exact-tail matches across 96 object indices.
- Payload values: 8 (409), 5 (161), 6 (84), 4 (29), 11 (26), 2 (19), 3 (11), 1 (9), 10 (8).
- 62 objects have multiple matching groups; 46 are internally value-consistent and 16 are mixed.
- Strong structural candidate; do not assign a meaning from the values alone.

### Case 25 / candidate tag `0x0019`

- 402 exact-tail matches across 90 object indices.
- Most common aggregate U16-pair value is `0x00080008` (259 occurrences), followed by `0x00000004` (14) and `0x00070007` (10).
- 51 objects have multiple matching groups; 29 are internally value-consistent and 22 are mixed.
- The two U16 components must be analyzed separately against native field stores before any semantic label is assigned.

### Case 104 / candidate tag `0x0068`

- 368 exact-tail matches across 120 object indices.
- Most common aggregate U16-pair values include `0x00000000` (131), `0x00020000` (17), `0x00030000` (13), `0x00050000` (12), and `0x00020001` (11).
- 60 objects have multiple matching groups; 10 are internally value-consistent and 50 are mixed.
- This may be group-/reference-dependent, or the aggregate-width model may be incomplete. It needs sequential parsing and native destination-field tracing before promotion.

### Case 22 / candidate tag `0x0016`

- 76 exact-tail matches across 29 object indices.
- The aggregate U16-pair values vary substantially; only 1 of 8 multi-match objects is internally consistent.
- Lower priority than cases 25, 26, 29 and 104.

## Important controls and negative results

- Case 0 / `0x0000` has 2,887 exact-tail matches, but the tag is extremely common: 181,566 occurrences and 2,348 of the exact-tail payloads are zero. Treat this as a high-noise byte-pattern control, not a strong attribute candidate.
- Cases 9 and 10 have only 10 and 15 exact tails respectively; low support.
- Case 33 has 2 exact tails; case 162 has 3. These are weak signals.
- Cases 128, 132, 133, 156, 168, 173, 174 and 177 have no exact-tail matches under the tested widths. This does not disprove a KDAT encoding with a different tag, prefix, optional branch or non-tail placement.
- Existing case 100 remains 246 exact tails across 58 objects, with values dominated by 80, 0 and 70; native code scales the U8 by 0.01 into ThingType `+0x8C`. Redemption 10.98 still requires a reader patch or another representation for serialized opacity.
- Case 164 remains 1,369 exact six-byte-record tails in the same population, consistent with its independently verified U8/bool-U8/U16 native reader layout. The three field meanings/units and Redemption Animator conversion remain unresolved.

## Next analysis

1. Run a sequential parser over the physical gaps for cases 25, 26, 29 and 104, preserving all candidate occurrences and recording exact cursor movement; do not use the aggregate fixed-width estimate as a parser rule.
2. For cases 26 and 29, compare the parsed U16 values with native ThingType member writes and downstream consumers.
3. For cases 25 and 104, split the U16 pair into two components and correlate each component independently with native stores, group dimensions, patterns and phase metadata.
4. Keep case 0 as a high-noise control and retain the negative cases in the report to prevent repeated scans from treating absence as proof.
5. Do not modify the production DAT writer or manifest until category/ID ownership and the semantic conversion are proven.

## Interpretation

The scan narrows the next static/native investigations to cases 25, 26, 29 and 104. It does not close the KDAT → ThingType identity blocker, does not decode full group ownership, and does not produce a final SPR/DAT pair.