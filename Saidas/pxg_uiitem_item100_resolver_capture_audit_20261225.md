# UIItem resolver capture audit — 2026-12-25

## Input and integrity

- Input: `Saidas/pxg_uiitem_item100_resolver_capture_20261225.jsonl`
- Git blob SHA: `d866220ac270dda1b462ac97fa88f047a5bd64fb`
- Size: 4,707,329 bytes; 4,562 JSONL records.
- The file parses as 4,562 JSON records; no malformed lines were found.

## Event totals

| Event | Count |
|---|---:|
| `ready` | 1 |
| `kidx_fallback_lookup_enter` | 1,374 |
| `kidx_fallback_seek` | 1,374 |
| `kidx_image_resolver_context_result` | 1,008 |
| `kidx_image_resolver_result` | 802 |
| `getthingtypes_inventory` | 1 |
| `item383_frame_reference_snapshot` | 1 |
| `getthingtypes_return` | 1 |

## UIItem context result

- 1,810 resolver result/context rows carry `context_source=uiitem_thingtype_renderer_callsite` and `context_valid=true`.
- These rows cover 278 distinct category/ThingType-ID pairs.
- No row identifies `thingtype_category=0` and `thingtype_id=100`. Therefore the filename's intended target was not actually observed; this is not an Item 100 capture.
- The capture does include a native frame snapshot for Item ThingType 383, not 100. That snapshot has 18 references and pattern product 3 x 3 x 1 x 1 x 2 = 18.

## Low-KIDX observations

- 193 UIItem context/result rows have KIDX below 2,967.
- They cover 90 distinct low KIDX values, from 937 through 2,525.
- All low-KIDX UIItem contexts in this capture are category Item.
- The fallback event stream contains 110 low-KIDX seek events. This is a new capture-specific sample; do not add it to earlier capture totals as if it were independent unique keys without deduplication.
- No KIDX 1..16 appears in the valid UIItem context rows; in particular, there is no KIDX 2 observation and no ThingType 100 context.

## Interpretation

This capture proves the UIItem renderer callsite hooks are active in a real client session and can carry validated ThingType identity, reference index, KIDX, A/B, and resolver output. It also extends evidence that low-KIDX references are consumed through the native fallback path in ordinary Item UI rendering.

It does **not** answer whether Item ThingType 100's KIDX 1..16 are cached, sought, decoded, or rejected. It does not establish the semantics of the KIDX 2 pointer whose decoded KDAT offset is 4. The Item 383 snapshot in this file is incidental and must not be conflated with Item 100.

## Next step

Identify the actual game item/client UI surface whose native ThingType ID is 100, then repeat the capture while that surface is visibly rendering. The decisive filter remains:

- `context_source=uiitem_thingtype_renderer_callsite`
- `context_valid=true`
- `thingtype_category=0`
- `thingtype_id=100`
- retain `reference_index`, KIDX, A/B, resolver result, fallback lookup/seek, reader index/offset, dimensions, and pixel-vector validity.

Do not infer that the displayed game item ID is 100. The ThingType ID is an internal visual-type index and its mapping to a server/game item ID is not established here. Do not synthesize sprite data or modify production DAT/SPR from this capture.
