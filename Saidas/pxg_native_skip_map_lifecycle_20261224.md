# Native ThingType skip-map lifecycle xrefs (2026-12-24)

## Finding

The extended static xref scan classifies the global skip-map pointer target as RVA `0x13B6C40` in the PE `.bss` section (not file-backed data). The target is a native global object. A code reference to its base occurs in function `0x285FD0`, which registers Lua methods on the `g_things` binding, including `loadDat`, `loadDatExtra`, `loadKeys`, `liveReload`, and `setLiveReload`. This ties the object address to the `g_things` subsystem, although the exact C++ class/member layout is not fully recovered.

A second function, `0x286A90`, is a global-object cleanup/destructor path. Its RIP-relative accesses include object offsets `+0x210`, `+0x208`, and many other members. At `+0x210`, it loads a root pointer and walks nodes, calling helper `0x2849A0` with the node's `+0x18` field, then freeing each node with size `0x28`. This agrees with the generic parser handler's independently observed map node layout: links at `+0x10`/`+0x18`, U16 key at `+0x20`, and U16 payload-size/mode at `+0x22`.

## What is established

- Global pointer slot: RVA `0x1178990`.
- Initial pointer value: VA `0x1413B6C40`, target RVA `0x13B6C40`.
- Target section: `.bss`, virtual size `0xC6020`, raw size `0`; it is not a static initialized byte array in the file.
- Function `0x285FD0` references the target base while registering `g_things` Lua methods.
- Function `0x286A90` contains cleanup code for the member at target offset `+0x210`; it frees nodes of size `0x28`.
- The destructor path is consistent with the parser's ordered-tree lookup layout and supports the interpretation that the generic skip-size map is a member of the `g_things` global object.

## What is not established

- The constructor or initializer that populates the tree has not been found.
- No U16 key/value entries have been recovered; no per-case payload sizes are assigned.
- The exact role of every member offset in the `g_things` object is not established.
- A destructor's cleanup traversal is not proof of the tree's live post-initialization contents.
- The on-disk `.bss` target has no raw bytes; the pointer value is an address, not a serialized map.

## Next steps

1. Expand xref coverage across all aligned qword offsets in the first `0x300` bytes of the object, not only `+0x208` and `+0x210`.
2. Disassemble the parser handler at `0x28EDD0`, its skip/read helpers, the node cleanup helper `0x2849A0`, and every function referencing the object's embedded fields.
3. Identify the global constructor/initialization path through CRT initializer entries and callers, then trace tree insertions to recover key/value pairs.
4. If static initialization is insufficient, instrument the live client after its data load to snapshot the tree nodes. Do not confuse the login-screen timing issue with the point at which the table is populated.

## Reproduction

- GitHub Actions run: [51664771869](https://github.com/SmiteBoost/pokesprdat/actions/runs/51664771869)
- Artifact: `pxg-native-pe-loader-xrefs`, ID `17801055390`
- Scanner: [pxg_scan_native_attribute_skip_map_xrefs.py](../pxg_scan_native_attribute_skip_map_xrefs.py)
- Generic handler evidence: [pxg_native_generic_attribute_skip_handler_20261224.md](pxg_native_generic_attribute_skip_handler_20261224.md)

The result is a lifecycle/layout narrowing, not a recovered skip map.
