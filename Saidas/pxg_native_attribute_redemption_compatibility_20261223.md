# Native attribute types and Redemption compatibility audit

Date: 2026-12-23

## Confirmed native parser-to-KDAT associations

Evidence is combined from the parser U16 dispatch table, direct reader fingerprints, physical KDAT gap scans, Itanium RTTI, and the pinned Redemption 10.98 reader contract.

| Native case | KDAT candidate | Native representation | Confidence / limit |
|---:|---:|---|---|
| 100 | 0x0064 | U8 multiplied by 0.01 and stored as float at ThingType +0x8C; pinned Redemption enum identifies internal property as opacity | Strong association; sequential KDAT parse still desirable |
| 103 | 0x0067 | zero-payload holder<bool>, value true | Strong wire-shape association; semantic flag name unknown |
| 134 | 0x0086 | zero-payload holder<bool>, value true | Strong wire-shape association; semantic flag name unknown |
| 144 | 0x0090 | U16 size, U16-length-prefixed string, U64, U64, bool, bool; holder<MarketData> | Strong structural association; two U64 and first bool semantics unknown |
| 164 | 0x00A4 | U8, bool-U8, U16; holder<Animation> | Exact payload-width match and strong phase correlation; field names/units unknown |

## Critical stock Redemption 10.98 compatibility issue

The pinned target reader remaps serialized attribute ID 101 to internal ThingAttrOpacity (100) for client versions 10.10+, but the ThingType::unserialize switch does not consume a U8 payload for opacity. The native PXG parser does consume one byte and applies 0.01 scaling. Therefore writing `101 | U8` into an unmodified Redemption 10.98 DAT is unsafe: the byte remains unread and the subsequent frame-group parser becomes desynchronized.

Safe choices are: (1) patch the target reader to consume U8 and set opacity to `float(value) * 0.01f`; (2) preserve opacity outside DAT (for example, in an explicitly supported sidecar/OTML path); or (3) omit it only if the user accepts loss of that property. Do not silently serialize the byte into stock DAT.

## Other custom attributes remain opaque

- Case 164's first byte is only 0 or 1 in the exact-tail sample, but native code stores it as U32; the second byte is normalized to bool; the final U16 has timing-like values. The 1,345/1,369 exact-tail records precede multi-phase groups. This does not prove the fields map to Redemption Animator parameters.
- Cases 103/134 are native bool holders with no serialized payload; do not invent stock ThingAttr names or payload bytes.
- Case 144's strings are PXG taxonomy labels (e.g. Furnitures, Toys, Addons, Held Items), not the four Redemption ThingType categories. Preserve the two U64 fields and flags as opaque metadata.
- Cases 128 and 174 remain weak/unmatched KDAT tag candidates despite their native U32/U64 readers.

## Source reports and reproducibility

- Saidas/pxg_native_parser_itanium_rtti_audit_20261223.md
- Saidas/pxg_native_case_to_kdat_tag_crosswalk_20261223.md
- Saidas/pxg_kdat_a4_field_distribution_analysis_20261223.md
- Saidas/pxg_kdat_case144_value_field_analysis_20261223.md
- Saidas/pxg_kdat_direct_reader_case_candidate_analysis_20261223.md
- Saidas/pxg_redemption_1098_dat_writer_contract_20261223.md
- Python CI runs #88, #90 and #91 passed; native PE run #21 passed its static scanner workflow.

These are attribute-level decoding and compatibility results only. They do not establish ThingType category/ID ownership for all KDAT objects, low-KIDX expansion behavior, A/B crop placement, or final SPR/DAT completeness.