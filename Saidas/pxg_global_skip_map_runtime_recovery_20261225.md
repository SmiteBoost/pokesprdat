# Runtime global generic-attribute skip map recovered (2026-12-25)

## Result

The live PXG capture recovered the complete global skip-map table for this client load. The hook at `pxgme.exe + 0x2851B0` ran with a manager pointer exactly equal to the live `g_things` global pointer (`manager_matches_global_things=true`).

The loader read a U16 count of **67** entries. After the function returned, the manager tree reported **67** nodes, declared count 67, no traversal error, and no truncation. The ordered input entries and the independently traversed output tree match exactly, field-for-field.

This is the first runtime-confirmed recovery of the global map values for this captured client/data version.

## Recovered table semantics

Each table entry is a pair of U16 values: attribute/case ID and skip-size-or-mode.

For the generic handler at RVA `0x28EDD0`:

- If the case ID exists in the map and value is not `0xFFFF`, the parser skips exactly that many bytes.
- If the case ID exists and value is `0xFFFF`, it reads a U16 payload length and skips that many bytes.
- If the case ID does not exist in the map, the handler skips zero payload bytes and stores boolean true.

## Cross-check against the 120 generic cases

The verified generic-handler case list contains **120** cases. Cross-referencing it with the captured 67-entry global map gives:

- **22** generic cases with explicit map entries.
- **98** generic cases absent from the map; the native handler therefore skips zero payload bytes for those cases.

The 22 explicit generic entries are:

| Case | Map value | Wire behavior |
|---:|---:|---|
| 98 | 0xFFFF | U16 length + payload |
| 99 | 0xFFFF | U16 length + payload |
| 136 | 0xFFFF | U16 length + payload |
| 137 | 0xFFFF | U16 length + payload |
| 139 | 1 | skip 1 bytes |
| 141 | 0xFFFF | U16 length + payload |
| 142 | 4 | skip 4 bytes |
| 148 | 4 | skip 4 bytes |
| 149 | 1 | skip 1 bytes |
| 150 | 1 | skip 1 bytes |
| 151 | 3 | skip 3 bytes |
| 152 | 1 | skip 1 bytes |
| 153 | 7 | skip 7 bytes |
| 154 | 4 | skip 4 bytes |
| 155 | 1 | skip 1 bytes |
| 157 | 4 | skip 4 bytes |
| 158 | 0xFFFF | U16 length + payload |
| 159 | 0xFFFF | U16 length + payload |
| 160 | 0xFFFF | U16 length + payload |
| 170 | 0xFFFF | U16 length + payload |
| 178 | 0xFFFF | U16 length + payload |
| 180 | 2 | skip 2 bytes |

The 98 absent cases are listed in `pxg_global_skip_map_generic_cases_20261225.csv` with `has_map_entry=false` and `zero_bytes_skipped`.

## Full table and machine-readable analysis

- `pxg_global_skip_map_entries_20261225.csv`: all 67 recovered entries (already committed separately).
- `pxg_global_skip_map_generic_cases_20261225.csv`: all 120 generic cases, marking present vs absent entries.
- `pxg_global_skip_map_analysis_20261225.json`: runtime identity checks, input/tree cross-check, raw bytes, and full map entries.

## Capture integrity

- Reader cursor at table start: `14`.
- Buffered stream size: `5702091`.
- Runtime manager equals global pointer: `true`.
- Loader entry count: `67`.
- Post-load tree count: `67`.
- Declared tree count: `67`.
- Tree traversal error: `null`.
- Tree truncated: `false`.
- Input table equals output tree: `true`.

## Limits

This recovers the skip map used by the captured client load. It does not decode the semantic meaning of every skipped payload, nor establish how PXG-specific boolean attributes should map into Redemption 10.98. Treat it as client-version-specific evidence until another build is captured and compared.

No partial DAT or SPR output was modified.
