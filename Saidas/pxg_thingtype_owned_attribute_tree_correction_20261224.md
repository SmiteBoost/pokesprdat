# Correction: ThingType-owned attribute tree (2026-12-24)

## Why the previous global-tree interpretation was too broad

A closer register/data-flow review of the existing native disassembly for `0x28E770` shows that its `rbx` argument is a ThingType object, not the global `g_things` manager:

- `rbx` is copied directly from the function's incoming `rcx`.
- The function reads the ThingType category from `[rbx+0x1C]` and ID from `[rbx+0x20]`, matching the independently established ThingType layout.
- It passes `rbx+0x208` as the tree header/sentinel to the native tree lookup routine at `0xEBB030`.
- It compares the returned iterator with `rbx+0x210`, the corresponding end/sentinel location.
- Separately, it loads the global `g_things` pointer from RVA `0x1178990` into `rsi` and passes `rsi+0x230` as the lookup key/context. The global pointer and the ThingType object are distinct bases.

The same base-register pattern appears at the start of `0x295430`: incoming `rcx` is saved as `rbx`, category/ID are read from `rbx+0x1C/+0x20`, and the tree header is addressed as `rbx+0x208`. This is additional evidence that the `+0x208/+0x210` tree being queried is embedded in each ThingType object.

## Corrected interpretation

- `g_things` is the global manager/vector owner reached through pointer slot RVA `0x1178990`.
- `ThingType+0x1C` is category and `ThingType+0x20` is ID.
- The tree lookup in `0x28E770` and `0x295430` is performed against a tree embedded in the ThingType instance at `+0x208/+0x210`.
- The global `g_things+0x230` address is passed as a separate lookup key/context; it must not be conflated with the per-ThingType tree.
- Earlier tree-access reports that label all `+0x208/+0x210` accesses as fields of the global manager are over-generalized. Any such claim must be revalidated by tracing the base register at each instruction.

## Impact on the 120 generic attribute cases

This correction changes the target of the investigation. The next scan must establish which parser path initializes/populates the per-ThingType tree, and whether `0x28CAD0` inserts nodes into that tree. Do not infer insertion semantics from its inclusion in a disassembly target list. Capture the exact caller, arguments, and node writes before assigning key/value meaning.

The current workflow `51682418972` adds `0x28CAD0` to the function-disassembly set; its artifact is still pending at the time of this report. No skip-size values have been recovered by this correction, and no partial DAT/SPR output is promoted.


## Scope correction: two distinct trees share offsets +0x208/+0x210

The earlier ThingType-relative conclusion applies specifically to the tree accessed through a ThingType instance in `0x28E770`, `0x295430`, and the parser call at `0x290C7F`. It does **not** eliminate a second tree in the global `g_things` manager.

The generic dispatch branch shared by 120 attribute cases begins at `0x28EDD0` and has a different base register:

- `r9` is loaded from the global pointer slot RVA `0x1178990`.
- The code reads `[r9+0x210]` as the root and forms `r9+0x208` as the sentinel/header.
- It searches ordered nodes by U16 key at node `+0x20`, comparing against `bp` (the current attribute case).
- On a match at `0x29114F`, it reads the U16 mapped field at node `+0x22`. Value `0xFFFF` takes a special path; otherwise the value is passed to `0x46FF70`, after which the parser sets its generic-attribute state and continues through `0x28F0B2`.

This is the global manager tree relevant to the 120 dynamic cases. It is separate from the per-ThingType string-keyed map described above. Both observations are valid when their base registers are preserved:

1. `ThingType+0x208/+0x210`: per-ThingType ordered string map; `0x28CAD0` inserts string-keyed nodes with mapped U32 at `+0x40`.
2. `g_things+0x208/+0x210`: global ordered U16-keyed map consulted by the 120 generic attribute cases; node `+0x20` is the case key and `+0x22` is the U16 mode/value.

The global tree is now the correct focus for recovering the missing generic case sizes/modes. The 120 cases are not resolved merely by observing the lookup; the population source and meaning of all 120 mapped values remain to be found. Do not confuse the global map with the `0x28CAD0` string map.
