# PXG KIDX table to SPR reader mapping (2026-12-25)

## Evidence source

Static source: successful native PE workflow artifact `pxg-native-pe-loader-xrefs`, artifact ID `17826424858`, run `51730234624`. Relevant functions:

- `0x29D2F0`: KIDX cache lookup.
- `0x29C9F0`: cache-miss fallback/build.
- `0x46FEE0`: reader seek helper.
- `0x470070`: U16 reader.
- `0x470130`: U32 reader.
- `0x46FCA0`: counted byte-read helper.

## KIDX table indexing

In the fallback `0x29C9F0`, when its optional reader slot is null, the code follows this sequence:

1. Load the first vector begin pointer from cache-node offset `+0x10` and end pointer from `+0x18`.
2. Compute `index = KIDX - 1`; KIDX zero takes an early null-result path.
3. Select an 8-byte row at `table_begin + index * 8`.
4. Read the row's first U32 as a reader-vector index and its second U32 at row offset `+4` as a byte offset.
5. Load the second vector begin/end pointers from cache-node offsets `+0x28` and `+0x30`.
6. Select a reader pointer from `reader_vector_begin + reader_index * 8`.
7. Call `0x46FEE0(reader_pointer, byte_offset)`.

The seek helper `0x46FEE0` validates/updates the buffered reader cursor at `+0x48` when the reader is buffered, or delegates to the underlying stream seek helper when it is not. The callsite in the fallback is `0x29CF8E`, with return address `0x29CF93`.

This is direct static evidence for the following table shape:

| Structure | Offset | Meaning established by data flow |
|---|---:|---|
| cache node | `+0x10` | KIDX table begin |
| cache node | `+0x18` | KIDX table end |
| cache node | `+0x28` | reader-pointer vector begin |
| cache node | `+0x30` | reader-pointer vector end |
| KIDX table row | `+0x00` | reader-vector index (U32) |
| KIDX table row | `+0x04` | byte offset within selected reader (U32) |
| reader vector | `reader_index * 8` | reader object pointer |
| seek call | argument 1 | selected reader |
| seek call | argument 2 | byte offset |

The 8-byte row interpretation follows from the native `KIDX-1` index scaled by 8 and the separate U32 reads at row offsets 0 and 4. The second vector uses 8-byte pointer slots in this PE64 executable.

## What this proves and what remains open

**Proven statically:** the native fallback maps a nonzero KIDX to an 8-byte table row, obtains a reader index and byte offset, selects a reader pointer, and seeks that reader to the row's offset.

**Not yet proven:** the actual row values for Item 383's KIDX values 171–179 and 200950; whether all values point to the same physical SPR file; whether the offsets are absolute file offsets or offsets relative to a reader-specific stream; and the exact image codec.

The following fallback read path then consumes two U16 values (XOR `0xFACE`), a U32 (XOR `0xBABACA11`), and a payload whose byte count is the decoded U32. The output size is computed as the two U16 values multiplied together and by 4, then passed with the payload to `0x8093B0`. The decoded U32 is a payload length in this path, not the seek offset.

## Runtime capture added

Commit `358f3eaaf36efe8231cbac9b1b361ef5c65c4aec` added bounded read-only hooks to `pxg_capture_thingtypes_getter.py`:

- Hook `0x29C9F0` on entry, recording KIDX, ThingType ID/category stack arguments, cache-node pointer, and the computed KIDX table row/reader slot when readable.
- Hook `0x46FEE0`, filtered to return address `0x29CF93`, recording the actual reader pointer and seek offset.
- Compare actual reader/offset with the computed row and emit `kidx_fallback_seek` events.
- Verify exact byte signatures for both hook targets before installing them.
- The event records do not alter native state or call any native function.

A follow-up event-classification fix was committed as `5ac8de47408f39d7c2aa3b2c3c63be192b8fe801`.

## Next runtime experiment

Use a fresh capture file and let the client naturally request the Item 383 frame resources. The capture should show `kidx_fallback_seek` rows for KIDX 171–179 and/or 200950 with category 0 / ThingType 383. Verify:

- `kidx_table_index = KIDX - 1`
- `reader_pointer_matches_table = true`
- `seek_offset_matches_table = true`
- all row values are preserved for later reconstruction.

Cache hits may bypass `0x29C9F0`, so absence of a fallback-seek event alone is not proof that the KIDX is invalid. The existing resolver-context events remain the evidence for cache-hit image resolution. Do not manually invoke the native functions.

No production DAT/SPR outputs or crosswalks were changed.