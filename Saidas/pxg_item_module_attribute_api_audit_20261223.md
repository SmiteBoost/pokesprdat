# item.klua extended item API surface audit

Date: 2026-12-23

## Source and validation path

Source module: `assets/modules/gamelib/item.klua`.

The file is a generic K-prefixed resource. The same basename-derived Salsa20/8 transform and 8-byte size/Adler envelope used by the other `.klua` resources applies to this module. The decoded body is LuaJIT v2 bytecode, not plaintext Lua source.

The module contains string constants for the following attribute-related API names:

- `setVisualId`
- `getVisual`
- `setOpacity`
- `getAttrOpacity`
- `hasAttr`
- `getAttrNumber`
- `hasAttachmentDevice`
- `onSetExtended`
- `ignoredAttributes`

These names are useful evidence of how the Lua item layer accesses extended attributes and exposes callback/ignore handling.

## Relation to const.klua

The independent literal tables recovered from `const.klua` define:

| Attribute | AttributesIds |
|---|---:|
| Opacity | 1 |
| AttachmentDevice | 2 |
| Visual | 44 |
| Mask | 45 |
| DisplacementX | 57 |
| DisplacementY | 58 |
| HookSide | 83 |

The API names in `item.klua` are consistent with a Lua-facing extension-property layer. In particular, the presence of `onSetExtended` and `ignoredAttributes` suggests that some properties are handled through custom extension callbacks and that a subset is excluded from ordinary generic attribute processing.

## What this does not prove

This does not establish that the numeric `AttributesIds` values are literal KDAT wire tags, nor does it identify the exact byte layout or payload length of any extension field. A matching number in a KDAT gap remains a candidate until a structured field grammar and a native/Lua consumer are connected.

The correct next test is to parse the standard 10.98 attribute prefix in each physical KDAT gap, then study the remaining bytes around tags `0x0067`, `0x0086`, `0x0090`, and `0x00A4`. The new `pxg_audit_kdat_extended_attribute_ids.py` performs that physically bounded candidate scan and records object IDs, labels, tag proximity, and hex context.

## Reproduction

```powershell
py pxg_audit_item_module_semantics.py
```

The script decrypts the module, validates its envelope, parses LuaJIT prototypes, and reports relevant string constants plus literal global tables created by adjacent `TDUP` / `GSET` instructions.
