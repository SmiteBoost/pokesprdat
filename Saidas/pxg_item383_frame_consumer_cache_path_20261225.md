# Item 383: native frame consumer caller and KIDX cache path (2026-12-25)

## Inputs and reproducibility

Source artifact: GitHub Actions artifact `pxg-native-pe-loader-xrefs`, artifact ID `17826424858`, workflow run `51730234624`, head commit `a7d6ea2b82b133a26901aabadc907b0b9049c985`.

The workflow completed successfully. The artifact contains the PE64 and PE32 reports. The PE64 report has 9 direct CALL sites to frame consumer RVA `0x28DC40`; the PE32 caller file is empty (4 bytes, JSON empty list). The scanner's direct-caller routine explicitly returns an empty list for non-64-bit images, so this is not evidence that the 32-bit executable has no callers.

## Direct callers of 0x28DC40

| Call site | Containing function | Count |
|---|---:|---:|
| `0x0CC3EC` | `0x0CBCE0` | 1 |
| `0x25CC21`, `0x25CF28` | `0x25C9A0` | 2 |
| `0x25ED86`, `0x25EF1C`, `0x25F376`, `0x25F41B`, `0x25F4B0`, `0x25F545` | `0x25E900` | 6 |

The three containing functions are distinct caller contexts. The 8 calls in `0x25C9A0` and `0x25E900` form repeated frame/image requests with varying arguments; this is consistent with rendering/composition work, but without symbols or a runtime trace their exact C++ class and UI meaning remain unidentified.

## Consumer-to-resolver call contract

The consumer function report for `0x28DC40` shows two direct calls to resolver/cache function `0x29D2F0`, at `0x28DD61` and `0x28DFB5`.

At the first call site, the setup is:

- `RCX = &local_output` (temporary output object at `[rsp+0x60]`).
- `RDX = qword ptr [RIP + 0xEEAC2C]` (global cache/manager pointer passed to the resolver).
- `R8D = dword ptr [r15]` (the first U32 of the selected frame-reference record; KIDX in the observed frame tuple layout).
- `[rsp+0x20] = dword ptr [r14+0x20]` (ThingType ID field).
- `[rsp+0x28] = ECX` (category/index value prepared by the consumer).
- `R9 = qword ptr [r14+0xA0]` (additional per-ThingType pointer; semantic identity not yet established).

At the second call site, the setup is:

- `RCX = &local_output` (temporary output object at `[rsp+0x80]`).
- `RDX = qword ptr [RIP + 0xEEA9D2]` (another global pointer operand; likely same manager role, but equivalence must be checked from relocated addresses/runtime state).
- `R8D = dword ptr [r13]` (KIDX from a frame record selected through the frame vector at `[r14+0xB0]`).
- `[rsp+0x20] = dword ptr [r14+0x20]` (ThingType ID).
- `[rsp+0x28] = zero-extended byte ptr [r14+0x1C]` (the object's category byte).
- `R9 = qword ptr [r14+0xA0]` (same additional pointer field).

These call sites establish that the native consumer passes the frame record's KIDX, ThingType ID, category, and an additional object pointer into `0x29D2F0`. This is static call-setup evidence; it is not a runtime observation for Item 383. The first call's category value is sourced from a prepared register, so its exact value path should be traced before assuming it is identical to the second call's direct category-byte load.

## KIDX cache lookup behavior at 0x29D2F0

The resolver function is 1,458 bytes (`0x29D2F0–0x29D8B2`). Its disassembly shows:

1. It receives an output pointer in `RCX`, a cache-manager-like object in `RDX`, and a 32-bit lookup key in `R8D`.
2. It reads two additional stack arguments at `[rsp+0x2E0]` and `[rsp+0x2E8]`, and uses the latter as an index to a fixed-stride (56-byte) manager entry.
3. It selects a bucket using unsigned division of the 32-bit key by the entry's bucket count, then follows a linked collision chain and compares each node's U32 key at node offset `+8`.
4. On a hit, it retrieves the cached object and selects an element from its stored vector using the key-derived index path.
5. On a miss/invalid entry, it calls `0x29C9F0` with the manager entry, key, and additional arguments. The fallback/build path is therefore distinct from the direct cache-hit path.
6. The output object is set to null on an early disabled/invalid path; otherwise it is populated from the cached or built object.

The hash-table interpretation is strongly supported by the bucket modulo, bucket-head array, linked-node traversal, and key comparison. The exact semantic meaning of the two extra stack arguments and whether the key is always a KIDX (rather than another 32-bit selector in every caller) still needs a focused argument-flow audit.

## Consequence for the Item 383 investigation

The live Item 383 snapshot already proved its 18 ordered frame records:
- even indexes: KIDX 171 through 179, A=0, B=0;
- odd indexes: KIDX 200950, A=0, B=1.

The new static path identifies a plausible complete route:
`Item ThingType frame record -> 0x28DC40 -> 0x29D2F0 cache lookup -> 0x29C9F0 fallback/build on miss`.

This is a major narrowing of the next runtime experiment, but it does **not** prove any of the ten Item 383 KIDX values were resolved. The previous live capture had no resolver event for those values.

## Next steps

1. Trace the argument source for `[rsp+0x2E0]` and `[rsp+0x2E8]` at both consumer call sites and label the manager's category/type indexing only when proven.
2. Disassemble and audit `0x29C9F0` around its inputs, especially how it consumes the KIDX and the additional ThingType pointer.
3. Identify the normal game action that routes an Item-category ThingType through one of the three caller functions (`0x0CBCE0`, `0x25C9A0`, `0x25E900`). Do not assume these are all UI item paths.
4. Add/retain runtime correlation for `0x28DC40` and `0x29D2F0`; acceptance remains observation of the ten exact Item 383 KIDX values in category 0 / ThingType 383 context.
5. Do not manually invoke either native function until the complete argument and object-lifetime contract is known.

No production DAT/SPR output or crosswalk was modified by this analysis.
