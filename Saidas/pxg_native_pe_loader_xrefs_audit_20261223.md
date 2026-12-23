# Native ThingType parser and switch-case audit

Date: 2026-12-23

## Confirmed reader helper primitives

Disassembly of the called helper bodies in the PE64 run confirms the following native read operations from the same stream state object:

| Helper RVA | Width / action | Evidence in body |
|---:|---|---|
| 0x46FFB0 | U8 | Reads one byte at cursor + offset, increments cursor by 1. |
| 0x470070 | U16 | Reads one little-endian word, increments cursor by 2. |
| 0x470130 | U32 | Reads one dword, increments cursor by 4. |
| 0x470240 | U64 | Reads one qword, increments cursor by 8. |
| 0x470320 | length-prefixed byte string | Calls U16 helper, uses that length to allocate/read exactly N bytes, then null-terminates. |
| 0x46FF70 | skip N bytes | Adds supplied length to the cursor and delegates to bounds-checked skip/read logic. |

These are now verified from instruction bodies rather than inferred only from call frequencies.

## Attribute switch table

The candidate ThingType routine at RVA 0x28ECD0 compares the U16 value with 0xFFFF (terminator) and 0x00B8 (maximum supported case), then resolves a signed 32-bit relative jump table. The scanner now parses all 185 entries from that table, records each case value and target RVA, and captures the first basic block at each target when it can be mapped into the full function disassembly.

The outputs switch_tables.json and switch_cases.csv should be used as the current per-attribute case map. The value is a candidate wire/serialized attribute ID only: case payload semantics still need to be confirmed by inspecting the branch's primitive reader calls and comparing with the pinned 10.98 reader.

## Limits

This makes the native case dispatch explicit, but it does not yet assign every case a semantic name or produce the final KDAT-to-ThingType mapping. A valid switch table can contain default/common handlers or aliases; preserve duplicate target counts and do not assume one unique code block per numeric ID.
