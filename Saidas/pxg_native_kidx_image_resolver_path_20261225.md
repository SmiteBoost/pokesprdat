# Native KIDX resolver path: ThingType frame references to cached image buffers

Date: 2026-12-25
Binary: `pxgme.exe` PE64
Evidence: workflow [51722120335](https://github.com/SmiteBoost/pokesprdat/actions/runs/51722120335), artifact `17823514371`, files `thingtype_kidx_consumer_callees.json`, `thingtype_kidx_cache_lookup_29d2f0.json`, `thingtype_kidx_fallback_callees.json`, and `thingtype_frame_buffer_initializer.json`.

## Executive result

The native ThingType frame consumer at RVA `0x28DC40` obtains the KIDX from each selected 12-byte frame-reference record and calls the same resolver, RVA `0x29D2F0`, at callsites `0x28DD61` and `0x28DFB5`. The consumer does not branch on the KIDX namespace before these calls.

The resolver performs a KIDX-keyed cache lookup. On a cache miss, it calls fallback loader `0x29C9F0` at `0x29D676`. The fallback reads two U16 values from the KDAT stream and passes them to frame-buffer initializer `0x240240`. That initializer reads the packed pair, multiplies the two U16 dimensions, and initializes a pixel-buffer object. This is strong evidence that the fallback path materializes a dimensioned image/frame buffer for a KIDX resource.

**Important correction to the low-KIDX graph interpretation:** the structural graph built by scanning accepted `FF FF` groups inside low-KIDX object segments is not proof that the renderer recursively expands those groups. The native path observed so far resolves each frame-reference KIDX through a shared image resolver and a cache/fallback loader. Do not flatten the graph into ThingType sprite arrays unless a runtime trace proves recursive group expansion.

## Call-path evidence

### 1. ThingType frame consumer: `0x28DC40`

At `0x28DD44`, the consumer computes the selected frame-record address from the ThingType frame vector. At `0x28DD48`, it loads the record's first U32 into `R8D` (the KIDX). It passes the KIDX to `0x29D2F0` at `0x28DD61`.

A second frame-selection path loads the KIDX from another selected 12-byte record at `0x28DF9E` and calls the same resolver at `0x28DFB5`.

The ThingType's A/B placement words are part of the same 12-byte record and are consumed by the caller after the resolver returns. The KIDX itself is therefore resolved independently of the caller's later placement/compositing work.

### 2. Shared resolver/cache: `0x29D2F0`

The resolver receives the KIDX in `R8D`, checks a KIDX-keyed cache, and returns an existing cached resource when found. Its cache-miss branch reaches `0x29D640` and calls `0x29C9F0` at `0x29D676`.

This separates two concepts:
- KIDX identity and cache lookup;
- materialization of the resource on a cache miss.

No conclusion about recursive KDAT group expansion follows from the cache data structure alone.

### 3. KDAT fallback loader: `0x29C9F0`

The fallback calls the U16 reader `0x470070` twice at `0x29CA3E` and `0x29CA4E`, preserving both values in a local pair. It then calls `0x240240` at `0x29CA84` with the pair and a newly allocated frame-buffer object.

Later in the same fallback, it resolves the KIDX against the active KDAT/object stream state, performs stream positioning/read operations, and calls helper `0x8093B0` at `0x29CBF1`. The helper's exact codec/byte-layout semantics are not assigned by this report.

### 4. Frame-buffer initializer: `0x240240`

The initializer reads the packed pair at `[RSI]`, extracts both 16-bit components, multiplies them, and initializes storage through `0xEA0800`. This supports interpreting the two U16 values passed by the fallback as frame-buffer dimensions.

## What is established

1. Every selected ThingType frame-reference KIDX observed in the consumer is sent to the same resolver RVA `0x29D2F0`; the caller has no explicit low/high namespace split at these callsites.
2. The resolver uses a KIDX-keyed cache and has a KDAT fallback loader on cache miss.
3. The fallback reads two U16 values and passes them to a helper that computes their product and initializes a frame buffer.
4. The native path is consistent with KIDX resolving to a materialized image/frame-buffer resource, rather than the ThingType consumer directly walking a nested list of groups.

## What remains unproven

- Whether the KDAT fallback uses exactly the same lookup path for every low and high KIDX value, including special/sentinel values.
- Whether the fallback's lower-level helper `0x8093B0` decompresses, decodes, copies, or transforms the stored bytes; its full input/output contract still needs tracing.
- Whether a low-KIDX resource can itself contain another independently referenced object that the renderer later resolves. The structural group scan alone cannot establish this.
- Exact pixel format, alpha/channel order, row stride, clipping, and final 32x32/large-frame composition behavior.
- Runtime behavior for the unresolved KIDX 2 and other IDs outside the captured Item subset.

## Consequences for reconstruction

- Keep the existing low-KIDX tuples and A/B offsets intact in analysis artifacts.
- Treat the 1,697-node low-KIDX closure and its transitive high-KIDX rows as **candidate reachability**, not a production sprite expansion recipe.
- Prioritize a Frida trace around `0x29D2F0` and `0x29C9F0`: record KIDX, cache hit/miss, the two U16 dimensions, selected KDAT stream/object offset, fallback return pointer, and the first bytes/pixel buffer metadata.
- Compare one low-KIDX resource and one high-KIDX resource under the same capture. If both use the same fallback and produce dimensioned pixel buffers, that will establish the resolver's namespace behavior much more directly than scanning arbitrary object-segment bytes.
- Preserve A/B until the later composition stage; the consumer retains placement metadata after resolving the image resource.

## Reproduction / source artifacts

The disassembly is reproducible with the repository's `pxg_scan_native_pe_loader_xrefs.py` workflow. The relevant workflow artifact contains the complete caller, resolver, fallback, and frame-buffer initializer instruction listings. No production DAT or SPR bytes were changed by this analysis.
