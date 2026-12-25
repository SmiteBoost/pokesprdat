# Item 383: low-KIDX KDAT object and sprite-parent candidates

Date: 2026-12-25

## Scope

Native Item ThingType 383 has nine direct low-KIDX frame references, 171..179. The exact native frame vector was already matched 18/18, in order, to parser sequence 284 / group 0. This report examines the nine referenced KDAT object segments for additional accepted FF FF framed groups and high-range KIDX values.

Important: the structural parser accepts only complete FF FF groups whose dimensions, cardinality and KIDX/A/B values pass the scanner's bounds. It does not prove that the native client recursively expands every low KIDX reference in this way.

## Direct objects

| Object | Segment bytes | Length | Accepted groups | Low refs | High KIDX candidates | Unique high KIDX | Segment label sample |
|---:|---:|---:|---:|---:|---:|---:|---|
| 171 | [297392,299313) | 1921 | 42 | 1 | 48 | 44 | — |
| 172 | [299486,301377) | 1891 | 38 | 1 | 97 | 63 | — |
| 173 | [301377,301486) | 109 | 1 | 0 | 1 | 1 | — |
| 174 | [303174,303273) | 99 | 2 | 0 | 2 | 2 | — |
| 175 | [304970,305061) | 91 | 0 | 0 | 0 | 0 | Furnitures |
| 176 | [306748,306899) | 151 | 2 | 0 | 10 | 10 | Bags / Addons |
| 177 | [308632,310545) | 1913 | 61 | 20 | 65 | 51 | Pokemon |
| 178 | [310545,310782) | 237 | 6 | 3 | 3 | 3 | Pokemon |
| 179 | [312413,312498) | 85 | 2 | 0 | 2 | 2 | — |

Totals at depth 0: 155 accepted groups, 228 high-range candidate occurrences, 176 unique high KIDX values.

## Low-KIDX child references

The accepted framed groups also contain 25 low-reference occurrences and 8 distinct child objects. The edges from the nine direct roots are:

| Source object | Child object | Occurrences | Group indexes | A/B observed |
|---:|---:|---:|---|---|
| 171 | 1690 | 1 | 11 | 4/6 |
| 172 | 404 | 1 | 15 | 0/0 |
| 177 | 1878 | 3 | 47, 50, 51 | 8/9 |
| 177 | 0 | 1 | 52 | 0/0 |
| 177 | 1217 | 16 | 53–60 (two references per group) | 4/4 |
| 178 | 1480 | 1 | 2 | 15/18 |
| 178 | 1182 | 1 | 3 | 0/0 |
| 178 | 1695 | 1 | 4 | 9/9 |

The resulting Item 383 closure contains 17 objects: the 9 direct roots plus 8 depth-1 children. All 17 have a resolved physical segment; the accepted-group graph is acyclic with maximum depth 1 for this root set. The child objects do not add further low-reference edges in this bounded scan.

## Shared root objects across Item ThingTypes

The parser-root reference export shows the exact same nine low object IDs, 171..179, for five Item ThingTypes: 354, 355, 383, 385 and 392. Each item has one parser group whose low-reference set contains all nine objects.

This is a meaningful grouping observation: Item 383 is not the only native Item ThingType tied to these same KDAT object segments. It may help identify a shared family or composition template, but the item names/semantics are not inferred from the IDs or string samples.

## High-range sprite-parent candidates

The initial candidate scan found 228 high-range KIDX occurrences inside the nine direct objects. All 228 KIDX values have entries in the all-shard KIDX-to-native-parent map, covering 176 unique KIDX values and 140 unique native outer SPR parent IDs.

The corrected physical KDAT reference export contains 211 rows for objects 171..179, 173 unique KIDX values and 139 unique native outer parent IDs. This is a strict subset of the 228 accepted-group candidates: it must not be confused with total all-shard map coverage. The 17-occurrence / 3-unique-KIDX discrepancy is now tracked separately by the automated audit.

These are native outer SPR parent IDs, not final Redemption SPR IDs. The A/B values remain associated tuple fields; this report does not claim that their exact pixel placement or selection semantics have been proven.

## Automation

Reproduction:

    py pxg_audit_item383_low_object_sprite_candidates.py --self-test
    py pxg_audit_item383_low_object_sprite_candidates.py

The tool emits:
- summary.json
- objects.csv
- accepted_groups.csv
- sprite_candidate_references.csv
- report.md

The CI workflow runs the self-test, builds the report from decrypted KDAT and the all-shard SPR map, and publishes artifact pxg-item383-low-object-sprite-candidates. The current implementation distinguishes parent-map matches from physical-export coverage, including separate missing-KIDX lists for root and child objects.

## Interpretation limits and next work

1. Determine from native code/runtime traces whether Item frames recursively expand low KDAT object references or whether these nested groups serve another role.
2. Compare the five Item ThingTypes sharing 171..179 to find which native IDs use identical group dimensions and frame ordering.
3. Recover native sprite payload decoding and A/B placement before producing pixels.
4. Keep native parent IDs separate from final Redemption SPR IDs and keep native ThingType IDs separate from NewServerId.

No production DAT, SPR or production crosswalk has been modified.
