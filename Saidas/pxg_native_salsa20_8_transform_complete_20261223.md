# PXG native Salsa20/8 transform fully reconstructed

Date: 2026-12-23

## Result

The shared native transform at RVA `0x4BA2D0` has been reconstructed byte-for-byte for both the generic K-resource path and the sprite-parser path. The missing prefix behavior was recovered from the function's scratch-buffer branch.

## Native algorithm

For a buffer of length `L`, define `q = floor(L/64)` and `r = L mod 64`.

1. Process the `q` complete 64-byte blocks in order, XORing each with Salsa20/8 block counter `0..q-1`.
2. If `r > 0`, copy the first `r` bytes of the **already transformed buffer** to scratch, XOR scratch with Salsa block `q`, and copy scratch back to offset zero.
3. If `q = 0`, the first complete-block pass does not occur; the scratch pass applies block zero once to the original input.
4. If `q > 0`, the final `r` bytes at offsets `[q*64,L)` are left unchanged.

Equivalent formulas:

- `q = 0`: `out[i] = in[i] XOR SalsaBlock(0)[i]` for every input byte.
- `q > 0`, `0 <= i < r`: `out[i] = in[i] XOR SalsaBlock(0)[i] XOR SalsaBlock(q)[i]`.
- `r <= i < q*64`: `out[i] = in[i] XOR SalsaBlock(floor(i/64))[i mod 64]`.
- `q*64 <= i < L`: `out[i] = in[i]`.

The scratch pass is a second application of the same Salsa20/8 core, not a second cipher, KDF, or IV.

## Generic K-resource mode

Call chain:

`0x45BB40 -> 0x4B8A60 -> 0x47AA30 -> 0x4B8BA0 -> 0x4BA1B0 -> 0x4BA2D0`.

- Extract the basename after the final slash.
- Compute SHA-256 over basename UTF-8 bytes.
- Use the first 32 lowercase hexadecimal characters as 32 ASCII key bytes.
- Nonce and initial counter are zero; rounds = 8.
- Generic output envelope: little-endian payload length (`L-8`) followed by little-endian Adler-32 of `output[8:]`.

Full native capture pairs:

| Resource | Length | Prefix match | Core match | Tail preserved | Envelope |
|---|---:|---:|---:|---:|---|
| `init.klua` | 8,320 | n/a | 8,320/8,320 | n/a | size + Adler valid |
| `initlib.klua` | 11,117 | 45/45 | 11,027/11,027 | 45/45 | size + Adler valid |
| `loading.klmod` | 177 | 49/49 | 79/79 | 49/49 | size + Adler valid |

## Sprite-parser mode

Sprite state is initialized independently from the generic K-resource key path:

- Fixed 256-bit key bytes: `f8 70 55 e1 83 22 2c 97 f2 53 9b 13 1e 98 a4 fd 46 08 a7 50 95 f8 06 83 c8 f9 91 ea 06 09 45 99`.
- Nonce word 0: `0xDEADBEEF`.
- Nonce word 1: `compressed_length XOR 0xBABACA11`.
- Initial counter: zero.
- Rounds: 8.

Full native sprite capture pairs:

| Sprite ID | Length | Prefix match | Core match | Tail preserved |
|---:|---:|---:|---:|---:|
| 145360 | 469 | 21/21 | 427/427 | 21/21 |
| 145361 | 1,666 | 2/2 | 1,662/1,662 | 2/2 |
| 145362 | 2,940 | 60/60 | 2,820/2,820 | 60/60 |
| 145363 | 2,725 | 37/37 | 2,651/2,651 | 37/37 |

All four sprite input/output pairs match exactly: **7,800/7,800 bytes**.

Additionally, 200 paired state captures validate the first-block prefix formula: **6,517/6,517 prefix bytes**, zero mismatches; zlib header `78 01` appears in 200/200 outputs.

## Reusable implementation

- `pxg_salsa20_8.py` — generic and sprite transform functions and CLI.
- `pxg_derive_generic_resource_key.py` — generic basename key printer.
- `pxg_audit_generic_resource_transform.py` — full generic trace_v3 pair auditor.
- `pxg_audit_salsa8_state_capture.py` — full sprite replay audit.
- `pxg_audit_salsa8_first64_200.py` — 200-call prefix audit.

Examples:

```powershell
py pxg_salsa20_8.py generic encrypted.klua --output decrypted.klua.bin
py pxg_salsa20_8.py sprite sprite_145360_before.bin --output sprite_145360.z
py pxg_salsa20_8.py sprite sprite_145360_before.bin --zlib-decompress --output sprite_145360.raw
py pxg_audit_generic_resource_transform.py
py pxg_audit_salsa8_state_capture.py
py pxg_audit_salsa8_first64_200.py
```

## Remaining project work

The shared transform algorithm is now reconstructed. The remaining blockers for the final `.spr` and `.dat` pair are data-pipeline tasks:

1. Apply the verified sprite transform to the complete captured native sprite corpus and decompress each zlib payload.
2. Join native sprite IDs and compressed records to the complete SPR index/shard layout; resolve any records without exact KIDX joins.
3. Rebuild the `.spr` table and pixel payload with correct offsets/counts.
4. Reconstruct the `.dat` thing definitions and references from KDAT/KIDX and validate IDs, dimensions, animation/frame groups and sprite references.
5. Compile the generated files and test them in OTClient/Redemption.

This report marks the generic and sprite **transform** as reconstructed. It does not claim that the full `.spr`, `.dat`, their serialization, or Redemption validation are already complete.