# RVA 0x4BA2D0 is shared by generic asset loading and the sprite parser

Date: 2026-12-22

## Evidence from the older trace

`Saidas/pxg_kdat_trace_20261220_002343/metadata.jsonl` contains calls to `TRANSFORM_4BA2D0` from the generic asset-loader wrapper at caller RVA `0x4B8BE6`. The same trace contains several different plaintext output types:

- call 2: after-transform snapshot at the output buffer begins with the path `/assets/modules/game_slotmachine/slotmachine.klua`.
- call 6: after-transform snapshot begins with the PNG signature `89 50 4E 47 0D 0A 1A 0A`, followed by a PNG IHDR for 250x250.
- call 8: after-transform snapshot begins with the same PNG signature and an IHDR for 70x490.
- call 10: after-transform snapshot begins with `/assets/modules/game_textwindow/textwindow.klua`.

These are generic resource assets, not the native sprite IDs or complete SPR payloads. The old trace captures only 128-byte memory previews and call/stack metadata; the post-call RCX/RDX register values are clobbered and must not be treated as the original function arguments.

## Correct interpretation

RVA `0x4BA2D0` is a shared stream/resource transform routine that can be reached from more than one caller path. The later trace_v3 identifies a distinct parser-origin sprite path (caller RVA `0x29CBCE`) and generic asset-loader path (caller RVA `0x4B8BE6`). These call classes must remain separate in any dataset or reconstruction.

The Salsa20/8-compatible state audit applies to the captured sprite-parser state records and is not automatically transferable to the generic asset-loader snapshots. Do not merge generic Lua/PNG call buffers into the `.spr` sprite corpus.

## Artifacts

- Old trace metadata: `Saidas/pxg_kdat_trace_20261220_002343/metadata.jsonl`.
- Trace v3 caller classification: `Saidas/pxg_trace_v3_sprite_parser_call_audit_20261222.md`.
- Sprite transform and decoder runtime hook: `pxg_decompress_capture.py`.
