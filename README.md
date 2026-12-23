# PXG files — reverse engineering and SPR/DAT reconstruction

This repository contains the evidence, tools, captures and intermediate assets used to reconstruct the PokeXGames client resources and produce a compatible Redemption 10.98 `things.spr` / `things.dat` pair.

**Status:** work in progress. A validated partial SPR and a tested DAT writer exist, but there is not yet a complete, mutually compatible final pair. See [the current reverse-engineering status](Saidas/REVERSE_ENGINEERING_STATUS.md) before running tools or drawing conclusions.

## Start here

1. [Current status and blockers](Saidas/REVERSE_ENGINEERING_STATUS.md) — authoritative rolling status.
2. [Continuation handoff](Saidas/CONTINUATION_HANDOFF_20261223.md) — coordination notes for parallel sessions.
3. [Repository structure and safe organization policy](docs/REPOSITORY_STRUCTURE.md).
4. [Evidence index](docs/PROJECT_INDEX.md).

## Current technical facts

- The native ThingType parser is at PE RVA `0x28ECD0`; the native switch has 185 cases.
- The native `ThingCategory` enum is Item=0, Creature=1, Effect=2, Missile=3, Invalid=4. Per-ThingType category assignments are not yet proven.
- Native RTTI resolved 21/21 parser-referenced vtables; see the RTTI audit linked in the evidence index.
- KDAT-to-client-ID joins are candidate crosswalks, not a complete proof of ThingType identity.
- KIDX indices, native SPR parent IDs and final contiguous Redemption SPR IDs are distinct namespaces.
- KDAT reference fields A/B and several animation/extension payloads remain unresolved and must be preserved raw.
- Never describe partial output or a self-tested writer as a completed asset pair.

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

## Working rules

- Re-check the live `main` head before every write: multiple sessions may work in this repository.
- Fetch the latest file and its current blob SHA before updating it. Never overwrite from a stale snapshot.
- Keep commits small and additive; record evidence, limitations and reproduction commands.
- Do not delete captures, binaries, source assets or reports as a cleanup shortcut.
- Do not move scripts until their imports, relative paths, CI workflows and user commands have been migrated and tested.
- Unknown binary fields must be retained verbatim until their meaning and target-client serialization are proven.

## Scope

The immediate goal is a complete, validated `things.spr` and `things.dat` pair for the pinned Redemption 10.98 target, including a correct contiguous sprite-ID map, ThingType IDs/categories, attributes, frame groups and animation conversion.
