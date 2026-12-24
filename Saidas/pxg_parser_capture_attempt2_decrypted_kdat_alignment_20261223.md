# Parser capture attempt 2 — decrypted KDAT stream alignment breakthrough

Date: 2026-12-23
Repository: `SmiteBoost/pokesprdat`
Raw capture commit: `5f0503e0fbf261d7a3d550d911aa55a101ed3724`
Analyzer fixes: `a260fdcba32c6f54277267bf882eff38e7e7e8db`, `1868e75dcd5c682c983a9dbc0d938073d69e1256`, `10ef1360c2012667776352bd04003239811191ae`, `f910a34a751a367a24df6cde77fee4617bc331bf`, `810cb79202227264f4521ffa5b934470842a9a4d`, `e887a62c2160bfc4669e7414f6a8887141986417`

## Critical correction: analyze the decrypted KDAT, not the container

The previous attempt-2 command passed `assets/things/things.kdat`, which is the encrypted/container input. The actual decrypted stream is:

`Saidas/pxg_kdat_decrypted/things.kdat`

The existing decryption report confirms:

- Container input: 5,702,099 bytes; SHA-256 `206e799999282d6bf20420aed2ba9d4aa329332e1183a2fb544d9256a49d62e7`.
- Decrypted output: 5,702,099 bytes; SHA-256 `61528ebaf68184eb72f66afe5aa4ab0891d3d20d45bef0b284a24f27d7c9c15f`.
- Decrypted payload size: 5,702,091 bytes.
- Container validation and round-trip: passed.

The runtime InputMessage buffer length is exactly 5,702,091 bytes: the decrypted KDAT payload length, excluding its 8-byte outer header. The previous analyzer was therefore searching the wrong bytes. This explains the 4,687 `no_match` results; it was not evidence that the runtime pointer was unrelated to KDAT.

## Exact stream alignment

The attempt-2 capture contains 4,687 matched parser enter/leave pairs. Every enter event contains a 256-byte candidate window from `data_ptr + cursor`.

Comparing those windows against the decrypted KDAT establishes:

- **4,687/4,687** full 256-byte windows occur at absolute KDAT offset `cursor + 8`.
- **4,502** of the 256-byte windows are globally unique in the decrypted file.
- **185** windows also occur elsewhere in the file, but the full 256-byte window still matches at the expected `cursor + 8` position for every one of those events.
- All 4,687 events therefore support the same InputMessage-to-file base offset: **+8 bytes**.
- Cursor progression is contiguous across all 4,687 parser calls: 4,686/4,686 adjacent transitions have previous cursor-after equal to next cursor-before.

This proves that the alternate-mode diagnostic window is reading the decrypted KDAT stream at a stable base offset. The 185 repeated windows are not assigned by selecting an arbitrary first occurrence: their source location is fixed by the globally inferred +8 stream offset and independently verified against the full captured window.

## Parser and native ThingType validation

- Parser enter events: 4,687.
- Parser leave events: 4,687.
- Category: Item only.
- Native IDs: 100–4,786.
- Post-parse category/ID fields match the ABI arguments: **4,687/4,687**.
- Post-parse mismatches: **0** after correcting the category field read width to U8. The earlier 27 mismatches were false positives caused by reading a byte field as U32.

## Mapping parser-consumed ranges to physical KDAT segments

For each parser call, the consumed stream interval is:

`[cursor_before + 8, cursor_after + 8)`

The interval is compared against the existing 2,966-row `Saidas/pxg_kdat_object_segments.csv` manifest. This is more precise than checking only whether the first byte of a 256-byte lookahead window falls inside a segment.

Independent range analysis of the committed capture gives:

| Result | Events |
|---|---:|
| Entire parser-consumed interval contained in exactly one physical segment | 2,336 |
| Partial overlap with a known segment | 193 |
| No overlap with the current physical segment manifest | 2,158 |
| Ambiguous full containment | 0 |

The 2,336 fully contained intervals span **91 distinct KDAT object indices**. All **2,336** fully contained intervals also have matching post-parse category/ID fields after reading `ThingType+0x1C` as U8. All 2,336 are verified crosswalk rows.

Examples of fully contained mappings (KDAT object index → native Item IDs observed):

- Object 3 → IDs 110–131.
- Object 4 → IDs 138–151.
- Object 25 → IDs 620–706.
- Object 79 → IDs 4077–4193.

These are direct stream/segment joins, not the previous OldClientId range-consistency guess. They provide the first runtime-backed KDAT-object-to-native-ThingType mappings. The remaining partial/uncovered intervals must stay unassigned until the segment manifest or parser boundaries explain them.

## Analyzer changes

The Frida probe now reads `ThingType+0x1C` as U8, matching the native byte store. For older captures, the analyzer recovers this byte from `object_memory_after_hex` and preserves the raw U32 value separately for diagnostics.

The parser analyzer now:

1. Defaults to `Saidas/pxg_kdat_decrypted/things.kdat`.
2. Infers the shared stream base offset from globally unique byte windows.
3. Checks every event's full candidate window at `cursor + inferred_base_offset`.
4. Labels repeated windows `stream_aligned_match` only when the full window matches at that independently inferred position.
5. Maps the entire parser-consumed byte interval, not just the first byte, into the physical segment manifest.
6. Reports full containment, partial overlap and uncovered intervals separately.
7. Includes the inferred stream offset and consumed source interval in the CSV.

Updated analyzer: `pxg_analyze_thingtype_parser_capture.py`. Python workflow [#51472097194](https://github.com/SmiteBoost/pokesprdat/actions/runs/51472097194) passed after fixing the segment-bound serialization bug. Workflow [#51472332576](https://github.com/SmiteBoost/pokesprdat/actions/runs/51472332576) passed the repeated-window/stream-alignment self-test. The U8 category-width analyzer self-test also passed in [#51472836314](https://github.com/SmiteBoost/pokesprdat/actions/runs/51472836314); probe compile [#51472830328](https://github.com/SmiteBoost/pokesprdat/actions/runs/51472830328) is still running.

## Reproduction

From the repository root, re-analyze the already committed raw capture; no new Frida capture is needed for this step:

```powershell
py pxg_analyze_thingtype_parser_capture.py --input Saidas/pxg_thingtype_parser_kdat_join_attempt2.jsonl --kdat Saidas/pxg_kdat_decrypted/things.kdat --segments Saidas/pxg_kdat_object_segments.csv --output-dir Saidas/pxg_thingtype_parser_kdat_join_attempt2_analysis_decrypted
```

The analyzer's default `--kdat` path now points to the decrypted file, so future runs can omit that argument when using the repository's current decryption output.

## Machine-readable crosswalk

Committed `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv` with all 4,687 parser calls. It includes the exact 256-byte stream-window check, global occurrence count, cursor-derived KDAT byte interval, physical segment overlap/containment, native post-parse field validation, and a strict `crosswalk_verified` flag. It contains **2,336 verified rows** spanning 91 KDAT object indices. The companion summary confirms contiguous observed ID ranges for all 91 mapped objects. Partial and uncovered intervals remain explicitly unassigned. A companion summary, `Saidas/pxg_parser_capture_attempt2_kdat_object_item_ranges_20261223.csv`, aggregates the verified IDs per object and flags non-contiguous observed ID sets.

## Remaining limitations and next steps

1. The capture covers Item IDs 100–4,786 only, not the full 70,401-slot native Item vector or Creature/Effect/Missile categories.
2. The physical segment manifest currently fully contains 2,336 of 4,687 parser-consumed intervals. Partial and uncovered ranges require investigation; do not infer their object IDs from event order.
3. The earlier 27 post-parse mismatches were false positives from a U32 read of a U8 category field; the corrected probe now reads U8 and all 4,687 captured calls validate.
4. This resolves a significant part of P0 (KDAT stream → physical segment → native ThingType) but does not decode all KDAT wrapper/extension semantics, animation, A/B placement, or the complete DAT manifest.
5. SPR crop/tiling and RGBA output validation remain independent blockers. No final matching SPR/DAT pair is produced by this capture.

## Security hygiene

The raw commit also updates `mydata/settings.otml` and client logs. Keep account settings, credentials and local client state out of the repository. Treat any committed credential material as exposed; remove it from the tracked tree/history and rotate affected credentials.
