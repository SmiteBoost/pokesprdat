# Native ThingType snapshot attempt 2 — partial live evidence

Date: 2026-12-24
Capture: `Saidas/pxg_getthingtypes_frame_snapshot_20261224_attempt2.jsonl`
Analyzer: `pxg_summarize_thingtype_snapshot.py`

## Inventory and capture completeness

The native `g_things:getThingTypes` inventory was read successfully. The four category vectors contain:

| Category | Native vector entries |
|---|---:|
| Item | 70,401 |
| Creature | 11,421 |
| Effect | 6,544 |
| Missile | 791 |
| **Total category slots** | **89,157** |

The snapshot start record reports 89,157 slots, 89,055 unique object pointers, 89,055 selected objects, zero omitted objects, and 696 expected batches. The JSONL contains batches 0–48 only: 49/696 batches, 6,272 captured objects and 6,374 category slots. The captured slots comprise 6,371 Item entries and one entry for each of Creature, Effect and Missile. This is a prefix/partial object capture, not a representative full-category sample.

All 6,272 captured objects have complete reference vectors: zero truncated vectors, zero reference-count/product mismatches, and zero vector-read errors.

## Captured frame-reference tuples

The 6,272 captured objects contain 17,331 native frame-reference tuples:

| Namespace | Tuple references | Distinct KIDX values |
|---|---:|---:|
| Low KIDX (0–2966) | 3,735 | 2,133 |
| High KIDX (2967–294903) | 13,596 | 8,947 |
| **Total** | **17,331** | — |

The observed low KIDX range is 0–2965. The most frequent low values in this partial sample are KIDX 0 (181 references), 1878 (93), and 1931 (35). Low references occur in 1,844 captured ThingTypes. Item 100 provides a direct example: its captured vector contains KIDX 1–16, each with A=0 and B=0. This independently confirms that low KIDX tuples are present in actual native ThingType vectors, not only in offline KDAT pattern scans.

This capture does not establish the semantic expansion of those low references. Preserve their original KIDX/A/B tuples; do not flatten them into SPR IDs based on this result.

## Resolver hook observations

The resolver hook recorded 31 calls, all in the high namespace. All 31 returned a non-null image pointer with a valid pixel vector and dimensions matching the pixel count. There were zero low-KIDX resolver calls in this capture.

Examples include KIDX 145360–145363, resolving to valid images with dimensions 17x19, 38x44, 52x68 and 54x71 respectively.

The resolver observations are not linked to a ThingType reference record: the hook rows have `context_valid=false` and null ThingType/record/reference-index fields. Therefore they validate those 31 high KIDX image lookups only; they do not show that the 3,735 low-KIDX tuples were resolved or rejected.

## Conclusions and next work

1. The full native category inventory is now confirmed at 89,157 slots / 89,055 unique object pointers.
2. The partial native vector capture confirms 3,735 real low-KIDX references in 1,844 ThingTypes, including the exact A/B fields.
3. The capture is incomplete at 49/696 batches and is strongly biased toward the first Item entries. It must not be treated as a full ThingType export.
4. The 31 resolver samples all concern high KIDX values. No conclusion about low-KIDX runtime resolution can be drawn from the resolver hook data.
5. The next decisive capture should target actual rendering of ThingTypes containing low KIDX references and correlate resolver calls with the ThingType pointer, 12-byte record pointer, reference index and tuple. If runtime targeting is too costly, continue static work on the cache producer and low-KIDX object semantics; do not manufacture low-to-high edges.

## Reproduction

From repository root:

```powershell
py .\\pxg_summarize_thingtype_snapshot.py
py .\\pxg_summarize_thingtype_snapshot.py --json
```

The analyzer reads the committed JSONL and reports inventory completeness, captured batches, reference namespace counts, vector integrity and resolver outcomes.
