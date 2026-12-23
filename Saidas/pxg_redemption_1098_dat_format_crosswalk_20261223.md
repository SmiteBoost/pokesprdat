# PXG KDAT to OTClient Redemption 10.98 DAT crosswalk

Date: 2026-12-23

## Purpose

This report defines the output-side 10.98 DAT contract and compares it with the **corrected physical-boundary KDAT candidate scan**. It does not claim that PXG ThingType client IDs, categories or all extension data have been decoded.

Pinned reference source:
- https://github.com/opentibiabr/otclient/blob/bce8cd213cf2e309137f3be5d4431a562626971c/modules/game_features/features.lua
- https://github.com/opentibiabr/otclient/blob/bce8cd213cf2e309137f3be5d4431a562626971c/src/client/thingtype.cpp
- https://github.com/opentibiabr/otclient/blob/bce8cd213cf2e309137f3be5d4431a562626971c/src/client/thingtypemanager.cpp
- https://github.com/opentibiabr/otclient/blob/bce8cd213cf2e309137f3be5d4431a562626971c/src/client/animator.cpp

## Confirmed target features for client/protocol 1098

The upstream feature table enables:
- `GameSpritesU32` from version 960.
- `GameEnhancedAnimations` from version 1050.
- `GameIdleAnimations` from version 1057.

All three are therefore enabled by the version table at 1098. The SPR reader also has a separate `GameSpritesAlphaChannel` feature (feature ID 56 in `src/client/const.h`); it must be explicitly enabled or patched in the target build for PXG RGBA pixels to retain partial alpha. It is not safe to assume the version feature table alone enables alpha.

## Standard ThingType DAT read/write contract

1. DAT header: U32 signature, then four U16 category counts (each stored as category-vector size minus one).
2. Category order is Item (0), Creature (1), Effect (2), Missile (3). Item IDs start at 100; the other categories start at 1.
3. Each ThingType begins with attribute bytes terminated by `ThingLastAttr = 255`.
4. For 10.10+ (including 10.98), serialized attribute ID 16 is No Movement Animation, 35 is Default Action, 254 is Usable; other serialized values greater than 16 are decremented by one by the reader.
5. For creatures with `GameIdleAnimations`, a U8 frame-group count precedes the groups. Each group starts with a frame-group type byte.
6. Each frame group stores width, height, optional realSize when either dimension exceeds one, layers, patternX, patternY, patternZ and animation phase count.
7. With `GameEnhancedAnimations`, an Animator descriptor follows a phase count greater than one.
8. Sprite-reference count is exactly width × height × layers × patternX × patternY × patternZ × phases.
9. With `GameSpritesU32`, every sprite reference is a U32.

Legacy Animator serialization is:
- U8 async flag (0 asynchronous, 1 synchronous),
- signed 32-bit loop count,
- signed 8-bit starting phase,
- U32 minimum and U32 maximum duration for every phase.

The ThingType sprite index order makes tile X (`w`) the fastest-changing index, then tile Y (`h`), layer, patterns and phase. The rendering code places tile (w,h) at `(thingWidth - w - 1, thingHeight - h - 1)`, so reference order starts at the bottom-right tile and proceeds leftward, then upward.

## Corrected physical-boundary KDAT candidate scan

**Important: the previous section in this report used a flawed global-next-pointer scan. Its 43,321 groups, 113,646 references and 41,612 gaps are superseded and must not be used.** The corrected scanner reads `Saidas/pxg_kdat_object_segments.csv` and bounds every KIDX object within its own physical KDAT record.

Corrected totals:
- KDAT length: **5,702,099 bytes**
- Physical object segments: **2,966**
- Segments containing accepted candidate groups: **1,188**
- Accepted `FF FF` candidate groups: **21,194**
- Accepted 8-byte KIDX/A/B reference rows: **55,258**
- Candidates rejected because of an unmapped KIDX: **6,050**
- Candidates rejected because of zero/oversized cardinality: **9,690**
- Exact inter-group gaps: **20,006**
- Complete non-empty 10.98 attribute-only gaps: **9,302**
- Gaps with standard attribute prefixes followed by opaque PXG data: **9,747**
- Non-empty gaps without a recognized attribute prefix: **1,330**

Use `py pxg_export_corrected_kdat_sprite_refs.py` to regenerate the corrected group/ref manifests.

## KIDX and output sprite IDs

The first four bytes of every accepted 8-byte KDAT reference are a sprite KIDX index. The remaining U16 A and U16 B values are PXG-specific fields. The KIDX number is **not** a native sprite ID.

The committed KIDX-to-native-parent map resolves each KIDX to an outer SPR parent using `(shard, ordinal)`; the one-based native ID is:
`1 + sum(previous shard outer-record counts) + ordinal`.

Within the corrected candidate groups:
- Distinct KIDX indices used: **37,925**
- Distinct outer parents used: **29,613**
- Computed native parent IDs used: **29,613**

The new partial Redemption SPR builder creates a separate output-ID crosswalk; final DAT references must use those newly assigned 32×32 tile sprite IDs, not the PXG native parent IDs.

## Tile expansion and A/B limitations

Using parent dimensions:
- Unique parent tile cells when each referenced outer parent is tiled once: **68,906**
- Sum of per-reference individual tile cells: **126,802**
- DAT slots if each group is padded to its maximum parent tile grid: **172,697**
- Groups with mixed parent tile-grid sizes: **1,107**
- Largest padded group: **3,136** references
- Groups exceeding the 4,096 ThingType reference limit in this numeric model: **0**

This is only numerical feasibility. It does not validate how to crop/align a parent image or what A/B mean.

A corrected test against simple padding to the next 32×32 grid found:
- A/B both match that padding: **12,904 / 55,258 (23.35%)**.
- **11,976** matches are trivial 32×32 / A=0 / B=0.
- For non-32×32 parent images, only **928 / 40,409 (2.30%)** match.
- A simple centered-offset formula also fails to explain most non-32×32 references.

Therefore A/B must remain raw in sidecar data. Do not silently map them to crop coordinates, tile padding or DAT sprite IDs.

## What this changes

- The DAT output contract is constrained: U32 sprite IDs, 10.98 attribute remapping, enhanced animation serialization and explicit creature frame-group count/type.
- The corrected KDAT candidate group scan is a useful partial parser for group descriptors and sprite references, but it is not a complete ThingType parser. It has not decoded object-to-client-ID/category mapping, all PXG extension/nested data, frame-group metadata or animation descriptors.
- The corrected sprite exporter and partial SPR builder can generate candidate output sprite IDs with a native-parent crosswalk, but source tiling alignment is still provisional and A/B is unresolved.
- The partial SPR does not create a valid matching DAT. Do not claim the final pair has been generated until both files load in Redemption with representative objects validated.

## Next technical steps

1. Decode the KDAT resource/object to final ThingType client ID and category mapping.
2. Parse the bytes between candidate groups into typed attribute records and recover group count/type and other object-level metadata.
3. Decode the PXG-specific A/B and 0x00A4 animation data.
4. Validate variable-size parent crop/alignment against native-rendered examples, then finalize DAT references from the partial SPR tile crosswalk.
5. Build a DAT writer for a few hand-validated items/creatures and load it in Redemption 1098 before scaling to all objects.

No final `things.dat` or validated complete `things.spr` + `things.dat` pair is claimed by this crosswalk.
