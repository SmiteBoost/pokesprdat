# Direct-reader KDAT case candidates 100, 128 and 174

Date: 2026-12-23

Source: CI run #123, artifact `pxg-kdat-native-case-attribute-audit`, ID `17684851199`. The audit rebuilt the physical KDAT gap manifest and searched for same-numbered U16 tag candidates using the native reader widths established from the PE64 parser.

## Results

| Native case | Candidate KDAT tag | Native reader | Occurrences | Payload fits | Exact gap tail | Distinct object/group pairs |
|---:|---:|---|---:|---:|---:|---:|
| 100 | `0x0064` | U8 | 4,260 | 3,878 | 246 | 3,289 |
| 128 | `0x0080` | U32 | 33 | 33 | 0 | 17 |
| 174 | `0x00AE` | U64 | 17 | 16 | 0 | 10 |

Only the case-100 candidate has meaningful exact-tail support in this scan. Its 246 exact-tail payload values are strongly concentrated:

| U8 payload | Exact-tail records |
|---:|---:|
| 80 | 151 |
| 0 | 53 |
| 70 | 32 |
| 60 | 3 |
| 75 | 2 |
| 90 | 1 |
| 40 | 1 |
| 27 | 1 |
| 1 | 1 |
| 20 | 1 |

The native case-100 handler reads U8, converts it to double, multiplies by a RIP-relative double constant, converts to float, and stores the result at ThingType offset `+0x8C`. This is consistent with a normalized scalar field. The constant itself and semantic field name have not yet been extracted, so do not label this as opacity/alpha or map it to a Redemption attribute yet.

Case 128's U32 candidate and case 174's U64 candidate have no exact-tail matches. Numeric tag equality alone is insufficient to associate them with KDAT tags. They remain weak/unconfirmed candidates.


## Per-object consistency for case 100

The 246 exact-tail case-100 candidates occur in 58 distinct KDAT object indices and 246 distinct object/group pairs. Of those 58 objects, 22 have multiple matching groups; 54/58 objects have a single consistent U8 value across all their exact-tail matches. Four objects show mixed values (object indices 783, 842, 2859 and 2862). Examples of repeated values include object 733 with 28/28 groups at 80, object 734 with 27/27 at 80, object 731 with 18/18 at 80, object 726 with 16/16 at 0, and object 2852 with 7/7 at 70.

This repeated per-object pattern is stronger evidence than the raw tag count alone that `0x0064 | U8` is a real serialized field. It still does not establish its human-readable name or Redemption mapping.

## Interpretation boundary

- Case 100 / `0x0064`: plausible KDAT association based on 246 exact-tail records and a concentrated U8 value distribution; still requires native scalar-constant and downstream-field consumer confirmation.
- Case 128 / `0x0080`: no exact-tail evidence.
- Case 174 / `0x00AE`: no exact-tail evidence.

No candidate from this report is approved for production DAT mapping.

## Reproduction

```powershell
py pxg_audit_kdat_true_intergroup_gaps.py
py pxg_audit_kdat_direct_reader_case_candidates.py --self-test
py pxg_audit_kdat_direct_reader_case_candidates.py
```

The full manifest and per-occurrence CSV are retained in CI run #123:
https://github.com/SmiteBoost/pxgfiles/actions/runs/51383193941

## Native case-100 scalar constant and vtable audit

The corrected native PE audit completed in CI run #51384334508:
https://github.com/SmiteBoost/pxgfiles/actions/runs/51384334508

The case-100 handler's RIP-relative double is at RVA `0xFE5010`:
- Raw bytes: `7b 14 ae 47 e1 7a 84 3f`
- Decoded double: **0.01**
- Native conversion: `float(U8 * 0.01)`
- Destination: ThingType member at offset `+0x8C`

This establishes a percentage-like U8 normalized to a 0.0-1.0 float (e.g. 80 -> 0.8, 70 -> 0.7). It still does not establish the field's semantic name. Do not call it opacity/alpha solely from the scaling pattern, and do not map it directly to Redemption without identifying its consumers.

The same corrected scan found 21 distinct vtable candidates referenced by the parser, including case-144's vtable at `0x121D740`, case-164's at `0x121D920`, case-103/134's at `0x121DB00`, and case-174's at `0x121DBF0`. Standard MSVC RTTI resolution still found zero class descriptors: the 4-byte slot immediately preceding each vtable was `01 00 00 00`, not a valid COL RVA. The parser therefore appears to use a vtable layout without the expected MSVC CompleteObjectLocator, or RTTI is disabled/stripped. Method target RVAs are retained in the artifact for later disassembly.

CI artifact: `pxg-native-pe-loader-xrefs`, ID `17683663735`, SHA-256 `ff81d12eca0da51c1e550cf07c7b563b8def81da7dc9a754d48e021a1e6a5ec9`.

## Semantic correction: case 100 is native opacity percentage

The native scalar audit extracted the constant at PE RVA `0xFE5010`: bytes `7b 14 ae 47 e1 7a 84 3f`, double **0.01**. Case 100 computes `float(U8 * 0.01)` and stores it in ThingType member `+0x8C`. The pinned Redemption 10.98 enum names internal value 100 `ThingAttrOpacity`. Together, the exact scale, float member and matching enum identify the native property as opacity percentage converted to a 0.0-1.0 float.

The candidate KDAT encoding `0x0064 | U8` is strongly supported by 246 exact gap-tail matches, dominated by 80 (151), 0 (53) and 70 (32), and 54/58 object indices having consistent values across exact-tail groups. It remains a candidate pending sequential parsing of the whole gap stream.

**Do not directly serialize this as standard Redemption DAT attribute ID 101 followed by U8.** The pinned Redemption 10.98 reader remaps serialized 101 to internal 100, but its `ThingType::unserialize()` switch does not read an opacity payload; opacity is supplied by OTML. A target client patch is required to consume the U8 and apply `0.01f`, otherwise the DAT stream becomes misaligned.

## RTTI correction for case 164 and new custom holder types

Native workflow run #17 resolves case164's vtable as `0x121D980` / `stdext::any::holder<Animation>`, not `0x121D920`. The latter is `holder<TPoint<int>>` used by cases125/163/166/167. Case144's holder is `MarketData` at `0x121D740`; cases103/134 share `holder<bool>` at `0x121DB00`; case174's `holder<unsigned long long>` is confirmed but its candidate KDAT tag `0x00AE` is still weak.

Report: `Saidas/pxg_native_parser_itanium_rtti_audit_20261223.md`.
