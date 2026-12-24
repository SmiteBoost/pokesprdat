# Candidate sprite reachability through low-KIDX object references

Date: 2026-12-23
Branch: `main`

## Purpose

The parser group audit identified low-KIDX references (0..2966) that resolve through the KDAT object-pointer namespace, alongside high-KIDX references that resolve to SPR parents. This report defines an exploratory join to find high-KIDX sprite-reference manifest rows reachable from the 91 KDAT objects with strict Item-ID ranges.

## Reproducible tool

`pxg_audit_low_kidx_candidate_sprite_reachability.py`

The tool consumes:
- `Saidas/pxg_parser_group_kidx_graph_20261223/low_kidx_object_edges.csv`
- `Saidas/pxg_kdat_sprite_reference_manifest_20261222.csv`
- `Saidas/pxg_parser_capture_attempt2_kdat_object_item_ranges_20261223.csv`

It unions the direct parser edges with the recursively scanned object edges, then computes a cycle-safe breadth-first closure from each of the 91 strict-crosswalk root objects. It joins every reachable KDAT object index to its direct sprite-reference manifest rows. This prevents the traversal from stopping after one hop when a target object is not itself one of the 91 strict source objects. It preserves the root ThingType IDs, reachable object, minimum low-KIDX depth, and original sprite manifest fields.

Run:
```powershell
py pxg_audit_low_kidx_candidate_sprite_reachability.py --self-test
py pxg_audit_low_kidx_candidate_sprite_reachability.py
```

Outputs are written to `Saidas/pxg_low_kidx_candidate_sprite_reachability_20261223/`:
- `summary.json`
- `object_reachability.csv`
- `candidate_sprite_references.csv`

## Interpretation limits

This is a candidate investigation index, not a production crosswalk. A transitive row means only that a sprite-reference manifest row belongs to a KDAT object reachable by one or more parser-observed low-KIDX edges. It does not prove the native renderer recursively expands those objects, that A/B has identical semantics in both namespaces, or that this is final DAT frame-group order. Do not use these rows to generate production SPR/DAT until the native low-KIDX consumer is traced and validated against runtime output. The graph is a structural candidate closure, not proof of recursive rendering semantics.

The current graph script and this reachability audit are intended to narrow the next reverse-engineering target: inspect high-reference-bearing objects reached through low-KIDX edges, then trace the native lookup/expansion path and compare the resulting sprite IDs/order to native render captures.
