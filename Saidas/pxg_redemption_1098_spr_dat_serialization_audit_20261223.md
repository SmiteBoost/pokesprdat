# Redemption 10.98 SPR/DAT serialization and tile-order audit

Date: 2026-12-23

## Scope

This audit pins the target serialization rules to upstream OTClient source at commit
`bce8cd213cf2e309137f3be5d4431a562626971c`. It is a format reference for the PXG conversion pipeline, not a claim that PXG ThingType IDs or placements are already decoded.

Source:
- https://github.com/opentibiabr/otclient/blob/bce8cd213cf2e309137f3be5d4431a562626971c/src/client/spritemanager.cpp
- https://github.com/opentibiabr/otclient/blob/bce8cd213cf2e309137f3be5d4431a562626971c/src/client/thingtypemanager.cpp
- https://github.com/opentibiabr/otclient/blob/bce8cd213cf2e309137f3be5d4431a562626971c/src/client/thingtype.cpp
- https://github.com/opentibiabr/otclient/blob/bce8cd213cf2e309137f3be5d4431a562626971c/src/client/animator.cpp
- https://github.com/opentibiabr/otclient/blob/bce8cd213cf2e309137f3be5d4431a562626971c/src/client/const.h

## 1. SPR v10.98 with U32 IDs and alpha

The source exposes feature identifiers:
- `GameSpritesU32 = 18`
- `GameSpritesAlphaChannel = 56`
- `GameEnhancedAnimations = 59`

When `GameSpritesU32` is enabled, the regular SPR reader consumes:
1. U32 signature.
2. U32 sprite count.
3. U32 absolute file offset per 1-based sprite ID.

An offset of zero means the sprite is blank/absent. A nonzero offset points to:
1. 3-byte RGB color key (the regular reader skips it).
2. U16 pixel-data byte length.
3. RLE pixel data.

The RLE is a sequence of little-endian pairs:
- U16 transparent-pixel count
- U16 colored-pixel count
- followed by the colored run's pixel bytes.

With `GameSpritesAlphaChannel`, each colored pixel is RGBA (4 bytes); without it, RGB (3 bytes) is read and alpha is forced to 255. The PXG outer parent records decompress to RGBA and contain partial alpha, so the target build must enable `GameSpritesAlphaChannel` or be patched to enable feature 56. RGB-only export is lossy.

The regular ThingType sprite size used by this legacy path is 32x32. A writer must ensure each RLE record decodes to exactly 1,024 pixels (4,096 RGBA bytes).

## 2. ThingType DAT header and category ordering

The target DAT reader consumes:
1. U32 data signature/content revision.
2. Four U16 category counts, each stored as `category_vector.size() - 1`.
3. ThingTypes in category order:
   - item (category 0), IDs start at 100;
   - creature (category 1), IDs start at 1;
   - effect (category 2), IDs start at 1;
   - missile (category 3), IDs start at 1.

The category enum has `ThingLastCategory = 4`. The ThingType attribute stream ends with U8 `ThingLastAttr = 255` (0xFF).

For client version 10.10+, the reader applies the documented serialized-attribute remapping:
- serialized 16 is `NoMoveAnimation`;
- serialized 35 is `DefaultAction`;
- serialized 254 is `Usable`;
- other serialized values above 16 are decremented by one.

The current PXG gap audit has already identified standard 10.98 attribute-only prefixes and prefixes followed by opaque PXG extensions. It has not established which KDAT object/group is a final ThingType ID or category.

## 3. ThingType frame-group and sprite reference serialization

For the regular 10.98 path, one ThingType group serializes:
- U8 width
- U8 height
- U8 realSize only when width > 1 or height > 1
- U8 layers
- U8 patternX
- U8 patternY
- U8 patternZ
- U8 animation phases
- optional Animator when the target build's `GameEnhancedAnimations` feature is enabled and phases > 1
- U32 sprite ID per sprite reference when `GameSpritesU32` is enabled.

The sprite-reference count is:
`width * height * layers * patternX * patternY * patternZ * phases`.
The target code rejects a ThingType with more than 4,096 references.

The ThingType index order is:
`((((((phase * patternZ + z) * patternY + y) * patternX + x) * layers + layer) * height + h) * width + w)`.
Thus `w` (tile x) is the fastest-changing index, then `h` (tile y), then layer, patterns, and phase.

The rendering/export code positions each tile at:
`(thingWidth - w - 1, thingHeight - h - 1)`.
Therefore the array starts at the bottom-right tile and iterates leftwards, then upwards. This order must be respected when producing reference arrays and crop IDs.

## 4. Animator format

The legacy Animator serialization is:
- U8 async flag (0 = async, 1 = synchronous)
- 32-bit loop count
- signed 8-bit start phase
- for each phase: U32 minimum duration and U32 maximum duration.

This is directly read/written by `Animator::unserialize` / `Animator::serialize`. PXG's 0x00A4 six-byte tail is not this layout; its semantics remain pending.

## 5. A/B placement hypothesis test — not confirmed

Using the corrected physical KDAT scanner, all **55,258** accepted KIDX/A/B reference rows were tested against the simple padding hypothesis:

`padX = (32 - (parentWidth % 32)) % 32`
`padY = (32 - (parentHeight % 32)) % 32`

Results:
- Exact `A == padX && B == padY`: **12,904 / 55,258 (23.35%)**.
- Of those matches, **11,976** are the trivial 32x32 / A=0 / B=0 case.
- For non-32x32 parents: **928 / 40,409 (2.30%)** exact matches.

The swapped pair also occurs often because of the same 32x32 / zero-offset baseline; it does not establish a transposed padding convention. Other simple center-offset candidates also fail to explain most non-32x32 references. For example, `A=floor((32-width)/2)` and `B=floor((32-height)/2)` match only 6,619 / 40,409 non-32x32 references (16.38%).

Conclusion: do not map A/B directly to tile padding or crop offsets. Keep the original values unchanged in the reference manifest until runtime/render evidence establishes their role.

## 6. What is still required for a final pair

A final `things.spr` + `things.dat` pair still requires:
1. KDAT object/group to ThingType client ID and category mapping.
2. PXG group extensions and nested records to be decoded.
3. Variable-size RGBA parent crop/alignment order validated against native rendering.
4. A/B semantics resolved and represented in the generated tile/reference layout.
5. 0x00A4 metadata converted into the legacy Animator layout, where applicable.
6. Full SPR and DAT outputs loaded in Redemption with representative things, outfits, effects and animations verified.

The corrected KDAT tile-grid count of 68,906 cells remains a numeric feasibility estimate only. No final SPR/DAT pair is claimed by this report.
