# Item 100 / resolver input 2: live SpriteManager resolution (2026-12-26)

## Result

The read-only memory snapshot `Saidas/pxg_item100_kidx2_live_cache_probe_20261226.json` was committed to GitHub and returned `status=PASS`. It captured the already-loaded PE64 client process `pxgme.exe` (PID 38236). The result corrects the earlier hypothesis that resolver input 2 is necessarily an empty/null image.

## Per-ThingType cache state

Snapshot values:

- category = Item (`0`), ThingType ID = `100`;
- category cache mode = linked list;
- category linked-list head at manager `+0x70` = null;
- ThingType key `100` was not found;
- the per-ThingType KIDX vector and requested slot 2 were therefore absent.

Resolver `0x29D2F0` checks the category cache first. The static branch at `0x29D37E..0x29D389` selects the linked-list path when the category's hash-table mode pointer at `manager + category*0x38 + 0x78` is null. That path reads the list head from `manager + category*0x38 + 0x70`; if no node is found, it branches to the fallback call at `0x29D676`. The live snapshot found exactly this state for `(Item, ThingType 100)`.

Thus the observed Item 100 lookup has no per-ThingType override and is expected to proceed through fallback `0x29C9F0`.

## Global fallback mapping

The same live snapshot found:

- normalized mapping vector count: `294858` entries, stride 8 bytes;
- loaded SPR stream vector count: `45`, with the selected stream pointers non-null;
- resolver input ID 2 -> shard 0, outer SPR header offset `1156` (`0x484`).

The committed `Saidas/pxg_shard0_spr_record_index.csv` independently confirms:

| Resolver input ID | Shard 0 record ordinal | Header offset | Dimensions | Compressed bytes |
|---:|---:|---:|---:|---:|
| 1 | 0 | `0x4` | 32x32 | 1144 |
| 2 | 1 | `0x484` | 32x32 | 829 |
| 3 | 2 | `0x7C9` | 32x32 | 440 |
| 4 | 3 | `0x989` | 32x32 | 479 |
| 5 | 4 | `0xB70` | 32x32 | 518 |

The live snapshot's values for resolver inputs 1..16 exactly match the first 16 `header_offset` values in the shard-0 record index. The second entry is a normal, bounded 32x32 outer SPR record, not the KDAT envelope field at offset 4.

Therefore, for the observed Item 100 cache state, resolver input 2 has a valid global fallback mapping to the second parent record in `things0.spr`. The native fallback then reads the outer SPR header at `0x484`, rather than interpreting offset 4 as a KDAT segment.

## Independent high-ID control and the previous validation mistake

The original probe set `offline_crosscheck.observed_matches=false` because it compared the live resolver input ID 145360 against the raw KIDX-table row 145360, whose KIDX-to-parent mapping is `0x1562998`. That comparison mixed two ID domains.

The independently captured **native sprite ID** 145360 is known to be shard 13, parent record ordinal 2097, header offset `0x156F4A9`, as documented in `Saidas/pxg_native_spr_byte_correlation_20261221.txt` and `Saidas/pxg_native_thingtype_vector_consumer_investigation_20261224.md`. The live mapping entry at resolver input ID 145360 is exactly shard 13 / `0x156F4A9`.

So the live mapping is consistent with the native Sprite ID -> outer SPR parent index, not with treating the same integer as a raw `things.kidx` table-row index. The false result was a validation-label/namespace error in our probe, not evidence that the global mapping was corrupt.

The probe was corrected to label this control as `native_sprite_id_crosscheck` and to expect `0x156F4A9`. The script must not call the global resolver index a raw KIDX-file index without proving that conversion.

## Corrected interpretation of the KIDX2 anomaly

Two facts remain simultaneously true:

1. The raw KDAT pointer map row indexed 2 decodes to offset 4 and has no KDAT object segment. That is a valid structural anomaly in that separate map.
2. The runtime resolver input value 2, for the observed Item 100 state with no per-ThingType cache node, selects the normalized global SpriteManager entry 2 and resolves to shard 0 header `0x484`, a valid 32x32 SPR record.

These are not contradictory once the raw KDAT object-pointer namespace is kept separate from the normalized global SpriteManager fallback index. The earlier suggestion that Item 100's second reference should be treated as an empty/null component is superseded for this observed cache state.

**What is proven:** the live cache state, the global mapping values, the matching shard-0 record header and its dimensions/compressed length, and the matching native sprite-ID control.

**What is not directly captured:** the renderer was not invoked by the probe, and no pixel buffer was captured from the exact Item 100 render. The fallback result is inferred from the verified resolver branch plus the read-only mapping snapshot. A future pixel comparison may still be useful, but no inventory/UI action is required to explain the mapping.

## Reproduction and corrected probe

Corrected read-only probe: `pxg_probe_item100_kidx2_live_cache.py`. It does not call native functions, install hooks or write process memory. A fresh run can be made with:

```powershell
py .\pxg_probe_item100_kidx2_live_cache.py --process pxgme.exe
```

The corrected version reports the high reference as `native_sprite_id_crosscheck`, expected shard 13 / header `0x156F4A9`. The previous JSON remains unmodified as original evidence.

## Consequences for converter work

- Do not synthesize an empty sprite for the Item 100 value 2.
- Do not resolve the native resolver input ID by reading raw KDAT pointer-map row 2.
- Keep a separate crosswalk for raw KDAT object pointers, parser frame-reference values, native SpriteManager IDs and outer SPR parent records.
- Before applying this conclusion to the two other accepted KDAT groups containing low reference 2, inspect their actual ThingType/cache contexts; their candidate ThingType joins are not yet proven.
- For the Item 100 path, use the observed mapping ID 2 -> shard 0 / header `0x484` as the current grounded resolution.

No production DAT/SPR bytes were modified.