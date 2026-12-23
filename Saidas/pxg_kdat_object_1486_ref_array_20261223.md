# KDAT object 1486: boundary-validated u16/u16/u32 KIDX array

Date: 2026-12-23

## Result

A direct byte-level recheck against the committed decrypted `things.kdat`, KDAT pointer map, and global KIDX-to-SPR map confirms one exact 175-entry array in object index 1486.

- KDAT object interval: `[2922966, 2924371)`
- Object length: 1,405 bytes
- Array starts at object-relative offset 3.
- Entry size: 8 bytes.
- Entry count: 175.
- Array byte length: 1,400 bytes.
- Array end: object-relative offset 1,403.
- Trailing bytes: `00 00` (2 bytes).

The only boundary-fitting interpretation is:

```c
struct Entry {
    uint16_t field_a;
    uint16_t field_b;
    uint32_t kidx_index;
};
```

The alternative interpretation with the U32 KIDX at the beginning of each row would shift the candidate array start by four bytes and require bytes through relative offset 1,407, exceeding the object length by two bytes. The `u16/u16/u32` ordering is therefore boundary-exclusive for this object.

## Validation

- KIDX values are exactly sequential: 178928 through 179102.
- All 175 KIDX values resolve in the global KIDX-to-SPR map.
- All 175 point into compressed payload ranges, not outer headers.
- All field A/B values are `0,0`.
- All parent records are in SPR shard 24.
- The 175 KIDX entries resolve to 128 distinct outer SPR records.
- Parent ordinal range: 1051 through 1225.
- Parent dimensions cover 13 distinct width/height combinations, from 32x32 through 128x128.
- KIDX payload deltas range from 9 to 15888 bytes.

First entries:

| Row | A | B | KIDX | SPR parent | Delta |
|---:|---:|---:|---:|---|---:|
| 0 | 0 | 0 | 178928 | 24:1051 | 91 |
| 1 | 0 | 0 | 178929 | 24:1051 | 2754 |
| 2 | 0 | 0 | 178930 | 24:1053 | 103 |
| 3 | 0 | 0 | 178931 | 24:1053 | 6956 |

Last entries:

| Row | A | B | KIDX | SPR parent | Delta |
|---:|---:|---:|---:|---|---:|
| 171 | 0 | 0 | 179099 | 24:1222 | 87 |
| 172 | 0 | 0 | 179100 | 24:1222 | 944 |
| 173 | 0 | 0 | 179101 | 24:1224 | 79 |
| 174 | 0 | 0 | 179102 | 24:1225 | 215 |

## Interpretation and limits

This is a confirmed object-specific third reference-array shape, distinct from the broad validated layouts already documented:

1. `u32 KIDX | u16 A | u16 B` in accepted `FF FF` frame groups.
2. `u16 A | u24 KIDX | u8 flags=0 | u16 B` in the conservative U24 layout.
3. `u16 A | u16 B | u32 KIDX` in this boundary-exclusive 175-entry array.

This does not prove that layout 3 is a global KDAT grammar or that every raw 8-byte-stride run should be decoded this way. The global run audit found many ambiguous candidates, and the KIDX-first/fields-after interpretation can describe the same KIDX positions with a four-byte-shifted row origin when object boundaries do not disambiguate it.

The KIDX deltas remain interior offsets within parent ZLIB payloads. This finding does not solve the native inflater/checkpoint or subimage/crop interpretation, and it does not yet produce Redemption-compatible `.spr` or `.dat`.

## Reproduction

Run from repository root:

```powershell
py pxg_audit_kdat_object_1486_ref_array.py
```

The script is the source of the boundary-exclusive check; this report records a fresh byte-level validation against the committed KDAT and KIDX mapping files.
