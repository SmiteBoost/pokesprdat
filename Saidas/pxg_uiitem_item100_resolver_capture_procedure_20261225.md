# Item 100 UIItem resolver capture procedure

Date: 2026-12-25
Target: Item ThingType 100, low KIDX references 1..16
Purpose: observe the actual runtime resolution path for the low-KIDX frame references without requiring a dedicated ThingType viewer.

## Existing capture capability

The current `pxg_capture_thingtypes_getter.py` already hooks the two resolver callsites inside the native UIItem ThingType renderer:

- RVA `0x293158`, frame-reference pointer taken from RBP.
- RVA `0x29364C`, frame-reference pointer taken from RDI.

At each callsite, the probe reads the ThingType pointer from RBX, the KIDX from R8, the selected 12-byte frame record, and the ThingType ID/category passed on the stack. It validates that the record KIDX matches the resolver argument and that the stack ID/category match the pointed ThingType. Valid events are tagged `context_source=uiitem_thingtype_renderer_callsite`.

The resolver hook carries this context into the resolver result and fallback events. Thus this path can identify an Item 100 request from an ordinary UIItem rendering action; no custom preview window is required.

## Why the previous capture did not answer Item 100

The 2026-12-25 resolver-only capture was intentionally exercised around Item 383. It recorded no fallback/seek for KIDX 2 and did not establish whether Item 100's low KIDX values are cached, decoded, or rejected. The UIItem hook exists in the current probe, but the previous capture did not contain a valid Item 100 context.

## Reproduction

1. Open PXG normally and leave it at a screen where an ordinary action can cause the target item to be drawn in an inventory, item slot, container, shop list, or another UIItem surface.
2. From the repository root, run this command in PowerShell. It writes a new file and refuses no prior capture because the filename is unique:

```powershell
py .\pxg_capture_thingtypes_getter.py --process pxgme.exe --duration 120 --capture-kidx-resolver --resolver-observation-seconds 20 --max-resolver-contexts 50000 --output "Saidas\pxg_uiitem_item100_resolver_capture_20261225.jsonl"
```

3. Once the probe reports that it is attached/ready, perform the ordinary client action that displays the actual target item. Keep the item visible and, if practical, refresh or reopen the UI surface once so the renderer executes during the capture.
4. Preserve the JSONL unchanged and provide it for analysis. Do not overwrite earlier captures.

## Events to inspect

Filter for all of the following:

- `kind` in `kidx_image_resolver_context_result`, `kidx_image_resolver_context_update`, `kidx_image_resolver_context_image_update`, `kidx_fallback_lookup_enter`, `kidx_fallback_seek`, or `kidx_fallback_lookup_without_seek`.
- `context_source=uiitem_thingtype_renderer_callsite` and `context_valid=true` for resolver-context rows.
- `thingtype_category=0` and `thingtype_id=100`.
- KIDX 1..16, retaining `reference_index`, A/B, cache/result state, fallback return pointer, reader index/offset, and image dimensions/pixel-vector fields.

A valid Item 100 context with a resolver result but no fallback seek may indicate a cache hit or a fallback path that does not seek; it is not evidence that the KIDX is invalid. A fallback lookup without a seek also must not be treated as a failure without examining its return pointer and resolver result.

## Limits

This is a capture procedure, not a runtime result. No behavior for KIDX 1..16 is claimed yet. In particular, KIDX 2 remains unresolved: its decoded KDAT offset is 4 (inside the container header), but that structural fact does not establish how the native UIItem resolver handles it. Do not synthesize a sprite or alter production DAT/SPR data based on this alone.
