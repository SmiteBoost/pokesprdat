# Native ThingType parser Itanium RTTI and virtual-method audit

Date: 2026-12-23

## Verified native scan

Native PE workflow run **#17** succeeded on commit `c4245a014c8380b7ef2ddc628ab8e5519133bb47`.

- Run ID: `51385898853`.
- Artifact: `pxg-native-pe-loader-xrefs`, ID `17685396241`.
- Artifact SHA-256: `3060c63cd75d78cfefe7a268951bbfb9222a606726b70335fe58bf082cd04b6d`.
- Executable SHA-1 from the repository asset: `e4f24c36873c00908e7f85207dee8195cf6f1878`.
- Parser at RVA `0x28ECD0`; 185 U16 cases; the artifact now contains the case-to-vtable and virtual method outputs.

The parser directly references **21 vtable address points**. All 21 resolve through the pointer at `vtable - 8` to an Itanium ABI `type_info` object, and all 21 yield distinct `stdext::any::holder<T>` type identities. The scan also disassembled **84 unique virtual method targets**, with all 84 producing instruction snippets.

Raw RTTI mangled names remain preserved in `thingtype_parser_vtable_rtti.json` and `.csv`. Standard-library-heavy names were rendered with GNU `c++filt` by prefixing the `type_info::name()` encoding with `_Z`; this report abbreviates `std::__cxx11::basic_string<char,...>` as `std::string` where doing so does not change the container type.

## Native holder type to parser case map

| Vtable RVA | Resolved native holder type | Parser case value(s) |
|---:|---|---:|
| `0x121D740` | `holder<MarketData>` | 144 |
| `0x121D770` | `holder<FadeVisibility>` | 162 |
| `0x121D7A0` | `holder<DayCycleTransition>` | 182 |
| `0x121D7D0` | `holder<ThingAnimationTypes>` | 117 |
| `0x121D830` | `holder<Light>` | 22 |
| `0x121D8C0` | `holder<Shadow>` | 161 |
| `0x121D920` | `holder<TPoint<int>>` | 125, 163, 166, 167 |
| `0x121D980` | `holder<Animation>` | 164 |
| `0x121D9B0` | `holder<SoundData>` | 115 |
| `0x121D9E0` | `holder<std::string>` | 102, 105, 109, 165 |
| `0x121DA10` | `holder<std::list<std::pair<CollisionRect, uint8>>>` | 181 |
| `0x121DA40` | `holder<std::map<std::string, std::string>>` | 116 |
| `0x121DA70` | `holder<std::pair<int, int>>` | 173, 176 |
| `0x121DAA0` | `holder<std::vector<std::string>>` | 117, 171, 172 |
| `0x121DAD0` | `holder<std::vector<std::tuple<uint8, uint32>>>` | 171 |
| `0x121DB00` | `holder<bool>` | 35, 101, 103, 107-114, 118-120, 123, 126, 127, 130, 134, 135, 169, 183 |
| `0x121DB30` | `holder<float>` | 124, 184 |
| `0x121DB60` | `holder<uint8>` | 168 |
| `0x121DB90` | `holder<int>` | 26, 121 |
| `0x121DBC0` | `holder<uint16>` | 0, 9, 10, 29, 33, 156, 177, 179 |
| `0x121DBF0` | `holder<uint64>` | 174 |

These are concrete in-memory C++ value types used by the native parser's extension-object store. A holder type is not by itself a ThingAttr human-readable name, a KDAT tag association, or a Redemption DAT serialization rule.

## Important KDAT-linked classes

### Case 144 / KDAT candidate `0x0090`: `MarketData`

The case 144 native reader still consumes U16 declared size, U16-length-prefixed string, U64, U64, U8->bool, U8->bool. The allocated node is `0x40` bytes; its vtable is `0x121D740`, now identified as `holder<MarketData>`. It contains the in-place string at `+0x08`, U64 fields at `+0x28` and `+0x30`, and booleans at `+0x38` and `+0x39`. The class name establishes the broad native data type, not the meanings of the string/U64/flag members. The physical-gap population remains 3,438 fully decoded records, with 1,105 records followed by additional gap bytes.

### Case 164 / KDAT candidate `0x00A4`: `Animation`

Case 164 targets vtable `0x121D980`, identified as `holder<Animation>`. This corrects the earlier note that assigned vtable `0x121D920` to case 164: `0x121D920` is `holder<TPoint<int>>` reached by cases 125/163/166/167.

The KDAT payload remains `U8 | bool-U8 | U16`; the native object stores these at `+0x08`, `+0x0C`, and `+0x0E` in a 16-byte holder. The class confirms that this custom attribute creates an Animation-typed object. It does not disclose the names, units, defaults, or Redemption Animator conversion of the three fields.

### Cases 103 / 134 / KDAT candidates `0x0067` and `0x0086`: `bool`

Both numeric cases reach vtable `0x121DB00`, identified as `holder<bool>`. Their shared handler allocates a 16-byte holder and writes constant `true` at `+0x08`; it reads no serialized payload. The KDAT exact-gap audit counts remain case 103: 1,320 occurrences (1,130 at gap tail); case 134: 7,701 occurrences (3,537 at gap tail). The RTTI type confirms the native value type, but the semantic flag names and consumers remain unknown.

### Case 100 / candidate KDAT `0x0064`: normalized opacity

Case 100 is not one of the extra holder vtables. Its direct native reader reads U8, multiplies it by the exact double constant `0.01` at PE RVA `0xFE5010`, converts to float, and stores it at ThingType member `+0x8C`. The pinned Redemption 10.98 enum defines internal ID `ThingAttrOpacity = 100`, strongly identifying the native field as opacity percentage converted to a 0.0-1.0 fraction. The candidate KDAT form `0x0064 | U8` remains strongly supported by its 246 exact-gap-tail examples and repeated per-object values, but should still be confirmed by a sequential object parser.

**Output compatibility warning:** the pinned Redemption 10.98 DAT reader does not have a payload-consuming `case ThingAttrOpacity`; it loads opacity from OTML. Although serialized ID 101 maps to internal enum 100 for that client version, appending a U8 after ID 101 to a stock DAT would leave the byte unread and desynchronize parsing. Supporting PXG opacity in DAT requires patching the target client reader to consume U8 and apply `0.01f`, or preserving opacity outside standard DAT.

## Virtual method behavior: cleanup, not attribute semantics

The parser's replacement path calls `[vtable + 8]` on an already stored extension node before replacing it. The selected vtable slot is index 1. The new method snippets show deletion/cleanup behavior rather than a property reader or semantic accessor:

- `holder<bool>` slot 1 at `0xBAFE10` passes allocation size `0x10` to the shared deallocation routine at `0xEEF5D0`.
- `holder<Animation>` slot 1 at `0xBAF9B0` likewise frees a `0x10`-byte node.
- `holder<MarketData>` slot 1 at `0xBAF780` first releases the in-place string storage, then passes `0x40` for the node allocation.
- The STL-backed holders run their corresponding string/list/map/vector cleanup paths before releasing the holder.

This explains why the handler invokes that virtual slot when a prior extension exists. It is evidence for lifecycle/cleanup and holder sizes, not for the human-readable meaning of the stored fields. Do not treat these virtual functions as the missing KDAT field consumers.

## Reproduction

```powershell
py -m py_compile pxg_audit_native_parser_vtable_rtti.py
py pxg_audit_native_parser_vtable_rtti.py --self-test
py pxg_scan_native_pe_loader_xrefs.py
py pxg_audit_native_parser_vtable_rtti.py
```

Native workflow run #17: https://github.com/SmiteBoost/pxgfiles/actions/runs/51385898853

## Remaining limits

- Case 144's two U64 values and two flags still lack semantic names.
- Case 164's three Animation fields still lack meanings/units and a proven Redemption conversion.
- Cases 103/134 remain unnamed boolean flags.
- The case 100 opacity field requires a patched Redemption reader if it is to be represented as a DAT payload.
- Cases 128 (`U32`) and 174 (`U64`) still lack convincing KDAT tag matches; case 174's holder type is now known, but KDAT `0x00AE` remains weak.
- The final ThingType ID/category manifest, KDAT A/B interpretation, and complete matched SPR/DAT validation remain outstanding.

Do not convert the RTTI holder types directly into output DAT attributes. Preserve unknown native data until both its KDAT association and Redemption representation are proven.
