# Second loader-boundary capture audit (2026-12-25)

## Input and commit

The updated capture was committed in repository commit `0ea6243c526a10b26b46a25b4d5718036d120737`:
`Saidas/pxg_global_skip_map_capture.jsonl`.

The capture includes the new native entry/exit hooks for both loader methods and the existing shared skip-map reader hook.

## Observed events

Counts:
- `ready`: 1
- `load_method_enter`: 1
- `load_method_leave`: 1
- `global_skip_map_enter`: 1
- `global_skip_map_complete`: 1
- `capture_end`: 1

The only loader method observed was `loadDat` (RVA `0x28A7B0`), on thread `24800`. Its entry and leave events are paired; return value was `0x1`.

No `loadDatExtra` entry or leave event was recorded for RVA `0x287470`. Thus this run establishes that `loadDatExtra` was not entered during the recorded session. It does not establish that the method is never used, nor does it reveal how to trigger its optional path.

## Skip-map consistency

The shared helper `0x2851B0` ran once on the same thread. Its caller RVA is `0x28ABA6`, inside `loadDat`. The receiver equals the live global `g_things` pointer.

The serialized table contains 67 entries. The completed in-memory tree contains 67 visited nodes, has no traversal error or truncation, and matches the serialized key/value entries. The loader returned successfully.

This independently repeats the prior normal-loader result; it does not reveal a second or auxiliary map.

## Capture limitation

The capture ended with `keyboard_interrupt`, not `duration_elapsed`. The evidence is complete for the events written to this log, but the session was manually stopped. In addition, no client action known to invoke `loadDatExtra` is identified in the log.

## Next investigation

Do not ask for another identical startup-only capture. First identify the Lua/native call path that invokes the registered `g_things.loadDatExtra` method, or the client feature that loads extra/custom things data. Then perform a capture while deliberately exercising that path.

If no such user-facing action exists, inspect the registration at RVA `0x285FD0` and the Lua call boundary for `loadDatExtra`; instrumenting only its native entry cannot reveal a call that never occurs.

No parser, DAT, or SPR output was modified by this audit.
