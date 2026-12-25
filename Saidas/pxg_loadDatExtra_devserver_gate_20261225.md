# loadDatExtra is gated by the development-server predicate (2026-12-25)

## Question

Why did the second Frida session observe the ordinary `loadDat` path but no `loadDatExtra` entry?

## Static LuaJIT evidence

The startup chunk `assets/init.klua` (and its 32-bit counterpart) has a separate prototype for the extra-data loader. The recovered prototype executes this sequence:

1. Resolve global `gameutil`.
2. Call `gameutil.isDevServer()`, requesting one return value.
3. Test that boolean.
4. Only on the truthy branch, resolve `g_things.loadDatExtra`.
5. Concatenate the shared resource prefix with literal `extra`.
6. Call `loadDatExtra` with that path.

The LuaJIT branch was checked against the VM's `ISF` and paired `JMP` semantics in the existing report `Saidas/pxg_init_loader_luajit_disassembly_20261223.md`. When `isDevServer()` is false, execution jumps to the prototype return and skips the extra loader call. When true, the call executes.

The native binding is independently registered by `0x285FD0`: `loadDatExtra` maps to RVA `0x287470`. The ordinary `loadDat` maps to `0x28A7B0`.

## Reconciliation with the second runtime capture

Capture commit: `0ea6243c526a10b26b46a25b4d5718036d120737`.

Observed:
- one `loadDat` enter/leave pair;
- one complete skip-map read, caller RVA `0x28ABA6`;
- no `loadDatExtra` enter/leave pair;
- loader return value `0x1`;
- capture stopped by `keyboard_interrupt`.

This is consistent with a client session where `gameutil.isDevServer()` returned false. The capture does not itself record the predicate's return value, so that value remains an inference from the skipped call, not a directly observed runtime fact.

## Practical consequence

A third startup capture under the same ordinary client mode is not useful. To test the extra path, the session must use a client/runtime configuration for which `gameutil.isDevServer()` is true. If that mode is unavailable, the next instrumentation target is the LuaJIT call boundary around the predicate and the call to `loadDatExtra`, not another native-only startup capture.

When the extra path is reached, the existing native hooks already record:
- `loadDatExtra` entry/exit at RVA `0x287470`;
- any shared map-reader invocation at `0x2851B0`;
- caller RVA, thread ID, receiver pointer, and map contents.

A future helper event must be attributed by caller RVA before treating it as a second global map. The extra loader may parse additional ThingTypes without rebuilding the global skip-size table.

## Limits

- The current capture does not prove the runtime value of `isDevServer()`.
- The Lua wrapper proves the condition for invoking `loadDatExtra`, not the exact contents or format of the extra resource.
- Static reports show that `loadDatExtra` calls the ThingType parser at RVA `0x28ECD0` and other parser paths, but do not establish that it inserts another global skip-map table.
- No DAT/SPR builder or production output was changed.

## Sources in repository

- `Saidas/pxg_init_loader_luajit_disassembly_20261223.md`
- `Saidas/pxg_gthings_tls_and_lua_method_targets_20261224.md`
- `Saidas/pxg_gthings_load_methods_skip_map_audit_20261224.md`
- `Saidas/pxg_global_skip_map_second_capture_audit_20261225.md`
