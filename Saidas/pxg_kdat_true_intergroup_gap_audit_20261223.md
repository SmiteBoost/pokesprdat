# KDAT exact inter-group gap audit

Date: 2026-12-23

## Coverage using physical segment boundaries

The decrypted KDAT is 5,702,099 bytes and the object-segment manifest contains 2,966 KIDX object segments. The corrected scanner uses each physical record's own boundaries instead of ending an object at the next global pointer.

- Physical KDAT object segments: **2,966**
- Segments containing accepted groups: **1,188**
- Accepted FF FF group candidates: **21,194**
- First-group prefixes: **1,188**
- Exact inter-group gaps: **20,006**
- Accepted sprite-reference slots: **55,258**
- Rejected invalid-KIDX candidates: **6,050**
- Rejected zero/oversize cardinalities: **9,690**

Every accepted group's reference count is derived from width × height × layers × patternX × patternY × patternZ × phases, and every u32 reference resolves to a valid KIDX entry.

## Most frequent exact inter-group gaps

| Count | Length | Exact bytes |
|---:|---:|---|
| 1,907 | 12 | `00 00 64 00 0e 00 1d 00 81 00 1f 00` |
| 1,491 | 4 | `01 00 0e 00` |
| 1,061 | 4 | `11 00 67 00` |
| 848 | 4 | `11 00 86 00` |
| 795 | 0 | empty |
| 706 | 2 | `0e 00` |
| 668 | 4 | `0d 00 0e 00` |
| 649 | 34 | `05 00 11 00 86 00 90 00 ... Toys ...` |
| 367 | 6 | `01 00 0e 00 86 00` |
| 350 | 4 | `05 00 11 00` |
| 333 | 2 | `11 00` |
| 303 | 2 | `86 00` |
| 288 | 34 | `07 00 11 00 90 00 ... Addons ...` |
| 211 | 8 | `01 00 0e 00 1d 00 81 00` |
| 207 | 6 | `05 00 07 00 11 00` |
| 206 | 8 | `0e 00 19 00 08 00 08 00` |
| 200 | 6 | `05 00 11 00 86 00` |
| 196 | 6 | `0d 00 0e 00 10 00` |
| 165 | 6 | `01 00 0e 00 20 00` |
| 124 | 8 | `0e 00 10 00 1a 00 08 00` |

The exact gaps are heterogeneous. Some contain standard 10.98 attributes, while others carry PXG extension tags and embedded labels.

## Tagged text marker 0x0090

- Candidate records inside all exact gaps: **3,465**
- Printable ASCII payloads: **3,449**
- Records where post-tag value equals text length + 20: **3,440**

Most frequent printable labels across first-group prefixes and inter-group gaps:

| Occurrences | Label |
|---:|---|
| 974 | Furnitures |
| 724 | Toys |
| 553 | Addons |
| 335 | Held Items |
| 201 | Bags |
| 120 | Utilities |
| 113 | Pokemon |
| 98 | Items |
| 66 | Foods |
| 61 | Stones |
| 54 | Books |
| 36 | Outfits |
| 28 | Supplies |
| 27 | Berries |
| 22 | Poke Balls |
| 16 | Students |
| 11 | empty |
| 10 | Essences |

These are category-like metadata values, not ThingType IDs.

## 0x00A4 animation-tail correlation

- Six-byte `A4 00 | u16 | u16` records at the exact end of a gap: **1,369**
- Preceding a group with more than one phase: **1,345**
- Preceding a one-phase group: **24**
- These include **1,194 inter-group gaps**; the remainder are first-group prefixes.

The second u16 frequently resembles an animation interval, but its units and exact relationship to the standard Animator structure remain unproven.

## Critical correction to earlier scans

The previous scanner bounded each pointer interval by the next KIDX pointer globally. That is wrong when the next pointer belongs to a later physical record.

Example: KIDX object 843 starts at local offset 5076 in physical record 842. Its segment ends at local offset 5295, the physical record end. It does not extend to the next global pointer in physical record 844. The earlier scan crossed physical-record boundaries and overcounted group candidates.

The previous totals of 43,321 groups and 113,646 sprite-reference slots are superseded. Correct totals for this physical-segment scan are **21,194 groups and 55,258 reference slots**.

## Remaining interpretation limits

Accepted FF FF candidates are validated by group cardinality and by every u32 reference resolving to a valid sprite KIDX. This still does not prove that every candidate corresponds to a complete final ThingType. Group-to-client-ID/category mapping, PXG extension semantics, A/B placement, animation serialization, and variable-size RGBA sprite layout remain open.

## Reproduction

Run from the repository root:

```powershell
py pxg_audit_kdat_true_intergroup_gaps.py
py pxg_decode_kdat_attribute_prefixes.py
py pxg_audit_kdat_a4_animation_tail.py
```

The scanner reads:
- `Saidas/pxg_kdat_decrypted/things.kdat`
- `Saidas/pxg_kdat_object_segments.csv`
- `Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv`

It writes the corrected group manifest, inter-group summary, and tagged-text CSV under Saidas.
