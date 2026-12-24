# Parser crosswalk object-range consistency audit

Date: 2026-12-23
Input: `Saidas/pxg_parser_capture_attempt2_kdat_object_item_ranges_20261223.csv`
Auditor: `pxg_audit_parser_crosswalk_object_ranges.py`

## Result

The 2,336 verified parser-to-KDAT-segment rows aggregate into 91 distinct KDAT object ranges. Rechecking every explicit ThingType ID list gives:

- **91/91** objects have one contiguous native Item ID range.
- **0** overlapping native ID ranges between different KDAT objects.
- **0** duplicate native Item IDs assigned to different KDAT objects.
- Verified IDs span **110–4,733**.
- There are **89 gaps** between verified object ranges, containing **2,288 unassigned IDs** inside that envelope.
- The verified IDs cover **50.52%** of the 4,624-ID envelope from 110 through 4,733.
- KDAT object-index order does **not** match native Item ID order.

## Reconciliation with all parser events

The audit now also reads the 4,687-row parser crosswalk and verifies that its 2,336 `crosswalk_verified` IDs exactly equal the IDs in the 91-object summary. All 4,687 parser events have unique Item IDs from 100 through 4,786.

The remaining **2,351** parser IDs are partitioned exactly:
- **2,288** missing IDs inside the verified envelope 110–4,733.
- **10** IDs below it (100–109).
- **53** IDs above it (4,734–4,786).

Thus 2,336 verified + 2,351 unverified = 4,687 parser events. This reconciles the object summary with the full capture without filling any gap by inference.

Examples:
- KDAT object 3 → Item IDs 110–131.
- KDAT object 4 → Item IDs 138–151.
- KDAT object 5 → Item IDs 154–164.
- KDAT object 1 → Item IDs 386–400.
- KDAT object 25 → Item IDs 620–706.
- KDAT object 79 → Item IDs 4,077–4,193.

The object-index example is intentionally out of order: object 1 maps to IDs 386–400, while object 3 maps to 110–131. Do not use object index or physical record order as a substitute for native ThingType ID.

## Interpretation

This is a consistency audit of the existing attempt-2 crosswalk, not a new source mapping. It shows that every currently verified object-to-ID assignment forms a clean, contiguous range and that no two verified objects claim the same Item ID. This supports the integrity of the 2,336 verified rows.

It does **not** prove that all ThingTypes are covered. The 89 gaps remain unassigned, and the 2,351 parser events that are only partially overlapping or outside the current physical segment manifest remain unresolved. Do not interpolate those gaps or assign them to adjacent KDAT objects.

The current capture covers only Item category. No Creature, Effect or Missile object-range mapping is produced by this audit.

## Reproduction

From the repository root:

```powershell
py pxg_audit_parser_crosswalk_object_ranges.py
py pxg_audit_parser_crosswalk_object_ranges.py --output-dir Saidas/pxg_parser_crosswalk_object_range_audit_20261223
py pxg_audit_parser_crosswalk_object_ranges.py --self-test
```

The audit validates each row's explicit ID list, count, minimum/maximum, contiguous flag, global uniqueness and pairwise non-overlap. Python CI runs both the synthetic self-test and the committed crosswalk audit.

## Remaining work

1. Explain the 2,288 IDs absent between verified object ranges using physical KDAT segment boundaries and native parser intervals.
2. Resolve the 193 partial-overlap and 2,158 uncovered parser intervals without event-order inference.
3. Extend runtime capture coverage to later Item IDs and the other three ThingCategory vectors.
4. Join each verified ThingType to complete group metadata, attributes and sprite-reference arrays before generating normalized DAT records.
