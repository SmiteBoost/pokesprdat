# IV initializer register correlation: native sprite dimensions and compressed length

Date: 2026-12-22

## Source captures

- Source log: `Saidas/pxg_sprite_transform_capture.txt`.
- Native inflate report: `Saidas/pxg_sprite_correlate/decompression_report.json`.
- Outer SPR report: `Saidas/pxg_sprite_decrypted/things13_report.csv`.
- IV initializer events parsed: **5** (four unique native sprite IDs; ID 145363 appears twice).

## Confirmed register mapping (four exact native-to-SPR parent pairs)

| Native ID | R8 | R15 | RSI | SPR record | SPR dimensions | Native RGBA bytes |
|---:|---:|---:|---:|---:|---:|---:|
| 145360 | 469 | 17 | 19 | 13:2097 | 17x19 | 1292 |
| 145361 | 1666 | 38 | 44 | 13:2098 | 38x44 | 6688 |
| 145362 | 2940 | 52 | 68 | 13:2099 | 52x68 | 14144 |
| 145363 | 2725 | 54 | 71 | 13:2100 | 54x71 | 15336 |

Validation across the five IV_INIT_ENTRY events:
- R8 equals the independently recorded compressed input length: **5/5**.
- R15 equals the outer SPR record width: **5/5**.
- RSI equals the outer SPR record height: **5/5**.
- R10 equals `R8 XOR 0xBABACA11`: **5/5**.
- IV bytes equal little-endian `0xDEADBEEF` followed by little-endian R10: **5/5**.
- Native decompressed byte count equals `SPR width * SPR height * 4`: **5/5**.

## Interpretation

The initializer at RVA `0x4BA2B0` receives the compressed byte count in R8, the SPR height in RSI and the SPR width in R15. It also receives R10 as the length-masked word `R8 XOR 0xBABACA11`; the resulting 8-byte IV field is `ef be ad de || LE32(R10)`.

This is directly supported by four native captures already matched byte-for-byte to SPR shard 13 ordinals 2097–2100. It establishes that the IV/state initialization is parameterized by both compressed length and outer width/height. It does not yet explain the special leading prefix path; do not infer the entire transform from the IV fields alone.

## Reproduction

    py pxg_audit_iv_init_registers.py

Outputs:
- `Saidas/pxg_iv_init_register_correlation_20261222.csv`
- `Saidas/pxg_iv_init_register_correlation_20261222.md`
