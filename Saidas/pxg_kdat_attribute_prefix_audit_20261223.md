# KDAT ThingType attribute-prefix decoding audit

Date: 2026-12-23

## Result with corrected physical segment boundaries

Using 20,006 exact inter-group gaps plus 1,188 first-group prefixes, and the 10.10+/10.98 ThingType attribute mapping from upstream OTClient:

- Accepted group-gap rows: **21,194**
- Empty gaps: **815**
- Non-empty gaps: **20,379**
- Complete non-empty standard attribute-only gaps: **9,302**
- Gaps with recognized standard attributes followed by opaque PXG extension/nested data: **9,747**
- Non-empty gaps without a recognized leading standard attribute: **1,330**
- Truncated/odd typed payloads: **69**
- Rows with repeated recognized attributes: **133** (retained; the upstream parser does not reject duplicates)

Serialized attribute IDs use the 10.10+/10.98 remapping:
- serialized 16 maps to internal NoMoveAnimation;
- serialized 35 maps to internal DefaultAction;
- serialized 254 maps to internal Usable;
- all other serialized values above 16 are decremented by one.

## Most frequent decoded attributes

Counts across the 9,302 complete non-empty attribute-only gaps:

| Attribute | Occurrences |
|---|---:|
| BlockProjectile | 7,870 |
| MinimapColor | 3,229 |
| Ground | 2,446 |
| FullGround | 2,195 |
| GroundBorder | 2,119 |
| NotMoveable | 1,754 |
| Pickupable | 1,163 |
| NoMoveAnimation | 973 |
| Elevation | 838 |
| OnBottom | 651 |
| Stackable | 600 |
| Displacement | 459 |
| NotPathable | 434 |
| MultiUse | 333 |
| Look | 301 |
| OnTop | 174 |
| Translucent | 89 |
| Light | 79 |
| Hangable | 75 |
| WritableOnce | 49 |
| Container | 37 |
| ForceUse | 28 |
| Rotateable | 8 |
| Splash | 5 |
| HookSouth | 4 |
| Writable | 1 |
| NotWalkable | 1 |

## Most frequent complete attribute sequences

| Sequence | Count |
|---|---:|
| Ground=100 + BlockProjectile + MinimapColor=129 + FullGround | 1,909 |
| GroundBorder + BlockProjectile | 1,495 |
| BlockProjectile | 706 |
| NotMoveable + BlockProjectile | 670 |
| Stackable + Pickupable | 350 |
| Pickupable | 335 |
| GroundBorder + BlockProjectile + MinimapColor=129 | 211 |
| Stackable + MultiUse + Pickupable | 207 |
| BlockProjectile + Displacement=(8,8) | 206 |
| NotMoveable + BlockProjectile + NoMoveAnimation | 196 |
| GroundBorder + BlockProjectile + Look | 165 |
| BlockProjectile + NoMoveAnimation + Elevation=8 | 124 |
| OnBottom + NotMoveable + BlockProjectile + NotPathable + NoMoveAnimation + MinimapColor=186 | 116 |
| GroundBorder + BlockProjectile + Elevation=5 | 114 |
| NotMoveable + BlockProjectile + NotPathable + NoMoveAnimation | 113 |
| BlockProjectile + Elevation=8 | 102 |
| MultiUse + Pickupable | 90 |
| Hangable | 75 |
| Ground=100 + BlockProjectile + MinimapColor=129 | 73 |
| OnTop + BlockProjectile | 71 |

## Example decoded records

| KDAT gap bytes | 10.98 interpretation |
|---|---|
| `00 00 64 00 0e 00 1d 00 81 00 1f 00` | Ground speed 100; BlockProjectile; MinimapColor 129; FullGround |
| `01 00 0e 00` | GroundBorder; BlockProjectile |
| `05 00 11 00` | Stackable; Pickupable |
| `05 00 07 00 11 00` | Stackable; MultiUse; Pickupable |
| `0d 00 0e 00 0f 00 10 00` | NotMoveable; BlockProjectile; NotPathable; NoMoveAnimation |
| `0e 00 19 00 08 00 08 00` | BlockProjectile; Displacement (8,8) |

## 10.98 source cross-check

Upstream OTClient src/client/const.h defines ThingAttrGround=0, GroundBorder=1, NotMoveable=13, BlockProjectile=14, NotPathable=15, Pickupable=16, Light=21, Displacement=24, Elevation=25, MinimapColor=28 and FullGround=30.

ThingType::unserialize in src/client/thingtype.cpp applies the 10.10+ attribute remapping and reads U16 payloads for Ground, Writable, WritableOnce, Elevation, MinimapColor, Cloth, LensHelp and DefaultAction; two U16s for Light and Displacement; and a structured Market value.

This confirms actual standard DAT attributes are embedded in many KDAT gaps. The values are not yet linked to a proven client ThingType ID.

## PXG extensions remain opaque

After recognized attribute prefixes, common non-standard markers include 0x0067, 0x0086, 0x0090, 0x00A4 and 0xFFFF. Marker 0x0090 accompanies category-like labels such as Furnitures, Toys, Addons and Pokemon. Marker 0x00A4 has a strong correlation with multi-phase groups. These bytes are preserved raw, not emitted as standard ThingType attributes.

## Interpretation limits

This confirms the presence of standard 10.98 attribute substreams but does not establish whether every accepted FF FF block is a complete ThingType, which client item/outfit/effect/missile ID it belongs to, or how PXG extension records map to the final DAT structure. A complete DAT writer still needs these mappings and validated sprite placement.

## Reproduction

```powershell
py pxg_audit_kdat_true_intergroup_gaps.py
py pxg_decode_kdat_attribute_prefixes.py
```

Outputs:
- `Saidas/pxg_kdat_attribute_prefixes_20261223.csv`
- `Saidas/pxg_kdat_attribute_prefix_summary_20261223.csv`
