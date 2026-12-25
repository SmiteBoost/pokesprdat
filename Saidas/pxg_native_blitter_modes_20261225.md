# Native ThingType blitter: six pixel modes in one dispatcher

Date: 2026-12-25

## Scope and call contract

The native blitter is one PE64 function at RVA `0x23E870..0x23F33E` (2,766 bytes), not six independent functions. The six values in its relative jump table are basic-block entries inside that one function. This explains why the per-target direct-caller reports are empty: no ordinary CALL enters those block labels.

At `0x23E8E3`, the function preserves incoming `R9D` in `R15D`. At `0x23EA7D`, it checks `R15D <= 5`; then `0x23EA87..0x23EA98` indexes the six-entry relative jump table based at RVA `0xFDAAA0` and jumps to the selected mode block. The mode selector is therefore the fourth integer argument under the PE64 calling convention.

| Mode | Basic-block RVA |
|---:|---:|
| 0 | `0x23F2C9` |
| 1 | `0x23EAA0` |
| 2 | `0x23F110` |
| 3 | `0x23ED70` |
| 4 | `0x23EF00` |
| 5 | `0x23EB40` |

## Pixel representation established by the instructions

Each pixel is loaded/stored as one 32-bit value. The code extracts the low byte, byte 1, byte 2 and high byte separately. The high byte is the alpha-like channel: modes 0–3 and 5 extract it with `shr ..., 0x18`, and mode 1 explicitly tests byte offset `+3`. The three lower bytes are processed as colour components.

Do not yet call the byte order RGBA or BGRA. The disassembly proves the byte positions and the high-byte alpha role, but not the semantic names/order of the three colour channels.

Shared scalar references used by the floating-point modes:
- RVA `0xFDB260`: common normalisation scalar multiplied by 8-bit channel values.
- RVA `0xFDB270`: common unit scalar used as the complementary-alpha base in modes 2 and 3, and by the alpha-composition path.
- RVA `0xFDB19C`: common output-scale scalar applied before conversion back to 8-bit channels.
- RVA `0xFDB264`: common alpha comparison threshold used by the non-opaque paths and by the accepted-pixel counter.

The values are shared across modes. The scan artifact carries the instruction references but not the raw `.rdata` bytes, so the report records their roles by data flow rather than inventing exact floating-point literals.

## Mode behavior recovered from the blocks

### Mode 0 — direct 32-bit replacement

Mode 0 loads a source pixel, extracts its high-byte alpha, compares it against the shared threshold and increments the accepted-pixel counter if the comparison succeeds. It then stores the original 32-bit pixel into the destination unconditionally. Transparent and partially transparent source pixels are not filtered by the store path.

Evidence: `0x23F2F9` loads the source dword; `0x23F300..0x23F317` test the high byte and update the counter; `0x23F32F` writes the unchanged dword to the destination.

### Mode 1 — opaque-only replacement

Mode 1 loads the source dword and tests `byte ptr [source + 3] == 0xFF`. Only pixels that pass this exact full-alpha test are copied to the destination; other source pixels leave the destination unchanged. Its accepted-pixel counter uses the same alpha-threshold test as the other paths.

Evidence: `0x23EAF0` compares the fourth byte with `0xFF`; the store at `0x23EB07` is reachable only through the equality branch.

### Modes 2 and 3 — source-alpha colour blend, with different output-alpha equations

Both modes unpack the source and existing destination pixels into three 8-bit colour components plus the high-byte alpha, normalise the components, and perform floating-point weighted sums. The three output colour components use the source alpha and its complement as weights:

`Cout = Csrc * Asrc + Cdst * (1 - Asrc)`

Then the result is rescaled and truncated back to 8-bit channels. They differ in how the destination alpha byte is rebuilt:

- Mode 2: `Aout = Asrc * Asrc + Adst * (1 - Asrc)`.
- Mode 3: `Aout = Asrc + Adst * (1 - Asrc)`.

These expressions describe the observed data flow after normalising the 8-bit alpha values; they do not establish a public blend-mode name. Mode 3's alpha equation is the conventional source-over alpha equation. Mode 2 deliberately uses the square of the source alpha in the first term.

Mode 2 code: source/destination unpack at `0x23F167..0x23F18E`, source-alpha complement at `0x23F1C9..0x23F1E6`, destination component blending and packing at `0x23F1F8..0x23F295`, alpha equation at `0x23F205..0x23F223`.

Mode 3 code: corresponding unpack at `0x23EDC7..0x23EDEE`, complement at `0x23EE19..0x23EE41`, destination component blending at `0x23EE4F..0x23EEE8`, alpha equation at `0x23EE7E..0x23EE97`.

### Mode 4 — alpha-union composition with normalisation by output alpha

Mode 4 combines source and destination alpha using the sequence `Adst + Asrc - Adst * Asrc`. It then uses the reciprocal of that combined alpha to normalise the colour result before scaling and packing the output channels. This differs from modes 2 and 3, which do not divide the output colour by the combined alpha.

Evidence: the destination alpha is unpacked around `0x23F0BC..0x23F0E5`; the code forms `Adst + Asrc - Adst*Asrc`, checks the result and computes the reciprocal at `0x23EFA2..0x23EFA7`; colour channels are converted and packed at `0x23EFC4..0x23F019`.

This is consistent with producing a straight-alpha result from alpha-weighted contributions, but the exact caller-side colour/opacity parameters still need to be traced before assigning a named blend mode.

### Mode 5 — colour/alpha transform with clamping and modulation inputs

Mode 5 uses a more complex floating-point path. It reads four scalar values from a shared modulation block, extracts source and destination channels, performs weighted channel operations, clamps results with `minss`/`maxss`, rescales them and writes the transformed 32-bit pixel. This is not a raw replacement or the same simple source-over equation as modes 2 and 3.

The modulation values are loaded from the pointer obtained at `0x23E99D`; its four scalar fields are read around `0x23E9C3..0x23E9EC`. The mode-5 path applies channel clamping at `0x23EC3A..0x23EC90` and packs the transformed pixel at `0x23EC94..0x23ECCD`.

The precise semantic names of the four modulation values and the mode-5 transform are not yet proven. The report deliberately does not label it multiply, screen, tint or additive without tracing the owning state and caller.

## Implications for SPR reconstruction

1. The previous diagnostic builder's unconditional copy-if-alpha-nonzero rule is not a faithful model of every native mode. The native function has six distinct modes, including opaque-only replacement and multiple alpha-composition paths.
2. A correct reconstruction must capture the mode argument (`R9D` / saved `R15D`) at each callsite. Applying one universal blit formula to every KIDX reference can create wrong pixels even when KIDX, dimensions and offsets are correct.
3. The fourth pixel byte has alpha semantics, but the channel order of the lower three bytes remains unconfirmed. Do not label output byte buffers RGBA solely from their four-byte size.
4. The A/B geometry already recovered remains a separate concern: A and B are signed horizontal/vertical destination offsets and the blitter clips to the destination canvas.
5. Item 383's direct KDAT group and native parent mapping are known, but no runtime trace has yet correlated its references with one of these six mode values.

## Evidence and reproduction

- Native PE workflow: `51804076453` (success).
- Artifact: `17855558861` (`pxg-native-pe-loader-xrefs`; PE64 reports in `pxg_native_pe_loader_xrefs_20261223/pxgme/`).
- Disassembly report source file: `native_frame_blitter_mode_0.json`; all six mode reports contain the same containing function and were cross-checked against the relative switch table.
- Scanner commit: `1090a8b6260432ac9cd7ec345eba4a7e32cf8b7e`.
- Artifact allowlist commit: `781d459c36ef86e8aabd75fc507bd5a0bf452378`.

No production `.dat`, `.spr` or production crosswalk was modified.


## Raw scalar and modulation-state probe (pending PE artifact)

To avoid guessing the exact values behind the floating-point formulas, the native PE scanner now reads the four scalar addresses used by the dispatcher (`0xFDB260`, `0xFDB270`, `0xFDB19C`, `0xFDB264`) as raw little-endian float32 values. It also reads the global pointer slot at RVA `0x1176700`, used by the dispatcher at `0x23E99D`, and if the target is file-backed records the first four float fields.

New report: `native_frame_blitter_constants.json`.

- Scanner commit: `ca81436e6d2bdaac74554e30a237d9934afd4141`.
- Artifact allowlist commit: `b80580aea1d6f6acbdeb50b82d49ac16661d5c9f`.
- The runs triggered by these commits must complete before the actual float values or modulation structure are claimed.

This probe is read-only. If the pointer slot or target is in `.bss`/uninitialised data, the static PE cannot reveal the runtime values; then capture the global at runtime rather than inferring zeros.
