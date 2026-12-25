# Audit of the committed offset-4 KIDX capture — 2026-12-25

## Source

- Capture: `Saidas/pxg_offset4_kidx_filtered_scan_20261225.jsonl`
- Size: 1,527,069 bytes
- JSONL records: 60
- The capture is committed to the default branch.

## Result: partial capture, not a completed filtered scan

The file does **not** contain `thingtype_frame_reference_snapshot_complete`. It therefore cannot receive PASS from `pxg_analyze_kidx_filtered_thingtype_scan.py`.

The snapshot start event declares:
- 89,055 unique/selected objects;
- 696 batches expected;
- zero objects omitted at start.

Only batch 0 is present:
- 128 objects scanned;
- 1 object matched;
- batch count declared as 696.

There is no completion event, so the remaining 695 batches and full-coverage guarantees are unobserved. Do not interpret missing KIDX values as absent.

## Confirmed useful finding: Item ThingType 100

The first batch contains a valid native Item ThingType 100 object:
- category: Item (0);
- ThingType ID: 100;
- frame dimensions: 1x1;
- layers: 4;
- pattern: 4x1x1;
- animation phases: 1;
- frame reference count: 16.

Its complete captured reference vector is:

| reference_index | KIDX | A | B |
|---:|---:|---:|---:|
| 0..15 | 1..16 respectively | 0 | 0 |

In particular, **KIDX 2 is reference_index 1**. This independently reproduces the native-vector observation already documented in the KIDX 2 nested-group audit.

## Runtime resolver coverage

The probe's `ready` event reports `resolver_hook_installed=true`. The log also contains valid UIItem resolver contexts and fallback seeks for other items (including ThingType IDs 1341 and 189), so the resolver instrumentation was active.

However:
- no runtime event has KIDX 2;
- no resolver context has category Item / ThingType ID 100;
- no fallback lookup or seek is associated with Item 100.

Thus this capture confirms the static/native reference but does **not** reveal what the runtime does with KIDX 2.

## Correct next step

1. Run the filtered scan again with a new output filename and let it finish until the script prints its final PASS/INCOMPLETE summary. Preserve the raw JSONL.
2. Separately, obtain a UIItem rendering action that actually draws Item ThingType 100 while the resolver-only probe is attached. The success criterion is a validated `context_source=uiitem_thingtype_renderer_callsite`, category 0, ThingType ID 100, reference_index 1, KIDX 2 event followed through resolver result and any fallback/seek.
3. Do not modify KIDX 2's pointer, remove its reference, or synthesize a sprite based on the current evidence.

No production DAT/SPR data was modified.
