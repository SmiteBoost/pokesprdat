# Native sprite decompression: zlib 1.3.1 identified

Date: 2026-12-25

## Result

**The PE64 native sprite decode path uses zlib 1.3.1 `inflate` to decompress sprite payloads into a caller-supplied output buffer.**

Evidence: native PE workflow 51745546840, artifact 17833129622, PE64 disassembly under `pxg_native_pe_loader_xrefs_20261223/pxgme/`.

## zlib entry points

| RVA | Size | Role | Evidence |
|---:|---:|---|---|
| `0x802830` | 286 bytes | `inflateInit_`-compatible stream initializer | Checks version string begins with `1`, requires stream size `0x58`, initializes state and allocates zlib inflate state (`0x1BF0` bytes). |
| `0x8029F0` | 9,516 bytes | `inflate` core | Stateful DEFLATE decoder; called with flush value `0` (`Z_NO_FLUSH`); handles the standard return values `0`, `1`, `2`, `-5`. |
| `0x804F20` | 149 bytes | `inflateEnd`-compatible cleanup | Validates stream/state, invokes the configured free function and clears the stream state pointer. |

The version pointer at RVA `0x10E4000` is the ASCII string `1.3.1`. Nearby strings include zlib status text such as `need dictionary` and `stream end`.

The PE64 executable has four direct call sites to `0x802830`, twelve to `0x8029F0`, and twenty to `0x804F20` in the complete xref scan. These totals include callers beyond the sprite loader.

## Adapter contract used by the native sprite path

`0x8093B0` is a 24-byte wrapper around `0x809240`. It stores its fourth argument (`R9D`) in a stack-local 32-bit integer and passes a pointer to that local into `0x809240`.

`0x809240` builds a stack-local zlib stream of size `0x58`, assigns the source pointer to `next_in`, source length to `avail_in`, destination pointer to `next_out`, and destination capacity to `avail_out`. It initializes the stream, repeatedly calls `inflate(..., Z_NO_FLUSH)`, then calls `inflateEnd` on the cleanup path.

Effective adapter shape:

    int decode_zlib(
        uint8_t *destination,
        uint32_t *destination_capacity_or_output_length,
        const uint8_t *source,
        uint32_t source_length
    );

The second parameter is initialized as an output capacity and is updated with the number of produced bytes. The exact error/partial-output semantics should still be validated before reusing this as a standalone API.

## Connection to the Item KIDX fallback

The KIDX cache-miss fallback at `0x29C9F0` calls `0x8093B0` at `0x29CBF1`.

Immediately before the call:
- `RCX` is the destination buffer.
- `RDX` points to the output-length variable, initialized to `width × height × 4` bytes.
- `R8` is the compressed payload pointer.
- `R9D` is the compressed input byte count.

The multiplication is explicit: `imul` of the decoded dimensions followed by `shl ..., 2`. Therefore the expected decompressed buffer is exactly four bytes per pixel. This is strong evidence for a 32-bit-per-pixel native pixel buffer, but it does not establish byte channel order (RGBA/BGRA/ARGB), premultiplication, or how the A/B selectors are applied.

## Other wrapper callers

`0x8093B0` has five PE64 caller sites in the scanned binary:
- `0x29C9F0` — KIDX fallback decoder.
- `0x2E3210` — separate resource/image decode path.
- `0x30C810` — another dimension-driven buffer decode path.
- `0x42A310` — container/resource decode path.
- `0x477040` — a small object/resource decode helper.

The additional callers are useful cross-checks for the adapter contract, but their resource types are not inferred from their addresses alone.

## What this resolves and what remains

Resolved:
- The codec is zlib/DEFLATE, not an unidentified custom compression format.
- The library version string is `1.3.1`.
- The native KIDX fallback expands compressed payloads into a buffer sized at four bytes per pixel.
- The zlib initializer, inflater and cleanup routines have been isolated and independently disassembled.

Still open:
1. Determine the exact byte channel order and alpha convention of the decompressed four-byte pixels.
2. Find the native blitter/compositor that consumes the pixel buffer, including A/B selection and destination offsets.
3. Capture one known KIDX payload and compare the native decompressed bytes with a locally reproduced zlib decode.
4. Resolve the remaining ThingType Item 383 to `NewServerId` mapping separately.
5. Map native outer SPR parent IDs to final Redemption SPR IDs; these IDs are not interchangeable.

No production DAT, SPR or production crosswalk was modified.
