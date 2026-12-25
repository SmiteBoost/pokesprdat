# KIDX cache investigation: frame-composition constructor is not the cache writer

Date: 2026-12-25

## Inputs

Latest successful native PE workflow artifact inspected:

- Workflow run: `51849813885`
- Artifact: `17873838862`
- Artifact ZIP: `pxg-native-pe-loader-xrefs-current.zip`
- PE64 reports under `pxg_native_pe_loader_xrefs_20261223/pxgme/`
- PE32 reports under `pxg_native_pe_loader_xrefs_20261223/pxgme32/`

The artifact contains the expanded parent-function reports, including:

- `thingtype_frame_consumer_parent_25fd80.json`
- `thingtype_frame_consumer_parent_25fb50.json`
- `thingtype_frame_consumer_parent_261070.json`
- corresponding `thingtype_frame_consumer_parent_callers_*.json`

## Findings

### Function 0x261070

The report identifies a 905-byte PE64 function at RVA `0x261070–0x2613F9`.

Its opening instructions:

- save RCX in RBX;
- call a helper;
- write a pointer-like value into `[rbx]`;
- initialize many fields of the RBX-owned object.

The initialization includes:

- `+0x858..+0x8A8` vector/range-like fields;
- `+0x8C0..+0x8E8` tree/container-like fields;
- `+0x9D0..+0xA58` scalar and pointer fields;
- `+0xA60..+0xAE6` additional state.

It later invokes cleanup/helper functions on these fields. This is consistent with construction/initialization of a substantial frame-composition or rendering-related object. It is not enough to assign a C++ class name.

### Relationship to the frame-consumer chain

The parent function `0x25FD80` continues to call `0x25FB50` and `0x25E900`, with the known downstream path:

`0x25FD80 -> 0x25FB50 / 0x25E900 -> 0x25C9A0 -> 0x28DC40 -> 0x29D2F0`

The expanded report for `0x261070` does not show a direct caller in the PE64 direct-call scan. The PE32 report is not conclusive because this scanner's direct-caller pass does not enumerate PE32 callers.

Most importantly, the initialization writes in `0x261070` concern the object passed in RBX and its offsets around `+0x858..+0xAE6`. They do not establish writes to the category-indexed KIDX hash-cache slots previously observed at manager-relative offsets `+0x60/+0x68`, with category stride `0x38`.

### Cache writer remains unidentified

The current artifact still does not expose a proven constructor, bucket allocator, or insertion routine for the manager used by `0x29D2F0`.

No direct-call xref to `0x29D2F0` is present in the exported direct-call reports. An indirect/virtual invocation remains possible, but is not proven by that absence.

The generic `g_things` ordered-tree helper reports must remain separate: no evidence connects that tree to the category-indexed hash table in the KIDX resolver.

## Consequence for KIDX 2

This pass adds no new runtime resolution for KIDX 2 and no new mapping from Item ThingType 100 to an SPR record.

The prior conclusion remains unchanged:

- KIDX 2 is reference index 1 in the native Item ThingType 100 frame vector.
- Its encoded low-KIDX offset value is 4.
- A generic fallback interpretation of that offset as an absolute KDAT seek would fail the decoded payload-size guard, but this is conditional on the fallback reader/stream context.
- A cache hit could bypass that fallback, but there is no proof yet that the relevant category cache contains KIDX 2.

## Next useful step

The current workflow artifact exports function-level reports but not the complete PE image or a complete cross-reference inventory of writes to the cache manager's bucket structure.

To make further static progress without another game capture, the scanner needs a targeted PE pass that retains the image bytes and emits:

1. address-taken references to the resolver address `image_base + 0x29D2F0`, including data-section/vtable slots;
2. code references to the manager global passed in RDX by the frame consumer;
3. candidate stores to manager-relative bucket pointer/count fields and linked-node offsets;
4. allocation and initialization routines that can be traced back to that same manager object.

Until those links are found, do not label `0x261070` as the cache constructor and do not infer a KIDX 2 result.

No production DAT/SPR output or crosswalk was modified.
