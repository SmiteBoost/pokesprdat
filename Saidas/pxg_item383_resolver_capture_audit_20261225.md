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


## Second capture audit: valid contexts, wrong preview targets

A later update to the same JSONL path was committed at `ecf8a74242b2cb8661a0fdab9a2e087aca8f058c`. This version contains 778 valid JSONL records: 1 ready, 771 aggregate resolver results, 3 per-reference context results, and 3 context updates.

All three context results are valid but belong to Creature category 1, ThingTypes 4999, 6292, and 5687 (all reference index 4). Their image vectors are internally valid. There are zero context events for Item category 0 / ThingType 383 and zero observed expected KIDX values 171–179 or 200950 in a ThingType context. This validates the consumer-callsite correlation for those Creature renders, not the Item 383 mapping.

The analyzer was also corrected in commit `232169c9571c4b43b882f9472c9d0b4a08f2b30d` to merge `kidx_image_resolver_context_update` events when context becomes valid after the initial resolver event. A regression self-test covers this delayed-context case.

For the next attempt, preserve this capture and use a new path:
```powershell
powershell -ExecutionPolicy Bypass -File .\run_pxg_thingtype_snapshot.ps1 -ResolverOnly -DurationSeconds 120 -OutputPath "Saidas\pxg_resolver_only_item383_targeted_20261225.jsonl"
```
After the probe attaches, explicitly open/reopen the native Item preview that renders category 0 / ThingType 383 and keep it actively rendering. Do not use a Creature preview. Analyze with:
```powershell
py .\pxg_analyze_item383_resolver_capture.py --input "Saidas\pxg_resolver_only_item383_targeted_20261225.jsonl" --output-dir "Saidas\pxg_item383_targeted_analysis_20261225" --require-complete
```


## Third capture audit: target preview still not exercised

The new targeted capture and its analyzer outputs were committed together in `ed8dc246f200271e963d5264bdce1a832afb43f2`.

- JSONL: 730 valid records, no JSON parse errors.
- Events: 721 aggregate resolver results, 3 context results, and 3 context updates.
- Analyzer result: `INCOMPLETE`, 0/18 expected Item 383 reference contexts, no tuple mismatches because no target references were observed.
- The three observed contexts are again Creature category 1 / ThingTypes 5687, 4999, and 6292 (reference index 4).

Important distinction from the earlier capture: the inventory snapshot in this run reports the Item category vector with 70,401 entries, while the recorded `getthingtypes_return` is category 1 / Creature. Thus Item ThingTypes are present in the manager; this run simply did not exercise the Item 383 image-resolution consumer path. It is not evidence that the Item vector is missing or that KIDX 171–179 / 200950 are invalid.

The analyzer's `--require-complete` correctly did not produce a PASS. No production DAT/SPR data was changed. CI for the delayed-context analyzer correction passed: [run 51728491776](https://github.com/SmiteBoost/pokesprdat/actions/runs/51728491776).

Next investigation should stop repeating the same broad 120-second preview capture. We need identify a client UI/action that actually requests an Item-category ThingType preview (not Creature), or instrument the Item preview consumer path directly. Capture acceptance remains all 18 exact KIDX/A/B contexts for category 0 / ThingType 383.
