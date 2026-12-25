# KIDX 2 static resolver/cache path audit — 2026-12-25

## Source artifact

Static PE64 disassembly from GitHub Actions workflow run [51722120335](https://github.com/SmiteBoost/pokesprdat/actions/runs/51722120335), artifact `17823514371` (`pxg-native-pe-loader-xrefs.zip`).

Files inspected:

- `pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_kidx_cache_lookup_29d2f0.json`
- `pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_kidx_fallback_callees.json`
- `pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_kidx_consumer_callees.json`

This is static disassembly evidence. No client runtime or game UI was needed.

## 1. Resolver entry and zero-key guard

Resolver function: RVA `0x29D2F0`, end `0x29D8A2`.

At the beginning:

- `0x29D31C: test r8d, r8d`
- `0x29D31F: je 0x29D337`
- `0x29D337` clears the output slot and returns.

The key arrives in `R8D`. This is an explicit KIDX-zero early return. The audited resolver body contains no explicit `cmp r8d, 2` or equivalent KIDX-2 switch/branch. This does not rule out a cache entry or data-driven behavior for key 2.

## 2. Cache bucket and collision lookup

The resolver's nonzero-key path reads the cache table state and calculates a bucket:

- `0x29D390: mov eax, r8d`
- `0x29D393: mov rsi, qword ptr [r9 + 8]`
- `0x29D397: div rsi`
- `0x29D39A: mov rax, qword ptr [r9]`
- `0x29D39D: mov r12, qword ptr [rax + rdx*8]`

The remainder in `RDX` selects a bucket from the bucket-pointer array. The code then compares the requested key against the key stored at `[node + 8]`:

- `0x29D3AD: mov rax, qword ptr [r12]`
- `0x29D3B1: mov r9d, dword ptr [rax + 8]`
- `0x29D3B5: cmp r8d, r9d`

When the key does not match, it follows the linked collision chain and compares the next node's key. The lookup therefore is not a direct array indexed by KIDX; it is a bucketed hash lookup with exact-key checks.

For a matching entry, the resolver reads a resource vector from the cache node and calculates its element count:

- `0x29D3E6: mov rsi, qword ptr [r12]`
- `0x29D3F3: mov rdx, qword ptr [rsi + 0x10]`
- `0x29D3F7: mov rax, qword ptr [rsi + 0x18]`
- `0x29D3FB: sub rax, rdx`
- `0x29D3FE: sar rax, 3`

The caller-provided selector/index is checked against that count and used to select an entry. The resolver then builds/copies the selected resource into the output. Therefore, a cache hit can satisfy a KIDX request without consulting the KDAT pointer for that request.

## 3. Cache miss and fallback

The miss/empty-bucket path converges at `0x29D640`. It prepares the reader/row context and calls:

- `0x29D676: call 0x29C9F0`

Fallback function: RVA `0x29C9F0`.

The resolver passes the requested KIDX in `R8D`, along with the row/reader context and output slot. This matters: the fallback does not receive only a naked offset. The row's reader index and stream state determine which stream is used.

## 4. Generic fallback header interpretation

The generic fallback path starts by rejecting KIDX zero:

- `0x29CA29: test r8d, r8d`
- `0x29CA2C: je 0x29CC30`

It then reads two U16 values from the selected stream:

- `0x29CA3E: call 0x470070`
- `0x29CA46: xor ax, 0xFACE`
- `0x29CA4E: call 0x470070`
- `0x29CA53: xor ax, 0xFACE`

Those decoded dimensions are passed to the frame-buffer initializer at `0x240240` (`0x29CA84`).

The fallback then reads a U32 payload size and decodes it:

- `0x29CAFD: call 0x470130`
- `0x29CB08: xor r8d, 0xBABACA11`
- `0x29CB0F: cmp r8d, 0xFFFFFF`
- `0x29CB16: ja 0x29CC50`

The decoded size must not exceed `0xFFFFFF`. The subsequent helper call at `0x29CBF1` is `0x8093B0`; its exact codec contract is not assigned by this audit.

No KIDX-2-specific comparison was identified in this fallback body. The `r14w == 4` branch at `0x29CB79` is based on another incoming argument, not the KIDX in `R8D`; it must not be mislabeled as a KIDX-2 special case.

## 5. What this means for the decoded KIDX 2 pointer

Existing KIDX table analysis says key 2 decodes to offset 4. If the selected fallback reader is the full KDAT stream and actually seeks to absolute offset 4, the bytes there decode as:

| Field | Decoded value |
|---|---:|
| Width | 6,847 |
| Height | 26,086 |
| Payload size | 616,437,736 bytes |

That payload size exceeds the fallback's `0xFFFFFF` guard. Under that specific reader/offset assumption, the generic fallback cannot return a valid image.

But the resolver audit establishes an alternate possibility: a matching KIDX-keyed cache entry can return a resource before fallback. Also, the row/reader context is passed to fallback, so offset 4 alone does not establish which stream or seek semantics are used.

## 6. Conclusions

**Established by static disassembly**

1. KIDX zero is explicitly rejected by both resolver and fallback.
2. The resolver uses a bucketed cache lookup with exact-key collision-chain search.
3. A matching cache entry selects a resource-vector element and can bypass KDAT fallback.
4. A cache miss calls fallback `0x29C9F0` with KIDX and row/reader context.
5. The generic fallback reads two U16 dimensions, then a U32 payload length, and rejects lengths above `0xFFFFFF`.
6. No explicit KIDX-2-specific branch was found in the audited resolver or fallback function bodies.

**Still unknown**

- Whether KIDX 2 has a cache entry in a normal client session.
- Which reader index and stream object are selected for KIDX 2.
- Whether the decoded pointer value 4 is used as an absolute offset in that reader.
- Whether ThingType 100's second frame reference resolves to a cached empty/default resource, a real image, or a fallback failure.
- How the cache is populated and whether its initial population includes low KIDX keys.

## 7. Next static investigation

Prioritize the cache population path and the global KIDX-row/reader mapping:

1. Find all native callers/writers that insert nodes into the resolver cache's bucket table.
2. Identify the startup initialization of the cache object and its bucket count.
3. Trace the KIDX table row construction for key 2, including reader index, offset and metadata fields.
4. Compare rows for keys 1, 2 and 3 without assuming the numeric key equals a physical KDAT record ordinal.

Do not rerun the 89,055-object snapshot, weaken Frida signature checks, change the KIDX 2 pointer, or synthesize a KDAT/SPR record from offset 4.

No production DAT/SPR bytes were modified.
