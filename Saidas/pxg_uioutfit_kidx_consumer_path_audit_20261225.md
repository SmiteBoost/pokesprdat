# UIOutfit vtable ownership of the 0x25FD80 frame-consumer path

Date: 2026-12-25

## Result

The previously unexplained PE64 path

`0x25FD80 -> 0x25FB50 / 0x25E900 -> 0x25C9A0 -> 0x28DC40 -> 0x29D2F0`

is owned by the RTTI-identified C++ class **`UIOutfit`**, not an unidentified generic item widget.

Evidence comes from the current native PE artifact:
- Workflow run: `51849813885`
- Artifact: `17873838862`
- File: `pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_frame_consumer_vtable_methods.json`
- The vtable at RVA `0x1219A20` has RTTI status `PASS`, type descriptor RVA `0x117C9F0`, mangled name `8UIOutfit`, demangled name `UIOutfit`.
- Vtable slot 4 points to `0x25FD80`, function range `0x25FD80–0x261065`, size 4,837 bytes.
- The corresponding `uiwidget_derived_class_vtables.json` and CRT initializer candidate report independently contain the same vtable RVA and slot-4 target.

## What this narrows down

The nested frame-consumer calls reached from `0x25FD80` are part of a UIOutfit virtual method. The method calls `0x25E900` at `0x26082E` and `0x260FAF`; `0x25E900` in turn calls `0x25C9A0`, which calls the frame consumer `0x28DC40`. The consumer calls the KIDX cache resolver `0x29D2F0`.

This provides a concrete explanation for one resolver call path: outfit rendering/composition. It is not evidence that the same path handles Item ThingType 100 or KIDX 2. In particular, the previous hypothesis that this large composition chain might lead to an ordinary item/container UI action is now too broad; this branch should be treated as an outfit-specific path unless another caller proves otherwise.

The PE64 caller scan still reports no direct caller for `0x25FD80`. That is consistent with virtual dispatch through the `UIOutfit` vtable, but the exact runtime dispatch site and object lifecycle have not been traced in this audit.

## Relevant call setup observed in UIOutfit method

At `0x26082E`:
- `RCX = &local_result` (`[rsp+0x68]))
- `RDX = RBX` (the UIOutfit method's retained object pointer)
- `R9D = R13D`
- Calls `0x25E900`

At `0x260FAF`:
- `RCX = RDI` (the result/output object used by this branch)
- `RDX = RBX`
- `R8D = 0`
- `R9D = 0`
- Calls `0x25E900`

The method also has virtual calls through an object vtable and accesses numerous fields on the retained object. These are raw ABI observations; this report does not assign semantic names to those fields.

## Consequences for KIDX 2 / Item 100

- No new runtime observation of KIDX 2 was produced.
- No evidence here identifies the cache category or selector used by Item ThingType 100.
- The UIOutfit path is not a valid substitute for rendering Item 100 in an Item-category consumer.
- Keep the UIOutfit chain as a confirmed resolver consumer, but search separately for an Item-category call path (or a shared lower-level caller with a proven Item category argument).
- Do not infer that a cache entry for outfit rendering implies an entry for Item ThingType 100.

## Limitations

This is static PE/RTTI evidence. It identifies the vtable owner of `0x25FD80` and its nested call chain, but does not prove a runtime invocation, a particular outfit KIDX, the cache contents, or any ThingType-to-SPR mapping.

No production DAT/SPR output or crosswalk was modified.
