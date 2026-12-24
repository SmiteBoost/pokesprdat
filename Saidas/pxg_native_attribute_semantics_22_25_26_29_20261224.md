# Native ThingType attribute semantics: cases 22, 25, 26 and 29

Date: 2026-12-24

## Result

The native parser handlers for cases 22, 25, 26 and 29 align with four named attributes in the pinned Redemption 10.98 DAT reader contract. This identification is based on the native parser's actual primitive reads, stores/holder types and the target reader's documented payload grammar:

| Native case | Target DAT attribute | Native payload | Native evidence | KDAT candidate example |
|---:|---|---|---|---|
| 22 | Light | U16 + U16 (4 bytes) | holder<Light>; two U16 reads | Item 841, `11 00 86 00` |
| 25 | Displacement | U16 + U16 (4 bytes) | two U16 reads, sign-extended to int and stored at ThingType +0x54/+0x58 | Item 4450, `F6 FF 86 00` |
| 26 | Elevation | U16 (2 bytes) | U16 read, sign-extended to int; holder<int> | Item 1775, `08 00` |
| 29 | MinimapColor | U16 (2 bytes) | U16 read; holder<uint16> in attribute slot 29 | exact examples below |

The target payload contract is from `pxg_write_redemption_1098_dat.py` and `Saidas/pxg_redemption_1098_dat_writer_contract_20261223.md`, pinned to OTClient source revision `bce8cd213cf2e309137f3be5d4431a562626971c`.

## Native parser evidence

Source: native PE xref artifact `pxg-native-pe-loader-xrefs`, artifact ID `17791295817`, Actions run `51641338014`. The parser is at PE RVA `0x28ECD0`; helper `0x470070` is the verified U16 reader.

### Case 22 — Light

- Switch target: RVA `0x28F11F`.
- Calls the U16 reader at `0x28F122` and `0x28F135`.
- RTTI maps case 22 to `stdext::any::holder<Light>` (vtable address point RVA `0x121D830`).
- Target DAT contract: serialized ID 22, Light, exactly two U16 fields (intensity and color).
- Joined candidate example: KDAT object 29, group 13, Item ThingType 841, exact single-group match; bytes `11 00 86 00` (17, 134).

### Case 25 — Displacement

- Switch target: RVA `0x28F088`.
- Calls the U16 reader at `0x28F08B` and `0x28F098`; each result is sign-extended with `cwde`.
- The values are stored at ThingType offsets `+0x54` and `+0x58`; the handler then passes attribute ID `0x19` (25) to the generic attribute insertion routine.
- Target DAT contract: serialized ID 25, Displacement, exactly two U16 fields.
- Joined candidate example: KDAT object 88, group 5, Item ThingType 4450, exact single-group match; bytes `F6 FF 86 00`. Native sign extension yields -10 and 134.

### Case 26 — Elevation

- Switch target: RVA `0x28F02B`.
- Calls the U16 reader at `0x28F02E`, sign-extends the result with `cwde`, and stages it at ThingType offset `+0x84`.
- The handler stores a `holder<int>` node in attribute-vector slot 26 (the slot address is vector-begin + `0xD0`, i.e. 26 eight-byte entries); RTTI maps case 26 to vtable address point RVA `0x121DB90`.
- Target DAT contract: serialized ID 26, Elevation, exactly one U16.
- Joined candidate example: KDAT object 44, group 4, Item ThingType 1775, exact single-group match; bytes `08 00` (8).

### Case 29 — MinimapColor

- Switch target: RVA `0x28EEE8`.
- Calls the U16 reader at `0x28EEEB`.
- The handler stores the U16 in a `holder<uint16>` node at the attribute-vector slot selected by `r12`; the dispatch setup sets `r12d` from the current U16 case value, so this is slot 29. RTTI maps case 29 to vtable address point RVA `0x121DBC0`.
- Target DAT contract: serialized ID 29, MinimapColor, exactly one U16.
- Four exact single-group candidate joins:
  - Item ThingType 3081: 129 (`81 00`).
  - Item ThingType 5775: 40 (`28 00`).
  - Item ThingType 6636: 41 (`29 00`).
  - Item ThingType 4828: 40 (`28 00`).
- The remaining joined rows are ambiguous; repeated values 90 and 215 are not promoted to unique ThingType assignments.

## What is now established

1. Native cases 22, 25, 26 and 29 have semantic names consistent with the pinned Redemption 10.98 serialized attribute IDs and payload widths.
2. Native handler evidence and RTTI independently agree with the target contract: Light, two-coordinate Displacement, Elevation and MinimapColor.
3. Cases 25, 26 and 29 also have at least one exact native ThingType/KDAT frame-group association; case 22 has one exact association. These are examples, not a complete object mapping.

## Limits

- The semantic identity of the native parser cases is stronger than the KDAT candidate-tag association. Candidate KDAT tags `0x0016`, `0x0019`, `0x001A` and `0x001D` still come from same-number/fixed-width physical-gap-tail heuristics; this report does not claim a sequential KDAT parser has been proven.
- The native frame snapshot remains partial (6,911 object bodies from 89,055 inventory slots). Missing joins are not negative evidence.
- Do not infer semantics for other cases from numeric equality alone. In particular, do not bulk-map the 185 switch values to Redemption attributes without per-handler evidence.
- No production DAT writer mapping is approved by this report.

## Reproduction inputs

- Native PE artifact `17791295817`: `thingtype_u16_dispatch.csv`, `xref_functions.json`, `thingtype_parser_vtable_rtti.csv`.
- Existing report: `Saidas/pxg_native_parser_itanium_rtti_audit_20261223.md`.
- Target reader contract: `Saidas/pxg_redemption_1098_dat_writer_contract_20261223.md`.
- Native/KDAT/ThingType joined examples: `Saidas/pxg_direct_reader_native_thingtype_crosswalk_20261224.csv` (generated by the workflow from the two attribute/crosswalk artifacts).
