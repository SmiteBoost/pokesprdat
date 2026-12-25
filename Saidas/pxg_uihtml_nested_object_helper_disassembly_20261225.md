# UIHtml nested-object helper disassembly findings

Date: 2026-12-25
Artifact: `pxg-native-pe-loader-xrefs`, workflow run `51860979413`, artifact ID `17878850399`.

## Evidence: helper 0x33A270

The emitted report covers RVA `0x33A270–0x33A684` (0x414 bytes). The function:
- preserves the incoming EDX value;
- requests an allocation of `0x6A` bytes through the allocator wrapper at `0xEEF700`;
- passes the returned pointer to `0x33A110`;
- stores the resulting pointer through the caller-provided output slot;
- invokes virtual slot `+0x28` with the original EDX value;
- compares the object's vtable slot `+0x30` with the code address computed from its RIP-relative LEA (RVA `0xB57790`);
- checks a DWORD at object offset `+0x61` and branches according to that state.

The function contains a longer initialization path when the tested state is zero. This is consistent with object construction/configuration, but the exact C++ class and field semantics are not yet established.

At the UIHtml callsite, EDX for `0x33A270` is loaded from `[rsp+0x80]`, which the caller explicitly zeroes. The next call receives EDX from `word [rsp+0x58]`, explicitly set to 1.

## Evidence: helper 0x33F150

The requested RVA `0x33F150` is only a five-byte thunk:
`jmp 0x14033f060` (target RVA `0x33F060`).

Therefore the substantive second helper is `0x33F060`; `0x33F150` itself does not reveal the object operation.

## Distinguish two vtable checks

There are two different checks on the same local object in the UIHtml path:
- Inside `0x33A270`, vtable slot `+0x30` is compared with the address `0xB57790`.
- Back in UIHtml, vtable slot `+0xB8` (slot index 23) is compared with `0xB576C0`, then slot `+0xC0` is invoked.

Do not conflate the two target addresses or infer the class from the UIHtml caller's RTTI. A strong static candidate now exists in the CRT initializer artifact: the contiguous `.rdata` pointer run beginning at RVA `0x1217520` has slot 6 at `0x1217550` pointing to `0xB57790`, and slot 23 at `0x12175D8` pointing to `0xB576C0`. These are the exact two function pointers checked by the allocated object (`+0x30` and `+0xB8`). This dual-slot match strongly supports that `0x1217520` is the object's vtable address point, but RTTI/type-name confirmation is still pending.

## Direct caller evidence

The exported direct-caller reports show the UIHtml method `0x0CBCE0` as the caller of both `0x33A270` and `0x33F150` in the scanned PE64 executable. The corresponding PE32 targets are not present in that executable's runtime-function table; no PE32 equivalence is claimed.

## Scanner expansion

The scanner was extended to emit reports for:
- `0x33A110` (constructor target called by `0x33A270`);
- `0x33F060` (actual thunk destination);
- direct callers of both;
- RTTI-backed vtables containing `0xB576C0`, via `uihtml_nested_object_slot6_vtables.json`.

Commits:
- Scanner: `e9f5ba83c80495a03414c06a0b992bd669850bc7`
- Workflow upload glob: `743554e2d8abba41682983382949e9d6b70503b6`

Workflow runs `51867273856` and `51867281018` were queued when this report was prepared. Their new artifacts have not yet been inspected.

## Limits and next steps

1. Inspect `0x33A110` and `0x33F060` bodies and callers.
2. Check whether a single RTTI vtable has both expected entries: `+0x30 == 0xB57790` and `+0xB8 == 0xB576C0`.
3. Trace writes to object offsets `+0x2C`, `+0x65`, `+0x66`, and `+0x67` before assigning selector/category meaning.
4. Keep KIDX 2 runtime/cache behavior unresolved until direct evidence is found.

No runtime KIDX 2 result, ThingType 100 render, or ThingType-to-SPR mapping is established. No production DAT/SPR data was modified.
