# Global PXG native SPR ID mapping

Date: 2026-12-22

## Result

- Decrypted SPR shards audited: 45
- Outer records across all shard reports: 294,858
- Native capture payloads with byte-exact matches: 20
- Native IDs matching the one-based global outer-record order: 20/20
- Mismatches: 0

Formula:

native_sprite_id = 1 + sum(records in all previous shards) + record_ordinal

The record ordinal inside each shard is zero-based; the native sprite ID is one-based.
The 20 rows in the exact-match manifest include source payloads that match the corresponding
decrypted outer SPR payload byte-for-byte. The separate verification script
pxg_verify_native_spr_matches.py rechecks those bytes, record headers and offsets.

## Scope boundary

This proves the native ID of the matched outer SPR record for the 20 exact samples.
It does not establish that each KIDX index is a distinct sprite ID, explain the KIDX aliases
inside a parent compressed record, recover the 32x32 crop/placement rule, or decode the
KDAT attributes needed for a complete Redemption DAT.

Reproduce with:

```powershell
py pxg_verify_native_spr_matches.py
py pxg_validate_spr_global_ids.py
```

Detailed sample mapping: pxg_spr_global_id_mapping_20261222.csv.

## Important correction: not a KIDX-to-native-ID resolver

The formula above is only a native-capture-to-outer-record-order check for the exact-match samples. It must not be applied to KIDX indexes.

One independently checked example shows why:

- KIDX index `205691` in `Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv` points to shard 27, outer record ordinal `9842`, with `delta_payload=211` inside that parent.
- The native capture buffer named `sprite_000128_id_205691_after.bin` matches byte-for-byte the complete outer-record payload at shard 27, ordinal `9870`, header offset `0x1535175`, dimensions `16x17`, compressed length `634`.
- Those are different parent records. Thus, the KIDX numeric index is not a proven native sprite ID, and the global-order formula does not resolve KDAT KIDX references.

The next missing conversion step is to reconstruct how each KIDX interior pointer maps to the native sprite/image data (including any atlas/crop or nested-stream layout).
