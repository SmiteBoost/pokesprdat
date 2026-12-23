# PXG sprite Salsa20/8 prefix-wrap audit across 200 calls

Date: 2026-12-23

## Coverage

- Paired before/after state records: **200**.
- Only bytes within `min(length, 64)` were inspected per call.
- Three inputs are shorter than 64 bytes; preview bytes beyond the logical length were excluded.

## Results

- Prefix bytes checked: **6,517**.
- Prefix bytes matching the exact native wrap rule: **6,517**.
- Prefix mismatches: **0**.
- Calls with the entire checked prefix exact: **200/200**.
- Interior bytes checked in the first block: **6,245**.
- Interior Salsa20/8 mismatches: **0**.
- Outputs beginning with zlib header `78 01`: **200/200**.

## Exact prefix rule

Let `q = floor(length/64)` and `r = length mod 64`.

- If `q = 0`, the scratch path applies Salsa20/8 block zero once to the entire input.
- If `q > 0`, the first `r` bytes have already been XORed with block zero during the first complete-block pass. The native scratch path XORs that already-transformed prefix with Salsa block `q`.
- The bytes after the prefix in the first 64-byte block follow the normal block-zero mapping.

Thus for `q > 0`, `output[i] = input[i] XOR block(0)[i] XOR block(q)[i]` for `i < r`.

## Interpretation

The former partial-prefix audit compared the prefix with a single standard Salsa block and marked it unresolved. The exact native code path shows a two-pass prefix operation. This revised test matches all 6,517 checked prefix bytes with zero mismatches.

Four full-buffer capture pairs separately verify the complete transform for sprite IDs 145360–145363, totaling 7,800/7,800 exact bytes. See `Saidas/pxg_salsa8_state_capture_audit_20261222.md`.

## Reproduction

```powershell
py pxg_audit_salsa8_first64_200.py
```

Output: `Saidas/pxg_salsa8_first64_200_call_audit_20261222.csv`