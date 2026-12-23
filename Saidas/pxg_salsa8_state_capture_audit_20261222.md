# PXG sprite transform: exact Salsa20/8 native replay audit

Date: 2026-12-23

## State capture

- Paired BEFORE/AFTER state records: 200.
- Records using 8 rounds: 200/200.
- Nonce word 0 = `0xDEADBEEF`: 200/200.
- Nonce word 1 = `compressed_length XOR 0xBABACA11`: 200/200.
- Counter advances by `ceil(length/64)`: 200/200.
- Unique captured 256-bit key states: 1.
- Unique captured sigma layouts: 1.

Captured key words, little-endian u32 order:

`e15570f8 972c2283 139b53f2 fda4981e 50a70846 8306f895 ea91f9c8 99450906`

## Exact native buffer algorithm

Let `L` be input length, `q = floor(L/64)`, and `r = L mod 64`.

1. The native routine XORs all `q` complete 64-byte blocks with Salsa20/8 blocks at counters `0..q-1`.
2. If `r > 0`, a scratch path copies the first `r` bytes of the **already transformed buffer** and XORs them with Salsa20/8 block `q`, then copies the result back to the beginning.
3. If `q = 0`, no complete-block pass ran, so the scratch path applies block zero once to the input.
4. The final `r` bytes at offsets `[q*64, L)` remain unchanged when `q > 0`.

Equivalent byte formula:

- `q = 0`: `out[i] = in[i] XOR block(0)[i]` for the whole input.
- `q > 0`, prefix `0 <= i < r`: `out[i] = in[i] XOR block(0)[i] XOR block(q)[i]`.
- aligned interior `r <= i < q*64`: `out[i] = in[i] XOR block(floor(i/64))[i mod 64]`.
- tail `q*64 <= i < L`: `out[i] = in[i]`.

This is one Salsa20/8 core plus a second pass over the prefix. It is not a second cipher or a custom key derivation.

## Full-buffer captures

Four complete native pairs from `Saidas/pxg_sprite_correlate` now match every byte:

| Sprite ID | Length | q | r | Prefix exact | Interior exact | Tail unchanged |
|---:|---:|---:|---:|---:|---:|---:|
| 145360 | 469 | 7 | 21 | 21/21 | 427/427 | 21/21 |
| 145361 | 1,666 | 26 | 2 | 2/2 | 1,662/1,662 | 2/2 |
| 145362 | 2,940 | 45 | 60 | 60/60 | 2,820/2,820 | 60/60 |
| 145363 | 2,725 | 42 | 37 | 37/37 | 2,651/2,651 | 37/37 |

Total full input/output bytes reproduced exactly: **7,800 / 7,800**.

## 200-call first-block verification

The paired state capture previews were independently rechecked with the native prefix-wrap formula:

- Paired calls: 200.
- Prefix bytes checked within the first 64 logical bytes: 6,517.
- Prefix bytes matched: 6,517; mismatches: 0.
- Complete checked prefix per call: 200/200.
- Outputs beginning with zlib header `78 01`: 200/200.

The earlier audit compared the prefix against a single Salsa block (and a separate alignment hypothesis tested counters -1, 0 and +1). It missed that the prefix is first processed by block zero as part of the first full block, then processed a second time with block `q`. This report supersedes those partial-prefix interpretations.

## Reproduction

Run from the repository root:

```powershell
py pxg_audit_salsa8_state_capture.py
py pxg_audit_salsa8_first64_200.py
```

New reusable implementation:

- `pxg_salsa20_8.py` — generic and sprite transform functions.
- `pxg_audit_salsa8_state_capture.py` — full four-buffer replay audit.
- `pxg_audit_salsa8_first64_200.py` — 200-call prefix audit.

## Scope

The sprite transform algorithm and its captured key/nonce state are now fully reproduced. This does not by itself finish `.spr` record-table reconstruction, KIDX-to-native-sprite mapping, DAT serialization, or Redemption validation.