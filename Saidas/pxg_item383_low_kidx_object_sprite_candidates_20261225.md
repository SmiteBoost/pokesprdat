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

Totals at depth 0: 154 accepted groups, 228 high-range candidate occurrences, 176 unique high KIDX values.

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


## Three candidate KIDX values absent from the corrected physical-reference export

The automated run distinguishes all-shard parent-map coverage from presence in the corrected physical-reference CSV:

- All 228/228 high-range candidate occurrences have an all-shard KIDX-to-native-parent mapping.
- The 228 occurrences cover 176 unique KIDX values and 140 unique native outer parent IDs.
- The physical-reference export filtered strictly to source objects 171..179 contains 211 rows, 173 unique KIDX values and 139 unique native parent IDs.
- 17 candidate occurrences (three KIDX values) are not represented in that physical-reference export. They are nevertheless resolved by the all-shard map:

| KIDX | Occurrences | Source object/group(s) | A/B | Native parent | Parent dimensions | Compressed size | Delta |
|---:|---:|---|---|---:|---|---:|---:|
| 7734 | 1 | object 172 / group 15 at 300449 | 9/6 | 7732 | 32×32 | 3017 | 2800 |
| 7916 | 8 | object 177 / groups 53–60 | 0/0 | 7915 | 32×32 | 2492 | 99 |
| 7917 | 8 | object 177 / groups 53–60 | 0/0 | 7916 | 32×32 | 1187 | 219 |

All three parent entries are in shard 0 and have `COMPRESSED_PAYLOAD` pointer ranges. The broader all-export lookup returns 226 rows across the distinct 176 candidate KIDX values, because the same KIDX values may appear in other physical objects too; this is not the same metric as the 211 rows filtered to source object IDs 171..179.

This narrows the reconciliation work to one occurrence in object172 and two repeated 8-group streams in object177. It does not justify treating the missing physical-reference rows as missing sprites: the KIDX parent map resolves all three. Their KDAT ownership/export discrepancy still needs explanation.

## Shared Item family

Five Item ThingTypes share the same nine low-object references, all with A/B = 0/0. Their parser group offsets are:

| Native Item ThingType ID | Parser sequence | Group offset | Low KDAT objects |
|---:|---:|---:|---|
| 354 | 255 | 9928 | 171–179 |
| 355 | 256 | 10021 | 171–179 |
| 383 | 284 | 11217 | 171–179 |
| 385 | 286 | 11419 | 171–179 |
| 392 | 293 | 11766 | 171–179 |

The shared object set is useful for comparing the same composition across related Items, but the native Item IDs still are not a verified `NewServerId` mapping.

## CI audit result

Workflow `51745215926` executed the self-test, built the audit and uploaded artifact `17832692267` (`pxg-item383-low-object-sprite-candidates`). All three Item 383 low-object steps completed successfully. The artifact summary is `PASS`: 17 objects resolved, graph acyclic, 178 accepted groups across the closure, 25 low-reference occurrences, 343 high-range candidate occurrences across root plus depth-1 child objects, and zero KIDX values without an all-shard parent-map entry.

The run was still executing later unrelated workflow steps when inspected; the Item 383 audit itself had completed and its artifact was published.


## Low-KIDX child edges with exact KDAT group offsets

The recursive closure artifact for the same Item383 root set records 25 direct low-reference occurrences. The 20 low references in object177 are concentrated in the following groups:

| Source object | Group | KDAT offset | Child object | A | B | Group layout |
|---:|---:|---:|---:|---:|---:|---|
| 171 | 11 | 298329 | 1690 | 4 | 6 | 1 ref |
| 172 | 15 | 300449 | 404 | 0 | 0 | 2 refs total; one high candidate |
| 177 | 47 | 309820 | 1878 | 8 | 9 | 1 ref |
| 177 | 50 | 310007 | 1878 | 8 | 9 | 1 ref |
| 177 | 51 | 310059 | 1878 | 8 | 9 | 1 ref |
| 177 | 52 | 310111 | 0 | 0 | 0 | 1 ref |
| 178 | 2 | 310621 | 1480 | 15 | 18 | 1 ref |
| 178 | 3 | 310642 | 1182 | 0 | 0 | 1 ref |
| 178 | 4 | 310665 | 1695 | 9 | 9 | 1 ref |

The remaining 16 low-reference occurrences come from object177 groups53–60: each of those eight groups contains two separate references to child object1217, both with raw A/B=4/4. Each group also contains two high-range references described below.

## Repeated layered pattern in object177 groups53–60

This is the clearest recurring nested structure found so far:

| Property | Value |
|---|---:|
| Number of groups | 8 (indexes 53–60) |
| Canvas | 1×1 |
| Layers | 2 |
| Pattern | 1×1×1 |
| Phases | 2 |
| Total frame references per group | 4 |
| Low object references per group | 2 → KDAT object1217 |
| High SPR-parent candidates per group | 2 |

Across all eight groups:
- There are 16 low edges to object1217, each A/B=4/4.
- There are 8 occurrences of high KIDX7916, A/B=0/0, resolving to native parent7915.
- There are 8 occurrences of high KIDX7917, A/B=0/0, resolving to native parent7916.
- Object1217 itself has 7 accepted groups and 98 high-range candidate occurrences in the structural scan.

This repeated 2-layer/2-phase shape is strong evidence of a structured composition/animation block in the KDAT data. However, the parser audit is structural: it does not establish whether the native renderer recursively traverses both references to object1217, whether the two high references are separate output layers, or the exact temporal order of the four tuples. A runtime renderer trace is still required before reconstructing the final pixels.

## Additional automation outputs

The low-object candidate tool was extended to publish:
- `low_object_reference_edges.csv`: every low-KIDX edge with source object, group index, byte offset, child ID, raw A/B and group dimensions.
- `root_group_shape_distribution.csv`: counts of root-group layouts by dimensions, layer/pattern/phase counts and low/high reference counts.
- `summary.json.object_177_repeated_composition_pattern`: explicit acceptance result for all eight matching groups.

The structural motif is part of the CI PASS condition, rather than a manually copied observation. Scanner/audit update commit: `07694b4cacb684362aa2388b3d7fb086a377770d`; workflow result pending inspection.


## Distribution of accepted group layouts in the nine direct objects

The automated shape audit (workflow `51807558454`, artifact `17857006791`) counted 154 accepted groups in the nine direct objects. The 12 distinct structural signatures are:

| Canvas | Layers | Pattern X×Y×Z | Phases | References | Low refs | High refs | Groups |
|---|---:|---|---:|---:|---:|---:|---:|
| 1×1 | 1 | 1×1×1 | 1 | 1 | 0 | 1 | 113 |
| 1×1 | 1 | 1×1×1 | 1 | 1 | 1 | 0 | 8 |
| 1×1 | 1 | 1×1×1 | 2 | 2 | 0 | 2 | 1 |
| 1×1 | 1 | 1×1×1 | 4 | 4 | 0 | 4 | 8 |
| 1×1 | 1 | 1×2×1 | 1 | 2 | 0 | 2 | 5 |
| 1×1 | 1 | 1×2×1 | 4 | 8 | 0 | 8 | 2 |
| 1×1 | 1 | 2×1×1 | 1 | 2 | 0 | 2 | 3 |
| 1×1 | 1 | 2×1×1 | 4 | 8 | 0 | 8 | 2 |
| 1×1 | 1 | 2×2×1 | 1 | 4 | 0 | 4 | 2 |
| 1×1 | 1 | 4×2×1 | 1 | 8 | 0 | 8 | 1 |
| 1×1 | 2 | 1×1×1 | 1 | 2 | 1 | 1 | 1 |
| 1×1 | 2 | 1×1×1 | 2 | 4 | 2 | 2 | 8 |

This distribution confirms that these KDAT segments contain more than a flat list of individual sprites: they mix singleton references, pattern grids, multi-phase groups and multi-layer/multi-phase groups. It still does not tell us which structural groups the native renderer traverses for a given Item.

The new audit output includes `low_object_reference_edges.csv` and `root_group_shape_distribution.csv`. CI steps for the expanded audit completed with PASS in run `51807558454`; artifact `17857006791`. The original-reference-order extension is a separate follow-up and remains pending.


## Original reference order recovered for object177 groups53–60

The latest parser extension now retains each tuple's original index inside the accepted group, merging low and high namespaces into `group_reference_order.csv`. This removes the prior information loss caused by the graph tool storing low/high references separately.

Workflow `51807890893` completed successfully and published artifact `17857596564` (`pxg-item383-low-object-sprite-candidates`). The report's eight-group validation is PASS and the artifact preserves 368 reference rows across the 17-object closure.

For each of object177 groups53–60, the exact parser tuple order is:

| Original index | Namespace | KIDX | Native parent | A | B |
|---:|---|---:|---:|---:|---:|
| 0 | low KDAT object | 1217 | — | 4 | 4 |
| 1 | high SPR candidate | 7916 | 7915 | 0 | 0 |
| 2 | low KDAT object | 1217 | — | 4 | 4 |
| 3 | high SPR candidate | 7917 | 7916 | 0 | 0 |

The exact four-tuple sequence is identical in all eight groups:
`[(1217,4,4), (7916,0,0), (1217,4,4), (7917,0,0)]`.

Given the already validated phase-fastest index formula, a 2-layer/2-phase group is indexed as layer0/phase0, layer0/phase1, layer1/phase0, layer1/phase1. This maps the original positions to:
- Layer 0: low KDAT object1217 at phase0; high KIDX7916/native parent7915 at phase1.
- Layer 1: low KDAT object1217 at phase0; high KIDX7917/native parent7916 at phase1.

This is an exact index/layout interpretation, not proof of runtime drawing order or animation semantics. The two low references may be nested components or references to another KDAT structure; the native renderer must still be traced to determine whether/how it resolves them. Do not render them as final layers just from parser order.

The parser low/high split now retains `reference_index` and `all_refs` via parser commit `c31ace42eeaa66044979810e9d54c36f218c09f2`; the ordered export is generated by candidate audit commit `3877fab173a99698a27715a86e480101e3ade939`. CI PASS: workflow `51807890893`, artifact `17857596564`.


## Physical-reference export omission explained by mixed low/high groups

A code-path audit of `pxg_export_corrected_kdat_sprite_refs.py` explains the three KIDX values that appear in the accepted-group candidate scan and all-shard parent map but have no row in the corrected physical-reference CSV.

In `main()`, each candidate group's 8-byte references are accumulated in `entries`. For every tuple, the exporter calls `parents.get(kidx)`; if any tuple has no parent-map entry, it sets `valid = False` and rejects the **entire group** before emitting any `reference_rows`. The all-shard parent map intentionally contains high SPR KIDX entries (the low object namespace is not an outer SPR parent map), so a mixed group containing both a low KDAT object reference and high SPR references is rejected as a whole.

This matches all three previously reported discrepancies:

| KIDX omitted from physical CSV | Source group | Mixed tuple evidence |
|---:|---|---|
| 7734 | object172 / group15 | low object404 plus high KIDX7734 |
| 7916 | object177 / groups53–60 | each group has low object1217 at original indexes 0 and 2, plus high KIDX7916 at index 1 |
| 7917 | object177 / groups53–60 | each group has low object1217 at original indexes 0 and 2, plus high KIDX7917 at index 3 |

For object177 groups53–60, the exact original tuple order is already independently preserved in `group_reference_order.csv` and documented above. Thus the missing physical rows are explained by group-level rejection, not by absent KIDX-to-parent mappings or proof of missing sprite payloads.

### Consequence and safe follow-up

- Do not classify KIDX7734/7916/7917 as missing sprite assets.
- Do not weaken the existing physical export's global totals or silently change its acceptance semantics.
- A future corrected export should parse and validate the complete group first, preserve all tuples in original order, then route low KIDX tuples to a KDAT-object edge output and high KIDX tuples to the physical SPR-reference output. Group acceptance must not depend on every tuple being a high SPR KIDX.
- Add a regression fixture for a mixed group such as `[(404,0,0), (7734,9,6)]` and the four-reference object177 pattern before changing production export behavior.

This is a static explanation from the exporter's control flow plus the already validated parser tuples and all-shard parent map. It does not establish native runtime traversal or final pixel composition.


## Mixed low/high KDAT group router test corrected and passing

The first CI run of the new ordered low/high router, workflow `51808747945`, failed its self-test because the synthetic parent fixture for KIDX 7734 used native parent ID 7733. The committed all-shard map shows KIDX7734 at shard0/ordinal7731; with the validated shard prefix this resolves to native parent7732. The other fixtures are KIDX7916→parent7915 (shard0/ordinal7914) and KIDX7917→parent7916 (shard0/ordinal7915).

Corrected fixture commit: `9c4dc8273ea05ae58b1d89628e84f20e70ecbb88`.
CI: workflow `51809199514`; the exact step `Run mixed KDAT low/high reference routing self-test` completed with PASS.

The router preserves original tuple order, dispatches low KIDX below 2967 to KDAT object edges, requires high KIDX to resolve through the validated all-shard parent map, and fails closed for an unmapped high KIDX. This is a helper/test primitive; the production physical-reference exporter was not replaced.


## Child object 1217: seven 14-phase sprite-reference groups

The preserved `group_reference_order.csv` from CI artifact `17857596564` reveals a strong second-level pattern in KDAT child object 1217. This is the object referenced twice in each of object177 groups53–60.

Object 1217's physical KDAT segment is `[2507162,2508312)`, 1,150 bytes. It contains exactly seven accepted framed groups. Every group has canvas `1×1`, one layer, pattern `1×1×1`, 14 phases, and 14 references. All 98 references are high-range sprite KIDX values, all unique, all A/B=`0/0`, and all map to `32×32` native outer SPR parents in shard 30.

| Group | KDAT offset | Phase count / refs | KIDX range | Unique native parent IDs |
|---:|---:|---:|---:|---:|
| 0 | 2,507,266 | 14 / 14 | 218506–218519 | 9 |
| 1 | 2,507,405 | 14 / 14 | 218520–218533 | 10 |
| 2 | 2,507,544 | 14 / 14 | 218534–218547 | 10 |
| 3 | 2,507,683 | 14 / 14 | 218548–218561 | 14 |
| 4 | 2,507,816 | 14 / 14 | 218562–218575 | 11 |
| 5 | 2,507,949 | 14 / 14 | 218576–218589 | 13 |
| 6 | 2,508,082 | 14 / 14 | 218590–218603 | 12 |

Totals: 7 groups × 14 references = 98 distinct KIDXs (`218506..218603`), 78 distinct native outer SPR parent IDs. The repeated parent IDs are expected from multiple KIDX positions located in the same compressed outer SPR record; they are not duplicate KIDX values.

### Connection to the Item 383 root

Object 1217 is reached at depth 1 through object 177 groups53–60. Each of those eight root groups contains two object1217 references at original tuple indexes 0 and 2, each A/B=`4/4`, interleaved with high KIDX 7916 and 7917 at indexes 1 and 3. The nested object1217 itself has only high KIDX refs and no further low-object edges in the accepted-group scan.

This gives a structural candidate chain:

    Item 383 -> low objects 171..179 -> object 177 groups53..60 -> object 1217 -> 7 groups of 14 high KIDX frame candidates

The 14-phase descriptors suggest phase-indexed frame sequences, but this is still a KDAT structure observation. It does not prove whether the native client traverses object1217 recursively, whether all seven groups are used by Item383, or whether the 14 phases are played as a conventional timed animation. Those behaviors require a category-0 runtime renderer trace.

### Reproduction evidence

- Source file inside CI artifact: `group_reference_order.csv` in `17857596564`.
- Object 1217 row in `objects.csv`: segment `[2507162,2508312)`, 7 groups, 0 low refs, 98 high candidates.
- All 98 high KIDX rows in `sprite_candidate_references.csv` resolve via the all-shard map; parent dimensions are all `32×32`; shard set is `{30}`.
- This analysis does not convert native parent IDs into Redemption SPR IDs and does not decode pixels.


## Object 1217: KIDX-to-parent mapping is one-to-many

Although all 98 KIDX values are unique, they resolve to only 78 distinct native outer SPR parent IDs. The multiplicity distribution is exact:

| KIDX entries per native parent | Number of parent IDs |
|---:|---:|
| 1 | 58 |
| 2 | 20 |

All 98 entries point inside `COMPRESSED_PAYLOAD`, and every recorded `parent_delta` is inside the corresponding compressed record (`19..2814` against record sizes `2267..2843`). The 20 repeated-parent pairs have distinct payload deltas, so one outer native SPR record can expose two separate KIDX-addressable inner payload positions.

Examples:

| Native parent | KIDX | Payload delta | Compressed size |
|---:|---:|---:|---:|
| 218475 | 218506 | 35 | 2691 |
| 218475 | 218507 | 2456 | 2691 |
| 218478 | 218509 | 33 | 2843 |
| 218478 | 218510 | 2814 | 2843 |
| 218516 | 218547 | 201 | 2651 |
| 218516 | 218548 | 2630 | 2651 |

The last pair crosses the boundary between object1217 groups 2 and 3. This is evidence that `KIDX -> native outer SPR parent` is not a one-to-one mapping: KIDX is an inner payload locator within a larger compressed SPR record. A final Redemption sprite ID must therefore not be assigned by simply copying the outer parent ID.

The audit script now validates the 58/20 multiplicity histogram, payload-range bounds, and distinct deltas for the duplicate-parent pairs. CI self-test covers a synthetic object1217 set including a cross-group shared parent; wait for the workflow generated by the latest script commit before treating the automated extension as PASS.


## CI validation of the object 1217 phase-group and parent-offset audit

The strengthened object1217 audit completed successfully in Python workflow `51810296617`. The exact steps `Run Item 383 low-object sprite candidate self-test`, `Build Item 383 low-object sprite candidate audit`, and `Upload Item 383 low-object sprite candidate audit` all completed with success.

- Artifact: `17857967533` (`pxg-item383-low-object-sprite-candidates`).
- `summary.json.status`: `PASS`.
- Object1217 groups: 7/7, each 14 references; total 98 unique KIDXs.
- All references: mapped; all parents 32×32, shard30, `COMPRESSED_PAYLOAD`; A/B=0/0.
- Parent multiplicity: 58 single-KIDX parents and 20 dual-KIDX parents; 78 unique parents total.
- All 20 dual-KIDX pairs have distinct payload deltas, each inside its parent compressed record.

The new output is now machine-checked rather than only transcribed from the earlier ordered reference CSV. The CI confirms the KIDX-to-parent multiplicity/offset pattern, but does not decode the compressed bytes or prove native recursive traversal.
