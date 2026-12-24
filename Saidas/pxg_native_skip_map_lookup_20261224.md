# Native ThingType skip-map lookup path (2026-12-24)

## Result

The expanded xref/disassembly workflow completed successfully on scanner commit `87c23ff8591a18919ee3b11214e70ca9722a6aa2` (run [51665843255](https://github.com/SmiteBoost/pokesprdat/actions/runs/51665843255), artifact `17799993189`). The artifact digest is `sha256:04173f124851c0891f3bcb5345705fd7c989905eecdca64b00d45d61b198fd20`.

The scan reports 183 static references across 12 functions for the global pointer slot and aligned qword fields in the first `0x300` bytes of its target. It disassembles the parser containing handler `0x28EDD0`, the global cleanup path `0x286A90`, and the node-tree cleanup helper `0x2849A0`.

## Lookup behavior confirmed in the parser

At `0x28EDD0`, the generic attribute handler loads the global `g_things` object pointer from slot RVA `0x1178990`, reads the tree root from object offset `+0x210`, and searches the ordered tree using the U16 attribute/case ID at node offset `+0x20`. The embedded header/sentinel address is `g_things + 0x208`. The search compares the key and follows node links at `+0x10` and `+0x18`.

When a matching node is found, the parser later reads its U16 payload-size/mode at node offset `+0x22`:
- Values other than `0xFFFF` are passed as a fixed byte count to the skip helper (call at parser RVA `0x291164`, target `0x46FF70`).
- `0xFFFF` selects a length-prefixed path (branch at `0x291158`, target RVA `0x291530`), which reads a U16 length and skips that many bytes.

This independently confirms the tree's key/value interpretation and the fixed-vs-length-prefixed skip semantics. It does **not** reveal any actual key/value entries.

## Lifecycle and insertion status

- `0x286A90` is a cleanup path for the global object. It loads the root at `+0x210`, traverses the tree using node links `+0x10/+0x18`, and frees nodes with allocation size `0x28`.
- `0x2849A0` is the recursive subtree cleanup helper called by that destructor; it follows the same node link layout and frees nodes of size `0x28`.
- The parser's lookup path reads the tree but the observed instructions do not populate it.
- The expanded static xref set contains no direct code reference to the sentinel field `+0x208` outside the parser's computed address and destructor's member cleanup, and no direct write to the root field `+0x210` was identified in the scanned xrefs.
- The target object is in `.bss` (RVA `0x13B6C40`), so its file bytes are not initialized runtime state.

The remaining task is to locate the global constructor/initializer or a separate registration routine that inserts the U16 key and payload-size entries. The next static avenue is the PE CRT initializer table and constructor call graph; if that does not expose the map, a live snapshot after data initialization is required.

## Limits

No per-case skip sizes are recovered by this pass. Do not add payload sizes to the DAT parser, classify unknown attributes, or emit guessed data from this evidence. The result narrows the runtime lookup contract only.

## Reproduction

- Scanner workflow: [51665843255](https://github.com/SmiteBoost/pokesprdat/actions/runs/51665843255)
- Python syntax/self-test workflow: [51665843356](https://github.com/SmiteBoost/pokesprdat/actions/runs/51665843356)
- Artifact: `pxg-native-pe-loader-xrefs`, ID `17799993189`
- Scanner: [pxg_scan_native_attribute_skip_map_xrefs.py](../pxg_scan_native_attribute_skip_map_xrefs.py)
- Prior lifecycle report: [pxg_native_skip_map_lifecycle_20261224.md](pxg_native_skip_map_lifecycle_20261224.md)
