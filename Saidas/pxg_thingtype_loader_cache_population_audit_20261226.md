# ThingType loader and category cache population audit (2026-12-26)

## Scope and evidence

This audit follows the PE64 native loader path from workflow [#210](https://github.com/SmiteBoost/pokesprdat/actions/runs/51900388003), artifact `17894632271`. The relevant disassemblies are:

- `uihtml_nested_object_helper_287470.json`
- `uihtml_nested_object_helper_287030.json`
- `uihtml_nested_object_helper_ecbe50.json`
- `thingtype_parser_callers.json`
- `thingtype_kidx_cache_global_1178970_functions.json`

The evidence is static disassembly of the analyzed executable. It does not substitute for a runtime capture and does not prove the contents of a particular cache entry.

## Confirmed category cache layout

The function at RVA `0xECBE50` implements a hash map with a bucket array and linked collision chains. Its nodes use this layout:

| Offset | Field |
|---:|---|
| `+0x00` | next node in collision chain |
| `+0x08` | 32-bit key |
| `+0x10` | dynamic-vector begin pointer |
| `+0x18` | dynamic-vector end pointer |
| `+0x20` | dynamic-vector capacity/end pointer |

The function hashes the 32-bit key into the bucket array, compares exact keys while following the collision chain, creates a node when absent, and returns the value area at `node+0x10`.

This matches the cache layout already recovered in resolver `0x29D2F0`: its slots are category-indexed with stride `0x38`, bucket pointer at slot `+0x60`, and bucket count at slot `+0x68`. This is strong structural evidence that `0xECBE50` and `0x29D2F0` operate on the same family of category-partitioned cache tables.

## Loader `0x287470` populates the same cache family

At RVA `0x2884C9`, `0x287470` loads the global pointer at RVA `0x1178970`. It calculates the category table address as:

`global + category * 0x38 + 0x60`

It passes that map structure and the address of a 32-bit local key (`[rsp+0x104]`) to `0xECBE50`. The returned value is treated as a three-pointer dynamic vector. The loader replaces its begin/end/capacity values with a local vector and releases the old shared references/storage.

Before that insertion, `0x287470` computes the key by calling `0xBA7340` at `0x288000`, with RCX pointing to `[rsp+0x110]+0x20` and EDX set to `0xFFFFFFFF`. The returned EAX is stored in `[rsp+0x104]`. For category values 2 and 3, the loader adds one to that key. A return value of `0xFFFFFFFF` takes an error path.

**The key's semantic meaning is not yet proven.** It may be derived from a string or resource descriptor, but this must be established from the body and callers of `0xBA7340`; it must not yet be called a KIDX or sprite ID.

## ThingType parser call from the loader

At RVA `0x288239`, `0x287470` calls parser `0x28ECD0` with:

- RCX = newly created ThingType object;
- EDX = current ThingType ID;
- R8D = low 8 bits of category;
- R9 = reader/context pointer;
- stack argument at `[rsp+0x20]` = a 32-bit version/value read by the loader.

This establishes that this loader path creates/parses native ThingType objects and separately inserts a category/key-indexed resource vector into the same cache family used by the resolver.

The parser itself stores the ThingType's sprite-reference vector at ThingType offsets `+0xB0/+0xB8/+0xC0`, with 12-byte records (three DWORDs). The parser and resolver are distinct stages: parsing records references; rendering later asks the resolver for a resource.

## Helper `0x287030`

`0x287030` is a shared-reference/dynamic-vector cleanup or assignment helper. Within `0x287470`, it is called with an object pointer and the address of a vector-like field at object `+0x60`. It releases referenced elements and updates vector storage. It is not a sprite decompressor and does not interpret KIDX values.

## What this resolves

1. The category cache used by the resolver is no longer just an isolated read-side structure: a loader path writes into the same category-strided map layout.
2. The exact hash-map node/value layout is established.
3. The ThingType parser is invoked from the loader with explicit ID, category, reader, and version arguments.
4. The helper `0x287030` can be excluded as a sprite decoder.

## What remains unresolved

1. The meaning of the 32-bit key returned by `0xBA7340` is unknown until its implementation/callers are inspected.
2. The exact relationship between the loader's vector values and individual KIDX references is not yet proven.
3. No runtime cache entry for KIDX 2 / ThingType 100 was observed.
4. No KIDX-2-specific branch was found in the already audited resolver `0x29D2F0` or fallback `0x29C9F0`. A cache hit can still bypass the generic fallback, so the anomalous KDAT offset 4 does not prove that the client attempts an invalid image read.
5. The global manager's initialization/constructor path is not fully identified.

## Next reproducible step

Workflow [#211](https://github.com/SmiteBoost/pokesprdat/actions/runs/51903718170) was added to export the implementation and direct callers of `0xBA7340`, plus ThingType constructor/parser helpers `0x28A7B0`, `0x28E880`, `0x28ECD0`, and `0x28B8B0`. Inspect those outputs before assigning a semantic name to the key or changing any KDAT/KIDX data.

No production DAT/SPR bytes were modified.


## Important scope correction: this is the dev-only extra-loader path

The method at `0x287470` is not the ordinary startup `loadDat` method. Native binding registration at `0x285FD0` maps:

- `g_things.loadDat` -> `0x28A7B0`
- `g_things.loadDatExtra` -> `0x287470`

The LuaJIT startup wrapper calls `loadDatExtra("/assets/things/extra")` only when `gameutil.isDevServer()` returns true. In an ordinary client session that branch is skipped. The default resource flow separately calls `g_sprites.loadSpr("/assets/things/things")`, which opens the 45 `thingsN.spr` shards.

Therefore the conclusions above must be read narrowly:

- Proven: the dev-only `loadDatExtra` path inserts a key-derived resource vector into the category-strided map inside global object `0x1178970`.
- Proven: the resolver `0x29D2F0` reads the same global object and uses the same category-strided table geometry.
- Not proven: that `loadDatExtra` is invoked in a normal client session, that it populates the entries used for the standard 45-shard `loadSpr` set, or that its key is the KIDX namespace.
- Still required: identify the native callback behind `g_sprites.loadSpr` and trace how its default shard-loading path creates/populates the resolver's cache.

The function `0xBA7340` must first be interpreted in its own context and callers. Even if it returns the same 32-bit key type accepted by the resolver cache, that alone would not prove the key is a KIDX.

This correction supersedes any broad reading of the earlier section title "Loader 0x287470 populates the same cache family": it is specifically the auxiliary, development-server-only loader.
