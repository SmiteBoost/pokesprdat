# PXG const.klua enum extraction

Date: 2026-12-23

## Decryption and bytecode verification

The generic Salsa20/8 resource transform was applied to `assets/modules/gamelib/const.klua`. Its 8-byte size/Adler envelope validated. The body is LuaJIT bytecode v2.1 (`1B 4C 4A 02`) with one initializer prototype.

The two tables below were recovered from literal KGC table constants. In each case, the bytecode performs a `TDUP` of the literal table immediately before a `GSET` to the named global. The global-to-table relationship is therefore verified from code operands, not guessed from proximity of string constants.

## Extended AttributesIds

| Attribute | PXG ID |
|---|---:|
| AttachmentDevice | 2 |
| Opacity | 1 |
| HookSide | 83 |
| DisplacementY | 58 |
| DisplacementX | 57 |
| Mask | 45 |
| Visual | 44 |

Bytecode assignment: `TDUP` pc 1105 -> KGC table 54, then `GSET AttributesIds` pc 1106. The table has 0 array entries and 7 string-keyed hash pairs.

The IDs identify the extended attributes consumed by PXG's Lua item module. They are **not yet proven** to be standalone KDAT wire tags or the standard 10.98 serialized attribute IDs. The byte sequences that carry these properties in KDAT still need to be mapped.

## ThingCategory

| Category | PXG enum |
|---|---:|
| Item | 0 |
| Creature | 1 |
| Effect | 2 |
| Missile | 3 |
| Invalid | 4 |

Bytecode assignment: `TDUP` pc 0 -> KGC table 645, then `GSET ThingCategory` pc 1. The table has 0 array entries and 5 string-keyed hash pairs.

The four valid values match the Redemption category order used by the tested DAT writer: Item=0, Creature=1, Effect=2, Missile=3. Invalid=4 is a sentinel, not a record vector. This provides the source enum but does not classify individual KDAT objects.

## Reproduction

```powershell
py pxg_extract_const_enums.py
```

## Outputs

- `Saidas/pxg_extended_attribute_ids_20261223.csv`
- `Saidas/pxg_thing_category_ids_20261223.csv`
- `Saidas/pxg_const_enum_summary_20261223.json`

## Remaining mapping work

The enums do not assign a ThingCategory to each object. Next, correlate KDAT object/group records and the decoded client-ID map with this category enum. Do not infer categories from the enum ordering alone.
