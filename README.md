# PXG files — reverse engineering and SPR/DAT reconstruction

This repository contains the evidence, tools, captures and intermediate assets used to reconstruct the PokeXGames client resources and produce a compatible Redemption 10.98 `things.spr` / `things.dat` pair.

**Status:** work in progress. A native-geometry partial frame SPR and a tested DAT writer exist, but there is not yet a complete, mutually compatible final pair. See [the current reverse-engineering status](Saidas/REVERSE_ENGINEERING_STATUS.md) before running tools or drawing conclusions.

## Start here

- **Windows:** double-click [`ABRIR_PROJETO.bat`](ABRIR_PROJETO.bat) to open the project menu, folders and documentation.
- **Windows decryption:** double-click [`ABRIR_PXG_DESCRIPTOGRAFAR.bat`](ABRIR_PXG_DESCRIPTOGRAFAR.bat) to decrypt a selected PXG client folder into validated KDAT/KIDX and SPR shards.
- [Project dashboard](docs/PAINEL_DO_PROJETO.html) — browser-based navigation for the main tools and reports.
- [PXG resource decryption guide](docs/PXG_RESOURCE_DECRYPTION.md) — folder-based Salsa20/8 decryption and validation. **Validated on the committed client: 45 SPR shards / 294,858 records and both K resources; all 47 outputs match saved decrypted references byte-for-byte.**
1. [Current status and blockers](Saidas/REVERSE_ENGINEERING_STATUS.md) — authoritative rolling status.
2. [Continuation handoff](Saidas/CONTINUATION_HANDOFF_20261224.md) — coordination notes for parallel sessions.
3. [Repository structure and safe organization policy](docs/REPOSITORY_STRUCTURE.md).
4. [Saidas evidence directory index](Saidas/README.md).
5. [Evidence index](docs/PROJECT_INDEX.md).

## Current technical facts

- The native ThingType parser is at PE RVA `0x28ECD0`; the native switch has 185 cases.
- The native `ThingCategory` enum is Item=0, Creature=1, Effect=2, Missile=3, Invalid=4. The static loader loop passes each category-local vector index as the parser ID and stores the resulting pointer at that same 8-byte vector slot. Item parsing starts at ID 100; Creature, Effect and Missile start at ID 1. See `Saidas/pxg_native_thingtype_parser_callers_20261223.md`.
- The attempt-2 runtime parser capture proves 2,336 KDAT physical-segment → native Item ID mappings across 91 KDAT objects; 2,351 captured Item IDs remain unassigned to a strict segment.
- Native RTTI resolved 21/21 parser-referenced vtables; see the RTTI audit linked in the evidence index.
- KDAT object index, OldClientId, NewServerId and native ThingType ID remain distinct namespaces; never equate them without an evidence-backed crosswalk.
- KIDX indices, native SPR parent IDs and final contiguous Redemption SPR IDs are distinct namespaces.
- Attempt-2 frame-group parsing found two KIDX namespaces: low values reference KDAT objects (2,713 tuples) and high values reference SPR parents (6,454 tuples); 22 groups mix both. Low KIDX values must not be flattened directly into SPR IDs. The low-reference graph is being exported for analysis.
- Native A/B are signed pixel-space destination offsets (A=X, B=Y); the native clipping geometry and transparent destination initialization are now confirmed. Exact float32 partial-alpha rounding and channel order still need a native pixel-buffer comparison.
- A native-geometry, exact-RGBA-deduplicated partial frame SPR was independently validated on 2026-12-24: 33,347 unique slots (33,346 nonblank, one blank) cover all 55,258 high-KIDX reference rows from 21,194 groups. The file is 74.7 MB, 39.61% smaller than the non-deduplicated build; 21,911 reference rows reuse an existing sprite ID. The full reference map and unique-sprite manifest are in the Actions artifact. It is not a final ThingType-mapped SPR.
- The native frame consumer passes every selected KIDX through the same image resolver; the inspected 64-bit path has no low/high threshold branch. The low-KIDX structural graph therefore does not prove recursive rendering. Runtime resolver output for low and high values is still required.
- Never describe partial output or a self-tested writer as a completed asset pair.

## PXG resource decryption

The repository now includes a folder-based PXG resource decryptor. It uses the native Salsa20/8 transform already recovered in `pxg_salsa20_8.py`:

- `things.kdat` and `things.kidx` are transformed with their basename-derived K-resource key and accepted only when the size/Adler-32 envelope validates.
- Each `thingsN.spr` keeps its unknown 4-byte prefix intact, parses masked `<HHI` record headers (`width/height XOR 0xFACE`, `compressed_size XOR 0xBABACA11`) through EOF, then transforms each payload with the captured sprite Salsa20/8 key/nonce and validates ZLIB plus exact RGBA dimensions.
- The Windows UI starts with `ABRIR_PXG_DESCRIPTOGRAFAR.bat`; the CLI is `py pxg_decrypt_client_folder.py "C:\\Games\\PokeXGames"`.
- Results are written to a timestamped, Git-ignored directory under `Saidas/pxg_resource_decrypt_runs/`, with a manifest and one CSV report per SPR shard. The run folder is a compatible `--root` for SPR report auditing tools.

Important: decrypted `things.kdat`/`things.kidx` are still PXG-native resources, not a standard Redemption `things.dat`. Decrypted SPR files remain separate PXG shards, not the final combined Redemption `things.spr`. The native ThingType/KIDX crosswalk and Redemption builders remain required. See [the detailed guide](docs/PXG_RESOURCE_DECRYPTION.md).

## Runtime capture: ThingType parser

Frida probe: [`pxg_capture_thingtype_runtime.py`](pxg_capture_thingtype_runtime.py).

From a PowerShell terminal in the repository root:

```powershell
py -m py_compile pxg_capture_thingtype_runtime.py
py pxg_capture_thingtype_runtime.py --spawn --duration 180
```

If startup under Frida is not possible, start PXG normally and attach:

```powershell
py pxg_capture_thingtype_runtime.py --duration 180
```

The JSONL output is written under `Saidas/`. Review the trace before changing hook offsets or inferring argument meanings.


## Runtime capture: native getThingTypes category vectors

The retail PXG client may not expose an interactive Lua terminal. Do not assume that a normal in-game "Console" or chat panel can execute Lua. Use the read-only Frida probe instead:

1. Open PXG and enter the game world.
2. In PowerShell at the repository root, verify Frida is installed with py -m pip show frida. If it is missing, install the tested version with py -m pip install frida==17.5.1.
3. Run py pxg_capture_thingtypes_getter.py --process pxgme.exe --duration 300.
4. While the probe is attached, open the PXG interface that loads the animation/effect/missile preview lists. The hook validates the exact native code signature before attaching.
5. Send Saidas/pxg_getthingtypes_runtime_capture.jsonl back for analysis.

If more than one PXG process is open, obtain its PID with Get-Process pxgme and pass --pid <PID>. If attachment is denied, close PXG and retry PowerShell as Administrator.

The updated probe records the four 24-byte MSVC-style vector headers and reads the raw 8-byte element pointer arrays after validating pointer order, alignment, size limits, and readable memory bounds. Save to an explicit attempt file so earlier successful logs are not overwritten. For a clean repeat capture and analysis, run:

~~~powershell
py pxg_capture_thingtypes_getter.py --process pxgme.exe --duration 300 --output Saidas/pxg_getthingtypes_runtime_capture_attempt3.jsonl
py pxg_analyze_getthingtypes_runtime_capture.py --input Saidas/pxg_getthingtypes_runtime_capture_attempt3.jsonl
~~~

The analyzer exports category/index/object-pointer CSV rows. These are object addresses, not numeric ThingType IDs; their ID field still needs native layout analysis. A log with no getthingtypes_inventory event or incomplete vectors is not a successful inventory.

## One-command runtime capture: native ThingType frame references

The next important runtime dataset is the full per-ThingType KIDX/A/B vector, plus Animation and ThingAnimationTypes metadata. The repository includes a one-command PowerShell runner:

1. Close PXG completely.
2. Open PowerShell in the repository root.
3. Run:

```powershell
powershell -ExecutionPolicy Bypass -File .\\run_pxg_thingtype_capture.ps1
```

The runner spawns `pxgme.exe`, captures parser output and frame-reference vectors for up to 300 seconds, analyzes the JSONL, rebuilds the KDAT gap/A4 inputs, and runs the native crosswalk scripts. The default executable path is the installed PXG path used by this workspace. Override it with `-ExePath`; increase the capture window with `-DurationSeconds`. Do not start PXG manually before running the script: it refuses to spawn over an existing process.

The output is:
- `Saidas/pxg_thingtype_frame_reference_capture_20261224.jsonl`
- `Saidas/pxg_thingtype_frame_reference_analysis_20261224/`

The capture is not complete until parser enter/leave counts, vector count/pattern products, truncation flags and category coverage have been checked. Commit the raw capture and analysis folder so CI can reproduce the native ThingType/KDAT group crosswalks.

### Full live ThingType frame snapshot

The startup parser capture above is not enough to inventory every already-loaded ThingType. A second runner attaches to a running PXG process and snapshots the four native `getThingTypes(category)` vectors plus every unique object's 12-byte KIDX/A/B frame-reference vector.

1. Start PXG and reach the screen where animation/effect preview lists can be opened.
2. Open PowerShell in the repository root.
3. Run:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_pxg_thingtype_snapshot.ps1
```

The runner attaches to the existing `pxgme.exe`; it does not spawn a second client. After it attaches, open or reopen the animation/effect preview list to trigger the getter, then leave it open through the 20-second resolver observation window after the frame snapshot completes. It captures all four category pointer arrays, saves the first `0xC8` bytes of each unique ThingType object, reads frame vectors at `ThingType + 0xB0`, validates vector bounds and the five-field pattern product, and hooks the common KIDX image resolver to record decoded image dimensions and pixel-vector validity for keys used by the renderer. It then builds the ordered KIDX/A/B candidate crosswalk.

Default outputs:
- `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl`
- `Saidas/pxg_thingtype_frame_reference_snapshot_analysis_20261224/` (includes `thingtype_object_memory.csv`, `kidx_image_resolver_results.csv` and their summaries)

The runner refuses to overwrite existing attempts. Use `-OutputPath` and `-AnalysisDir` for a new attempt. This is a raw data-capture step, not a fully decoded DAT schema. The object-memory CSV preserves inline bytes but does not decode every attribute or capture all pointed-to dynamic structures; it also does not replace the startup parser capture for Animation and ThingAnimationTypes metadata. See [the snapshot tool report](Saidas/pxg_native_thingtype_frame_snapshot_tool_20261224.md).

## Working rules

- Re-check the live `main` head before every write: multiple sessions may work in this repository.
- Fetch the latest file and its current blob SHA before updating it. Never overwrite from a stale snapshot.
- Keep commits small and additive; record evidence, limitations and reproduction commands.
- Do not delete captures, binaries, source assets or reports as a cleanup shortcut.
- Do not move scripts until their imports, relative paths, CI workflows and user commands have been migrated and tested.
- Unknown binary fields must be retained verbatim until their meaning and target-client serialization are proven.

## Scope

The immediate goal is a complete, validated `things.spr` and `things.dat` pair for the pinned Redemption 10.98 target, including a correct contiguous sprite-ID map, ThingType IDs/categories, attributes, frame groups and animation conversion.


### Frida capture troubleshooting

If the probe reports actual_signature: null, download the latest pxg_capture_thingtypes_getter.py from the repository. The current script uses Frida's NativePointer readByteArray API and includes a read_diagnostic in signature failures. A null signature is a memory-read failure, not proof of a different PXG build. Do not edit the RVA or expected signature based only on a null result.


### Frida capture: TypeError no setter for property

If a run passes signature validation and captures at least one getThingTypes return but logs TypeError: no setter for property, download the latest probe. Earlier versions assigned to Frida's built-in read-only InvocationContext.threadId property. The latest script does not access InvocationContext.threadId; it records the callback thread using Process.getCurrentThreadId().
