# Targeted resolver capture refinement for Item 383 (2026-12-25)

## Target ThingType recovered from the committed frame snapshot

The committed full frame snapshot `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl` contains native Item ThingType 383. Its object header reports:
- frame size: 1x1;
- layers: 3;
- pattern X/Y/Z: 3/1/1;
- animation phases: 2;
- frame-reference count: 18, matching the native pattern product.

The exact ordered 12-byte frame-reference vector is:

| Reference index | KIDX | A | B | Namespace under current 2967 boundary |
|---:|---:|---:|---:|---|
| 0 | 171 | 0 | 0 | low |
| 1 | 200950 | 0 | 1 | high |
| 2 | 172 | 0 | 0 | low |
| 3 | 200950 | 0 | 1 | high |
| 4 | 173 | 0 | 0 | low |
| 5 | 200950 | 0 | 1 | high |
| 6 | 174 | 0 | 0 | low |
| 7 | 200950 | 0 | 1 | high |
| 8 | 175 | 0 | 0 | low |
| 9 | 200950 | 0 | 1 | high |
| 10 | 176 | 0 | 0 | low |
| 11 | 200950 | 0 | 1 | high |
| 12 | 177 | 0 | 0 | low |
| 13 | 200950 | 0 | 1 | high |
| 14 | 178 | 0 | 0 | low |
| 15 | 200950 | 0 | 1 | high |
| 16 | 179 | 0 | 0 | low |
| 17 | 200950 | 0 | 1 | high |

This is a strong paired test: nine distinct low KIDX values and the same high KIDX repeated at nine reference positions in one ThingType. Preserve the A/B values; the high reference's B=1 is part of the native composition input.

## Why the prior resolver capture was insufficient

The committed 2026-12-24 snapshot contains 32 resolver result rows. All 32 are high namespace; none has a valid ThingType callsite context. It therefore supplies no evidence about KIDX 171–179 or about Item 383's use of KIDX 200950.

A code-path review also found a correlation loss in the probe: the summary was deduplicated by KIDX, and only the first valid ThingType context was retained. If a shared high KIDX was first resolved for another ThingType, later calls from Item 383 could be hidden by that earlier context. A single context per KIDX is not sufficient for this target.

## Probe correction

The Frida probe now emits a separate `kidx_image_resolver_context_result` for each unique tuple:
`(KIDX, ThingType pointer, frame-reference index)`.

Each context row includes:
- native ThingType category from `ThingType+0x1C`;
- native ThingType ID from `ThingType+0x20`;
- ThingType pointer and frame-reference index;
- KIDX and A/B values from the validated 12-byte record;
- resolver output pointer, dimensions, pixel count, and pixel-vector validity.

Repeated calls for the same tuple increment its call count; a later successful image result emits a context image-update event. The previous per-KIDX aggregate rows remain available for broad cache/resolver statistics. The configured 50,000 context cap applies to unique ThingType/reference tuples as well as the existing KIDX summary cap.

The PowerShell runner's `-ResolverOnly` mode remains the right low-overhead execution path. It now has sufficient context granularity to distinguish all 18 Item 383 references even when KIDX 200950 is shared with other ThingTypes.

## Exact capture and acceptance criteria

From the repository root, with PXG already running:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_pxg_thingtype_snapshot.ps1 -ResolverOnly -DurationSeconds 120 -OutputPath "Saidas\pxg_resolver_only_item383_20261225.jsonl"
```

After attachment, open or reopen the preview that renders Item 383 and keep it rendering through the observation window.

Filter `kidx_image_resolver_context_result` rows for:
- `thingtype_category == 0`;
- `thingtype_id == 383`;
- `context_valid == true`;
- `kidx_argument_matches_record == true`.

Expected target references are exactly the 18 rows listed above. For every KIDX, inspect `image_resolved`, `image_width`, `image_height`, `pixel_count`, and `pixel_count_matches_dimensions`. A valid, non-null pixel vector with dimensions matching the pixel count proves that specific KIDX resolved to a decoded image in this rendering context. A null or invalid result is only a negative observation for that specific call.

## Validation and limits

The code changes are committed in:
- `091e7a2` — preserve per-ThingType frame-reference resolver contexts;
- `7479aca` — print each context observation in the console.

The Python syntax/self-test workflow was queued for these commits at report time. Do not treat the runtime test as completed until a new Item 383 JSONL capture is committed and analyzed.

No KDAT parser, DAT writer, SPR builder, or production output was changed.

## Static KIDX-to-resource cross-check for the same target

The all-shards mapping contains a unique high-KIDX row for 200950:
- shard 27, ordinal 5100;
- record header offset `0xDA9BDE`, payload offset `0xDA9BE6`;
- payload delta 287;
- compressed record size 516 bytes;
- source dimensions 7x32.

The object-segment manifest separately resolves the nine low keys to KDAT segments:
- 171: record 171, offset 297311, local range 81..2002 (1,921 bytes);
- 172: record 172, offset 299313, local range 173..2064 (1,891 bytes);
- 173: record 172, offset 299313, local range 2064..2173 (109 bytes);
- 174: record 173, offset 301486, local range 1688..1787 (99 bytes);
- 175: record 174, offset 303273, local range 1697..1788 (91 bytes);
- 176: record 175, offset 305061, local range 1687..1838 (151 bytes);
- 177: record 177, offset 308599, local range 33..1946 (1,913 bytes);
- 178: record 177, offset 308599, local range 1946..2183 (237 bytes);
- 179: record 178, offset 310782, local range 1631..1716 (85 bytes).

Notably, KIDX 172/173 are adjacent segments of one physical KDAT record, as are 177/178. These mappings identify where to investigate each low object and the high image record, but they do not prove that the native image resolver accepts the low keys. Runtime per-reference results remain the deciding evidence.

