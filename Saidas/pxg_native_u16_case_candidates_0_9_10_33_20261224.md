# Native U16 cases 0, 9, 10 and 33: compatibility candidates (2026-12-24)

## Scope

This note compares four native parser cases that share the same U16-to-`stdext::any::holder<uint16>` handler with the pinned Redemption 10.98 DAT reader contract. It deliberately separates native payload facts from candidate KDAT tag associations.

Native evidence comes from artifact `pxg-native-pe-loader-xrefs` (ID `17791295817`, run `51641338014`), especially `thingtype_u16_dispatch.csv`, `xref_functions.json` and the RTTI table. Target payload definitions come from `Saidas/pxg_redemption_1098_dat_writer_contract_20261223.md`.

## Shared native handler

Cases 0, 9, 10 and 33 all dispatch to parser RVA `0x28EEE8`. The handler:
- reads one U16 at `0x28EEEB`;
- uses the current case value as the `std::vector<std::any>` slot index (`r12d`);
- creates a 16-byte `holder<uint16>` node and stores the U16 at node offset +8;
- uses vtable address point RVA `0x121DBC0`, whose RTTI type is `stdext::any::holder<uint16>`.

This establishes one U16 payload for each of these native cases. It does not, by itself, identify the semantic field.

## Target-contract comparison and KDAT candidate evidence

| Native case | Redemption 10.98 contract at same ID | Exact-tail KDAT candidates | Native-group join | Assessment |
|---:|---|---:|---|---|
| 0 | Ground speed, U16 | 2,887 across 510 objects | 8 rows, 5 exact, 3 ambiguous | Low confidence: tag 0x0000 is extremely noisy and likely includes unrelated zero-valued data. |
| 9 | WritableOnce max text length, U16 | 10 across 8 objects | 2 exact rows: Item ThingTypes 3289 and 3290, each U16=134 | Plausible compatibility candidate; still needs sequential KDAT parse or consumer confirmation. |
| 10 | FluidContainer, no payload | 15 across 8 objects | No join in the partial native snapshot | Important counterexample: native case 10 consumes U16, while target ID 10 consumes no payload. Do not map by numeric ID alone. |
| 33 | Cloth slot, U16 | 2 across 2 objects | No join in the partial native snapshot | Payload shape is compatible, but KDAT evidence is currently too sparse. |

Case 0's eight joined rows include values 0, 256, 134 and 24. The high number of exact-tail candidate records (2,887) makes this tag unsuitable as a direct semantic match without additional parser evidence.

Case 9's two exact joins are:
- Item ThingType 3289, KDAT object 1, group 7, U16 value 134.
- Item ThingType 3290, KDAT object 1, group 8, U16 value 134.

Case 10's mismatch is especially useful as a guardrail: even when the native case number equals a target DAT ID, the payload grammar can differ. The native parser's 185-case switch is not a one-to-one copy of the target DAT attribute table.

## Conclusion

- Native reader grammar is established for all four cases: one U16 stored as `holder<uint16>`.
- Case 9 has the strongest KDAT candidate evidence of this set, with two exact native ThingType/group joins.
- Case 0 is a high-noise control; case 33 has too few candidate rows; case 10 conflicts with the target reader's no-payload contract.
- Do not promote cases 0, 9, 10 or 33 into a production DAT mapping yet.
