# Native category inventory path through g_things:getThingTypes

Date: 2026-12-23

## Discovery

The successful LuaJIT disassembly artifact from Python syntax workflow run **51397108930** contains the disassembly of both:

- `assets/modules/game_management/animations.klua`
- `assets/modules/game_management/animations.klua32`

In both builds, prototype 25 calls the native-facing Lua API:

```lua
g_things:getThingTypes(ThingCategory.Creature)
g_things:getThingTypes(ThingCategory.Effect)
g_things:getThingTypes(ThingCategory.Missile)
```

The returned value is passed to `table.size`. This is concrete evidence that the runtime exposes a category-filtered ThingType table through `g_things:getThingTypes(category)`; the animations UI uses its size to populate the category selector.

The corresponding enum values recovered independently are:

| Category | Native enum value |
|---|---:|
| Item | 0 |
| Creature | 1 |
| Effect | 2 |
| Missile | 3 |
| Invalid | 4 |

The animations UI prototype has branches for Creature, Effect and Missile. The Item branch is not present in that UI function, so Item must be queried separately. The same prototype subtracts 2 from the Creature and Effect table sizes and 1 from the Missile table size for its UI indexing. Those adjustments are UI behavior and must not be interpreted as category ID ranges or as the raw number of ThingTypes.

Prototypes 27 and 28 also use the preview methods `setEffectId` and `setMissileId`. They are presentation/preview paths, not a direct KDAT-to-ThingType mapping.

## Native PE corroboration of the getter signature

The latest successful native PE scan also independently exposes the backing C++ binding types in the 64-bit executable:

- Workflow run: [51387790539](https://github.com/SmiteBoost/pxgfiles/actions/runs/51387790539), scanning commit `6e4ba5028df0d638ec06832c309bf4c8b260519e`.
- The PE `.rdata` type/binder strings include `ThingTypeManager` and `ThingCategory`.
- At RVA `0x12032A0`, a `luabinder::make_mem_func_singleton` template instantiation encodes a `ThingTypeManager` member with a `ThingCategory` parameter and a `const std::vector<stdext::shared_object_ptr<ThingType>>&` result.
- At RVA `0x11D9740`, a matching `bind_fun_specializer` instantiation encodes a function taking `const ThingCategory&` and returning a const reference to a vector of ThingType shared pointers.

This native type signature corroborates that the Lua call is backed by a category-filtered native ThingType collection, rather than a count hard-coded in the animations module. The actual runtime IDs/keys still have to be dumped; no ThingType ID set has been recovered from this static evidence. The exact method-name association is grounded by the LuaJIT call site, while the PE evidence independently validates the native parameter/return types.

## Why this matters

Until now, the repository had recovered the category enum values but did not have a per-ID category inventory. The `getThingTypes` call is a promising path to obtain that inventory from a running client rather than infer categories from KDAT labels or from numeric ID ranges.

This is a **static discovery only**. The current disassembly does not reveal the actual runtime table contents, key/value layout, or whether every KDAT object corresponds to a ThingType. It does not yet prove the KDAT object/group to final ThingType ID association.

## Next runtime experiment

In a development/debug Lua context after the native thing resources have loaded, call the method for all four real categories and dump the returned table without assuming whether the ID is stored in the key or value:

```lua
local categories = {
  { name = "Item", value = ThingCategory.Item },
  { name = "Creature", value = ThingCategory.Creature },
  { name = "Effect", value = ThingCategory.Effect },
  { name = "Missile", value = ThingCategory.Missile }
}

for _, category in ipairs(categories) do
  local ok, result = pcall(function()
    return g_things:getThingTypes(category.value)
  end)

  print("CATEGORY", category.name, "OK", ok, "TYPE", type(result))

  if ok and type(result) == "table" then
    local count = 0
    for key, value in pairs(result) do
      count = count + 1
      print("THING", category.name, tostring(key), tostring(value))
    end
    print("CATEGORY_COUNT", category.name, count)
  elseif not ok then
    print("CATEGORY_ERROR", category.name, tostring(result))
  end
end
```

The result must be captured from the PXG runtime (or another exact client build that loaded the same data). Then inspect the actual key/value shape and cross-check IDs with the decrypted KDAT objects, client-ID translation table, and native ThingType parser trace. Do not assume the map keys are final Redemption IDs until this is verified.

## Existing partial SPR artifact: exact CI evidence

The repository already has a reproducible, structurally validated **partial** Redemption 10.98 SPR artifact:

- Workflow run: [51362816778](https://github.com/SmiteBoost/pxgfiles/actions/runs/51362816778)
- Build commit: `0da2aaaceaeb27462229d196580cae8a6364050b`
- Artifact ID: `17674907900` (`pxg-redemption-1098-partial-spr`)
- Artifact SHA-256: `bcd0f9a5fd20c88da9dbc8b6932569619c02be9cfe6d996add8c3e005f537ada`
- SPR file size: **135,625,953 bytes**
- SPR file SHA-256: `0f529d841f0816acafbb79301359e3a353ed5741d136810b27f8d99fee887c85`
- Signature: `0x57BBD603`
- Sprite slots: **68,906**
- Nonzero/valid RLE records: **64,013**
- Blank offsets: **4,893**
- Independent validator errors: **0**

The tile crosswalk validator also passed: 68,906 parent-tile rows, 29,613 native parents, 55,258 KDAT reference rows, and no cardinality or crosswalk consistency errors.

However, all **55,258** KDAT reference rows are explicitly marked as unresolved at the inner-reference level. Each row currently points to the 32x32 tiles of its outer SPR parent; KIDX deltas into the compressed payload have not yet been decoded into distinct subimages/crops. The bottom-right tile anchor is provisional and has not been visually validated in Redemption. The output requires the 10.98 alpha-channel feature (feature ID 56) and U32 sprite ID support (feature ID 18).

Therefore this artifact proves the SPR writer and its structural validator work, but it is not the final PXG SPR atlas and is not yet verified visually in the target client. It has no matching final DAT.

## Remaining conversion blockers

1. **Category inventory:** invoke `g_things:getThingTypes` at runtime for Item, Creature, Effect and Missile, then capture the actual ID sets.
2. **Identity and ownership:** prove how each KDAT object and each accepted FF FF group maps to one or more ThingTypes. The current 2,834/2,966 object-index/client-ID join is only a candidate; sequential group ID allocation is disproven by 9,838 overlaps.
3. **Group grammar:** recover object/group count, type, wrapper-prefix ownership, and the exact way the 21,194 accepted group candidates attach to ThingTypes.
4. **SPR subimages:** decode KIDX intra-DEFLATE offsets and determine exact source crops, dimensions, transparency, placement, and A/B semantics. The current atlas only tiles outer parents.
5. **Attributes and animation:** complete typed KDAT attribute parsing, preserve opaque fields, and establish a safe Redemption conversion for Animation (0x00A4), MarketData (0x0090), boolean extensions, and opacity. Stock Redemption 10.98 does not consume a serialized opacity byte; that requires a target-reader patch or a separate representation.
6. **Final manifest:** produce a complete contiguous DAT JSON manifest with proven IDs, categories, serialized attributes, frame groups, Animator values, and the final reindexed SPR tile IDs.
7. **Pair validation:** write `things.dat`, validate both binary structures, then load representative and edge-case objects in a Redemption 10.98 build configured for U32 sprite IDs and alpha-channel sprites.

## Reproduction and source artifacts

- LuaJIT disassembler: `pxg_disassemble_animations_luajit.py`
- Category enum: `Saidas/pxg_thing_category_ids_20261223.csv`
- LuaJIT report: `Saidas/pxg_animations_luajit_disassembly_20261223.md`
- Partial SPR builder: `pxg_build_redemption_partial_spr.py`
- SPR validator: `pxg_validate_redemption_spr_artifact.py`
- Tile crosswalk validator: `pxg_validate_redemption_tile_crosswalk.py`
- DAT writer: `pxg_write_redemption_1098_dat.py`

Reproduce the LuaJIT and writer checks with:

```powershell
py pxg_disassemble_animations_luajit.py --self-test
py pxg_disassemble_animations_luajit.py
py pxg_build_redemption_partial_spr.py --self-test
py pxg_write_redemption_1098_dat.py --self-test
```

No final PXG `things.spr` + `things.dat` pair is claimed by this report.


## Exact native registration site recovered (CI run #21)

The new successful scan, [workflow run 51401509241](https://github.com/SmiteBoost/pxgfiles/actions/runs/51401509241), resolved the native registration of the plural getter:

- Registration function: RVA `0x285FD0..0x286992`.
- The overlapping immediates at `0x28658D` and `0x2865A4` assemble to the exact method name `getThingTypes`.
- The adjacent owner string at `0x2865B3` is `g_things`.
- At `0x2865C2`, a RIP-relative LEA points to bound-method object RVA `0x285070`.
- At `0x2865F8`, the registration calls the `make_mem_func_singleton`-style wrapper at RVA `0xBED310`.
- Its native type is `ThingTypeManager(ThingCategory) -> const vector<shared_ptr<ThingType>>&`.

This confirms the exact native Lua binding, beyond the earlier LuaJIT call site and PE type signature. The bound object at RVA `0x285070` has not yet been decoded, and the collection's runtime contents / per-ID categories remain unknown. The detailed instruction-level evidence and artifact provenance are in `Saidas/pxg_getthingtypes_native_registration_audit_20261223.md`.


---

## Correction and practical runtime capture path (2026-12-23)

The native getter implementation has now been resolved in Saidas/pxg_getthingtypes_getter_implementation_20261223.md. RVA 0x285070 is executable code, not a bound-method data object. The function returns a reference to one of four category vectors at offsets 0x60, 0x78, 0x90, and 0xA8 from the manager.

A Lua terminal is not assumed to be available in the retail PXG client. The repository now provides pxg_capture_thingtypes_getter.py, a read-only Frida probe that:

- checks the 20-byte native code signature before hooking;
- captures the manager pointer, category argument and returned vector-reference address;
- snapshots the four adjacent 24-byte category vector records (0x60 bytes total) without assuming their internal STL layout.

Run it from the repository root after starting PXG:

~~~powershell
py -m pip show frida
py pxg_capture_thingtypes_getter.py --process pxgme.exe --duration 300
~~~

While attached, open the client UI that initializes animation/effect/missile preview lists. Send Saidas/pxg_getthingtypes_runtime_capture.jsonl for analysis. The first capture is a raw container snapshot, not yet a decoded list of ThingType IDs. The vector layout must be verified before reading its element pointers.


---

## First live vector-header capture and derived category counts (2026-12-23)

The user's Frida run passed native code-signature validation and returned successfully from getThingTypes(Creature). Runtime proof:
- Manager pointer: 0x7FF76BDD6C40.
- Returned vector-reference pointer: 0x7FF76BDD6CB8.
- Expected manager + 0x60 + 1*0x18: 0x7FF76BDD6CB8.
- The formula comparison was true.

The 96-byte memory snapshot contains four consecutive three-pointer headers (begin, end, capacity_end), consistent with Microsoft's STL vector layout. The native element type is stdext::shared_object_ptr<ThingType>; its OTClient reference implementation stores one T* member. This supports eight-byte elements in the 64-bit PXG process.

| Category | Data bytes | 8-byte elements |
|---|---:|---:|
| Item | 563,208 | 70,401 |
| Creature | 91,368 | 11,421 |
| Effect | 52,352 | 6,544 |
| Missile | 6,328 | 791 |
| Total | 713,256 | 89,157 |

All four captured capacity_end pointers equal end. An earlier arithmetic note said Creature 11,445 / total 89,181; this is corrected to 11,421 / 89,157.

The extended Frida probe now exports the actual pointer-array bytes between begin and end. This is the next required capture; the first event has only vector headers and does not disclose numeric IDs.

See Saidas/pxg_getthingtypes_runtime_pointer_inventory_20261223.md.
