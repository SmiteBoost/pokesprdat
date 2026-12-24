# Continuation handoff — 2026-12-24

Repository: `SmiteBoost/pokesprdat`  
Active branch: `main`  
Primary goal: produce a complete, mutually compatible Redemption 10.98 `things.spr` + `things.dat` pair from PXG resources.

## Repository identity and coordination

- The current working repository is `SmiteBoost/pokesprdat`. The older `SmiteBoost/pxgfiles` URL is no longer the active working tree; do not commit new work there.
- Multiple ChatGPT sessions may work on `main`. Before every write, fetch the current branch head and the latest blob SHA for the exact file being edited. Use SHA-guarded updates. Prefer additive files and small commits.
- Treat raw captures and source binaries as immutable. Never delete them to clean up.
- Record every verified discovery in `Saidas/REVERSE_ENGINEERING_STATUS.md`, with source evidence, limits and reproduction steps.
- The user prefers Portuguese technical guidance, exact commands and no unnecessary Git workflow instructions.

## New verified work from 2026-12-24

### Native frame-buffer initialization

- Native 64-bit initializer RVA `0x240240` clears the 24-byte vector header at object `+0x18`.
- It calls storage helper RVA `0xEA0800` with count = width * height and a pointer to a local U32 zero.
- The helper reads the zero fill value and fills each 4-byte pixel element with zero.
- The native destination canvas therefore starts fully transparent in the 64-bit client. 32-bit parity remains unverified.
- Full report: `Saidas/pxg_native_frame_buffer_zero_init_audit_20261224.md`.

### Parser capture repeatability

Inputs:
- `Saidas/pxg_thingtype_post_login_90s_20261224.jsonl`
- `Saidas/pxg_thingtype_login_idle_300s_20261224.jsonl`
- Decrypted KDAT: `Saidas/pxg_kdat_decrypted/things.kdat`
- Segment manifest: `Saidas/pxg_kdat_object_segments.csv`
- Prior strict crosswalk: `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv`

Results:
- 90s capture: 1,676/1,676 parser enter/leave/insert events; Item IDs 100–1775.
- 300s capture: 2,493 enters, 2,492 completed leave/insert events; complete Item IDs 100–2591. Final enter ID 2592 has no leave/insert and must not be counted as complete.
- Every captured 256-byte lookahead window matches decrypted KDAT at `cursor + 8`.
- The 1,676 shared IDs have identical cursors and identical full windows across both captures.
- The 90s completed intervals reproduce the prior crosswalk exactly: 803 full segment containments, 69 partial overlaps, 804 outside.
- The 300s completed intervals reproduce the prior crosswalk exactly: 1,226 full containments, 88 partial overlaps, 1,178 outside.
- All 2,492 completed intervals match the prior status and start/end offsets; all 1,226 full-containment rows map to the same KDAT object index.
- All 2,492 vector insertions pass parser-event pairing, return RVA `0x28ACE1`, category/ID, vector layout, `begin + ID*8` slot, live-range and stored-pointer checks.
- Both logs stop with `duration_elapsed`. The longer capture extends the same Item stream. Do not claim the login screen itself caused the capture stop.
- These logs cover Item only; no Creature/Effect/Missile mappings are produced.
- Report: `Saidas/pxg_parser_capture_repeatability_audit_20261224.md`.

### Native A/B-composed partial frame SPR

New script: `pxg_build_native_kdat_frame_sprites.py`  
Workflow: `.github/workflows/pxg-build-partial-spr.yml`  
Successful build: [Actions run 51635556444](https://github.com/SmiteBoost/pokesprdat/actions/runs/51635556444)  
Artifact: `pxg-redemption-1098-native-frame-sprites`, ID `17788841733`.

Build result:
- 21,194 accepted 1x1 KDAT groups.
- 55,258 high-KIDX KIDX/A/B references.
- 29,613 full native SPR parents.
- 55,258 output reference slots; 54,851 nonblank and 407 blank.
- SPR size 123,672,771 bytes.
- SHA-256: `903d856b24d6e868ff4be033db21eefaeff74e84465acdfccf01b1288ff97061`.
- Independent validator PASS: 54,851 valid RLE records, offsets strictly increasing, last record ends at EOF, zero errors.
- The build uses a zero-filled 32x32 canvas, signed U16 A/B offsets, source origin (0,0), and native clipping. It does not use provisional bottom-right parent tiling.
- The output map links every `group_id/reference_index` to a contiguous SPR slot.
- Exact RGBA deduplication is now implemented. The latest artifact has 33,347 unique slots (33,346 nonblank, one blank) for all 55,258 references; 21,911 reference rows reuse an existing ID. File size 74,686,526 bytes, SHA-256 `810e26e5137000b650d8adf231cb295ca0b381a448068844e0e688ef8ed34eea`; 39.61% smaller than the first non-deduplicated build. It includes a 55,258-row reference map and 33,347-row unique-sprite manifest.
- This is a high-KIDX diagnostic frame bank, not final ThingType-mapped SPR or DAT. Exact partial-alpha float32 rounding and channel order remain unverified.
- Full report: `Saidas/pxg_native_frame_spr_build_20261224.md`.

### Native common KIDX image resolver

- Static 64-bit frame consumer RVA `0x28DC40` passes every selected KIDX to the same resolver RVA `0x29D2F0`; no branch against the observed 2967 low/high boundary appears in the selected-reference path.
- On cache miss, the resolver converts the one-based KIDX to a zero-based index and calls fallback loader RVA `0x29C9F0`.
- The fallback loads one compressed image record: XOR-decoded U16 dimensions (`0xFACE`), zero-initialized pixel buffer via `0x240240`, XOR-decoded payload size (`0xBABACA11`), payload read and decompression. It does not parse KDAT group headers or recursively walk KDAT object references.
- Therefore the low-KIDX object graph is structural evidence only; it does not prove recursive frame composition. The next experiment must hook resolver entry/exit and compare returned image pointers/pixels for representative low and high KIDX values.
- Report: `Saidas/pxg_native_kidx_common_image_resolver_audit_20261224.md`.

## Current important tools and artifacts

- `pxg_build_native_kdat_frame_sprites.py`: native A/B-composed frame SPR builder.
- `pxg_build_redemption_partial_spr.py`: older parent-tile atlas builder; bottom-right alignment is diagnostic/provisional.
- `pxg_export_corrected_kdat_sprite_refs.py`: regenerates 21,194 accepted groups and 55,258 high-KIDX references in CI.
- `pxg_native_blit_geometry.py`: tested native A/B clipping helper.
- `pxg_write_redemption_1098_dat.py`: tested DAT writer; full input mapping/attributes are still incomplete.
- `pxg_crosswalk_native_thingtypes_to_kdat_groups.py`: exact KIDX/A/B sequence matcher; its native CSV input comes from the frame-reference parser capture analysis.
- `pxg_audit_low_kidx_object_graph.py` and `pxg_audit_low_kidx_candidate_sprite_reachability.py`: candidate graph/reachability tools only. Do not treat transitive reachability as proven native recursive rendering.

## Next steps in priority order

1. **Capture complete native ThingType frame vectors.** The repository already contains `run_pxg_thingtype_capture.ps1`, a one-command runner that uses `--capture-frame-references` and `--capture-animation-metadata`. On the user's Windows machine, close PXG and run from repository root:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\run_pxg_thingtype_capture.ps1
   ```
   It defaults to 300 seconds and the user's installed `pxgme.exe` path. Use `-DurationSeconds` to increase the window or `-ExePath` to override the executable. The runner writes the raw JSONL and analysis folder and runs the three crosswalk scripts.
3. **Commit the raw capture and analysis folder.** The Python workflow conditionally runs direct ThingType/KDAT crosswalks only when `Saidas/pxg_thingtype_frame_reference_analysis_20261224/parser_thingtype_candidates.csv` exists. Ensure parser enter/leave pairing, no vector truncation, 12-byte records, pattern-product count and category coverage before using its output.
4. **Review the `pxg-native-thingtype-kdat-crosswalks` artifact.** Use exact single-group sequence matches as direct evidence. Keep concatenated-object matches, ambiguous signatures and candidate ClientID equality clearly labeled; do not promote them automatically.
5. **Resolve low-KIDX behavior natively.** The structural graph reaches 1,697 objects and contains high-KIDX candidate refs, but recursive native rendering semantics are not yet proven. Trace the low-KIDX consumer and validate with representative runtime examples before including low references in the production frame bank.
6. **Build a partial DAT from verified ThingType/group mappings.** Preserve unknown attributes and animation payloads raw. Do not assign final DAT IDs from KDAT object indices or Old/New ClientIDs by assumption.
7. **Validate in Redemption 10.98.** Compare native runtime pixel buffers or screenshots for known frames, then validate the final SPR/DAT pair together.

## Capture caveats

- The current parser captures in `Saidas/pxg_thingtype_login_idle_300s_20261224.jsonl` and `Saidas/pxg_thingtype_post_login_90s_20261224.jsonl` are Item-only partial prefixes, not complete ThingType inventories.
- The getThingTypes attempt-4 pointer inventory contains all four category vectors and 89,157 pointer slots, but it only samples 75 ordinary object bodies. It does not contain all per-object frame-reference vectors.
- The one-command parser runner spawns PXG and refuses to run if `pxgme.exe` is already open. A Frida cleanup warning does not invalidate a fully written raw log, but an unmatched final parser enter must remain explicitly incomplete.
- Do not overwrite older capture attempts. Use new dated/attempt filenames for new raw evidence.

## Recent commits from this work

- `5a2d64a` — native frame-buffer zero initialization audit.
- `9069ada` — parser capture repeatability audit.
- `ad00dfd` / `29f143a` — native frame builder and self-test correction.
- `5732551` — CI integration and first native frame build.
- `a3abc09` — first native frame SPR build report.
- `4a14d90` — deduplicated frame builder workflow validation.
- `36fba19` — deduplicated frame SPR report.
- `65b54b6` — status update for deduplication and common resolver.
- `7d08869` — common KIDX resolver audit.
- `f841704` — evidence index update.
- `78f7fb3` — root README update.

Always re-check the live `main` head and current blob SHA before the next edit because other sessions may push concurrently.
