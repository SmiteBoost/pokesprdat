# KDAT frame-group inter-block gap analysis

Date: 2026-12-22

After excluding the single unresolved object pointer (KIDX index 2, decoded offset 4), the scan found 43,321 accepted candidate frame-group blocks across 1,709 mapped KDAT object intervals.

Between consecutive accepted groups there are 41,612 gaps:
- zero-length gaps: 1,477
- nonzero gaps: 40,135
- maximum gap length: 12,884 bytes

Most frequent gap lengths:

- 4 bytes: 10,670
- 12 bytes: 5,258
- 6 bytes: 3,604
- 2 bytes: 3,476
- 8 bytes: 3,269
- 10 bytes: 1,869
- 34 bytes: 1,677
- 0 bytes: 1,477
- 14 bytes: 1,278
- 40 bytes: 662
- 16 bytes: 569
- 35 bytes: 452
- 18 bytes: 341
- 36 bytes: 341
- 38 bytes: 317

## Examples of gap contents

- **4 bytes** (object 3): `11 00 86 00`
- **12 bytes** (object 5): `00 00 64 00 0e 00 1d 00 81 00 1f 00`
- **6 bytes** (object 10): `02 00 0e 00 86 00`
- **2 bytes** (object 6): `11 00`
- **8 bytes** (object 10): `01 00 0e 00 1d 00 81 00`
- **10 bytes** (object 14): `05 00 11 00 a4 00 00 01 fa 00`
- **34 bytes** (object 3): `07 00 11 00 90 00 1a 00 06 00 41 64 64 6f 6e 73 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00`
- **14 bytes** (object 10): `03 00 0e 00 19 00 ff ff 00 00 1d 00 ba 00`
- **40 bytes** (object 11): `11 00 1a 00 08 00 90 00 1e 00 0a 00 46 75 72 6e 69 74 75 72 65 73 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00`
- **16 bytes** (object 1): `02 00 0d 00 0e 00 16 00 03 00 c8 00 1d 00 72 00`

Some gaps contain:
- short 16-bit values such as `11 00 86 00`;
- marker/group sequences beginning with `ff ff`, indicating that one object interval can contain multiple group-like definitions;
- length-prefixed ASCII labels, for example `05 00 46 6f 6f 64 73` ("Foods") or similar strings.

The gap is therefore not a constant-length field. It likely contains variable object metadata and/or attributes between groups. No mapping from these values to Redemption DAT attribute IDs has been established yet.

## Next parser work

1. Classify gap segments by byte grammar and identify length-prefixed strings.
2. Correlate repeated short fields with groups and named object categories.
3. Locate the native reader for these metadata blocks before translating to standard DAT attributes.
