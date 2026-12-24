# Native ThingType frame-buffer zero initialization audit (2026-12-24)

## Result

The native 64-bit PXG frame-buffer initializer explicitly creates a zero-filled 32-bit-per-pixel buffer before the frame compositor writes into it. This closes the previous uncertainty about the destination canvas starting transparent.

This is a code-level result from the 64-bit `pxgme.exe` disassembly. The corresponding 32-bit scan artifact contains no decoded function, so do not generalize this result to the 32-bit executable without a separate capture.

## Evidence and call chain

Source artifact:
- Workflow: `PXG native PE loader xrefs`
- Run: `51632283443` (success)
- Artifact: `17787048973`
- Commit: `d04c899053b478fd690a7421de4c166a0806dbfa`
- Extracted file: `pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_frame_buffer_initializer.json`
- Extracted helper: `pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_frame_buffer_storage_helper_ea0800.json`

### Initializer: RVA 0x240240..0x2402E1

The function receives the destination image object in RCX and a pair of U32 dimensions through RDX.

Relevant instructions:
- `0x240240`: function entry.
- `0x24024E`: calls the object/base initializer at VA `0x1404B7370`.
- `0x24025C`: writes zero to the qword at object `+0x28`.
- `0x240264`: zeroes 16 bytes at object `+0x18`; together with the preceding qword write this clears the 24-byte vector header (begin/end/capacity).
- `0x24026C`: loads the two adjacent U32 dimensions.
- `0x24027B`: writes zero to the U16 field at object `+0x38`.
- `0x240293`: calls helper VA `0x140EA0800` (RVA `0xEA0800`), passing:
  - RCX = destination vector at object `+0x18`;
  - RDX = 0 (empty old end);
  - R8D = product of the two U32 dimensions;
  - R9 = address of a local U32 whose value was set to zero at `0x240287`.

The dimension product is calculated by `imul r8d, eax` at `0x240277`. This is the number of 32-bit pixel elements requested by the initializer.

### Storage helper: RVA 0xEA0800..0xEA0B6F

The helper is a vector fill/resize routine for 4-byte elements:
- It reads the current vector begin/end/capacity from offsets 0, 8 and 16.
- It reads the fill element as a U32 from `[R9]` at `0xEA0840`.
- The caller has set that U32 to zero.
- Because the initializer cleared the vector header and passes RDX=0, the helper takes the empty-vector allocation path.
- It allocates storage for the requested count and writes the fill U32 through the new allocation. The fill loop is visible at `0xEA095B..0xEA098C` (with the small-count tail cases at `0xEA0B2E`).
- The function stores the new begin/end/capacity pointers back into the vector at `0xEA09E5..0xEA09ED`.

The helper also contains capacity-reuse and reallocation paths for non-empty vectors, but those are not taken by this initializer call because its vector header is zeroed first.

## Consequence for SPR reconstruction

The previously documented native frame consumer creates a canvas of `ThingType.width * 32` by `ThingType.height * 32` pixels and composites each resolved parent image at its signed A/B offset using blend mode 4.

This audit now establishes that the destination's initial pixel values are all zero across the requested pixel count. For the RGBA image path, this is a fully transparent initial canvas, not an uninitialized buffer or an opaque black background.

Combined with the already decoded straight-alpha source-over mode-4 path, the native composition model is now:
1. allocate the frame canvas;
2. initialize every 32-bit pixel to zero;
3. resolve each KIDX to its full parent SPR image;
4. source-over composite the image at the record's A/B destination offset;
5. retain discrete animation phases and split completed canvases into target SPR tiles only after the full composition is complete.

For pixels with nonzero source alpha and a transparent destination, source-over yields the source color and alpha (subject to the native float32/8-bit conversion behavior already noted in the compositor audit). Do not silently replace the native blend routine in the final converter until partial-alpha rounding and fully transparent RGB behavior are checked.

## Limits still open

This result does not resolve:
- the KIDX raw-table to `-cached-spr` producer/normalization algorithm;
- low-KIDX object expansion and the direct KDAT object-to-ThingType mapping;
- complete group/pattern/layer iteration and target SPR tile ordering;
- exact RGBA channel order and rounding for all partial-alpha values;
- complete DAT attributes and animation conversion;
- 32-bit executable parity;
- final Redemption runtime and visual validation.

## Reproduction

1. Download Actions artifact `17787048973` from workflow run `51632283443`.
2. Inspect `pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_frame_buffer_initializer.json`.
3. Inspect `pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_frame_buffer_storage_helper_ea0800.json`.
4. Confirm the initializer callsite `0x240293`, zero fill-value setup `0x240287`, helper fill-value read `0xEA0840`, fill loop `0xEA095B..0xEA098C`, and vector-header store `0xEA09E5..0xEA09ED`.

