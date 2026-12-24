## Runtime vector insertion capture — first validation passed (2026-12-23)

The user committed `Saidas/pxg_thingtype_vector_insert_validation.jsonl` (6.0 MB). It contains 1,000 parser-enter, 1,000 parser-leave and 1,000 vector-insert events, all on one thread, for Item IDs 100–1099. All 1,000 insertions pass parser correlation, category/ID validation, vector layout, `slot == begin + ID*8`, live-vector bounds and stored-pointer identity; zero read errors. This is a bounded Item-only validation, not a complete four-category load.

The validator originally had an ASLR bug: it tested the absolute return address as though it ended in the bare RVA. Commit `158fb87e17d8703d3e27c3e4778243331a43ad14` fixes the check using `ready.base + 0x28ACE1`, updates default paths to this capture, and extends the self-test. Run:
```powershell
py pxg_analyze_thingtype_vector_insert_capture.py
```
Next: capture with larger limits through complete startup and confirm categories 0–3; then correlate parser cursor windows with the decrypted KDAT physical segments. KDAT ownership and low/high KIDX dispatch remain unresolved.


## P0 static finding — native ThingType parser confirms KIDX/A/B wire tuple (2026-12-23)

Parser `0x28ECD0..0x2921AD` reads every reference as U32 (`0x470130`), U16 (`0x470070`), U16 (`0x470070`) at `0x291340..0x291358`, then writes three U32 fields at native entry offsets 0/4/8 with a 12-byte stride. Thus the KDAT 8-byte wire tuple `u32 KIDX | u16 A | u16 B` is directly confirmed by the native parser; A/B are widened, not signed or normalized in this loop. The number of records is the product of five U8 pattern/count fields at ThingType offsets `+0x70,+0x74,+0x78,+0x7C,+0x80`. Native vector begins at `ThingType+0xB0`. Report: `Saidas/pxg_native_thingtype_kidx_ab_reader_20261223.md`. Do not confuse this with KIDX resolution: parser copies low and high KIDX values into the same field, and the downstream consumer remains unknown. Next highest-value static task: find all code readers of the `+0xB0` vector and follow the KIDX value into low-object/high-parent dispatch.

## Next runtime validation — post-parser vector insertion hook (2026-12-23)

The probe `pxg_capture_thingtype_runtime.py` now offers `--capture-vector-insertions`, an opt-in hook at RVA `0x28ACF9`, immediately after the ThingType pointer store in the four-category loader. It records R14D category, EDI ID, RSI object pointer, RBP vector header, R12 slot, vector begin/end/capacity and the stored pointer, and correlates to parser return RVA `0x28ACE1`. It is bounded by `--max-vector-events` and remains off for ordinary captures. Run exactly as documented in `Saidas/pxg_thingtype_vector_insert_capture_plan_20261223.md` (450 sec, max 10,000). No capture result exists yet. Expected invariants: `slot == vector_begin + ID*8`, stored pointer equals parsed ThingType pointer, category/ID match the parser leave event. This verifies insertion only; KDAT ownership and low/high KIDX semantics remain open.

## Updated executable identity and parser caller revalidation (2026-12-23)

The user confirmed that repository-root `pxgme.exe` is the updated client used in runtime capture. Its 20,762,624-byte disk length must not be compared as if it were the same metric as Frida's 21,606,400-byte loaded module/image extent. Native PE workflow #21 artifact 17724482618 was reviewed. It contains two direct parser callsites (`0x288239`, `0x28ACDC`); the latter is in the full four-category vector insertion loop. Item starts at ID/index 100; Creature, Effect and Missile start at 1. Vector headers are 0x18 bytes and shared pointers are 8 bytes. Details and limitations: `Saidas/pxg_native_pxgme_updated_binary_revalidation_20261223.md`. No new runtime capture is required to reproduce these static facts. The native low/high KIDX resolver remains open.

## Corrected sprite-export and candidate reachability result (2026-12-23)

GitHub Actions run `51480441714` completed successfully with the corrected KDAT sprite exporter and candidate reachability artifacts. Follow-up run `51480506007` also passed the Python compile and self-test workflow after the graph field-label correction.

- Corrected physical export: 21,194 groups, 55,258 KIDX/A/B references, 291,937 high-KIDX parent mappings available, 29,613 outer parents used, 29,613 native sprite IDs.
- 32x32 legacy expansion model: 172,697 padded DAT slots; largest group 3,136; zero groups exceed 4,096 slots. This is numeric feasibility only; crop order, A/B placement and alpha handling remain unresolved.
- Candidate reachability from 91 strict source-object roots: 847 direct low-KIDX edges, 3,039 recursive low-KIDX edge occurrences, 1,295 combined unique object edges.
- 12,921 candidate sprite-reference rows: 3,146 direct and 9,775 transitive; 79/91 roots have at least one candidate (75 direct, 29 transitive, overlap25); 12 roots have none.
- Candidate rows cover 322 reachable KDAT objects, 8,745 distinct high KIDX values and 6,866 computed native sprite IDs.

The candidate CSV inherits the corrected export's parent/native-ID resolution and preserves raw A/B. The 9,775 transitive rows remain hypotheses until the native low-KIDX consumer is traced. The earlier one-hop artifact using the 2026-12-22 manifest is superseded and must not be used for final counts. Details: `Saidas/pxg_kdat_physical_export_audit_20261223.md` and `Saidas/pxg_low_kidx_candidate_sprite_reachability_20261223.md`.

## Native KIDX resolver narrowing scan

`pxg_scan_native_pe_loader_xrefs.py` now scans executable code for immediate operands 2,967 (`0xB97`), 294,904 (`0x47FF8`) and 294,903 (`0x47FF7`), exporting each match with function bounds and nearby disassembly. Native PE CI uploads `kidx_namespace_constant_xrefs.json/csv`. Report: `Saidas/pxg_native_kidx_namespace_constant_scan_20261223.md`.

Do not infer resolver semantics from a constant match alone. The checked-in binary is older/smaller than the updated runtime executable reported by the capture; exact-binary validation is still required. Native PE workflow #19 failed because the report list was not closed; commit `f9af84a97810` fixed that delimiter, and commit `6b28ae5a93fc` separated the following KIDX xref loop after a second syntax issue was found. Follow-up native PE workflow #21 (run `51479464741`) and Python workflow #87 (run `51479492988`) are in progress; verify them before relying on scan output.

---

## Recursive low-KIDX object graph result (2026-12-23)

Report: `Saidas/pxg_low_kidx_object_graph_audit_20261223.md`.
Tool: `pxg_audit_low_kidx_object_graph.py` (Python syntax CI includes a synthetic self-test).

The 2,713 low-KIDX references from parser groups (1,568 distinct roots) expand structurally to 1,697 object nodes: 1,696 resolved and one unresolved (KIDX 2). There are 1,229 unique object edges / 3,039 low-reference occurrences, 10,371 accepted groups inside closure objects, and 23,271 high-range KIDX tuple candidates (17,716 distinct), not all reconciled with the stricter corrected physical-group export. The candidate graph is acyclic, has no self-edges, reaches depth 4, and discovers 129 objects beyond the direct roots. 613 objects contain high SPR refs; 199 contain further low refs. KIDX 0 has fan-in 134 but no accepted group; do not call it a null sentinel without native evidence.

This graph is structural only: it follows accepted FF FF groups and valid KIDX/A/B tuples, not unframed preambles or opaque PXG payloads. It does not prove native recursive expansion. Next: compare this graph with native consumer behavior, especially Item 383's mixed two-layer group, KIDX 171, KIDX 0, and unresolved KIDX 2. Preserve A/B on all edges and do not flatten into production DAT yet. The separate parser-source-object → low-KIDX-target graph admits source edges only from `unique_full_containment` rows with exactly one numeric source object index; partial-overlap, multi-object and outside-segment sources remain unresolved.

---

## Candidate sprite reachability audit

Added `pxg_audit_low_kidx_candidate_sprite_reachability.py` and CI build/upload steps. It starts from the 91 strict Item-ID KDAT object roots and combines (1) direct parser-source-object → low-KIDX edges from `pxg_analyze_parser_group_kidx_graph.py` with (2) recursively scanned KDAT object → object edges from `pxg_audit_low_kidx_object_graph.py`. It then performs cycle-safe BFS and joins each reachable object to the high-KIDX sprite-reference manifest. This avoids stopping at one hop when a target object is not itself one of the 91 strict source objects. Outputs: `summary.json`, `object_reachability.csv`, and `candidate_sprite_references.csv` under `Saidas/pxg_low_kidx_candidate_sprite_reachability_20261223/`.

This is only a candidate join. Do not assume the native renderer recursively expands low-KIDX objects or promote the transitive references into production DAT/SPR without tracing the native consumer and validating the output against runtime captures. Report: `Saidas/pxg_low_kidx_candidate_sprite_reachability_20261223.md`.

---

## Next required runtime capture — updated Item range with nonzero-mode diagnostic bytes

The current updated-executable trace covers Item IDs 100–6,062 and stops near cursor 256,025 (about 4.5% of the 5.7 MB input). The updated probe now records a diagnostic `data_ptr + cursor` window when InputMessage mode is nonzero. This window is not authoritative until it matches the decrypted KDAT at a stable source offset and maps to exactly one validated physical segment.

The next targeted capture should extend beyond candidate NewServerIds 6,080 and 7,477–8,062. The previous rate was about 19.9 parser calls/second, so 450 seconds should capture roughly 8,900 Item IDs if the load continues at that rate. It is not expected to reach Creature/Effect/Missile; the static loader parses the Item vector first.

Run from the repository root with PXG closed:

```powershell
py pxg_capture_thingtype_runtime.py --spawn --duration 450 --max-events 10000 --dump-bytes 0x100 --output Saidas/pxg_thingtype_parser_kdat_join_attempt3.jsonl
py pxg_analyze_thingtype_parser_capture.py --input Saidas/pxg_thingtype_parser_kdat_join_attempt3.jsonl --kdat Saidas/pxg_kdat_decrypted/things.kdat --segments Saidas/pxg_kdat_object_segments.csv --output-dir Saidas/pxg_thingtype_parser_kdat_join_attempt3_analysis_decrypted
```

Do not overwrite attempts 1 or 2. Commit the raw JSONL and the analyzer's `parser_capture_summary.json` / `parser_thingtype_candidates.csv`. The analyzer's default KDAT is the decrypted file, but the command passes it explicitly to prevent accidentally searching the encrypted `assets/things/things.kdat` container.

## New structural finding — ThingType groups use low and high KIDX namespaces (2026-12-23)

Read `Saidas/pxg_parser_group_kidx_namespace_audit_20261223.md` and tool `pxg_audit_parser_group_kidx_namespaces.py`.

All 4,687 attempt-2 parser intervals were scanned. 3,080 contain one accepted frame group: 1,218 low-KIDX-only, 1,840 high-KIDX-only and 22 mixed; 1,607 have no accepted group. The group tuple remains `u32 KIDX | u16 A | u16 B`, but KIDX values 0..2966 point into KDAT object pointers while 2967..294903 point into SPR parents. Counts: 2,713 low references (2,712 resolve to object segments, one unresolved) and 6,454 high SPR-parent references. The sole unresolved low target is KIDX 2: its pointer-map row has decoded offset 4 but no physical record/segment, and 2 is the only missing index in the 0..2966 segment manifest. Do not confuse KIDX index 2 with physical record ordinal 2 (`Stones`); its runtime meaning is still unknown. Item 100 references low KIDX 1..16; Item 110 references KIDX 82, which resolves to object 82; Item 105 references high KIDX 270248; Item 383 contains a two-layer mixed group with alternating low/high references.

This explains why the 55,258-row high-KIDX SPR export is not a complete description of all ThingType group payloads. Preserve low KIDX tuples separately; do not treat them as sprite IDs or flatten them until the native lookup behavior is known. The strict 2,336 parser-to-object mappings remain unchanged. Next: the namespace scanner now exports every raw low/high tuple to `thingtype_group_kidx_references.csv`; `pxg_analyze_parser_group_kidx_graph.py` builds the source-object → low-KIDX-target graph, detects cycles/fan-in and preserves unresolved source/target rows. CI also runs the candidate sprite reachability closure from the 91 strict roots. Do not promote transitive sprite rows until the native consumer is traced.

---

## Attempt-2 verified object ranges pass global consistency audit

Run `py pxg_audit_parser_crosswalk_object_ranges.py` (synthetic test: `--self-test`). Report: `Saidas/pxg_parser_crosswalk_object_range_audit_20261223.md`.

All 91 KDAT objects in the attempt-2 verified crosswalk map to contiguous native Item ID ranges, with no overlapping ranges or duplicate IDs. The 2,336 verified IDs span 110–4,733; 89 gaps contain 2,288 unassigned IDs inside that envelope. The complete parser crosswalk has 4,687 unique Item IDs (100–4,786), and the verified IDs exactly equal the 91-object summary. The remaining 2,351 IDs partition into 2,288 interior gaps, 10 lower-edge IDs (100–109), and 53 upper-edge IDs (4,734–4,786). KDAT object-index order is not native ID order (object 1 → 386–400; object 3 → 110–131).

This is a consistency check only; do not interpolate. The 193 partial-overlap and 2,158 outside-known-segment parser intervals remain unresolved. Python CI run #57 (ID `51477783395`) passed compilation, the synthetic partition test and the committed crosswalk audit. The full workflow remains in progress through later evidence-generation steps.

---

## Static ThingType loader now proves all four category ID/index loops

Read `Saidas/pxg_native_thingtype_parser_callers_20261223.md`. Native PE workflow #15 found two direct parser callers; follow-up workflow [#51476847424](https://github.com/SmiteBoost/pokesprdat/actions/runs/51476847424) passed and the scanner now preserves full caller-function instruction arrays.

The complete caller `0x28A7B0..0x28B444` shows a category loop R14D=0..3 and an inner category-local ID/index loop. It passes EDI as parser EDX (ID), R14D as parser R8D (category), RCX as destination ThingType pointer and R9 as InputMessage wrapper. After parsing it stores the object pointer at `vector_begin + index*8`, advances the ID/index, and then moves to the next 24-byte vector header.

Category starts:
- Item (0): ID/index 100.
- Creature (1): ID/index 1.
- Effect (2): ID/index 1.
- Missile (3): ID/index 1.

This proves the native category-local ID equals its vector index for this static loader path; it does not prove KDAT ownership for every slot. Attempt-2 still has only 2,336 strict KDAT-segment-to-Item-ID mappings.

`pxg_build_getthingtypes_id_inventory.py` now emits `native_thingtype_id`, `id_assignment_basis` and `id_assignment_verified_by_static_loader` while retaining the older candidate field for compatibility. The builder self-test checks the four-category assignment and the expected 89,054 ordinary IDs plus 103 sentinel slots. Updated attempt-4 report: `Saidas/pxg_getthingtypes_runtime_attempt4_full_vector_inventory_20261223.md`.

Caveat: the static workflow analyzed the 20,762,624-byte checked-in executable; the updated runtime executable is 21,606,400 bytes. Matching return RVA `0x28ACE1` is a correlation, not binary identity. Re-scan the exact updated executable before assuming its surrounding caller code is identical.

Next: use the index contract to validate all four runtime vectors and focus on the remaining KDAT object/group ownership, attribute, frame-group and SPR decode problems. Do not create KDAT ownership rows by equating object index with native ID.

---

## New follow-up — KIDX-derived KDAT offset-envelope audit (2026-12-23)

Report: `Saidas/pxg_parser_capture_attempt2_record_envelope_audit_20261223.md`.
Reproducible script: `pxg_audit_parser_kdat_offset_envelopes.py` (Python syntax CI includes its self-test).

Against the complete 2,967-row KDAT offset-envelope table, 4,564 parser intervals are wholly inside one envelope, 123 cross envelope boundaries, and none are outside all envelopes. Important: these envelopes are derived from unique KIDX offsets; they are not independently proven native ThingType record boundaries. Cross-tab: 2,336 strict full KIDX-segment containments are inside one envelope; 90 of 193 partial overlaps are inside one envelope and 103 cross envelopes; of 2,158 outside-known-segment intervals, 2,138 are inside one envelope and 20 cross envelopes.

The 2,138 outside-segment calls split into 909 intervals before the first KIDX-derived segment in 63 envelopes that have segments, plus 1,229 intervals in 28 envelopes with no segment. None of the 909 are after the last segment or between segments. This supports, but does not prove, that KIDX pointers index sprite-reference subregions rather than complete ThingType serialization. The first nine parser calls (Item IDs 100–108) lie in envelope index 2 (`[235,1131)`). The 123 cross-envelope intervals consume 17..819 bytes (median 73). Preserve the 2,336 strict mappings; envelope membership alone does not prove KIDX object ownership. Next: inspect parser field reads and representative prefixes, then explain boundary crossings. No new capture required yet.
---

## Latest P0 result — runtime parser stream maps to decrypted KDAT

The attempt-2 raw capture is committed at `5f0503e0fbf261d7a3d550d911aa55a101ed3724`. Critical correction: use `Saidas/pxg_kdat_decrypted/things.kdat`, not `assets/things/things.kdat` (encrypted container). The decrypted file is 5,702,099 bytes; its 5,702,091-byte payload exactly matches InputMessage buffer length after the 8-byte header.

All 4,687 captured 256-byte windows match the decrypted KDAT at `cursor + 8`; 4,502 are globally unique, 185 repeat elsewhere but match at the expected cursor-derived offset. All 4,686 adjacent cursor transitions are contiguous. This establishes a shared stream base offset of +8.

Mapping parser-consumed intervals `[cursor_before+8, cursor_after+8)` to the existing 2,966 physical segments yields 2,336 fully contained intervals, 193 partial overlaps, 2,158 uncovered intervals. Fully contained ranges span 91 KDAT object indices; All 2,336 also pass post-parse category/ID checks after correcting the category read to U8; no parser-field mismatches remain. Examples: object 3 → Item IDs 110–131; object 4 → 138–151; object 25 → 620–706; object 79 → 4077–4193. Capture coverage remains partial (IDs 100–4,786, Item only).

Report: `Saidas/pxg_parser_capture_attempt2_decrypted_kdat_alignment_20261223.md`. Machine-readable evidence: `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv` (4,687 rows, 2,336 verified) and `Saidas/pxg_parser_capture_attempt2_kdat_object_item_ranges_20261223.csv` (91 object summaries).
Analyzer commits: `a260fdcba32c6f54277267bf882eff38e7e7e8db`, `1868e75dcd5c682c983a9dbc0d938073d69e1256`, `10ef1360c2012667776352bd04003239811191ae`, `f910a34a751a367a24df6cde77fee4617bc331bf`, `810cb79202227264f4521ffa5b934470842a9a4d`, `e887a62c2160bfc4669e7414f6a8887141986417`. The range-mapping and repeated-window self-tests passed in workflows #51472097194 and #51472332576. Analyzer category U8-width self-test passed in workflow #51472836314; the updated probe compile passed in workflow #51472830328. Analyzer defaults to decrypted KDAT, infers +8 from unique windows, maps complete consumed intervals, and recovers U8 category from older post-parse memory snapshots.

Re-analyze existing capture (no new Frida run):
```powershell
py pxg_analyze_thingtype_parser_capture.py --input Saidas/pxg_thingtype_parser_kdat_join_attempt2.jsonl --kdat Saidas/pxg_kdat_decrypted/things.kdat --segments Saidas/pxg_kdat_object_segments.csv --output-dir Saidas/pxg_thingtype_parser_kdat_join_attempt2_analysis_decrypted
```

Next: inspect the 91 object↔ID mappings and explain partial/uncovered parser intervals; extend capture to later Item IDs and other categories. Do not infer uncovered IDs from event order.

---

## Latest updated-executable capture and immediate next step

Reviewed commit `8c603e54922bd7e74f4ffab4bc73b4e3ede22d8d`. The new client logs show x86_64 build timestamp Fri Dec 18 07:30:03 2026 and runtime module size 21,606,400 bytes. The parser hook at RVA `0x28ECD0` still fires; observed caller return address is RVA `0x28ACE1` relative to module base. Do not assume other RVAs from the previous 20,762,624-byte static PE artifact are unchanged.

The capture contains 5,963 matched parser calls, all Item category, IDs 100–6062. All 5,963 post-return category bytes and ID U32 fields match the ABI arguments after correcting the category read width to U8; the former seven mismatches were false positives from a U32 read of the byte field. InputMessage mode is 1; cursor covers only 300–256,025 of 5,702,091 bytes (~4.5%). No KDAT windows were captured because the old probe only dumped bytes in mode 0. The new probe/analyzer now capture and test a separately labelled diagnostic `data_ptr + cursor` window in nonzero mode. A successful unique KDAT byte match and exactly one physical segment are still required; no production mapping exists yet.

Report: `Saidas/pxg_updated_exe_parser_capture_findings_20261223.md`.

Next capture command (use a new path):

```powershell
py pxg_capture_thingtype_runtime.py --spawn --duration 300 --max-events 7000 --dump-bytes 0x100 --output Saidas/pxg_thingtype_parser_kdat_join_attempt2.jsonl
py pxg_analyze_thingtype_parser_capture.py --input Saidas/pxg_thingtype_parser_kdat_join_attempt2.jsonl --kdat assets/things/things.kdat --segments Saidas/pxg_kdat_object_segments.csv --output-dir Saidas/pxg_thingtype_parser_kdat_join_attempt2_analysis
```

## Parser instrumentation CI notes

The parser probe compilation passed in Python run #30, and the ABI-aware analyzer/self-test passed in run #31. Runs #32/#33 exposed only a synthetic cursor fixture mismatch (before=0, after=128 but expected delta=64); corrected to after=64 in commit `5fb8a47a628ddc6840794b75eac4eb49e9e000ee`, with run #36 pending.

The native direct-caller scanner was added to the PE scan. Run #12 found a missing closing parenthesis in the report builder; corrected in commit `9a08fc4235075eadf86608bd00b50953f76d51dd`. Follow-up native PE run #15 and Python run #37 are pending. Do not rely on direct-caller results until that workflow completes successfully.

---

## Physical KDAT segment resolution added to parser analyzer

The analyzer now maps unique absolute KDAT byte-window matches into `Saidas/pxg_kdat_object_segments.csv` using each row's `kdat_record_offset + local_start/local_end`. It records the KDAT object index, physical record index, absolute segment bounds, and buffer-base offset. The synthetic self-test verifies a unique byte-window → physical segment → object-index mapping.

The live acceptance condition remains strict: a parser event is promoted only when its longest available byte window matches uniquely in the decrypted KDAT file, that offset falls in exactly one validated physical segment, and the post-return category/ID fields match the parser arguments. No runtime KDAT → ThingType mapping has been captured yet.

Updated analyzer invocation:
`py pxg_analyze_thingtype_parser_capture.py --input Saidas/pxg_thingtype_parser_kdat_join_attempt1.jsonl --kdat assets/things/things.kdat --segments Saidas/pxg_kdat_object_segments.csv --output-dir Saidas/pxg_thingtype_parser_kdat_join_attempt1_analysis`.

---

## Offline KDAT byte-window join added

The parser analyzer now compares the captured InputMessage cursor window directly with the decrypted repository file `assets/things/things.kdat`. It tries the full available window first (up to 0x100 bytes), then shorter 128/64/32-byte prefixes. Each parser event reports:
- `kdat_window_match_status` and total match count;
- exact KDAT source offset candidates;
- candidate InputMessage buffer-base offset (`matched KDAT offset - cursor before`);
- the matched window length.

The analyzer also records the KDAT file size and SHA-256 in its summary. Alternate reader mode and short/missing windows are not treated as matches. Only a unique match inside a validated physical segment, with consistent cursor progression and matching post-parse ThingType fields, can be promoted to a crosswalk row.

CI run #32 is queued for the analyzer's synthetic unique-offset test. Use the updated command from the parser capture experiment report; preserve the new attempt-specific JSONL rather than reusing old raw logs.

---

## New P0 breakthrough — native parser arguments and KDAT cursor are mapped

Static disassembly of artifact `17706673265` (native PE workflow run [51438099738](https://github.com/SmiteBoost/pokesprdat/actions/runs/51438099738)) confirms the parser ABI at RVA `0x28ECD0`:

- RCX = destination ThingType pointer.
- EDX = category-local ThingType ID; parser writes it to `ThingType+0x20`.
- R8B = ThingCategory enum; parser writes it to `ThingType+0x1C`.
- R9 = InputMessage shared-object wrapper pointer; parser dereferences its first QWORD to obtain the reader object.

The U16 reader at RVA `0x470070` confirms InputMessage fields: cursor `+0x48`, buffer length `+0x50`, data pointer `+0x58`, mode flag `+0x4D`; nonzero mode delegates through `+0x40`.

Important correction: an Interceptor `onEnter` hook fires before the parser prologue stores category/ID into the destination object. Do not use RCX memory at entry to infer those fields. The updated probe records EDX/R8B directly, captures the InputMessage byte window at the current cursor, and checks ThingType fields/cursor after return. The analyzer joins enter/leave by sequence and marks old entry-only logs unverified.

- Report: `Saidas/pxg_thingtype_parser_input_cursor_20261223.md`
- Updated experiment instructions: `Saidas/pxg_thingtype_parser_capture_experiment_20261223.md`
- Probe: `pxg_capture_thingtype_runtime.py`
- Analyzer: `pxg_analyze_thingtype_parser_capture.py`

Next runtime capture command (unique output; do not overwrite previous captures):

```powershell
py pxg_capture_thingtype_runtime.py --spawn --duration 300 --max-events 10000 --dump-bytes 0x100 --output Saidas/pxg_thingtype_parser_kdat_join_attempt1.jsonl
py pxg_analyze_thingtype_parser_capture.py --input Saidas/pxg_thingtype_parser_kdat_join_attempt1.jsonl --output-dir Saidas/pxg_thingtype_parser_kdat_join_attempt1_analysis
```

This maps the parser side, not yet the KDAT segment. A production crosswalk still requires a unique byte-window match against decrypted KDAT and verified physical segment boundaries. Candidate ClientID joins remain non-production. CI runs for the latest probe/analyzer revisions must pass before the scripts are considered verified.

---

## CI run #19 — full client-ID range validation passed

Run `51447230859` completed successfully: https://github.com/SmiteBoost/pokesprdat/actions/runs/51447230859. The builder now checks all 51,242 new/server IDs against native Item ordinary range 100–70,400; 51,242/51,242 fit, zero outside. The 2,834 KDAT candidate rows also all fit. This is only numeric range consistency, not proof of category or KDAT-object-to-ThingType identity. Artifact `pxg-native-thingtype-id-crosswalk` ID `17710838255`.

---
# PXG SPR/DAT continuation handoff

## Final SPR/DAT execution roadmap

Shared blocker/priority document: `Saidas/FINAL_DAT_SPR_BLOCKERS_AND_EXECUTION_PLAN_20261223.md`.

Critical path:
1. Prove KDAT object/group → native ThingType pointer/category/ID.
2. Resolve KIDX interior-DEFLATE offsets into exact sprite crops and validate A/B placement.
3. Decode KDAT group ownership/count/type, wrapper prefixes, extensions and remaining attribute cases.
4. Convert PXG Animation holder state to the Redemption Animator contract.
5. Generate a small golden SPR/DAT pair, load it in Redemption 10.98 with RGBA support, then scale.

Do not use the 2,834-row candidate ClientID crosswalk as a production DAT manifest. The partial SPR is structurally valid but crop/alignment is provisional. The DAT writer is ready for a normalized complete manifest, which does not exist yet.

A live Frida capture on the PXG machine is likely to be needed for the native parser/decompressor identity link. Continue static narrowing before asking the user to run it.

---

## CI run for native ThingType inventory pipeline

GitHub Actions run #18 succeeded (run ID `51446908154`, commit `c055eeaf8529a063d0e91e0aaae1b49cda6ccd5a`). It compiled both new scripts, passed the ID inventory self-test, generated the full inventory and KDAT/native Item candidate crosswalk, and completed the later native KDAT audit stages. Artifact `pxg-native-thingtype-id-crosswalk` (ID `17709942807`) contains the generated outputs.

Run: https://github.com/SmiteBoost/pokesprdat/actions/runs/51446908154

CI confirms reproducibility only; the KDAT-to-ThingType identity/category join remains a candidate.

---


Committed generated crosswalk outputs for the 2,966 KDAT object rows: `Saidas/pxg_kdat_native_item_id_candidate_crosswalk_20261223.csv` and `Saidas/pxg_kdat_native_item_id_candidate_crosswalk_summary_20261223.json`. Preserve candidate-only interpretation; both category and object identity proof flags remain zero.

---


## KDAT/clientid to native Item range check (2026-12-23)

A new deterministic crosswalk builder checks the existing candidate KDAT object-index == OldClientId join through the verified clientid.klua map against the live native Item vector. All 51,242 new/server IDs in the one-to-one clientid map fall inside the ordinary native Item index range 100–70,400 (zero outside); the KDAT subset contributes 2,834 mapped rows, also zero outside. This is only numeric range consistency. It does not prove KDAT-object-to-ThingType identity or category assignment; CSV flags both as unproven.

- Report: `Saidas/pxg_kdat_native_item_id_candidate_crosswalk_20261223.md`
- Builder: `pxg_build_kdat_native_item_id_candidate_crosswalk.py`
- Run: `py pxg_build_kdat_native_item_id_candidate_crosswalk.py`

The next decisive evidence must connect a particular KDAT object to a native category-vector entry or lookup result. Do not pass this candidate crosswalk to the DAT writer.

---


## Complete runtime category-vector inventory (2026-12-23)

The attempt-4 vector arrays are now fully decoded by a reproducible repository script. Counts: Item 70,401; Creature 11,421; Effect 6,544; Missile 791; total 89,157. There are zero null pointers and 89,055 unique pointer values. Exactly one pointer (`0x14EEDBA2290`) repeats 103 times: Item indices 0–99 plus index 0 in each other category. This leaves 89,054 ordinary slots.

The category-local vector index is a strong candidate ThingType ID for ordinary slots, supported by 75 direct object-memory samples with category at +0x1C and ID at +0x20, all matching category/index. This is not exhaustive direct field validation of all 89,054 objects; preserve that qualification.

- Report: `Saidas/pxg_getthingtypes_runtime_attempt4_full_vector_inventory_20261223.md`
- Builder: `pxg_build_getthingtypes_id_inventory.py`
- Run: `py pxg_build_getthingtypes_id_inventory.py --input Saidas/pxg_getthingtypes_runtime_capture_attempt4.jsonl`
- Outputs: `Saidas/pxg_getthingtypes_id_inventory_20261223/`

Next: crosswalk ordinary native category IDs against KDAT/KIDX/OldClientId, keeping ambiguous joins explicit. Do not serialize the shared sentinel or assume native IDs equal final Redemption DAT IDs.

---


Date: 2026-12-23

This note is a coordination checkpoint for parallel work in this repository. It records the verified state found while reviewing the current main branch; it does not claim that final PXG things.spr or things.dat files exist.

## Repository synchronization

- Default branch: `main`.
- Latest observed main commit during this review: `2026-12-23T15:54:12Z` repository push timestamp; re-check the branch head before every write because other sessions may commit concurrently.
- Keep changes small and additive. Before updating an existing file, fetch its latest contents and blob SHA. Do not force-update refs or overwrite another session's work.
- Commit every independently reproducible discovery, correction, or validated artifact. Keep evidence, limitations, and exact reproduction commands together.

## Verified output-side progress

- `pxg_write_redemption_1098_dat.py` implements the Redemption 10.98 DAT serialization contract and its self-test passed in Python syntax workflow run #113.
- `pxg_validate_redemption_spr_artifact.py` independently validates the legacy U32/RGBA SPR artifact structure.
- The partial SPR workflow previously produced a validated partial SPR artifact (183,524,792 bytes); this is not a complete matching pair.
- Workflow run #113 (run ID 51374050093, head commit 8c5c110326b9dfa868af1de565d526b7923fd392) passed Python compilation, partial SPR writer self-test, DAT writer self-test, LuaJIT audits, client-ID crosswalk rebuilds, KDAT attribute candidate audit, and sound crosswalk checks.

## Verified KDAT evidence and limits

- Corrected physical-boundary scan: 2,966 physical object segments, 21,194 accepted candidate FF FF groups, 55,258 accepted 8-byte KIDX/A/B references, 20,006 exact inter-group gaps.
- The 8-byte candidate reference shape is `u32 KIDX | u16 A | u16 B`; KIDX resolves to native SPR parents through the KIDX mapping. A/B remain uninterpreted PXG metadata and must be preserved raw.
- A separate u24 reference layout has opposite A/B order in most overlapping KIDX cases. Do not normalize A/B without native-reader or rendered-image evidence.
- Candidate object-index == OldClientId crosswalk joins 2,834/2,966 objects. Independent `items/...` sound-label checks support the equality for that subset, but do not prove universal ThingType identity or category.
- Wrapper-prefix bytes before group markers are structured but not semantically decoded. Preserve all eight bytes independently of A/B.
- KDAT A4 tail records correlate strongly with multi-phase groups, but their field meanings and units are unresolved. Do not serialize them directly as Redemption Animator records.

## Fresh native ThingType case evidence

- Successful scan: workflow #8, run ID `51370044771`, commit `92c803fc5bce2b086d6c2c3974054d6068a2a68e`.
- Artifact ID `17679605159`, SHA-256 `843ee2e8bd8117f1b9e58795f80b8a7fcefd060927a4f1458b36e106df4d3bf7`.
- 185 case values (0..184), 185/185 targets inside the parser and on instruction boundaries, 39 distinct targets.
- Reader-route fingerprint: 120 shared size/skip, 19 virtual dispatch, 34 direct reader, 12 direct reader plus indirect call.
- Case 164 / A4 wire payload now matches U8 + boolean-U8 + U16. Other fingerprints are structural and are not yet semantic DAT attribute rules.
- Report: `Saidas/pxg_native_thingtype_case_reader_fingerprints_20261223.md`; analysis script: `pxg_analyze_native_switch_case_fingerprints.py`.

## Case 144 physical-gap audit result

- Successful corrected Python CI run #120: run ID `51380409559`, commit `55327778fae61404d9060b3bd35a8df7607d0bd8`, artifact ID `17682522473`.
- 3,533 raw 0x0090 candidates; 3,440 satisfy the native size equation; 3,438 fully decode; 2,938 distinct object/group pairs; 2,333 end at the exact gap boundary.
- First U64 is zero for all decoded rows; second U64 is non-zero in 90; first bool is true in 278; second bool is always false.
- 1,105 decoded records have extra bytes after the case-144 payload. Preserve these suffixes.
- The 3,438 physical-gap rows are a narrower population than the older 7,465 tagged-string scan over the wider KDAT stream.

## Native zero-payload cases 103 and 134

- Both values share handler RVA `0x28EE50`. The handler allocates a 16-byte internal node, writes byte `1` at node offset `+8`, and optionally invokes a virtual method on a prior node. There are no stream-reader calls or cursor advances in this handler, so its serialized payload size is zero.
- Full CI run #121 / artifact `17681768791` measured case 103: 1,320 occurrences, 1,130 gap tails, 1,125 Pickupable+tag gap tails; case 134: 7,701 occurrences, 3,537 gap tails, 1,294 Pickupable+tag gap tails. Distinct object/group pairs: 1,261 and 5,635 respectively. Semantic names remain unresolved.
## Latest native RTTI audit: 21/21 holder types resolved

- Native workflow run #17 succeeded: run ID `51385898853`, commit `c4245a014c8380b7ef2ddc628ab8e5519133bb47`, artifact ID `17685396241`, SHA-256 `3060c63cd75d78cfefe7a268951bbfb9222a606726b70335fe58bf082cd04b6d`.
- All 21 vtables referenced by the parser resolved through Itanium type_info; all 84 virtual method targets were disassembled.
- Case144 / KDAT candidate `0x0090` is `holder<MarketData>` at vtable `0x121D740`.
- Case164 / KDAT candidate `0x00A4` is `holder<Animation>` at vtable `0x121D980`. Correct prior note: `0x121D920` is `holder<TPoint<int>>` for cases 125/163/166/167.
- Cases103/134 are `holder<bool>` at `0x121DB00`; handler writes true with zero serialized payload.
- Case100's direct reader is opacity: U8 multiplied by exactly 0.01 and stored float at ThingType+0x8C. Candidate KDAT `0x0064 | U8` is strongly supported but still needs sequential parse.
- The parser's virtual slot 1 (`[vtable+8]`) is deletion/cleanup of previous extension objects, not a semantic consumer. Do not infer attribute meaning from these destructor snippets.
- Full report and type map: `Saidas/pxg_native_parser_itanium_rtti_audit_20261223.md`.

**Redemption 10.98 compatibility:** stock `ThingType::unserialize` does not consume an opacity payload; it loads opacity from OTML. Never emit serialized ID101 followed by U8 into an unpatched reader. If opacity must enter DAT, patch the target client to read the U8 and apply 0.01.
## Critical blockers before final DAT

1. Prove each KDAT object/group's final ThingType client ID and category (Item, Creature, Effect, Missile); the current object-index/client-ID join remains a candidate.
2. Decode object-level and group-level metadata, including wrapper prefixes, group count/type, attributes, and unknown PXG extension bytes. Preserve unknown bytes instead of guessing.
3. Resolve the KDAT A/B placement fields, MarketData's U64/boolean member semantics, and Animation's three payload field meanings/units.
4. Build a complete contiguous DAT manifest with valid category IDs, attributes, frame groups, animator records, and output SPR sprite IDs.
5. Validate representative objects in Redemption 10.98 and verify the matching SPR/DAT pair together.

## Immediate next execution

1. Re-check `main` before writes because multiple sessions are committing to the same branch.
2. Consume the already successful native PE workflow run #8 (run ID `51370044771`, artifact `17679605159`). The 185-case table is now CI-verified; do not rerun it merely to regenerate the same data.
3. Use `pxg_analyze_native_switch_case_fingerprints.py` and report `Saidas/pxg_native_thingtype_case_reader_fingerprints_20261223.md` as the case-to-reader map.
4. Consume CI run #121 and artifact `pxg-kdat-native-case-attribute-audit` to verify exact KDAT occurrence/tail counts for zero-payload cases 103/134.
5. Do not repeat RTTI extraction: 21/21 native classes are resolved. Search for consumers of MarketData, Animation, ThingAnimationTypes, SoundData, and the STL-backed holder types; slot 1 is only cleanup/destruction.
6. Treat case100 as opacity percent (U8*0.01 -> float at +0x8C); confirm candidate KDAT `0x0064` by sequential parse and decide whether to patch the Redemption reader. Case128/174 KDAT candidates remain weak.
7. Keep unknown flags and conversions unresolved; only update the DAT manifest after payload semantics, ThingType identity/category and Redemption serialization are proven.

## Do not regress

- Do not rename KDAT/KIDX resources to conventional DAT/SPR based only on the Lua `loadDat`/ `loadSpr` wrappers.
- Do not feed the candidate object/client-ID join directly into the DAT writer.
- Do not treat KIDX numbers as native SPR IDs or final Redemption output sprite IDs.
- Do not convert A/B to X/Y, crop offsets, or DAT coordinates without proof.
- Do not describe the partial SPR or the tested DAT writer as a completed PXG asset pair.


## Continuation checkpoint: additional KDAT/native parser audits (2026-12-23)

The following work has since completed and is already committed:

- CI run #122 (51382571916) added the full case-164 / `0x00A4` physical-gap audit. It found 4,082 candidates, 1,369 exact six-byte gap-tail records, and 1,345/1,369 (98.25%) before multi-phase groups. Exact-tail payloads: first U8 0=844/1=525; second U8 bool 0=182/1=1,187; final U16 has 44 values, led by 100=382, 0=378, 150=117, 175=89, 200=78. Semantics/units remain unknown. See `Saidas/pxg_kdat_a4_field_distribution_analysis_20261223.md`.
- CI run #123 (51383193941) added a direct-reader candidate scan for cases 100, 128 and 174 and retained the full physical gap manifest. Case 100 / candidate `0x0064 | U8`: 4,260 occurrences, 246 exact gap tails, 58 objects; 54/58 objects have consistent values across their exact-tail groups. Values are dominated by 80 (151), 0 (53), 70 (32). Native code scales U8 to float and stores at ThingType+0x8C; exact scalar constant extraction is pending. Case 128 / `0x0080 | U32` and case 174 / `0x00AE | U64` have no exact-tail matches. See `Saidas/pxg_kdat_direct_reader_case_candidate_analysis_20261223.md`.
- Case 144, 164 and zero-payload 103/134 native object layouts are documented in `Saidas/pxg_native_case_object_layouts_20261223.md`. These are native in-memory structures, not Redemption DAT layouts.
- The first RTTI audit (run #8, 51382721628) found 13 vtable candidates but resolved zero class names. The first scanner missed case-144's vtable store shape and assumed only a 32-bit COL locator. The audit was corrected to match any object base register, try 32-bit RVA and 64-bit VA locator slots, and extract case-100's RIP-relative scalar constant. New native scan runs #51384304406 and #51384334508 were in progress at this checkpoint; check their artifacts before concluding whether RTTI/scalar extraction worked.

Do not repeat the successful full-gap audits for 0x00A4, 0x0090, 0x0067 and 0x0086 unless the source data or parser changes. Next priority is to consume the corrected RTTI/scalar artifact, then use the full gap manifest to test other direct-reader cases. The final DAT blockers remain ThingType ID/category mapping, A/B placement, and verified animation conversion.


## Latest native PE result: case 100 scalar and vtable targets (2026-12-23)

CI run #51384334508 completed successfully. The corrected vtable detector now finds 21 candidates, including the previously missed case-144 vtable at RVA `0x121D740`. The standard MSVC RTTI resolver still finds zero class descriptors because every preceding 4-byte slot is `01 00 00 00`, not a valid COL RVA. Do not rerun the same RTTI scan without a new locator hypothesis.

The same run resolved case 100's scalar constant: RVA `0xFE5010`, bytes `7b 14 ae 47 e1 7a 84 3f`, double **0.01**. The native field is `float(U8 * 0.01)` stored at ThingType +0x8C. This is percentage-like normalization, but the property name is still unknown.

Useful first virtual method targets from the artifact:
- Case 144 vtable `0x121D740`: `0xBAF7C0`, `0xBAF780`, `0xCA7660`, `0xCA7670`.
- Cases 103/134 vtable `0x121DB00`: `0xBAFE20`, `0xBAFE10`, `0xCA7F60`, `0xCA7F70`.
- Case 164 vtable `0x121D920`: `0xBAF980`, `0xBAF970`, `0xCA7A10`, `0xCA7A20`.
- Case 174 vtable `0x121DBF0`: `0xBAFEC0`, `0xBAFEB0`, `0xCA80A0`, `0xCA80B0`.

Next useful native step: disassemble these virtual method targets and compare their behavior/field offsets. The raw PE is available only inside the native workflow, so add the disassembly/export to `.github/workflows/pxg-native-pe-xrefs.yml` rather than asking for a repeated local capture. Continue to preserve unknown attribute meanings and do not write them into the DAT manifest.


## Runtime category enumeration and partial SPR checkpoint (2026-12-23)

- The latest animation LuaJIT disassembly (run `51397108930`, artifact `17690556575`) shows both 64-bit and 32-bit prototype 25 calling `g_things:getThingTypes(category)` for Creature, Effect and Missile, then measuring the returned table with `table.size`. Query Item separately; it is not part of that UI branch. The enum values are Item=0, Creature=1, Effect=2, Missile=3. This gives us a concrete candidate path to enumerate the actual per-category IDs at runtime, but no live key/value dump has been collected yet. See `Saidas/pxg_getthingtypes_category_enumeration_path_20261223.md`.
- The latest validated partial SPR artifact from run `51362816778` / artifact `17674907900` is 135,625,953 bytes, signature `0x57BBD603`, SHA-256 `0f529d841f0816acafbb79301359e3a353ed5741d136810b27f8d99fee887c85`; independent validation: 68,906 sprite slots, 64,013 valid nonzero RLE records, 4,893 blank offsets, zero errors. All 55,258 KDAT reference rows still point only to outer-parent tile sets; KIDX intra-DEFLATE crop/subimage resolution and visual alignment remain pending. It is not a final SPR and has no matching DAT.
- Immediate next step: capture `g_things:getThingTypes` for all four valid categories from the running PXG client and preserve every returned key/value. Do not infer per-ID categories from taxonomy labels, sequential ranges, or UI count adjustments.


### Native `getThingTypes` signature corroborated (2026-12-23)

The 64-bit native PE scan from run `51387790539` exposes binder templates for `ThingTypeManager` and `ThingCategory`: a singleton member adapter takes `ThingCategory` and returns `const vector<shared_ptr<ThingType>>&` (RVA `0x12032A0`), with a matching Lua binder specialization at RVA `0x11D9740`. This is independent native evidence for the category-filtered getter used by LuaJIT. It does not reveal member IDs; runtime enumeration remains the next step. Full evidence is in `Saidas/pxg_getthingtypes_category_enumeration_path_20261223.md`.


### Exact native category getter registration (2026-12-23)

The successful native scan run `51401509241` resolves the registration in the `g_things` setup function: name `getThingTypes` assembled at RVA `0x28658D/0x2865A4`, owner `g_things` at `0x2865B3`, bound-method object at `0x285070`, and generic member binding thunk `0xBED310` called at `0x2865F8`. Type evidence confirms `ThingTypeManager(ThingCategory) -> const vector<shared_ptr<ThingType>>&`. This establishes the exact native API, not the returned runtime IDs. The bound object representation and all category contents remain to be recovered. See `Saidas/pxg_getthingtypes_native_registration_audit_20261223.md`.


### Getter bound-object PE inspection tool (2026-12-23)

- Added `pxg_audit_getthingtypes_binding_target.py` to inspect the static 64-byte region at RVA `0x285070`, which the verified `g_things:getThingTypes` registration references.
- It revalidates the exact getter-name immediates, `g_things` owner string, LEA destination and wrapper call before dumping the object. QWORD candidates are checked against the PE image and runtime-function table; candidate values are not automatically treated as code pointers.
- Both native PE and Python syntax workflows now compile/test it; native CI executes it on the pinned PE and uploads the JSON/Markdown report.
- Latest corrected-script run: `51403288938` on commit `0574a12af549d2fb8842f7df5103e0c5d8176333` (pending at this checkpoint).
- Once CI finishes, inspect whether the member target resolves. If it does, determine whether the function returns the category vector and then capture its four member sets. If it does not, use the saved raw object bytes to plan a runtime hook; do not guess the pointer representation.


---

## Handoff correction: native getThingTypes getter body is now known (2026-12-23)

Important correction to the previous section "Getter bound-object PE inspection tool": RVA 0x285070 is not a bound-method data object. The fresh artifact disassembles it as the getter implementation in executable .text. Any interpretation of its first 64 bytes as a QWORD table is invalid and superseded.

Proven result:
- Function: ThingTypeManager::getThingTypes(ThingCategory), RVA 0x285070.
- Registration: g_things:getThingTypes, registration function RVA 0x285FD0..0x286992, wrapper RVA 0xBED310.
- Windows x64 ABI: RCX = manager this; DL = category; RAX = returned reference address.
- Formula: this + 0x60 + category * 0x18.
- Category offsets: Item=0 -> 0x60; Creature=1 -> 0x78; Effect=2 -> 0x90; Missile=3 -> 0xA8.
- Values above category 3 are rejected.

Evidence: run 51419490163, artifact ID 17700351800; full report Saidas/pxg_getthingtypes_getter_implementation_20261223.md.

### Immediate next experiment for the next chat/agent

1. Use the existing Lua/Frida environment after the client finishes loading.
2. Call g_things:getThingTypes(0) through g_things:getThingTypes(3), or hook RVA 0x285070.
3. For a native hook, preserve RCX, DL and RAX; do not assume the vector layout or read the vector fields until its STL ABI is independently identified.
4. Export every category's runtime keys/values, including empty categories.
5. Correlate the captured ThingType IDs with the KDAT/KIDX evidence only after validating the runtime dump.

Still unresolved: vector contents/IDs, per-ID categories, vector field layout, KDAT object/group → ThingType mapping, and the final mutually compatible SPR/DAT pair. The partial SPR is still not final.


---

## Practical user-side step: capture getThingTypes without a Lua console (2026-12-23)

Do not ask the user to open a Lua terminal in the retail PXG client; its availability has not been established. A normal game console/chat interface is not sufficient evidence that arbitrary Lua can be executed.

New read-only probe: pxg_capture_thingtypes_getter.py.

User steps:
1. Open PXG and enter the game world.
2. In PowerShell at repository root, run py -m pip show frida. Install only if absent: py -m pip install frida==17.5.1.
3. Run py pxg_capture_thingtypes_getter.py --process pxgme.exe --duration 300.
4. During the capture window, open the UI path that initializes the animation/effect/missile preview lists.
5. Send Saidas/pxg_getthingtypes_runtime_capture.jsonl.

If multiple processes are detected, use Get-Process pxgme and pass --pid <PID>. On access denied, close PXG and rerun PowerShell as Administrator.

The probe validates the exact 20-byte getter instruction signature before hooking RVA 0x285070; it refuses to hook if the signature differs. The reported Frida module size is informational only and is not compared with the raw PE file size. Each event records RCX/manager, DL/category, RAX/returned vector reference, and a raw 0x60-byte snapshot of all four adjacent vector-member records. No STL vector field order or ThingType IDs are assumed. If no getter calls occur, repeat while triggering the relevant UI; a zero-event log is not a valid inventory.


---

## Frida signature-read bugfix after first user run (2026-12-23)

The user's first run attached to PID 37900 but emitted fatal Native getter code signature mismatch with actual_signature: null. This was not evidence that the getter RVA or the user's binary was incompatible: the probe's memory-read helper swallowed its own exception and returned null.

The helper used Memory.readByteArray(address, count). Current Frida JavaScript API documents byte-array reads on the NativePointer instance (address.readByteArray(count)). The probe has been corrected to use that API and now includes a structured read diagnostic (address, containing range, protection, bytes read, and exception text) in any signature failure.

New script commit: ca12f16a98a6497033ec875c19327f69b55d30dd.

User should download the updated script from the canonical main branch and rerun. Do not change the getter RVA or expected 20-byte signature unless the new diagnostic returns actual bytes that differ from the audited artifact. The prior log had no ready event and no getter events; it contains no runtime inventory.


---

## Frida InvocationContext threadId assignment fix (2026-12-23)

The user's second run passed native signature validation and hit the getter: category Creature (1), with RAX matching manager + 0x60 + 1*0x18. The runtime then emitted TypeError: no setter for property from the probe's onEnter callback. Cause: the script assigned to Frida's built-in read-only InvocationContext.threadId property. The latest probe avoids this field entirely and records the callback thread using Process.getCurrentThreadId(). The successful category=1 event in the user's output is a valid observation despite the callback error. New script commit: 2c03f4874fc794bf0e7e2694c8395f6bf95bbacd. Download latest script and rerun to collect all calls without the callback exception.


---

## New runtime evidence: all four category vector headers captured

User's first successful getter event confirms category Creature (1), manager RCX 0x7FF76BDD6C40 and returned reference RAX 0x7FF76BDD6CB8; the static formula manager + 0x78 matches exactly.

The same event yields these 24-byte vector-header triples and element counts at an 8-byte stride: Item 70,401; Creature 11,421; Effect 6,544; Missile 791; total 89,157. In all four vectors, end equals capacity_end. Full address-level table and raw header-block hash are in Saidas/pxg_getthingtypes_runtime_pointer_inventory_20261223.md.

A previous arithmetic value of Creature 11,445 / total 89,181 was an arithmetic mistake. Use the corrected 11,421 / 89,157 numbers.

The native type signature is vector<stdext::shared_object_ptr<ThingType>>. The upstream OTClient reference class stores one T* member; Microsoft's STL vector representation uses three pointers (begin/end/capacity). The eight-byte element stride is strongly supported but should be validated from the next process-memory capture.

### Next user capture

The new probe version now exports all four raw element pointer arrays as one getthingtypes_inventory JSONL event after validating the readable memory regions. Run from the PXG install directory or repository root:

~~~powershell
py pxg_capture_thingtypes_getter.py --process pxgme.exe --duration 300 --output Saidas/pxg_getthingtypes_runtime_capture_attempt3.jsonl
~~~

During the five-minute window, open the animation/effect/missile preview UI. Then run:

~~~powershell
py pxg_analyze_getthingtypes_runtime_capture.py --input Saidas/pxg_getthingtypes_runtime_capture_attempt3.jsonl
~~~

Send the JSONL and/or the generated getthingtypes_object_pointers.csv plus summary JSON. These rows will be native object addresses, not ThingType numeric IDs. Next agent must inspect the ThingType object layout/ID field and only then join to KDAT/KIDX. Do not equate vector index with final DAT ID.


---

## Runtime pointer-array capture complete: next verify category index versus ThingType ID

The attempt-3 capture and outputs are now in the repo:
- Saidas/pxg_getthingtypes_runtime_capture_attempt3.jsonl
- Saidas/pxg_getthingtypes_runtime_analysis_attempt3/getthingtypes_object_pointers.csv
- Saidas/pxg_getthingtypes_runtime_analysis_attempt3/getthingtypes_pointer_summary.json
- Audit: Saidas/pxg_getthingtypes_runtime_pointer_array_audit_20261223.md

Confirmed: 89,157 vector slots; Item 70,401, Creature 11,421, Effect 6,544, Missile 791. There are 89,055 unique pointers globally, including one shared placeholder pointer; 89,054 unique non-sentinel pointers. No null pointers. All distinct pointers are 16-byte aligned.

Placeholder pointer 0x0000021D274F2640 appears at Item indices 0..99 and index 0 of Creature/Effect/Missile. All other entries are unique within their own category.

This is strong evidence for a direct ID-indexed category vector:
- Item IDs may begin at 100 (indices 0..99 are placeholders).
- Creature/Effect/Missile may begin at 1 (index 0 placeholder).
But this is still a hypothesis. Do not equate vector indices with native IDs until object fields or insertion/lookup code confirm it.

Next technical action: extend the Frida probe to include bounded memory snapshots (first 0x100 bytes) of representative objects at:
- Item: 99, 100, 101, 102, 1000, middle, last.
- Creature: 0, 1, 2, 100, 101, middle, last.
- Effect: 0, 1, 2, 100, middle, last.
- Missile: 0, 1, 2, 100, middle, last.

Use these to discover the numeric ID field or validate direct index identity. Do not dump every object body yet; pointer rows suffice for the category inventory and a small sample avoids excessive reads. The repeated placeholder is sampled separately. Full reasoning: Saidas/pxg_getthingtypes_runtime_pointer_array_audit_20261223.md.

## getThingTypes attempt-3 result (2026-12-23)

Attempt 3 is now in the repository: raw JSONL plus pointer CSV and summary JSON under `Saidas/`. It captured 89,157 entries across the four vectors, all non-null, with 89,055 unique object pointers globally. The sole repeated pointer (`0x21D274F2640`) appears at Item indices 0..99 and index 0 of Creature, Effect, and Missile. This strongly suggests a shared placeholder object; do not assume that it is the only placeholder semantics or publish vector index as a numeric ThingType ID without native confirmation. See `Saidas/pxg_getthingtypes_runtime_attempt3_findings_20261223.md` for counts and evidence.

The current probe `pxg_capture_thingtypes_getter.py` now records bounded 0x100-byte samples at selected indices. The attempt-3 capture does not contain these samples because it was made before that probe extension. Next: re-download the current probe, repeat the capture, and analyze vtable/object fields—especially Item 99/100/101 and index 0/1 in the other categories—against native getter/lookup code.

## getThingTypes attempt-4: object category and numeric ID offsets (2026-12-23)

Raw capture: `Saidas/pxg_getthingtypes_runtime_capture_attempt4.jsonl`. The capture contains 87 object samples, each 256 bytes successfully read. For 75 ordinary objects (excluding 12 sampled references to the shared placeholder), U32 at object offset `0x1C` matches the native ThingCategory enum, and U32 at offset `0x20` matches the sampled category-vector index. Zero mismatches across Item, Creature, Effect, Missile. This directly supports `ThingType.category = *(U32*)(object+0x1C)` and `ThingType.id = *(U32*)(object+0x20)` for ordinary objects. Full report: `Saidas/pxg_getthingtypes_runtime_attempt4_id_field_20261223.md`.

Next: add a deterministic analyzer that validates the sampled offsets; then produce a full category-local ID inventory from the captured vectors while preserving the shared placeholder as a sentinel. Cross-check native serialization and KDAT/KIDX mapping before writing Redemption DAT. Do not claim final DAT/SPR completion from this field discovery alone.


## Repository organization and parser-probe correction (2026-12-23)

- Added `Saidas/README.md` as a directory-level index for raw captures, derived datasets, reports and build artifacts. The root README now links to it.
- The repository structure policy remains additive: do not bulk-move the 74 root files or the large historical `Saidas/` tree until all imports, `Path(__file__)` assumptions, workflow paths, docs and parallel-session references have been migrated and tested. Existing paths are intentionally preserved; this is a safety decision, not an incomplete cleanup.
- Fixed `pxg_capture_thingtype_runtime.py` to use Frida's `NativePointer.readByteArray(count)` method (`address.readByteArray(count)`) rather than the legacy `Memory.readByteArray(address, count)` call. Commit: `5ba365ab79e238c5aefc046169a53a719912dffa`. This is a code-level API correction; no new runtime capture has been collected yet.


## Automated native ThingType field audit (2026-12-23)

The attempt-4 runtime capture is now covered by a deterministic analyzer audit. `pxg_analyze_getthingtypes_runtime_capture.py` reads U32 category at object offset `0x1C` and U32 ID at `0x20`, excludes the repeated cross-category pointer as a shared-sentinel candidate, and exports `getthingtypes_object_field_audit.csv`. The attempt-4 evidence has 87 snapshots: 75 ordinary samples, 12 shared-sentinel candidate samples, zero unreadable samples, zero category mismatches and zero ID/index mismatches. The new report is `Saidas/pxg_getthingtypes_runtime_attempt4_field_audit_20261223.md`.

The Python Actions workflow now runs the analyzer on the tracked attempt-4 capture and asserts those counts before uploading the generated audit with the native ThingType crosswalk artifact. Workflow change commit: `e4b410563473ad2a28470da05ca91b2fbdd0969b`; analyzer commit: `195953f2fc73d78b85ccaa985812d8d6084c58c3`; report commit: `99d619c6e170f7eb8572218803a6b03deb595d5f`. This remains sample-level object-layout validation, not proof of KDAT object/group ownership or a final DAT mapping.


## Final SPR/DAT completion roadmap and continued research (2026-12-23)

- Added `Saidas/ROADMAP_TO_FINAL_SPR_DAT_20261223.md` with P0–P5 work packages, dependencies and acceptance criteria for native KDAT→ThingType ownership, exact SPR crop/decode/A-B, complete KDAT grammar/attributes, animation conversion, final manifests/build and Redemption runtime validation.
- Corrected the roadmap to use the physical-boundary KDAT export as the source of truth: 2,966 physical segments, 21,194 accepted group candidates and 55,258 accepted reference rows. Earlier 43,321 / 113,646 counts are superseded and must not be mixed with the corrected export. The KIDX resolver itself remains complete for 291,937 valid KIDX entries.
- RTTI research confirms native case 164 creates `holder<Animation>` (not merely a likely animation-related payload); case 144 creates `holder<MarketData>`; cases 103/134 create `holder<bool>`. This identifies native C++ storage types, not field semantics or Redemption mappings. Case 100's U8 × 0.01 value is strongly identified as opacity; stock Redemption 10.98 needs a patched reader or external representation to consume it.
- CI #21 and #22 failed because the analyzer output dictionary had literal `\\n` characters. Fixed in commit `0d2d500031a87c73812ca37698950a729bdf1c9c`. Workflow #23 (`51449346133`) is running; verify before marking the incident closed.
- Important next capture path is the parser hook at RVA `0x28ECD0`. Its current probe captures entry registers and bounded memory but has not yet established the argument layout. The needed correlation is parser invocation → physical KDAT segment/group → destination ThingType pointer/category/ID, not just a call count or numeric range join.


## Native parser-to-ThingType capture tooling (2026-12-23)

- Updated `pxg_capture_thingtype_runtime.py` to record the native caller return address for each parser entry at RVA `0x28ECD0` (commit `21b273a2584e11a4fbc0f3e64290021bb88df7f2`).
- Added `pxg_analyze_thingtype_parser_capture.py` to test whether RCX snapshots contain the known native ThingType category/ID fields at `+0x1C/+0x20`, validate values against the complete category-vector ranges, preserve RDX stream-context bytes, and summarize caller return-address clusters (commit `30c5d7597d1d0d199019f89610cec19ce55f4f29`). This is a candidate detector, not proof of the parser ABI or KDAT ownership.
- Added `Saidas/pxg_thingtype_parser_capture_experiment_20261223.md` with the exact command and expected evidence (commit `0195ddbf8ee3a3ee97c4913396b39c75db82fe43`).
- Updated Python CI to compile both scripts and run the analyzer self-test (commit `c469dd9954ec3e015d08dd8cdcd7af993fe08e01`). Runs #27–#29 were triggered by the concurrent pushes and are still in progress at the last check; verify the newest run before treating the checks as green.


## CI verification update (2026-12-23)

Workflow #23 (run ID `51449346133`, commit `0d2d500031a87c73812ca37698950a729bdf1c9c`) has passed Python compilation and all 14 completed self-test steps, including the native ThingType ID audit, partial SPR builder, and Redemption DAT writer. The full workflow remains in progress while its LuaJIT/native evidence-generation steps run; do not yet label the entire workflow completed. The newer workflow #29 (run ID `51449797242`, commit `c469dd9954ec3e015d08dd8cdcd7af993fe08e01`) includes compilation and self-test of the new parser capture analyzer and is still in progress at this update.

## Follow-up: LuaJIT loader contract and completed native scan

Read Saidas/pxg_luajit_loader_signature_contract_20261223.md.

Python run #90 (51480441714) and run #91 (51480506007) both passed. The corrected physical exporter produced 21,194 groups and 55,258 raw KIDX/A/B references, resolving to 29,613 computed native sprite IDs. Candidate reachability produced 12,921 rows (3,146 direct and 9,775 transitive); the transitive portion remains hypothetical until the native low-KIDX consumer is traced.

The init LuaJIT wrappers establish separate calls to g_sprites.loadSpr(path), g_things.loadDat(path), and dev-server-only g_things.loadDatExtra(path). Protocol LuaJIT calls the separate DAT and SPR signature getters and serializes both as U32. Do not assume those signatures are file headers or write guessed values to generated assets.

Native PE run #21 (51479464741) passed, but found zero immediate-operand xrefs for 0xB97, 0x47FF8 and 0x47FF7. The xref strategy is inconclusive, not proof the namespace bounds are unused. Trace the native load/getter implementations through RTTI/vtables and pointer-slot data. Static PE still differs in size from the updated runtime executable.

The remaining high-value external task is still the 450-second attempt-3 capture from the updated client, to test candidate Item IDs 6,080 and 7,477–8,062. Do not claim final SPR/DAT completion before confirming ThingType ownership, low-KIDX expansion, A/B placement, crop ordering, alpha serialization and signatures.
## New attribute compatibility checkpoint

See Saidas/pxg_native_attribute_redemption_compatibility_20261223.md and Saidas/pxg_native_case_to_kdat_tag_crosswalk_20261223.md.

Native RTTI/reader evidence now identifies case 144 as MarketData, case 164 as Animation, and cases 103/134 as bool holders. The likely KDAT tags are 0x0090, 0x00A4, 0x0067 and 0x0086 respectively. Case 100 / KDAT 0x0064 is confirmed as opacity percentage: native U8 * 0.01 -> float at ThingType +0x8C, matching the pinned Redemption opacity enum.

Important: stock Redemption 10.98 does not consume a payload after opacity ID 101. Do not emit `101 + U8` into an unmodified DAT; patch the reader or keep opacity in a sidecar/OTML path. Case 164's fields are animation-related but their semantics and mapping to Animator remain unknown. Case 144's taxonomy labels are PXG metadata, not the four DAT categories.

Python runs #88, #90 and #91 passed, and native PE run #21 passed. This is progress on attribute decoding, not completion of KDAT object ownership or final SPR/DAT generation.