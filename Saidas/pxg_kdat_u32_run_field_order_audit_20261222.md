# KDAT 8-byte u32 run: field-order audit

Date: 2026-12-22

## Question

A run of valid u32 KIDX values at 8-byte stride cannot by itself distinguish a row that begins with u32 KIDX from a row that ends with u32 KIDX. This audit compares the two u16 values immediately before or after each KIDX value against A/B pairs already known for that same KIDX in the validated u24 and multi-reference FF FF layouts.

## Results

- KDAT reconstructed: 5,702,099 bytes from 2,967 physical records; byte continuity checked from the first physical record at offset 235 (the first 235 bytes are the KDAT preamble).
- Mapped KDAT object intervals: 2,966.
- KIDX values with known A/B pairs from the other layouts: 50588.
- Object-local 8-byte-stride runs with 4+ entries: 35310.
- Candidate KIDX dwords in those runs: 460502.
- Runs without a comparable known pair: 22975.
- Runs with a comparison: 12335.

| Comparison outcome | Runs |
|---|---:|
| Fields before KIDX match better | 45 |
| Fields after KIDX match better | 6914 |
| Tie | 5376 |

Among the comparable runs, the after-KIDX pair is favored much more often than the before-KIDX pair. This supports the known u32 KIDX followed by two u16 fields pattern in many candidate runs, but does not prove every raw run is a sprite reference.

## Conclusion and limits

The cross-check does **not** support a broad third u16/u16/u32 KIDX layout. Only a small minority of runs favor the pair before the KIDX. Those isolated cases remain candidates that could be special layouts or false positives; they require native parser confirmation before promotion.

Runs without a known A/B pair cannot distinguish field order. Repeated KIDX use, coincidental values, and reused positions can also affect the match rates. This audit is not a complete parser for all raw KDAT u32 runs.

## Reproduction

    py pxg_audit_kdat_u32_run_field_order.py

Output: Saidas/pxg_kdat_u32_run_field_order_candidates_20261222.csv (runs where one side matches known pairs better).
