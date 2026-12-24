# Native ThingType frame-reference capture (2026-12-24)

## Purpose

The parser and consumer disassembly now establishes:

- ThingType dimensions are stored at `+0x4C/+0x50`.
- Pattern/count bytes are at `+0x70/+0x74/+0x78/+0x7C/+0x80`.
- The parsed frame-reference vector is at `+0xB0/+0xB8/+0xC0`, with 12-byte records `U32 KIDX | U32 A | U32 B`.
- A/B are signed pixel-space destination offsets (A=X, B=Y) in the native blitter.
- The vector count must equal the product of the five pattern/count bytes.

The updated Frida capture can read these fields directly after parser return. This bypasses the incomplete InputMessage-to-KDAT segment crosswalk when building the direct mapping from native ThingType category/ID to its KIDX/A/B references.

## Capture command

Run from the repository root on Windows. Close the existing PXG client first so the capture can start before resource parsing. The updated script spawns PXG with the executable directory as its working directory, while keeping the output path relative to the repository.

```powershell
py pxg_capture_thingtype_runtime.py --spawn --exe "C:\Users\iago_\AppData\Local\Programs\PokeXGames\pxgme.exe" --duration 300 --max-events 10000 --dump-bytes 0x100 --capture-vector-insertions --max-vector-events 10000 --capture-frame-references --capture-animation-metadata --output "Saidas\pxg_thingtype_frame_reference_capture_20261224.jsonl"
```

The capture records:
- category and category-local ThingType ID;
- parsed width/height at `+0x4C/+0x50`;
- the five pattern/count bytes;
- vector begin/end/capacity and record count;
- every parsed native KIDX/A/B record (up to 4,096 per ThingType);
- native Animation metadata at ThingType `+0x520` (U8 mode, bool, U16 delay);
- the U32 time-offset field at ThingType `+0x59`, used by native animation consumers when mode is 1;
- native ThingAnimationTypes metadata at ThingType `+0x3A8` (U32 vector, trailing U16, bool);
- a check that vector count equals the product of the five pattern/count fields;
- the verified post-store category-vector insertion event.

The output is JSONL and is written incrementally. A Frida cleanup timeout warning does not invalidate an already written capture.

## Analyze command

After capture:

```powershell
py pxg_analyze_thingtype_parser_capture.py --input "Saidas\pxg_thingtype_frame_reference_capture_20261224.jsonl" --output-dir "Saidas\pxg_thingtype_frame_reference_analysis_20261224"
```

Expected outputs:
- `parser_capture_summary.json`
- `parser_thingtype_candidates.csv` — one row per parser event, with dimensions, pattern fields and the full reference vector serialized as JSON.
- `thingtype_frame_references.csv` — one row per KIDX/A/B reference, joined to category, ThingType ID, dimensions and pattern/phase fields.
- `parser_thingtype_candidates.csv` also includes the raw Animation, ThingAnimationTypes and ThingType `+0x59` offset fields/JSON.

The flattened CSV labels KIDX values below 2967 as `low_kdat_object_candidate` and values at/above 2967 as `high_spr_parent_candidate`. These labels are audit candidates only; the native dispatch boundary is still unproven.

## Direct KDAT group crosswalk

Run the exact-sequence matcher:

```powershell
py pxg_crosswalk_native_thingtypes_to_kdat_groups.py
```

It compares each complete native ThingType vector against KDAT frame-group KIDX/A/B sequences. Exact single-group matches also require the five pattern/count fields and sprite count to agree. It writes:
- `pxg_native_thingtype_kdat_group_crosswalk_20261224.csv`
- `pxg_native_thingtype_kdat_group_crosswalk_summary_20261224.json`

Statuses distinguish exact single-group matches, exact concatenated-object candidates, ambiguous duplicate signatures, metadata mismatches and no exact match. Exact sequence matches are direct crosswalk evidence; concatenated matches remain weaker because group concatenation order is inferred from physical offsets. Candidate Item-ID equality is reported separately and does not by itself prove the object-to-ThingType mapping.

## Validation gates

Do not use the capture as a complete inventory unless:
1. parser enter/leave counts match;
2. post-parse category/ID fields match parser ABI arguments;
3. vector byte length is divisible by 12;
4. vector record count matches the five-field product;
5. no frame-reference vector was truncated;
6. category/ThingType ID coverage is compared with the known native ID inventory.

This capture should provide the direct per-ThingType reference graph needed to connect KDAT low-object candidates to actual native ThingTypes and to reproduce the native frame composition path.

## Animation metadata crosswalk

To map captured Animation nodes to KDAT 0x00A4 tail records, first regenerate the physical-gap and A4 occurrence exports, then run the exact metadata matcher:

```powershell
py pxg_audit_kdat_true_intergroup_gaps.py
py pxg_audit_kdat_a4_animation_tail.py
py pxg_crosswalk_native_animation_to_kdat_a4.py
py pxg_crosswalk_native_thing_animation_types_to_kdat.py
```

The matcher uses phase count, first U8, normalized bool and U16 interval, and reports ambiguous duplicate keys separately. It also checks the existing candidate Item-ID crosswalk against the captured native ThingType ID; that equality is a validation signal, not an assignment rule. The Python workflow now runs both direct crosswalks automatically when the parser capture analysis CSV is committed.

Capture scope note: ThingAnimationTypes is currently read as a single 0x28-byte node snapshot from ThingType `+0x3A8`. The parser passes the previous pointer to helper `0x28B8B0`; no in-node next pointer exists at `+0x28`, so the capture intentionally does not traverse beyond the current node. The helper's container/retention behavior is a separate native-analysis item.

The final command performs an exact-byte search for the runtime ThingAnimationTypes payload (tag 0x0075, count, U32 vector, trailing U16 and bool) in the decrypted KDAT file, then maps exact matches to physical object segments. Empty vectors and repeated byte matches remain explicitly ambiguous. The workflow runs this crosswalk automatically when the native capture analysis CSV is committed.

## One-command PowerShell runner

From the repository root, with PXG closed, run:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_pxg_thingtype_capture.ps1
```

The runner checks the executable and Python launcher, spawns PXG with the Frida capture, analyzes the JSONL, rebuilds the KDAT gap/A4 audit inputs, and runs the three native crosswalks. It stops on a failed step and prints the exact output paths. To capture only (without local crosswalks), add `-SkipCrosswalks`; to change the executable path or capture duration, pass `-ExePath` or `-DurationSeconds`.
