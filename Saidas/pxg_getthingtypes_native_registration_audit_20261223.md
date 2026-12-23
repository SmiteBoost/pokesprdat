# Native registration audit: g_things:getThingTypes

Date: 2026-12-23

## Result

The latest native PE CI run resolved the actual `g_things:getThingTypes` registration call, not just a type-name occurrence.

- Workflow run #21: [51401509241](https://github.com/SmiteBoost/pxgfiles/actions/runs/51401509241), conclusion **success**.
- Scanned commit: `3b5cb62bf36515c79f9260abb63672ebedd38443`.
- Artifact: `pxg-native-pe-loader-xrefs`, ID `17691766542`.
- Artifact ZIP SHA-256: `00d56873f3904d5991d54f20bd7968df6de185e12e5eae89dd453ff2f1bc77c4`.
- The 64-bit executable is the same pinned client build used by the prior RTTI audit (SHA-1 `e4f24c36873c00908e7f85207dee8195cf6f1878`).

## Exact registration site

The `g_things` registration function is at PE RVA `0x285FD0..0x286992` (2,498 bytes). Its string builder constructs the method name in adjacent/overlapping stack writes:

| RVA | Instruction/data | Interpretation |
|---:|---|---|
| `0x28658D` | `movabs rax, 0x676e696854746567` | bytes `getThing` |
| `0x2865A4` | `movabs rax, 0x7365707954676e69` | bytes `ingTypes`, written at name offset +5 |
| `0x2865B3` | `movabs rax, 0x73676e6968745f67` | bytes `g_things` |
| `0x2865C2` | `lea rax, [rip - 0x1559]` | address of bound-method object: RVA `0x285070` |
| `0x2865F8` | `call 0x140BED310` | registration wrapper at RVA `0xBED310` |

The first two immediates overlap to produce exactly `getThingTypes`. At the same point the caller passes `g_things`, a bound-method object reference at RVA `0x285070`, and the generic binding wrapper. This distinguishes the plural category query from the separately registered singular `getThingType` call immediately above it (wrapper RVA `0xBED0A0`).

## Native signature corroboration

The PE type/binder strings associate the wrapper family with:

- owner: `ThingTypeManager`;
- parameter: `ThingCategory`;
- return type: `const std::vector<stdext::shared_object_ptr<ThingType>>&`.

The relevant mangled binding templates occur in the `.rdata` region around RVAs `0x12032A0` and `0x11D9740`. The generic wrapper at RVA `0xBED310` is a 611-byte `make_mem_func_singleton`-style thunk; it receives the Lua binding context and forwards through the common binder invocation helper at RVA `0x49FEB0`.

The LuaJIT evidence in `Saidas/pxg_getthingtypes_category_enumeration_path_20261223.md` independently shows the animations UI calling `g_things:getThingTypes(ThingCategory.Creature/Effect/Missile)` and passing the returned table to `table.size`. Together, these establish a real native category-filtered ThingType collection exposed to Lua.

## What this does and does not solve

**Solved:** the method is registered on `g_things`, its exact name is `getThingTypes`, its native owner is `ThingTypeManager`, it accepts a `ThingCategory`, and its return type is a collection of ThingTypes. The API route is not merely an inferred UI name.

**Not solved:** the static registration does not reveal the collection contents, the IDs/keys used by Lua, or the mapping from KDAT objects/groups to final ThingType IDs. The method's bound object at RVA `0x285070` has been located but its stored pointer/object representation has not yet been decoded. No category member list has been captured at runtime.

Category enum values remain Item=0, Creature=1, Effect=2, Missile=3, Invalid=4. The animation UI's `-2/-1` adjustments remain presentation indexing only.

## Next actions

1. Inspect the 16–32 bytes at RVA `0x285070` in the exact executable and determine how the bound member pointer resolves to the actual `ThingTypeManager` method.
2. If statically resolving the target is insufficient, hook the resolved method or invoke the Lua API after PXG has loaded its ThingTypes.
3. Dump all key/value pairs for `g_things:getThingTypes` for Item, Creature, Effect and Missile. Do not infer IDs from UI counts or sequential ranges.
4. Compare those four sets with the 2,966 KDAT objects, 2,834 candidate object/client-ID joins, and native parser runtime traces.

## Reproduction evidence

The CI artifact contains:
- `pxgme/raw_hit_functions.json`: full registrar function disassembly;
- `pxgme/raw_called_functions.json`: callee/thunk disassembly, including RVA `0xBED310`;
- `pxgme/raw_function_call_target_xrefs.csv`: call-site-to-wrapper mapping;
- `pxgme/raw_keyword_hits.csv`: string occurrence and function mapping;
- `pxgme/native_pe_xref_report.md`: native scan summary and type descriptor context.

The scan itself is reproducible with:

```powershell
py -m py_compile pxg_scan_native_pe_loader_xrefs.py
py pxg_scan_native_pe_loader_xrefs.py
```

This is static evidence. No live category inventory or complete DAT/SPR pair is claimed.


## Bound-object inspection automation

The candidate bound-method object address has now been turned into a reproducible PE audit:

- Script: `pxg_audit_getthingtypes_binding_target.py`.
- It validates the exact registration instructions and re-derives target RVA `0x285070` from the RIP-relative LEA.
- It exports the 64 raw bytes at that address and lists little-endian QWORD candidates.
- Any candidate that resolves into the PE image is checked against the exception-directory runtime-function table; matching functions are disassembled for inspection.
- This is deliberately conservative: a QWORD that looks like a VA/RVA is not called a function pointer until the storage representation is established.

CI integration:
- The native PE workflow compiles the script, runs its self-test, executes the bound-object audit against `pxgme.exe`, and uploads `Saidas/pxg_getthingtypes_binding_target_20261223/`.
- The Python syntax workflow also compiles the script and runs its dependency-light self-test.
- Workflow run for the latest corrected script commit: [51403288938](https://github.com/SmiteBoost/pxgfiles/actions/runs/51403288938), commit `0574a12af549d2fb8842f7df5103e0c5d8176333`. Its result is pending at the time this note was written.

The dump may reveal the method pointer, a helper/closure, or only an opaque member-function representation. Do not infer the getter body from raw qwords alone.


---

## Correction: RVA 0x285070 is the getter implementation (2026-12-23)

The fresh native artifact for run https://github.com/SmiteBoost/pokesprdat/actions/runs/51419490163, artifact ID 17700351800, disassembles RVA 0x285070 as executable .text code. It is not a static bound-method object. The previous raw 64-byte/QWORD interpretation in this audit is superseded and must not be used as pointer-layout evidence.

The function is ThingTypeManager::getThingTypes(ThingCategory). Under the Windows x64 member ABI, RCX is this, DL is the category and RAX returns the address of the selected vector reference. The instructions at RVAs 0x28507D through 0x285098 establish:

~~~text
return address = this + 0x60 + category * 0x18
~~~

| Category | Enum | Vector member offset |
|---|---:|---:|
| Item | 0 | 0x60 |
| Creature | 1 | 0x78 |
| Effect | 2 | 0x90 |
| Missile | 3 | 0xA8 |

The function rejects category values above 3. This proves the four vector member offsets, not vector internals, elements, runtime IDs, or category assignments for every ThingType.

The historical script filename remains for workflow compatibility, but it is being corrected to validate the executable getter and emit getthingtypes_getter.json / getthingtypes_getter.md. Full evidence and the next runtime-capture experiment are documented in Saidas/pxg_getthingtypes_getter_implementation_20261223.md.

Artifact binary SHA-1 reported by the fresh CI output: 6e7bad969fdd98af9fc0a30ed44033da4d4714d2. A prior note cites a different hash; compare raw executable bytes before asserting that the two workflow inputs are identical.
