# ThingType string-map insertion helper: 0x28CAD0 (2026-12-24)

## Evidence source

Workflow [51682418972](https://github.com/SmiteBoost/pokesprdat/actions/runs/51682418972) completed successfully. Artifact `pxg-native-pe-loader-xrefs` ID `17807467440`, SHA-256 `507bb7398c8e387cb3959526c3d6191a4b85ff6b1e4b7daf9cfa7bb33ff26958`, contains the updated 64-bit native disassembly. The native attribute skip-map report includes exact function bounds and instructions for `0x28CAD0` (`0x28CAD0–0x28CF17`).

## Caller and arguments

The ThingType parser `0x28ECD0` calls `0x28CAD0` at RVA `0x290C7F`. Immediately before the call:

- `rcx = r14 + 0x208`: tree header embedded in the current ThingType.
- `rdx = r12`: insertion hint/position argument.
- `r8 = rsp + 0x140`: address of a temporary string-range descriptor; its first qword is populated from `[rsp+0x38]`.

This independently confirms that this call site is operating on the per-ThingType tree, not a global manager tree.

## Helper behavior

At entry, `0x28CAD0`:

1. Saves `rcx` as the tree object (`rdi`), `rdx` as the hint/position (`rsi`), and `r8` as the temporary string descriptor (`rbp`).
2. Allocates a `0x48)-byte node.
3. Sets up a string object at node offset `+0x20), with inline storage beginning at `+0x30), and calls `0x28B9C0` to construct it from the supplied begin/end range.
4. Initializes the 32-bit field at node offset `+0x40` to zero.
5. Compares string ranges using helper `0xAE59A0`, walks the existing ordered tree, and reaches the tree insertion routine `0xEE1500` with the newly allocated node and insertion links.
6. Updates the tree size at `[rdi+0x28]`.

This is consistent with insertion into an ordered tree keyed by text/string, with a 32-bit mapped value at node `+0x40).

## Cross-check against lookup

Existing helper `0x28E770` searches the tree embedded in the ThingType at `+0x208), using the global manager's `+0x230` object as the lookup key/context. If it finds a node, it reads the mapped U32 at node `+0x40`, validates it against the ThingType vector length for the current category, and uses `0x284D00` to retrieve the corresponding ThingType. This supports interpreting the structure as a text-keyed ThingType lookup/remapping table (or closely related name-to-category-index mapping).

## Relevance to the 120 generic attribute cases

`0x28CAD0` is **not evidence of the missing generic attribute skip-size table**. Its node value is consumed by `0x28E770` as a category-local ThingType vector index, not as a serialized byte count to skip. Do not use these tree entries to fill any of the 120 unresolved sizes.

The prior tree ownership correction remains valid. The 120 dynamic cases remain unresolved. The next investigation must return to the generic attribute parser dispatch: identify the path that creates/initializes the per-case skip sizes and recover the 120 values from its real source (static table, loader input, or runtime state). Inspect the callers and data references of the parser's generic dispatch and its 120 dynamic targets; keep the string-map helper separate from that work.
