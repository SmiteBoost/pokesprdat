# Item 383 resolver capture audit — 2026-12-25

## Result: target not captured

The user-uploaded file `Saidas/pxg_resolver_only_item383_20261225.jsonl` was inspected from the repository's current `main` branch.

Observed structure:
- 13 JSONL records total: one `ready`, ten `kidx_image_resolver_result`, one `getthingtypes_inventory`, and one `getthingtypes_return`.
- All ten resolver aggregate rows are in the high namespace. Their KIDX values are 145360–145363, 136442–136443, and 137169–137172.
- All ten rows have `context_valid=false`, null ThingType pointer/category/ID, null frame-reference index, and null record KIDX. None is a per-reference `kidx_image_resolver_context_result`.
- The only getter return event is category 1 (`Creature`), not category 0 (`Item`).
- The ten aggregate resolver observations do show non-null image pointers, valid pixel vectors, and pixel counts consistent with the reported dimensions. This validates those unrelated high-KIDX image resolutions only.

Therefore this file contains no runtime evidence for Item ThingType 383, low KIDX 171–179, or the repeated high KIDX 200950 in that ThingType. It must not be treated as a successful Item 383 capture.

## Likely capture-context mismatch

The runner explicitly asks the operator to open or reopen the preview after the probe attaches and keep the target rendering. The capture's getter-return event identifies the observed category as Creature. The most direct explanation is that a Creature preview was the active/rendered target during the observation window, or the Item 383 preview was not actually rendered after attachment. The log alone cannot distinguish those possibilities.

The resolver-only runner records all four category vectors, but it does not dump all ThingType frame-reference vectors. The target association must come from resolver calls at the two instrumented ThingType frame-consumer callsites. A category inventory by itself is not a substitute for the per-reference join.

## Next capture

Do not overwrite the existing raw log. Run the same resolver-only command with a fresh output name:

```powershell
powershell -ExecutionPolicy Bypass -File .\\run_pxg_thingtype_snapshot.ps1 -ResolverOnly -DurationSeconds 180 -OutputPath "Saidas\\pxg_resolver_only_item383_retry_20261225.jsonl"
```

After the probe reports that it attached:
1. Explicitly select/open the Item preview corresponding to native Item ID 383 (not a Creature preview).
2. Close and reopen that preview after attachment if it was already open.
3. Keep the Item 383 preview actively rendering throughout the capture window.

Acceptance criteria remain:
- at least one `kidx_image_resolver_context_result` for category 0, ID 383, with `context_valid=true` and `kidx_argument_matches_record=true`;
- ideally all 18 reference positions are observed: low KIDX 171–179 at even indices and high KIDX 200950 at odd indices;
- preserve A/B: low references 0/0; high references 0/1.

A successful non-null image vector with consistent dimensions/pixel count is positive evidence for that exact ThingType/reference call. Missing context rows or unrelated Creature/high-KIDX aggregate rows remain inconclusive.

## Reproducibility and scope

The capture file remains committed unchanged. This audit changes no parser, DAT writer, SPR builder, or production output. The earlier Item 383 frame-reference inventory and static KIDX-to-resource mappings remain valid; only the attempted runtime resolver observation failed to target the intended ThingType.
