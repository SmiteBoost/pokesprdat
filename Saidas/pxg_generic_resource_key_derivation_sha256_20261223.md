# Generic K-resource key derivation — SHA-256 of basename

Date: 2026-12-23

## Result

The generic K-resource loader derives its 32-byte Salsa20/8 key from the **basename** of the resource path:

1. Extract the substring after the final `/` from the resource path.
2. Compute SHA-256 over the basename's UTF-8 bytes.
3. Convert the 32-byte SHA-256 digest to 64 lowercase hexadecimal characters.
4. Use the first 32 ASCII hexadecimal characters as the Salsa key.

This is **32 ASCII bytes**, not the first 16 raw bytes of the SHA-256 digest.

## Native call chain

The confirmed generic-resource route is:

`0x45BB40` -> `0x4B8A60` -> `0x47AA30` -> `0x4B8BA0` -> `0x4BA1B0` -> `0x4BA2D0`.

- `0x45BB40` is the resource reader/wrapper and branches into the K-resource path.
- `0x4B8A60..0x4B8B1E` searches for the last slash (through `0xCBAC20`) and copies the basename (through `0x4B8920`).
- `0x47AA30..0x47AB42` initializes a hash context with `0x913500`, updates it with the basename bytes using `0x914750`, and finalizes it using `0x914920`. Its `r9d=0` call mode formats the digest as lowercase hexadecimal text.
- `0x4B8BA0..0x4B8E29` prepares the generic K-resource Salsa context and calls the transform.
- `0x4BA1B0..0x4BA220` copies the first 32 bytes of the returned key string into the Salsa state. It writes the four Salsa constants, uses 8 rounds, and zeroes nonce/counter on first initialization.
- `0x4BA2D0..0x4BA90A` is the shared native stream transform. It is used by generic resource loading and by the sprite parser; their initialization paths must not be conflated.

The second argument passed to `0x47AA30` is not read in the inspected function body. The string being hashed is the extracted basename, not the complete directory path.

## Independent test vectors

| Basename | SHA-256 | First 32 lowercase hex characters (Salsa key) |
|---|---|---|
| `slotmachine.klua` | `a5cfa1122f690485255421e8b5021ed3ef31ea164516c33a89b9681750073bba` | `a5cfa1122f690485255421e8b5021ed3` |
| `textwindow.klua` | `92e1696ea4b7b58d6a6348a74d51d218a8ba18be3b7f268287b7e32b669c5a3b` | `92e1696ea4b7b58d6a6348a74d51d218` |

Both derived keys match the 32 ASCII bytes captured in the live native Salsa state for their corresponding resource calls.

## Reproduction

Run from the repository root:

```powershell
py pxg_derive_generic_resource_key.py slotmachine.klua
py pxg_derive_generic_resource_key.py assets/modules/game_textwindow/textwindow.klua
```

The script prints the basename, full SHA-256 digest, and the 32-character ASCII key.

## Scope and remaining limitations

- This rule is confirmed for the generic K-resource path inspected above. Do not assume that the sprite parser's separately initialized Salsa state uses the same basename-derived key.
- Full trace_v3 buffer pairs now confirm the complete native Salsa20/8 transform with this key rule and a zero nonce/counter. The aligned generic call for `init.klua` reproduces all 8,320 bytes exactly. Non-aligned calls also reproduce every prefix, core and tail byte using the native scratch prefix-wrap pass. See `Saidas/pxg_generic_resource_transform_alignment_audit_20261223.md` for three full-buffer vectors.
- The prefix is not a second cipher: after processing the complete blocks, the native routine copies the already-transformed first `r = length % 64` bytes to scratch and XORs them with Salsa block `q = floor(length/64)`. If `q=0`, the scratch path applies block zero once. For `q>0`, the prefix therefore equals `input XOR block(0) XOR block(q)`.
- Generic outputs carry an 8-byte envelope: little-endian payload length (`total length - 8`) plus little-endian Adler-32 of `output[8:]`. Size and checksum both validate on all three full generic capture pairs in the updated alignment report.
- The old `slotmachine.klua` comparison used post-call RCX/RDX snapshots rather than the saved transform buffer pointer. Its 2,465-byte file size versus transform length `0x9A1` therefore remains an unresolved capture/framing mismatch, not evidence against Salsa20/8.
- No complete offline decryptor for non-aligned generic resources, final `things.spr`, or final `things.dat` is claimed by this report.

Related evidence:
- `Saidas/pxg_wsalsa_salsa20_native_audit_20261223.md`
- `Saidas/pxg_transform_4ba2d0_shared_generic_asset_paths_20261222.md`
- `Saidas/pxg_kdat_trace_20261220_002343/metadata.jsonl`
