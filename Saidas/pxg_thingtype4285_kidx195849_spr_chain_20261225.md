# DAT ThingType to SPR parent: first explicit cross-format chain

Date: 2026-12-25
Scope: structural crosswalk for native Item ThingType 4285 and KIDX 195849.

## Finding

The current evidence supports one concrete ThingType-to-SPR-parent chain:

`native Item ThingType 4285`
-> `frame reference index 10 (KIDX 195849, A=14, B=14)`
-> `SPR shard 27, outer-record ordinal 0`
-> `native SPR sprite ID 195821`
-> `32x32 outer image record`.

This is a structural DAT/KIDX/SPR mapping, not yet a runtime pixel-equivalence proof or a final Redemption DAT assignment.

## Evidence chain

### 1. Native ThingType and DAT parser interval

The parser crosswalk records native category Item / ThingType ID 4285 at parser sequence 4186, KDAT interval [172780,173103), with segment/object index 81 and physical record index 81. Its mapping status is `unique_full_containment` and `crosswalk_verified=true`.

This links the native ThingType parser invocation to a verified KDAT byte interval. It does not identify an OldClientId or NewServerId.

### 2. Native frame-reference vector

The committed getThingTypes frame snapshot contains Item ThingType 4285 with a complete 32-entry frame-reference vector and no vector error. Its metadata is frame 2x2, layers 2, pattern X=2, Y=1, Z=8, phases=1.

At reference_index 10 the vector contains KIDX 195849 with A=14 and B=14. Adjacent references include KIDX 195848 and 195850. The snapshot is a partial inventory overall, but this specific ThingType and its complete vector are present.

### 3. KIDX namespace and SPR map

KIDX values below 2967 are the low KDAT-object namespace; values at or above 2967 are high SPR-parent references. KIDX 195849 is therefore a high SPR-parent key.

The all-shard KIDX map resolves KIDX 195849 to shard 27, outer-record ordinal 0. The record begins at physical offset 0xEB in that shard; the stream seek/header offset is 0x4 and the payload offset is 0xC. Its dimensions are 32x32 and its outer record size is 1,204 bytes.

### 4. Native contiguous SPR ID

The validated shards 0..26 contain 195,820 outer records in total. The native sprite ID for ordinal 0 of shard 27 is therefore:

`1 + 195820 + 0 = 195821`.

Thus KIDX 195849 is not sprite ID 195849. It resolves through the shard/ordinal map to native SPR sprite ID 195821.

## What this proves, and what it does not

Proven by the current committed evidence:

- Item ThingType 4285 has a complete native frame-reference vector.
- Its reference 10 contains KIDX 195849 and A/B=(14,14).
- The high-KIDX map resolves that key to a real SPR outer record in shard 27, ordinal 0.
- The global shard prefix resolves that record to native SPR sprite ID 195821.

Not yet proven:

- A live resolver event for KIDX 195849 during rendering of Item ThingType 4285. The existing static resolver audit says the selected KIDX path calls the common resolver, but this exact ThingType/KIDX pair has not yet been observed in a runtime capture.
- Pixel-for-pixel parity between PXG's runtime image buffer and the extracted/decompressed record.
- The final Redemption 10.98 DAT ThingType ID and serialized attribute mapping.
- Whether all ThingTypes use the same direct high-KIDX route. Low-KIDX references and mixed groups must remain separate; do not flatten low-KIDX object edges into SPR IDs.

## Important counterexample: Item 100 / KIDX 2

Item ThingType 100 has a 16-entry low-KIDX vector (KIDX 1..16). KIDX 2 is the only unresolved target in the low-KIDX target audit. Its decoded KDAT pointer is offset 4, inside the outer KDAT header, and there is no matching object segment. This remains a separate unresolved runtime case; it must not be "fixed" by treating KDAT record ordinal 2 as KIDX object index 2.

The low/high namespace split is essential: a numeric KIDX must be resolved through its namespace-specific mapping, never equated directly with a native sprite ID or KDAT record ordinal.

## Next experiment

Use the existing UIItem resolver capture procedure on Item ThingType 4285 (or another ordinary UI surface that displays it). Preserve the JSONL and verify a context-valid resolver result for category Item, ThingType ID 4285, reference_index 10, KIDX 195849, A/B=(14,14). Capture the returned image pointer, dimensions, pixel-vector validity, cache state, and fallback/seek details. Compare the returned pixels with the decoded shard-27 ordinal-0 record.

For the low namespace, separately capture Item ThingType 100 and compare KIDX 1, 2, and 3 so the anomalous pointer is not conflated with the normal KDAT-object path.

## Reproduction sources

- `Saidas/pxg_kidx_offset4_shared_sentinel_audit_20261225.md` (corrected namespace split; Item 4285/KIDX 195849 and native sprite ID 195821).
- `Saidas/pxg_low_kidx_target_resolution_audit_20261225.md` (low-KIDX target resolution and Item 100/KIDX 2).
- `Saidas/pxg_item100_kdat_record2_interval_audit_20261225.md` (Item 100 parser interval versus physical KDAT record 2).
- `Saidas/pxg_uiitem_item100_resolver_capture_procedure_20261225.md` (existing runtime capture hooks and procedure).
- `pxg_build_kidx_to_native_sprite_map.py` (KIDX -> shard/ordinal -> native sprite ID).
- `pxg_capture_thingtypes_getter.py` (read-only native frame-vector and resolver capture).

No production SPR or DAT asset was modified.
