# Targeted KIDX resolver context capture (2026-12-24)

## Why this change was needed

The attempt-2 capture recorded 31 resolver calls, but every row had `context_valid=false`. The earlier probe tried to recover the ThingType and selected frame record only from R14/R15 at resolver entry. That produced no usable join, so those rows could validate image-buffer structure but could not identify which ThingType reference was being rendered.

The static consumer audit independently established that frame consumer RVA `0x28DC40` keeps the ThingType pointer in R14 and the selected 12-byte frame-reference record in R15. It calls the shared resolver at two sites: `0x28DD61` and `0x28DFB5`.

## Instrumentation improvement

The Frida agent now hooks both consumer callsites in addition to the shared resolver:

- At each callsite, capture R14 (ThingType), R15 (selected record), and R8D (KIDX argument).
- Validate that R15 lies on the ThingType frame-reference vector at `+0xB0/+0xB8`, is aligned to the 12-byte record stride, and contains the same KIDX as R8D.
- Store the callsite context by thread ID.
- At resolver entry, consume the pending context only when its KIDX matches the resolver argument. Otherwise, retain the resolver-entry diagnostic path.
- Each resolver result now carries `context_source`; a successful join should report `consumer_callsite`, `context_valid=true`, the ThingType pointer, record pointer, reference index, KIDX, A and B.

This avoids treating unrelated callers of the shared resolver as ThingType frame draws. It also preserves uncontextualized resolver observations rather than discarding them.

## Resolver-only mode

The previous runner always attempted to read all 89,055 unique ThingType objects before observing resolver calls. That full snapshot was slow and is unnecessary for a narrowly targeted render test.

The PowerShell runner now supports `-ResolverOnly`. It skips the full frame-reference object snapshot and runs only the resolver observation. The Python probe allows resolver capture without the full frame snapshot and does not require the frame-snapshot summary event in this mode.

Example from the repository root, with PXG already open:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_pxg_thingtype_snapshot.ps1 -ResolverOnly -DurationSeconds 90 -OutputPath "Saidas\pxg_resolver_only_item100_20261224.jsonl"
```

After the probe attaches, navigate to the preview that actually renders Item ThingType 100 and open/reopen it during the observation window. Item 100 is a useful first target because the existing partial snapshot shows its native frame vector contains low KIDX 1–16, each with A=0 and B=0. Do not assume the preview list automatically renders Item 100; the target must be selected/rendered.

Inspect `kidx_image_resolver_result` JSONL records. The decisive evidence is:

- `context_source == "consumer_callsite"`
- `context_valid == true`
- `kidx_argument_matches_record == true`
- `low_high_namespace == "low"` for the low-key test
- `image_resolved == true` and `pixel_count_matches_dimensions == true`

A low-key row meeting these conditions proves that specific low KIDX resolves to a decoded image for that ThingType frame. A null/invalid image result is evidence only for that observed key and call; it does not establish the behavior of every low KIDX.

## Validation and limits

The Python self-test now builds both full-snapshot and resolver-only agents and checks that both consumer callsite RVAs are present. CI also parses the generated Frida JavaScript and PowerShell runner. The live resolver capture has not yet been performed with this improved correlation, so no low-KIDX resolution claim is made here.
