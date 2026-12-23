# Accepted KDAT references pointing into outer SPR headers

Date: 2026-12-22

## Counts

- Accepted KDAT reference rows pointing into an outer SPR header: **286**.
- Distinct KIDX indices represented: **225**.
- Distinct KDAT objects containing at least one such row: **123**.
- The 286 rows are **0.252%** of the 113,646 accepted KDAT references.
- Their deltas cover every header byte offset from -8 through -1.
- The full map has 639 distinct KIDX entries in outer headers; 225 appear in accepted frame-group references, leaving 414 absent from this accepted-group manifest.

## Delta distribution

| Delta from payload start | Rows |
|---:|---:|
| -8 | 24 |
| -7 | 52 |
| -6 | 37 |
| -5 | 16 |
| -4 | 38 |
| -3 | 42 |
| -2 | 39 |
| -1 | 38 |

## Group type and common A/B pairs

- Single-reference rows: **133**.
- Multi-reference rows: **153**.

| A | B | Rows |
|---:|---:|---:|
| 0 | 0 | 88 |
| 0 | 15 | 12 |
| 0 | 14 | 9 |
| 12 | 0 | 6 |
| 2 | 2 | 5 |
| 6 | 10 | 5 |
| 8 | 0 | 5 |
| 8 | 11 | 4 |
| 0 | 1 | 4 |
| 9 | 9 | 4 |
| 0 | 5 | 4 |
| 14 | 0 | 4 |
| 10 | 1 | 4 |
| 3 | 2 | 3 |
| 0 | 9 | 3 |

## Objects with the most header references

| Object | Rows |
|---:|---:|
| 2850 | 16 |
| 2858 | 13 |
| 149 | 9 |
| 1236 | 9 |
| 2851 | 8 |
| 2856 | 8 |
| 776 | 5 |
| 124 | 4 |
| 244 | 4 |
| 374 | 4 |
| 478 | 4 |
| 535 | 4 |
| 720 | 4 |
| 772 | 4 |
| 1451 | 4 |
| 1537 | 4 |
| 2852 | 4 |
| 74 | 3 |
| 714 | 3 |
| 787 | 3 |

## Interpretation

These rows are structurally valid KDAT group references because each lies inside a group whose descriptor cardinality is exact and whose u32 KIDX references resolve in the index table. Their mapped absolute offsets fall inside the 8-byte outer SPR header rather than the compressed payload.

The header bytes encode the encrypted width, height and compressed-size fields. A negative payload delta must therefore not be passed to zlib as though it were a compressed-data offset. It is not yet known whether these entries are special header references, a variant of the client pointer convention, or a side effect of how the KIDX table is interpreted. Preserve them as a separate class; do not silently discard them or reinterpret them as payload bytes.

Reproduction: run pxg_export_kdat_kidx_reference_usage.py and filter parent_pointer_range=OUTER_HEADER, or run pxg_audit_kidx_pointer_ranges.py for the global parent map.

CSV: Saidas/pxg_kdat_outer_header_reference_rows_20261222.csv contains all 286 accepted references and their owning KDAT object/group, A/B fields, parent dimensions and negative delta.
