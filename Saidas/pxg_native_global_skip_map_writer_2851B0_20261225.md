# Global generic-attribute skip map writer identified (2026-12-25)

## Result

The global generic-attribute skip-map population routine has been identified: native function RVA `0x2851B0`.

This is not merely a generic tree insertion candidate. Its main `loadDat` caller passes the manager instance whose global skip-map fields are at offsets `+0x208` through `+0x228`. The callee resets those exact fields, reads a U16 entry count, then reads U16 key/value pairs and inserts nodes into that same manager-owned tree.

This closes the previous gap about *which function populates the global map*. It does **not** yet recover the actual table entries or prove the semantic meaning of every possible value.

## Evidence: main loadDat caller

In `0x28A7B0` (`loadDat`):

- `0x28A7D2: mov r13, rcx` saves the manager/this pointer.
- `0x28A7EE: lea rax, [r13 + 0x208]`
- `0x28A7F5: mov qword ptr [r13 + 0x210], 0`
- `0x28A800 / 0x28A807` reset the leftmost/rightmost links to the sentinel.
- `0x28A80E: mov qword ptr [r13 + 0x228], 0` resets the node count.
- At `0x28ABA1`, the caller executes `call 0x1402851b0` after setting `RCX = r13` and `RDX = r15`.

Thus `0x2851B0` receives the same manager object that `loadDat` just reset. The `RDX` argument is a pointer to the stream-reader pointer, as shown by the callee's repeated `mov rcx, qword ptr [r14]` before calling the U16 reader `0x470070`.

## Evidence: 0x2851B0 builds the global map

Function `0x2851B0–0x28567E`:

1. Saves `RCX` as `r12` (manager) and `RDX` as `r14` (stream-reader pointer holder).
2. Destroys any old tree rooted at `[r12+0x210]`.
3. At `0x2851F4`, sets `r13 = r12 + 0x208`, the manager-relative sentinel/header.
4. Resets:
   - `[r12+0x210] = 0` (root)
   - `[r12+0x218] = r13` (leftmost)
   - `[r12+0x220] = r13` (rightmost)
   - `[r12+0x228] = 0` (count)
5. At `0x2851FC`, loads the stream object from `[r14]`; at `0x285229`, calls `0x470070` and stores the returned U16 count.
6. For each entry:
   - `0x285250–0x285253`: reads a U16 key using `0x470070`.
   - `0x285258–0x28525E`: reads a second U16 value using `0x470070`.
   - `0x2852BE`: stores the key at node `+0x20`.
   - `0x2852C5`: stores the value at node `+0x22`.
   - `0x28530C`: inserts the node using `0xEE1500`, with `R9 = r13 = manager+0x208` as the tree header.
   - `0x285316`: increments the manager's tree count at `+0x228`.

The node allocation size is `0x28`, matching the previously observed global-tree node layout. This is distinct from the ThingType-owned attribute map and from the stack-local tree in rejected candidate `0x2B9F20`.

## Additional caller

`loadDatExtra` at `0x287470` also calls `0x2851B0` at `0x287754`, with `RCX = [rsp+0x410]` and `RDX = [rsp+0xB8]`. This is a second manager/reader pair. Its relationship to the primary `g_things` instance should be traced separately; do not assume it is the same object.

## What is now known vs. still missing

Known:
- The global skip-map writer is `0x2851B0`.
- The map is populated from a stream section as: U16 entry count, followed by that many U16 key + U16 value pairs.
- Each pair becomes a node in the manager tree at `manager+0x208`, with key at node `+0x20` and value at node `+0x22`.
- The map is reset and repopulated during `loadDat`.

Still missing:
- The actual bytes/values in this stream section for the PXG client data being reconstructed.
- The complete set of attribute IDs and their corresponding values.
- Runtime confirmation that the primary caller's manager pointer resolves to the global pointer slot/object identified in the earlier reports (the receiver-relative layout and caller flow are already strongly consistent).
- Whether `loadDatExtra` populates a distinct auxiliary map or another instance of the same structure.

## Next steps

1. Trace where `r15` is initialized in `loadDat` and determine the exact stream offset at the `0x28ABA1` call.
2. Inspect the stream-reader and resource-loading setup to locate the corresponding bytes in the original DAT resource or runtime buffer.
3. Extract the U16 count and U16 pairs, then cross-check every key against the 120 generic attribute cases.
4. Verify the special `0xFFFF` value means a U16-length-prefixed payload (already established in the generic parser path); all other values are fixed byte advances.
5. Investigate the `loadDatExtra` caller independently.

No partial DAT/SPR output was changed by this investigation. Do not substitute guessed values into the builder.
