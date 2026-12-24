# Attempt-2 ThingType frame-group KIDX namespace audit

Date: 2026-12-23
Repository: `SmiteBoost/pokesprdat`
Capture: `Saidas/pxg_thingtype_parser_kdat_join_attempt2.jsonl`

## Executive result

A byte-level scan of all 4,687 exact native parser-consumed intervals finds **3,080 structurally valid frame groups**. Their 8-byte references consistently parse as:

```
u32 KIDX | u16 A | u16 B
```

The KIDX field has two observed namespaces:

- **Low KIDX 0..2966**: first KIDX namespace, whose entries point to KDAT offsets/object segments.
- **High KIDX 2967..294903**: SPR-parent namespace, resolved by the existing KIDX-to-SPR parent map.

The two namespaces can appear in the same frame group. This is a structural result; the semantic meaning of a low KDAT-object reference and how the native renderer expands it remain unresolved.

## Counts

| Group classification | Parser intervals |
|---|---:|
| Low-KIDX-only groups | 1,218 |
| High-KIDX-only groups | 1,840 |
| Mixed low + high KIDX groups | 22 |
| No structurally accepted group found | 1,607 |
| **Total parser intervals** | **4,687** |

Accepted group references:

| Reference namespace | Tuple references | Distinct KIDX values |
|---|---:|---:|
| Low KDAT-object KIDX | 2,713 | 1,568 |
| High SPR-parent KIDX | 6,454 | 4,260 |

Of the 2,713 low-KIDX tuple references, **2,712** point to an object index present in the current 2,966-row KDAT object-segment manifest; **one** points to an index absent from that manifest. The low values observed span 0..2965. High values observed span 2982..292923. All accepted tuples in this capture have A/B values within 0..31; observed A values span 0..27, and observed B values include 0..27 plus 29.

The sole missing low target is **KIDX 2**. The segment manifest contains indices 0..2966 except 2 (2,966 rows total). The KIDX pointer map row for `kidx_index=2` has `decoded_offset=4` but no `kdat_record_index`, record offset or segment. Item 100's low references are KIDX 1..16 and it has exactly one unresolved target, consistent with that KIDX 2 hole. This suggests a reserved/empty/header-alias pointer, but its runtime meaning is not proven.

Do not confuse KIDX index 2 with physical KDAT record ordinal 2: `kdat_records.csv` row `index=2` is the separate `Stones` record at offsets 235..1131. The pointer-map KIDX namespace and physical record ordinal are distinct.

The 1,607 intervals without an accepted group are not automatically malformed: some may be attribute-only Things, opaque records, or groups not recognized by this conservative marker/cardinality scan.

## Cross-tab against the existing parser-to-segment status

| Existing segment status | Low only | High only | Mixed | No group | Total |
|---|---:|---:|---:|---:|---:|
| `unique_full_containment` | 554 | 988 | 6 | 788 | 2,336 |
| `partial_overlap` | 37 | 106 | 4 | 46 | 193 |
| `outside_known_segments` | 627 | 746 | 12 | 773 | 2,158 |
| **Total** | **1,218** | **1,840** | **22** | **1,607** | **4,687** |

This explains why the segment crosswalk alone is not a sprite-reference manifest: a parser interval can be strictly mapped to a KDAT object segment and still contain a low-KIDX-only group or no accepted group. The 2,336 strict object-to-ThingType mappings remain valid as object ownership evidence, but they do not imply that each mapped ThingType directly contains a high SPR-parent reference.

## High KIDX parent-map coverage

The complete `Saidas/pxg_kidx_all_shards_analysis/summary.json` reports 294,904 total KIDX entries, with the high namespace spanning 2967..294903: 291,937 matched entries and zero unmatched entries across all 45 SPR shards. Thus, high-range values in this interval have a corresponding outer SPR parent in the full map. This validates the namespace boundary and parent-map coverage; it does not by itself prove every heuristic FF FF candidate group is a final DAT group.

## Byte-level examples

### Item 100 — low-KIDX-only group

Item 100 consumes KDAT bytes `[308,459)`. Its group descriptor is:

- `FF FF` marker
- `01 01 01 04 04 01 01`
- 16 reference tuples

The 16 tuples are KIDX 1 through 16, each with A=0 and B=0. For example:
- `01 00 00 00 00 00 00 00` → KIDX 1, A=0, B=0
- `10 00 00 00 00 00 00 00` → KIDX 16, A=0, B=0

These are low KDAT-object KIDX values, not direct SPR-parent indices.

### Item 110 — low KIDX 82

Item 110 contains `52 00 00 00 01 00 00 00`, which decodes to KIDX 82, A=1, B=0. KDAT object 82 resolves through the segment manifest to record index 81, absolute interval `[175190,175289)`. The target object's internal semantics are not yet decoded.

### Item 105 — direct high SPR-parent KIDX

Item 105 contains one high KIDX tuple: KIDX 270248, A=4, B=8. This is in the high SPR-parent namespace.

### Item 383 — mixed two-layer group

Item 383 has descriptor dimensions/pattern values `1 x 1 x 2 x 3 x 3 x 1 x 1`, giving 18 reference tuples. The tuples alternate between:
- low KDAT-object KIDX values 171, 172, 173, ... with A/B=0/0;
- high SPR-parent KIDX 200950 with A/B=0/1.

This is consistent with a two-layer group combining KDAT-object references and direct SPR-parent references. The layer ordering and low-object expansion semantics still need native confirmation.

## Interpretation and safeguards

1. Do not treat low KIDX values as SPR IDs. They address the KDAT object-pointer namespace.
2. Do not discard low KIDX/A/B tuples. They are part of the native ThingType frame-group payload and may refer to reusable KDAT resources.
3. Do not recursively expand low KIDX values into high SPR references until the native consumer's lookup/recursion behavior is confirmed.
4. Preserve high KIDX/A/B tuples as direct SPR-parent references; these are the entries covered by the corrected 55,258-row framed-group sprite-reference export.
5. Keep the 1,607 no-group intervals separate; this scan does not prove they have no visual content.
6. Keep the existing 2,336 strict KDAT-segment-to-Item-ID assignments unchanged. Namespace classification is not a replacement for object ownership proof.

## Recursive graph result and next step

The recursive audit is now implemented in `pxg_audit_low_kidx_object_graph.py`; see `Saidas/pxg_low_kidx_object_graph_audit_20261223.md`. Starting from the direct low-KIDX references, it expands 1,697 nodes: 1,696 resolve to KDAT object segments and KIDX 2 remains the only unresolved node. The candidate graph has 1,229 unique object-to-object edges, 129 recursively discovered nodes, no cycles under the accepted-group validator, and maximum traversal depth 4.

Inside that closure, 10,371 groups were accepted; 613 objects contain high SPR-parent references, 199 contain further low-KIDX references, and KIDX 0 has the largest fan-in (134) despite having no accepted group. Treat KIDX 0 as a high-sharing/empty candidate, not a confirmed null sentinel.

The group scanner now exports every raw 8-byte tuple to `thingtype_group_kidx_references.csv`. The direct graph analyzer emits source-object → low-target edges only when the parser source maps to exactly one segment with `unique_full_containment`; ambiguous or partial source ranges are preserved as unresolved, not converted into edges. The CI reachability step combines these direct edges with the recursively scanned object edges before joining reachable objects to the high-KIDX sprite-reference manifest.

This graph remains structural evidence, not proof that the native client recursively expands low KIDX references in this exact way. Correlate it with the native consumer before flattening. Prioritize Item 383's mixed low/high group, KIDX 171 (42 groups, 48 high refs and one further low ref), KIDX 0, and KIDX 2. Keep A/B attached to each edge; do not generate production DAT sprite arrays from reachability alone.

## Reproduction basis

The counts were computed by scanning each parser interval from `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv` in the decrypted KDAT byte stream, accepting a group only when its marker, descriptor cardinality, complete 8-byte tuple array, KIDX range (0..294903), and A/B bounds (0..31) all validate. Low-index resolution was checked against `Saidas/pxg_kdat_object_segments.csv`.


## Native parser confirmation of tuple layout (2026-12-23)

The native parser disassembly independently confirms the 8-byte physical tuple `u32 KIDX | u16 A | u16 B`. After the attribute terminator, the parser reads one U32 and two U16 values per entry at `0x291340..0x291358`, then stores them as three U32 fields in a 12-byte native vector record at ThingType `+0xB0`. See `Saidas/pxg_native_thingtype_kidx_ab_reader_20261223.md`. This confirms the tuple grammar but not the meaning of A/B or the downstream resolution of low versus high KIDX namespaces.
