# KIDX 2: null-resource handling in the native ThingType renderer (2026-12-26)

## Question

Can a low-KIDX reference with no KDAT object segment be an intentionally empty frame component, rather than a fatal bad pointer?

## Confirmed source-side facts

The namespace audit and pointer/segment crosswalk establish:

- Low KIDX range: 0..2966, KDAT object-pointer namespace.
- High KIDX range: 2967..294903, SPR-parent namespace.
- KIDX 2 decodes to KDAT relative offset 4 and has no corresponding KDAT object segment.
- It is the only missing low-KIDX object pointer in the current 2,967-entry table.
- In the parser-consumed Item 100 group, the 16 8-byte references are KIDX 1..16, all A=0/B=0; KIDX 2 is reference index 1 (zero-based).
- ThingType Item 12650 shares the same native reference vector as ThingType Item 100.

The pointer table cross-check confirms that KIDX 0, 1 and 3..16 point to starts within known KDAT object segments. KIDX 2 is the isolated exception; its offset 4 falls in the outer KDAT envelope's Adler-32 field.

## Resolver and fallback behavior

The already audited resolver 0x29D2F0:

- Has an early null return for KIDX zero.
- Searches the category-indexed hash cache for the requested key.
- On cache miss, calls fallback 0x29C9F0 with the selected reader/context and KIDX.
- Checks the fallback output pointer; if it is null, the resolver returns null rather than constructing a sprite object.

The generic fallback path reads U16 width and height (XOR 0xFACE) and U32 compressed length (XOR 0xBABACA11) from the selected reader. Under the conditional assumption that KIDX 2 selects the KDAT reader and seeks to relative offset 4, the decoded values would be 6847 x 26086 and compressed length 616,437,736 bytes. The latter exceeds the native fallback's 0xFFFFFF (16 MiB - 1) size guard, so this path is rejected before the image decoder is called.

Important limitation: this does not prove that KIDX 2 reaches the fallback at runtime. A category-cache hit could bypass it, and the exact reader selected for KIDX 2 has not been observed.

## Renderer explicitly tolerates a null resource

The native UIItem ThingType renderer is function 0x292540.

### First resolver callsite: 0x293158

The call sequence is:

1. 0x293158 calls resolver 0x29D2F0.
2. The renderer reads the resolver's output pointer from [rsp+0xC0].
3. At 0x293165, it tests that pointer.
4. If null, it branches to 0x2935A0.
5. The null branch updates the frame bounds using ThingType dimensions at +0x4C/+0x50, then jumps to the common frame-iteration path at 0x293238.
6. It bypasses the blitter call at 0x2931FC.

Thus a missing frame resource at this callsite is skipped; it is not passed to the blitter as a valid image.

### Second resolver callsite: 0x29364C

The second path:

1. Calls resolver 0x29D2F0 at 0x29364C.
2. Tests the result slot [rsp+0x100] at 0x293651.
3. If null, branches to 0x293718.
4. The null branch clears the temporary resource pointer and performs its release/cleanup checks, then returns to the enclosing render loop without running the image composition path for that reference.

This independently confirms that the renderer has a deliberate null-resource path for its second resolver callsite too.

## Best-supported interpretation

KIDX 2 is a structurally missing low-KIDX object reference. The native renderer is designed to tolerate null resolver results and skip the corresponding component. Therefore an empty/missing component is a plausible explanation for the single KIDX 2 slot in Item 100/12650.

This is not yet proof that KIDX 2 is an intentionally authored blank slot. The remaining alternatives include an invalid/incomplete pointer entry or a context/cache-specific resource that has not been observed.

## What this means for reconstruction

- Preserve the original KIDX 2 reference and its position in the native frame vector.
- Do not invent a KDAT object or sprite for it.
- For a diagnostic candidate composition only, model a null result as a transparent/no-op component while retaining the original reference in metadata.
- Do not promote that behavior into the production DAT/SPR converter until either a clean runtime observation or an independent source-format invariant confirms it.

## Next evidence required

A targeted runtime observation should capture exactly one native Item 100 render and record:

- category Item, ThingType ID 100, reference index 1, KIDX 2;
- resolver cache hit or miss;
- fallback reader identity and seek offset if a miss occurs;
- final resolver output pointer;
- whether the renderer takes the null branch at 0x293165 or the corresponding second-callsite branch.

The previous mass scans and resolver-only captures did not observe Item 100/KIDX 2. Do not repeat them without a clean process and a controlled render of Item 100.

## Sources

- Saidas/pxg_kidx_offset4_shared_sentinel_audit_20261225.md
- Saidas/pxg_kidx_initial_pointer_segment_crosscheck_20261225.md
- Saidas/pxg_parser_group_kidx_namespace_audit_20261223.md
- Saidas/pxg_kidx2_static_resolver_cache_audit_20261225.md
- Workflow #210 artifact 17894632271, function reports thingtype_kidx_cache_lookup_29d2f0.json and uihtml_nested_object_helper_292540.json

No production DAT/SPR bytes were modified.
## Resolver cache lookup: exact key/category/KIDX roles

A further instruction-level cross-check of `0x28DC40` against `0x29D2F0` corrects the cache-hit description and explains which values select the optional override:

- The renderer callsite supplies the selected frame's KIDX in `R8D`.
- The renderer supplies the ThingType identifier from `[ThingType+0x20]` as the first stack argument (`[rsp+0x20]` at the caller).
- It supplies the category from `[ThingType+0x1C]` as the second stack argument (`[rsp+0x28]` at the second resolver callsite).
- It passes the SpriteManager/global context through `RDX` and the ThingType context pointer `[ThingType+0xA0]` through `R9`.

Inside `0x29D2F0`, the second stack argument selects the category table at `global + category*0x38 + 0x60`. The first stack argument is the 32-bit hash key compared with each node's key at `node+8`. The matching node contains a dynamic vector at `node+0x10..+0x18`. The original `R8D` KIDX is checked against that vector's count and, when in range, selects element `KIDX-1`.

Therefore the optional cache is keyed by **ThingType identity and category**, and its value is a KIDX-indexed vector of resource objects. It is not a simple cache keyed by KIDX alone. If the matching node or selected vector element is unavailable, the resolver calls `0x29C9F0` with the manager, KIDX, ThingType key/category and context.

This matters for KIDX 2: the `offset 4` value in the raw KIDX pointer table is not itself what `0x29D2F0` compares as the cache key. The resolver first has an opportunity to resolve `(category, ThingType ID, KIDX=2)` from its per-ThingType resource vector. Only if that route misses does it call the fallback that uses the global normalized KIDX-to-SPR mapping. The KIDX2 fallback result therefore remains unknown until we inspect the standard cache producer or make a clean targeted runtime observation.

Source instructions: `0x28DC40` callsites `0x28DF97..0x28DFB5` and `0x28DD3D..0x28DD61`; resolver `0x29D2F0` instructions `0x29D358..0x29D404` (category/hash lookup), `0x29D514..0x29D523` (KIDX-1 vector selection), and `0x29D640..0x29D676` (fallback).
## New mixed-namespace evidence: KIDX 2 occurs in two accepted source groups

Workflow [#461](https://github.com/SmiteBoost/pokesprdat/actions/runs/51907465026) published mixed-namespace artifact `17896635484`. Unlike the older all-high-only physical SPR export, this additive export preserves both low KDAT-object edges and high SPR-parent references in original tuple order.

Artifact README totals:

- 24,964 accepted groups and 65,680 preserved tuples;
- 6,089 low KDAT-object edges and 59,591 high SPR-parent references;
- 3,433 low-only groups, 21,194 high-only groups and 337 mixed groups;
- exactly two low references whose target object has no segment; both target KIDX/object index 2.

The exact two rows from `kdat_object_edges.csv` are:

| Group | Source object | Group index in segment | Group marker offset | Shape | References | KIDX2 reference index | A/B |
|---:|---:|---:|---:|---|---:|---:|---:|
| 4054 | 263 | 31 | 825 | 4x4 patterns, 1 layer, 1 phase | 16 | 1 | 0/0 |
| 24961 | 2965 | 12 | 1888 | 3x3 patterns, 1 layer, 1 phase | 9 | 1 | 3/3 |

Both groups are classified `low_only`; neither includes a high SPR-parent reference. In each, KIDX2 is the second tuple (`reference_index=1`, zero-based). The second occurrence has nonzero A/B offsets, which is consistent with a missing nested component being placed at a different destination, but does not prove how the native loader treats it.

### Candidate source-object identity (not proven)

The separate object-to-ClientID candidate crosswalk supplies these leads:

| Source KDAT object | Candidate OldClientId | Candidate NewServerId / native Item ID | Category candidate | Identity proven? |
|---:|---:|---:|---|---|
| 263 | 263 | 7614 | Item | No |
| 2965 | 2965 | 2085 | Item | No |

Both rows have `mapping_status=candidate_join` and `object_to_thingtype_identity_proven=0`. They must not be described as confirmed native ThingType IDs. If later runtime work establishes those joins, the two source groups are useful independent test cases alongside Item 100.

### Interpretation update

KIDX2 is not merely an isolated missing pointer in the raw table: at least two structurally accepted groups deliberately/actually carry it as a low-object tuple, in the same tuple position, with different A/B values. The source export does not establish whether those tuples are intentional empty slots, broken references or placeholders. The native renderer's null-resource branches remain compatible with a no-op result, but a targeted runtime snapshot is still required.

Keep both raw tuples exactly as serialized. Do not replace them with KIDX0, remove them, or synthesize a child KDAT segment.
## Superseding correction: live Item 100 snapshot resolves input 2 to a valid SPR parent

The previous section 'Best-supported interpretation' proposed that Item 100's KIDX2 could be a null/empty component. That was a reasonable static hypothesis but is superseded by the live memory snapshot now committed at `Saidas/pxg_item100_kidx2_live_cache_probe_20261226.json`.

For `(category=Item, ThingType ID=100)`, the live SpriteManager category linked-list head was null and no per-ThingType cache node was found. Static resolver disassembly shows that this state takes the linked-list miss path and calls fallback `0x29C9F0` at `0x29D676`.

The same snapshot shows the global normalized fallback vector has 294,858 entries and 45 loaded SPR streams. Resolver input ID 2 selects shard 0 and outer header offset decimal 1156 (`0x484`). The independent shard-0 record index confirms that offset is record ordinal 1, dimensions 32x32, compressed payload 829 bytes. Resolver inputs 1..16 all match the first 16 shard-0 record headers.

The original probe's high-ID comparison was mislabeled: it compared live resolver input ID 145360 to the raw KIDX-file row 145360 (`0x1562998`). Those are different identifier domains. The correct independent control is native Sprite ID 145360 -> shard 13, record ordinal 2097, header `0x156F4A9`; the live mapping matches that exact value. Corrected probe commit: `6a1dc29`.

**Corrected conclusion for Item 100:** on the observed loaded-client state, resolver input 2 has a valid global fallback mapping to `things0.spr` record ordinal 1. Do not model this Item 100 component as null and do not synthesize a blank sprite. The raw KDAT pointer-map row 2 still separately decodes to KDAT offset 4 and has no KDAT object segment; that structural fact does not determine the SpriteManager fallback result.

The probe did not invoke the renderer or capture the final pixel buffer; the expected fallback route is inferred from the confirmed resolver branch and the read-only memory snapshot. The two other KDAT groups that contain low reference 2 must be checked against their own actual ThingType/cache contexts before applying this conclusion to them.

Full new evidence and reproducible mapping: [Item 100 / resolver input 2 live-resolution audit](pxg_item100_kidx2_live_resolution_20261226.md). Report commit: [2ac955b](https://github.com/SmiteBoost/pokesprdat/commit/2ac955b986fb773c70b993d954b53cdc0d9d80eb).