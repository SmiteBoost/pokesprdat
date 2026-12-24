# KDAT multi-reference wrapper-prefix structure audit

Date: 2026-12-23

## Scope

Audited the 7,606 rows in `Saidas/pxg_kdat_frame_group_manifest_multi_20261222.csv`, which are the exported multi-reference group blocks. The raw decrypted `things.kdat` file was independently fetched and decoded for byte-level verification of object 843 (record 842, absolute range 1,677,066..1,681,804).

This is not the complete 43,321-group population; it is the 7,606-row multi-reference manifest subset.

## Confirmed byte layout

For object 843, the first group marker is at absolute offset 1,677,092, exactly relative offset 26 from the object start. Its eight bytes immediately before the marker are:

```
00 00 00 00 01 00 0e 00
```

The group then begins with:

```
FF FF | width | height | layers | patternX | patternY | patternZ | phases | ...
```

The reference array follows the 9-byte marker/header prefix. Each reference occupies 8 bytes:

```
u32 KIDX | u16 A | u16 B
```

The byte-level object 843 readback agrees with the exported manifest's absolute marker offsets and reference entries. The repeated FF FF byte pair also occurs inside compressed image data, so a blind byte scan is not a valid group parser; group boundaries must be constrained by the validated record/group grammar.

## Wrapper-prefix observations

The manifest preserves the eight bytes immediately before each group marker as `wrapper_prefix_hex`. Across 7,606 multi-reference groups there are 1,949 distinct eight-byte prefixes. The bytes decode cleanly as four little-endian u16 values for analysis, but their semantic types are not yet established.

Most frequent exact prefixes:

| Prefix bytes | Count |
|---|---:|
| `0e 00 1d 00 81 00 1f 00` | 363 |
| `00 00 00 00 01 00 0e 00` | 263 |
| `0e 00 a4 00 00 01 00 00` | 236 |
| `08 00 68 00 00 00 00 00` | 167 |
| `00 00 02 00 11 00 86 00` | 160 |
| `00 00 01 00 0e 00 86 00` | 149 |

The four u16-position distributions are highly nonuniform and contain recurring values such as 0, 1, 14, 29, 31, 100, 129, 134, 164, 256 and 257. This looks like structured metadata rather than random padding, but it is not safe to label these as item attributes, coordinates, or type IDs yet.

## Correlation with per-reference A/B

For the first reference in each group, comparisons between the first two prefix u16 values and its A/B values show some overlap but no simple universal equality:

- prefix field 0 equals first-ref A in 1,060 rows;
- prefix field 0 equals first-ref B in 868 rows;
- prefix field 1 equals first-ref A in 496 rows;
- prefix field 1 equals first-ref B in 770 rows.

These counts do not establish coordinate semantics. The wrapper prefix may contain group-level metadata, while A/B remain per-reference or phase/pattern-associated values. Preserve all four prefix words and A/B independently.

## Object 843 examples

Object 843 demonstrates that the prefix varies while the Thing-like group dimensions and pattern dimensions can remain the same:

- prefix `00 00 00 00 01 00 0e 00`, pattern 3x2, first refs have A/B=0/0;
- prefix `00 00 00 00 01 00 0e 00`, same pattern 3x2, first refs include A=15,17,19;
- prefix `0f 00 00 00 01 00 0e 00`, same pattern 3x2, refs include B=16,16,20;
- prefix `00 00 14 00 01 00 0e 00`, same pattern 3x2, refs include A/B pairs 16/15,16/17,20/19.

This is a useful test set for future native-consumer tracing because it separates group-level prefix bytes from per-reference A/B fields.

## Consequences for conversion

1. Do not discard the eight-byte wrapper prefix when building a KDAT parser.
2. Do not merge prefix words into A/B or assume they are DAT attributes.
3. The group marker/header and 8-byte reference tuple are now independently supported by raw bytes and manifest output for the audited object.
4. The unresolved task is to recover the grammar/meaning of the wrapper prefix and the record-level boundaries that connect groups to ThingType IDs and attributes.

No final Redemption `.spr` or `.dat` is produced by this audit.


## Native read-width confirmation (2026-12-23)

The native ThingType parser reads each frame reference with a U32 helper followed by two U16 helpers and consumes exactly 8 bytes. It widens those two U16 values into separate U32 fields in a 12-byte native record. This confirms the physical tuple width; it does not establish whether A/B are coordinates, offsets, anchors or other placement values. See `Saidas/pxg_native_thingtype_kidx_ab_reader_20261223.md`.
