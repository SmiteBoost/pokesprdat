# Skip-map capture callsite attribution and loadDatExtra coverage (2026-12-25)

## Evidence inspected

Input: `Saidas/pxg_global_skip_map_capture.jsonl`.

The capture contains:
- one `global_skip_map_enter`;
- one `global_skip_map_complete`;
- one map with 67 entries, reader cursor 14, and `manager_matches_global_things=true`;
- a matching post-load tree with 67 visited nodes and no traversal error;
- `capture_end.stop_reason=keyboard_interrupt`.

The module base recorded by Frida is `0x7ff7dca90000`. The captured return address is `0x7ff7dcd1aba6`, which resolves to module RVA `0x28ABA6`.

The known `loadDat` runtime-function range is `0x28A7B0–0x28B444`; therefore RVA `0x28ABA6` belongs to `loadDat`. This attributes the captured skip-map population to the normal `loadDat` path.

The known `loadDatExtra` range is `0x287470–0x28A2B9`; its previously identified call into `0x2851B0` is at RVA `0x287754`. No event from that callsite appears in this log.

## What this establishes

1. The committed 67-entry table is observed during `loadDat`, not merely inferred from a static parser.
2. This particular capture does not contain a `loadDatExtra` invocation.
3. The existing Frida hook at `0x2851B0` already records the return address, receiver identity, serialized table, and completed tree. If `loadDatExtra` invokes the same helper in a future run, the log can distinguish it by caller RVA without changing the capture format.

## Limits

The capture ended with `keyboard_interrupt`, not `duration_elapsed`. Therefore absence of a `loadDatExtra` event is only a statement about the recorded log; it does not prove that the client never invokes `loadDatExtra`, nor that the helper is not called under a different user action or data-loading path.

The current evidence does not establish whether `loadDatExtra` is optional, conditionally invoked, or uses a different registration path in the tested session. Do not merge any hypothetical second table into the 67-entry map.

## Next runtime test

Run the existing capture with `--spawn --duration 180 --max-events 8` and exercise the client path that loads extra/custom things data, if available. Preserve the full log. Check for a second `global_skip_map_enter` whose caller RVA is within `loadDatExtra` (`0x287470–0x28A2B9`), especially the known callsite at `0x287754`.

If no second event appears, instrument the Lua call boundary for `loadDatExtra` and its native entry at `0x287470` to establish whether the method was invoked. Do not infer invocation from the Lua method being registered.

No parser, DAT, or SPR output was modified by this audit.
