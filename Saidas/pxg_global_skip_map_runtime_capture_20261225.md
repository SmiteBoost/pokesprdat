# Runtime capture of the global generic-attribute skip map (2026-12-25)

## Validation result

The committed Frida capture `Saidas/pxg_global_skip_map_capture.jsonl` contains one complete call to native writer `0x2851B0`.

- The writer receiver matched the live pointer loaded from global slot RVA `0x1178990`: `manager_matches_global_things = true`.
- The stream was in buffered mode; table begins at reader cursor `14` (decimal) at writer entry.
- The U16 entry count is **67**.
- Raw table length: **270 bytes**, exactly `2 + count * 4`.
- The post-call manager tree declares **67** nodes and traversal visited **67**.
- The ordered stream records and in-memory tree entries match exactly, key and value at every index: **PASS**.
- Tree traversal error: `null`.
- Capture was stopped by keyboard interrupt after the complete event; Frida cleanup was confirmed.

## Value semantics

The parser's downstream behavior is already established:
- Values other than `0xFFFF` are fixed byte advances in the data stream.
- `0xFFFF` means the attribute payload begins with a U16 length, and the parser skips that many bytes.

Distribution:
- Fixed byte-skip entries: **41**
- U16-length-prefixed entries (`0xFFFF`): **26**
- Fixed skip-size frequency: `1`: 8, `2`: 11, `3`: 1, `4`: 15, `6`: 1, `7`: 1, `8`: 1, `11`: 1, `16`: 2.

## Captured mapping

The normalized table is stored in [`pxg_global_skip_map_entries_20261225.csv`](pxg_global_skip_map_entries_20261225.csv). Values are preserved exactly as captured; no inferred or synthetic rows are added.

## Scope and remaining work

This is a runtime capture of the global manager map from one successful `loadDat` invocation. It proves the 67 entries in that captured table and their byte-skip/length-prefix semantics. It does **not** prove that all 120 generic switch cases require distinct map entries: the parser's 120 case arms share lookup logic, while the captured table contains 67 keys. Cross-reference all 67 keys against the 185 native attribute dispatch cases and the 120 shared dynamic arms before treating coverage as complete.

The `loadDatExtra` caller at `0x287754` still needs independent investigation to determine whether it loads a second auxiliary map or replaces the same manager table. Also verify the capture against the exact client/data build used to generate final outputs.

No final DAT/SPR output was modified by this capture.
