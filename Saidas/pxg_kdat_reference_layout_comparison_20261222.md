# Cross-format KDAT reference comparison: u24 and FF FF group layouts

Date: 2026-12-22

## Coverage

- u24 layout: **26,579** rows, **9,809** distinct KIDX indices, **597** KDAT objects; flags byte is zero for every row; mapping mismatches in the validated manifest: 0.
- FF FF group layout: **113,646** accepted reference rows, **74,607** distinct KIDX indices, **1,709** KDAT objects.
- KIDX indices present in both formats: **2,609**.
- Combined distinct KIDX coverage: **81,807** of **291,937** mapped sprite KIDX indices.
- Additional unique KIDX indices contributed by the u24 layout: **7,200**.
- KIDX indices absent from both currently validated layouts: **210,130**. This does not prove they are unused; other KDAT reference representations may remain.

## A/B order on overlapping KIDX indices

| Relationship | Distinct KIDX indices |
|---|---:|
| Reversed pair exists, same-order pair absent | 1409 |
| Both same-order and reversed pairs occur | 1144 |
| Same-order only | 0 |
| Neither pair orientation | 56 |

A reversed pair occurs for **2553/2609 (97.85%)** overlapping KIDX indices. There are no same-order-only cases.

Examples:

| KIDX | u24 pair | FF FF group pair |
|---:|---:|---:|
| 39243 | (12,14) | (14,12) |
| 167909 | (1,4) | (4,1) |
| 166325 | (5,4) | (4,5) |
| 171536 | (2,3) | (3,2) |
| 92969 | (12,10) | (10,12) |

This strongly suggests that the two layouts store related A/B metadata in opposite order for many shared KIDX references. It does not prove all pairs are coordinates or that every use of the same KIDX should have one global position: some KIDX indices occur in several objects/groups with different pairs.

## A/B value domains

- u24 layout A/B values: 1..64 in the current 26,579-row manifest.
- FF FF group layout A/B values: 0..31 in the current 113,646-row flattened manifest.

The different domains suggest the two parsers/structures may encode related but not identical coordinate systems, scale conventions or anchor semantics. Keep the raw fields and their layout-specific order; do not normalize one to the other yet.

## Artifacts

- pxg_compare_kdat_reference_layouts.py (rebuilds the cross-format audit)
- Saidas/pxg_kdat_reference_layout_overlap_20261222.csv (one row per overlapping KIDX index)
- Saidas/pxg_kdat_reference_layout_comparison_20261222.md (this report)

Run:

    py pxg_compare_kdat_reference_layouts.py

Input files are the validated u24 reference manifest and the six split FF FF group-reference CSV parts.
