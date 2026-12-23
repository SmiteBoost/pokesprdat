# Native ThingType parser capture: correlation experiment

Date: 2026-12-23

## Objective

Connect a native parser invocation at PE RVA `0x28ECD0` to the actual destination ThingType object and its category-local ID. This is the most direct remaining experiment for the KDAT → ThingType ownership problem.

## Why this hook is useful

The parser switch at `0x28ECD0` is the native U16 attribute-dispatch path. The live category vectors have already been captured, and 75 ordinary object snapshots verified:
- U32 at ThingType object offset `+0x1C` is the native category enum (Item=0, Creature=1, Effect=2, Missile=3).
- U32 at offset `+0x20` is the category-local ThingType ID.

If the parser's RCX register is the destination ThingType `this` pointer, its bounded entry snapshot should expose those fields directly. This ABI interpretation is a hypothesis to test with the capture; it is not assumed by the analyzer.

## Probe update

`pxg_capture_thingtype_runtime.py` now records `this.returnAddress` as `return_address` for every `thingtype_parser_enter` event. This identifies the native caller site, allowing events to be grouped by the code path that initiated parsing.

The existing probe already captures RCX, RDX, R8, R9, stack bytes and bounded memory at those addresses. Use a 0x100-byte snapshot so the `+0x1C/+0x20` candidate fields are included.

## New analyzer

`pxg_analyze_thingtype_parser_capture.py` reads the JSONL events and checks only the RCX snapshot at offsets `+0x1C/+0x20`. It classifies a row as a **candidate** only if:
- category is one of the four native enum values; and
- ID falls inside the captured native category-vector range (Item 100–70400, Creature 1–11420, Effect 1–6543, Missile 1–790).

It exports:
- `parser_capture_summary.json` — event counts, candidate counts, category distribution and caller return-address histogram;
- `parser_thingtype_candidates.csv` — one row per parser event, preserving RCX/RDX pointers, caller, category/ID candidates and a raw RDX memory prefix.

Range plausibility is not proof. A matching RCX object must still be correlated with the input stream/KDAT segment and verified against the actual native insertion/lookup path.

## Exact capture command

Close all running PXG client processes first, then from the repository root run in PowerShell:

```powershell
py -m pip install frida==17.5.1
py pxg_capture_thingtype_runtime.py --spawn --duration 180 --max-events 2000 --dump-bytes 0x100 --output Saidas/pxg_thingtype_runtime_capture.jsonl
```

The probe uses the configured `pxgme.exe` path by default. If the executable has moved, pass `--exe "C:\\full\\path\\to\\pxgme.exe"`.

After capture:

```powershell
py pxg_analyze_thingtype_parser_capture.py --input Saidas/pxg_thingtype_runtime_capture.jsonl --output-dir Saidas/pxg_thingtype_runtime_analysis
```

If spawn fails because the local launcher supplies required arguments/environment, open PXG normally and rerun the probe without `--spawn` immediately before triggering a supported data reload. Do not invent reload commands; record the exact action used.

## What a useful result looks like

1. RCX snapshots repeatedly show category/ID pairs within the known native ranges.
2. The same `(category, ID)` may have multiple attribute-parser events; this is expected if one ThingType is parsed through a sequence of attributes.
3. `return_address` clusters identify one or more callers that initialize or reload ThingTypes.
4. RDX and stack snapshots remain raw until the InputMessage/KDAT stream layout is independently decoded.
5. The capture is then correlated with KDAT object segment offsets and accepted group offsets using stream pointer progression or a separate hook at the parser caller.

## Safety and interpretation

The probe is observational: it does not patch process memory or modify game files. It may produce many events; the limit is 2,000 parser entries and each register snapshot is capped at 0x100 bytes. Do not publish candidate-only matches as a production ID crosswalk.

## CI

The Python workflow compiles the probe and analyzer and runs the analyzer's synthetic self-test. The workflow change also verifies that the analyzer correctly recognizes a fixture whose RCX snapshot contains Effect category 2 and ID 123.