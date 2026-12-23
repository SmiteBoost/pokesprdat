# Cross-check of const.klua AttributesIds against physical KDAT residuals

Date: 2026-12-23

## Input invariants

- Decrypted KDAT bytes: **5,702,099**
- Physical segments: **2,966**
- Valid sprite KIDX mappings: **291,937**
- Accepted FF FF groups: **21,194**
- Accepted KIDX/A/B reference slots: **55,258**
- Segments with accepted groups: **1,188**

These counts match the corrected physical-segment scan. Each gap is bounded by group end and the next accepted group marker inside the same physical KDAT segment.

## Prefix versus residual

- Non-empty gaps: **20,379**
- Empty gaps: **815**
- Bytes consumed by recognized standard attribute prefixes: **127,174**
- Residual bytes after the recognized prefix: **1,168,155**
- Gaps with non-empty residual: **11,077**
- Stops at structured Market attribute: **1**

The parser recognizes scalar wire IDs 0..35 and 254 with their known 10.98 payload widths; it deliberately stops at wire ID 34 (structured Market) rather than guessing that grammar.

## Candidate Lua enum byte patterns in the residual

| Lua AttributesIds name | ID | Residual U8 matches | Residual U16LE matches | Objects with U16LE match |
|---|---:|---:|---:|---:|
| Opacity | 1 | 100,008 | 27,161 | 699 |
| AttachmentDevice | 2 | 56,657 | 38,398 | 571 |
| Visual | 44 | 1,515 | 638 | 48 |
| Mask | 45 | 1,227 | 441 | 43 |
| DisplacementX | 57 | 863 | 251 | 23 |
| DisplacementY | 58 | 1,157 | 372 | 22 |
| HookSide | 83 | 970 | 126 | 17 |

### Context samples

#### Opacity (1)
- Tags within 8 bytes: 0xa4:2686, 0x86:435, 0x90:320, 0x67:259
- Object 3, record 3, label `Addons | Addons`, gap+0x3d: `01 01 52 00 00 00 01 00 00 00 11 00 67 00 ff ff 01 01`
- Object 3, record 3, label `Addons | Addons`, gap+0x52: `01 01 53 00 00 00 01 00 00 00 11 00 86 00 ff ff 01 01`
- Object 5, record 5, label `reset | Reset`, gap+0x77: `04 00 79 00 00 00 01 00 02 00 05 00 07 00 11 00 19 00`
- Object 5, record 5, label `reset | Reset`, gap+0x8f: `06 00 74 00 10 00 01 00 05 00 72 65 73 65 74 05 00 52`
- Object 13, record 13, label `Addons | Addons`, gap+0x15: `01 01 05 8c 02 00 01 00 1c 00 05 00 11 00`

#### AttachmentDevice (2)
- Tags within 8 bytes: 0x67:937, 0xa4:809, 0x90:468, 0x86:454
- Object 3, record 3, label `Addons | Addons`, gap+0x80: `01 01 55 00 00 00 02 00 06 00 05 00 11 00 ff ff 01 01`
- Object 3, record 3, label `Addons | Addons`, gap+0x13: `01 01 01 01 7d 81 02 00 18 00 1f 00 11 00 67 00`
- Object 3, record 3, label `Addons | Addons`, gap+0x28: `01 01 01 01 62 83 02 00 03 00 15 00 11 00 67 00`
- Object 5, record 5, label `reset | Reset`, gap+0x3a: `04 00 76 00 00 00 02 00 02 00 75 00 00 00 04 00 04 00`
- Object 5, record 5, label `reset | Reset`, gap+0x3c: `76 00 00 00 02 00 02 00 75 00 00 00 04 00 04 00 0e 00`

#### Visual (44)
- Tags within 8 bytes: 0x90:9, 0xa4:7, 0x86:6, 0x67:3
- Object 28, record 28, label ``, gap+0x2a: `02 87 02 00 28 00 2c 00 03 87 02 00 24 00 2b 00 04 87`
- Object 81, record 81, label `items/fired | items/fired | Bags | Bags | Furnitures | Furnitures | Utilities`, gap+0x133: `0e b9 02 00 23 00 2c 00 0f b9 02 00 23 00 2b 00 10 b9`
- Object 169, record 169, label `items/gazerd | items/jumpfishd`, gap+0x54: `15 00 97 1d 00 00 2c 00 27 00 00 00 00 00 00 00 00 00`
- Object 169, record 169, label `items/gazerd | items/jumpfishd`, gap+0x129: `15 00 97 1d 00 00 2c 00 27 00 01 00 0e 00 86 00`
- Object 240, record 240, label ``, gap+0xd: `00 03 00 94 00 bb 2c 00 00`

#### Mask (45)
- Tags within 8 bytes: 0xa4:28, 0x67:9, 0x90:2, 0x86:2
- Object 169, record 169, label `items/gazerd | items/jumpfishd`, gap+0xac: `00 00 98 1d 00 00 2d 00 32 00 0d 00 0e 00 19 00 08 00`
- Object 169, record 169, label `items/gazerd | items/jumpfishd`, gap+0x101: `00 00 98 1d 00 00 2d 00 32 00 93 1d 00 00 1c 00 18 00`
- Object 226, record 225, label ``, gap+0x7: `00 03 00 01 00 9d 2d 00 00 02 00 01 00 9d 2d 00 00 02`
- Object 226, record 225, label ``, gap+0xf: `00 02 00 01 00 9d 2d 00 00 02 00 01 00 9e 2d 00 00 00`
- Object 226, record 225, label ``, gap+0x17: `00 02 00 01 00 9e 2d 00 00 00 00 01 00 9f 2d 00 00 01`

#### DisplacementX (57)
- Tags within 8 bytes: 0xa4:9, 0x67:2, 0x90:1
- Object 296, record 296, label `items/clonetubed | items/clonetubed | items/clonetubed | items/clonetubed | Addons | Addons | Addons | Addons`, gap+0x12: `01 01 01 01 01 05 39 00 00 19 00 1d 00 04 00 06 00 0e`
- Object 296, record 296, label `items/clonetubed | items/clonetubed | items/clonetubed | items/clonetubed | Addons | Addons | Addons | Addons`, gap+0x18: `01 01 01 01 01 10 39 00 00 0c 00 17 00 00 00 64 00 0e`
- Object 631, record 631, label ``, gap+0x14: `01 01 01 01 01 4e 39 00 00 1d 00 01 00 02 00 0d 00 0e`
- Object 1166, record 1166, label `Outfits | Bags`, gap+0x49: `09 47 03 00 00 00 39 00 0a 47 03 00 00 00 3b 00 0b 47`
- Object 1166, record 1166, label `Outfits | Bags`, gap+0x162: `00 00 1d 47 03 00 39 00 00 00 1e 47 03 00 3b 00 00 00`

#### DisplacementY (58)
- Tags within 8 bytes: 0x86:2, 0xa4:2, 0x67:1
- Object 664, record 664, label `Foods | Foods | Foods | Foods | Foods | Foods | Foods | Furnitures | Furnitures | Furnitures | Furnitures | Furnitures | Furnitures | Furnitures | Furnitures | Addons`, gap+0x1a: `00 00 00 00 00 98 3a 00 00 00 00 00 00 00 00`
- Object 1201, record 1201, label `halloweenEvent] | halloweenEvent] | halloweenEvent] | halloweenEvent] | halloweenEvent] | halloweenEvent] | halloweenEvent] | Addons | Poke Balls | Pokemon | Pokemon | Pokemon | Pokemon | Addons | Foods | Foods | Foods | Foods | Foods | Foods | Foods | Foods`, gap+0x55: `00 00 00 00 00 00 3a 00 00 00 00 00 00 00 00 00 8c 00`
- Object 1334, record 1334, label ``, gap+0x190: `20 00 53 01 04 00 3a 00 21 00 54 01 04 00 3b 00 22 00`
- Object 1334, record 1334, label ``, gap+0x58e: `20 00 b4 01 04 00 3a 00 21 00 b5 01 04 00 3b 00 22 00`
- Object 1535, record 1535, label ``, gap+0x1e7: `01 04 3e 19 01 00 3a 00 1e 00 17 94 03 00 22 00 29 00`

#### HookSide (83)
- Tags within 8 bytes: 0x86:6, 0xa4:4
- Object 3, record 3, label `Addons | Addons`, gap+0x4e: `01 01 01 01 01 01 53 00 00 00 01 00 00 00 11 00 86 00`
- Object 302, record 302, label `Items`, gap+0x343: `33 d2 02 00 49 00 53 00 34 d2 02 00 68 00 66 00 35 d2`
- Object 302, record 302, label `Items`, gap+0x44a: `50 00 3e d2 02 00 53 00 49 00 3f d2 02 00 66 00 68 00`
- Object 428, record 428, label `Utilities | Items | Items`, gap+0x6: `00 06 00 06 00 36 53 00 00 06 00 06 00 37 53 00 00 06`
- Object 428, record 428, label `Utilities | Items | Items`, gap+0xe: `00 06 00 06 00 37 53 00 00 06 00 06 00 38 53 00 00 06`

## Most frequent residual U16LE values

- 0x0000 (0): 171,339
- 0x0101 (257): 54,265
- 0x0002 (2): 38,398
- 0x0001 (1): 27,161
- 0x0003 (3): 25,288
- 0xffff (65535): 15,579
- 0x0004 (4): 12,384
- 0xff00 (65280): 12,152
- 0x0e00 (3584): 11,630
- 0x000e (14): 11,412
- 0x0100 (256): 10,727
- 0x0d00 (3328): 9,819
- 0x000d (13): 9,469
- 0x0102 (258): 9,120
- 0x02ff (767): 8,559
- 0x1d00 (7424): 8,138
- 0x001d (29): 8,015
- 0x1900 (6400): 7,958
- 0x0019 (25): 7,766
- 0x0086 (134): 7,698
- 0x0200 (512): 7,550
- 0x0202 (514): 7,548
- 0x0400 (1024): 6,303
- 0x1e00 (7680): 6,227
- 0x0007 (7): 6,153
- 0x0008 (8): 6,142
- 0x0700 (1792): 6,124
- 0x1000 (4096): 6,098
- 0x0800 (2048): 6,076
- 0x001e (30): 6,054
- 0x1100 (4352): 5,991
- 0x0f00 (3840): 5,979
- 0x0600 (1536): 5,942
- 0x0300 (768): 5,941
- 0x0010 (16): 5,833
- 0x0011 (17): 5,743
- 0x0006 (6): 5,730
- 0x1800 (6144): 5,717
- 0x000f (15): 5,665
- 0x0018 (24): 5,581

## Custom tag/following-byte frequencies

- 0x86/0x0: 7,698
- 0xa4/0x0: 4,081
- 0x90/0x0: 3,533
- 0x67/0x0: 1,320
- 0xa4/0x3: 390
- 0x67/0x2: 389
- 0x67/0x2e: 256
- 0x67/0x73: 202
- 0xa4/0x2: 157
- 0x90/0x1: 100
- 0x90/0x2: 73
- 0x67/0x1: 50
- 0x86/0x2: 50
- 0x86/0x46: 28
- 0x67/0x70: 25
- 0x86/0x3: 21
- 0x86/0x1: 18
- 0x67/0x65: 16
- 0x67/0x8: 15
- 0x90/0x5a: 15
- 0xa4/0x1: 14
- 0x67/0x61: 13
- 0x90/0xff: 12
- 0x67/0x41: 10
- 0x90/0x12: 9
- 0x90/0x56: 9
- 0x90/0x37: 9
- 0xa4/0x18: 9
- 0xa4/0x2e: 8
- 0xa4/0x37: 8
- 0x90/0x7e: 8
- 0x90/0x68: 7
- 0xa4/0x24: 7
- 0xa4/0xe3: 7
- 0x90/0x34: 7
- 0x67/0x33: 6
- 0x67/0x56: 6
- 0x90/0x69: 6
- 0xa4/0x6f: 6
- 0x90/0xb7: 6

## Interpretation limit

These are candidate byte-pattern counts only. The same low values may occur as payload, lengths, offsets or other metadata. A Lua AttributesIds value is not confirmed as a KDAT wire tag unless its field boundary, payload length, repeated semantic pattern and native/Lua consumer agree. In particular, IDs 1 and 2 also overlap ordinary standard 10.98 wire attributes in the prefix grammar.

## Reproduction

    py pxg_audit_kdat_extended_attribute_ids.py

Output CSV: `Saidas/pxg_kdat_extended_attribute_id_candidates_20261223.csv`