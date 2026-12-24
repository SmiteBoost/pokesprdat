# Native generic ThingType attribute skip handler (2026-12-24)

## Finding

A large part of the 185-case switch does not have 120 independent payload readers. Exactly 120 case values share the handler at parser RVA 0x28EDD0. This handler looks up the current case ID in a native global tree, obtains a per-case payload-size value, optionally skips payload bytes, then stores the attribute as boolean true.

This explains why a simple fixed-width scan of same-number KDAT tags produces many false candidates: many cases use a generic skip rule rather than a dedicated typed reader.

## Control flow

The parser reads the U16 case ID before dispatch. The common handler then:

1. Loads the global tree header through the pointer referenced at instruction at parser RVA 0x28EDD0. The header fields used here are at +0x208 (sentinel) and +0x210 (root).
2. Searches the tree by comparing the current case ID (BP) with the U16 key at node offset +0x20. The node links are read from +0x10 and +0x18.
3. If no matching node exists, it stores boolean true for the current attribute and returns to the parser loop.
4. If a node exists, it reads a U16 value at node offset +0x22:
   - If the value is not 0xFFFF, it calls the native skip-N-bytes helper at RVA 0x46FF70 with that fixed byte count.
   - If the value is 0xFFFF, it reads a U16 from the stream using helper RVA 0x470070, then skips that many bytes using RVA 0x46FF70.
5. It then stores boolean true for the current attribute.

The skip helper and U16 reader RVAs are independently identified in the native PE helper audit. The observed tree layout is consistent with a native ordered map keyed by U16 case ID and carrying a U16 payload-size/length-mode value. The map contents and initializer have not yet been recovered, so do not assume a size for any specific case until the table is extracted.

## Cases sharing the generic handler

The 120 cases targeting RVA 0x28EDD0 are:

1-8, 11-21, 23-24, 27-28, 30-32, 34, 36-99, 106, 122, 136-143, 145-155, 157-160, 170, 175, 178, 180.

For these cases, the parser's storage type is boolean true after the configured payload is skipped. The per-case map determines whether there are no bytes, a fixed number of bytes, or a U16-length-prefixed byte block to skip.

## Two other large shared-handler groups

### Boolean holder, no direct payload reader

Nineteen cases share handler RVA 0x28EE50:

35, 101, 103, 107, 108, 110-114, 118-120, 123, 126-127, 134, 169, 183.

This handler allocates a holder<bool>, writes true, stores it in the attribute vector and destroys any previous holder. Its reachable block contains no stream-reader helper call.

### U16 holder

Seven cases share handler RVA 0x28EEE8:

0, 9, 10, 29, 33, 177, 179.

This handler reads one U16 and stores a holder<uint16> at the vector slot selected by the case ID. Other U16-reading cases (such as 26, 121 and 156) have separate handler targets and must be analyzed independently.

## Why this matters for the DAT work

- Do not interpret all 185 cases as unique payload grammars. At least 120 cases are routed through one generic flag-plus-skip mechanism.
- The global size map is now a concrete reverse-engineering target. Recovering its entries can replace heuristic payload-width guesses for those 120 cases.
- A generic case's stored boolean does not mean its wire record has no payload; the parser may skip fixed or length-prefixed bytes first.
- The KDAT gap-tail candidate scanner must not treat a matching numeric tag and a plausible suffix width as proof of a dedicated native attribute payload.
- The generic handler's boolean storage is not itself a Redemption DAT mapping. Any skipped payload may be PXG-specific and need explicit compatibility handling.

## Evidence and reproduction

- Native parser function: PE RVA 0x28ECD0.
- Common generic handler: RVA 0x28EDD0.
- Boolean-holder handler: RVA 0x28EE50.
- U16-holder handler: RVA 0x28EEE8.
- Native U16 reader: RVA 0x470070.
- Native skip-N reader: RVA 0x46FF70.
- Native PE xref artifact: pxg-native-pe-loader-xrefs, artifact ID 17791295817, Actions run 51641338014.
- The 185-case target and reachable-reader data are in Saidas/pxg_native_case_matrix_20261224.md and the corresponding generated CSV.

The next reverse-engineering step is to locate the global map's initializer and recover its U16 key/value entries. No payload-size values are assigned in this report.
