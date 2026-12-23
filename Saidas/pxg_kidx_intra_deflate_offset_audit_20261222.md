# KIDX offsets inside zlib/DEFLATE payloads

Date: 2026-12-22

## Confirmed observations

Five KIDX references were examined against their actual decrypted outer SPR parent payloads. Every full payload decompresses as a single zlib stream and produces exactly width × height × 4 bytes of RGBA. No trailing bytes remain after the zlib end marker.

Low-level libz Z_BLOCK inspection of the three distinct parents showed one DEFLATE block in each:
- Shard 27 / ordinal 9842: compressed payload 2146 bytes; block body spans input offsets 2..2142; decoded output 8428 bytes.
- Shard 27 / ordinal 9870: compressed payload 634 bytes; block body spans 2..630; decoded output 1088 bytes.
- Shard 27 / ordinal 9873: compressed payload 635 bytes; block body spans 2..631; decoded output 1088 bytes.

The examined KIDX offsets (211, 29, 411, 35, 416) all fall strictly inside those DEFLATE blocks. None marks a new zlib stream. Calling zlib on the suffix beginning at a KIDX offset fails in all five cases.

## Prefix-output experiment

When the full payload is fed to zlib from its beginning, the number of decompressed bytes already emitted at each KIDX byte offset is:

| KIDX | Parent | Delta | Prefix output bytes | Mod 4 |
|---:|---|---:|---:|---:|
| 205691 | 27:9842 | 211 | 817 | 1 |
| 205719 | 27:9870 | 29 | 0 | 0 |
| 205720 | 27:9870 | 411 | 501 | 1 |
| 205722 | 27:9873 | 35 | 0 | 0 |
| 205723 | 27:9873 | 416 | 580 | 0 |

The non-multiple-of-four prefix outputs (817 and 501) show that a KIDX compressed-byte delta cannot simply be reused as an RGBA byte offset or assumed to begin at a pixel boundary. Even when a prefix count happens to be divisible by four, that alone does not identify the referenced sprite rectangle.

## Reproduction

Run from the repository root:

    py pxg_audit_kidx_intra_deflate_offsets.py

The script loads KIDX references from the capture-link manifest, validates the SPR headers and full zlib payloads, records the decompressed output length at each KIDX delta, and tests whether the suffix is a standalone zlib stream. It writes Saidas/pxg_kidx_intra_deflate_offset_audit_20261222.csv.

The committed sample table is Saidas/pxg_kidx_intra_deflate_offset_samples_20261222.csv. It captures five manually verified rows from the current dataset.

## Interpretation boundary

This rules out a simple interpretation of these KIDX values as starts of independent zlib images. It does not reveal how the native client uses the interior compressed-stream positions. The remaining possibilities require examination of the native reader/decompression state and KDAT crop/placement metadata. Do not crop RGBA directly at prefix_output_bytes, and do not emit each KIDX entry as a standalone SPR record yet.
