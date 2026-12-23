# Native SPR IDs versus KIDX indices: collision audit

Date: 2026-12-22

## Result

The audit compares each native sprite ID in Saidas/pxg_native_capture_kdat_links_20261222.csv with (1) the KIDX row with the same numeric value and (2) the KIDX references linked to the native capture's actual outer SPR parent record.

Across **19** native-capture links:

- **16** rows are confirmed numeric collisions: all linked KIDX references point to the captured parent record, while the same-number KIDX entry points to a different parent record.
- **3** rows have no KIDX reference in the link manifest and cannot be classified by this comparison.

This confirms that native sprite IDs and KIDX indices are distinct identifier spaces. It does not establish a universal arithmetic conversion between them.

## Concrete example: native ID 205691

- Native capture: shard 27, outer record ordinal 9870.
- Linked KIDX indices: 205719 and 205720.
- Both linked KIDX entries resolve to shard 27, outer record 9870.
- KIDX index 205691 instead resolves to shard 27, outer record 9842, payload delta 211, with parent dimensions 49x43.

The numeric equality 205691 therefore does not identify the captured sprite. The bridge is through linked KIDX entries and verified SPR parent records, not number equality.

Native ID 205694 provides a second example: its capture is in shard 27, record 9873; linked KIDX entries 205722/205723 resolve there, while KIDX 205694 resolves to record 9844.

## Consequences for reconstruction

- KDAT frame-group entries must be interpreted as KIDX references, never as native capture IDs merely because their numbers overlap.
- Native capture IDs remain useful labels for test observations, but must be bridged to KIDX using verified parent/payload relationships.
- Any numeric-equality join between native IDs and KIDX must be discarded or rebuilt.

## Reproduction

Run from the repository root:

    py pxg_audit_native_id_vs_kidx.py

Inputs:
- Saidas/pxg_native_capture_kdat_links_20261222.csv
- Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv

Output:
- Saidas/pxg_native_id_kidx_collision_audit_20261222.csv

The script uses only Python's standard library. A row is called a confirmed collision only when all linked KIDX references resolve to the capture's parent record and the same-number KIDX resolves to a different parent record.

## Limitations

The link manifest covers 19 captured examples, not all 500 captured buffers. Parent-record agreement is stronger than size-only matching, but does not prove every KIDX entry is a separately decodable zlib stream or standalone image. KIDX payload deltas still require native decoder-state analysis before a general image extractor can be written.
