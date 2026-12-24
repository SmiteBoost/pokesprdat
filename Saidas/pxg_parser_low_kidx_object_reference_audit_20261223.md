# Low-index KIDX references inside native ThingType frame groups

Date: 2026-12-23
Repository: `SmiteBoost/pokesprdat`

## Finding

The 8-byte frame-group reference tuple remains structurally consistent with:

```
u32 KIDX | u16 A | u16 B
```

However, the KIDX field is not always in the SPR-parent namespace (indices 2967 and above). Some native ThingType parser intervals contain low KIDX values in the first 2,967-entry namespace, whose entries resolve to KDAT offsets/object segments.

This means the parser's frame-group arrays can contain references to KDAT objects as well as references to SPR parent streams. The corrected SPR-reference exporter intentionally filters to KIDX >= 2967; that filter is appropriate for extracting direct SPR-parent references, but it does not account for low-index KDAT-object references.

## Byte-level examples

### Item 100 — 16 low-index references

The runtime parser capture maps Item 100 to KDAT bytes `[308,459)`, inside KDAT offset envelope index 2 (`[235,1131)`). The record dump gives the parser interval at local bytes `[73,224)`.

At local offset 87, the interval contains a valid group marker and descriptor:

- marker: `FF FF`
- dimensions/pattern descriptor: `01 01 01 04 04 01 01`
- cardinality: 16 entries

The 16 consecutive 8-byte entries decode as the following `u32 KIDX | u16 A | u16 B` tuples:

- KIDX values: 1 through 16
- A: 0 for every entry
- B: 0 for every entry

For example, the first tuple is `01 00 00 00 00 00 00 00` (KIDX=1, A=0, B=0), and the last is `10 00 00 00 00 00 00 00` (KIDX=16, A=0, B=0). These are not high-range SPR KIDX indices.

### Item 110 — direct low KIDX 82

The runtime parser capture maps Item 110 to bytes `[1200,1221)`, inside offset envelope index 3. Its group payload contains the 8-byte tuple:

`52 00 00 00 01 00 00 00`

which decodes as KIDX=82, A=1, B=0.

The existing KDAT object segment manifest resolves KIDX object 82 to:
- KDAT record index 81
- record offset 172120
- local segment `[3070,3169)`
- absolute KDAT interval `[175190,175289)`

This is a concrete low-KIDX-to-KDAT-object resolution. It does not yet explain the semantic role of object 82 or whether it should be recursively expanded into final SPR references.

## What is established

1. The 8-byte tuple layout `u32 KIDX | u16 A | u16 B` is present in native parser-consumed group data.
2. KIDX values below 2967 are present in these tuples; they are not direct indices into the 291,937-entry SPR-parent mapping.
3. At least one low value (KIDX 82) resolves to a KDAT object segment through the existing object manifest.
4. Therefore, a parser-to-KDAT audit that only searches for KIDX >= 2967 will miss a distinct low-index reference class.

## What remains unknown

- Whether low KIDX references represent nested ThingType resources, reusable frame-group objects, aliases, or another resource class.
- Whether low-index references should be recursively expanded, preserved as a separate DAT relation, or resolved through a native lookup path.
- Whether A/B have identical placement semantics for low and high KIDX namespaces.
- Whether the low-index namespace contains sentinels or unresolved entries; do not assume every value is a valid object segment.

Do not append low KIDX values to the SPR reference export or treat them as sprite IDs. Preserve the raw KIDX/A/B tuple and its namespace until the native consumer is traced.

## Next step

Audit every parser-consumed group in the 4,687-row attempt-2 capture and classify each tuple by KIDX namespace:
- low KIDX: 0..2966 (KDAT object-pointer namespace);
- high KIDX: 2967..294903 (SPR-parent namespace);
- invalid/out-of-range or structurally unparsed.

For low KIDX values, join to the object-pointer table and inspect whether the referenced KDAT object contains a valid frame group, further low references, or high SPR references. Build a recursion graph with cycle detection; do not recursively expand anything into production DAT until native behavior confirms the relationship.

## Evidence sources

- `Saidas/pxg_thingtype_parser_kdat_join_attempt2.jsonl`
- `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv`
- `Saidas/pxg_kdat_record_dump/kdat_records.jsonl`
- `Saidas/pxg_kdat_object_segments.csv`
- `Saidas/pxg_kdat_object_segmentation_20261222.txt`
