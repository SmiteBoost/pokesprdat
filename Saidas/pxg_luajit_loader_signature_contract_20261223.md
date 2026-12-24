# LuaJIT loader and signature contract audit

Date: 2026-12-23

## Evidence

Successful Python workflow #90 (51480441714) uploaded the init LuaJIT disassembly artifacts. Follow-up Python workflow #91 (51480506007) passed compilation and self-tests after the graph field-label correction.

The disassembled assets/init.klua entry wrappers establish these distinct native calls:

- Prototype 1: g_sprites.loadSpr(base_path .. "things").
- Prototype 2: g_things.loadDat(base_path .. "things").
- Prototype 3: when gameutil.isDevServer() is true, g_things.loadDatExtra(base_path .. "extra").
- Each loader is called with one path argument; the base path is captured as an upvalue and concatenated with the filename.
- SPR and DAT are loaded by separate managers, not one combined parser.

The protocol LuaJIT prototype 4 obtains g_things.getDatSignature() and g_sprites.getSprSignature(), then passes each returned value to OutputMessage.addU32. This proves separate DAT and SPR signatures are exposed to the protocol layer. It does not prove these values are file headers, checksums, or values suitable for generated files; native getter implementations still need tracing.

The initlib prototype 8 and init prototype 7 also expose separate live-reload paths for g_things and g_sprites.

## Native constant scan result

Native PE workflow #21 (51479464741) completed successfully and uploaded pxg_native_pe_loader_xrefs. In the checked-in x64 PE, the immediate-constant scan found zero code references to candidate namespace values 2,967 (0xB97), 294,904 (0x47FF8), and 294,903 (0x47FF7). The x86 scan also has no rows.

This is a negative result for this particular immediate-operand strategy only. It does not mean the values are unused: the native resolver may load bounds indirectly, use table sizes, pointer arithmetic, register comparisons, or parsed metadata. Trace native implementations behind loadSpr, loadDat, getSprSignature, and getDatSignature using RTTI/vtable and string/data-pointer evidence.

## Consequences for reconstruction

1. Keep SPR and DAT generation as two independent output stages.
2. Do not copy a guessed DAT/SPR signature into output headers. Identify the native getters and compare their return values with known assets first.
3. The corrected KDAT exporter gives a usable high-KIDX parent-to-native-sprite candidate table, but crop packing and A/B placement remain unresolved.
4. Do not promote the 9,775 transitive sprite-reference rows into production ThingTypes until the native low-KIDX resolver confirms recursive expansion.
5. The next external evidence remains the targeted updated-client parser capture through Item IDs 6,080 and 7,477–8,062, followed by tracing the exact updated executable (21,606,400 bytes). The checked-in PE is older/smaller, so its code layout must not be assumed identical.

## Reproduction / artifacts

- Python workflow #90: https://github.com/SmiteBoost/pokesprdat/actions/runs/51480441714
- Python workflow #91: https://github.com/SmiteBoost/pokesprdat/actions/runs/51480506007
- Native PE workflow #21: https://github.com/SmiteBoost/pokesprdat/actions/runs/51479464741
- Artifacts: pxg-init-loader-luajit-disassembly, pxg-g-things-api-disassembly, pxg-native-pe-loader-xrefs.
- Source scripts: pxg_disassemble_luajit_module.py, pxg_scan_native_pe_loader_xrefs.py.