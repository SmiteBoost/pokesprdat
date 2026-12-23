# Native ThingType U16 case reader fingerprints

Date: 2026-12-23

## Verified dispatch table

A fresh native PE scan completed successfully in workflow run **#8** (run ID `51370044771`), on scanner commit `92c803fc5bce2b086d6c2c3974054d6068a2a68e`.

- Parser function: RVA `0x28ECD0`.
- Attribute selector: U16, with `0xFFFF` terminator and maximum case `0x00B8`.
- Cases: **185** (0 through 184).
- Targets inside the parser: **185 / 185**.
- Targets on decoded instruction boundaries: **185 / 185**.
- Distinct code targets: **39**.

Evidence artifact:
- Artifact name: `pxg-native-pe-loader-xrefs`.
- Artifact ID: `17679605159`.
- Artifact SHA-256: `843ee2e8bd8117f1b9e58795f80b8a7fcefd060927a4f1458b36e106df4d3bf7`.
- Workflow: https://github.com/SmiteBoost/pxgfiles/actions/runs/51370044771

## Control-flow fingerprint result

The analysis follows both sides of conditional branches from each table target until the main parser-loop continuation at RVA `0x28EEB0`. It records calls to the already verified stream helpers: U8, U16, U32, U64, U16-length-prefixed string, and skip-N-bytes.

| Classification | Case count | Meaning of the evidence |
|---|---:|---|
| Shared dynamic skip path | **120** | All route to `0x28EDD0`; reachable reader call sites include one U16 and two skip calls. This is a common size/skip route, not a semantic attribute label. |
| Delegated virtual dispatch | **19** | All route to `0x28EE50`; the handler constructs/links a node and invokes a function pointer via `call qword ptr [rax + 8]`. No direct stream-reader helper is called in that target path. |
| Direct stream-reader path | **34** | Reachable code calls one or more known reader helpers directly. |
| Direct reader plus indirect call | **12** | Reachable code uses known reader helpers and also invokes an indirect function pointer. |
| **Total** | **185** | Every switch case is accounted for. |

The 120 cases sharing `0x28EDD0` are:

`1-8, 11-21, 23-24, 27-28, 30-32, 34, 36-99, 106, 122, 136-143, 145-155, 157-160, 170, 175, 178, 180`.

The 19 virtual-dispatch cases sharing `0x28EE50` are:

`35, 101, 103, 107, 108, 110-114, 118-120, 123, 126-127, 134, 169, 183`.

## Direct reader fingerprints

The counts below are reachable static call sites, not runtime iteration counts. A loop can execute one call site multiple times, and a conditional path may not execute every listed site for every object.

| Case values | Reader-call fingerprint |
|---|---|
| 0, 9, 10, 26, 29, 33, 156, 177, 179 | U16 x1 |
| 22, 25, 104, 132, 133, 173, 176 | U16 x2 |
| 100, 168, 184 | U8 x1 |
| 109, 129 | U16 x1 + length-prefixed string x1 |
| 115 | U8 x2 + U16 x1 + U32 x2 + string x1 |
| 116 | U16 x2 + string x2 |
| 124 | U8 x3 + U16 x2 |
| 128 | U32 x1 |
| 131 | U16 x2 + U32 x1 + string x1 |
| 144 | U8 x2 + U16 x1 + U64 x2 + string x1 |
| 161 | U8 x2 + U16 x2 |
| 162 | U8 x2 |
| 164 | U8 x2 + U16 x1 |
| 171 | U8 x1 + U16 x2 + U32 x1 + string x1 |
| 172 | U16 x2 + string x1 |
| 174 | U64 x1 |
| 181 | U8 x1 + U16 x6 |

The 12 mixed direct-reader/indirect-call cases are:

| Case values | Reader-call fingerprint |
|---|---|
| 102, 105, 165 | U16 x1 + string x1 |
| 117 | U8 x1 + U16 x3 + U32 x1 + string x1 |
| 121 | U16 x1 |
| 125, 163, 166, 167 | U16 x2 |
| 130 | U8 x6 + U16 x2 + U32 x1 |
| 135 | U16 x2 + string x1 |
| 182 | U8 x1 + U16 x3 + U32 x1 |

## Cross-check already established by parallel work

Case **164 / 0x00A4** targets RVA `0x28F997` and reads:

1. U8 via `0x46FFB0`.
2. U8 via `0x46FFB0`, normalized to boolean using `test al, al; setne`.
3. U16 via `0x470070`.

Its payload is therefore `u8 | bool-u8 | u16_le`, matching the four payload bytes in the KDAT six-byte `A4 00` record. The independent update is documented in `Saidas/pxg_kdat_a4_animation_tail_audit_20261223.md`. This validates the fingerprint method against one real KDAT attribute, but does not assign the semantic name or units of the fields.

## Reproduction

The analysis script is `pxg_analyze_native_switch_case_fingerprints.py`. After downloading/extracting the workflow artifact so the PE64 output files are under `Saidas/pxg_native_pe_loader_xrefs_20261223/pxgme`, run:

```powershell
py -m py_compile pxg_analyze_native_switch_case_fingerprints.py
py pxg_analyze_native_switch_case_fingerprints.py --input-dir Saidas/pxg_native_pe_loader_xrefs_20261223/pxgme
```

The script writes `thingtype_u16_case_reader_fingerprints.csv` and `thingtype_u16_case_reader_fingerprints_summary.json` into the input directory by default.

## Limits and next work

This is a structural map of native dispatch paths, not a decoded set of ThingAttr names or production DAT rules. In particular:

- The 120-case shared path appears to read a size and skip opaque payload bytes; its runtime meaning is still unknown.
- The 19-case virtual path needs its concrete vtable targets/implementations resolved before its payload grammar can be known.
- The 46 cases with direct stream readers need to be matched against physical KDAT attribute/gap records. Start with short/fixed fingerprints such as case 100 (U8), 128 (U32), 174 (U64), and the already matched case 164.
- Case-specific conversions, enum meanings, units, defaults and optional branches must be confirmed before emitting Redemption 10.98 attributes.

Do not feed these fingerprints directly into the DAT writer. Preserve unknown fields until the native payload layout and Redemption conversion are both established.
