# Low-KIDX object-reference graph audit

Date: 2026-12-23
Repository: `SmiteBoost/pokesprdat`
Scope: attempt-2 native Item parser capture and recursively referenced low-KIDX object segments.

## Executive result

Starting from low KIDX references in the 4,687 native parser intervals, then scanning each referenced KDAT object segment for further structurally valid frame groups, the low-KIDX object graph expands to **1,697 nodes**.

- 1,568 distinct low KIDX objects are referenced directly by captured ThingTypes.
- Recursive traversal discovers 129 additional object IDs.
- 1,696 nodes resolve to a KDAT object segment.
- One node, KIDX **2**, has no segment in the current manifest.
- The accepted low-KIDX object-reference graph is **acyclic** under the current group/cardinality validator.
- Maximum observed traversal depth from the ThingType roots: **4**.

This is a structural graph built from candidate frame-group tuples. It does not yet prove that the native client recursively expands every low KIDX in this exact way.

## Graph totals

| Metric | Result |
|---|---:|
| Direct low-KIDX references from parser intervals | 2,713 |
| Distinct direct low-KIDX objects | 1,568 |
| Total nodes after recursive closure | 1,697 |
| Resolved object nodes | 1,696 |
| Unresolved object IDs | 1 (KIDX 2) |
| New nodes discovered recursively | 129 |
| Unique object-to-object edges | 1,229 |
| Low-KIDX reference occurrences inside object segments | 3,039 |
| Accepted groups scanned inside closure objects | 10,371 |
| High SPR-parent references inside closure objects | 23,271 |
| Distinct high-range KIDX values in closure objects | 17,716 |
| Objects containing at least one accepted group | 655 |
| Objects containing high-range KIDX candidates in the SPR-parent namespace | 613 |
| Objects containing further low-KIDX references | 199 |
| Objects with fan-in of 2 or more | 114 |
| Maximum object fan-in | 134 (KIDX 0) |
| Self-references | 0 |
| Nontrivial strongly connected components | 0 |
| Maximum traversal depth | 4 |

KIDX 0 is the highest fan-in node (134 incoming object references) but contains no accepted group in this scan. Treat it as a high-sharing/empty candidate, not a confirmed null sentinel.

## What this changes

The low-KIDX namespace is not merely a set of IDs to preserve as opaque fields. Many referenced KDAT objects contain further accepted groups and direct high SPR-parent references. In the current closure, 613 objects contain high SPR references. This makes recursive object expansion a plausible part of the asset resolution path. Important limit: the recursive segment scan uses marker/cardinality plus numeric KIDX/A/B bounds. Its high-range tuples are candidates; they are not all proven members of the stricter corrected physical-group export. Use `pxg_export_corrected_kdat_sprite_refs.py` as the canonical source of confirmed high-KIDX sprite references.

However, some objects contain only low references, some contain no accepted group, and some contain both low and high references. The graph alone cannot tell whether a low reference is a visual layer, a reusable subgroup, a resource alias, or a different native object type.

## Safety rules

1. Preserve every low KIDX/A/B tuple and the edge that produced it.
2. Do not flatten low KIDX objects into the parent ThingType yet.
3. Keep A/B attached to each reference edge; do not discard placement metadata during graph traversal.
4. Keep unresolved KIDX 2 explicit. Do not map it to object 2 by assumption.
5. Use cycle detection in any future recursive resolver. The current candidate graph is acyclic, but this is not a guarantee for other categories or future captures.
6. The scan only follows accepted FF FF groups. It does not include every unframed preamble candidate or opaque PXG payload.
7. The capture covers Item IDs 100–4,786 only; this is not a complete client-wide object graph.

## Next step

Correlate the graph with the native consumer. Determine whether low KIDX references are dereferenced as KDAT objects, whether the referenced object's group arrays are expanded or retained as a layer, and how A/B are combined. Prioritize:
- Item 383's two-layer group (low object IDs 171.. and high KIDX 200950);
- KIDX 171, for which the heuristic segment scan finds 42 candidate groups, 48 high-range tuples and one further low reference;
- KIDX 0, the high-fan-in object with no accepted group;
- KIDX 2, the only unresolved low ID.

Do not generate production DAT sprite arrays from this graph until the native traversal semantics are confirmed.

## Reproduction

Run from repository root:

```powershell
py pxg_audit_low_kidx_object_graph.py
py pxg_audit_low_kidx_object_graph.py --self-test
```

The script reads the decrypted KDAT, attempt-2 parser crosswalk, KDAT record dump, and KIDX object segment manifest. It writes a summary JSON plus root-reference, object-node and object-edge CSVs.
