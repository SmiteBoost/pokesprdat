# KIDX 2 runtime capture: focused analyzer

Date: 2026-12-25

## Purpose

The script pxg_analyze_kidx2_runtime_capture.py is a small, fail-closed analyzer for the unresolved low key KIDX 2. It separates the target request from unrelated uses of the same numeric key.

The target identity is fixed to:

- KIDX: 2
- Native category: Item (0)
- Native ThingType ID: 100
- Expected frame-vector reference index: 1 (zero-based)

## Why a focused analyzer is useful

The existing Frida probe already captures the relevant native path. It records:

- validated UIItem renderer context, including ThingType identity and frame reference;
- resolver result and image-buffer metadata;
- fallback lookup entry;
- KIDX-1 table row, reader index, reader offset and reader pointer;
- actual fallback seek and whether reader/offset match the table;
- fallback return pointer when no seek is observed.

The earlier broad captures did not contain a valid Item 100 context. A focused report must therefore distinguish "not observed" from "observed and failed". This analyzer does not infer failure from missing events and does not infer success from the structural offset alone.

## Run

From the repository root after producing a new capture with the existing probe:

~~~powershell
py .\pxg_capture_thingtypes_getter.py --process pxgme.exe --duration 120 --capture-kidx-resolver --resolver-observation-seconds 20 --max-resolver-contexts 50000 --output "Saidas\pxg_kidx2_item100_runtime_20261225.jsonl"
py .\pxg_analyze_kidx2_runtime_capture.py --input "Saidas\pxg_kidx2_item100_runtime_20261225.jsonl" --output "Saidas\pxg_kidx2_item100_runtime_analysis_20261225.json"
~~~

The UIItem capture must be performed while an ordinary client action is actually rendering native Item ThingType 100. Keep the item visible during the capture and refresh/reopen the relevant UI surface if possible. Do not assume a server item ID of 100 is the same as native ThingType ID 100.

## Status meanings

| Status | Meaning |
|---|---|
| NOT_OBSERVED | No fallback or resolver-context event matched Item category / ThingType 100 / KIDX 2. This is not evidence of failure. |
| FALLBACK_OBSERVED_WITHOUT_VALID_ITEM100_CONTEXT | KIDX 2 appeared in fallback events, but the events did not identify the target native ThingType. |
| RESOLVER_CONTEXT_OBSERVED | A valid UIItem context was captured, but no matching fallback event or resolved image result was captured. |
| RUNTIME_PATH_OBSERVED_UNRESOLVED | A valid target context and fallback lookup/seek were captured, but no resolved image result was reported. Inspect reader, offset, seek match and return behavior before drawing conclusions. |
| RESOLVED | A target context event reports image_resolved=true. This proves a dimensioned image result was observed for this request; retain its width/height/pixel metadata for validation. |

A seek is table-consistent only when both reader_pointer_matches_table and seek_offset_matches_table are true. A fallback lookup without a seek is retained separately; it may represent a cache/descriptor path and is not automatically a failure.

## Validation

Run:

~~~powershell
py -m py_compile .\pxg_analyze_kidx2_runtime_capture.py
py .\pxg_analyze_kidx2_runtime_capture.py --self-test
~~~

The self-test checks a resolved Item 100/KIDX 2 path, validates the table-match counters, and ensures a KIDX 2 event for another ThingType is not misattributed to Item 100.

## Current evidence boundary

No new PXG runtime capture is included by this tool commit. Existing evidence remains:

- Item 100 has 16 native frame references, KIDX 1..16; KIDX 2 is reference index 1.
- The decrypted KIDX pointer for key 2 is offset 4, inside the external KDAT header's Adler-32 field.
- KIDX 1 and 3..16 match their same-index physical KDAT object-segment starts.
- No previously audited runtime capture exercised KIDX 2 with a validated Item 100 context.

The analyzer is an evidence organizer, not a resolver implementation. Do not rewrite the KIDX pointer, create a synthetic object at offset 4, or modify production SPR/DAT until a runtime result identifies the actual lookup and returned buffer.
