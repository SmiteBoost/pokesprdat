# g_things TLS dispatch and Lua method targets (2026-12-24)

## TLS dispatch result

Native PE startup audit workflow [51679428784](https://github.com/SmiteBoost/pokesprdat/actions/runs/51679428784) completed successfully. The corrected PE32+ function-boundary disassembly confirms that TLS callbacks `0xAD1810` and `0xAD17E0` call `0xAD2280`.

The direct callee `0xAD2280` is a CRT/TLS lifecycle dispatcher, not the `g_things` constructor:

- Its RIP-relative data references resolve to `0x1474560`, `0x1474568`, and `0x1474580`.
- Its indirect calls resolve to IAT slots `0x1478A40` and `0x1478CD8`.
- It does not reference the `g_things` pointer slot `0x1178990`, object RVA `0x13B6C40`, or tree members `+0x208/+0x210`.
- The branch for reason 2 calls `0xAD19B0`; the reason 3 branch calls `0xAD2110`. These are the next CRT lifecycle helpers only if deeper TLS cleanup tracing is needed.

This closes the previous hypothesis that `0xAD2280` might initialize the skip-map tree. That hypothesis is not supported by its disassembly.

## Newly identified g_things load entry points

Function `0x285FD0` builds the Lua binding name `g_things` and registers methods. Its instruction sequence constructs the method name `loadDat` and supplies callback address `0x28A7B0`; the next registration constructs `loadDatExtra` and supplies callback address `0x287470`.

These callback targets are now the best static route to the data-loading path that may populate the generic attribute skip-size tree. The addresses are grounded in the LEA-relative callback pointers in the registration function:

- `0x286074` -> `0x28A7B0` (`loadDat`)
- `0x28611E` -> `0x287470` (`loadDatExtra`)

The global object cleanup routine `0x286A90` remains independent evidence for the tree layout: it reads the root from object offset `+0x210`, walks the nodes, calls `0x2849A0` to recursively release child links, and frees each node with size `0x28`. The parser's generic lookup independently reads the U16 key at node `+0x20` and U16 mode/value at `+0x22`.

## Scanner correctness correction

The earlier skip-map scanner used a generic RVA-to-file-offset conversion for the pointed object. The target RVA `0x13B6C40` is in `.bss` (raw size zero), so any bytes returned by that conversion were not object contents and must be disregarded. Static code xrefs and disassembly are still valid; the invalid on-disk object dump/qword interpretation is not.

Commit `19d12a766a406286ce294a606cb08041ffad4321` changes the scanner to emit bytes only when the RVA is covered by raw section data, reports `not_file_backed` for `.bss`, and adds a regression self-test. Validation is tracked by workflow [51681122381](https://github.com/SmiteBoost/pokesprdat/actions/runs/51681122381); do not treat the new scanner output as validated until that run completes.

## Next static targets

1. Disassemble `0x28A7B0` (`g_things.loadDat`) and `0x287470` (`g_things.loadDatExtra`) with exact `.pdata` function boundaries.
2. Follow their direct callees, looking for writes or insertion calls involving the tree rooted at `g_things+0x210`.
3. If either method reads a sidecar/table containing per-attribute sizes, recover its byte layout and entries; otherwise locate the runtime insertion function and capture the initialized nodes.
4. Keep all 120 generic case sizes unresolved until an actual key/value entry or a complete serialized table is observed.

The experimental partial DAT/SPR is unchanged. Do not use the invalid old `.bss` object dump as data, guess skip sizes, or promote the partial DAT/SPR to production.
