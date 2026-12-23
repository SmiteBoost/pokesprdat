# KDAT reference fields A/B: value-domain analysis

Date: 2026-12-22

## Coverage

- Input parts: 6
- Reference rows: **113,646**
- Objects represented: **1,709**
- Distinct (A, B) pairs: **676** of 1024 possible pairs in a 32x32 domain
- Field A range: **0..31**
- Field B range: **0..31**
- Rows outside 0..31 in either field: **0**
- Both fields zero: **46,861**
- Both fields nonzero: **46,577**
- Exactly one field zero: **20,208**
- Parent pointer locations: 113,360 in compressed payload; 286 in the outer header; 0 outside the parent interval.
- Single-reference rows: **35,715**
- Multi-reference rows: **77,931**

## Most frequent pairs

| A | B | Occurrences |
|---:|---:|---:|
| 0 | 0 | 46,861 |
| 9 | 9 | 3,869 |
| 1 | 1 | 2,553 |
| 1 | 0 | 2,472 |
| 0 | 1 | 2,209 |
| 2 | 2 | 1,607 |
| 0 | 2 | 1,503 |
| 9 | 7 | 1,458 |
| 10 | 7 | 1,157 |
| 2 | 0 | 1,153 |
| 3 | 0 | 1,072 |
| 2 | 1 | 1,071 |
| 4 | 4 | 1,050 |
| 3 | 4 | 968 |
| 4 | 3 | 906 |
| 5 | 5 | 877 |
| 3 | 3 | 854 |
| 3 | 2 | 852 |
| 6 | 6 | 821 |
| 4 | 0 | 794 |

## Interpretation

All accepted KDAT reference entries store A and B as 16-bit values, but across all 113,646 rows both values are always in the range 0..31. There are 676 distinct pairs, with (0, 0) as the most frequent pair.

This bounded domain is consistent with two coordinates or offsets in a 32x32 logical sprite canvas. The data does not yet distinguish destination placement (x/y), source crop origin, padding, or another pair of 5-bit-limited attributes. The names remain field_a and field_b until the native reader or reconstructed pixels confirm the interpretation.

The outer parent width/height are not the crop dimensions: example parent shard 27 / ordinal 8738 has dimensions 5x32, with two accepted references using (A,B)=(0,20) and (20,0). Therefore the fields must not be constrained by A+parent_width <= 32 or B+parent_height <= 32; that would mix outer-buffer dimensions with unknown per-reference region dimensions.

Object 838 contributes 52 accepted references; object 843 contributes 413. The sample CSV preserves every accepted reference in both objects together with parent record and KIDX payload delta.

## Reproduction

    py pxg_analyze_kdat_frame_ab_fields.py

Outputs:
- Saidas/pxg_kdat_frame_ab_pair_frequency_20261222.csv
- Saidas/pxg_kdat_frame_ab_value_histogram_20261222.csv
- Saidas/pxg_kdat_frame_ab_samples_20261222.csv
- Saidas/pxg_kdat_frame_ab_field_analysis_20261222.md

The script analyzes accepted group references only. It does not treat raw four-byte occurrences as KDAT references and it does not claim the field semantics are fully decoded.
