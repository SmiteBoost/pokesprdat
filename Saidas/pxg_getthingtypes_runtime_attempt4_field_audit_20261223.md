# Automated audit of sampled native ThingType fields

Date: 2026-12-23

## Purpose

Turn the attempt-4 manual observation into a reproducible check. The analyzer now decodes U32 fields at object offsets `0x1C` and `0x20`, compares them with the category enum and vector index, and writes a CSV audit. The shared cross-category pointer is isolated as a sentinel candidate rather than counted as an ordinary ThingType.

## Attempt-4 result

The tracked capture contains 87 sampled object snapshots:

| Classification | Samples | Result |
|---|---:|---|
| Ordinary ThingType samples | 75 | 0 category mismatches; 0 ID/index mismatches |
| Shared cross-category pointer candidate | 12 | Excluded from ordinary field equality checks |
| Unreadable samples | 0 | All snapshots contain at least 0x24 bytes |

Fields checked:
- `U32(object + 0x1C)` equals category enum: Item=0, Creature=1, Effect=2, Missile=3.
- `U32(object + 0x20)` equals category-local vector index.

The shared pointer candidate is the same address across the sampled Item/Creature/Effect/Missile index-zero entries and Item indices 0..99. Its human-readable meaning is not asserted; the analyzer labels it `shared_sentinel_candidate`.

## Reproduction

From repository root:

```powershell
py pxg_analyze_getthingtypes_runtime_capture.py --input Saidas/pxg_getthingtypes_runtime_capture_attempt4.jsonl --output-dir Saidas/pxg_getthingtypes_runtime_analysis_attempt4
```

Outputs:
- `getthingtypes_pointer_summary.json` (includes `object_field_audit`)
- `getthingtypes_object_pointers.csv`
- `getthingtypes_object_samples.csv`
- `getthingtypes_object_field_audit.csv`

The Python workflow now runs this exact analysis and asserts 75 ordinary samples, zero category mismatches and zero ID/index mismatches. Its artifact includes the generated audit output.

## Interpretation boundary

This improves confidence in the native ThingType object layout and provides a repeatable sample-level regression test. It does **not** map KDAT object/group records to native ThingType objects, prove all 89,157 vector slots exhaustively, decode remaining attributes/animations, or create a production DAT manifest. The KDAT-to-ThingType ownership problem remains the primary DAT blocker.