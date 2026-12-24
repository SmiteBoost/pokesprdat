# Native ThingType case to KDAT tag crosswalk

Date: 2026-12-23

## Verified direct-reader matches

| KDAT tag candidate | Native case | Native payload after the tag | Evidence status |
|---|---:|---|---|
| `0x0090` | 144 | U16 size, U16-length-prefixed string, U64, U64, U8->bool, U8->bool | Strong structural match |
| `0x00A4` | 164 | U8, U8->bool, U16 | Exact field-width match |

### Case 144 / 0x0090

- Native handler target: RVA `0x28FB9C`.
- Reader order: U16 size, string helper (which reads U16 length + bytes), U64, U64, U8, U8.
- Both trailing U8 values are normalized with `test al, al; setne`.
- KDAT tagged-string audit: 7,465/7,465 accepted records have the post-tag U16 equal to `text_length + 20`.
- The equation is exactly the native payload size after the size field: two bytes for the string length + text bytes + an 18-byte U64/U64/U8/U8 tail.
- The U16 size is not an independent category code. The actual category-like label is the string.
- The two U64 meanings and the two boolean meanings remain unknown.

The earlier tagged-string scanner required a zero byte immediately after the string. Under this native layout that byte is the low byte of the first U64, not a NUL terminator. The new `pxg_audit_kdat_native_case144.py` scans exact physical group gaps without imposing that NUL condition and reports the first-U64 low-byte distribution.

### Case 164 / 0x00A4

- Native handler target: RVA `0x28F997`.
- Reader order: U8, U8 normalized to boolean, U16.
- The six-byte KDAT record length is exactly two bytes for the tag plus the four-byte native payload.
- 1,345/1,369 exact-tail occurrences precede groups with more than one phase. This supports an animation-related role but does not reveal the semantic name or units.

## Zero-payload native cases 103 / 134

Both native switch cases target RVA `0x28EE50`. The shared handler creates an internal 16-byte node, sets node byte `+8` to 1, installs a vtable pointer and optionally calls a virtual method on the previous node. It does not call a stream reader or advance the KDAT input cursor. The serialized payload width after either U16 tag is therefore zero.

| Native case | KDAT tag | Occurrences | At exact gap tail | Preceded by Pickupable | Pickupable + tag ending gap | Distinct object/group pairs |
|---:|---:|---:|---:|---:|---:|---:|
| 103 | `0x0067` | 1,320 | 1,130 | 1,235 | 1,125 | 1,261 |
| 134 | `0x0086` | 7,701 | 3,537 | 2,681 | 1,294 | 5,635 |

The sequence `11 00` is the 10.98 serialized attribute for Pickupable. The native no-read control flow plus the repeated KDAT patterns strongly supports associating `0x0067` with case 103 and `0x0086` with case 134. This establishes zero-byte payload shape, not the human-readable semantic names of the internal flags. Their downstream consumers and meanings remain unknown; do not invent Redemption standard attributes for them.

## Case 144 physical-gap results

Successful CI run #120 regenerated the physical gap manifest and completed the native case-144 audit. Results: 3,533 raw `0x0090` candidates; 3,440 satisfy the native size equation; 3,438 fully decode; 2,938 distinct object/group pairs; 2,333 end exactly at the gap boundary; 1,105 have trailing bytes after the decoded record.

Across the 3,438 decoded physical-gap records, the first U64 is always zero, the second U64 is non-zero in 90 records, the first flag byte is 1 in 278 records, and the second flag byte is always zero. This is a distinct/narrower population from the earlier 7,465-row whole-KDAT tagged-string scan.

The label strings are PXG taxonomy labels (Furnitures, Toys, Addons, Held Items, etc.), not Redemption `ThingCategory` values. The second U64 contains structured label-dependent non-zero values, but its semantic meaning is unproven. Preserve all fields as opaque PXG metadata.

Detailed value analysis: `Saidas/pxg_kdat_case144_value_field_analysis_20261223.md`.

## Reproduction

- Native dispatch scan: https://github.com/SmiteBoost/pxgfiles/actions/runs/51370044771
- Case 164 parser: `py pxg_audit_kdat_a4_animation_tail.py --self-test`
- Case 144 parser: `py pxg_audit_kdat_native_case144.py --self-test`
- Zero-payload cases: `py pxg_audit_kdat_native_zero_payload_cases.py --self-test`
- Full physical gap manifest: `py pxg_audit_kdat_true_intergroup_gaps.py`
- Case 144 full gap audit: `py pxg_audit_kdat_native_case144.py`
- Cases 103/134 full audit: `py pxg_audit_kdat_native_zero_payload_cases.py`

CI run #120 (case 144): https://github.com/SmiteBoost/pxgfiles/actions/runs/51380409559

CI run #121 (case 144 + zero-payload cases): https://github.com/SmiteBoost/pxgfiles/actions/runs/51381558065

## Conversion boundary

These native tag decodings are useful for parsing and preserving PXG metadata, but they do not solve the KDAT object/group -> Redemption ThingType client ID/category mapping. Do not map case-144 U64/boolean fields, case-164 animation-related fields, or case-103/134 internal flags into production DAT attributes until their meanings and mappings to Redemption's data model have been established.


## Case 164 / 0x00A4 field distribution (CI run #122)

The full audit now scans all exact physical KDAT gaps, not only the self-test decoder. It found 4,082 raw `0x00A4` candidates, 1,369 complete six-byte records ending exactly at the next `FF FF` group boundary, and 2,713 occurrences inside larger gap regions. Of the 1,369 exact-tail records, 1,345 (98.25%) precede groups with more than one animation phase.

Among exact-tail records:
- First U8: 0 in 844 records; 1 in 525.
- Second U8 (native bool): 0 in 182; 1 in 1,187.
- Final U16: 44 distinct values; most common are 100 (382), 0 (378), 150 (117), 175 (89), 200 (78), 250 (64), 125 (36), 300 (35), 400 (24), 75 (21).
- The first U8 is only 0/1 in this population, but native code stores it as a U32 without explicit boolean normalization.
- The final U16 has many timing-like magnitudes but no proven unit or semantic name. The two U8 fields also remain unnamed.

The phase correlation supports animation/frame-group metadata, not a direct mapping to Redemption Animator. Preserve the native fields losslessly and do not emit them as Animator parameters without tracing the native consumer.

Detailed analysis: `Saidas/pxg_kdat_a4_field_distribution_analysis_20261223.md`.

CI run #122: https://github.com/SmiteBoost/pxgfiles/actions/runs/51382571916


## Direct-reader candidate audit: cases 100, 128 and 174 (CI run #123)

The same-numbered KDAT byte-pairs were tested against their native reader widths in the rebuilt physical gaps:

| Native case | Candidate tag | Native reader | Occurrences | Payload fits | Exact gap tail | Distinct object/group pairs |
|---:|---:|---|---:|---:|---:|---:|
| 100 | `0x0064` | U8 | 4,260 | 3,878 | 246 | 3,289 |
| 128 | `0x0080` | U32 | 33 | 33 | 0 | 17 |
| 174 | `0x00AE` | U64 | 17 | 16 | 0 | 10 |

Case 100 is the only one with substantial exact-tail evidence. Its 246 exact-tail U8 values are concentrated at 80 (151), 0 (53), and 70 (32), with the remaining values occurring only a few times. The matches span 58 KDAT object indices; 54/58 have a consistent value across all their exact-tail groups. This is stronger evidence for a real `0x0064 | U8` KDAT field, but the semantic name is still unknown.

The native case-100 handler converts the U8 to double, multiplies by a RIP-relative double constant, converts to float, and stores at ThingType offset `+0x8C`. A follow-up native audit is extracting the exact scalar constant before assigning any meaning (e.g. opacity/alpha is not yet proven).

Cases 128 and 174 have no exact-tail matches and remain weak/unconfirmed numeric candidates. Do not map them into DAT.

Detailed candidate analysis: `Saidas/pxg_kdat_direct_reader_case_candidate_analysis_20261223.md`.

CI run #123: https://github.com/SmiteBoost/pxgfiles/actions/runs/51383193941


## Case 100 scalar constant and parser vtables (CI run #51384334508)

The native case-100 handler multiplies its U8 payload by a RIP-relative double at RVA `0xFE5010`. The constant is exactly **0.01** (raw bytes `7b 14 ae 47 e1 7a 84 3f`), so the resulting member at ThingType offset `+0x8C` is `float(U8 * 0.01)`. This confirms a percentage-like scalar normalization, but not the field's semantic name. Keep it as an unnamed normalized scalar until downstream consumers are identified.

The corrected parser vtable scan found 21 candidates and now includes case 144's vtable at `0x121D740`. It still resolves zero MSVC RTTI descriptors: every candidate's preceding 4-byte locator slot contains `01 00 00 00`, not a valid COL RVA. This suggests the expected MSVC RTTI locator is absent/disabled or the vtable layout is nonstandard. The artifact retains vtable method target RVAs for subsequent disassembly.

Artifact `pxg-native-pe-loader-xrefs`: ID `17683663735`, SHA-256 `ff81d12eca0da51c1e550cf07c7b563b8def81da7dc9a754d48e021a1e6a5ec9`.
CI run #51384334508: https://github.com/SmiteBoost/pxgfiles/actions/runs/51384334508

## Itanium RTTI class identities and case-100 opacity result

Successful native workflow run #17 resolved **21/21** parser vtables and disassembled **84/84** virtual method targets. The native executable uses Itanium `type_info` pointers rather than the MSVC CompleteObjectLocator layout assumed by the earlier audit.

Relevant type identities:

| KDAT case/tag | Native RTTI holder type |
|---|---|
| case 144 / candidate tag `0x0090` | `holder<MarketData>` (`0x121D740`) |
| case 164 / candidate tag `0x00A4` | `holder<Animation>` (`0x121D980`) |
| case 103 / candidate tag `0x0067` | `holder<bool>` (`0x121DB00`) |
| case 134 / candidate tag `0x0086` | `holder<bool>` (`0x121DB00`) |
| case 174 (candidate tag `0x00AE` still weak) | `holder<unsigned long long>` (`0x121DBF0`) |

Case 100 reads a U8, multiplies by the native double constant `0.01` and stores a float at ThingType offset `+0x8C`. The pinned Redemption source defines `ThingAttrOpacity=100`, so the native meaning is opacity percent converted to 0.0-1.0. The `0x0064 | U8` KDAT candidate remains strongly supported by exact-tail concentration and per-object consistency, but should be confirmed by a sequential parse.

**Important Redemption 10.98 limitation:** the pinned reader has no payload-consuming `case ThingAttrOpacity` in `ThingType::unserialize`; it reads opacity from OTML. For client version 10.10+, serialized ID 101 maps to internal ID 100, but stock reader will not consume a following U8. Do not emit `101 + U8` into a stock `.dat`; either patch the target client's reader to consume U8 and multiply by `0.01f`, or keep this field outside the DAT format.

Case164 vtable correction: it is `0x121D980` (`holder<Animation>`). Vtable `0x121D920` is `holder<TPoint<int>>` used by cases125/163/166/167. The earlier vtable value for case164 was wrong.

Virtual slot 1 (`[vtable+8]`) is called when replacing a previously stored native extension node. The disassembly shows it destroys/releases the old holder (including the in-place string for MarketData); it does not interpret the serialized attribute's meaning.

Full type map and method evidence: `Saidas/pxg_native_parser_itanium_rtti_audit_20261223.md`.
Native workflow run #17: https://github.com/SmiteBoost/pxgfiles/actions/runs/51385898853


## Case 117 / candidate KDAT tag `0x0075` — ThingAnimationTypes

The parser switch case 117 has now been traced in the full native parser body. Its reader sequence is U16 count, `count` U32 values, U16, U8 normalized to bool. RTTI identifies the allocated node as `stdext::any::holder<ThingAnimationTypes>` and the node is linked at ThingType `+0x3A8`.

Expected payload size after the U16 tag is `5 + 4*count` bytes. This is a parser-derived wire shape; a dedicated physical KDAT gap audit is still needed to confirm exact occurrences, count distribution and record boundaries. The vector contents, trailing U16 and bool semantics are unknown and must remain opaque. Do not map this case to Redemption Animator or start phase yet.

Native layout details: `Saidas/pxg_native_case_object_layouts_20261223.md`.

Reproduction for the new case-117 gap audit: `py pxg_audit_kdat_case117_thing_animation_types.py --self-test`, then `py pxg_audit_kdat_case117_thing_animation_types.py` after rebuilding the physical group-gap manifest. The Python workflow now runs and uploads the CSV/Markdown audit with the other native KDAT attribute artifacts.
