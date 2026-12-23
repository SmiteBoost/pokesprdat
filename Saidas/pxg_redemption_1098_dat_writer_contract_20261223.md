# Redemption 10.98 DAT writer contract and self-test

Date: 2026-12-23

## Purpose

Added `pxg_write_redemption_1098_dat.py` as a standalone, deterministic writer and round-trip structural validator for the target Redemption 10.98 DAT layout.

The writer consumes a normalized JSON manifest. It does not infer PXG ThingType IDs, categories, object boundaries, or sprite placements. IDs must be supplied explicitly and contiguous within each category; sparse IDs are rejected rather than filled with fabricated records.

## Reader contract implemented

The layout is based on the pinned OTClient source revision `bce8cd213cf2e309137f3be5d4431a562626971c`:

- `ThingTypeManager::loadDat`: U32 signature, then four U16 category maximum IDs (items, creatures, effects, missiles); item records begin at ID 100 and other categories at ID 1.
- `ThingType::unserialize`: each ThingType's U8 attributes terminate with `ThingLastAttr=255`; item/effect/missile types have one frame group, while creature types use a U8 group count when `GameIdleAnimations` is enabled.
- Creature frame-group type values are Default/Idle=0, Moving=1, Initial=2.
- Each group stores width, height, optional realSize for multi-tile sprites, layers, patternX, patternY, patternZ and animation phases.
- With `GameEnhancedAnimations`, groups with more than one phase carry Animator fields: U8 async flag, signed I32 loop count, signed I8 start phase, then U32 min/max duration per phase.
- Sprite references are U32 with `GameSpritesU32`; the reader rejects more than 4,096 references per ThingType.

Pinned source references:
- [thingtypemanager.cpp, loadDat/saveDat](https://github.com/opentibiabr/otclient/blob/bce8cd213cf2e309137f3be5d4431a562626971c/src/client/thingtypemanager.cpp#L92-L119)
- [thingtype.cpp, attribute and frame-group reader](https://github.com/opentibiabr/otclient/blob/bce8cd213cf2e309137f3be5d4431a562626971c/src/client/thingtype.cpp#L493-L681)
- [animator.cpp, read/write contract](https://github.com/opentibiabr/otclient/blob/bce8cd213cf2e309137f3be5d4431a562626971c/src/client/animator.cpp#L63-L95)
- [const.h, frame-group and category enums](https://github.com/opentibiabr/otclient/blob/bce8cd213cf2e309137f3be5d4431a562626971c/src/client/const.h#L1152-L1237)

## Attribute payload handling

Payload lengths follow the actual `ThingType::unserialize` switch rather than assuming the editor's `serialize` implementation is symmetric:

- Fixed U16: serialized IDs 0 (Ground), 8 (Writable), 9 (WritableOnce), 26 (Elevation), 29 (MinimapColor), 30 (LensHelp), 33 (Cloth), 35 (DefaultAction).
- Two U16: serialized IDs 22 (Light) and 25 (Displacement).
- Variable: serialized ID 34 (Market), including its three U16 fields, length-prefixed name, vocation and level.
- No payload: ordinary flag attributes plus 101 (Opacity), 253 (FloorChange wire value) and 254 (Usable).

The `Usable` detail is intentional: in the pinned target reader, raw 254 is remapped to `ThingAttrUsable`, but the `unserialize` payload switch has no `ThingAttrUsable` case. The editor-side `ThingType::serialize` writes a U16 for Usable, so it is not used as the parser contract.

## Self-test result

Local compile and self-test passed on 2026-12-23:

- Golden fixture: **136 bytes**, SHA-256 `4ec5862456c8590f5d98c93a2b3b854452d023b21f481b4c40819dbf7fb7426b`.
- Fixture includes item ID 100, creature ID 1, default and moving frame groups, a two-phase Animator, and U32 references.
- Round-trip validator parsed 2 ThingTypes and 18 sprite references with zero trailing bytes.
- Negative tests reject non-contiguous IDs and a sprite-reference count mismatch.
- Additional positive tests cover FrameGroupInitial=2, serialized Opacity=101 and Usable=254.

The Python syntax workflow now compiles the writer and runs `--self-test` on each push.

Reproduce from the repository root:

```powershell
py -m py_compile pxg_write_redemption_1098_dat.py
py pxg_write_redemption_1098_dat.py --self-test
```

## Important blocker: no PXG DAT is claimed

This commit completes a reusable DAT serialization layer only. It does **not** generate a matching PXG `things.dat`. The required source mapping from KDAT objects to final ThingType client IDs and categories (Item/Creature/Effect/Missile), plus reliable per-category ordering and frame-group semantics, remains unresolved.

In particular, `Saidas/pxg_kdat_object_clientid_candidate_20261223.csv` is explicitly a candidate numeric join and is not a proven ThingType/category mapping. Do not feed that CSV directly into this writer as a production manifest.
