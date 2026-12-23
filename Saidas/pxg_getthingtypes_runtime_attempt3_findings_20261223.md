# getThingTypes runtime pointer inventory — attempt 3

Date: 2026-12-23  
Repository: SmiteBoost/pokesprdat  
Capture: `Saidas/pxg_getthingtypes_runtime_capture_attempt3.jsonl`  
Analyzer outputs: `Saidas/pxg_getthingtypes_runtime_analysis_attempt3/`

## Result

**PASS — all four live category vectors were captured and decoded.** The JSONL contains three events: `ready`, `getthingtypes_inventory`, and `getthingtypes_return`. The inventory contains all 89,157 8-byte entries, with the exact byte lengths matching the vector headers. No null pointers were found.

| Category | Entries | Unique pointers within category | Repeated entries |
|---|---:|---:|---:|
| Item | 70,401 | 70,302 | 99 |
| Creature | 11,421 | 11,421 | 0 |
| Effect | 6,544 | 6,544 | 0 |
| Missile | 791 | 791 | 0 |
| **Total** | **89,157** | **89,058 category-local** | **99** |

Across all categories there are **89,055 unique non-null object pointers**. The single cross-category pointer overlap is also the only repeated pointer group: address `0x21D274F2640` occurs at Item indices 0 through 99, and at index 0 of Creature, Effect, and Missile. Thus 102 entries beyond the first reference the same pointer (99 extra Item references plus 3 cross-category references).

The capture reports zero null pointers in every category. For each vector, `end == capacity_end`, and the byte count is exactly `entry_count * 8`.

## Interpretation and limits

This validates the live pointer arrays and their 8-byte stride. It does **not** yet identify the numeric ThingType ID, prove that vector index equals a serialized/client ID, or reveal the object fields.

The shared pointer at the beginning of every category and across Item indices 0–99 is likely a shared placeholder/default ThingType, but that semantic interpretation remains a hypothesis until the object memory/vtable and relevant native accessors are inspected. Do not count the 89,157 slots as 89,157 distinct ThingType objects.

## Next reproducible step

The current `pxg_capture_thingtypes_getter.py` has been extended to capture bounded 0x100-byte samples from selected ThingType objects (including low indices, index 100+, and distributed positions). The attempt-3 JSONL predates that addition and therefore has no `object_samples` field.

Re-download the current script from the repository and repeat the read-only Frida capture. Then inspect object samples for vtable pointers, stable ID-like fields, and differences between the shared pointer and ordinary objects. Any candidate ID offset must be validated against native code before using it to build a DAT manifest.

## Evidence files

- [Raw Frida capture](../Saidas/pxg_getthingtypes_runtime_capture_attempt3.jsonl)
- [Pointer CSV](../Saidas/pxg_getthingtypes_runtime_analysis_attempt3/getthingtypes_object_pointers.csv)
- [Summary JSON](../Saidas/pxg_getthingtypes_runtime_analysis_attempt3/getthingtypes_pointer_summary.json)
- [Capture probe](../pxg_capture_thingtypes_getter.py)
- [Analyzer](../pxg_analyze_getthingtypes_runtime_capture.py)
