# Disassembly note: generic block/hash-style helper at RVA 0x87E000

Date: 2026-12-22

## Scope

The section `STREAM_TRANSFORM_87E000` in `Saidas/pxg_kdat_disasm_v2/disassembly.txt` covers a broad helper range. It is not the sprite transform hook at RVA `0x4BA2D0`, and its behavior must not be used as evidence for the PXG sprite Salsa20/8 path.

## Concrete structure observed

At RVA `0x87E080` a state object of size `0x90` is allocated. Its constructor/destructor path clears four 32-byte regions at offsets `+0x08`, `+0x28`, `+0x48` and `+0x68`, and initializes the 32-bit field at `+0x88` to `-1`.

Copy/clone code around `0x87E210` copies those 32-byte regions and the `+0x88` field.

Finalization/update code at RVA `0x87E660`:

1. Checks the `+0x88` state field and queries a block-size/count value through a function pointer stored at object offset `+0x00`.
2. Writes byte `0x80` at `object + 0x68 + current_offset`.
3. Fills the remaining block area with zero bytes using a memory-fill helper.
4. XORs 16-byte chunks (and then smaller tails) from state regions such as `+0x68` and `+0x28` into a temporary/output buffer.
5. Calls the function pointer at object offset `+0x00` again with the completed block buffer.

These are recognizable mechanics of a block-based digest/finalization context: 0x80 padding, zero fill, fixed-size internal regions and a block-processing callback. The exact hash algorithm and the semantic role of every 32-byte region have not been identified from this disassembly alone.

## Relevance to sprite transform

This code is not evidence that the sprite transform uses the same object. The confirmed sprite transform path is separately identified at RVA `0x4BA2D0`, with IV initialization at RVA `0x4BA2B0`. For that path, 200 saved state captures show an 8-round Salsa20-compatible state and a partially verified prefix treatment; see `Saidas/pxg_salsa8_state_capture_audit_20261222.md` and `Saidas/pxg_salsa8_first64_200_call_audit_20261222.md`.

Do not label the generic helper as Salsa20, and do not claim its exact digest algorithm without runtime or further code-path evidence.
