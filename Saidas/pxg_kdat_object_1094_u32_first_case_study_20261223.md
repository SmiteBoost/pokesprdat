# KDAT object 1094: long 8-byte KIDX-first run and orientation control

Date: 2026-12-23

## Result

A fresh byte-level scan of the decrypted KDAT found a 1,294-entry run of consecutive KIDX values in object 1094.

- Object interval: `[2199289, 2210948)`
- Object length: 11,659 bytes
- KIDX-first row origin: object-relative offset 1,306
- Row size: 8 bytes
- Entry count: 1,294
- KIDX range: 186696..187989, strictly sequential
- End of rows: relative offset 11,658
- One trailing byte remains: `56`

The KIDX dword is at row offset +0, followed by two U16 values at +4 and +6:

```c
struct Entry {
    uint32_t kidx_index;
    uint16_t field_a;
    uint16_t field_b;
};
```

All 1,294 KIDX values resolve in the global mapping. All A/B values are zero. All mapped entries point into compressed payloads in SPR shard 25. They cover 967 distinct outer SPR records, with 9 distinct parent dimension pairs; KIDX payload deltas range from 9 to 6050 bytes.

## Why the four-byte-shifted alternative is misleading

A raw 8-byte-stride scan can also describe the same KIDX positions as a hypothetical `u16 A | u16 B | u32 KIDX` run starting four bytes earlier, at relative offset 1,302.

That shifted interpretation begins with A=1799 and B=6913, far outside the 0..31 domain observed in the validated FF FF reference layout. In contrast, the KIDX-first interpretation at offset 1,306 yields A=0 and B=0 for all 1,294 rows.

The bytes immediately before the KIDX-first run are:

```
ff ff 01 01 01 07 07 01 1b 48 d9 02 00 00 00 00
```

The first four bytes of the shifted candidate are therefore part of the preceding structure, not reliable A/B values. This is a concrete example of why an 8-byte stride alone cannot determine row origin or field order.

## Interpretation boundary

This is strong evidence for a long KIDX-first, U32-plus-two-U16 run in object 1094 and a useful control case for the boundary-exclusive object 1486 report. It does not establish that all 8-byte runs in KDAT share one grammar, nor does it independently establish that the entire 1,294-entry run is one ThingType frame group.

The KIDX offsets still point inside outer ZLIB payloads. Their native subimage/inflater semantics and final Redemption serialization remain unresolved.
