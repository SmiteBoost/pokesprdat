# KIDX resolver cache layout audit

Date: 2026-12-25

## Scope and evidence

This pass re-examined the PE64 disassembly artifact from workflow `51745546840`, artifact `17833129622`, specifically:

- `pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_kidx_cache_lookup_29d2f0.json`
- `pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_kidx_fallback_callees.json`
- The artifact's direct-call and pointer-slot cross-reference CSVs.

This is static PE evidence. It does not prove that a particular branch executes during a normal client session.

## Resolver argument contract and category slot

The function begins at RVA `0x29D2F0`. Its first four arguments arrive in the Windows x64 registers:

- RCX: output/result pointer (copied to RDI at `0x29D303`).
- RDX: manager/cache object (copied to RCX at `0x29D30E`).
- R8D: requested KIDX (copied to EBX at `0x29D311`).
- R9: reader/resource context (saved at `0x29D314`).

The function's stack arguments are read at `0x29D358` and `0x29D360`:

- Argument 6 is loaded from `[rsp+0x2E8]` into RDX.
- Argument 5 is loaded from `[rsp+0x2E0]` into R8D.

The category-related argument is argument 6, based on the already documented cache-miss call contract. At `0x29D368..0x29D37A`, the resolver computes:

`slot = this + argument6 * 0x38`

The instructions are:

- `0x29D368 lea rax, [rdx*8]`
- `0x29D373 sub rax, rdx`
- `0x29D376 shl rax, 3`
- `0x29D37A lea rdx, [rcx+rax]`

This is exactly `(index * 8 - index) * 8 = index * 56`, so each category-indexed slot has a 0x38-byte stride.

## Per-category cache fields

The resolver then checks `[slot+0x78]` at `0x29D37E`. If zero, it branches to `0x29D600), which reads `[slot+0x70]`. The exact semantic names of these two fields are not established.

For the hash lookup, it forms `r9 = slot + 0x60` at `0x29D389`, then reads:

- `[r9+0]` at `0x29D39A`: pointer to the bucket array.
- `[r9+8]` at `0x29D393`: bucket count.

It divides the requested KIDX by the bucket count and uses the remainder to select a bucket:

- `0x29D390 mov eax, r8d`
- `0x29D393 mov rsi, [r9+8]`
- `0x29D397 div rsi`
- `0x29D39A mov rax, [r9]`
- `0x29D39D mov r12, [rax+rdx*8]`

The hash nodes are linked. The lookup compares the requested KIDX with the U32 key at node offset +8 (`0x29D3AD..0x29D3B8)); on mismatch it follows the next-node pointer at offset +0 (`0x29D3BA..0x29D3E1`) and confirms the candidate remains in the same bucket.

On a hit, the node's resource vector is read from offsets +0x10 and +0x18 (`0x29D3F3..0x29D3FE`). The resolver calculates its element count and compares it with argument 5 (`EBX`) at `0x29D402`. It then selects the requested vector element.

## Cache miss behavior

If the selected bucket is empty, no node matches, or the category slot's guard fails, control reaches the cache-miss path at `0x29D640`. The resolver passes the selected KIDX, reader pointer, category-related argument, reference selector, and node descriptor to fallback `0x29C9F0` at `0x29D676`.

The fallback path still has the previously documented generic header decode and payload-size guard. The cache layout explains why a cache hit can avoid the KDAT fallback entirely; it does not explain how a cache entry is populated.

## What this establishes for KIDX 2

- KIDX lookup is scoped by a category-indexed manager slot; it is not merely a global KIDX-to-offset lookup.
- The category slot contains (at minimum) a bucket pointer/count pair at offsets +0x60/+0x68 relative to the manager object plus additional fields around +0x70/+0x78.
- A cache hit returns an entry's selected resource-vector element. Therefore, KIDX 2 could be resolved without seeking to KDAT offset 4 if the relevant category slot already contains a matching node.
- The Item ThingType 100 vector identifies KIDX 2 as reference index 1, but the current static evidence does not establish which category slot/selector reaches this resolver for that item, whether a matching node is populated, or what resource pointer/vector element is returned.

## Negative findings and limits

The artifact's `raw_function_call_target_xrefs.csv` (94 rows) and `call_target_xrefs.csv` (735 rows) contain no direct callsite targeting RVA `0x29D2F0`. This is consistent with an indirect/virtual invocation but does not prove one. The existing pointer-slot code-xref scan is empty for this artifact's string/RTTI-derived slots and cannot identify the resolver's vtable entry.

The separate `g_things` ordered-tree helper reports do not establish that their tree is this category-indexed hash cache. They remain separate structures unless a direct object/layout link is found.

The artifact does not contain the original PE image or a complete all-functions disassembly suitable for a reliable search for every write to the cache's bucket array. Consequently, this pass did not identify the cache constructor, bucket allocator, insertion routine, or startup population path. No constructor or writer is claimed.

## Next static target

The next useful input is a full PE analysis that retains data-section bytes and emits:

1. all xrefs to the resolver function address `image_base + 0x29D2F0`, including address-taken/vtable references;
2. all code references and writes to the manager/cache object's category-slot offsets `+0x60`, `+0x68`, `+0x70`, and `+0x78`, with register provenance and stride `0x38`;
3. candidate functions that allocate bucket arrays, initialize bucket counts, or write node fields `+0`, `+8`, `+0x10`, and `+0x18`;
4. constructor/initializer callers for the manager object once its global or owning object is identified.

Do not equate the generic `g_things` ordered tree with this hash cache. Do not treat KIDX 2 as invalid based only on the conditional KDAT offset-4 calculation. Do not alter production DAT/SPR outputs from this audit.
