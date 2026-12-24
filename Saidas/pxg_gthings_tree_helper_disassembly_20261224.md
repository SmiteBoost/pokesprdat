# g_things tree caller and helper disassembly results (2026-12-24)

## Workflows

- Corrected caller scan: [51674588600](https://github.com/SmiteBoost/pokesprdat/actions/runs/51674588600), success, commit `c1f2e5e5a3f2671cf97790100bd5abf265bad91b`, artifact `17805020606`.
- Python syntax/self-tests: [51674588627](https://github.com/SmiteBoost/pokesprdat/actions/runs/51674588627), success, commit `c1f2e5e5a3f2671cf97790100bd5abf265bad91b`.
- Helper disassembly: [51674735349](https://github.com/SmiteBoost/pokesprdat/actions/runs/51674735349), success, commit `317d462837f8fdc2a3da54ee15bf968f85ab9223`, artifact `17805220056` (SHA-256 `048f02cb031c70658bd0a0a82bec5c5a51cf0f3a38551d41ef28f14962b540ac`).

## Corrected caller scan

The RSP/RBP-filtered scan still reports 13 tree-field references across five functions. This is the same set of meaningful non-stack candidates identified in the earlier broad pass; the 105 RSP-based false positives are excluded.

- `0x28ECD0`: parser handler; confirmed lookup in the generic skip-size tree.
- `0x28E770` and `0x295430`: helper paths examined below. They perform ordered-tree lookups from an object passed as an argument; they do not show insertion or initialization of the generic skip-size map.
- `0x242D00`: the +0x208/+0x210 writes are elapsed-time accumulation. The function initializes nearby timer fields, reads the timestamp counter, calls the elapsed-counter helper at `0x4AC420`, and adds elapsed deltas. These are unrelated field-offset collisions, not tree construction.
- `0x306A10`: +0x208 is read as a floating-point value in time/range calculations; unrelated field-offset collision.

The exact 13 instructions and contexts are in artifact `17805020606`, under `pxg_gthings_tree_accesses_20261224/`.

## Helper disassembly

The new artifact disassembles `0x28E770`, `0x295430`, and their direct callees.

At `0xEBB030`, the shared callee implements an ordered-tree lower-bound search: it starts from the tree root at header offset +0x10, follows child links at node offsets +0x10/+0x18, compares the node key at +0x28, and returns the candidate/sentinel node. This is a generic tree-search routine, not an insertion routine.

- `0x28E770` calls this search using the tree header at the passed object's +0x208 and the shared sentinel at the global object +0x230. It then checks the returned node and indexes associated per-category vectors.
- `0x295430` performs a similar lookup using the passed object's +0x208/+0x210 fields, checks object flags/counts, then continues into ThingType-related processing and helper calls.
- Neither focus function writes the generic skip-map root or inserts a case-ID/skip-size node. Their tree node key offset (+0x28 in the lower-bound helper) is also not the generic skip-map node contract (+0x20 U16 key, +0x22 U16 skip mode/value, 0x28-byte nodes).

Therefore these helpers must not be mislabelled as the missing skip-size map initializer. They are useful evidence for a separate ordered-tree lookup path, but they do not recover any per-case skip sizes.

## Current conclusion and next static target

The generic skip-size handler contract remains proven, but its 120-case size table is still unknown. No constructor or insertion path for that specific map has been found. The next static pass should inspect the PE CRT initializer table and the constructor call graph for the global `g_things` object, then trace any constructor that initializes the +0x208/+0x210 member using the generic skip-map node layout. If static initialization does not expose entries, the remaining decisive option is a live post-initialization memory snapshot of that map.

Do not infer skip sizes from numeric case IDs, unrelated trees, timer fields, or the 10.98 target parser. Do not change the partial DAT/SPR output based on this scan.
