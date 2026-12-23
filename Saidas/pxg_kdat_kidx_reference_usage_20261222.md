# Flattened KDAT-to-KIDX reference usage

Date: 2026-12-22

Generated using the accepted group grammar in `pxg_scan_kdat_frame_groups.py`, with each individual KDAT reference emitted as a separate CSV row.

- Physical KDAT records: **2967**.
- Reconstructed KDAT bytes: **5702099**.
- KDAT object pointer intervals: **2966**.
- Accepted groups: **43321**.
- Flattened references: **113646**.
- Objects containing accepted groups: **1709**.
- Distinct KIDX indices used by accepted groups: **74607**.
- KIDX mapping entries absent from accepted groups: **217330**.
- KIDX indices referenced multiple times: **12910**.
- Candidate markers rejected because of invalid references: **12893**.
- Candidate markers with invalid/too-large cardinality: **18386**.

## Files

- `Saidas/pxg_kdat_kidx_reference_usage_part01.csv`: 20000 rows, 2,310,467 characters.
- `Saidas/pxg_kdat_kidx_reference_usage_part02.csv`: 20000 rows, 2,379,789 characters.
- `Saidas/pxg_kdat_kidx_reference_usage_part03.csv`: 20000 rows, 2,419,794 characters.
- `Saidas/pxg_kdat_kidx_reference_usage_part04.csv`: 20000 rows, 2,472,064 characters.
- `Saidas/pxg_kdat_kidx_reference_usage_part05.csv`: 20000 rows, 2,482,645 characters.
- `Saidas/pxg_kdat_kidx_reference_usage_part06.csv`: 13646 rows, 1,721,420 characters.

Each row contains the object index/label, group descriptor, reference ordinal, KIDX index, its two associated values, the exact KDAT byte location, and the mapped SPR parent including the KIDX delta and pointer-range category.

## Example: object 838 / parent shard 27 record 8738

Object 838 has 50 accepted groups and 52 accepted references (49 single-reference groups and one group with three references). In the five-KIDX parent 27:8738, only KIDX 204585 and 204586 appear as accepted group references in object 838, at deltas 151 and 120. The apparent KIDX 204587, 204589 and 204590 byte patterns each overlap the final descriptor byte of rejected `FF FF` candidates (phase values 43, 45 and 46); they are not in accepted reference entries. This is an example of why raw four-byte searches must not be treated as reference validation.

## Interpretation boundary

KIDX indices absent from these accepted groups are not automatically unused by the client; they may be referenced by another KDAT structure not yet parsed. Similarly, a KIDX pointer inside a compressed parent payload is not proven to be a standalone zlib stream or RGBA byte offset.
## Reproduction script

Run from the repository root:

    py pxg_export_kdat_kidx_reference_usage.py

The script reads the KDAT physical-record JSONL dump, KDAT object pointer map and all-shards KIDX mapping. It reconstructs the 5,702,099-byte KDAT buffer, applies the strict frame-group validation grammar, and rewrites the numbered CSV parts in 20,000-row chunks. It also rewrites this report with fresh counts. The default expected baseline is 43,321 groups, 113,646 references, 1,709 objects and 74,607 distinct KIDX indices used.