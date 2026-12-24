# g_things CRT initializer candidate scan review (2026-12-24)

## Result

The native PE workflow completed successfully:

- Workflow: [51675832194](https://github.com/SmiteBoost/pokesprdat/actions/runs/51675832194)
- Commit scanned: `4b60e1d7b8bb16d79810e98d61b6cdb367dff006`
- Artifact: `17805355845` (`pxg-native-pe-loader-xrefs`)
- CRT scanner status: PASS; 45,151 runtime-function entries; 1,746 aligned function-pointer runs.

This is a candidate inventory, not identification of the CRT initializer table. The PE has no section named `.CRT`; its sections are `.text`, `.data`, `.rdata`, `.pdata`, `.xdata`, `.bss`, `.edata`, `.idata`, `.tls`, `.rsrc`, and `.reloc`. MSVC CRT subsections can be merged into another section, so the missing section name alone does not rule out static initializers.

## High-ranked false-positive families

| Section / RVA range | Entries | Code xrefs | Interpretation |
|---|---:|---:|---|
| `.data` `0xF172E0–0xF18CE0` | 832 | 2,100 | Function-pointer sequence read by a large run of code around `0x61D91F`; not shown to be a startup callback table. |
| `.rdata` `0x107BD88–0x107CA88` | 416 | 416 | Function-pointer sequence read by the same code region; table-like data, but no CRT startup dispatch evidence. |
| `.data` `0xF16590–0xF165A0` | 2 | 173 | Two tiny functions called indirectly from many sites; callback/dispatch candidate, not proven initialization. |
| `.rdata` `0xF5E370–0xF5E5E0` | 78 | 79 | Referenced by code around `0x1A07A–0x1E...`; likely a dispatch/vtable family rather than a single startup list. |
| `.rdata` `0x101F078–0x101F1E8` | 46 | 47 | Referenced repeatedly by functions around `0x4A0C92`; pointer table with strong vtable-like access pattern. |

The largest two runs are especially poor CRT candidates: their xrefs are dominated by sequential loads into SIMD registers from individual slots, not a constructor loop invoking each function pointer. The 46-entry run is also referenced from many separate code paths, consistent with a shared virtual-method table. These interpretations are prioritization judgments, not proof of the exact C++ type.

## What this does and does not establish

- The scanner and its self-test passed.
- It produced no confirmed `.CRT$XCU` table and no confirmed constructor for the `g_things` global.
- It did not find the insertion path for the skip-map nodes at object offsets +0x208/+0x210.
- It did not recover any per-case skip sizes or map entries.
- No DAT/SPR mapping or output was changed.

The generic skip-map parser and its tree lookup remain understood, but the source of the tree's entries remains unknown. The 120 generic cases cannot be assigned fixed payload lengths from the current evidence.

## Next static work

1. Inspect the PE TLS directory and relocation-backed startup data, and distinguish compiler CRT initializer ranges from ordinary function-pointer tables.
2. Trace direct callers of the CRT startup dispatch helpers (the `_initterm` / `_initterm_e`-style loop) and enumerate the actual callback range rather than guessing from pointer runs.
3. Once a real initializer callback is found, trace its constructor calls and writes to the global `g_things` object / tree root.
4. If static startup tracing still does not reveal tree insertion, capture the initialized tree in process memory after client startup. This is the shortest route to the 120 missing per-case mode/size values.

Until then, keep the partial DAT/SPR marked experimental and do not infer case lengths or server Item IDs.
