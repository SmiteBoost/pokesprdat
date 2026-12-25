# Audit of retry filtered KIDX capture — 2026-12-25

## Source and completeness

- Source: `Saidas/pxg_offset4_kidx_filtered_scan_20261225_retry.jsonl`
- Size: 1,619,566 bytes; 178 JSONL records.
- Snapshot start: 89,055 unique objects selected, 696 batches expected.
- Present matching batches: 0, 32, 71, 85, 98 (five batches).
- No `thingtype_frame_reference_snapshot_complete` event is present.

The batch events are emitted only when a batch has at least one object matching the KIDX filter. Their non-contiguous indices do not mean the scanner skipped those indices; they mean only these batches emitted matching objects. However, the missing completion event means we cannot establish that the scan reached the end. The capture is therefore **INCOMPLETE**, not PASS. The last observed matching batch is 98; there is no evidence in this file that batches 99..695 were processed.

## Confirmed native ThingType associations

All records below are Item category (0), and come from native frame-reference vectors.

### KIDX 2 and the low-KIDX 1..16 vector

Two ThingTypes share the same 16-entry vector:
- ThingType 100: KIDX 1..16 at reference indices 0..15, A=0/B=0.
- ThingType 12650: same KIDX 1..16 at reference indices 0..15, A=0/B=0.

Therefore KIDX 2 is reference index 1 in both ThingTypes. This is a new second native owner for KIDX 2, but it does not by itself explain runtime resolution.

### Shared 32-entry sequence for ThingTypes 4285 and 9270

Both ThingTypes have an identical 32-entry sequence KIDX 195839..195870. KIDX 195849 is reference index 10 in both, with A=14 and B=14. The full vector is captured in the raw JSONL.

This strongly supports a shared native frame-reference vector between these two ThingTypes. It does not establish that the two ThingTypes are semantically the same item.

### ThingType 10988

- One frame reference.
- KIDX 11515 at reference index 0.
- A=5, B=2.

## Resolver events

The file has 43 fallback lookup entries, 43 fallback seeks, 43 resolver context-result events and 39 resolver result events. Resolver contexts/results were observed for several other ThingTypes, with image_resolved true in the recorded valid contexts.

There is **no resolver event for KIDX 2** and no runtime context for ThingType 100 or 12650. Thus the runtime path for KIDX 2 remains unobserved.

## Interpretation and next steps

1. Keep the native-vector findings above as confirmed observations.
2. Do not interpret missing filtered keys as absent because the capture lacks its completion event.
3. For KIDX 2, target a UI action that renders ThingType 100 or 12650 while the resolver probe is active; require a valid category-0 context and capture the KIDX 2 resolver result plus fallback/seek if invoked.
4. If a complete global scan is still needed, rerun with a fresh output and preserve the final console status; require the completion event and analyzer PASS.
5. Do not alter production DAT/SPR data or synthesize mappings from these observations alone.
