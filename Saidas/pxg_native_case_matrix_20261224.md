# Native ThingType parser: 185-case evidence matrix

Date: 2026-12-24

This matrix combines the parser switch table, reachable stream-reader calls, native RTTI holder types, fixed-width KDAT gap-tail candidates and the partial native ThingType/KDAT group join.

## Coverage

- Native switch cases: 185
- Distinct handler targets: 39
- Cases with RTTI holder types: 57
- Cases with exact-tail KDAT candidates: 12
- Cases with native ThingType/KDAT joined rows: 7

## Reader fingerprint groups

| Reachable reader calls | Cases |
|---|---:|
| U16x1,SKIPx2 | 1, 2, 3, 4, 5, 6, 7, 8, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 23, 24, 27, 28, 30, 31, 32, 34, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 106, 122, 136, 137, 138, 139, 140, 141, 142, 143, 145, 146, 147, 148, 149, 150, 151, 152, 153, 154, 155, 157, 158, 159, 160, 170, 175, 178, 180 |
| (no direct reader) | 35, 101, 103, 107, 108, 110, 111, 112, 113, 114, 118, 119, 120, 123, 126, 127, 134, 169, 183 |
| U16x2 | 22, 25, 104, 125, 132, 133, 163, 166, 167, 173, 176 |
| U16x1 | 0, 9, 10, 26, 29, 33, 121, 156, 177, 179 |
| U16x1,STR_U16LENx1 | 102, 105, 109, 129, 165 |
| U8x1 | 100, 168, 184 |
| U16x2,STR_U16LENx1 | 135, 172 |
| U16x2,STR_U16LENx2 | 116 |
| U16x2,U32x1,STR_U16LENx1 | 131 |
| U32x1 | 128 |
| U64x1 | 174 |
| U8x1,U16x2,U32x1,STR_U16LENx1 | 171 |
| U8x1,U16x3,U32x1 | 182 |
| U8x1,U16x3,U32x1,STR_U16LENx1 | 117 |
| U8x1,U16x6 | 181 |
| U8x2 | 162 |
| U8x2,U16x1 | 164 |
| U8x2,U16x1,U32x2,STR_U16LENx1 | 115 |
| U8x2,U16x1,U64x2,STR_U16LENx1 | 144 |
| U8x2,U16x2 | 161 |
| U8x3,U16x2 | 124 |
| U8x6,U16x2,U32x1 | 130 |

## Cases with native semantic/type evidence

| Case | Native semantic | Reader | Holder | Exact-tail candidates | Joined exact/ambiguous |
|---:|---|---|---|---:|---:|
| 22 | Light | U16x2 | stdext::any::holder<Light> | 76 | 1/0 |
| 25 | Displacement | U16x2 | direct ThingType fields | 402 | 1/0 |
| 26 | Elevation | U16x1 | stdext::any::holder<int> | 764 | 1/0 |
| 29 | MinimapColor (strong target-contract match) | U16x1 | stdext::any::holder<unsigned short> | 1245 | 4/19 |
| 100 | Opacity (U8 scaled by 0.01 at ThingType +0x8C) | U8x1 | direct ThingType fields | 246 | 0/0 |
| 104 | Unidentified two-U16 field pair at ThingType +0x5C/+0x60 | U16x2 | direct ThingType fields | 368 | 0/0 |
| 115 | SoundData | U8x2,U16x1,U32x2,STR_U16LENx1 | stdext::any::holder<SoundData> | 0 | 0/0 |
| 116 | string-to-string map | U16x2,STR_U16LENx2 | holder<map<string,string>> | 0 | 0/0 |
| 117 | ThingAnimationTypes plus vector<string> | U8x1,U16x3,U32x1,STR_U16LENx1 | holder<ThingAnimationTypes>; holder<vector<string>> | 0 | 0/0 |
| 144 | MarketData | U8x2,U16x1,U64x2,STR_U16LENx1 | stdext::any::holder<MarketData> | 0 | 0/0 |
| 161 | Shadow | U8x2,U16x2 | stdext::any::holder<Shadow> | 0 | 0/0 |
| 162 | FadeVisibility | U8x2 | stdext::any::holder<FadeVisibility> | 3 | 0/0 |
| 164 | Animation | U8x2,U16x1 | stdext::any::holder<Animation> | 1369 | 74/61 |
| 171 | vector<tuple<uint8,uint32>> plus vector<string> | U8x1,U16x2,U32x1,STR_U16LENx1 | holder<vector<string>>; holder<vector<tuple<u8,u32>>> | 0 | 0/0 |
| 172 | vector<string> | U16x2,STR_U16LENx1 | holder<vector<string>> | 0 | 0/0 |
| 181 | list<pair<CollisionRect,uint8>> | U8x1,U16x6 | holder<list<pair<CollisionRect,u8>>> | 0 | 0/0 |
| 182 | DayCycleTransition | U8x1,U16x3,U32x1 | stdext::any::holder<DayCycleTransition> | 0 | 0/0 |

## Interpretation limits

- Reader fingerprints are control-flow reachability summaries, not full payload grammars.
- RTTI holder types identify C++ storage types, not property names by themselves.
- Same-number KDAT tags and fixed-width gap-tail matches are candidates, not a sequential KDAT parser proof.
- The native ThingType snapshot is partial; no-join cases are not negative evidence.
- Target 10.98 names in the CSV are the contract at the same numeric ID, not proof that PXG native IDs always share that namespace.
- No case is automatically promoted to the production DAT writer.

## Reproduction

Run py pxg_build_native_case_matrix.py --self-test and supply the five input files from the native PE and KDAT Actions artifacts.

Generated CSV: Saidas/pxg_native_case_matrix_20261224.csv
