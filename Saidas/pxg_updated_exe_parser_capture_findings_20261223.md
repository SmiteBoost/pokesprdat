# Updated PXG executable and ThingType parser capture — 2026-12-23

Repository: `SmiteBoost/pokesprdat`
Capture commit: `8c603e54922bd7e74f4ffab4bc73b4e3ede22d8d`

## Executable/build evidence

The newly committed client logs identify the runtime as:

- `pxgme.exe`, x86_64.
- Build timestamp: Fri Dec 18 07:30:03 2026.
- Runtime module image size: 21,606,400 bytes.
- Runtime module base in this capture: `0x7ff65de30000`.
- Hooked parser address: `0x7ff65e0becd0`, using RVA `0x28ECD0`.
- Observed parser caller return address: `0x7ff65e0bace1`, which is RVA `0x28ACE1` relative to this runtime module base.

The hook at RVA `0x28ECD0` is still reached by the updated executable. This validates that the parser hook location remained usable for this build. It does **not** establish that all old static disassembly, other RVAs, or object layouts remain valid; those must be revalidated against the updated binary.

The commit updates `.lam` asset hashes/timestamps and `assets/appbuild.krev`, removes `pxgme.exe.old`, and adds runtime logs/capture artifacts. The executable binary itself is not present as a committed file in this change, so this note uses the runtime log and Frida module metadata as build evidence.

## Parser capture result

Correction: the parser stores category with a byte-width write (`R8B` at `ThingType+0x1C`). The original probe read four bytes at that offset, so upper padding bytes caused false mismatches. Re-reading byte offset `0x1C` from the captured object memory yields 5,963/5,963 category matches; the ID U32 also matches 5,963/5,963.


Input: `Saidas/pxg_thingtype_parser_kdat_join_attempt1.jsonl`
Analyzer output: `Saidas/pxg_thingtype_parser_kdat_join_attempt1_analysis/`

- Parser enter events: 5,963.
- Parser leave events: 5,963.
- Matched enter/leave pairs: 5,963.
- Native ABI argument tuples: 5,963.
- Unique native ThingTypes: 5,963.
- Category observed: Item only.
- IDs observed: 100 through 6062.
- Post-parse category/ID fields match ABI arguments: 5,963/5,963 (category read as U8).
- Post-parse field mismatches: 0.
- Unique KDAT byte-window matches: 0.
- Unique physical KDAT segment joins: 0.

The native parser ABI is strongly supported by the captured RCX/EDX/R8B arguments and post-return object fields. The earlier seven apparent post-parse mismatches were false positives: the probe read a U8 category field as U32. All 5,963 category bytes and IDs match the parser ABI when read at their correct widths. The parser arguments themselves still identify the destination ThingType pointer, category enum and category-local ID for those events.

## Important cursor observation

The InputMessage state is consistent across the capture:

- `mode_flag = 1`.
- `data_ptr = 0x1e512270040`.
- `alternate_reader_ptr = 0`.
- `buffer_length = 5,702,091` bytes.
- First parser cursor: 300.
- Last observed parser cursor before call: 255,970.
- Cursor after the last observed parser call: 256,025.

Thus the capture covers only the first ~256 KB of a ~5.7 MB input buffer (about 4.5%), and only Item IDs 100–6062. It is not a complete category inventory or complete KDAT parse trace. The capture appears to have stopped before the input buffer was exhausted; the logs show a long DAT load, but the parser trace alone does not establish why the observed sequence ended.

The previous probe deliberately captured bytes only for `mode_flag == 0`. That explains every `no_fast_buffer_window` result: the current capture has `mode_flag == 1`, so the analyzer had no bytes to search. The data pointer and cursor are present, but the old static report says nonzero mode may use an alternate reader. Do not infer that `data_ptr + cursor` is authoritative from the pointer alone.

## Instrumentation improvement committed after this capture

The probe now also captures a **diagnostic candidate** byte window from `data_ptr + cursor` when the mode flag is nonzero. It keeps this separate from the established fast-path field. The analyzer searches this candidate window against decrypted KDAT and records its provenance as `diagnostic_data_ptr_cursor_nonzero_mode`.

This is a diagnostic experiment, not a reclassification of the alternate path. A candidate window is accepted for the KDAT join only if it uniquely matches the KDAT bytes, the resulting source offset maps to exactly one validated physical segment, and cursor progression is consistent. The analyzer self-test now covers this nonzero-mode diagnostic path.

## Next actions

1. Extend the Item capture to include the candidate NewServerIds 6,080 and 7,477–8,062, while recording the updated probe's nonzero-mode diagnostic byte window. The prior observed rate was about 19.9 parser calls/second, so 450 seconds should cover roughly 8,900 Item IDs if the load continues at the same rate.
2. Run the analyzer against the decrypted KDAT file `Saidas/pxg_kdat_decrypted/things.kdat`, not the encrypted `assets/things/things.kdat` container. Inspect whether nonzero-mode diagnostic windows match at a stable buffer-base offset and exactly one physical KDAT segment.
3. Compare the candidate NewServerId values against the newly verified parser ID ranges. Do not treat a numeric match alone as proof of object identity; preserve the source-byte/segment evidence.
4. The current trace ends near cursor 256,025 and covers only Item IDs 100–6,062. This targeted capture extends the Item range; it is not expected to reach Creature/Effect/Missile because the native loader parses the Item vector first.
5. Revalidate the parser caller at RVA `0x28ACE1` against the updated executable before using the old static caller layout.

Suggested PowerShell commands from the repository root (use a new attempt number; do not overwrite attempts 1 or 2):

```powershell
py pxg_capture_thingtype_runtime.py --spawn --duration 450 --max-events 10000 --dump-bytes 0x100 --output Saidas/pxg_thingtype_parser_kdat_join_attempt3.jsonl
py pxg_analyze_thingtype_parser_capture.py --input Saidas/pxg_thingtype_parser_kdat_join_attempt3.jsonl --kdat Saidas/pxg_kdat_decrypted/things.kdat --segments Saidas/pxg_kdat_object_segments.csv --output-dir Saidas/pxg_thingtype_parser_kdat_join_attempt3_analysis_decrypted
```

Use a new filename for every capture. If the updated executable has a different location, pass its exact path using `--exe`.

## Security / repository hygiene note

The same commit added `mydata/settings.otml`, which contains account/login credential material and personal client settings. Treat it as sensitive even if some fields look encoded. Remove it from the repository and history, rotate the affected account password, and add local settings/log/minimap paths to `.gitignore` before further uploads. A later deletion commit alone does not erase the earlier copy from Git history.

## Current conclusion

The updated executable still reaches the ThingType parser at RVA `0x28ECD0`, and the new capture provides 5,963 native parser calls with a strong ABI-level identity signal. The attempt-2 KDAT-to-ThingType crosswalk now has 2,336 strict Item mappings, but the updated-executable capture has not yet produced a byte-window match for its nonzero reader mode and covers only ~4.5% of the input buffer. No production DAT manifest or final matching SPR/DAT pair is produced by this result.
