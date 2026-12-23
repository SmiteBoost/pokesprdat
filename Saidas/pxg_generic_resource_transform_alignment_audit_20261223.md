# Generic K-resource transform: exact Salsa20/8 replay and prefix wrap

Date: 2026-12-23

## Verified key and state

The generic K-resource path is:

`0x45BB40 -> 0x4B8A60 -> 0x47AA30 -> 0x4B8BA0 -> 0x4BA1B0 -> 0x4BA2D0`.

- `0x4B8A60` extracts the basename after the final slash.
- `0x47AA30` computes SHA-256 over the basename UTF-8 bytes.
- `0x4BA1B0` uses the first 32 lowercase hex characters as 32 ASCII key bytes.
- Generic nonce and counter both start at zero; the transform uses 8 rounds.

## Exact native transform

Let `L` be the input length, `q = floor(L/64)`, and `r = L mod 64`.

1. The native routine XORs the `q` complete 64-byte blocks with Salsa20/8 counters `0..q-1`.
2. If `r > 0`, it copies the first `r` bytes of the already-transformed buffer to scratch, XORs those bytes with Salsa block `q`, and copies them back to the start.
3. If `q = 0`, there was no complete-block pass, so the scratch path applies block zero once to the input.
4. If `q > 0`, the final `r` bytes at offsets `[q*64, L)` remain unchanged.

Therefore:

- `q = 0`: the whole input is XORed once with Salsa block zero.
- `q > 0`, prefix `[0,r)`: `output[i] = input[i] XOR block(0)[i] XOR block(q)[i]`.
- aligned interior `[r,q*64)`: normal Salsa20/8 at block `floor(i/64)`.
- tail `[q*64,L)`: unchanged input.

This is one Salsa20/8 core with a scratch prefix-wrap pass, not a second cipher.

## Exact full-buffer validation

| Capture | Basename | Length | q | r | Prefix | Core | Tail | Envelope |
|---|---|---:|---:|---:|---:|---:|---:|---|
| trace call 1 | `init.klua` | 8,320 | 130 | 0 | n/a | 8,320/8,320 | n/a | size 8,312; Adler `71d5eae9` |
| trace call 2 | `initlib.klua` | 11,117 | 173 | 45 | 45/45 | 11,027/11,027 | 45/45 | size 11,109; Adler `5e313978` |
| trace call 3 | `loading.klmod` | 177 | 2 | 49 | 49/49 | 79/79 | 49/49 | size 169; Adler `22de389a` |

All three full before/after binary pairs match byte for byte under the exact transform rule. Their eight-byte output envelope is little-endian payload length (`L-8`) and little-endian Adler-32 of `output[8:]`.

## Reproduction

Reusable implementation:

- `pxg_salsa20_8.py` — generic and sprite transform functions.
- `pxg_derive_generic_resource_key.py` — prints the basename-derived key.
- `pxg_audit_generic_resource_transform.py` — scans the 1,508 generic trace_v3 calls and validates full input/output pairs.

Run:

```powershell
py pxg_salsa20_8.py generic encrypted.klua --output decrypted.klua.bin
py pxg_audit_generic_resource_transform.py
```

The all-call aggregate audit has not yet been executed in this environment; the three captures above were independently compared against their complete native binary pairs.

## Scope

The generic K-resource transform, including its formerly unresolved prefix, is now reconstructed for the captured generic branch. The sprite-parser path uses a different key/nonce initializer; see `Saidas/pxg_salsa8_state_capture_audit_20261222.md`.

This does not claim that `.spr` record indexing, KIDX remapping, `.dat` item tables, or Redemption serialization are finished.