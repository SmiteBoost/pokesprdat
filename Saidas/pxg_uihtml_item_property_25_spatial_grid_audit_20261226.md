# UIHtml Item property 0x25: spatial-grid target audit (2026-12-26)

## Result

The real target behind the UIHtml Item property-0x25 wrapper at RVA `0x315910` is a coordinate-keyed hash-table lookup, not a KIDX resolver or sprite decoder. The second target, `0x276BA0`, performs floating-point coordinate calculations and repeatedly calls that lookup while traversing/updating grid entries. This narrows the likely domain of property 0x25 to a spatial/map-grid operation, but does not yet identify its exact user-visible meaning.

Evidence: native PE workflow run [51880216310](https://github.com/SmiteBoost/pokesprdat/actions/runs/51880216310), artifact `17885563908`, PE64 report files:
- `uihtml_nested_object_helper_315910.json`
- `uihtml_nested_object_helper_315910_callers.json`
- `uihtml_nested_object_helper_276ba0.json`
- `uihtml_nested_object_helper_276ba0_callers.json`

## RVA 0x315910: coordinate-keyed hash lookup

The 296-byte function receives RCX as the table/manager and RDX as a pointer to a 3-D coordinate key. It reads three DWORD fields at offsets +0, +4, and +8. The first two are checked for nonnegative values and bounded against 0xFFFE. It derives 32-unit cell coordinates using arithmetic shifts by five, computes a bucket/table slot, and walks collision chains.

The node key comparison uses the cell coordinates and low five-bit intra-cell coordinates. The table slot stride is 0x38 bytes. On a match, the function returns the address of the stored value/pair member (node + 0x10 plus an indexed element offset); on a miss it returns the table's empty/default slot. This is consistent with a spatial hash/grid indexed by X/Y/Z, not a KIDX-keyed resource cache.

The caller census contains 77 PE64 callsite records for this target. Examples:
- `0x26A7D0` and `0x26AA30` construct bounded coordinate triples and query the same global table.
- `0x27DF70` queries a coordinate derived from an object's position fields at +0x64/+0x6C.
- `0x27F850` iterates coordinate positions and queries the table.
- `0x297B20` passes an object-relative coordinate address at `RCX+0x1C` to the lookup.

These independent callers support the coordinate-grid interpretation.

## RVA 0x276BA0: grid traversal/update helper

The 553-byte function performs float-to-integer coordinate conversion, uses fixed-point/fractional arithmetic, iterates grid positions, and calls `0x315910` at callsite RVA `0x276CEC`. It also manages references to entries returned from the grid and invokes another helper `0x276A50` when replacing/updating an entry.

The direct caller census identifies `0x280340` as the only direct caller of `0x276BA0` in this scan. That caller checks bit 2 of a global flag at `[global+0x26C]` before invoking the helper. This matches the wrapper behavior previously observed in `0x276DD0`.

## Consequence for UIHtml Item property 0x25

The dispatcher case 0x25 calls wrapper `0x296E90`, which forwards `RCX+0x1C` and a global table pointer to `0x315910`, and wrapper `0x276DD0`, which conditionally dispatches to `0x276BA0` when global flag bit 2 is set.

The new bodies show that this is a coordinate/spatial-grid path. They do **not** show a KIDX lookup, KDAT seek, SPR ordinal lookup, zlib decode, or native ThingType frame-consumer call. The current evidence therefore does not support treating property key 0x25 as a sprite reference. A plausible interpretation is that the Item property update registers or refreshes a coordinate-associated map/grid entry, but the exact semantics and the relationship between Item fields and world/map state remain unproven.

## Limitations and next target

- The coordinate-keyed table is strongly supported by the actual key reads, 32-unit coordinate partitioning, collision-chain lookup, and independent callers.
- The exact semantic meaning of the three coordinate DWORDs and the value stored in the table is not named.
- The exact effect of `0x276A50` and the Item-relative fields passed by `0x296E90` remains to be traced.
- This does not resolve ThingType 100 / KIDX 2 or produce a new ThingType-to-SPR mapping.
- No runtime hooks/captures were used and no production DAT/SPR data was modified.

Next static step: inspect `0x276A50`, the writer/inserter paths for the table used by `0x315910`, and all writes/reads to the nested Item coordinate fields at +0x1C..+0x27. Keep this track separate from the native KIDX resource cache until a concrete call/data link is found.


## Follow-up: RVA 0x276A50 is a pointer-vector append/replace helper

The subsequent explicit disassembly of `0x276A50` corrects any overly broad interpretation that this helper itself performs spatial calculations. It does not read coordinates or hash keys. It:

- Receives an object in RCX and a pointer-to-pointer in RDX; loads the candidate object from `[RDX]` and acquires a reference when non-null.
- Reads a 16-bit element count at object offset `+0x3A` and the current backing pointer at `+0x3C`.
- Allocates a new pointer-array block sized for count+1, places the candidate pointer at the appended slot, transfers existing entries, clears the old slots, and releases/retires old references and the old backing allocation.
- Stores the new backing pointer and incremented count, then calls/tail-dispatches to `0x318510` with a global pointer, the object field at `+0x64`, and flag 1.

The caller census for `0x276A50` contains exactly one direct caller in the PE64 scan: `0x276BA0`, at RVA `0x276BFD`. Thus the evidence supports a dynamic collection of object pointers maintained by the grid traversal/update helper. It does not identify the semantic type of those objects or prove what the notification at `0x318510` does.

The spatial-grid conclusion rests on `0x315910`'s coordinate-keyed lookup and `0x276BA0`'s coordinate conversion/traversal plus call into that lookup. `0x276A50` is a collection-management subroutine used by that traversal, not an independent coordinate lookup.

Next target: inspect `0x318510` (new explicit target added in scanner commit `f65cbc0e6b0cb1abfe46cf56336fe35dbc30b372`) and determine the type/ownership semantics of object pointers stored in the +0x3C vector. The workflow for that commit is run [51886048722](https://github.com/SmiteBoost/pokesprdat/actions/runs/51886048722), currently queued at the last check.


## Follow-up: grid write paths and object eligibility predicate (workflow #206)

Workflow [51894340997](https://github.com/SmiteBoost/pokesprdat/actions/runs/51894340997) completed successfully; artifact `17892590356` was inspected. PE64 disassembly adds the following detail:

### RVA 0x2E5430: multi-cell coverage/update path

- The function receives a coordinate triple through RDX and an object/pointer context through R8. It derives a grid/hash key from the coordinate values and the global cell divisor, then obtains a slot through helper `0xECAB40`.
- It reads two byte-sized extent/dimension fields from the referenced object at offsets `+0x74` and `+0x75`, scales them by a floating-point cell factor, and computes an integer coverage rectangle from the base coordinates.
- It iterates the resulting coordinate cells, derives each cell's key, obtains each corresponding slot through `0xECAB40`, and sets byte `+0x3C` on those slots. The path therefore updates/marks multiple grid cells for an object's extent; the exact meaning of the flag and dimension units remains unnamed.
- This is consistent with grid coverage/dirty marking, not with KIDX lookup, KDAT parsing, SPR decompression, or ThingType frame resolution.

### RVA 0x2E5120: single-cell metadata update path

- This branch checks the third coordinate component against 15, obtains object/state values through helpers `0x277BD0`, `0x2793F0`, `0x2758A0`, and `0x277B50`, and clamps a computed byte value to 255.
- It obtains a grid slot through `0x2E30D0`, computes the target cell from the coordinate pair and the global cell divisor, then addresses a three-byte record at slot+0x24 plus a three-byte-per-cell index.
- It compares/writes the three bytes of that cell record and sets slot flags at `+0x3C` and `+0x3D` when the record changes. If the cell record already matches, it avoids the write/dirty update.
- This is another grid-state update path, with per-cell metadata. The three byte fields and their high-level meaning are not yet identified.

### RVA 0x274C60: object eligibility predicate

The complete function is only nine bytes: it returns whether the 16-bit word at `[RCX+0x1C]` equals zero. Its caller at `0x30E...` iterates a collection of object pointers, skips null entries, calls this predicate, and skips the object when the result is true; otherwise it reads fields at object+`0x64` and object+`0x68` and proceeds with further processing. This is a simple empty/eligibility test, not a sprite decoder. The field's semantic name is not established.

### Updated conclusion and boundary

The two dispatcher destinations `0x2E5430` and `0x2E5120` both manipulate coordinate-indexed grid slots: one marks coverage across a multi-cell extent, while the other updates a compact per-cell three-byte record. This strengthens the conclusion that UIHtml Item property `0x25` belongs to a spatial/grid state path. It does not connect that property to ThingType IDs, KIDX, KDAT, SPR, or the native frame consumer. The `0x274C60` predicate is similarly unrelated to sprite decoding based on its body.

No runtime capture was performed and no production DAT/SPR bytes were modified. Keep this branch separate from the KIDX resource cache investigation.

Next step for this branch, only if needed: identify the writer/reader semantics for grid-slot fields `+0x3C`, `+0x3D`, and the three-byte cell records. Otherwise return priority to the native ThingType/KIDX cache population and the missing ThingType-to-SPR resolver.
