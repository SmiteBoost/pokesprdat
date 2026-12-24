# Continuation handoff — 2026-12-24

Repository: `SmiteBoost/pokesprdat`  
Active branch: `main`  
Primary goal: produce a complete, mutually compatible Redemption 10.98 `things.spr` + `things.dat` pair from PXG resources.

## Repository identity and coordination

- The current working repository is `SmiteBoost/pokesprdat`. The older `SmiteBoost/pxgfiles` URL is no longer the active working tree; do not commit new work there.
- Multiple ChatGPT sessions may work on `main`. Before every write, fetch the current branch head and the latest blob SHA for the exact file being edited. Use SHA-guarded updates. Prefer additive files and small commits.
- Treat raw captures and source binaries as immutable. Never delete them to clean up.
- Record every verified discovery in `Saidas/REVERSE_ENGINEERING_STATUS.md`, with source evidence, limits and reproduction steps.
- Resolver-enabled full ThingType snapshot pipeline CI validation passed in [Actions run 51640377754](https://github.com/SmiteBoost/pokesprdat/actions/runs/51640377754): Python compile, generated Frida JavaScript syntax, PowerShell runner syntax, candidate-builder self-tests and KDAT audit all succeeded. Live capture still requires the user's running PXG client.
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

1. **Capture all native ThingType frame vectors.** Start PXG and reach the screen where animation/effect preview lists can be opened. From the repository root run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\run_pxg_thingtype_snapshot.ps1
   ```
   This runner attaches to the already-running `pxgme.exe`; it does not spawn another client. After the probe attaches, open or reopen the animation/effect preview list to trigger `getThingTypes(category)`, then leave it open through the 20-second resolver observation window after the frame snapshot completes. The probe snapshots all four category pointer arrays, captures the first `0xC8` bytes of each unique ThingType object, and reads its vector at `ThingType + 0xB0`, with 12-byte KIDX/A/B records. The analyzer cross-checks the raw vector-header pointers against the parsed pointers. It also hooks the common resolver and records image pointer, width/height, pixel count and vector validity for KIDX values requested by the frame renderer. It validates the full inventory, vector bounds, pattern product and truncation. Default raw output is `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl`; analysis goes to `Saidas/pxg_thingtype_frame_reference_snapshot_analysis_20261224/`.
2. **Preserve and commit the raw snapshot.** Commit `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl`; the CI workflow rebuilds `parser_thingtype_candidates.csv`, flattened frame references and the ordered KIDX/A/B crosswalk. The runner also creates the analysis folder locally. CI artifacts are `pxg-getthingtypes-frame-reference-snapshot` and `pxg-native-thingtype-kdat-group-crosswalk`. The runner refuses to overwrite an existing capture; use `-OutputPath` and `-AnalysisDir` for a later attempt.
3. **Review exact ThingType/KDAT group matches.** Use exact ordered KIDX/A/B sequence matches as direct evidence. Keep concatenated-object matches, ambiguous signatures and candidate ClientID equality clearly labeled; do not promote them automatically.
4. **Review the runtime common-resolver results.** The new snapshot runner already hooks resolver RVA `0x29D2F0` after verifying the consumer/resolver signatures. Inspect `kidx_image_resolver_results.csv` and `kidx_image_resolver_summary.json`; prioritize low KIDX (1–2966) rows with `context_valid=true` and `snapshot_reference_match=true`. A non-null image pointer with `image_vector_valid=true` and `pixel_count_matches_dimensions=true` is direct evidence that the low key resolves as an image in this path. If no low keys were observed, open a preview for a ThingType known to contain low references and repeat with a new output path.
5. **Decode the full ThingType attributes and animation metadata.** The new `thingtype_object_memory.csv` provides raw `0xC8`-byte inline object images, but it is not yet a decoded DAT schema and does not capture every pointed-to dynamic structure. Use the raw bytes plus parser/consumer field audits to label attributes (flags, speed, light, elevation, displacement, etc.), then capture Animation/ThingAnimationTypes structures and link each phase to native frame references. Use `run_pxg_thingtype_capture.ps1` with the client closed when fresh startup parser metadata is needed.
6. **Build a partial DAT from verified ThingType/group mappings.** Preserve unknown attributes and animation payloads raw. Do not assign final DAT IDs from KDAT object indices or Old/New ClientIDs by assumption.
7. **Validate in Redemption 10.98.** Compare native runtime pixel buffers or screenshots for known frames, then validate the final SPR/DAT pair together.

## Capture caveats

- The current parser captures in `Saidas/pxg_thingtype_login_idle_300s_20261224.jsonl` and `Saidas/pxg_thingtype_post_login_90s_20261224.jsonl` are Item-only partial prefixes, not complete ThingType inventories.
- The getThingTypes attempt-4 pointer inventory contains all four category vectors and 89,157 pointer slots, but only samples 75 ordinary object bodies. The new live snapshot probe now captures the full per-object frame-reference vectors from those pointer arrays.
- The startup parser runner `run_pxg_thingtype_capture.ps1` spawns PXG and refuses to run if `pxgme.exe` is already open. The live getter snapshot runner `run_pxg_thingtype_snapshot.ps1` does the opposite: it requires one already-running PXG process and attaches to it. A Frida cleanup warning does not invalidate a fully written raw log, but an unmatched final parser enter must remain explicitly incomplete.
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
- `766b80b` — optional full frame-reference snapshot mode in getter probe.
- `fb5e01d` — frame snapshot candidate builder.
- `fb6b56e` / `fcc57f8` — Frida JS syntax and CI integration.
- `d0b73e7` — live snapshot tool report.
- `ed948ce` — README update for live snapshot runner.
- `92fa082` — strict snapshot summary gate in the PowerShell runner.
- `935f695` — CI crosswalk gate on complete snapshot status.
- `1235e33` — snapshot tool report update.
- `aeec864` / `f9a437c` / `0bcad83` — native resolver signature checks and runtime image hook.
- `7f78620` — resolver capture CLI and observation window.
- `e3d2b17` / `33c4bd3` / `556ec44` — resolver result cross-reference and CSV exports.
- `7f08143` / `7bd1ff2` — one-command runner includes resolver capture.
- `6577907` / `da1a146` — resolver snapshot documentation updates.
- `99e6f93` — require pixel count to match image dimensions.
- `4dfa6ef` / `e919354` — upgrade repeated KIDX rows when a later call resolves successfully.
- `1f96c25` — report getter absence before snapshot/resolver timeout.
- `4d62888` / `ef0fe96` — keep preview UI open through resolver observation window.
- `57466b7` / `1fba30a` / `780ec07` — tighten runtime resolver evidence criteria and update static audit/report.
- `c64ddba` / `1f0cb18` — record final CI success in status and snapshot tool report.
- `0b5d994` — document the four-category pointer inventory baseline.
- `a6cbf4c` / `2c06f9f` / `9682599` — capture, validate and export raw `0xC8` ThingType object memory.
- `dbedc72` / `2a31556` — report object-memory completeness and document the one-command runner.
- `c6d9e34` — show the required 20-second preview observation window in the runner.
- `10b72ad` / `e6235f4` / `6b22b1a` — document raw object-memory outputs and limitations.
- `8bcf3cd` / `dd2312d` / `7898c9b` / `19cc85d` / `0d46e91` — update README, handoff and status for remaining DAT attribute work.
- `1d2964c` / `ae9b93f` — record passing CI validation for the object-memory extension.
- `83bb979` — validate raw object vector-header pointers against parsed pointers.
- `fa93df5` — validate captured object and reference totals against the completion event.
- `4125166` / `b5d5652` / `ec43f18` / `1508fac` — document the added integrity checks and update README/status/report.
- `ac4b98c` / `e995845` — document and record the vector-header integrity check.
- `f841704` — evidence index update.
- `78f7fb3` — root README update.

Always re-check the live `main` head and current blob SHA before the next edit because other sessions may push concurrently.
