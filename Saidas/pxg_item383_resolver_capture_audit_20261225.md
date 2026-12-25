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

## Fourth investigation: no Item preview UI is required (2026-12-25)

The user confirmed that no ThingType viewer or preview tool is being used. This corrects the previous capture instruction, which assumed the operator could open a native Item preview. The existing evidence does not establish that such a dedicated Item preview UI exists.

Static LuaJIT analysis in `Saidas/pxg_getthingtypes_category_enumeration_path_20261223.md` shows that the animation-management screen calls `g_things:getThingTypes` only for Creature (1), Effect (2), and Missile (3). Its preview methods are `setEffectId` and `setMissileId`; it does not enumerate or preview Item (0). This explains why asking the user to open that screen cannot exercise Item 383.

The native getter at RVA `0x285070` returns a category vector at `manager + 0x60 + category * 0x18`. The Item vector is therefore directly addressable from the manager pointer as `manager + 0x60`, without a UI action. The existing capture probe already obtains the manager pointer whenever any category getter call occurs and snapshots all four vector headers and pointer arrays. Item ThingTypes are present in the runtime inventory (70,401 slots in the latest capture).

The next capture refinement should be targeted and read-only:
1. Obtain the manager pointer from any observed getter call.
2. Read the Item vector at `manager + 0x60` and inspect slot 383.
3. Validate the pointed object fields at `+0x1C` (category 0) and `+0x20` (ID 383), then read its frame-reference vector at `+0xB0/+0xB8` and preserve all 18 KIDX/A/B tuples.
4. Do not claim image resolution from this snapshot alone. Separately determine how to invoke or reach the native frame consumer at RVA `0x28DC40` for this exact object. Its downstream resolver is RVA `0x29D2F0`; the current consumer hook only observes real calls and does not synthesize them.

This avoids another broad 120-second capture and removes the nonexistent UI prerequisite. It also keeps the two proof stages separate: direct Item 383 identity/frame-vector inspection first, actual KIDX image resolution second. No DAT/SPR production artifact is changed by this audit.

## Fifth step: targeted Item 383 frame snapshot added (2026-12-25)

Commit: `2779baa06415f3033221a474b2d8bcc87d3ad952`.

The Frida getter probe now performs one additional bounded read after the first observed `getThingTypes` return, without requiring an Item preview UI:

- It reads the Item vector header at `manager + 0x60`.
- It checks that slot 383 is inside the vector and that the slot pointer is readable/non-null.
- It validates the pointed ThingType identity using category at `+0x1C` and ID at `+0x20`.
- It reads at most 18 frame-reference records from the ThingType vector at `+0xB0/+0xB8`, preserving each KIDX/A/B tuple.
- It emits one JSONL event named `item383_frame_reference_snapshot`, including vector count, pointer, identity validation, pattern dimensions, record count, and read errors.

The event is deliberately separate from `kidx_image_resolver_context_result`: this change obtains the exact target object's frame-reference metadata but does not invoke the frame consumer or claim any image has been resolved. Existing resolver hooks and output formats remain in place. The script self-test now checks that the targeted Item 383 path is present.

CI workflow run: [51729580512](https://github.com/SmiteBoost/pokesprdat/actions/runs/51729580512) (queued at the time of this report update; do not treat as passed until GitHub reports success).

Once CI passes, the user can rerun the existing resolver-only command unchanged; the new Item 383 snapshot is emitted automatically on the first getter call. A normal client session that triggers any category getter is sufficient; no preview window is required.

## Sixth capture: direct Item 383 frame-reference snapshot succeeded (2026-12-25)

Input: `Saidas/pxg_resolver_only_item383_direct_20261225.jsonl`.

The new targeted event was emitted exactly once and parsed successfully:

- JSONL: 660 lines, 660 valid JSON records, zero parse errors.
- `item383_frame_reference_snapshot`: 1 event.
- Item vector count: 70,401; slot 383 pointer: `0x2a8d4679db0`.
- Object identity: category 0 / ID 383; `identity_valid=true`.
- Frame vector: 18 records, no read error, and count matches the ThingType pattern product.
- Dimensions: layers=3, patternX=3, patternY=1, patternZ=1, phases=2; product=18.

Exact ordered frame-reference records (index, KIDX, A, B):

| Index | KIDX | A | B |
|---:|---:|---:|---:|
| 0 | 171 | 0 | 0 |
| 1 | 200950 | 0 | 1 |
| 2 | 172 | 0 | 0 |
| 3 | 200950 | 0 | 1 |
| 4 | 173 | 0 | 0 |
| 5 | 200950 | 0 | 1 |
| 6 | 174 | 0 | 0 |
| 7 | 200950 | 0 | 1 |
| 8 | 175 | 0 | 0 |
| 9 | 200950 | 0 | 1 |
| 10 | 176 | 0 | 0 |
| 11 | 200950 | 0 | 1 |
| 12 | 177 | 0 | 0 |
| 13 | 200950 | 0 | 1 |
| 14 | 178 | 0 | 0 |
| 15 | 200950 | 0 | 1 |
| 16 | 179 | 0 | 0 |
| 17 | 200950 | 0 | 1 |

The alternating tuple structure predicted by the prior static inventory is now confirmed on the live Item 383 object. The 9 low KIDX values 171..179 use A=0/B=0; the high KIDX 200950 appears at every odd frame index with A=0/B=1.

### Resolver status for this capture

There were 650 `kidx_image_resolver_result` events, but none used any of the ten KIDX values in this Item 383 frame vector. The observed resolver calls were therefore unrelated resources, not proof of Item 383 image resolution. The six context result/update events still belonged to Creature ThingTypes 5687, 4999 and 6292. No Item 383 resolver context was observed.

This cleanly separates the completed milestone from the remaining one:

1. **Completed:** exact native Item 383 object identity and all 18 KIDX/A/B references recovered from live memory.
2. **Pending:** exercise the native frame consumer RVA `0x28DC40` with this ThingType so its KIDX references reach resolver RVA `0x29D2F0`; then inspect low KIDX fallback/cache behavior and high KIDX 200950.

Do not manually call the native consumer until its full argument/state contract and caller lifecycle are established. Next static work should enumerate callers of `0x28DC40`, identify the Item render path, and determine which normal game action causes Item 383 to be drawn. No DAT/SPR production artifact was changed.

## Seventh step: static caller enumeration added (2026-12-25)

The native PE scanner now enumerates every direct CALL instruction targeting frame consumer RVA `0x28DC40`, preserving the caller function range and the 24 instructions before/after each call (same format used for parser caller analysis). New output: `thingtype_frame_consumer_callers.json`, uploaded by the native PE workflow. This should identify the higher-level render/compose entry points that make Item 383 reach the consumer.

Commits:
- Scanner: `be8ddbba8a1d4b53463dd4f54243d640f8920df5`.
- Workflow artifact inclusion: `a7d6ea2b82b133a26901aabadc907b0b9049c985`.

CI runs were queued at audit time: native PE loader xrefs `51730230424` and Python syntax checks `51730230252`. The previous capture-probe syntax workflow `51729580512` completed successfully. Wait for the new scanner workflow before interpreting caller count or using its output.


## Eighth step: native frame consumer and KIDX cache path recovered (2026-12-25)

The native PE workflow completed successfully: [run 51730234624](https://github.com/SmiteBoost/pokesprdat/actions/runs/51730234624), artifact ID `17826424858`. The PE64 caller report contains 9 direct CALL sites to `0x28DC40`, grouped into three containing functions:

- `0x0CBCE0`: one call at `0x0CC3EC`.
- `0x25C9A0`: two calls at `0x25CC21` and `0x25CF28`.
- `0x25E900`: six calls at `0x25ED86`, `0x25EF1C`, `0x25F376`, `0x25F41B`, `0x25F4B0`, and `0x25F545`.

The PE32 report is empty because the scanner's direct-caller routine explicitly skips non-64-bit images; this is not proof of no PE32 callers.

The consumer function `0x28DC40` directly calls resolver/cache function `0x29D2F0` twice (`0x28DD61` and `0x28DFB5`). The call setup passes an output object in RCX, a global manager/cache pointer in RDX, the selected frame record's first U32 in R8D (KIDX in the captured tuple layout), ThingType ID via stack argument `[rsp+0x20]`, category/index via `[rsp+0x28]`, and an additional pointer from ThingType offset `+0xA0` in R9. At the second call, category is loaded directly from ThingType offset `+0x1C`; the first call uses a prepared register and its exact category source remains to be traced.

Static disassembly of `0x29D2F0` shows a bucketed hash lookup: it computes a bucket from the 32-bit key and bucket count, walks a linked collision chain, compares node key at `+8`, and returns a cached vector element on hit. On miss/invalid cache state it calls `0x29C9F0`, the fallback/build path. The function also consumes extra stack arguments at `[rsp+0x2E0]` and `[rsp+0x2E8]`; their precise semantics are not yet proven.

This narrows the route to `Item ThingType frame record -> 0x28DC40 -> 0x29D2F0 -> 0x29C9F0 on cache miss`, but it does not establish runtime resolution of Item 383. The ten expected KIDX values have not yet been observed in Item 383 context. Do not manually invoke either native function before the argument and lifetime contracts are complete.

Detailed evidence and next steps: [native consumer/cache path report](pxg_item383_frame_consumer_cache_path_20261225.md). No production DAT/SPR outputs were changed.


### Fallback stream-reader refinement

A follow-up disassembly of `0x29C9F0`'s helpers established that its cache-miss path can use the native buffered stream reader:

- `0x470070` reads U16 and advances reader cursor `+0x48` by 2.
- `0x470130` reads U32 and advances the same cursor by 4.
- `0x46FCA0` performs counted byte reads/copies over the same reader state.
- The fallback XORs the two U16 values with `0xFACE`, and the U32 with `0xBABACA11`; the transformed U32 is range-checked against `0xFFFFFF` and compared with a global cached/index value.
- `0x8093B0` wraps `0x809240`; its exact decoding semantics are not yet established.

Thus the miss path may consume encoded stream metadata, but the relationship between KIDX, the transformed U32, and physical SPR offsets remains unproven. See the detailed report `pxg_item383_frame_consumer_cache_path_20261225.md`. No runtime Item 383 resolution has been claimed.


### Encoded sprite stream record fields inferred from fallback

Further analysis of `0x29C9F0` indicates a likely record layout: two U16 values read by `0x470070` and XORed with `0xFACE`; one U32 read by `0x470130` and XORed with `0xBABACA11`; then a byte payload read using the decoded U32 as the read length. The two U16 values are multiplied and then multiplied by 4 to form the expected output byte count passed with the payload to `0x8093B0`. This is consistent with dimensions plus encoded payload length, but width/height labels and codec remain static inferences pending runtime matching. Crucially, the decoded U32 is a payload length in this path, not proven to be a SPR offset. The KIDX-to-record/offset relation remains open. Full analysis: `pxg_item383_frame_consumer_cache_path_20261225.md`.


## Ninth step: KIDX-to-reader table mapping identified statically (2026-12-25)

Further analysis of the `0x29C9F0` fallback branch established the table walk used when the optional reader slot is null:

1. It reads vector begin/end at cache-node offsets `+0x10/+0x18`.
2. It computes `KIDX - 1` (KIDX zero exits with a null result).
3. It indexes an 8-byte row at `table_begin + (KIDX - 1) * 8`.
4. Row U32 at `+0` selects a reader pointer from a second vector at cache-node offsets `+0x28/+0x30`; row U32 at `+4` is the byte offset.
5. It calls `0x46FEE0(reader_pointer, byte_offset)`. This helper updates the buffered cursor or delegates to the underlying stream seek.

Thus the static mapping is `KIDX -> (reader_index, byte_offset) -> reader pointer -> seek`. Actual Item 383 row values and whether offsets are file-absolute or reader-relative still require runtime capture. The following record read consumes two U16 values XORed with `0xFACE`, a U32 XORed with `0xBABACA11` used as payload byte count, then passes the payload and expected output size to `0x8093B0`. The decoded U32 is a payload length, not the seek offset.

Runtime instrumentation was added to `pxg_capture_thingtypes_getter.py` (commit `358f3eaaf36efe8231cbac9b1b361ef5c65c4aec`) to inspect the bounded table row at fallback entry and hook `0x46FEE0` only when called from fallback return site `0x29CF93`. It emits `kidx_fallback_seek` with KIDX, ThingType category/ID, row values, actual reader/offset, and match flags. Hook signatures are verified before installation. A follow-up event kind correction is commit `5ac8de47408f39d7c2aa3b2c3c63be192b8fe801`.

Detailed report: `pxg_item383_kidx_table_mapping_20261225.md`. CI runs for the final capture script revision are in progress: Python syntax `51732124314`; native PE checks `51732124359`. No runtime Item 383 offset rows have been captured yet. Cache hits can bypass the fallback, so missing fallback events are not proof of invalid KIDX values. No production DAT/SPR outputs changed.


## Tenth step: automated KIDX offset capture analysis added (2026-12-25)

The resolver-only runner now describes a normal in-client action rather than a nonexistent dedicated ThingType preview UI. It automatically enables the new fallback/seek hooks and, after capture, runs `pxg_analyze_item383_kidx_offsets.py`.

The analyzer checks the ten expected Item 383 KIDX values (171–179 and 200950), filters category 0 / ThingType 383 events, exports the observed reader indexes and seek offsets to CSV, writes a JSON summary and Markdown report, and distinguishes:

- `PASS`: all ten KIDX values observed through fallback seek, with actual reader pointer and seek offset matching the computed table row and no JSONL parse errors.
- `INCOMPLETE`: one or more values not observed, or malformed JSONL. Cache hits may bypass fallback, so this does not imply invalid KIDX values.
- `MISMATCH`: a runtime reader pointer or seek offset differs from the computed table row.

Files/commits:
- Analyzer: `pxg_analyze_item383_kidx_offsets.py`, commit `fb19d0f8304709038047d35d0caa889ee023ae38` (strict-parse/self-test refinements: `0720f8f5bc589ef322604032e5fd357f5d0e3c83` and `665597b3f055382b0605f8bdb53d5de4a2fc8f37`).
- CI integration: `adf761ccaac866699633f9e7181bada929dbb162`.
- Resolver-only runner integration: `9700bfecc09d8999d925f7b938bbe0db6532df80`.

Latest Python CI run: `51732359935` (head `665597b3f055382b0605f8bdb53d5de4a2fc8f37`); it was queued/in progress when this audit was updated. Native PE workflow runs `51732124359` and `51732072259` are also pending. Do not claim these checks passed until GitHub reports success.

After CI passes, run the existing resolver-only PowerShell command with a NEW output path. The runner will automatically create `Saidas/pxg_item383_kidx_offset_analysis_20261225` and report PASS/INCOMPLETE/MISMATCH. No production DAT/SPR artifacts changed.


## Eleventh step: broad live KIDX fallback/seek capture (2026-12-25)

New user-uploaded capture: `Saidas/pxg_resolver_only_item383_offsets_20261225.jsonl`, committed in `2c8a3094edf68647ce2b4c7315fdcba210bd45f7`.

Independent parse of the committed JSONL:
- 3,327 JSONL records; zero malformed lines in the retrieved file.
- 1,283 `kidx_fallback_lookup_enter` and 1,283 `kidx_fallback_seek` events.
- All 1,283 observed seeks match both the reader pointer and byte offset computed from the KIDX table row; zero mismatches.
- Category distribution among seek events: Item (0) 845, Creature (1) 423, Effect (2) 15.
- 247 distinct ThingType IDs and 20 distinct reader indexes were represented.
- None of the ten Item 383 target KIDX values (171–179 and 200950) appeared in fallback/seek events.
- The only `item383_frame_reference_snapshot` again confirms category 0 / ThingType 383 and all 18 expected tuples.
- Three context result/update pairs still belong to Creature ThingTypes, not Item 383.

Interpretation:
- The runtime instrumentation for the KIDX table row and seek path is validated across 1,283 real fallback lookups, including 845 Item-category lookups.
- This does not establish the ten Item 383 KIDX mappings because none of those keys was exercised.
- Do not treat the broad Item-category events as belonging to ThingType 383; they include many other Item IDs.
- The capture is useful evidence that the fallback is being reached in normal activity, but the current action still does not request Item 383's frame records through the relevant consumer.

Next:
1. Use the validated table/seek hook to observe the target keys when a genuine consumer request occurs.
2. Correlate the consumer's ThingType pointer/ID/category at `0x28DC40` and resolver at `0x29D2F0`; the fallback hook alone sees other Item IDs too.
3. Identify which ordinary game action causes Item 383 to be rendered or otherwise resolved. Do not manually call native functions or infer target mapping from unrelated Item rows.

No production DAT/SPR output or crosswalk was changed.


## Twelfth step: corrected resolver callsite context register (2026-12-25)

Cross-checking the disassembly of `0x28DC40` against the capture agent found that its two calls to `0x29D2F0` use different frame-record registers:
- callsite `0x28DD61`: selected frame tuple in `R15`;
- callsite `0x28DFB5`: selected frame tuple in `R13`.

The agent previously used `R15` at both sites. It now selects the correct register per callsite and emits `frame_register` in context metadata. Commits: `0524115412d6463e0d8ad3f7cd2a9e5f61e397ff`, `6276b452fc109499f995e1e38aabd996babf31bd`.

This may explain why the previous capture produced only Creature context records, but that causal link is not yet proven. It is a capture-agent correction, not a successful Item 383 resolution. Re-capture only after CI passes. Detailed report: `pxg_item383_frame_consumer_cache_path_20261225.md`. No production DAT/SPR output changed.


## Thirteenth step: register-corrected resolver capture (2026-12-25)

New capture: `Saidas/pxg_resolver_only_item383_registerfix_20261225.jsonl`, commit `b47b0a5d0ea5b7e109c232650b5c474639a33ab4`.

Validation:
- 2,181 JSONL records; zero malformed lines.
- 804 `kidx_fallback_lookup_enter` and 804 `kidx_fallback_seek` events.
- All 804 seeks match both computed reader pointer and offset; zero mismatches.
- 596 Item-category, 207 Creature-category, and 1 Effect-category seek events.
- Item seeks cover 226 distinct native ThingType IDs, from 1294 through 61359; Item ThingType 383 is absent.
- Six unique resolver context results and six context updates. All six contexts are Creature-category ThingTypes (5687, 4999, 6292), with valid frame pointers and matching KIDX arguments.
- Both consumer callsites are now correctly attributed: `0x28DD61` uses `R15`, `0x28DFB5` uses `R13`; context results appeared from both callsites.
- None of target KIDX values 171–179 or 200950 appeared in resolver/fallback events.
- CI for the corrected capture script and PE scanner passed: Python run `51733263067` and native PE run `51733263109`, both `success`.

Interpretation:
- The register correction is operational: context attribution works at both callsites.
- The missing Item 383 context is not explained by the old wrong-register bug alone. The runtime simply did not consume Item 383 during this capture window; 226 other Item ThingTypes were consumed.
- Do not infer that Item 383 is absent: its live manager vector slot and 18 frame tuples were already read directly and identity validated.
- Do not map KIDX rows from unrelated Items to Item 383.

Next:
1. Determine a real in-client action/scene that uses native Item ThingType 383, then capture while that item is actually rendered/loaded.
2. If its game-visible item identity is unknown, investigate native ID/object construction and object-to-ThingType selection, rather than extending arbitrary capture duration.
3. Once the Item 383 consumer context is observed, correlate its ten KIDX values with table readers/offsets and validate low/high namespace behavior.

No production DAT/SPR output or crosswalk changed.
