# Native ThingType parser capture: correlation experiment

Date: 2026-12-23

## Current result: parser ABI and reader cursor are statically mapped

The earlier version of this note treated the RCX object snapshot at parser entry as a possible source of category/ID fields. That interpretation is superseded: the native function prologue writes those fields after the Frida `onEnter` hook has fired. Therefore, an RCX snapshot captured at entry must not be used to infer category or ID.

See the instruction-level report: [Native ThingType parser arguments and InputMessage cursor](pxg_thingtype_parser_input_cursor_20261223.md).

Confirmed parser contract at RVA `0x28ECD0`:

- RCX: destination ThingType pointer.
- EDX: category-local ThingType ID, written to `ThingType+0x20`.
- R8B: ThingCategory enum, written to `ThingType+0x1C`.
- R9: pointer to the InputMessage shared-object wrapper; the parser dereferences its first QWORD before reading the attribute stream.

The U16 reader at RVA `0x470070` confirms the InputMessage fast-path layout:

- `+0x48`: byte cursor.
- `+0x50`: buffer length.
- `+0x58`: data pointer.
- `+0x4D`: mode flag; nonzero selects an alternate reader path through `+0x40`.

## Updated probe and analyzer

`pxg_capture_thingtype_runtime.py` now records the named parser arguments, InputMessage pointer/cursor/length/mode, a bounded byte window at the current cursor, and post-return category/ID fields plus cursor position.

`pxg_analyze_thingtype_parser_capture.py` now prefers the parser ABI arguments and joins entry/leave events by sequence. It marks legacy captures that lack named arguments as `legacy_entry_snapshot_unverified`; it does not treat pre-prologue RCX bytes as identity proof. It also searches the captured cursor byte window against the decrypted file `Saidas/pxg_kdat_decrypted/things.kdat` (default `--kdat` path), trying the longest available window down to 32 bytes. In nonzero InputMessage mode, it separately uses the `candidate_bytes_at_data_ptr_cursor_hex` diagnostic window; this remains diagnostic until it matches the decrypted KDAT at a consistent source offset. It then maps each candidate absolute offset into `Saidas/pxg_kdat_object_segments.csv` (default `--segments` path) using `kdat_record_offset + local_start/local_end`. The CSV reports exact/ambiguous match counts, KDAT object/record indices, physical segment ranges, and candidate InputMessage buffer-base offsets; the summary records KDAT hash and segment-row count.

The next join is not based on event order. Match `bytes_at_cursor_hex` against the decrypted KDAT bytes, verify a unique source offset and segment boundary, then preserve the native `(category, ID, destination pointer)` tuple as the ThingType mapping.

## Exact capture command

Close running PXG client processes first, then from the repository root run in PowerShell:

```powershell
py -m pip install frida==17.5.1
py pxg_capture_thingtype_runtime.py --spawn --duration 450 --max-events 10000 --dump-bytes 0x100 --output Saidas/pxg_thingtype_parser_kdat_join_attempt3.jsonl
```

The probe uses the configured `pxgme.exe` path by default. If the executable has moved, pass `--exe "C:\\full\\path\\to\\pxgme.exe"`.

After capture:

```powershell
py pxg_analyze_thingtype_parser_capture.py --input Saidas/pxg_thingtype_parser_kdat_join_attempt3.jsonl --kdat Saidas/pxg_kdat_decrypted/things.kdat --segments Saidas/pxg_kdat_object_segments.csv --output-dir Saidas/pxg_thingtype_parser_kdat_join_attempt3_analysis_decrypted
```

If spawn fails because the local launcher supplies required arguments/environment, open PXG normally and rerun the probe without `--spawn` immediately before triggering a supported data reload. Record the exact action used; do not invent reload commands.

## Required validation before claiming a crosswalk

1. At least one parser enter/leave pair has matching post-return category and ID fields.
2. The InputMessage mode flag is recorded; direct cursor offsets are interpreted only for mode 0.
3. The captured byte window has exactly one match in the decrypted KDAT source (or a fully explained copied subrange). For nonzero mode, the diagnostic data-pointer window must also have a consistent buffer-base offset across adjacent parser calls.
4. The byte-window match is unique (prefer the full 0x100-byte window); its source offset maps to exactly one validated physical KDAT segment and the cursor progression is consistent with parser consumption.
5. Duplicate/conflicting `(KDAT segment, category, ID)` assignments are rejected or explicitly explained.
6. The resulting CSV preserves source offset, KDAT object/record/segment, group offsets where known, category, ID, destination pointer, cursor before/after, byte-window match count and confidence.

## Current limitation

The ABI and fast-path cursor layout are established statically, and attempt-2 provides 2,336 strict Item KDAT-segment → native ThingType mappings. The updated-executable nonzero-mode diagnostic window still needs a fresh capture and byte-match validation; the candidate ClientID crosswalk remains non-production. No final matching `.spr` + `.dat` pair exists yet.
