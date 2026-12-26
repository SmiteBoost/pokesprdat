## KIDX 2 static resolver/cache path audit (2026-12-25)

A focused reinspection of the committed PE64 disassembly artifact from workflow run 51722120335 (artifact 17823514371, `pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_kidx_cache_lookup_29d2f0.json` and `thingtype_kidx_fallback_callees.json`) clarifies the native decision path without requiring another client capture.

- Resolver RVA `0x29D2F0` has an explicit early return for KIDX zero (`test r8d,r8d`); the audited function body contains no explicit compare/switch case for KIDX 2.
- The cache lookup computes a bucket from the key using division by the bucket count (remainder selects the bucket), checks the stored key for exact equality, and follows a linked collision chain when necessary. A matching entry then selects an element from its resource vector. Thus a cache hit can satisfy a KIDX request without reading the KDAT pointer at all.
- On the miss path, the resolver calls fallback RVA `0x29C9F0` at `0x29D676`. It passes the KIDX plus the row/reader context; the fallback is not called with a bare file offset alone.
- The fallback's generic path reads two U16 values from the selected reader and XOR-decodes each with `0xFACE`; it then reads a U32 payload length and XOR-decodes with `0xBABACA11`. It rejects decoded lengths above `0xFFFFFF` before the decode/read helper at `0x8093B0`.
- The fallback's only explicit early key guard is also KIDX zero. No KIDX-2-specific branch was identified in the audited resolver or fallback function bodies.

### Consequence for KIDX 2

The decoded KIDX table pointer value 4 remains suspicious because, if it is used as a raw seek into the full KDAT container, the generic fallback interprets the KDAT header's Adler-32 bytes as image metadata and obtains dimensions 6847 x 26086 plus payload length 616,437,736, which fails the native size guard. But the static call path does **not** prove that KIDX 2 reaches that fallback: a KIDX-keyed cache hit can bypass it, and the resolver supplies row/reader context to the fallback. The next static target is therefore the initialization/population of the resolver cache and the KIDX table row/reader mapping, not another mass ThingType snapshot.

### Evidence boundaries

- Proven from the disassembly: zero-key early guard; bucketed cache lookup with exact-key collision-chain search; cache resource-vector selection; fallback call on miss; fallback header reads and payload-size guard.
- Not proven: whether KIDX 2 has a cache entry at runtime; which reader is selected for its table row; whether the row's offset 4 is used as an absolute seek; or what resource the cache/fallback returns for Item ThingType 100.
- The PE disassembly artifact is static evidence and is not a substitute for runtime observation.
- No production DAT/SPR bytes were changed. No game capture or mass snapshot was run for this audit.

Full instruction-level notes: [KIDX 2 static resolver/cache path audit](pxg_kidx2_static_resolver_cache_audit_20261225.md).

---

## KIDX resolver capture preflight hardened (2026-12-25)

- The previous Item 100/KIDX 2 attempt remained `NOT_OBSERVED`: no valid target resolver context or fallback/seek event was captured.
- The probe's old ordering installed resolver-consumer callsite hooks before validating the native resolver/fallback/seek entry signatures. This could leave partial instrumentation in a process even when the later preflight refused the resolver hook.
- `pxg_capture_thingtypes_getter.py` now checks consumer, resolver, fallback lookup and fallback seek signatures before installing any resolver-related hooks. On mismatch it emits a fatal event and returns without attaching UIItem callsite, consumer callsite, resolver, fallback or seek hooks.
- The fatal event flags an initial `E9` near-JMP opcode as a likely pre-existing inline detour. This is diagnostic only: it does not identify the detour owner and does not follow the jump target.
- The script self-test now checks preflight ordering and presence of the detour diagnostic. Run `py pxg_capture_thingtypes_getter.py --self-test`; CI/local success has not yet been claimed in this report.
- Full rationale and limitations: `Saidas/pxg_kidx2_capture_preflight_hardening_20261225.md`.
- Next: fully restart `pxgme.exe` with prior instrumentation detached, verify a clean preflight, then capture an actual render of native Item ThingType 100 / reference_index 1 / KIDX 2.
- No production SPR/DAT data was modified.

## KIDX 2 runtime capture blocked by pre-existing detours (2026-12-25)

The committed attempt `pxg_kidx2_item100_runtime_20261225.jsonl` is not a runtime result: the analyzer correctly reports `NOT_OBSERVED`. Its preflight found the UIItem callsites at 0x293158/0x29364C replaced from CALL (`E8`) to relative JMP (`E9`), and the resolver/fallback/seek entries also begin with relative JMP + NOP trampolines. The UIItem renderer and native consumer prologues still match the expected bytes. The changed targets point to nearby executable memory below the module range, consistent with existing inline instrumentation (for example, a prior Frida attachment); the capture does not identify its owner. The probe refused to hook, as it should. Do not weaken signatures or attach to guessed trampolines. Fully exit all PXG processes, ensure old agents are detached, start a fresh process, and verify the initial probe records contain no signature warning/fatal before attempting Item 100 again. Full evidence and recovery procedure: [KIDX 2 capture hook-collision audit](pxg_kidx2_capture_hook_collision_audit_20261225.md). No production DAT/SPR data or capture code was changed.

---

## KIDX 2 is absent from accepted nested KDAT group references (2026-12-25)
If the generic image fallback seeks the KDAT reader to offset 4, the bytes there decode under the native XOR rules to dimensions 6847x26086 and payload size 616,437,736 bytes. The fallback's static size guard rejects payloads above 0xFFFFFF, so this conditional path cannot return a valid image. The reader selection for KIDX 2 remains unobserved; a cache hit or special-case path is still possible. Details: [KIDX 2 nested-group usage audit](pxg_kidx2_nested_group_usage_audit_20261225.md).


All six committed parts of the flattened KDAT reference-usage export were checked: 113,646 accepted 8-byte tuples from the conservative FF FF group scanner, with zero occurrences of KIDX 2. This is limited to accepted groups in the physical object-segment export; opaque/unframed/unparsed data is not covered. The recursive low-KIDX graph independently leaves KIDX 2 as its only unresolved node, with no object segment and no accepted nested group.

By contrast, Item ThingType 100's parser-consumed group at [308,459) contains KIDX 1..16 in order, all A/B=0/0. KIDX 2 is reference_index 1 at bytes [339,347). Thus it is present in the top-level Item 100 vector but absent from the scanned nested-object group references. This is consistent with a reserved/empty/special reference, but does not prove what the native resolver returns. The pointer remains decoded offset 4 in the KDAT Adler-32 header field; do not rewrite it or synthesize a sprite. Full audit: [KIDX 2 nested-group usage audit](pxg_kidx2_nested_group_usage_audit_20261225.md). No production SPR/DAT artifact was modified.

---

## KDAT record 2 boundary correction: Item 109 begins in the final 26 bytes (2026-12-25)

The earlier record-2 layout note called the 26 bytes after Item 108 unclassified. Rechecking the complete parser crosswalk corrects that wording: Item ThingType 109 occupies KDAT interval [1105,1200), so its first 26 bytes [1105,1131) are in physical record ordinal 2 and its remaining 69 bytes are in record ordinal 3 ([1131,1830)). The record-2 suffix is therefore the beginning of Item 109, not an unexplained trailer.

This also independently locates the first cross-boundary reference: KIDX 73 occupies [1128,1136), with 3 bytes before the record boundary and 5 bytes after it. Item 109 then continues across the object-3 segment start at absolute offset 1156; KIDX 76 occupies [1152,1160), split 4/4 across that segment boundary. The existing partial_overlap status is a boundary-fragment classification, not evidence of malformed parser data.

The 73-byte prefix [235,308) before Item 100 remains outside the currently captured parser intervals and is still unassigned. Do not infer that it belongs to Item 100 or assign semantics to the record's extracted string Stones. The corrected byte layout and reproduction sources are in [KDAT record 2 layout audit](pxg_kdat_record2_item100_108_layout_audit_20261225.md). No production DAT/SPR artifact was modified.

---

## Parser intervals versus physical KDAT record boundaries (2026-12-25)

A full interval join compared all 4,687 parser intervals with all 2,967 physical KDAT records and 2,966 current object-segment rows. The physical records are contiguous and non-overlapping from byte 235 through EOF (5,702,099); the initial 235 bytes are outside the record sequence. All 4,687 parser intervals overlap record coverage: 4,564 are fully contained in one record and 123 cross exactly one record boundary. All 123 crossing intervals are Item category; none crosses more than one record boundary. Item 109 is a concrete case and its 8-byte KIDX 73 entry itself straddles the boundary.

The object-segment status counts reproduce exactly: 2,336 `unique_full_containment`, 193 `partial_overlap`, and 2,158 `outside_known_segments`. Thus `outside_known_segments` means not covered by the current segment manifest, not absent from the KDAT file. The physical record, parser and object-segment boundaries are independent. A fragment-aware byte-range join is required; one parser interval need not equal one record or segment. Full audit: [Parser/KDAT record boundary audit](pxg_parser_kdat_record_boundary_audit_20261225.md). No production SPR/DAT files changed.

---

## Item 109 crosses KDAT record and segment boundaries (2026-12-25)

Parser sequence 10 is native Item ThingType 109, KDAT interval [1105,1200), 95 bytes. It crosses record ordinal 2's end / record ordinal 3's start at 1131, and it also crosses KIDX object 3's current segment start at 1156. Its 23-byte prefix is followed by nine 8-byte references KIDX 73–81. KIDX 73 spans [1128,1136), so its first 3 bytes are in record 2 and last 5 in record 3. KIDX 76 spans [1152,1160), so its first 4 bytes are before the object-3 segment and last 4 are inside it. This proves record and segment boundaries are not guaranteed to align with ThingType parser entries or individual reference entries.

The existing `partial_overlap` classification for Item 109 is therefore not evidence of malformed data; it reflects different physical and logical boundaries. The crosswalk needs byte-range fragments that preserve parser-entry identity across records and segments. Full audit: [Item 109 cross-boundary layout](pxg_item109_crosses_kdat_record_and_segment_boundaries_20261225.md). No production SPR/DAT artifact was modified.

---

## KDAT record 2 layout: consecutive Item ThingTypes 100–108 (2026-12-25)

The 896-byte KDAT record ordinal 2 occupies [235,1131). Nine native parser intervals for Item ThingTypes 100–108 are contiguous inside it, with no gaps/overlaps: Item 100 [308,459), 101 [459,514), 102 [514,533), 103 [533,650), 104 [650,801), 105 [801,826), 106 [826,919), 107 [919,1012), and 108 [1012,1105). The 73-byte prefix and 26-byte suffix remain unclassified.

Raw Item 100 bytes confirm the frame descriptor `01 01 01 04 04 01 01` and sixteen consecutive 8-byte KIDX entries with values 1–16. The entries start at absolute KDAT offsets 331, 339, ..., 451; KIDX 2 is the second entry at offset 339 (zero-based reference index 1). This independently matches the native snapshot's 1×1, 4-layer, pattern-X=4, single-phase vector and its ordered KIDX references. It identifies the serialized location of KIDX 2, but does not explain the runtime fallback/cache behavior.

Keep KDAT record ordinal 2 distinct from KIDX object index 2 and native ThingType Item 100. The record's extracted string `Stones` is not proof of Item 100's name. Full evidence and byte layout: [KDAT record 2 Item 100–108 layout audit](pxg_kdat_record2_item100_108_layout_audit_20261225.md). No production SPR/DAT artifact was changed.

---

## Item 100 parser bytes located inside KDAT record 2 (2026-12-25)

A new cross-reference narrows the unresolved parser-to-segment join. Native Item ThingType 100 consumes KDAT byte interval [308,459): parser cursor 300..451 plus the verified stream base +8. Its 256-byte window is an exact unique match. The KDAT record dump independently places record ordinal 2 at [235,1131), so the entire Item 100 interval is physically inside that record. The segment manifest still reports `outside_known_segments`, because it has no validated segment row for KIDX object index 2.

Do not conflate KDAT record ordinal 2, KIDX object index 2, native ThingType ID 100, or server Item ID. Record 2's extracted string metadata is `Stones`, but that is not evidence that ThingType 100 is the Stones item. The KIDX pointer entry for object index 2 still decodes to container offset 4; this new containment result does not prove that object index 2 owns the record or that the parser interval is a sprite frame group.

Audit and reproducible evidence: [Item 100 KDAT record-2 interval audit](pxg_item100_kdat_record2_interval_audit_20261225.md). Next: decode the internal structure of record 2 and correlate adjacent parser-consumed intervals with group markers/cardinalities. No production DAT/SPR files were changed.

---

## Item 100 UIItem resolver capture path prepared (2026-12-25)

The existing Frida probe already hooks the two resolver callsites inside the native UIItem ThingType renderer: `0x293158` (frame record in RBP) and `0x29364C` (frame record in RDI). At each site it reads the ThingType pointer from RBX, KIDX from R8, the selected 12-byte frame record, and the ThingType ID/category passed on the stack. It validates record-KIDX and object-vs-argument identity before carrying the context into resolver/fallback events.

This provides a normal-UI route to observe Item 100; no dedicated ThingType viewer is required. The previous resolver-only capture was exercised around Item 383 and therefore did not establish runtime behavior for Item 100/KIDX 1..16.

A reproducible 120-second capture command, event filters, interpretation limits, and preservation instructions are documented in [Item 100 UIItem resolver capture procedure](pxg_uiitem_item100_resolver_capture_procedure_20261225.md). The capture has **not** yet been performed. The next evidence required is a valid UIItem context with category Item, ThingType ID 100, and its KIDX/reference_index, followed by the corresponding resolver result and any cache-miss fallback/seek details. A missing seek alone is not proof of an invalid KIDX because cache hits can bypass fallback.

KIDX 2 remains unresolved. Its decoded KDAT offset 4 lies inside the container header, but this does not establish whether the native resolver serves it from cache, treats it specially, returns an empty image, or fails. No sprite was synthesized and no production DAT/SPR data was changed.

---

## New U16-key insertion candidates: 0x21EC30 / 0x21ECF0 (2026-12-25)

Workflow [51721203684](https://github.com/SmiteBoost/pokesprdat/actions/runs/51721203684) completed successfully; artifact `17823224697` contains full disassembly. Functions `0x21EC30–0x21ECE1` and `0x21ECF0–0x21EDA1` allocate `0x28)-byte nodes, store a U16 key at node `+0x20), zero the low byte at `+0x22), and call `0xEE1500` with the tree header at `this+8). They increment the container count at `this+0x28`.

This relative layout matches the known global skip-map offsets **if** the receiver is `this = g_things+0x200`: header `this+8 = g_things+0x208), count `this+0x28 = g_things+0x228). This is a strong lead, not yet proof. The current scan does not resolve the RCX argument at callers of these wrappers. We also do not know whether the upper byte at node `+0x23` is initialized by allocator `0xEEF700` or another helper; do not treat the low-byte store as a recovered U16 skip value.

Function `0x21F4C0` uses a distinct `0x48)-byte node layout and helper `0x21E770`; it remains a separate container candidate. Full evidence and limitations: [candidate report](pxg_native_u16_tree_candidates_21EC30_21ECF0_20261225.md). No skip sizes or production DAT/SPR data were changed. Next: trace direct callers of `0x21EC30`/`0x21ECF0` and prove whether RCX equals `g_things+0x200`; inspect `0xEEF700), `0x21E890`, and all writes to node `+0x22/+0x23`.

---

## DAT loader paths added to global skip-map writer investigation (2026-12-25)

After disproving `0x2B9F20` as a global skip-map writer, the disassembly target list was expanded to include `loadDat` (`0x28A7B0`), `loadDatExtra` (`0x287470`), and the ordered-tree insertion helper `0x28CAD0`, alongside the existing tree/parser targets. This should expose the full callsites and callees around the manager reset and DAT/extra-DAT load paths, rather than relying only on global-pointer xref correlation.

Scanner change: commit `41e44a3`. Validation and disassembly runs: [PXG native PE loader xrefs 51722120335](https://github.com/SmiteBoost/pokesprdat/actions/runs/51722120335) and [Python syntax checks 51722120200](https://github.com/SmiteBoost/pokesprdat/actions/runs/51722120200). Results are pending inspection. No skip-map writer or dynamic U16 values are claimed yet.

---

## Disassembly result: 0x2B9F20 is not the global skip-map writer (2026-12-25)

Workflow [51720990638](https://github.com/SmiteBoost/pokesprdat/actions/runs/51720990638) completed successfully and published artifact `17823294014`. The expanded disassembly includes the complete function `0x2B9F20–0x2BAF34` and helper `0xEE1500–0xEE17DF`.

The insertion call at `0x2BA90A` passes:
- RCX = insertion-side flag;
- RDX = newly allocated node in R13;
- R8 = parent/current node in R12;
- R9 = local tree header at `[rsp+0x40]`.

The helper `0xEE1500` uses R9 as the tree header/sentinel and updates its root/leftmost/rightmost links. In this callsite, that header is stack-local to `0x2B9F20`, not the global `g_things+0x208` header. The function's RIP-relative global-pointer reference elsewhere in its body does not change the insertion target. Therefore `0x2B9F20` is a false positive for global skip-map population and is excluded from that hypothesis.

The earlier caller census still has no proven writer for the global `g_things+0x208/+0x210` skip-size tree. No dynamic U16 key/value entries or per-attribute skip sizes have been recovered. The next investigation should focus on the remaining generic-insertion callers and the constructor/load-time paths that can pass the actual global tree header; do not use this local tree or infer skip sizes from it. No DAT/SPR outputs were changed.

---

## Expanded disassembly correction for global manager candidate (2026-12-25)

Correction to the earlier pending note: workflow [51717931235](https://github.com/SmiteBoost/pokesprdat/actions/runs/51717931235) completed successfully, but its artifact did not contain the intended helper disassembly. Inspection showed that the scanner focus list omitted candidate function `0x2B9F20`, and the workflow upload list only included the old `20261224` output directory. Therefore that run did not resolve the candidate.

Commits `01d34f1` and `e06f31d` correct both issues: `0x2B9F20` is now in `FOCUS_RVAS`, and the workflow uploads `Saidas/pxg_gthings_tree_helpers_20261225/**`. The validation/re-analysis run is [51720990638](https://github.com/SmiteBoost/pokesprdat/actions/runs/51720990638); it was in progress when this note was written. Inspect its artifact before claiming that `0x2B9F20` writes into the global `g_things+0x208/+0x210` tree. No skip-size values have been recovered and no production DAT/SPR change is implied.

---

## Generic insertion caller census and new manager candidate (2026-12-25)

Workflow [51712680286](https://github.com/SmiteBoost/pokesprdat/actions/runs/51712680286), artifact `17819553409`, completed successfully. The new caller scanner found 101 direct calls to generic insertion helpers: one call to `0xD121B0` (the already-known `manager+0xF8` cache in `0x287290`) and 100 calls to `0xEE1500`.

Cross-correlating `0xEE1500` callers with functions referencing the global `g_things` pointer leaves `0x28ECD0`, `0x295430`, and `0x2B9F20`. The first two are already associated with parser/per-ThingType paths. `0x2B9F20` is a new candidate: it loads the global manager pointer at `0x2BA650` and calls `0xEE1500` at `0x2BA90A`, passing that manager pointer as an insertion argument. This is not yet proof that the target is `g_things+0x208`.

Workflow [51716796861](https://github.com/SmiteBoost/pokesprdat/actions/runs/51716796861) was started to emit full disassembly for `0x2B9F20`, `0xEE1500`, and `0xD121B0`. Its result is pending. No U16 skip-map values have been recovered.

---

## Correction: loadKeys is a separate cache path, not skip-map population (2026-12-24)

The successful expanded scan in workflow [51688665767](https://github.com/SmiteBoost/pokesprdat/actions/runs/51688665767), artifact `17810845794`, disassembled `0x2921B0`, `0x2924B0`, `0x287290`, and `0x292540`.

- `0x2921B0` is reference-counted buffer/object cleanup and accounting.
- `0x2924B0` replaces a record pointer and routes the released-size total to `0x287290`.
- `0x287290` updates a separate manager cache rooted at `+0xF8` (including a generic insertion call to `0xD121B0` with `this = manager+0xF8`).
- `0x292540` resolves/validates cached ThingType/category/id data and uses other manager fields; no write to `+0x208/+0x210` was identified.

Therefore, `loadKeys` is not established as the writer of the 120-entry dynamic-attribute skip map. Do not infer skip values from its cache records. Next: enumerate callers of generic tree insertion helpers and inspect the effective manager-relative root passed at each call, especially `g_things+0x208`.

---

## Correction: native attribute skip-map global xref target (2026-12-24)

The first run of the new skip-map xref scanner reported zero references to RVA `0x1178997`. That negative result was invalid: the parser instruction at RVA `0x28EDD0` is `mov r9, qword ptr [rip + 0xee9bb9]`, whose RIP-relative target is `0x1178990`. The scanner's helper expects the instruction start address, but its initial self-test had supplied the next-instruction address and thereby encoded an off-by-seven error in the configured target.

Commit `8f9c9ee` corrects `DEFAULT_GLOBAL_RVA` to `0x1178990` and fixes the self-test to pass instruction start RVA `0x28EDD0`. The corrected native PE scan is running as Actions run `51660299188`; inspect its artifact before making any claim about the number of code references or the map initializer. The earlier zero-reference result must not be used as evidence.

---

## Targeted KIDX resolver correlation and resolver-only mode (2026-12-24)

The attempt-2 live snapshot recorded 31 resolver calls, but none could be joined to a ThingType frame record. The earlier probe only tried R14/R15 at resolver entry. Static consumer disassembly proves that RVA `0x28DC40` holds the ThingType pointer in R14 and the selected 12-byte frame record in R15, and calls the shared resolver at `0x28DD61` and `0x28DFB5`.

The Frida probe now hooks both callsites, captures R14/R15/R8D before the resolver call, validates the record against the ThingType vector at `+0xB0/+0xB8` (12-byte stride), and carries the per-thread context into the resolver hook only when the KIDX matches. Resolver result rows identify `context_source` as `consumer_callsite` or `resolver_entry`; only the former with `context_valid=true` is suitable for a ThingType join.

A fast `-ResolverOnly` mode was added to `run_pxg_thingtype_snapshot.ps1`. It skips the expensive 89,055-object frame snapshot and observes only resolver calls. The Python probe now permits resolver capture without `--capture-frame-references`, and its self-test checks both consumer callsites in the resolver-only agent.

Detailed procedure and interpretation limits: `Saidas/pxg_targeted_kidx_resolver_context_capture_20261224.md`.

Example targeted run (requires PXG already open and a preview that actually renders Item ThingType 100):
```powershell
powershell -ExecutionPolicy Bypass -File .\run_pxg_thingtype_snapshot.ps1 -ResolverOnly -DurationSeconds 90 -OutputPath "Saidas\pxg_resolver_only_item100_20261224.jsonl"
```

Item 100 is a candidate because the prior partial vector snapshot shows low KIDX 1–16 with A=0/B=0. The improved live correlation has not yet been captured; no low-key resolution result is claimed. CI validation is pending for commits `96cca46`, `c61d011`, `2ad76e4`, and `4692d4c`.

---

## Expanded partial ThingType-to-native-frame SPR crosswalk (2026-12-24)

The previous 258-ThingType strict subset is preserved. The crosswalk now indexes the complete corrected physical KDAT export (21,194 groups / 55,258 ordered references), rather than only the older 7,606-row group manifest.

- 1,323 Item ThingTypes have one exact physical KDAT group match.
- 3,657/3,657 frame-reference rows passed the native vector, physical KDAT reference, native-frame SPR map, and coordinate-index checks; zero mismatches.
- 1,279 unique physical groups and 2,333 native parent sprite IDs are represented.
- 2,563 unique output SPR IDs are used: 2,562 nonblank and one blank ID (1854).
- 41 physical groups are shared by multiple ThingTypes, accounting for 44 extra ThingType-to-group assignments.
- 371 ThingTypes remain ambiguous, two exact-vector cases have metadata mismatches (ThingTypes 1491 and 1495; physical group 20740), and 5,215 have no exact physical vector match. None are guessed.
- The previous 258 physically joinable matches are preserved with the same object/record/marker key. The old manifest had 491 exact matches, of which 233 are absent from the corrected physical export; this expanded pass adds 1,065 verified ThingTypes beyond the prior physical subset.

The five-field native-to-physical metadata mapping was tested against all 120 permutations. One mapping is the unique best result (1,323 unique matches; second best 1,315):

| Raw native snapshot field | Physical KDAT / DAT field |
|---|---|
| layers | pattern_x |
| pattern_x | pattern_y |
| pattern_y | pattern_z |
| pattern_z | animation_phases (phases) |
| animation_phases | layers |

The candidate builder now exports explicit DAT aliases and decodes phase/layer/pattern indices using this corrected order. All 3,657 derived coordinate tuples match the independently generated native-frame SPR map.

The validated pair artifacts were published by workflow run 51658309014:
- Native-frame SPR artifact: pxg-redemption-1098-native-frame-sprites, ID 17796768431; 33,347 sprite IDs, 33,346 nonblank, one blank record; SHA-256 810e26e5137000b650d8adf231cb295ca0b381a448068844e0e688ef8ed34eea.
- Expanded ThingType/KDAT/SPR crosswalk artifact: pxg-partial-thingtype-native-frame-spr-crosswalk, ID 17796973165.
- Static Item DAT artifact: pxg-partial-thingtype-static-dat, ID 17798341076; things.dat is 90,671 bytes, SHA-256 10e896f2d19e596934a8446e12d67686bee27266cc5d5671a4d2e1599e369e3a.

The crosswalk summary reports zero native-reference CSV mismatches, physical tuple mismatches, SPR-map mismatches, coordinate mismatches, or output-ID range errors. The DAT writer's round-trip validator returned PASS: 6,911 Item records, 7,516 total frame references including placeholders, 90,671 bytes parsed, and zero trailing bytes. The Python syntax/self-test workflow also completed successfully (run 51658309043).

### Static partial Item DAT

The DAT contains 1,323 mapped Item ThingTypes and 5,588 placeholders, preserving the contiguous Item ID range 100–7010. It emits 1,928 phase-zero sprite references, 1,534 unique phase-zero output IDs, and 20 blank references to the same blank output ID.

- 210 multi-phase ThingTypes are intentionally reduced to phase zero; no Animator conversion is guessed.
- 3,385 recognized standard attribute records exist across the 1,279 unique physical groups (3,489 assignments across ThingTypes, including shared groups). Only the parsed standard-attribute prefix is emitted; opaque PXG extension tails are omitted.
- Attribute serialization uses raw_serialized_id (raw ID 16 maps to serialized ID 253). thing_attr_id is an internal enum ID and must not be written as the DAT byte.
- The binary DAT passed the existing Redemption 10.98 writer and round-trip validator. Runtime loading in Redemption remains outstanding.

This remains a partial Item-only reconstruction. Unmapped IDs are placeholders; animation, opaque extension attributes, Creature/Effect/Missile categories, and full client runtime validation remain open.

---

## Partial ThingType frame snapshot audit (2026-12-24)

Independently audited committed raw snapshot `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl` (blob SHA `a655eb158aa8bae803fed9b7fcb9a086823893ba`). It contains 90 valid JSONL records and batches 0–53: 54 complete batches × 128 = 6,912 captured object bodies out of 89,055 selected unique objects (7.76%). These bodies represent 7,014 category/ID slots: Item 0–7,010 plus Creature/Effect/Missile ID 0. One shared placeholder body maps to 103 slots (Item 0–99 and the three non-Item category-zero slots); the other 6,911 bodies map one-to-one.

The 6,912 bodies contain 18,704 frame-reference records (3,783 low KIDX and 14,921 high KIDX; 12,031 distinct KIDX values). All captured bodies passed memory/vector readability, non-truncation and pattern-product count checks. The capture has no full-snapshot completion marker and remains partial.

There are 32 resolver result records; all resolved to valid image vectors with pixel_count = width × height, but all have `context_valid=false` and `kidx_argument_matches_record=false`. They cannot yet be joined reliably to ThingType rows and must not be promoted to a production crosswalk.

Detailed audit and a reproducible PowerShell/Python check: `Saidas/pxg_partial_frame_snapshot_audit_20261224.md`. The parallel session has already added a partial candidate/crosswalk build to `.github/workflows/pxg-python-syntax.yml`; await its Actions run and inspect artifact `pxg-partial-thingtype-kdat-crosswalk` before duplicating that work.

---
## Runtime ThingType capture — 90-second run (2026-12-24)

The user committed `Saidas/pxg_thingtype_post_login_90s_20261224.jsonl` in commit `24191c0d0ba097bb40f93f871b4b979bb64903d3` (capture file: 10,499,341 bytes; blob SHA `59c33a34bcc70da5a23fb888eca8892393db2932`). Independent JSONL audit: 5,031 lines, zero malformed records, one `ready`, 1,676 parser-enter, 1,676 parser-leave, 1,676 vector-insert, one `cleanup_start`, and one `capture_end`.

All 1,676 parser sequences are continuous (1–1,676), on thread 38532, and correlate across enter/leave/insert. All observed ThingTypes are Item category 0, IDs 100–1,775 inclusive; no Creature, Effect, or Missile parser events were captured. Every insertion passed the captured slot/category-ID and stored-pointer/parser-object checks (zero failures). This is a valid additional runtime sample, but it is still only the first 1,676 Items and does not validate a complete startup load or the four-category loader.

Hook timestamps span 79.086 seconds, from 2026-12-24 13:01:35.339Z to 13:02:54.425Z. Parser-enter intervals: median 47 ms, p95 56 ms, maximum 102 ms. Host receive elapsed time for parser events spans 11.028–90.109 seconds; after aligning the first hook timestamp, the host-receive offset remains tightly between 11.0198 and 11.0377 seconds (median 11.0250 s). This indicates the host callback stream tracked hook-time progression closely after the first event; the approximately 11-second initial offset is not evidence of a growing callback backlog. The capture ran for 90.139 seconds and stopped by `duration_elapsed`.

The 90-second run therefore does not yet answer whether parsing continues after the login screen: its last observed parser ID is only 1,775 and all events remain Item category 0. The user should confirm whether the login screen was visible before the capture ended. If it was, the next experiment should keep the client open beyond login and capture a longer interval or attach after login, rather than assuming a duration-only startup capture covers all categories.

Cleanup remains unconfirmed: `capture_end.cleanup_completion_confirmed=false`, cleanup elapsed 5.013 seconds, and the warning reports Frida cleanup still blocked. The capture itself is intact and valid; do not interpret the cleanup warning as a parser failure or a PXG crash. The commit also contains `__pycache__/pxg_capture_thingtype_runtime.cpython-314.pyc` and `mydata/minimap.otmm`; these appear unrelated to the runtime evidence and should be reviewed for accidental generated/local artifacts before future commits.

## Frida capture shutdown hardening (2026-12-24)

The user encountered `KeyboardInterrupt` while Frida's synchronous `session.detach()` was waiting during the script's `finally` cleanup. This is a shutdown/cleanup interruption, not evidence that parser capture itself failed. The probe writes each event by opening/appending/closing the JSONL file in its message callback, so already received events should remain on disk even if detach hangs; inspect the file's final line and event counts before deciding whether to rerun.

Commits `9734e49e4eb2b7a22031068df3892af2307e0edf` and `049a524827f38edb0247ed91aac00c18e3a9c94c` move script unload and session detach into a daemon cleanup thread with a 5-second join timeout. This prevents a blocked Frida cleanup from indefinitely withholding the capture summary. The timeout warning does not prove Frida detached successfully; if it appears, verify the PXG process state before another attach. The new capture has not yet been validated; request the JSONL event counts and inspect it before repeating the run.

## Runtime vector insertion capture validated (2026-12-23)

The user supplied and committed `Saidas/pxg_thingtype_vector_insert_validation.jsonl` (6,022,365 bytes; capture blob `1dba4eada9c3683f7d30f1f7a9cf97ec0cfe6c4b`). It contains one `ready` record, 1,000 parser-enter events, 1,000 parser-leave events and 1,000 post-store vector-insertion events. All events are on thread 36008 and correlate by sequence. The bounded run covers Item category 0 only, IDs 100–1099 (continuous); it did not reach Creature/Effect/Missile.

Independent audit of all 1,000 insertions: zero failures for parser leave correlation, category/ID constraints, vector begin/end/capacity ordering, `slot == vector_begin + ID * 8`, live-vector bounds, and stored-pointer identity. There were zero memory-read errors. The observed absolute parser return address is `0x7ff645d6ace1`; the module base from the same capture is `0x7ff645ae0000`, so this is exactly base + RVA `0x28ACE1`.

A validator defect was found while analyzing this capture: it compared the absolute return address with a bare RVA suffix, which fails under ASLR. Commit `158fb87e17d8703d3e27c3e4778243331a43ad14` fixes this by reading the module base from the `ready` event and comparing the full absolute address to base + RVA; the default input/output paths now match this validation capture, and the self-test includes a module base. The 1,000-event result is valid; it is not a four-category/full-load capture and does not establish KDAT ownership or KIDX low/high resolution.

Next runtime step: repeat with a larger `--max-events` / `--max-vector-events` limit and enough duration to cover the full startup loader, then verify categories 0–3. Do not assume simply increasing the limits guarantees all categories; inspect final event counts and whether the client completed loading.

## Runtime vector insertion analyzer added (2026-12-23)

Added `pxg_analyze_thingtype_vector_insert_capture.py` to independently validate parser-event correlation, return RVA `0x28ACE1`, category/ID start constraints, vector pointer ordering, `slot == begin + ID*8`, live vector bounds and the stored pointer identity. It emits JSON, CSV and Markdown summaries and includes a synthetic pass/fail self-test. The Python syntax workflow now compiles it and runs the self-test; the workflow run triggered by commit `fa9478f2b2d07970d673606e82239f5e664f63ff` is pending. No live vector-insertion capture has been analyzed yet.

## Native parser confirms exact KIDX/A/B tuple widths (2026-12-23)

Static disassembly of parser `0x28ECD0..0x2921AD` now proves the native parser reads each frame reference as U32 + U16 + U16 (8 input bytes) and stores it as three U32 fields in a 12-byte native record at ThingType vector offset `+0xB0`. The tuple loop at `0x291340..0x291392` reads the same 8-byte wire shape used by the corrected KDAT exporter. Tuple count is the product of five U8 pattern/count fields at `+0x70,+0x74,+0x78,+0x7C,+0x80`. This confirms wire widths and native storage stride; it does not decode A/B semantics or low/high KIDX lookup. Report: `Saidas/pxg_native_thingtype_kidx_ab_reader_20261223.md`. Next: trace downstream readers of the `ThingType+0xB0` vector to find namespace dispatch and low-object expansion.

## Next runtime validation — ThingType vector insertion (2026-12-23)

The parser probe now supports opt-in capture at RVA `0x28ACF9`, immediately after the statically verified pointer store in the four-category loader. The hook records category, ThingType ID, parsed pointer, vector header/bounds, actual slot and stored pointer, then correlates with the parser event returning to `0x28ACE1`. It is disabled by default and bounded with `--max-vector-events` to avoid slowing normal captures. Command and expected checks: `Saidas/pxg_thingtype_vector_insert_capture_plan_20261223.md`. Probe commit: `2f0c3f81aee50c4e2edc9ab8acb2940191ac247e`; plan commit: `5aea551b02ea24e8cf9ee6096dda6f50c8e93b13`. No new runtime capture has been collected yet. The next useful external step is one 450-second startup capture with `--capture-vector-insertions`; analyze whether all observed stores match `vector_begin + ThingType ID * 8` and the parsed object pointer.

## Current binary identity clarification and native parser caller revalidation (2026-12-23)

The root `pxgme.exe` is the updated client identified by the user. Do not treat the 20,762,624-byte on-disk file length and the 21,606,400-byte Frida loaded-module size as conflicting file sizes; the latter is a mapped-image extent. The native PE artifact from workflow #21 (artifact 17724482618) was reviewed. It confirms two direct parser callsites at `0x288239` and `0x28ACDC`; the latter is in the four-category vector-population loop with Item IDs beginning at 100 and Creature/Effect/Missile IDs beginning at 1. See `Saidas/pxg_native_pxgme_updated_binary_revalidation_20261223.md`. This resolves the earlier binary-size concern, not the low/high KIDX lookup semantics.

## Corrected sprite-export and candidate reachability result (2026-12-23)

GitHub Actions run `51480441714` completed successfully with the corrected KDAT sprite exporter and candidate reachability artifacts. Follow-up run `51480506007` also passed the Python compile and self-test workflow after the graph field-label correction.

- Corrected physical export: 21,194 groups, 55,258 KIDX/A/B references, 291,937 high-KIDX parent mappings available, 29,613 outer parents used, 29,613 native sprite IDs.
- 32x32 legacy expansion model: 172,697 padded DAT slots; largest group 3,136; zero groups exceed 4,096 slots. This is numeric feasibility only; native A/B X/Y destination offsets are now proven, while crop order and exact alpha handling remain unresolved.
- Candidate reachability from 91 strict source-object roots: 847 direct low-KIDX edges, 3,039 recursive low-KIDX edge occurrences, 1,295 combined unique object edges.
- 12,921 candidate sprite-reference rows: 3,146 direct and 9,775 transitive; 79/91 roots have at least one candidate (75 direct, 29 transitive, overlap25); 12 roots have none.
- Candidate rows cover 322 reachable KDAT objects, 8,745 distinct high KIDX values and 6,866 computed native sprite IDs.

The candidate CSV inherits the corrected export's parent/native-ID resolution and preserves raw A/B. The 9,775 transitive rows remain hypotheses until the native low-KIDX consumer is traced. The earlier one-hop artifact using the 2026-12-22 manifest is superseded and must not be used for final counts. Details: `Saidas/pxg_kdat_physical_export_audit_20261223.md` and `Saidas/pxg_low_kidx_candidate_sprite_reachability_20261223.md`.

## Native KIDX namespace-bound constant scan added (2026-12-23)

Extended `pxg_scan_native_pe_loader_xrefs.py` to find immediate operands matching the observed KIDX boundaries/counts 2,967 (`0xB97`), 294,904 (`0x47FF8`) and 294,903 (`0x47FF7`). It preserves instruction RVA, containing function and surrounding disassembly in JSON/CSV, and the native PE workflow uploads the new outputs. The JSON newline writer was corrected before the follow-up workflow.

This is a static narrowing tool only; constants may be unrelated. The user confirmed that the root `pxgme.exe` in the repository is the updated executable used for runtime capture. The 20,762,624-byte figure is on-disk file length; the 21,606,400-byte Frida figure is the loaded module/image extent, so these are not directly comparable. The zero-hit immediate-constant scan remains limited to immediate operands and does not settle the resolver. See `Saidas/pxg_native_pxgme_updated_binary_revalidation_20261223.md`. Report: `Saidas/pxg_native_kidx_namespace_constant_scan_20261223.md`. Native PE workflow #19 failed because the report list was not closed; commit `f9af84a97810` fixed that delimiter, and commit `6b28ae5a93fc` separated the following KIDX xref loop after a second syntax issue was found. Follow-up native workflow #21 (run `51479464741`) and Python workflow #87 (run `51479492988`) are in progress. Do not mark the scanner validated until these runs pass.

---

## Recursive low-KIDX object graph result (2026-12-23)

Report: `Saidas/pxg_low_kidx_object_graph_audit_20261223.md`.
Tool: `pxg_audit_low_kidx_object_graph.py` (included in Python syntax CI with self-test).

Starting from 2,713 low-KIDX references in the attempt-2 parser groups (1,568 distinct roots), following low-KIDX references inside each target object segment yields a closure of 1,697 nodes: 1,696 resolved and one unresolved (KIDX 2). The closure contains 1,229 unique object-to-object edges, 3,039 low-reference occurrences, 10,371 accepted groups, and 23,271 high-range KIDX tuple candidates (17,716 distinct values), not all yet reconciled with the stricter corrected physical-group export. 655 objects contain groups, 613 contain high references, and 199 contain further low references. The candidate graph is acyclic, has no self-edges or nontrivial SCCs, and reaches depth 4. KIDX 0 has fan-in 134 but no accepted group; treat it as a high-sharing/empty candidate, not a proven null sentinel.

This is a structural graph based only on accepted FF FF groups and valid KIDX/A/B tuples. It does not prove the native client recursively expands low KIDX references. Unframed preambles and opaque PXG payloads are excluded. Preserve all low edges and A/B values; do not flatten into production DAT until native consumer semantics are confirmed. The separate parser-source-object → low-KIDX-target graph now admits a source edge only for `unique_full_containment` rows with exactly one numeric source object index; partial-overlap, multi-object and outside-segment rows remain unresolved rather than being coerced into an object ID.

---

## Candidate sprite reachability audit added (2026-12-23)

Added `pxg_audit_low_kidx_candidate_sprite_reachability.py`. It combines strict parser-source-object → low-KIDX edges with recursively scanned KDAT object → object edges, then performs cycle-safe BFS from the 91 KDAT objects with strict Item-ID ranges and joins each reachable object to the high-KIDX sprite-reference manifest. It preserves root Item IDs, reachable object and minimum low-KIDX depth. The recursive closure currently finds 1,697 nodes (1,696 resolved, one unresolved KIDX 2), 1,229 unique object edges and 23,271 high SPR-parent references within the closure. This remains a structural candidate graph, not proof that the native renderer recursively expands these references or that A/B semantics and final DAT ordering are known.

CI compiles and self-tests both graph tools, builds the recursive object graph before the candidate sprite join, and uploads separate artifacts. Python run #87 failed because the reachability self-test expected the one-hop closure `{1,2,3}` after adding recursive edges to objects 5 and 6; commit `2cc0fec6addc` corrected the expected closure to `{1,2,3,5,6}`, and run #88 is queued. See `Saidas/pxg_low_kidx_candidate_sprite_reachability_20261223.md` and `Saidas/pxg_low_kidx_object_graph_audit_20261223.md`. Do not promote transitive rows to production SPR/DAT until native consumer behavior is confirmed.

---

## New structural finding — low and high KIDX namespaces in parser groups (2026-12-23)

Report: `Saidas/pxg_parser_group_kidx_namespace_audit_20261223.md`.
Reproducible script: `pxg_audit_parser_group_kidx_namespaces.py` (Python syntax CI compiles it and runs its synthetic self-test).

Scanning all 4,687 attempt-2 parser intervals finds 3,080 accepted frame groups: 1,218 low-KIDX-only, 1,840 high-KIDX-only, 22 mixed, and 1,607 with no accepted group. The 8-byte tuple remains `u32 KIDX | u16 A | u16 B`, but KIDX has two namespaces: 0..2966 points into KDAT object pointers; 2967..294903 points into SPR parent entries. The groups contain 2,713 low references (2,712 resolve to the KDAT object-segment manifest; one does not) and 6,454 high SPR-parent references. There are 1,568 distinct low KIDX values and 4,260 distinct high KIDX values. The sole unresolved low target is KIDX 2: the pointer map gives it decoded offset 4 but no physical record/segment, and index 2 is the only missing index in the 0..2966 segment namespace. This is likely a reserved/empty/header-alias pointer, but its renderer meaning is unknown; it is not the same as physical KDAT record ordinal 2 (`Stones`). The group scanner now exports every 8-byte tuple to `thingtype_group_kidx_references.csv`; `pxg_analyze_parser_group_kidx_graph.py` builds a cycle/fan-in-aware source-object → low-KIDX-target graph, and the candidate sprite reachability audit explores high-KIDX references reachable from the 91 strict Item roots. The CI workflow now builds/uploads these artifacts; the flattened-reference and graph self-tests are being validated in the latest runs.

Concrete examples: Item 100 has a 16-entry group referencing low KIDX 1..16; Item 110 references low KIDX 82, which resolves to KDAT object segment 82; Item 105 has a direct high KIDX 270248; Item 383 has a two-layer group with alternating low KDAT-object refs and high SPR-parent refs. This shows that the corrected SPR-reference export (high KIDX only) is not the whole ThingType group grammar. Do not treat low KIDX as sprite IDs or recursively expand it into production DAT until the native consumer is traced. The 2,336 strict KDAT-segment→Item-ID mappings remain unchanged.

---

## Attempt-2 object-to-Item ID ranges pass a global consistency audit

The reproducible audit `pxg_audit_parser_crosswalk_object_ranges.py` validates the 91-row object summary against the complete 4,687-event attempt-2 parser crosswalk.

Results:
- 91/91 KDAT objects have contiguous native Item ID ranges.
- No overlap exists between verified object ranges; no native Item ID is assigned to multiple KDAT objects.
- The verified IDs span 110–4,733 and contain 2,336 IDs.
- There are 89 gaps between verified object ranges, totaling 2,288 unassigned IDs inside that envelope (50.52% coverage).
- All 4,687 parser events have unique Item IDs from 100 through 4,786. The 2,336 verified IDs exactly equal the IDs in the 91-object summary.
- The remaining 2,351 events partition exactly into 2,288 gaps inside 110–4,733, 10 lower-edge IDs (100–109), and 53 upper-edge IDs (4,734–4,786).
- KDAT object-index order does not match native Item ID order; e.g. object 1 maps to 386–400 while object 3 maps to 110–131.

This is a consistency check, not additional runtime evidence. None of the gaps may be interpolated. The 193 partial-overlap and 2,158 outside-known-segment parser intervals remain unresolved. Report: `Saidas/pxg_parser_crosswalk_object_range_audit_20261223.md`. Python CI run #57 (run ID `51477783395`) passed compilation, the auditor's synthetic partition test, and the committed crosswalk audit; the full workflow is still running through later evidence-generation steps.

---

## Native parser caller proves four-category vector ID/index iteration (2026-12-23)

Successful native PE workflow #15 found two direct callers of parser RVA `0x28ECD0`. The full 650-instruction body of caller `0x28A7B0..0x28B444` is now retained by the scanner and analyzed in report `Saidas/pxg_native_thingtype_parser_callers_20261223.md`. Follow-up native PE workflow [#51476847424](https://github.com/SmiteBoost/pokesprdat/actions/runs/51476847424) passed and exported the full caller instructions.

The complete loop proves, for this checked-in static binary:
- R14D iterates category enums 0..3.
- EDI carries the category-local ThingType ID passed to the parser in EDX.
- R12D carries the 8-byte vector slot index.
- RBP advances by 0x18 between the four 24-byte category vector headers.
- The parser result pointer is stored at `vector_begin + index * 8`.
- Item starts at ID/index 100; Creature, Effect and Missile each start at ID/index 1.
- After each category vector is exhausted, the loader increments category and resets the next category's ID/index to 1.

This is stronger than the earlier single Item/100 example: the loader statically iterates all four category vectors and uses the same category-local ID as the vector index. Combined with the parser's stores of R8B to `ThingType+0x1C` and EDX to `ThingType+0x20`, this establishes the category-local ID/index contract for this loader path. It does not assign KDAT objects to all 89,157 ThingTypes; only 2,336 attempt-2 Item IDs currently have strict KDAT-segment mappings.

The full-vector inventory builder now emits `native_thingtype_id`, `id_assignment_basis` and `id_assignment_verified_by_static_loader` while preserving the legacy candidate column. Its summary validates the expected 89,054 ordinary entries (70,301 Item, 11,420 Creature, 6,543 Effect, 790 Missile) and 103 shared sentinel slots. The builder self-test now exercises the four-category index assignment.

The second caller at `0x287470..0x28A2B9`, callsite `0x288239`, passes category dynamically from SIL and ID from EDI.

Build caveat remains: workflow #15 analyzed checked-in `pxgme.exe` (20,762,624 bytes), while the updated runtime capture reports a 21,606,400-byte executable. Its observed return RVA `0x28ACE1` matches the static callsite return RVA, but this does not prove identical binaries. Re-run the scanner against the exact updated runtime executable before assuming its full caller layout is unchanged.

Next: use this proven vector-index contract to validate the full getThingTypes inventory and focus remaining work on KDAT object/group ownership, attributes, frame groups and exact SPR decoding. A new four-category native ID inventory is not a substitute for the KDAT-to-ThingType crosswalk.

---

## Follow-up audit — parser intervals versus KIDX-derived KDAT offset envelopes (2026-12-23)

Report: `Saidas/pxg_parser_capture_attempt2_record_envelope_audit_20261223.md`.
Reproducible script: `pxg_audit_parser_kdat_offset_envelopes.py` (included in Python syntax CI with a synthetic self-test).

The complete 2,967-row KDAT offset-envelope table shows 4,564 parser intervals wholly inside one envelope, 123 crossing envelope boundaries, and 0 outside all envelopes. These envelopes are derived from unique KIDX offsets; they are **not independently proven native ThingType record boundaries**. Cross-tab: 2,336 strict KIDX-segment containments are inside one envelope; of 193 partial segment overlaps, 90 are inside one envelope and 103 cross envelopes; of 2,158 outside-known-segment intervals, 2,138 are inside one envelope and 20 cross envelopes.

The 2,138 outside-segment calls split into 909 intervals before the first KIDX-derived segment in 63 envelopes that contain segments, plus 1,229 intervals in 28 envelopes with no segment. None of the 909 are after the final segment or between segments. This supports (but does not prove) that KIDX pointers index sprite-reference subregions rather than complete ThingType serialization. The first nine parser calls (Item IDs 100–108) lie in envelope index 2, range `[235,1131)`. The 123 boundary-crossing intervals consume 17..819 bytes (median 73). Preserve the 2,336 strict mappings; envelope membership alone does not prove KIDX object ownership. Next: inspect parser field reads and representative prefixes, then explain boundary crossings. No new capture is required for this offline step.
---

## P0 breakthrough — attempt-2 parser capture aligned to decrypted KDAT (2026-12-23)

The prior analysis command used the encrypted container path `assets/things/things.kdat`; the correct stream is `Saidas/pxg_kdat_decrypted/things.kdat` (SHA-256 `61528ebaf68184eb72f66afe5aa4ab0891d3d20d45bef0b284a24f27d7c9c15f`, 5,702,099 bytes). The runtime InputMessage buffer length is 5,702,091 bytes, exactly the decrypted payload length after its 8-byte header.

Commit `5f0503e0fbf261d7a3d550d911aa55a101ed3724` contains 4,687 matched parser enter/leave calls. Every full 256-byte candidate window matches the decrypted KDAT at absolute offset `cursor + 8`. 4,502 windows are globally unique; 185 are repeated elsewhere but still match at the cursor-derived location. All 4,687 parser cursor transitions are contiguous. Thus the shared InputMessage buffer base offset is +8, established from unique matches and checked against every captured window.

Using each parser-consumed range `[cursor_before+8, cursor_after+8)` against the 2,966-row physical segment manifest:
- 2,336 intervals are fully contained in exactly one physical segment.
- 193 intervals partially overlap a known segment.
- 2,158 intervals do not overlap a currently indexed segment.
- Fully contained intervals span 91 KDAT object indices.
- All 2,336 fully contained intervals have matching post-parse category/ID fields after reading `ThingType+0x1C` as U8; all 2,336 are verified.

Examples: KDAT object 3 → native Item IDs 110–131; object 4 → 138–151; object 25 → 620–706; object 79 → 4077–4193. These are direct stream-offset/segment joins, not the previous ClientId numeric-range hypothesis. Coverage remains partial (Item IDs 100–4,786 only); do not extrapolate to all native IDs/categories or build the final DAT manifest from this subset.

Important analyzer correction: `pxg_analyze_thingtype_parser_capture.py` now defaults to the decrypted KDAT, infers the shared buffer base from globally unique windows, validates each full window at the inferred cursor-derived offset, and maps the entire parser-consumed interval into physical segments. Commits: `a260fdcba32c6f54277267bf882eff38e7e7e8db`, `1868e75dcd5c682c983a9dbc0d938073d69e1256`, `10ef1360c2012667776352bd04003239811191ae`, `f910a34a751a367a24df6cde77fee4617bc331bf`, `810cb79202227264f4521ffa5b934470842a9a4d`, `e887a62c2160bfc4669e7414f6a8887141986417`. Range-mapping and repeated-window self-tests passed in workflows [#51472097194](https://github.com/SmiteBoost/pokesprdat/actions/runs/51472097194) and [#51472332576](https://github.com/SmiteBoost/pokesprdat/actions/runs/51472332576). Analyzer U8-width correction self-test passed in [workflow #51472836314](https://github.com/SmiteBoost/pokesprdat/actions/runs/51472836314). Updated Frida probe compile passed in [workflow #51472830328](https://github.com/SmiteBoost/pokesprdat/actions/runs/51472830328).

Full evidence and reproduction: `Saidas/pxg_parser_capture_attempt2_decrypted_kdat_alignment_20261223.md`. Machine-readable evidence: `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv` (4,687 rows, 2,336 verified) and `Saidas/pxg_parser_capture_attempt2_kdat_object_item_ranges_20261223.csv` (91 object summaries). Re-run the already committed capture (no new Frida capture needed):
`py pxg_analyze_thingtype_parser_capture.py --input Saidas/pxg_thingtype_parser_kdat_join_attempt2.jsonl --kdat Saidas/pxg_kdat_decrypted/things.kdat --segments Saidas/pxg_kdat_object_segments.csv --output-dir Saidas/pxg_thingtype_parser_kdat_join_attempt2_analysis_decrypted`.

---

## Updated executable parser capture reviewed; nonzero-mode probe path added (2026-12-23)

Commit `8c603e54922bd7e74f4ffab4bc73b4e3ede22d8d` adds a runtime capture from the updated PXG client. Logs identify x86_64 build timestamp Fri Dec 18 07:30:03 2026; Frida reports module image size 21,606,400 bytes. Parser hook RVA `0x28ECD0` still fires; caller return address is RVA `0x28ACE1` relative to this runtime module base. The old static PE artifact was a different image size (20,762,624 bytes), so only the observed parser hook address is confirmed for this build; revalidate other RVAs and caller disassembly.

Capture results: 5,963 enter + 5,963 leave events, 5,963 unique Item ThingTypes (IDs 100–6062). Correction: all 5,963 category bytes and IDs match when the category at `ThingType+0x1C` is read as U8. The former 7 mismatches were false positives from reading a byte field as U32. The cursor advances from 300 to 256,025 while buffer length is 5,702,091; only ~4.5% of the buffer is covered. `mode_flag=1`, `data_ptr` is non-null and `alternate_reader_ptr=0`. Because the previous probe only captured bytes in mode 0, the analyzer correctly reported no fast-buffer window and no KDAT match. This does not prove the data pointer is authoritative in nonzero mode.

Follow-up commits `91140607d21ed2f5497fac6c3e27aa9e8f8f8656` and `effea00e8073dbecf675861f7613834961046876` add a separately labelled diagnostic window from `data_ptr + cursor` for nonzero mode and an analyzer/self-test path that attempts unique KDAT matching without treating the pointer itself as proof. Run a fresh capture using a new filename, then require unique byte match + exactly one physical segment + consistent cursor progression before claiming any source mapping.

Full report: `Saidas/pxg_updated_exe_parser_capture_findings_20261223.md`.

## CI verification and tooling corrections for parser mapping (2026-12-23)

- Python workflow run #30 succeeded: parser Frida probe compiles.
- Python workflow run #31 succeeded: ABI-aware parser analyzer compiles and its native-argument/entry-leave self-test passes.
- Runs #32 and #33 failed only in the synthetic analyzer fixture: the fixture set cursor-before to 0 and cursor-after to 128 while asserting a 64-byte delta. The analyzer code reached the self-test; the fixture was corrected to cursor-after 64 in commit `5fb8a47a628ddc6840794b75eac4eb49e9e000ee`. Follow-up run #36 is pending.
- Native PE workflow run #12 exposed a missing closing parenthesis in the new parser-caller report list. The report list was corrected in commit `9a08fc4235075eadf86608bd00b50953f76d51dd`; follow-up native PE run #15 and Python syntax run #37 are pending.

These were tooling/test-fixture issues, not failures of the native ABI evidence or a runtime KDAT capture. Do not treat the new direct-caller scan as validated until the follow-up native workflow passes.

---

## Parser byte-window matches now resolve to physical KDAT object segments

The analyzer now takes both `assets/things/things.kdat` and the existing 2,966-row `Saidas/pxg_kdat_object_segments.csv`. For every byte-window match it computes the physical segment range as `kdat_record_offset + local_start/local_end` and reports candidate KDAT object index, offset-envelope index, absolute segment bounds and candidate InputMessage buffer-base offset.

The synthetic analyzer self-test now verifies the complete path: a unique 64-byte KDAT window at absolute offset 6 resolves to exactly one synthetic physical segment/object. The real trace still must provide a unique match inside exactly one validated segment; this code does not claim that such a live capture exists yet.

Use:
`py pxg_analyze_thingtype_parser_capture.py --input Saidas/pxg_thingtype_parser_kdat_join_attempt1.jsonl --kdat assets/things/things.kdat --segments Saidas/pxg_kdat_object_segments.csv --output-dir Saidas/pxg_thingtype_parser_kdat_join_attempt1_analysis`.

CI run #33 will validate the new segment-lookup self-test.

---

## Parser capture now performs exact KDAT byte-window lookup (2026-12-23)

The parser analyzer now searches each fast-path `bytes_at_cursor_hex` window directly in `assets/things/things.kdat`. It tries the longest captured window first (up to 0x100 bytes), then 128/64/32-byte prefixes if needed. The CSV records match status/count, source offset candidates and candidate InputMessage buffer-base offsets (`KDAT offset - InputMessage cursor`). The summary records the KDAT input size and SHA-256.

This is a deterministic offline join step; it does not invent a match when the reader is in alternate mode or the captured window is too short. A production mapping still requires a unique match within a validated physical KDAT segment and consistent cursor progression.

Updated analyzer: `pxg_analyze_thingtype_parser_capture.py`; run with:
`py pxg_analyze_thingtype_parser_capture.py --input Saidas/pxg_thingtype_parser_kdat_join_attempt1.jsonl --kdat assets/things/things.kdat --output-dir Saidas/pxg_thingtype_parser_kdat_join_attempt1_analysis`.

CI run #32 (head `35d7472d8f20520b97e37df7b3ba3c1ea0c75468`) is queued to validate syntax and the synthetic exact-offset self-test.

---

## Native ThingType parser ABI and InputMessage cursor mapped (2026-12-23)

Static analysis of native PE artifact `17706673265` / workflow run [51438099738](https://github.com/SmiteBoost/pokesprdat/actions/runs/51438099738) established the parser contract at RVA `0x28ECD0`:

- RCX is the destination ThingType pointer.
- EDX is the category-local ThingType ID, stored at `ThingType+0x20`.
- R8B is ThingCategory, stored at `ThingType+0x1C`.
- R9 points to the InputMessage shared-object wrapper; the parser dereferences its first QWORD before calling the U16 reader.
- The InputMessage fast path uses cursor `+0x48`, buffer length `+0x50`, data pointer `+0x58`, and mode flag `+0x4D`. If the mode flag is nonzero, reads delegate through the object at `+0x40`.

This is stronger than the previous 75-object sample check: the parser writes the category and ID fields on each invocation. The source KDAT object is still not joined until a runtime capture's current-cursor byte window is uniquely matched against the decrypted KDAT bytes.

New report: `Saidas/pxg_thingtype_parser_input_cursor_20261223.md`.

The Frida probe now records named parser arguments, InputMessage state and bytes at the current cursor, then records cursor-after and ThingType fields after return. The analyzer was corrected to use the parser ABI arguments; legacy RCX entry snapshots are explicitly marked unverified because the prologue has not yet written `+0x1C/+0x20` when the entry hook fires.

Probe: `pxg_capture_thingtype_runtime.py`; analyzer: `pxg_analyze_thingtype_parser_capture.py`. The probe/analyzer ABI and cursor self-tests passed Python workflow [#29 / 51449797242](https://github.com/SmiteBoost/pokesprdat/actions/runs/51449797242). A follow-up in commit `35d7472d8f20520b97e37df7b3ba3c1ea0c75468` now searches captured cursor windows against the decrypted KDAT bytes, reporting unique/ambiguous offsets and the inferred buffer-base offset; its expanded self-test/workflow [#32 / 51450323854](https://github.com/SmiteBoost/pokesprdat/actions/runs/51450323854) is pending.

## Expanded native direct-reader KDAT candidate scan (2026-12-23)

The fixed-width candidate audit now covers 20 native direct-reader cases instead of only cases 100, 128 and 174. It searched the existing 20,006 physical inter-group gaps from artifact `17711371952` (source manifest SHA-256 `c1500d8fc88e4e32d7f70489d450a0a60adf1cf3c2f1d0eb2e5afe5a4d40dc67`).

The expanded code and its synthetic tests passed the full Python workflow run [#26 / 51449763779](https://github.com/SmiteBoost/pokesprdat/actions/runs/51449763779). The run rebuilt the physical gap manifest and regenerated the 20-case output; artifact `pxg-kdat-native-case-attribute-audit` ID `17711557161`.

New exact-tail candidate counts:
- Case 29 / `0x001D`, U16 estimate: 1,245 exact tails across 173 object indices.
- Case 26 / `0x001A`, U16 estimate: 764 across 96 objects.
- Case 25 / `0x0019`, U16x2 aggregate estimate: 402 across 90 objects.
- Case 104 / `0x0068`, U16x2 aggregate estimate: 368 across 120 objects.
- Case 22 / `0x0016`, U16x2 aggregate estimate: 76 across 29 objects.
- Existing case 100: 246; case 164: 1,369. The latter is independently matched to the native U8/bool-U8/U16 payload layout.

Case 0 / `0x0000` has 2,887 exact tails but is a high-noise control because the tag occurs 181,566 times and most payloads are zero. Cases 9, 10, 33 and 162 have only 2–15 exact tails. Cases 128, 132, 133, 156, 168, 173, 174 and 177 have no exact-tail matches under the tested widths.

These are tag/width candidates only, not semantic mappings. Multi-reader widths are aggregate estimates; sequential parsing and native destination-field tracing are required. Do not add them to the production DAT manifest or writer yet.

Report: `Saidas/pxg_kdat_direct_reader_expanded_case_scan_20261223.md`. Audit: `pxg_audit_kdat_direct_reader_case_candidates.py`.

---
---

## CI: full client-ID map remains range-consistent with native Item vector (2026-12-23)

Python workflow run #19 succeeded: https://github.com/SmiteBoost/pokesprdat/actions/runs/51447230859

The extended crosswalk builder now checks all 51,242 new/server IDs from the complete one-to-one clientid map against the ordinary native Item vector range 100–70,400, not only the 2,834 KDAT candidate rows. All 51,242 fall inside the range; zero are outside. The KDAT candidate subset remains 2,834/2,834 in range.

This is a CI-reproduced numeric range-consistency check only. It does not prove KDAT-object-to-native-ThingType identity or Item category assignment. The output retains `category_assignment_proven=0` and `object_to_thingtype_identity_proven=0`.

Artifact `pxg-native-thingtype-id-crosswalk`: ID `17710838255`.

---

## Final SPR/DAT blocker roadmap published (2026-12-23)

Created `Saidas/FINAL_DAT_SPR_BLOCKERS_AND_EXECUTION_PLAN_20261223.md` as a shared handoff for parallel chats. It separates completed decryption/serialization infrastructure from the remaining semantic blockers and defines a dependency-ordered path to a small golden pair and then a complete output.

The key unresolved dependencies are:
1. Prove KDAT object/group → native ThingType pointer/category/ID; 75 runtime memory samples validate ID field offsets but do not identify the source KDAT record for each native object.
2. Resolve KIDX interior-DEFLATE state to exact subimage/crop and native pixel rectangle.
3. Reproduce the native A/B X/Y placement and blend-mode-4 composition exactly.
4. Decode group ownership/count/type, wrapper prefixes, opaque extensions and remaining native attribute cases.
5. Convert PXG Animation holder data into the Redemption Animator contract.
6. Build and test a matching SPR/DAT pair in Redemption 10.98 with RGBA feature 56 enabled.

Current partial SPR is structurally valid only (68,906 U32 slots, 64,013 nonblank valid RLE records, 4,893 zero offsets); bottom-right parent tiling remains provisional. The DAT writer exists and passes its self-test but has no production manifest.

Most work can continue statically. A fresh Frida capture from the user's PXG machine is likely required to connect native parser/decompressor activity to concrete KDAT records; the existing probes must be narrowed before requesting it.

Roadmap: `Saidas/FINAL_DAT_SPR_BLOCKERS_AND_EXECUTION_PLAN_20261223.md`.

---

## Native parser Itanium RTTI resolved all 21 vtables; holder type map verified (2026-12-23)

Native workflow run #17 completed successfully on commit `c4245a014c8380b7ef2ddc628ab8e5519133bb47`: run ID `51385898853`, artifact ID `17685396241`, SHA-256 `3060c63cd75d78cfefe7a268951bbfb9222a606726b70335fe58bf082cd04b6d`.

- All **21/21** parser-referenced vtables resolve to Itanium ABI `type_info` names; the earlier MSVC CompleteObjectLocator hypothesis was incorrect for this binary.
- All **84/84** distinct virtual method targets were disassembled.
- Case144 / KDAT candidate `0x0090` resolves to `holder<MarketData>` at vtable `0x121D740`.
- Case164 / `0x00A4` resolves to `holder<Animation>` at vtable `0x121D980`. Correction: `0x121D920` is `holder<TPoint<int>>` for cases 125/163/166/167.
- Cases103/134 resolve to `holder<bool>` at `0x121DB00`; their handler writes `true` and consumes no payload.
- Case100 reads U8, multiplies by exact `0.01`, and stores float at ThingType `+0x8C`. The pinned Redemption enum `ThingAttrOpacity=100` makes opacity percentage the strongly supported native meaning.

Virtual slot 1 (`[vtable+8]`) called by the parser when replacing an existing extension holder is its cleanup/deleting path, not the semantic reader for the attribute. For MarketData it destroys the inner string and frees a 0x40-byte holder; bool and Animation holders free 0x10-byte nodes.

Report: `Saidas/pxg_native_parser_itanium_rtti_audit_20261223.md`. Script: `pxg_audit_native_parser_vtable_rtti.py`. The follow-up script version also invokes `c++filt` where available to display STL-heavy RTTI names while preserving raw names.

Critical Redemption caveat: stock pinned Redemption 10.98 does not read an opacity payload in `ThingType::unserialize`; opacity comes from OTML. Do not serialize ID101 + U8 into an unpatched reader. Patch the client reader or keep PXG opacity outside the standard DAT.

---
## Zero-payload ThingType cases 103/134 fully cross-checked (2026-12-23)

Python CI run #121 (run ID `51381558065`) completed successfully. Artifact `pxg-kdat-native-case-attribute-audit`: ID `17681768791`, SHA-256 `d4d81f4cb0bef63eef8a88ad201e983f6f48d1d147505fb8dade1563207cfe5e`.

| Native case | KDAT tag | Occurrences | At gap tail | Preceded by Pickupable | Pickupable + tag at gap tail | Distinct object/group pairs |
|---:|---:|---:|---:|---:|---:|---:|
| 103 | `0x0067` | 1,320 | 1,130 | 1,235 | 1,125 | 1,261 |
| 134 | `0x0086` | 7,701 | 3,537 | 2,681 | 1,294 | 5,635 |

The native handler at `0x28EE50` does not consume stream bytes for either case. The physical-gap counts strongly support the KDAT numeric-tag crosswalk. Their flag names and downstream consumers remain unknown; do not map them to invented standard Redemption attributes.

Per-occurrence CSV and report: `Saidas/pxg_kdat_native_zero_payload_cases_20261223.csv` and `Saidas/pxg_kdat_native_zero_payload_case_audit_20261223.md`.

---
## Native case 144 full physical-gap audit passed (2026-12-23)

Python CI run #120 (run ID `51380409559`) completed successfully after fixing the gap-summary tuple order. The case-144 artifact is ID `17682522473`, SHA-256 `065ad78c758ab8eb57f3059dbfb07756e05c54baf30d4625d6a4a2f9f90a913c`.

- 3,533 raw `0x0090` candidates in physical group gaps.
- 3,440 records satisfy `declared_size == text_length + 20`.
- 3,438 fully decoded records with non-empty printable text and an available 18-byte tail.
- 2,938 distinct object/group pairs; 2,333 records end exactly at the gap boundary; 1,105 have additional trailing bytes.
- First U64 is zero in all 3,438 rows; second U64 is non-zero in 90.
- First boolean byte is 1 in 278 rows and 0 in 3,160; second boolean byte is 0 in all 3,438 rows.

The 3,438 physical-gap rows are a narrower population than the older 7,465-row tagged-string scan over the wider KDAT stream. The new gap scan found no first-U64-low-byte variation in its valid records, so the old zero-byte filter does not remove valid records from this physical-gap population. Do not extrapolate this result to every 0x0090 occurrence in KDAT. Preserve the 1,105 post-record suffixes.

---

## Native zero-payload KDAT case cross-check added (2026-12-23)

Cases 103 (`0x0067`) and 134 (`0x0086`) both target native parser RVA `0x28EE50`. Its handler allocates a 16-byte internal node, sets byte `+8` to 1, installs a vtable pointer and optionally invokes a virtual method on the prior node. It has no stream-reader call or input-cursor advance; therefore these two cases consume zero serialized payload bytes. Their semantic names remain unknown.

The full zero-payload audit in CI run #121 found 1,320 occurrences of `0x0067` and 7,701 of `0x0086`, with exact gap-tail and Pickupable adjacency counts recorded in the top status section and crosswalk report. Both handlers consume no serialized payload bytes; semantic names remain unresolved.

---
## Case-144 audit CI correction (2026-12-23)

The first full CI integration run `51379873380` passed Python compilation, the case-164 and case-144 payload self-tests, the partial SPR builder self-test, the Redemption 10.98 DAT writer self-test, and all existing LuaJIT/client-ID/enum audits. It then exposed an unrelated latent bug in `pxg_audit_kdat_true_intergroup_gaps.py`: `Counter.most_common()` returns `((length, gap_hex), count)`, while the report loop unpacked it as `(count, (length, gap_hex))`.

Fixed the tuple order in commit `55327778fae61404d9060b3bd35a8df7607d0bd8`. A fresh CI run `51380409559` was started for the corrected full gap scan and case-144 audit; its result is pending at this checkpoint.

---

## Native case/tag crosswalk checkpoint (2026-12-23)

The new crosswalk report `Saidas/pxg_native_case_to_kdat_tag_crosswalk_20261223.md` records:
- `0x0090` ↔ native case 144: strong structural match for U16 size + U16-length-prefixed string + U64 + U64 + two bool bytes. The 7,465/7,465 existing post-tag size equations match the native remaining payload length.
- `0x00A4` ↔ native case 164: exact U8/bool-U8/U16 payload width match.
- `0x0067` ↔ case 103 and `0x0086` ↔ case 134 are only candidate associations. Both native cases share virtual dispatch at RVA `0x28EE50`; the actual vtable payload methods remain unresolved.

No case-144 or case-164 fields have been added to the production DAT writer. CI is being extended to measure the complete native case-144 record shape in exact physical KDAT group gaps.

---

## Native KDAT 0x0090 matched to ThingType case 144 (2026-12-23)

The PE64 parser's case 144 handler at RVA `0x28FB9C` has a distinct reader sequence:
- U16 size field.
- U16-length-prefixed string.
- U64.
- U64.
- U8 normalized to boolean.
- U8 normalized to boolean.

The KDAT `0x0090` records already audited have `post_tag_u16 == text_length + 20` in 7,465/7,465 accepted strings. This equation matches the native handler's remaining payload size: two bytes for the string length, text bytes, and an 18-byte U64/U64/bool/bool tail. This is a strong structural match; the two U64 meanings and flag semantics remain unknown.

Added `pxg_audit_kdat_native_case144.py`:
- Decodes the native payload without treating the first byte after the text as a NUL terminator.
- Reports U64 values, raw/normalized flags, labels, object/group coverage and exact-gap-tail counts.
- Includes a synthetic payload self-test.
- The full physical-gap audit found that all 3,438 valid case-144 records already have a zero low byte in the first U64. Thus no NUL-filter selection bias was observed within this physical-gap population; this does not establish the distribution for every 0x0090 occurrence in the wider KDAT stream.

CI integration:
- Commit `2e2ba2e822c6634ec90939acedfa2ab5af59795f` — add the native case-144 audit.
- Commit `81f463b12819c1350346e3d4a2739e1226dd2afa` — compile, self-test, rebuild exact physical group gaps, run the audit and upload its report/CSV.
- Workflow run for the integration was queued/in progress at checkpoint time; do not treat its full data audit as verified until it completes successfully.

The native case-144 match does not identify the semantic name of the attribute or provide a Redemption conversion. Preserve both U64 values and both boolean flags until their consumers are traced.

---

## Native ThingType U16 case paths fingerprinted from fresh PE scan (2026-12-23)

The native PE loader workflow completed successfully after the scanner added the 185-entry ThingType switch extraction: workflow run #8, run ID `51370044771`, scanner commit `92c803fc5bce2b086d6c2c3974054d6068a2a68e`, artifact ID `17679605159`.

- The parser at RVA `0x28ECD0` exposes 185 cases (0..184); all 185 targets are inside the function and on decoded instruction boundaries. There are 39 distinct handler targets.
- A static control-flow fingerprint splits the cases into 120 sharing a size/skip route at `0x28EDD0`, 19 using a virtual-dispatch route at `0x28EE50`, 34 direct stream-reader paths, and 12 paths combining direct readers with indirect calls.
- Case 164 / `0x00A4` independently matches KDAT payload `U8 | bool-U8 | U16`; this is documented by the latest A4 audit. The other case fingerprints are structural only, not semantic attribute labels.

Reproducible analysis: `pxg_analyze_native_switch_case_fingerprints.py`.
Report: `Saidas/pxg_native_thingtype_case_reader_fingerprints_20261223.md`.

Next: match the 46 direct-reader cases to KDAT gap records, starting with short fixed-width handlers, then resolve the 19 virtual targets and the shared 120-case size/skip route. Do not serialize the fingerprints as DAT attributes without confirming semantic conversion.

---

## Case-164 A4 decoder implementation checkpoint (2026-12-23)

The native cross-check is now reflected in the reproducible audit code:
- `pxg_audit_kdat_a4_animation_tail.py` decodes the four-byte payload as U8, boolean U8, and little-endian U16. The prior composite first-U16 value remains only as a compatibility field in the occurrence export.
- The script exposes `--self-test` with two byte-layout fixtures.
- `.github/workflows/pxg-python-syntax.yml` compiles the audit script and runs its self-test.

Implementation commits:
- `6b22d9844409cc40a9a229540d6f676d17e6425b` — add native case-164 decoder and self-test.
- `3bd25586020f404bde40e2a2104c70475fae5b43` — document the native payload layout in the A4 audit.
- `b0dbb09fada4384d02a4f160af73aacef94cf69c` — add the decoder self-test to CI.

The three Python CI runs for these commits were started; their final outcomes must be checked before treating the automated verification as complete.

---

## Native KDAT 0x00A4 payload matched to ThingAttr case 164 (2026-12-23)

A fresh read of the successful native PE scan artifact for commit `92c803fc5bce2b086d6c2c3974054d6068a2a68e` establishes a direct wire-layout match for KDAT records beginning `A4 00`.

- The PE64 ThingType parser is at RVA `0x28ECD0`; its U16 dispatch table has 185 cases (0..184), 39 distinct handler targets, and all targets are inside the parser on decoded instruction boundaries.
- Case 164 (`0x00A4`) targets RVA `0x28F997`.
- That handler reads U8 via `0x46FFB0`, another U8 via `0x46FFB0`, then U16 via `0x470070`.
- The second U8 is normalized with `test al, al; setne` before storage. Native payload layout is therefore `u8 | bool-u8 | u16_le`, exactly four bytes after the two-byte attribute ID.
- This corrects the old A4 audit's interpretation of the first four payload bytes as two U16 values: its first U16 was only a composite of two native byte fields.
- The corrected physical-gap audit still reports 1,369 six-byte A4 records at exact gap tails; 1,345 (98.25%) precede groups with more than one animation phase. This supports an animation-related role, but does not establish the attribute's semantic name or the meanings/units of its fields.

Reproducible updates:
- `pxg_audit_kdat_a4_animation_tail.py` now decodes case 164 as U8/bool-U8/U16, retains the legacy composite only as a comparison column, and includes `--self-test`.
- `Saidas/pxg_kdat_a4_animation_tail_audit_20261223.md` records the native cross-check and evidence provenance.
- Native scan workflow: https://github.com/SmiteBoost/pxgfiles/actions/runs/51370044771
- Artifact ID: `17679605159`; SHA-256: `843ee2e8bd8117f1b9e58795f80b8a7fcefd060927a4f1458b36e106df4d3bf7`.

Important limit: this is a verified native attribute payload layout, not a decoded standard Redemption Animator structure. Do not serialize the fields directly into Redemption DAT until the semantic conversion is established.

---

## Fix LuaJIT prototype-tree report compile error (2026-12-23)

CI run #112 failed during `py_compile` because the reporting loop in `pxg_reconstruct_luajit_proto_tree.py` omitted the colon after `for loader in result["target_closures"]`. Added the missing colon. No bytecode parsing, closure reconstruction, or upvalue semantics changed.

Verification: the next PXG Python syntax workflow recompiles all scripts before running the existing proto-tree self-test and dual-architecture audit.

---

## Robustness for optional LuaJIT upvalue descriptors (2026-12-23)

The Python syntax run #107 failed only in the all-prototype report generation: one prototype did not contain the optional `decoded_upvalue_descriptors` field, and the Markdown writer accessed it with a mandatory dictionary index. The summary table already used a safe default after the prior collaborative fix; this commit applies the same `item.get(..., [])` behavior to each detailed prototype section.

This keeps prototypes without serialized upvalue descriptors valid while preserving decoded descriptors for those that have them. It does not alter the bytecode parser or the generated prototype tree.

---

## Native stream readers and ThingType attribute jump-table extraction (2026-12-23)

Analysis of the PE64 called helper bodies confirms native reader primitives:
- 0x46FFB0: U8 read; cursor advances by 1.
- 0x470070: U16 read; cursor advances by 2.
- 0x470130: U32 read; cursor advances by 4.
- 0x470240: U64 read; cursor advances by 8.
- 0x470320: reads a U16 byte count, allocates and reads exactly that many bytes, then terminates the string.
- 0x46FF70: advances/skips a supplied byte count.

The candidate ThingType parser at RVA 0x28ECD0 checks the U16 value against 0xFFFF (end marker) and 0x00B8 (maximum case) and dispatches through a relative 32-bit jump table. The native scanner now decodes that table into switch_tables.json and switch_cases.csv and records a basic-block preview for each case. The scanner has a self-test for positive and negative signed table displacements.

These findings provide the reader primitives and numeric case-to-code targets. The cases still need semantic labels/payload validation. This is not yet a complete DAT grammar or KDAT-to-ThingType mapping.

Report: Saidas/pxg_native_pe_loader_xrefs_audit_20261223.md.

---

## Init loader closure prefix resolved in both LuaJIT builds (2026-12-23)

The full LuaJIT prototype graph is now reconstructed using the upstream writer/reader serialization rules. The corrected root is **prototype 19** in both assets/init.klua and assets/init.klua32. Prototype 0 is a child routine that installs locales; it is not the root. This supersedes the earlier provisional note that described prototype 0 as the root context.

The recovered FNEW relationships and upvalue descriptors are identical in both builds:

| Child proto | Method | Root FNEW PC | Parent KGC child slot | Captured upvalue |
|---:|---|---:|---:|---|
| 1 | loadSpr | 41 | 29 | 0x8000 = local R0 |
| 2 | loadDat | 43 | 28 | 0x8000 = local R0 |
| 3 | loadDatExtra | 45 | 27 | 0x8000 = local R0 |

The last writer of root R0 before each FNEW is root PC 8, KSTR A=0, D=4, which resolves to the literal /assets/things/. Therefore the confirmed default loader arguments are:

- g_sprites.loadSpr("/assets/things/things")
- g_things.loadDat("/assets/things/things")
- g_things.loadDatExtra("/assets/things/extra") only when gameutil.isDevServer() is true.

Evidence:
- LuaJIT writer: src/lj_bcwrite.c recursively writes child prototypes before parent and walks child KGC refs in reverse.
- LuaJIT reader: src/lj_bcread.c processes KGC forward and pops each KGC_CHILD from the parsed-prototype stack.
- Upvalue binding: src/lj_obj.h defines PROTO_UV_LOCAL=0x8000 and PROTO_UV_IMMUTABLE=0x4000; src/lj_func.c binds local captures to base + (descriptor & 0xff).
- Reproducible script: pxg_reconstruct_luajit_proto_tree.py. It reads raw U16 upvalue descriptors preserved by pxg_extract_clientid_mappings.py.
- CI run #103 for commit daab1242e2e8536e431fccd479446868f28acc9f ran the proto-tree self-test, built both module trees and uploaded pxg-init-luajit-proto-tree.
- Report: Saidas/pxg_init_proto_tree_and_loader_capture_20261223.md (commit 67d98d43855232bf4c9fc5bcfb791e25cc7f1405).

This resolves the default Lua-side path prefix. It does not reveal the native extension or container selection: loadDat receives a base resource name without a file extension. The native PE loader/parser analysis must determine whether it resolves to KDAT/KIDX, a conventional DAT, or a compound resource. Custom path precedence and normalization also remain open. Do not rename KDAT to things.dat based on this finding alone.

---

## Candidate native ThingType reader and helper call graph (2026-12-23)

The PE64 executable contains a 13,533-byte runtime function at RVA 0x28ECD0..0x2921AD with messages for invalid ThingType sound names and zero animation delays. At RVA 0x28EDA3, it calls helper 0x470070, compares AX to sentinel 0xFFFF, then bounds AX by 0x00B8 before a jump-table dispatch. That helper is called 48 times in the captured function. This is strong evidence of a 16-bit sentinel-terminated ThingType field/attribute dispatch routine, but its exact method name and complete case semantics are not yet proven.

The original scanner capped xref functions at 6,144 bytes despite the .pdata entry being 13,533 bytes, hiding a later log-string reference and part of the routine. The scanner now uses a 64 KiB cap, reports decoded coverage/truncation, emits direct call-target xrefs resolved through .pdata, and disassembles up to 80 small helper functions (max 4 KiB) into called_functions.json. The native CI artifact now includes call_target_xrefs.csv and called_functions.json.

The first helper candidates are RVA 0x470070 (48 calls), 0x46FFB0 (20), 0x470320 (6), 0x470130 (4), and 0x470240 (2). The next step is to identify their reader semantics and follow the dispatch cases. This still does not constitute a complete DAT grammar or KDAT-to-ThingType mapping.

Report: Saidas/pxg_native_pe_loader_xrefs_audit_20261223.md.

---

## Init custom paths and separate DAT/SPR login signatures resolved (2026-12-23)

A dual-architecture disassembly of `assets/init.klua` and `init.klua32` prototype 19, plus `protocollogin.klua` prototype 4, exposes the path-selection API and login signature fields.

### Custom resource paths (init prototype 19)

- `CUSTOM_ASSETS_PATH` and `CUSTOM_THINGS_PATH` are initialized to `nil`.
- Built-in roots include `/assets/things/` and `/mydata/`.
- The initializer registers eight separate globals: `setupCustomThingsPath`, `getCustomThingsPath`, `addCustomThingsPath`, `removeCustomThingsPath`, and the corresponding four Assets functions.
- The Things CLI table contains `-things`, `-custom-things-path`, `-ctp`.
- The Assets CLI table contains `-assets`, `-custom-assets-path`, `-cap`.

This proves the load path can be configured separately for ThingType data and general assets. It does not yet determine precedence/order, path normalization, duplicate handling, or whether native `loadDat` consumes every custom path in sequence.

### Login signatures (protocollogin prototype 4)

- `g_things:getDatSignature()` is appended with `OutputMessage:addU32(...)`.
- `g_sprites:getSprSignature()` is appended with a second independent `addU32(...)`.
- A separate `getClientVersion()` U32 field is behind a protocol-version branch around threshold 971; the DAT and SPR signatures are emitted after this branch and remain separate fields.

The Lua side therefore confirms two independent resource signatures. Their native computation algorithms remain unresolved.

Detailed report: `Saidas/pxg_init_custom_path_and_signature_crosswalk_20261223.md`. CI artifact: `pxg-init-loader-luajit-disassembly` and `pxg-g-things-api-disassembly`.

### Next investigation

The init prototype 19 contains 18 direct `FNEW` closure references and the chunk has 20 prototypes. A new `--all-prototypes` dump is being added to both 32/64-bit CI outputs so the child closures for setup/add/get/remove can be matched to their prototype bodies. The same work is expanding PE string xrefs to follow data pointer tables and function references for the native `g_things` binding.

These discoveries identify loader paths and API call sites only. They do not complete the KDAT ThingType parser, production DAT manifest, or final `things.dat`.

---

## Init root-chunk closure capture investigation (2026-12-23)

The init loader call wrappers (prototypes 1-3) consume upvalue 0 as the shared path prefix. Added prototype 0 from both `assets/init.klua` and `init.klua32` to the CI disassembly artifact. The root chunk is the parent context needed to inspect FNEW closure instantiation and the captured value supplied to loader closures.

The next interpretation will correlate FNEW operands with child prototype indices 1-3 and inspect the creator's local/upvalue setup. Until this is resolved, the base path and native file selection remain unknown.

---
## Native SPR/DAT loader call contract recovered from init.klua (2026-12-23)

A dual-architecture LuaJIT disassembly of `assets/init.klua` and `assets/init.klua32` recovered the actual Lua-side calls into the native sprite/ThingType managers.

Verified module facts:
- `init.klua`: 8,320 encrypted bytes, LuaJIT flags 8 (FR2), 20 prototypes, size/Adler envelope valid, Adler `71d5eae9`.
- `init.klua32`: 8,322 encrypted bytes, flags 0, 20 prototypes, size/Adler envelope valid, Adler `245ceaa7`.
- Prototypes 1, 2 and 3 in both builds contain the exact expected loader strings and pass CI anchor validation.
- Each targeted closure has exactly one upvalue.

### Confirmed call paths

1. Prototype 1: `g_sprites.loadSpr(upvalue0 .. "things")`.
2. Prototype 2: `g_things.loadDat(upvalue0 .. "things")`.
3. Prototype 3: calls `gameutil.isDevServer()`, then calls `g_things.loadDatExtra(upvalue0 .. "extra")` only when it returns true. This direction is confirmed against LuaJIT v2.1 `ISF` VM semantics and the paired `JMP D=0x8006` target at PC 11 (`RET0`).

LuaJIT's `BC_CALL` contract is explicit in upstream `vm_x64.dasc` and `vm_x86.dasc`: `RA=base`, `RB=nresults+1`, `RC=nargs+1`. The 64-bit FR2 frame starts arguments at `BASE + RA*8 + 16`; the 32-bit frame starts at `BASE + RA*8 + 8`. This matches the register placement in the two bytecode builds and proves the concatenated path is the single argument passed to each loader.

Upstream references:
- https://github.com/LuaJIT/LuaJIT/blob/v2.1/src/vm_x64.dasc#L4219-L4227
- https://github.com/LuaJIT/LuaJIT/blob/v2.1/src/vm_x86.dasc#L5007-L5016

### Reproducible artifacts

- `pxg_disassemble_luajit_module.py` now accepts generic module input, output prefix and repeated exact KGC-string assertions; it resolves relative input paths before parsing.
- The CI workflow runs prototypes 1-3 for both `.klua` and `.klua32` and uploads `pxg-init-loader-luajit-disassembly`.
- CI run #85 at commit `1e7495a089b9e5aacb82e9e284be556b8b8ccc96` passed all steps, including the six loader disassemblies and artifact upload.
- Report: `Saidas/pxg_init_loader_luajit_disassembly_20261223.md` (commit `7bf6ae8ae2fc9937007f1ad58d993f7c1e7d9707`).
- Disassembler improvements: `6bb4cd11fbdb`, `cb3d6789ef44`, `1e7495a089b9`; CI integration: `98b74070bcc1036b37ddca54a1b253c6ada75ca5`.

### Remaining native-loader work

The call wrapper only establishes that a shared captured upvalue is concatenated with `things` or `extra` before the native call. It does not yet identify the upvalue's value, the exact extension/path resolution, or whether the native `loadDat` reads `.kdat`, `.kidx`, a conventional `.dat`, or a compound resource. Do not rename the KDAT payload to `things.dat` based on this Lua wrapper alone. The next step is to disassemble the closure-factory prototype that captures upvalue 0 and then trace the native `g_things.loadDat` registration/implementation.

---
## Expanded Lua-side g_things API call-site audit (2026-12-23)

The literal-string index identifies more call sites beyond the basic init wrappers:
- `init.klua` proto7: `g_things`, `g_sprites`, and live-reload / item-collision UI code.
- `initlib.klua` proto8: `g_things`, `g_sprites`, `enableLiveReload`, `liveReload`.
- `init.klua` proto19: `addCustomThingsPath`, `setupCustomThingsPath`, `getCustomThingsPath`.
- `protocollogin.klua` proto4: `g_things:getDatSignature()` and `g_sprites:getSprSignature()`.
- All four modules have corresponding .klua32 variants with the same string anchors.

Added a six-invocation two-architecture disassembly step and artifact `pxg-g-things-api-disassembly` for the live-reload and signature callers. The init proto19 custom-path disassembly remains in the separate init-loader artifact.

These are Lua-side API call sites, not the native parser. `loadDat/loadDatExtra` implementation, ThingType record grammar, category ordering, KDAT group ownership, and final client-ID mapping remain open. See `Saidas/pxg_g_things_lua_surface_audit_20261223.md`.

---

## Init loader disassembly path normalization fix (2026-12-23)

The first CI attempts to disassemble `assets/init.klua` and `assets/init.klua32` failed because `inspect_module()` called `Path.relative_to(ROOT)` while receiving a relative path from the workflow. The input is now resolved at the start of `inspect_module()`, making both direct relative-path calls and absolute-path calls safe. This is a path-normalization fix only; it does not alter the bytecode parser or its operand decoding.

Commit: `da9c912f8e9cb3ed79488f00d6252335be0ab53b`. The next syntax workflow run (#89) is expected to execute the six init loader prototype inspections and publish their disassembly artifact. The important target routines remain `loadSpr`, `loadDat`, and `loadDatExtra`.

---
## LuaJIT disassembler KNUM operand correction (2026-12-23)

Review against upstream LuaJIT v2.1 BCDEF shows ADDVN and ADDNV both declare the numeric constant in C (`(dst, var, num)`). The previous script incorrectly assigned ADDNV/SUBNV/MULNV/DIVNV/MODNV to KNUM_B. All ten ADDVN/ADDNV arithmetic opcodes now resolve through KNUM_C. Added synthetic regression tests for GGET/D, TGETS/C, KNUM/D and ADDNV/C, plus the existing biased-jump check (D=0x800A means offset +10).

The `game_management/animations` bytecode confirms a Lua-facing `g_things.getThingTypes(ThingCategory.<category>)` enumeration pattern for Creature, Effect and Missile, followed by size/list operations and Effect/Missile setter names. This is animation UI/API evidence, not the native KDAT deserializer and not a ThingType allocation mapping.

The actual init loader disassembly for `loadSpr`, `loadDat` and `loadDatExtra` has now been added by the parallel work on main and is the next source to inspect for the real conversion path. No matching final PXG DAT is claimed.

---

## Targeted LuaJIT disassembly for ThingCategory and getThingTypes (2026-12-23)

The module literal-string index identified assets/modules/game_management/animations.klua and its .klua32 peer as the strongest next code-level lead:

- Prototype 25 contains ThingCategory, getThingTypes and g_things.
- Prototypes 27 and 28 contain setEffectId and setMissileId.
- The same literal anchors occur in the corresponding 32-bit and 64-bit prototype indices.

Added pxg_disassemble_animations_luajit.py. It parses both encrypted modules, resolves LuaJIT C-field KGC/KNUM operands using reverse constant indexing, and emits raw instruction words/register operands plus resolved literal constants for prototypes 25, 27 and 28. Opcode numbering is pinned to LuaJIT v2.1 src/lj_bc.h BCDEF order. CI runs anchor/count fixtures and uploads the disassembly artifact.

This is bytecode navigation, not reconstructed Lua source. It can reveal whether ThingCategory values are passed to a ThingType enumeration function and whether any IDs are read from g_things, but it does not by itself establish the KDAT wire grammar or final DAT category assignments.

---
## LuaJIT stripped-debug chunk handling (2026-12-23)

The first complete module scan classified two protocol-login resources as exceptions solely because their chunk names were empty. The shared LuaJIT v2 parser confirms header flag `0x02` means the debug chunk name is omitted. The indexer now accepts an empty name only when this flag is set, while preserving the path-suffix check for named chunks. Both 32/64-bit protocol-login variants are new self-test fixtures and must parse at least one prototype. The two `assets/init-repair.klua` variants remain unsupported/non-LuaJIT and are not treated as valid bytecode without further evidence.

The partial SPR build workflow run #12 (`51360865114`) completed successfully: corrected KDAT physical export, ClientID sound crosswalk, group ID collision falsification, partial SPR generation, independent full-file SPR validation and both tile crosswalk checks all passed. Its `pxg-redemption-1098-partial-spr` artifact is 183,524,792 bytes. This remains a partial SPR and does not supply the correct ThingType/category mapping required for a matching DAT.

---

## Snapshot físico dos candidatos AttributesIds em gaps KDAT (2026-12-23)

Foi calculado e versionado um snapshot dos padrões dos sete valores `AttributesIds` de `const.klua` depois de retirar o prefixo de atributos 10.98 reconhecido. O cálculo usou:
- os bytes de `Saidas/pxg_kdat_decrypted/things.kdat`;
- os limites físicos de `Saidas/pxg_kdat_object_segments.csv`;
- os KIDXs válidos de `Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv`.

O scan reafirma os invariantes do scanner corrigido (21.194 grupos aceitos, 55.258 refs e 1.188 segmentos com grupos) e exporta as contagens por ID, objetos e proximidade aos tags 0x67/0x86/0x90/0xA4, além de amostras hex por objeto/rótulo:
- `Saidas/pxg_kdat_extended_attribute_id_candidates_20261223.csv`
- `Saidas/pxg_kdat_extended_attribute_id_crosscheck_20261223.md`

**Nenhum dos sete valores foi promovido a wire tag confirmado.** IDs 1 e 2 também coincidem com atributos padrão (GroundBorder/OnBottom) dentro do prefixo 10.98; números pequenos podem aparecer como payload, comprimento ou offset. O snapshot preserva esse limite interpretativo. O script reproduzível `pxg_audit_kdat_extended_attribute_ids.py` também está no workflow de CI.

---
## item.klua Lua API surface for extended attributes (2026-12-23)

An audit report was added for the attribute-related constants observed in decrypted `assets/modules/gamelib/item.klua`:

- `setVisualId`
- `getVisual`
- `setOpacity`
- `getAttrOpacity`
- `hasAttr`
- `getAttrNumber`
- `hasAttachmentDevice`
- `onSetExtended`
- `ignoredAttributes`

This is evidence for the Lua API surface and a custom extension-property/callback path. It is not proof that the numeric `AttributesIds` values are raw KDAT wire tags. The module audit `pxg_audit_item_module_semantics.py` decrypts the module, validates the envelope, parses LuaJIT constants and searches literal `TDUP`/`GSET` global tables. Its compilation/execution has been added to CI; result is pending that workflow run.

Added report: `Saidas/pxg_item_module_attribute_api_audit_20261223.md`.

---
## Auditoria reproduzível de atributos estendidos no resíduo KDAT e item.klua (2026-12-23)

Dois audits adicionais foram adicionados ao workflow:

1. `pxg_audit_kdat_extended_attribute_ids.py`:
   - respeita os 2.966 segmentos físicos KDAT;
   - aceita apenas grupos FF FF com cardinalidade válida e todos os KIDX de sprite resolvidos;
   - separa o prefixo padrão de atributos 10.98 antes de contar padrões residuais;
   - pesquisa `Opacity=1`, `AttachmentDevice=2`, `Visual=44`, `Mask=45`, `DisplacementX=57`, `DisplacementY=58`, `HookSide=83`;
   - guarda associações com objetos, rótulos e proximidade dos tags 0x67/0x86/0x90/0xA4.
   - exige invariantes 21.194 grupos e 55.258 referências; qualquer mudança interrompe o audit.

2. `pxg_audit_item_module_semantics.py`:
   - decifra e valida o envelope genérico de `assets/modules/gamelib/item.klua`;
   - parseia constantes LuaJIT e procura nomes de APIs e tabelas globais literais criadas via TDUP/GSET;
   - registra nomes como `getVisual`, `setVisualId`, `getAttrOpacity`, `hasAttachmentDevice`, `onSetExtended` e tabelas relacionadas a atributos, se presentes no bytecode.

Ambos foram adicionados ao workflow para compilação e execução. **Os resultados das novas etapas ainda não foram aceitos como confirmados até que a execução do CI termine e os totais sejam verificados.** Mesmo que um valor de AttributesIds apareça em bytes residuais, isso é somente um candidato até se estabelecer estrutura de campo e consumidor semântico no cliente.

---
## KDAT group ID contiguous-allocation hypothesis rejected (2026-12-23)

The collaborative negative test in `pxg_audit_kdat_group_id_range_collisions.py` rejects the simple rule `new_server_id + group_index_in_segment`:

- 21,194 accepted physical `FF FF` group rows across 1,188 KDAT objects.
- 1,107 grouped objects have candidate ClientID translation entries.
- Their hypothetical contiguous ranges contain another **group-bearing mapped KDAT object** start in **774/1,107 (69.92%)** cases.
- The ranges contain 9,838 other group-bearing mapped object starts and have 9,838 pairwise overlaps.
- Example: object 1128 maps to new/server ID 918 and has 54 groups; the hypothetical 918..971 range contains 32 other group-bearing mapped object starts.
- The object index and physical KDAT record index are distinct fields: object 843 resides in record 842, and object 857 in record 856.

This rejects only the naive contiguous allocation rule. It does not establish whether one KDAT object is one ThingType or whether every `FF FF` group is a child ThingType. A per-group owner/category/ID lookup or native conversion routine is still required; do not serialize one ThingType per `FF FF` group based on this hypothesis.

The `pxg-build-partial-spr.yml` workflow now runs this negative test after `pxg_export_corrected_kdat_sprite_refs.py` has generated the physical group CSV, then uploads the CSV/report with the SPR artifact. The separate Python syntax workflow compiles the audit script but does not run it without its generated inputs.

Report already recorded by the collaboration: `Saidas/pxg_kdat_group_id_range_collision_audit_20261223.md`.

---

## Full LuaJIT module literal-string index (2026-12-23)

The first complete scan found **730** .klua/.klua32 resources; **726** were indexed into **19,700** prototypes and **286,090** literal string constants (**39,795** distinct values and **826** keyword-hit rows). All **363/363** paired 32/64-bit module stems had identical literal-string sets.

The initial CI step returned PARTIAL because four noncritical resources could not be parsed/decrypted and the workflow invoked `--strict`. The eight critical fixtures passed. The workflow has been adjusted to publish the partial index and expose the exact four exceptions in the job log and JSON summary, while critical fixture failures remain fatal.

Report: `Saidas/pxg_luajit_module_string_index_20261223.md`. Artifact: `pxg-luajit-string-index`.

This is a literal-constant index, not a source decompiler. It narrows the search to modules/prototypes containing `g_things`, `ThingCategory`, `ThingType`, `getThingType`, `itemId`, `creatureId` or `effectId`, but does not yet establish runtime data flow or produce the matching DAT.

---

## Cross-check de AttributesIds contra resíduo físico KDAT (2026-12-23)

Foi adicionado `pxg_audit_kdat_extended_attribute_ids.py`. Ele lê `things.kdat`, os limites físicos de `pxg_kdat_object_segments.csv` e o mapa de KIDX válido; só aceita um grupo FF FF quando sua cardinalidade e todos os KIDXs passam os mesmos limites/joins do scanner corrigido. Para cada gap, remove primeiro o prefixo de atributos 10.98 reconhecidos e então conta os IDs `AttributesIds` encontrados em bytes e palavras U16 no resíduo, com objeto/rótulo/contexto e proximidade dos tags `0x67`, `0x86`, `0x90` e `0xA4`.

O script confirma invariantes estruturais antes de produzir qualquer contagem:
- KDAT: 5,702,099 bytes.
- Segmentos físicos: 2,966.
- Grupos aceitos: 21,194.
- Slots de referência: 55,258.

Os sete valores pesquisados são `Opacity=1`, `AttachmentDevice=2`, `Visual=44`, `Mask=45`, `DisplacementX=57`, `DisplacementY=58`, `HookSide=83`. O teste é deliberadamente exploratório: ocorrência no resíduo não prova que o número seja um wire tag; precisamos de um padrão de campo e correlação semântica estável.

O workflow `pxg-python-syntax.yml` agora compila e executa esse audit após os testes de enums, ClientId e do escritor. **A nova execução do CI ainda precisa concluir** para validar que a implementação reproduz exatamente os totais; nenhuma contagem de ocorrência dos sete enums foi promovida a descoberta confirmada neste momento.

---
## Cross-check colaborativo KDAT / ClientId / recursos de áudio (2026-12-23)

Foi integrado ao estado do projeto o artefato colaborativo `Saidas/pxg_kdat_object_clientid_sound_crosswalk_20261223.csv`. Ele cruza os índices de objeto KDAT com a hipótese de igualdade ao OldClientId, a tradução para o novo/server ID, os rótulos `items/...` e stems normalizados de áudio. O workflow também regenera esse CSV e exige `git diff --exit-code`, para que o resultado permaneça reproduzível junto com o mapa ClientId.

Esse cruzamento oferece evidência complementar de que o índice do objeto KDAT pode estar relacionado ao espaço de IDs do cliente: nomes de recursos e sons convergem em múltiplos exemplos. Continua sendo uma evidência de identidade/crosswalk, não uma classificação universal de ThingCategory. Não se deve converter todos os objetos associados a som em Item, Creature, Effect ou Missile só por essa relação.

A tabela `ThingCategory` recuperada de `const.klua` confirma os enums válidos usados pelo escritor 10.98 (Item=0, Creature=1, Effect=2, Missile=3; Invalid=4 sentinela). A atribuição de categoria por ThingType continua dependente de evidência de cada objeto/grupo KDAT e da estrutura real do cliente.

---
## Generic K-resource transform extended to LuaJIT module assets (2026-12-23)

Offline tests verified the shared Salsa20/8 resource transform and size/Adler-32 envelope for assets/things/things.klua, things.klua32 and gamelib/thing.klua variants. The small things.klua bytecode contains only the UI constants Change Device mode, Reset and tr; it is not the KDAT loader.

Added pxg_index_luajit_module_constants.py to index literal KGC strings and strings embedded in KGC tables across all .klua/.klua32 resources under assets/. It records module/prototype provenance, checks envelopes and chunk names, compares paired 32/64-bit string sets, and emits keyword-hit CSV plus JSON/Markdown reports. The Python syntax workflow now runs eight fixtures, performs a strict full index and uploads results as pxg-luajit-string-index.

This index is a navigation tool, not a source decompiler and not proof of ThingType semantics. Its purpose is to discover Lua-side references or tables that could connect KDAT objects to ThingCategory and translated client IDs. No final DAT is claimed.

---

## Enums de atributos estendidos e categorias recuperados de const.klua (2026-12-23)

O módulo genérico `assets/modules/gamelib/const.klua` foi decifrado pelo transform já validado, com o envelope de tamanho/Adler32 íntegro. Seu bytecode LuaJIT v2.1 contém um único protótipo inicializador. Dois `GSET` são precedidos diretamente por `TDUP`, permitindo identificar as tabelas literais KGC sem inferir sua associação apenas pela ordem dos constantes:

- `AttributesIds`: `GSET` PC 1106 precedido de `TDUP` PC 1105; KGC table index 54, 0 array entries, 7 hash pairs.
- `ThingCategory`: `GSET` PC 1 precedido de `TDUP` PC 0; KGC table index 645, 0 array entries, 5 hash pairs.

### AttributesIds

| PXG attribute | ID |
|---|---:|
| AttachmentDevice | 2 |
| Opacity | 1 |
| HookSide | 83 |
| DisplacementY | 58 |
| DisplacementX | 57 |
| Mask | 45 |
| Visual | 44 |

Esses números são IDs estendidos usados pela camada Lua do cliente. **Ainda não estão provados como tags wire/serializados do KDAT nem como IDs de atributo padrão do protocolo 10.98.** É necessário mapear os bytes de extensão KDAT que transportam cada campo antes de atribuir payloads no DAT.

### ThingCategory

| Categoria | ID |
|---|---:|
| Item | 0 |
| Creature | 1 |
| Effect | 2 |
| Missile | 3 |
| Invalid | 4 |

Os quatro valores válidos coincidem com a ordem de vetores do escritor Redemption 10.98 já implementado e testado: items, creatures, effects, missiles. `Invalid=4` é um sentinela. A tabela não atribui automaticamente categoria a nenhum objeto KDAT.

### Artefatos e validação

- `pxg_extract_const_enums.py` — decifra, valida envelope, lê LuaJIT, verifica GSET/TDUP e compara os mapas com valores esperados (commit `84326f6d2dc860e924c25aaeaf20212e19120e3f`).
- `Saidas/pxg_extended_attribute_ids_20261223.csv` (commit `e586111427cc71ced01e678e3ab42db62a580eb4`).
- `Saidas/pxg_thing_category_ids_20261223.csv` (commit `fb620b4b71deb1378cebe67d44a086a5007f7b4c`).
- `Saidas/pxg_const_enum_summary_20261223.json` (commit `e70930153d8b49d58cb3834a10a6bc38c99042fd`).
- `Saidas/pxg_const_enum_audit_20261223.md` (commit `50597a0ccccf05aa2b0992b982a9ca0043c49432`).
- O workflow `pxg-python-syntax.yml` compila o extrator, o executa e verifica que os dois CSVs são reproduzidos sem diferenças (commit `51bfe72ab4f25668354e2f35b176bbc0f2d9d213`).

**CI confirmado:** execução #60, run ID `51358284877`, conclusão `success`. Os passos de compilação, auto-teste do SPR parcial, auto-teste do escritor DAT, regeneração/verificação do mapa ClientID e regeneração/verificação dos enums de `const.klua` foram concluídos com sucesso.

### Estado e pendências após esta descoberta

A camada de serialização DAT 10.98 e os enums de categoria agora têm contratos reproduzíveis, mas o DAT final ainda depende de um manifesto de ThingTypes real. Permanecem pendentes:
1. Decodificar o mapeamento dos atributos estendidos `AttributesIds` para as extensões binárias KDAT (incluindo tags `0x0067`, `0x0086`, `0x0090`, `0x00A4`).
2. Confirmar categoria Item/Creature/Effect/Missile por objeto, não apenas o valor enum.
3. Determinar quais grupos FF FF pertencem a cada ThingType e a ordem correta de grupos/frame types.
4. Resolver A/B, o recorte/ordem de imagens e o 0x00A4 de animação.
5. Construir manifesto completo e gerar o DAT pareado com o SPR parcial, depois validar visualmente/runtime em Redemption com alpha channel 56.

Nenhum par final completo `things.spr`/`things.dat` é declarado neste status.

---
## Redemption 10.98 DAT writer contract implemented (2026-12-23)

Added `pxg_write_redemption_1098_dat.py`, a deterministic serializer and round-trip structural validator for the pinned Redemption 10.98 reader. It handles the U32 signature/four category max-ID header, contiguous category IDs (items start at 100; other categories at 1), U8 attribute streams terminated by 255, creature frame-group count/types (Default=0, Moving=1, Initial=2), optional multi-tile realSize, dimensions/patterns/phases, enhanced Animator records and U32 sprite references. It enforces the target limit of 4,096 sprite references per ThingType.

Attribute payload lengths follow the pinned target `ThingType::unserialize` switch. In particular, serialized Usable=254 is treated as no-payload because the target reader remaps it to ThingAttrUsable but does not read a payload for that case; the editor-side serialize routine is not assumed symmetric. Opacity=101 and FloorChange=253 also carry no payload in this reader.

Validation:
- 136-byte golden vector, SHA-256 `4ec5862456c8590f5d98c93a2b3b854452d023b21f481b4c40819dbf7fb7426b`.
- 2 ThingTypes and 18 U32 sprite references parsed back with zero trailing bytes.
- Negative contiguous-ID and sprite-count tests pass.
- Positive Initial frame group, Opacity and Usable attribute tests pass.
- `pxg-python-syntax.yml` now compiles this module and runs its self-test.

The tool accepts an explicit JSON manifest and rejects sparse IDs; it never invents missing ThingTypes. This closes the serialization/tooling layer only. **No final PXG things.dat is claimed**: KDAT-object-to-client-ID mapping, category assignment, category ordering and frame-group source semantics remain unresolved. The separate `pxg_kdat_object_clientid_candidate_20261223.csv` is a candidate numeric join only and must not be used as a production DAT manifest.

Reproduction:
```powershell
py -m py_compile pxg_write_redemption_1098_dat.py
py pxg_write_redemption_1098_dat.py --self-test
```

---
## Client ID translation table recovered from encrypted LuaJIT module (2026-12-23)

This is a new verified input to the DAT reconstruction. The generic K-resource Salsa20/8 transform decrypts both `assets/modules/gamelib/clientid.klua` and `clientid.klua32`; both 8-byte size/Adler envelopes validate, and their LuaJIT v2.1 table arrays are identical.

### Verified translation

The single LuaJIT prototype contains:
- KGC strings `OldClientIdToServerId`, `NewClientIdToOldClientId`, and `pairs`.
- One 52,794-slot KGC array; 51,242 entries are integers and 1,552 are nil.
- A 13-instruction initializer that assigns the array to `OldClientIdToServerId`, then iterates it and fills `NewClientIdToOldClientId`.

Direction is verified from bytecode:
- `OldClientIdToServerId[old_client_id] = new_client_id`.
- `NewClientIdToOldClientId[new_client_id] = old_client_id`.

The LuaJIT contract in upstream `src/vm_x64.dasc` confirms ITERN writes iteration key/value to adjacent registers (lines 4314-4362) and TSETV uses RA=source, RB=table, RC=key (lines 3998-4002). The PXG initializer's TSETV operands are A=3, B=5, C=4, making the new/server ID the reverse-map key.

Counts:
- 51,242 mapped pairs.
- Old IDs: 103..52,794.
- New/server IDs: 371..53,549.
- 0 duplicate old IDs and 0 duplicate new IDs.
- 1,552 nil old-ID slots omitted from the CSV.

Both module variants are byte-identical in their mapping array:
- `clientid.klua`: 192,670 bytes; flags 8; Adler-32 `ce66689f`.
- `clientid.klua32`: 192,672 bytes; flags 0; Adler-32 `537d68fc`.

### Added files and commits

- `pxg_extract_clientid_mappings.py` (commit `fbd616fce8c1122ff69ce0ac3506d10cbe8349cc`) — reproducible generic decrypt, envelope checks, LuaJIT parser, bytecode verification and both CSV exports.
- Python syntax CI includes the extractor (commit `f8696adf192f2817754d74d2c379d2b94cd19d8c`).
- `Saidas/pxg_clientid_old_to_new_20261223.csv` (commit `6e4dc203e9ffa4a6a4b4492c5857b9a604135077`).
- `Saidas/pxg_clientid_new_to_old_20261223.csv` (commit `9d473393d150243ecb1f606629f3dc42b1d8d038`).
- `Saidas/pxg_clientid_mapping_summary_20261223.json` (commit `d5a855ba0f59440cd62f739c078ecd6e77b51993`).
- `Saidas/pxg_clientid_mapping_audit_20261223.md` (commit `b3df09c219f96dcdb5761b9acb6f0b0eaf0fae46`).

### What this does not prove yet

This is a client ID translation table, not a category map. The next section adds independent resource-label evidence for the KDAT object-index/OldClientId candidate join, but it still does not assign Item/Creature/Effect/Missile categories or prove that every KDAT object is a final ThingType.


## KDAT object-index / OldClientId candidate cross-check strengthened by shipped sound assets (2026-12-23)

A semantic cross-check was added to the numeric KDAT object-index to `OldClientId` candidate join. The auditor scans `Saidas/pxg_kdat_object_segments.csv` for `items/...` labels and checks whether the referenced basename exists independently under `assets/sounds/items/*.kogg`.

Verified counts:
- KDAT object-segment rows: **2,966**; object-index range `0..2966`, with index `2` absent.
- Candidate equality `kidx_object_index == OldClientId` has a map entry for **2,834 / 2,966** objects; 132 lack an entry (102 below old-ID map start 103; 30 internal map holes).
- **106** KDAT object labels contain `items/...` paths; **92** have a candidate ClientID entry.
- **245** `items/...` path occurrences across **22** distinct tokens.
- **240 / 245** occurrences match actual `.kogg` filenames after conservative suffix normalization; **20 / 22** distinct tokens match.
- **218 / 245** occurrences belong to objects with a candidate ClientID mapping. Of these, **213 / 218** resolve to `.kogg` files.
- All **27 / 27** occurrences on unmapped object IDs resolve to real `.kogg` files; they belong to 14 object indices, all below ID 103.

Examples:
- Object 843: `items/hoothootd` -> `hoothoot.kogg`; candidate `843 -> 7911`.
- Object 1128: `items/powerGenerator` -> `powerGenerator.kogg`; candidate `1128 -> 918`.
- Object 169: `items/gazerd` / `items/jumpfishd` -> `gazer.kogg` / `jumpfish.kogg`; candidate `169 -> 1094`.
- Object 296: `items/clonetubed` -> `clonetube.kogg`; candidate `296 -> 7644`.

Interpretation: this is independent semantic support for the candidate equality on the sound-labeled subset, stronger than numeric overlap alone. It does **not** prove that all 2,966 KDAT records are ThingTypes, does not classify them as Item/Creature/Effect/Missile, and does not establish the final DAT IDs or group ownership. Do not feed the candidate crosswalk into the DAT writer as a final manifest.

New audit artifacts:
- `pxg_audit_kdat_object_clientid_crosswalk.py` — reproducible audit, now checks 245 paths, at least 240 `.kogg` matches, 218 mapped / 27 unmapped path occurrences, and that all unmapped occurrences resolve to sound files.
- `Saidas/pxg_kdat_object_clientid_candidate_20261223.csv` — 2,966 object-level candidate joins.
- `Saidas/pxg_kdat_object_clientid_sound_crosswalk_20261223.csv` — occurrence-level path/sound/ID join.
- `Saidas/pxg_kdat_object_clientid_crosswalk_audit_20261223.md` — latest detailed audit and limitations.

The next DAT blocker is now more specific: determine ThingType category and prove the KDAT attribute/frame-group ownership and order for the IDs, including internal ClientID map holes. The serializer itself exists and passes its self-test, but no production KDAT-derived manifest or final `things.dat` is claimed.


## KDAT physical group counts and candidate DAT ID allocation test (2026-12-23)

The latest physical exporter reports 21,194 accepted FF FF groups across 1,188 KDAT object indexes. Of those object indexes, 1,107 have a candidate OldClientId-to-new/server mapping and account for 19,830 accepted groups.

A negative test considered the simple hypothesis that a KDAT object's groups occupy the contiguous DAT ID interval `[new_server_id, new_server_id + group_count - 1]`. This hypothesis is rejected:
- 774 / 1,107 hypothetical ranges contain at least one other group-bearing mapped KDAT object's new/server ID start (69.92%).
- 9,838 other group-bearing mapped starts fall inside these ranges.
- The hypothetical ranges have 9,838 pairwise overlaps.

Corrected examples from the latest physical group/ref exports:

| KDAT object index | Physical KDAT record index | Candidate new/server ID | Accepted FF FF groups | Accepted refs |
|---:|---:|---:|---:|---:|
| 169 | 169 | 1,094 | 28 | 43 |
| 170 | — | 2,696 | 0 | 0 |
| 296 | 296 | 7,644 | 38 | 38 |
| 343 | 343 | 7,691 | 27 | 31 |
| 843 | 842 | 7,911 | 3 | 18 |
| 1,128 | 1,128 | 918 | 54 | 210 |
| 476 | 476 | 461 | 18 | 26 |
| 857 | 856 | 7,925 | 1 | 9 |
| 1,460 | 1,460 | 3,370 | 5 | 103 |

Keep `kdat_object_index` and `kdat_record_index` distinct. For example, logical object 843 belongs to physical record 842; object 857 belongs to record 856.

Important correction to earlier exploratory notes: the old contiguous-range scan had called 80 markers / 413 refs for object 843. Those were unfiltered candidate markers from an earlier parser and are not the accepted physical-group counts. The corrected physical export is 3 accepted groups / 18 refs for object 843. The historical exploratory case study below is marked as superseded.

Interpretation: a KDAT object may aggregate multiple group/appearance/animation records, but those groups cannot simply be assigned sequential ThingType IDs starting at the mapped new/server ID. A separate group-to-ThingType lookup or native conversion path is still required. Do not serialize one ThingType per FF FF group and do not infer IDs by `new_server_id + group_index`.

Reproduction:
- `pxg_audit_kdat_group_id_range_collisions.py`
- `Saidas/pxg_kdat_group_id_range_collisions_20261223.csv`
- `Saidas/pxg_kdat_group_id_range_collision_audit_20261223.md`

This negative test is now part of `pxg-build-partial-spr.yml` and is compiled before running. It does not change the status of final DAT serialization: no production KDAT-derived ThingType manifest or final `things.dat` is claimed.

---
## Independent full-file validation of the partial Redemption SPR (2026-12-23)

Downloaded and independently audited the artifact from GitHub Actions build run #4 (commit `004c8204064f1f2d475c09a081fd57243b40188d`). The 135,625,953-byte `things.spr` has SHA-256 `0f529d841f0816acafbb79301359e3a353ed5741d136810b27f8d99fee887c85`.

Independent parser result:
- Signature `0x57BBD603`; U32 sprite count: **68,906**.
- Nonzero offsets: **64,013**; zero/blank offsets: **4,893**.
- All **64,013/64,013** RLE records decode to exactly 1,024 RGBA pixels.
- **1,377,998** transparent/colored run pairs checked.
- Offset table ends at byte 275,632; nonzero offsets are strictly increasing.
- Final record ends exactly at EOF.
- **0 structural errors**.

Added `pxg_validate_redemption_spr_artifact.py`, an independent command-line validator for the SPR header, U32 offset table, RGB key, U16 payload size, RLE bounds, RGBA pixel counts, record boundaries and final EOF.

The partial SPR workflow now compiles and runs this validator after generation and uploads `independent_spr_validation.json` with the artifact. Reproduce locally:
```powershell
py pxg_validate_redemption_spr_artifact.py Saidas/redemption_1098_partial/things.spr --expected-count 68906 --json Saidas/redemption_1098_partial/independent_spr_validation.json
```

This closes the structural-validation gap for the partial SPR artifact only. It does not validate bottom-right source alignment/crops in-game, resolve KIDX intra-DEFLATE subimages, reconstruct ThingType client IDs/categories, or produce the matching DAT. The 10.98 SPR still requires runtime visual validation with alpha-channel feature 56 enabled.

---

## Exact native Salsa20/8 transform reconstructed for generic resources and sprites (2026-12-23)

The shared native routine at RVA `0x4BA2D0` is now reconstructed byte-for-byte for the generic K-resource branch and the sprite-parser branch. The unresolved prefix behavior was explained by the native scratch-buffer path.

### Exact buffer rule

Let `L` be input length, `q = floor(L/64)`, and `r = L mod 64`.

- The native routine XORs all `q` complete 64-byte blocks with Salsa20/8 counters `0..q-1`.
- If `r > 0`, it copies the first `r` bytes of the already-transformed buffer to scratch, XORs scratch with Salsa block `q`, then copies it to buffer offset zero.
- If `q = 0`, no complete-block pass ran, so the scratch path applies block zero once to the original input.
- If `q > 0`, the final `r` bytes at offsets `[q*64,L)` remain unchanged.

For `q>0`, the prefix is `input XOR block(0) XOR block(q)`. The prefix is a second pass of the same Salsa20/8 core, not a second cipher or KDF.

### Generic K-resource mode

Call chain: `0x45BB40 -> 0x4B8A60 -> 0x47AA30 -> 0x4B8BA0 -> 0x4BA1B0 -> 0x4BA2D0`.

- Key = first 32 lowercase hexadecimal characters of SHA-256(basename UTF-8), encoded as 32 ASCII bytes.
- Nonce and initial counter are zero; rounds=8.
- Output has an 8-byte envelope: payload size `L-8`, then Adler-32 of `output[8:]`.
- Full native input/output pairs for `init.klua`, `initlib.klua`, and `loading.klmod` match exactly, including prefix, core, tail and envelope.

### Sprite-parser mode

- Fixed key bytes: `f87055e183222c97f2539b131e98a4fd4608a75095f80683c8f991ea06094599`.
- Nonce word 0=`0xDEADBEEF`; nonce word 1=`compressed_length XOR 0xBABACA11`; initial counter=0; rounds=8.
- Four complete native sprite pairs (IDs 145360–145363) reproduce all **7,800/7,800 bytes** exactly.
- The first 64 logical bytes of 200 paired state captures validate the prefix rule: **6,517/6,517 bytes**, zero mismatches; zlib header `78 01` on 200/200 outputs.

### Reusable code and reports

- `pxg_salsa20_8.py` — exact generic and sprite transform implementation/CLI.
- `pxg_derive_generic_resource_key.py` — generic basename key derivation.
- `pxg_audit_generic_resource_transform.py` — generic trace_v3 capture auditor.
- `pxg_audit_salsa8_state_capture.py` — full sprite replay auditor.
- `pxg_audit_salsa8_first64_200.py` — 200-call prefix auditor.
- `Saidas/pxg_native_salsa20_8_transform_complete_20261223.md` — full algorithm and validation evidence.

Run from repository root:
```powershell
py pxg_salsa20_8.py generic encrypted.klua --output decrypted.klua.bin
py pxg_salsa20_8.py sprite sprite_145360_before.bin --zlib-decompress --output sprite_145360.raw
py pxg_audit_generic_resource_transform.py
py pxg_audit_salsa8_state_capture.py
py pxg_audit_salsa8_first64_200.py
```

Status: both generic and sprite native transform algorithms are reconstructed. The final `.spr`/`.dat` work is not complete: the remaining steps are applying the transform to the full native corpus, resolving all sprite/KIDX joins, rebuilding SPR offsets/tables, reconstructing DAT thing definitions/references, and testing the generated pair in OTClient/Redemption.

This section supersedes prior status statements that described the generic or sprite transform prefix as unresolved. It does not change the status of final `.spr`/`.dat` serialization or Redemption validation.

---
## Generic K-resource basename-key cross-check across KLUA, KLUI and KPNG (2026-12-23)

A new cross-check compared saved native TRANSFORM_4BA2D0 contexts from calls 2, 4 and 6 with the repository resources. All three captured contexts contain a 32-character ASCII hex key equal to the first 32 hex characters of SHA-256 over the resource basename:

- Call 2: `slotmachine.klua` -> `a5cfa1122f690485255421e8b5021ed3`.
- Call 4: `slotmachine.klui` -> `62944b73f75b898a1f8693de2ee9cf89`.
- Call 6: `slotwindow.kpng` -> `667e5db90072bce67f27de5ac6cc694d`.

This corroborates basename-derived keying across three different K-prefixed extensions. The post-transform buffers confirm distinct output types:
- call 2: LuaJIT bytecode, signature `1B 4C 4A 02`;
- call 4: UI text beginning `SlotMachineWindow < UIWindow`;
- call 6: PNG signature `89 50 4E 47 0D 0A 1A 0A`, with a 250x250 IHDR.

Transform-length observations:
- `slotmachine.klua`: file 2,465 bytes, R8=2,449 bytes (difference 16).
- `slotmachine.klui`: file 1,434 bytes, R8=1,434 bytes (difference 0).
- `slotwindow.kpng`: file 97,933 bytes, R8=97,805 bytes (difference 128).

Only call 2's saved before-RDX 128-byte capture matches its repository file byte-for-byte. The saved before-RDX call 4 and call 6 dumps do not match the repository resources at offset zero and are 188/192 bytes despite trace metadata describing 128-byte probes. Therefore, the KLUI/KPNG length differences are correlations only, not established envelope sizes. Do not infer their offsets until clean raw capture bytes are available.

The KLUA-specific 16-byte-prefix observation remains supported for call 2. The key rule is more general than KLUA, but the transform framing is extension-specific or otherwise resource-type-dependent. A first offline Salsa20/8 replay still does not reproduce the KLUA output. No generic K-resource decryptor is claimed.

Added report: `Saidas/pxg_generic_resource_basename_key_crosscheck_20261223.md` (commit `de384a3b6f25d6ca241e5d86b73794931b007463`).
The KLUA-specific envelope report was corrected to remove an unverified SHA-1 value and to record the KLUI/KPNG capture-byte caveat (commit `92e6376e029e9f21a5f96d791636dbb96db6d2c4`).

Next steps:
1. Obtain byte-exact raw before-RDX captures for KLUI and KPNG; current dumps are not byte-preserving.
2. Decode how each extension frames its transform payload (KLUA 16-byte difference is one concrete case).
3. Recover the exact Salsa20/8 counter/alignment and prefix handling so the post-transform buffer matches byte-for-byte.
4. Use a validated KLUA replay to recover `clientid.klua` and the client ThingType ID/category map.

---

## Generic K-resource key derivation and Salsa20/8 replay verified (2026-12-23)

The generic K-resource path is now verified from resource basename through the native transform:

`0x45BB40 -> 0x4B8A60 -> 0x47AA30 -> 0x4B8BA0 -> 0x4BA1B0 -> 0x4BA2D0`.

- `0x4B8A60` extracts the basename after the final slash.
- `0x47AA30` computes SHA-256 over the basename UTF-8 bytes and formats the digest as lowercase hexadecimal.
- `0x4BA1B0` copies the first 32 ASCII hex characters into the 256-bit Salsa key state.
- `0x4B8BA0` configures 8 rounds and the generic path uses zero nonce/counter.
- `0x4BA2D0` applies the standard Salsa20/8 core to the aligned interior.

Key rule: `key = SHA256(basename UTF-8).hexdigest()[:32].encode('ascii')`. This is 32 ASCII bytes, not 16 raw digest bytes. It is specific to the generic K-resource path; do not apply it to the sprite-parser branch.

Three full native capture pairs validate the behavior:

| Capture | Basename | Input length | r = length mod 64 | Salsa core exact | Tail unchanged | Envelope |
|---|---|---:|---:|---:|---:|---|
| trace call 1 | `init.klua` | 8,320 | 0 | 8,320 / 8,320 | n/a | size 8,312; Adler-32 `71d5eae9` |
| trace call 2 | `initlib.klua` | 11,117 | 45 | 11,027 / 11,027 | 45 / 45 | size 11,109; Adler-32 `5e313978` |
| trace call 3 | `loading.klmod` | 177 | 49 | 79 / 79 | 49 / 49 | size 169; Adler-32 `22de389a` |

Boundary rule observed in the full before/after buffers:

- For length `L`, let `r = L % 64`.
- Bytes `[r, L-r)` match `input XOR Salsa20/8(key, counter=0, nonce=0)` at the same absolute stream offsets.
- The last `r` bytes are unchanged from input.
- The first `r` bytes use a separate native prefix path, not reproduced by standard Salsa20/8.
- The transformed buffer begins with an 8-byte envelope: little-endian payload length `L-8`, followed by little-endian Adler-32 of `output[8:]`.

Important correction: the older 2026-12-23 preview-only check used post-call RCX/RDX snapshots, not the original transform buffer pointer. It incorrectly suggested the generic Salsa replay failed. The complete trace_v3 buffer pairs supersede that interpretation.

New reproducible files:
- `pxg_derive_generic_resource_key.py`
- `pxg_audit_generic_resource_transform.py`
- `Saidas/pxg_generic_resource_key_derivation_sha256_20261223.md`
- `Saidas/pxg_generic_resource_transform_alignment_audit_20261223.md`

Run the full capture auditor from the repository root:
```powershell
py pxg_audit_generic_resource_transform.py
```

The auditor scans the 1,508 generic caller records in `Saidas/pxg_kdat_trace_v3_20261220_003950` and writes a per-call CSV. The all-call aggregate has not yet been executed here; the three vectors above were independently checked against their complete binary capture pairs.

Status: generic basename key, Salsa20/8 core, zero nonce/counter, unchanged tail, and size/Adler-32 envelope are verified. The leading prefix algorithm remains unresolved for non-64-byte-aligned resources. Do not mark every `.klua`/K-resource decrypt, final `things.spr`/`things.dat`, or Redemption validation complete.

This section supersedes older status statements that described generic key derivation as pending or said standard Salsa20/8 failed against the generic transform. The sprite parser's separate state/key initialization remains distinct.

---
## WSALSA / Salsa20 static-analysis update (2026-12-23)

A new PE64 audit of repository-root `pxgme.exe` found:
- `WSALSA: invalid decryption buffer size` at raw `0x101F5F0`, RVA `0x10215F0`.
- `WSALSA: invalid decryption checksum` at raw `0x101F618`, RVA `0x1021618`.
- Canonical Salsa20-256 sigma literal `expand 32-byte k` at raw `0x97B780`, RVA `0x97C380`.

The sigma literal has two code references:
- RVA `0x97F38A`, inside `0x97F32D..0x97FDA8` (2,683 bytes).
- RVA `0x97FE2A`, inside `0x97FDCD..0x9805EE` (2,081 bytes).

This is direct evidence that the executable includes Salsa20-256 state setup logic. Together with the WSALSA diagnostics, Salsa20 is the leading candidate for the WSALSA resource transform. It is not yet proven that the two sigma-reference functions are the exact implementation path invoked for `.klua`/K-prefixed resources. The call-chain link, key derivation, nonce/counter, checksum and any custom framing remain pending.

Candidate handler `0x4B8BA0..0x4B8E29` has these direct calls of interest:
- `0x4B8DCC -> 0x9EDE10`
- `0x4B8DDA -> 0x9ED230`
- `0x4B8DF4 -> 0x9EB2A0` (target not covered by current .pdata boundary parsing)
- `0x4B8DFC -> 0x61AF90`
- `0x4B8E0C -> 0x9EB2A0` (target not covered by current .pdata boundary parsing)
- `0x4B8E19 -> 0x9EB2A0` (target not covered by current .pdata boundary parsing)

Targets `0x9EDE10` and `0x9ED230` lie inside the reported .pdata function range `0x9ECF0D..0x9EF10D`. The current static call scan also reports the handler calling `0x62D3F0..0x62E9CD`; roles of these routines are not yet assigned. Do not label them as key derivation or checksum until their parameters/behavior are confirmed.

The candidate path helper `0x4B8A60..0x4B8B1E` appears before the larger K-resource handler in the observed flow; it may retrieve per-resource metadata from the path, but this remains a hypothesis.

The wrapper-level K-resource branch is now confirmed directly from the saved disassembly `Saidas/pxg_kdat_disasm_v2/disassembly.txt`, section `STREAM_45BB40`:
- At RVA `0x45BBC2`, the wrapper loads literal `.k` (raw `0x100DC6C`, RVA `0x100FC6C`) and calls helper `0xCBA9A0` with path in RCX, suffix in RDX, R8D=0 and R9D=2.
- It compares RAX with `-1`; that sentinel skips the K-resource branch.
- At RVA `0x45BBE2`, it calls `0x4B8A60` with RCX pointing to an output metadata structure (`rsp+0x60`) and RDX holding the resolved resource path.
- At RVA `0x45BBED`, it calls `0x4B8BA0` with RCX holding the resource buffer object and RDX the path-derived metadata structure.

Thus the `.k` check, metadata preparation and K-resource handler are verified in the wrapper control flow. This does not prove every `.k` file is encrypted, nor does it reveal the metadata schema, Salsa key, nonce/counter, checksum rule or plaintext framing. The full instruction-level review is in `Saidas/pxg_wsalsa_salsa20_native_audit_20261223.md` (confirmation commit `723690a7eb06b9626904e4ef8c434e62ed00d259`).


Separate algorithms remain distinct:
- `g_crypt.xorCrypt` is repeating-key XOR and has no confirmed call path into the K-resource loader.
- XTEA references belong to network cryptography; there is no current evidence linking XTEA to K-prefixed files.

Added report: `Saidas/pxg_wsalsa_salsa20_native_audit_20261223.md` (initial commit `0d76b56c38b91a6c2636d2adc13ecb662ddbfee4`; callsite correction `83ad8733a296424212d9a323733d2891ff559121`).

Next steps:
1. Trace direct/indirect calls from the WSALSA handler to sigma-reference functions.
2. Correct .pdata decoding around `0x9ECF0D..0x9EF10D` and resolve targets currently uncovered by function metadata.
3. Trace the eight-byte K-resource header; separate size/checksum/salt fields.
4. Follow path-derived parameters from `0x4B8A60` into the handler.
5. Decode `assets/appbuild.krev` usage in resource integrity/key derivation.
6. Validate any recovered transform against a known-structure K-resource before writing a decryptor.

No `.klua` source has been decrypted and no final Redemption `things.spr` / `things.dat` pair has been generated.

---

## PXG .klua startup path and shared K-asset family (2026-12-23)

A PE64 disassembly of `pxgme.exe` found the bootstrap routine at RVA `0xEF0530..0xEF2908` (raw `0xEEF930`). It references `assets/init.klua` at raw `0xF45839` / RVA `0xF47839`, then tests the status returned by helper RVA `0x460D00`. On failure it takes a second branch that calls the same helper with `assets/init.lua` at raw `0xF45850` / RVA `0xF47850`. Thus the PXG bootstrap explicitly prefers `.klua` and uses ordinary `.lua` as a fallback. This does not yet reveal the byte transformation performed by helper `0x460D00`.

The PXG executable has a Lua error path with `Failed to load script '%s': %s` and `Caught C++ exception from a lua_pcall: %s`. This matches the structural pattern of upstream OTClient `LuaInterface::safeRunScript` at commit `bce8cd213cf2e309137f3be5d4431a562626971c`: `safeRunScript -> runScript -> loadScript -> read resource bytes -> loadBuffer -> luaL_loadbuffer`. This is a structural analogue, not proof the PXG fork uses the same exact functions. PXG uses a `LuaEngine` class and still requires disassembly of its own path.

A cross-client format-family clue was found: SteamDB's Drakantos Playtest depot 3830121 (build 23373506, 23 May 2026) lists 347 `.klua`, 347 `.klua32`, one 18-byte `.krev`, `.kdat`, `.kidx`, `.spr`, and further K-prefixed types (`.kpng`, `.klml`, `.kttf`, `.klfont`, `.klminimap`, `.kotcm`, `.klmod`, `.klui`, `.kogg`, `.klpe`, `.kfrag`). This supports a reusable proprietary K-asset pipeline used by more than PXG, but does not prove the binary formats or keys are identical. Public references:
- https://steamdb.info/depot/3830121/
- https://steamdb.info/patchnotes/23373506/

The `g_crypt.xorCrypt` function in PXG is a repeating-key byte XOR. Its direct native call references found so far are associated with telemetry/ping and credential helpers; no call from the bootstrap or the identified script-loading path was found. XTEA symbols remain tied to network encryption. Do not apply XOR/XTEA to `.klua` without a native call-site or byte-for-byte validation.

Added report: `Saidas/pxg_klua_loader_and_k_asset_family_audit_20261223.md` (commit `306a900dc00032fdcfb9d8a64a4b16b79cb52336`).

Still pending: identify the raw resource read and transform path behind `0x460D00`; understand the 18-byte `appbuild.krev`; recover any client-ID mapping from `clientid.klua`; decode KDAT object/group to final ThingType ID/category; determine A/B and 0x00A4 semantics; implement/validate final SPR+DAT serializers. No klua source or final SPR/DAT pair has been produced.

---

# CURRENT VERIFIED STATE — corrected KDAT reference export (2026-12-23)

The current exporter is `pxg_export_corrected_kdat_sprite_refs.py` (commit `54dc1d01f65995b783ff4cdaf1896c13c4e17d7b`). It reads exact physical segment boundaries from `Saidas/pxg_kdat_object_segments.csv`, the raw decrypted KDAT and the 45-shard SPR audit. It resolves each accepted KIDX/A/B row through the exact outer parent and computes the native sprite ID.

## Verified corrected totals

- KDAT bytes: 5,702,099.
- Physical object segments: 2,966.
- Segments containing accepted FF FF groups: 1,188.
- Accepted group candidates: 21,194.
- Accepted KIDX/A/B reference rows: 55,258.
- Rejected candidate groups because at least one KIDX was not mapped: 6,050.
- Rejected zero/oversized cardinality candidates: 9,690.
- All-shard valid sprite KIDX mappings: 291,937.
- Distinct KIDX indices used by accepted candidate groups: 37,925.
- Distinct outer SPR parents used: 29,613.
- Computed native sprite IDs used: 29,613.

The native sprite ID formula remains:
`1 + sum(previous shard outer record counts) + outer ordinal`.
The exporter preserves raw A/B, parent dimensions, shard/ordinal, parent delta and pointer-range classification.

## Corrected Redemption 32x32 expansion model

- Parent tile cells if each distinct referenced outer parent is tiled once: 68,906.
- Sum of individual per-reference parent tile cells: 126,802.
- Padded DAT sprite-reference slots across groups (pad each group to its max parent tile grid): 172,697.
- Groups with more than one parent tile-grid size: 1,107.
- Largest padded group: 3,136 references.
- Groups exceeding the 4,096 legacy ThingType ref limit: 0.
- A values >= parent width: 753; B values >= parent height: 702. At the time of this audit A/B remained raw; later native consumer analysis resolves them as signed pixel-space X/Y destination offsets.

Group maximum-grid distribution begins: 1x1=16,219; 2x2=2,828; 2x1=533; 1x2=464; 3x3=325; 3x2=153; 2x3=144; 4x4=58; 5x5=53; 7x7=40; 5x4=40.

## Added/updated corrected artifacts

- `pxg_export_corrected_kdat_sprite_refs.py`
- `Saidas/pxg_kdat_physical_export_audit_20261223.md` (commit `f28063953df04114408bfcc601331a9bc9e55eee`)
- `Saidas/pxg_redemption_tile_expansion_audit_20261223.md` refreshed with corrected totals (commit `f328f7256cc44496623b28a6e3127328e918d119`)
- `pxg_audit_redemption_tile_expansion.py` now redirects to the corrected exporter (commit `79f9f49812599a94d7b142c75ce2b028cfddd407`)
- `pxg_resolve_kdat_refs_to_native_sprites.py` now redirects to the corrected exporter (commit `75b3287ced061a252235ddd59550cecedc934f5e`)

Running the corrected exporter writes:
- `Saidas/pxg_kdat_physical_groups_20261223.csv`
- `Saidas/pxg_kdat_physical_refs_20261223.csv`
- `Saidas/pxg_kdat_physical_export_audit_20261223.md`

These generated CSVs are reproducible outputs and are not claimed as already uploaded by this commit.

## Asset-module encryption investigation

The client asset manifest `.lam` is readable and names `clientid.klua`, `clientid.klua32`, `item.klua`, `thing.klua`, `things.kdat` and `things.kidx`. The `.klua` payloads examined so far look high-entropy/encrypted; direct ASCII extraction does not recover Lua source. `clientid.klua` and `clientid.klua32` differ almost entirely and are not simple same-offset variants.

The PXG executable contains `xteaDec`, `setXteaKey`, `getXteaKey`, `encryptR` and `decryptR` symbols/strings. Inspecting their surrounding strings associates these with XTEA network-message and RSA paths. This is **not evidence** that the asset modules use XTEA. Do not apply XTEA to `.klua` without a native asset-loader cross-check. Asset-module decryption and client-ID mapping remain pending.

## Final-output status

No complete Redemption `things.spr` / `things.dat` pair has been produced or validated. Remaining hard blockers:
1. Map each KDAT resource/group to the correct final client ThingType ID and category.
2. Decode PXG extension tags and nested group records.
3. Reproduce A/B placement with the native clipping and blend-mode-4 arithmetic.
4. Validate variable-size RGBA parent tiling, crop ordering and alpha handling.
5. Decode 0x00A4 animation metadata and convert it to the 10.98 Animator format.
6. Produce and test a standard SPR writer and DAT serializer.
7. Load the generated files in Redemption and validate representative objects, outfits, effects and animations.

---

# IMPORTANT CORRECTION — physical KDAT segment bounds (2026-12-23)

The earlier KDAT scanner incorrectly bounded each pointer interval by the next KIDX pointer globally. Some KIDX object entries point to later segments inside the same physical record, while the next global pointer can belong to an entirely different record. This caused the scanner to cross physical-record boundaries and overcount groups. The corrected scanner is `pxg_audit_kdat_true_intergroup_gaps.py` (commit `da2f0bea7537c864d5b33a84df69e7a14cd17978`) and now reads `Saidas/pxg_kdat_object_segments.csv`.

**Use only these corrected KDAT figures from this point forward:**
- Physical KDAT object segments: 2,966.
- Segments with accepted groups: 1,188.
- Accepted FF FF group candidates: 21,194.
- Accepted sprite-reference slots: 55,258.
- Exact inter-group gaps: 20,006.
- Complete non-empty 10.98 attribute-only gaps: 9,302.
- Attribute prefixes followed by opaque PXG extension/nested data: 9,747.
- Non-empty gaps without a recognized attribute prefix: 1,330.
- Exact-position 0x00A4 tail records: 1,369; 1,345 precede groups with more than one animation phase.

The earlier totals of 43,321 groups, 113,646 references, 18,580 complete attribute gaps, 2,808 A4 tail records, and associated derived counts are superseded. Do not use the prior 113,646-reference KDAT resolver output as a correct physical-segment reference list. The independent KIDX-to-native-sprite mapping itself is still supported, but KDAT reference groups must be regenerated from the corrected manifest.

Example boundary proof: KIDX object 843 begins at local offset 5076 inside physical record 842 and ends at local offset 5295 (that physical record's end). It must not be continued to the next global pointer in physical record 844.

Corrected reports:
- `Saidas/pxg_kdat_true_intergroup_gap_audit_20261223.md`
- `Saidas/pxg_kdat_attribute_prefix_audit_20261223.md`

Do not claim final `.spr/.dat` output yet.

---

## KDAT contains standard 10.98 ThingType attribute streams (2026-12-23)

This is a structural breakthrough. Exact gaps between accepted 8-byte KIDX/A/B reference arrays were parsed with the actual 10.10+/10.98 attribute remapping from upstream OTClient `src/client/const.h` and `src/client/thingtype.cpp`.

The 10.98 serialized-code map is essential:
- serialized 16 -> internal ThingAttrNoMoveAnimation (253);
- serialized 35 -> ThingAttrDefaultAction (251);
- serialized 254 -> ThingAttrUsable (34);
- other serialized values above 16 are decremented by one.
- Typed payloads include U16 Ground speed, Writable/WritableOnce length, Elevation, MinimapColor, LensHelp, Cloth, DefaultAction; U16 pairs for Light and Displacement; and a structured Market value.

Across 43,321 candidate group-gap rows:
- 1,497 are empty.
- 18,580 non-empty gaps parse completely as standard 10.98 ThingType attributes with no leftover bytes.
- 20,839 begin with at least one recognized standard attribute and then continue into opaque PXG extension bytes or nested records.
- 2,405 non-empty gaps do not start with a recognized standard attribute.
- 72 show a truncated/odd typed payload; 194 rows repeat a recognized attribute (the exporter preserves them because upstream does not reject duplicate attrs).

Most frequent complete attribute-only sequences:
- 3,579: Ground speed=100, BlockProjectile, MinimapColor=129, FullGround.
- 3,191: GroundBorder, BlockProjectile.
- 1,736: BlockProjectile.
- 1,110: NotMoveable, BlockProjectile.
- 803: Stackable, Pickupable.
- 391: NotMoveable, BlockProjectile, NotPathable, NoMoveAnimation.
- 307: BlockProjectile, Displacement (8,8).
- 282: OnBottom, NotMoveable, BlockProjectile, NotPathable, NoMoveAnimation, MinimapColor=186.

This confirms actual standard DAT attributes are present in KDAT, including the exact U16 payload lengths expected by the 10.98 reader. It does not yet prove that each accepted FF FF block is an entire ThingType or give its client ID/category. Unknown tail markers (0x0067, 0x0086, 0x0090, 0x00A4, 0xFFFF) are preserved, not falsely interpreted as ThingType attrs.

Added:
- `pxg_decode_kdat_attribute_prefixes.py`
- `Saidas/pxg_kdat_attribute_prefix_audit_20261223.md`
- outputs when run: `Saidas/pxg_kdat_attribute_prefixes_20261223.csv` and `Saidas/pxg_kdat_attribute_prefix_summary_20261223.csv`.

Reproduce after the exact-gap scanner:
    py pxg_audit_kdat_true_intergroup_gaps.py
    py pxg_decode_kdat_attribute_prefixes.py

---

## KDAT 0x00A4 tail record strongly correlates with animation phases (2026-12-23)

A second pass over the exact inter-group gaps found 8,165 candidate `A4 00 | u16 | u16` byte sequences. The stronger positional subset is 2,808 records where the six bytes end exactly at the next accepted `FF FF` group marker. Of these, 2,749 precede groups with more than one animation phase (97.9%); 59 precede one-phase groups.

Frequent tail tuples include:
- phases 10 -> fields 256,0 (142 cases)
- phases 20 -> fields 1,0 (132)
- phases 8 -> fields 256,0 (107)
- phases 30 -> fields 256,100 (103)
- phases 14 -> fields 256,175 (99)
- phases 4 -> fields 256,0 (85)

The second u16 frequently takes values that resemble common animation intervals (40, 50, 60, 70, 75, 80, 85, 90, 100, 125, 150, 175, 200, 250, 300, 400, 500). This is a strong animation/group-configuration lead, not yet a confirmed duration field. The marker meaning, first field, units, looping mode, and exact relation to standard Animator serialization remain unknown. Do not serialize it directly into Redemption DAT yet.

Added `pxg_audit_kdat_a4_animation_tail.py` and report `Saidas/pxg_kdat_a4_animation_tail_audit_20261223.md`. It consumes the true-gap manifest generated by `pxg_audit_kdat_true_intergroup_gaps.py`.

---

## Exact KDAT inter-group gaps and 0x0090 tagged labels (2026-12-23)

A raw-byte scan of `Saidas/pxg_kdat_decrypted/things.kdat` (exact length 5,702,099 bytes) reconstructed 2,966 mapped object intervals and recovered 43,321 candidate frame groups across 1,709 objects. Taking each accepted group's true reference-array end to the next accepted FF FF marker yields 41,612 exact inter-group gaps.

The frequent gaps are heterogeneous rather than a single fixed prefix. Most common inter-group byte sequences include:
- 3,577 occurrences: `00 00 64 00 0e 00 1d 00 81 00 1f 00`
- 3,187: `01 00 0e 00`
- 2,621: `11 00 67 00`
- 2,072: `11 00 86 00`
- 1,736: `0e 00`
- 1,477 are empty.

Scanning exact gaps found 6,913 candidate `0x0090` tagged text records; 6,892 payloads are printable ASCII and 6,879/6,913 satisfy `post_tag_value = text_length + 20`. The 18 observed printable label values include Furnitures (2,276), Toys (1,149), Addons (1,013), Held Items (597), Bags (347), Pokemon (323), Utilities (229), Foods (217), Items (176), Stones (126), Outfits (104), Students (102), Books (94), Supplies (45), Berries (34), Poke Balls (27), an empty label (22), and Essences (11). These are category-like labels, not ThingType IDs.

Important correction: the old scanner's `wrapper_prefix_hex` field is the last up-to-eight bytes before a candidate marker. It is a rolling context window, not a stable 8-byte group header. When the real gap is shorter than eight bytes, the window includes bytes from the preceding KIDX/A/B reference row. The previous prefix audit remains useful as raw context but must not be used as a fixed-header schema.

Added:
- `pxg_audit_kdat_true_intergroup_gaps.py`
- `Saidas/pxg_kdat_true_intergroup_gap_audit_20261223.md`
- outputs produced by the script: `pxg_kdat_true_group_gap_manifest_20261223.csv`, `pxg_kdat_true_intergroup_gap_summary_20261223.csv`, and `pxg_kdat_true_intergroup_tags_20261223.csv`.

This narrows the next parser task to the typed fields inside the true gaps and to the object/resource-to-ThingType mapping. Values such as `0x00A4`, `0x0086`, and `0x0067` recur but have not been assigned meanings. This is not yet a complete DAT grammar and no final SPR/DAT pair is claimed.

---

## Redemption 32x32 tile expansion feasibility (2026-12-23)

Joined all 113,646 accepted KDAT refs through the exact native-parent resolver. If each parent image is tiled once into 32x32 cells, the 57,741 distinct used parent images require 134,503 unique tile sprites. Across 43,321 candidate groups, expansion would produce 376,011 sprite-reference slots. 43,319 groups stay under Redemption's 4096-sprite-per-ThingType limit; two exceed it: object1450 marker28 (99 refs, 7x6 grid -> 4,158) and object2946 marker1601 (72 refs, 9x9 -> 5,832).

Four direct native image samples have substantial partial alpha (263, 1,084, 2,346, 2,696 pixels with alpha 1..254 respectively). A RGB-only SPR writer would lose antialiased transparency. Upstream Redemption's regular SPR decoder reads RGBA when `GameSpritesAlphaChannel` is enabled, but the inspected protocol feature setup does not enable it by default for 1098; client feature setup must be patched.

This establishes a practical regular-SPR tile expansion path, not a final conversion rule. KDAT group-to-ThingType IDs, exact blend-mode-4 pixel arithmetic, animation payloads, and full attribute records remain unresolved. A/B are now proven signed pixel-space X/Y destination offsets. A/B cannot be assumed to be simple top-left crop offsets because 32x32 parents also have nonzero A/B. Added `pxg_audit_redemption_tile_expansion.py` and report `Saidas/pxg_redemption_tile_expansion_audit_20261223.md`.

## Complete KIDX -> native sprite ID bridge (2026-12-23)

A full indirect resolver is now validated: KIDX -> exact outer (shard, ordinal) -> one-based global native sprite ID. Formula: `1 + sum(record_count of all preceding shards) + outer_ordinal`. This is not numeric KIDX/native-ID equality.

Across 45 shards / 294,858 outer records, all 291,937 valid KIDX rows resolve to an in-range parent; 219,922 distinct parents/native IDs are represented. Pointer classes: 291,298 inside compressed payloads, 639 inside outer headers, 0 outside parent bounds. The formula matches all 20 direct byte-exact native sample rows. A second independent join validates all 16 linked native capture rows with KDAT references: every listed KIDX resolves to the same outer parent and calculated native ID as the captured sprite.

All 113,646 accepted KDAT reference rows now resolve through this map: 0 missing, 1,709 objects, 57,741 distinct native sprite IDs; 113,360 references point into parent payloads and 286 into parent headers. KIDX alias counts per outer parent: 148,306 parents have one KIDX, 71,243 have two, 348 have three, 24 have four, and one has five. Preserve the original KIDX and A/B fields; the resolved native ID is an additional field.

Added reproducible scripts:
- `pxg_build_kidx_to_native_sprite_map.py` -> `Saidas/pxg_kidx_to_native_sprite_map_20261223.csv`.
- `pxg_resolve_kdat_refs_to_native_sprites.py` -> `Saidas/pxg_kdat_kidx_to_native_sprite_refs_20261223.csv`.

The repository contains all 45 binary outer shards in `assets/things/` and the KDAT/KIDX binaries. This closes the accepted KDAT-reference-to-native-ID bridge, but not the KIDX interior-offset semantics, A/B meaning, complete KDAT attributes, or final standard Redemption 10.98 SPR/DAT serialization. Full report: `Saidas/pxg_kidx_to_native_sprite_id_resolution_20261223.md`.

## Long KIDX-first run orientation control in KDAT object 1094 (2026-12-23)

A fresh byte-level scan found 1,294 strictly sequential KIDX values (186696..187989) at 8-byte stride in object 1094. The supported row origin is relative offset 1306, with `u32 KIDX | u16 A | u16 B`: all 1,294 map to compressed payloads in shard 25, all A/B pairs are 0, and they cover 967 distinct outer SPR records. A four-byte-shifted `u16/u16/u32` interpretation would begin with A=1799/B=6913, outside the validated 0..31 field domain; those bytes belong to the preceding structure. This demonstrates why raw stride scans need boundary/context checks. It is not yet proof that the entire run is one ThingType frame group. Full case study: `Saidas/pxg_kdat_object_1094_u32_first_case_study_20261223.md`.

## Boundary-validated KDAT object 1486 reference array (2026-12-23)

A fresh byte-level check of the committed decrypted KDAT confirms one object-specific 175-entry array at object-relative offset 3, with exact row shape `u16 A | u16 B | u32 KIDX`. The array occupies 1,400 bytes and ends two bytes before the object boundary; shifting the row origin by four bytes for a KIDX-first interpretation overruns the object by two bytes. All KIDX values are sequential (178928..179102), all 175 resolve to compressed payload locations, all A/B values are zero, and the entries map to 128 outer SPR records in shard 24 (ordinals 1051..1225). This validates a third, object-specific reference-array shape, but not a global third KDAT grammar. Full evidence: `Saidas/pxg_kdat_object_1486_ref_array_20261223.md`.

The broad 8-byte-stride scan remains ambiguous for many objects: a four-byte-shifted row origin can preserve the same KIDX positions. Do not promote every raw run to this layout. KIDX interior-DEFLATE offsets, crop/placement semantics, full object attributes and final Redemption writer remain unresolved.

## Redemption 10.98 DAT output contract crosswalk (2026-12-23)

Compared the validated KDAT group candidates with OTClient Redemption's public ThingType DAT reader and feature table. At version 1098, the feature table enables GameSpritesU32 (>=960), GameEnhancedAnimations (>=1050), and GameIdleAnimations (>=1057). The target DAT writer therefore needs U32 sprite IDs, enhanced animation descriptors, and creature frame-group count/type support.

The standard ThingType group body stores width, height, optional realSize, layers, patternX/Y/Z, phases, optional enhanced animation data, then exactly width*height*layers*patternX*patternY*patternZ*phases U32 sprite IDs. For 10.10+ attribute IDs, 16 is No Movement Animation and IDs >16 are shifted by one in the serialized stream.

The validated PXG FF FF groups have the same cardinality formula and 113,646 8-byte reference rows. Their first U32 is the KIDX reference; the remaining U16 A/B fields are extra PXG data not part of the standard ThingType sprite-index loop. Keep A/B separate until native semantics are established. The 41,612 variable gaps between accepted groups remain the main unresolved source of attributes, group count/type and animation descriptors.

Full crosswalk: Saidas/pxg_redemption_1098_dat_format_crosswalk_20261223.md. No final DAT/SPR produced yet.
## Exact matches from the 2026-12-22 native decoder capture (2026-12-23)

Machine-readable confirmed subset: `Saidas/pxg_decoder_capture_exact_matches_20261223.csv` (8 unique native IDs; all BYTE_EXACT_UNIQUE). Narrative and limitations: `Saidas/pxg_decoder_capture_exact_matches_20261223.md`.

Compared complete ZLIB input bytes against candidate decrypted SPR parent payloads at `header_offset + 8`. Eight distinct native IDs now have unique byte-exact parents in the tested candidate shards:

- 145360 -> shard 13 / ordinal 2097 (17x19), KIDX 145375 @ delta 440.
- 145361 -> shard 13 / ordinal 2098 (38x44), no KIDX entry on this parent.
- 145362 -> shard 13 / ordinal 2099 (52x68), KIDX 145376 @ 231 and 145377 @ 2915.
- 145363 -> shard 13 / ordinal 2100 (54x71), no KIDX entry on this parent.
- 136442 -> shard 11 / ordinal 6177 (15x15), KIDX 136455 @ 405.
- 136443 -> shard 11 / ordinal 6178 (16x17), KIDX 136456 @ 366.
- 137170 -> shard 11 / ordinal 6905 (17x19), KIDX 137182 @ 163 and 137183 @ 463.
- 137171 -> shard 11 / ordinal 6906 (17x19), KIDX 137184 @ 644.

Newly confirmed in this pass: 145361, 145362, 136443 and 137171. Previously documented exact matches 145360, 145363, 136442 and 137170 were reproduced.

137169 and 137172 remain unresolved. Their committed Git tree sizes are 683 and 678 bytes, but binary-fetch readback returned 1019 and 1006 decoded bytes respectively. Treat this as a transport integrity issue, not as a byte mismatch. Full details: `Saidas/pxg_decoder_capture_exact_matches_20261223.md`.

KIDX joins above use exact (shard, ordinal) parent keys, never numeric native-ID equality. Interior deltas remain unexplained and are not standalone ZLIB starts or RGBA offsets. No final Redemption SPR/DAT is generated yet.

## Decoder capture candidate audit (2026-12-23)

Audited all 14 calls in `pxg_decompress_capture_20261222_222219` against the committed 500-capture size-pair candidate manifest. All calls already pass standalone-ZLIB/native-RGBA validation, but this is not byte-exact parent proof.

- 145360: unique candidate shard 13 / ordinal 2097; prior byte-exact confirmation exists.
- 145361: unique size-pair candidate shard 13 / ordinal 2098; byte comparison still required.
- 145362: unique size-pair candidate shard 13 / ordinal 2099; byte comparison still required.
- 145363: shard 13 / ordinal 2100 versus shard 18 / ordinal 472; prior direct byte test confirms shard 13 and rejects shard 18.
- 136442: three size candidates; prior independent byte-exact test confirms shard 11 / ordinal 6177.
- 136443: unique size-pair candidate shard 11 / ordinal 6178; byte comparison still required.
- 137169: unique size-pair candidate shard 11 / ordinal 6904; byte comparison still required.
- 137170: two size candidates; prior independent byte-exact test confirms shard 11 / ordinal 6905.
- 137171: three candidates (11:6906, 11:6918, 21:2730); unresolved by size alone.
- 137172: three candidates (11:6907, 12:1018, 12:1086); unresolved by size alone.

Repeated parser calls for 145363, 136442 and 137172 are repeated observations, not automatically distinct assets. Native IDs must not be joined numerically to KIDX. Full details: `Saidas/pxg_decoder_capture_candidate_audit_20261223.md`.

**Next operation:** run the exact compressed-byte matcher locally against the 45 decrypted shard binaries. Its CSV/MD outputs are not yet present in the repository. No new exact match or final Redemption assets are claimed.
 
# PXG reverse-engineering checkpoint

**Checkpoint:** 2026-12-22  
**Repository:** `SmiteBoost/pxgfiles`  
**Branch:** `main`  
**Goal:** reconstruct PXG assets into standard `.spr` and `.dat` usable by OTClient Redemption (target protocol 1098).

This file is the durable handoff point for future sessions. Update it in the same commit as each meaningful, validated discovery. Do not treat hypotheses as confirmed facts.

## Operational fix: Frida process discovery (2026-12-22)

The first live run returned `Process not found: pxgme.exe` before loading the Frida agent, so it produced no parser/transform/decompressor events. The `SyntaxWarning` came only from a Windows path in the collector docstring and was non-fatal.

Updated `pxg_decompress_capture.py`:
- made the module docstring raw so the `\P` warning is removed;
- added `--list-processes` to show process names/PIDs visible to Frida (prefer PXG/Poke matches);
- added `--pid N` for an explicit PID;
- process-name matching now accepts names with or without `.exe`;
- missing/ambiguous matches now print visible candidates and actionable guidance rather than only failing with a generic message;
- `--spawn` now validates that the supplied executable path exists before asking Frida to launch it.

Next local diagnostic command:
```powershell
py pxg_decompress_capture.py --list-processes
```
If the process is listed, start capture using `--pid <PID>` or the exact process name. If no PXG/Poke process appears, verify that the game is open in Task Manager > Details and run PowerShell at the same elevation level as the game. The failed run did not capture data; no new runtime evidence or final `.spr/.dat` files were produced.

## Live decoder-input capture verified; exact SPR matcher now supports fallback (2026-12-22)

The run `pxg_decompress_capture_20261222_222219` contains 233 valid JSONL events:
- 14 parserCallId groups and 14 candidate decoder calls;
- 14 `DECOMPRESS_INPUT` and 14 `DECOMPRESS_OUTPUT` binary files;
- zero calls to the hooked transform candidate at RVA `0x4BA2D0` (therefore zero transform-before/after buffers);
- 14/14 decoder inputs are complete standalone ZLIB streams, independently inflate to bytes exactly equal to the native decoder output, return status 0, and have output lengths equal to destination capacity and saved output file length;
- 14/14 IV initializers pass the R10 and seed formulas; IV R8 equals decoder source length in 14/14 calls;
- 10 distinct native sprite IDs appear: 145360, 145361, 145362, 145363, 136442, 136443, 137169, 137170, 137171 and 137172. IDs 145363, 136442 and 137172 were repeated.

This validates the native decompression boundary and exact RGBA output, but it does not establish that `0x4BA2D0` captured the sprite transform. The decoder-input buffers are complete ZLIB streams and can be matched byte-for-byte to the 45 SPR shards. Updated `pxg_match_parser_capture_to_spr.py` prefers transform-after when present and otherwise uses decoder-input. The matcher still rejects all size-only matches. The validator now adds `iv_r8_matches_decompress_input_length`.

Next local execution after syncing the updated scripts:
```powershell
py pxg_validate_native_sprite_capture.py --capture-dir pxg_decompress_capture_20261222_222219
py pxg_match_parser_capture_to_spr.py --capture-dir pxg_decompress_capture_20261222_222219
```
Exact parent matches and KIDX links are still pending because the matcher must inspect the local decrypted shard binaries. No final Redemption `.spr/.dat` has been generated.

## Authoritative current snapshot (2026-12-22, latest corrected data)

**Final Redemption `.spr` and `.dat` files have not been generated yet.** Do not report this project as complete.

### SPR and KIDX
- 45 decrypted outer SPR shards contain 294,858 outer records. Existing per-shard reports show successful zlib decompression and `decoded_size = width * height * 4` for every record; this is an audit of stored reports, not a fresh full 3.89 GiB re-inflate in this session.
- Every one of the 291,937 sprite-section KIDX indices currently maps to an outer SPR parent record (`shard`, `ordinal`). These indices are not the same namespace as native capture sprite IDs.
- Parent-pointer range audit: 291,298 KIDX pointers fall inside compressed payload bytes; 639 fall inside the 8-byte outer header; none fall outside the mapped parent interval. An in-payload pointer is not automatically a sprite boundary or standalone zlib stream.
- The five direct DEFLATE tests show sample KIDX deltas inside a continuous single DEFLATE block; suffix decompression fails. Interior-delta semantics remain unresolved.
- Four native captures (145360–145363) are independently byte-exact against shard 13 records 2097–2100. For 145363, the alternate same-size candidate in shard 18 is rejected by byte mismatch. The full 500-capture exact matcher is updated but has not yet been run over the complete local checkout.
- A separate 19-capture parent-link audit found 16 numeric collisions: joining native ID to KIDX by equal number is invalid.

### KDAT and validated reference layouts
- KDAT is 5,702,099 bytes across 2,967 physical records and 2,966 mapped object intervals. Object intervals are continuous absolute ranges and may cross physical record boundaries.
- Latest strict FF FF group scan: **43,321 accepted groups**, **113,646 reference rows**, **1,709 objects**, **74,607 distinct KIDX indices**. This is the authoritative count; it supersedes older historical entries in this file that report 43,322 groups / 113,647 refs / 1,710 objects.
- The six committed flattened-reference CSV parts contain 20,000 rows each for parts 01–05 and 13,646 rows for part 06; total 113,646. Reproduce with `py pxg_export_kdat_kidx_reference_usage.py`.
- A second validated repeated 8-byte layout (`u16 A | u24 KIDX | u8 flags=0 | u16 B`) has 26,579 rows across 597 objects, 9,809 distinct KIDX indices and zero KIDX mapping mismatches. 9,787 distinct indices land inside parent payloads; 22 distinct indices are header pointers.
- Across both validated layouts, 81,807 distinct KIDX indices appear; 210,130 of the 291,937 are still absent from these two parsed structures. Absence here does not mean unused.
- The two layouts share 2,609 KIDX indices. For 2,553 (97.85%), at least one pair occurs in transposed order between the layouts; keep the raw A/B order per layout rather than normalizing it without native confirmation.
- In the FF FF layout, `field_a` and `field_b` are always 0–31 over all 113,646 rows (676 pairs). They vary per animation phase in 436 group/KIDX combinations in the 7,606 multi-reference groups; 415/436 variations occur where animation phases >1. Native consumer `0x23E870` confirms A is the horizontal destination offset (X) and B the vertical destination offset (Y), in pixels; the values vary per reference/phase.
- The u24 layout A/B fields range 1–64. Its flags byte is zero in all candidate rows.
- 286 accepted FF FF reference rows (225 distinct KIDX indices across 123 objects) point inside SPR outer headers (`delta -8..-1`); preserve them as a separate class and do not pass them to zlib.
- Object 838 has 50 accepted groups and 52 refs. A raw-byte search found five apparent KIDX numbers in its KDAT bytes, but only two are actual validated group references; the other three overlap the descriptor's animation-phase byte in rejected candidates.
- Object 843 (`items/hoothootd`) spans 4,738 bytes across three physical KDAT records. The terminal incomplete FF FF marker is rejected because its computed reference range exceeds the object interval.

### Native decoder and remaining blockers
- Static parser disassembly shows a post-transform call at module RVA `0x8093B0` after calculating `width * height * 4`. Its signature is only a candidate `uncompress`-style call; the callee and argument semantics need live runtime confirmation.
- `pxg_decompress_capture.py` is the Frida collector for parser RVA `0x29C9F0` and candidate decoder RVA `0x8093B0`. It must be run on the user's PXG PC to capture actual arguments and output buffers. Runtime confirmation is still pending.
- The remaining blockers are: complete 500-capture exact parent mapping; native interpretation of KIDX interior offsets and decoder state; sprite region/crop/placement semantics; full KDAT attribute grammar/category mapping; and a tested writer for Redemption 10.98 32-bit sprite IDs.

Always update this snapshot and commit evidence to GitHub as new findings are confirmed. The sections below contain historical investigation notes; where counts conflict, this snapshot and the latest reproducible artifacts take precedence.

## Current result

**The final Redemption `.spr` and `.dat` have not yet been generated.** The 45 decrypted SPR shards now have complete per-record report evidence for 294,858 successful zlib decodes and exact RGBA output sizes. The remaining blockers are the exact KIDX-to-sprite mapping, any crop/placement semantics, and the KDAT object grammar.

## Confirmed: KDAT and KIDX decryption

- KDAT and KIDX use Salsa8 with different keys.
- KDAT key (ASCII): `0db5e0415e76b2880726d4a9348a7d53`.
- KIDX key (ASCII): `21b8548ca98b882fca6370ff923473fe`.
- KDAT file size: 5,702,099 bytes. Its decrypted form is stored at `Saidas/pxg_kdat_decrypted/things.kdat`.
- KIDX file size: 1,179,632 bytes. Its decrypted form is stored at `Saidas/pxg_kdat_decrypted/things.kidx`.
- Both decrypted containers pass their stored length and Adler-32 checks; the existing `report.json` also records round-trip validation.
- The KIDX payload contains 294,904 decoded dword entries. The first 2,967 entries (indexes 0..2966) behave as KDAT object/metadata pointers; the remaining 291,937 entries (indexes 2967..294903) behave as sprite references.
- The 2,967 object pointers resolve to 2,966 usable KDAT segments; one pointer remains unresolved. Existing segment and pointer maps are in `Saidas/pxg_kidx_kdat_pointer_map.csv` and `Saidas/pxg_kdat_object_segments.csv`.
- The KDAT record dump contains 2,967 records. It preserves useful category and string evidence, but record boundaries alone do not define the full object grammar.

## Confirmed: SPR outer record format and Salsa8

- The source contains 45 shards: `things0.spr` through `things44.spr`.
- The repository has decrypted copies under `Saidas/pxg_sprite_decrypted/thingsN_decrypted.spr`.
- The outer record header is 8 bytes:
  - u16 width, XOR `0xFACE`;
  - u16 height, XOR `0xFACE`;
  - u32 compressed payload size, XOR `0xBABACA11`.
- The sprite payload is transformed with Salsa8 key `f87055e183222c97f2539b131e98a4fd4608a75095f80683c8f991ea06094599`. The IV begins with little-endian `0xDEADBEEF`; the second dword is `0xBABACA11 XOR compressed_size`.
- The native parser entry observed in the client is RVA `0x29C9F0`; the Salsa8 helper used by the sprite path was identified as RVA `0x1C0240`.
- All 45 outer shards have been decrypted and structurally scanned. KIDX offsets can point inside a record's compressed payload, not necessarily to the payload start.
- The complete set of 45 per-shard report CSVs contains 294,858 records. An aggregate audit on 2026-12-22 found `zlib_ok=True`, `size_ok=True`, `decoded_size=width*height*4`, `expected_raw_size=width*height*4`, and an empty error field for every row. See `Saidas/pxg_spr_full_validation_20261222.md` and the reproducible audit script `pxg_audit_spr_reports.py`.
- Scope: this complete audit checks the saved per-record decompression reports. It does not re-inflate all 45 binary shards during this session; an independent direct binary revalidation remains a useful follow-up.

## Confirmed: complete SPR report audit across all 45 shards

On 2026-12-22, all 45 existing per-shard report CSVs were read and every record was checked for:

- `zlib_ok=True`;
- `size_ok=True`;
- `expected_raw_size = width * height * 4`;
- `decoded_size = expected_raw_size`;
- an empty `error` field.

**Aggregate result:** 294,858 records, 4,173,747,760 decoded RGBA bytes (about 3.89 GiB), zero failed checks across 45 shards. The per-shard counts and decoded byte totals are in `Saidas/pxg_spr_full_validation_20261222.csv`.

The repository also contains a separate 500-capture decompression report: 500/500 captures decompressed successfully, with zero errors, and their raw RGBA output buffers are committed under `Saidas/pxg_sprite_correlate/decompressed/`.

**Important scope:** this milestone is a complete audit of the saved decompression reports, not a fresh re-inflation of all shard binaries during this session. The audit script verifies the stored results and their size/dimension consistency.

## KDAT scanner caveat

The raw u32 match count is intentionally broad: a field equal to a valid KIDX
value is only a candidate. The stronger evidence is a repeated 8-byte stride,
the valid KIDX-to-SPR mapping, and assignment to an object-pointer interval.
The adjacent 16-bit fields still need semantic validation against the native
reader before being written as final DAT offsets or pivots.

## Corrected: complete KDAT scan includes physical record zero

The KDAT u32 scan was rerun including **all 2,967 physical records** (5,701,864 record-data bytes). Correct totals:

- Raw u32 KIDX-valued hits: **658,272**
- Distinct KIDX indices in raw hits: **291,528**
- Occurrences in raw same-residue 8-byte runs (length 2+): **495,577**
- Object-assigned entries in runs of length 4+: **458,567**
- Object-assigned entries in runs of length 8+: **392,645**
- Distinct KIDX values participating in runs: **246,585**
- Objects with any 8-byte-stride run: **2,668**
- Objects with at least one run of four or more: **2,574**

Commit `feb26fe` refreshes both CSVs and the scan report to include record 0. This supersedes the earlier 2,966-record totals. The reproduction script reads the full JSONL file from its first line.

## Confirmed: full object-wide KDAT frame-group candidate scan

A corrected line-based read of the object-pointer map scanned all **2,967 KDAT object intervals**. The pointer-map strings column contains malformed quoting, so its first six numeric columns are parsed line-by-line.

The scan accepted **43,322 candidate blocks** across **1,710 objects**, containing **113,647 valid sprite KIDX references**. Of these, **7,606 blocks** have two or more references and account for **77,931 references**; the remaining 35,716 are singleton candidates and lower confidence. Every accepted reference maps to a valid sprite KIDX. No accepted group had width or height above one.

The seven fields match standard ThingType group cardinality in multiple categories:
- Pokemon object55: `animationPhases=15` gives 15 sprites.
- Bags object242: `patternX=4, patternY=4` gives 16; `6x6` gives 36.
- Object843 (`items/hoothootd`): `3x2` gives 6; `4x2` gives 8; `3x3` gives 9.
- Event object2385: `layers=2, patternX=4, animationPhases=3` gives 24.

The committed multi-reference manifest is `Saidas/pxg_kdat_frame_group_manifest_multi_20261222.csv`; the per-object summary is `Saidas/pxg_kdat_frame_group_object_summary_20261222.csv`. Reproduction: `py pxg_scan_kdat_frame_groups.py`.

**Boundary:** singleton candidates are weaker; wrapper bytes before `FF FF`, object attributes/category mapping, animation payloads and X/Y semantics remain unresolved. The optional realSize branch has not yet been validated.

## Confirmed: expanded KDAT sprite-reference layouts and object links

A scan of all 2,966 physical KDAT records (5,701,318 bytes) against the 291,937
valid sprite-KIDX indices found 658,251 raw u32-valued occurrences, with
291,517 distinct KIDX values. Restricting to repeated same-residue 8-byte
strides yields 495,557 occurrences in runs of at least two entries. After
assigning each occurrence to its KDAT object using the nearest preceding
absolute object-pointer offset, 458,547 entries remain in runs of at least
four, across 2,574 objects; 392,625 entries are in runs of at least eight.

Observed arrangements include:
- `u16 X | u24 KIDX | u8 flags | u16 Y` (previously identified);
- `u32 KIDX | u16 | u16`;
- `u16 | u16 | u32 KIDX`.

The full scan script is `pxg_scan_kdat_u32_sprite_refs.py`. Summaries:
`Saidas/pxg_kdat_u32_ref_object_summary_20261222.csv` and
`Saidas/pxg_kdat_u32_ref_record_summary_20261222.csv`.

The 19 byte-tested native capture examples were cross-linked through exact
SPR parent records and KIDX values to KDAT objects: **16/19 have at least one
object link**. See `Saidas/pxg_native_capture_kdat_links_20261222.csv`.
Examples include object 55 (Pokemon), object 242 (Bags), object 843
(items/hoothootd), object 2385 (natal2019/halloweenEvent), and objects
169/170 (items/gazerd / items/jumpfishd).

## Confirmed: exact native-capture matching disambiguates repeated size candidates

Two direct byte-for-byte tests resolve ambiguous size-based joins:

- Capture 136442 (508 bytes): three candidates; only shard 11, outer record 6177 matches all bytes. The other candidates differ in 502 and 503 byte positions.
- Capture 137170 (684 bytes): two candidates; only shard 11, outer record 6905 matches all bytes. The alternative differs in 676 byte positions.

The automated all-500 comparison is implemented in pxg_match_native_captures_exact.py. It compares each complete *_after.bin zlib stream against candidate payloads at header_offset + 8, across all 45 shards, and verifies saved RGBA outputs by length and SHA256. Its output is Saidas/pxg_native_capture_exact_matches_20261222.csv.

The all-500 comparison has not yet been run in this environment; the two cases above were directly checked and confirmed.

## Confirmed: 500 native capture candidates across all 45 shards

On 2026-12-22, all 500 rows in `Saidas/pxg_sprite_correlate/decompression_report.json` were joined against every record in the 45 per-shard SPR reports, keyed by compressed size and decoded RGBA byte count.

- 500/500 captures have at least one size-pair candidate.
- 227 captures have exactly one candidate parent record.
- 419 captures have a candidate set whose dimensions all agree.
- 273 captures have more than one candidate parent record; these are size-based matches and must be disambiguated by exact source-buffer bytes.
- 0 captures have no size-pair candidate.

Full output: `Saidas/pxg_native_capture_candidate_locations_20261222.csv`. Method and limitation: `Saidas/pxg_native_capture_candidate_locations_20261222.md`. Reproduce with `py pxg_match_native_captures_to_shards.py`.

This is not a byte-for-byte match for all 500 captures. The 20 previously confirmed exact matches remain separate stronger evidence. See the report for details.

## Confirmed: exact native-buffer matches

A new reproducible manifest is committed at:

- `Saidas/pxg_native_spr_exact_matches_20261222.csv`
- Verification script: `pxg_verify_native_spr_matches.py`

The manifest contains 20 byte-exact matches between captured native buffers and payloads at the recorded offsets in decrypted SPR shards. The script rechecks the encoded header fields, payload bounds, length, and every payload byte. Run from the repository root:

```powershell
py pxg_verify_native_spr_matches.py
```

The 20 samples cover multiple shards, dimensions, and compressed sizes. For native ID 145360, the compared capture is the Salsa8 AFTER buffer; its 469 bytes match shard 13, record ordinal 2097, exactly. The corresponding KIDX row is 145375, demonstrating that the native parser ID and KIDX index are different identifiers.

The exact matches establish the decryption and record-location pipeline for these samples. They do **not** yet prove a universal arithmetic conversion between native IDs and KIDX indexes.

## Confirmed: KIDX references inside KDAT

A candidate 8-byte repeating structure was found in KDAT object segments:

- bytes +0..1: candidate u16 field X;
- bytes +2..4: candidate u24 KIDX sprite index;
- byte +5: zero in the strongest repeating runs (meaning not yet known);
- bytes +6..7: candidate u16 field Y.

The conservative scan reported 26,579 entries in 2,542 contiguous runs, with 9,809 distinct candidate KIDX indexes. The indexes fall in the sprite-reference section of KIDX. This is strong evidence for a sprite-reference structure, but the semantic meaning of X/Y and the precise rules for locating runs remain hypotheses.

Some entries refer to repeated sprite sequences and are consistent with animation/frame data. The index must be validated against the actual native lookup behavior before using this candidate parser to emit DAT definitions.

## Important corrections / pitfalls

1. Do not equate native `sprite_id` with `kidx_index`. Example: native ID 145360 corresponds to SPR shard 13 / ordinal 2097; KIDX index 145375 points inside that same compressed payload.
2. Do not assume one outer SPR record equals one KIDX sprite. A record can have zero, one, or multiple KIDX references.
3. Do not extract a KIDX offset as if it were a standalone zlib stream. It can land in the middle of a compressed payload; restart requires the inflater state and possibly dictionary/bit state.
4. Do not trust dimensions inferred from pixel area alone. Native dimensions are taken from the outer header; varying dimensions are real and may describe content canvas/bounds differently.
5. A successful Salsa8 decrypt is not by itself a completed standard Tibia SPR: the target expects a signature, sprite count, offset table, and run-length encoded pixel records.
6. The standard DAT object serializer still needs to be reconstructed from KDAT.

## Next technical steps

1. Extend the exact native-buffer cross-check beyond the 20 committed samples, especially the 535 captured source events. Use byte equality, not only (size,width,height) candidate tuples.
2. Recover the relationship between KIDX offsets and the inner compressed-stream representation. Determine whether KIDX offsets mark compressed substreams, boundaries, or locations consumed by a custom inflater/decoder.
3. Hook or statically reverse the native code after Salsa8 and at the decompression output boundary to capture exact decoded RGBA buffers for a representative set. Match these to KDAT references and object records.
4. Decode KDAT record/segment grammar, including attributes, sprite arrays, frame groups, dimensions, layers, and animation phases.
5. Build a canonical sprite inventory and a valid Redemption `.spr` writer (signature, u32 sprite count, offset table, transparency/color runs).
6. Build the matching Redemption `.dat` writer for version 1098, validate with OTClient's DAT/SPR loader, and only then mark the deliverables final.

## Checkpoint protocol for future sessions

At the start of a resumed session, read this file and the exact-match CSV before repeating analysis. After each meaningful confirmed discovery:

1. add or update the supporting script/data;
2. update this status file with the new evidence and remaining uncertainty;
3. commit the files to `main`;
4. verify the new commit and file paths before reporting success.

Do not promise background work. This checkpoint is written to the repository during the active session.


## Corrected: KDAT frame-group inventory excludes unresolved pointer

The earlier frame-group scanner had two reproducibility issues: its Python byte literal for `FF FF` was over-escaped, and its pointer reader included KIDX object pointer 2 (decoded offset 4) despite that row having no mapped KDAT physical record. The scanner has been corrected to use only mapped object pointers and compare the actual two bytes `0xFF 0xFF`.

The corrected full scan covers **2,966 mapped KDAT object intervals** and **2,967 physical records** over an absolute KDAT span of **5,702,099 bytes**. It accepts **43,321 frame-group candidates** with **113,646 sprite-reference entries**, including **7,606 multi-reference blocks** containing **77,931 entries**, plus **35,715 singleton candidates**. These candidates occur in **1,709 objects**. All accepted u32 references resolve to valid sprite KIDX indices. No accepted group has width or height above 1; the optional realSize branch therefore remains unvalidated.

The reproducible script is `pxg_scan_kdat_frame_groups.py`. It writes a full group manifest locally and the committed multi-reference manifest:
`Saidas/pxg_kdat_frame_group_manifest_multi_20261222.csv`, as well as the per-object summary and report. The gap report `Saidas/pxg_kdat_frame_group_gap_analysis_20261222.md` records that the bytes between groups are variable-length, not a fixed wrapper. They include short numeric fields, nested markers and length-prefixed strings. The attribute grammar and fields A/B are still not decoded into Redemption attributes.


## Confirmed: KDAT tagged length-prefixed text fields

A full scan of the 2,966 mapped object intervals found **7,465** category-like ASCII text records in a repeated structure:

`u16 tag 0x0090 | u16 category_code | u16 byte_length | ASCII bytes | NUL`

The length exactly matches the text bytes; the following byte is NUL. The same `0x0090` tag/code/length pattern appears across many different objects and physical records. The 18 high-frequency labels are summarized by code in `Saidas/pxg_kdat_tagged_string_summary_20261222.csv`; all occurrence offsets are in `Saidas/pxg_kdat_tagged_strings_20261222.csv`.

This is a confirmed serialized text-field layout, but the numeric category code is **not yet mapped to an OTClient attribute or a one-to-one category enum**. Some codes are shared by more than one label, for example `0x0018` appears with Toys/Bags and `0x0019` with Foods/Items/Books. The preceding 16-bit values (often `0x0011` or `0x0086`) also remain uninterpreted.

Reproduction: `py pxg_scan_kdat_tagged_strings.py`.


## Additional KDAT tagged-string context

For the 7,465 accepted `0x0090` text records, the immediately preceding u16 and the preceding u16 eight bytes back were cross-tabulated per label. The most common immediate predecessor values include `0x0011` and `0x0086`, but their meaning is not yet established. Full per-label/per-value counts are in `Saidas/pxg_kdat_tagged_string_prefix_context_20261222.csv`; summary in `Saidas/pxg_kdat_tagged_string_prefix_context_20261222.md`.


## Confirmed sample: KDAT frame-entry coordinates are in SPR bounds

Cross-checking `A/B` in `u32 KIDX | u16 A | u16 B` against the dimensions of the referenced SPR parent records gives **637/637 in-bounds pairs** across three objects:
- object 843 (`items/hoothootd`): 80 groups, 413 entries, 413/413 in bounds;
- object 2385 (`natal2019 / halloweenEvent`): 7 groups, 116 entries, 116/116 in bounds;
- object 242 (`Bags`): 9 groups, 108 entries, 108/108 in bounds.

In the 77,931 entries of the multi-reference manifest, both A and B are always in the range 0–31 (32 distinct values for each field). This is consistent with pixel offsets inside a 32×32 cell, but it does not establish the exact rendering convention. A/B also varies within groups as animation phases and pattern positions change, so it is not simply a fixed property of KIDX.

The full coordinate check is documented in `Saidas/pxg_kdat_sprite_coordinates_crosscheck_20261222.md`. The three-object sample does not cover all 77,931 references. It is only a historical bounds statistic; native `0x23E870` shows A/B are signed pixel-space destination offsets (A=X, B=Y), not source crop origins.


## New: A/B varies per reference with animation phases and pattern positions

A global analysis of the committed **7,606 multi-reference groups** (77,931 entries) found 43,385 distinct KIDX values. Of these, 42,871 keep one A/B pair across the manifest, while 514 have more than one pair. There are 436 group/KIDX combinations where the same KIDX has multiple A/B pairs inside one group, spanning 193 distinct groups. In 415/436 of these combinations the group has more than one animation phase; 93 are cases where animation phases are the only non-unit cardinality dimension. A further 21 combinations change A/B with animation_phases=1 but non-unit pattern/layer dimensions.

Example: object 28, group marker 1323 has width/height/layers/patternX/Y/Z all 1 and animation_phases=4, yet the same KIDX 171502 is stored across phases with A/B values `8,6; 9,6; 10,6; 9,6`. Other object 28 groups show the same pattern for KIDX 171527 and 171503. This supports interpreting A/B as per-reference pixel-space clipping/offset values associated with animation phases or pattern positions, rather than a fixed property of KIDX. The native blitter applies them to the valid copy rectangle; exact high-level convention remains unconfirmed.

Reproduction: `py pxg_analyze_kdat_sprite_ab.py`. Outputs:
- `Saidas/pxg_kdat_sprite_ab_per_kidx_20261222.csv`
- `Saidas/pxg_kdat_sprite_ab_variations_20261222.csv`
- `Saidas/pxg_kdat_sprite_ab_object_summary_20261222.csv`
- `Saidas/pxg_kdat_sprite_ab_semantics_20261222.md`



## Confirmed: global native SPR IDs follow concatenated shard order

On 2026-12-22, the 45 saved shard report counts were summed in shard order (`things0.spr` through `things44.spr`). The result is **294,858 outer records**. The 20 entries in `Saidas/pxg_native_spr_exact_matches_20261222.csv` were joined to this cumulative order using their shard and zero-based `record_ordinal`.

All **20/20 byte-exact native capture samples** satisfy:

`native_sprite_id = 1 + sum(records in all previous shards) + record_ordinal`

Thus, the native ID of each matched outer SPR record is one-based and follows the concatenated order of the 45 shards. Example: shard 13 begins at global ordinal 143,262; its record ordinal 2,097 maps to native ID 145,360.

Reproduction:

```powershell
py pxg_verify_native_spr_matches.py
py pxg_validate_spr_global_ids.py
```

Outputs:
- `Saidas/pxg_spr_global_id_mapping_20261222.csv`
- `Saidas/pxg_spr_global_id_mapping_20261222.md`
- `pxg_validate_spr_global_ids.py`

**Scope boundary:** this confirms the native ID of each matched outer SPR record for the 20 exact samples. It does not prove that every KIDX entry is a unique sprite ID, resolve KIDX aliases within a parent record, or explain the variable-size image crop/placement rule. It does not complete the `.spr` or `.dat` conversion.


## Correction: native SPR capture IDs are not a KIDX translation

The file `pxg_spr_global_id_mapping_20261222.csv` and script `pxg_validate_spr_global_ids.py` validate only a native capture ID against the concatenated outer-record order, for byte-exact capture payload matches. **They do not map KIDX indexes to native sprite IDs.**

A concrete counterexample was verified byte-for-byte:

- KIDX index `205691` in `Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv` points to shard 27, outer record ordinal `9842`, `delta_payload=211`.
- Native capture `Saidas/pxg_sprite_correlate/sprite_000128_id_205691_after.bin` matches the complete compressed payload of shard 27, outer record ordinal `9870`, header `0x1535175`, dimensions `16x17`, length `634`.
- Therefore the native capture ID and KIDX index share a number in this example but resolve to different outer records. Treating the KIDX index as the native sprite ID would be wrong.

The 500-capture exact matcher is `pxg_match_native_captures_exact.py`; its output `Saidas/pxg_native_capture_exact_matches_20261222.csv` has not yet been generated/committed. The current `Saidas/pxg_native_capture_candidate_locations_20261222.csv` uses size-pair candidates and is not byte-exact proof.

**Remaining blockers:** resolve KIDX interior-pointer semantics and native sprite/crop mapping; classify the surrounding KDAT attribute grammar and its mapping to Redemption attributes; then compile and test a complete 10.98 `.spr`/`.dat` pair.


## Native consumer confirmation: KDAT A/B are signed X/Y placement offsets in the frame canvas

An exploratory join of the 7,606 multi-reference frame groups (77,931 reference occurrences) against the 500 native capture IDs found 374 numeric-overlap occurrences across 257 distinct IDs. Of those, 312 occurrences across 216 distinct IDs had exactly one size-pair dimension candidate; all 312 fit inside a 32x32 cell at the KDAT A/B values. 132 end exactly at both right and bottom edges; 163 end at the right edge and 144 at the bottom edge.

This is compatible with A/B being top-left placement inside a transparent 32x32 canvas. Example object 843: numeric IDs 205694, 205695 and 205696 have (A,B)=(15,0),(17,0),(19,0) and candidate dimensions 17x16, 15x16 and 13x12, so A+width=32 in each case. Only 205694 has an independent byte-exact outer-record match; the other dimensions are size-pair candidates.

**This remains a hypothesis, not a converter rule.** The analysis joins numeric KIDX values to native capture IDs, an equivalence not yet established. KIDX 205691 and native capture 205691 resolve to different outer records. Pixel-level validation of the correct KIDX target and its 32x32 crop is still required.

Reproduction script: `pxg_analyze_kdat_frame_offsets.py`.
Output: `Saidas/pxg_kdat_frame_xy_32_canvas_crosscheck_20261222.csv`.


## Historical exploratory case study: logical KDAT object 843 (superseded by corrected physical export)

The earlier contiguous-range scanner reported 80 candidate FF FF blocks and 413 candidate references for object 843. That scan predates the later physical-boundary filtering and accepted-group validation; its candidate markers must not be treated as the current physical group count.

The corrected physical export now reports **3 accepted groups and 18 accepted references** for `kidx_object_index=843`, with `kdat_record_index=842`. The logical object still spans absolute KDAT range `[1677066,1681804)` (4,738 bytes) and crosses physical records 842, 843 and 844.

Use `Saidas/pxg_kdat_group_id_range_collision_audit_20261223.md` and the latest `pxg_kdat_physical_groups_20261223.csv` / `pxg_kdat_physical_refs_20261223.csv` as the current evidence. Preserve the distinction between logical object index and physical record index. The old 80/413 candidate totals are historical and superseded.

## Project continuity rule

Every relevant reverse-engineering discovery must be recorded in this file (`Saidas/REVERSE_ENGINEERING_STATUS.md`) during the same work session. Each entry should include:

- the concrete finding and its evidence (file paths, offsets, byte comparisons, counts, or hashes where available);
- whether the result is confirmed, strongly supported, exploratory, or unresolved;
- the scope and limitations, including assumptions that must not be used as converter rules yet;
- a reproducible script or command and the generated artifact paths;
- the next unresolved step for `.spr` and `.dat` generation.

Do not leave relevant progress only in chat messages or tool output. Update this checkpoint in GitHub before ending the session, so the next session can resume without relying on conversation history.

## Confirmed: native SPR IDs and KIDX indices are separate namespaces

A reproducible parent-record audit compared all 19 rows in Saidas/pxg_native_capture_kdat_links_20261222.csv with the full KIDX-to-SPR map:

- **16/19** are confirmed numeric collisions: every linked KIDX reference resolves to the native capture's actual outer SPR parent record, while the KIDX entry with the same numeric value resolves to a different parent record.
- **3/19** have no associated KIDX reference in the current link manifest and remain unclassified by this test.

Example: native capture ID 205691 is in shard 27 / outer record ordinal 9870. Its linked KIDX entries 205719 and 205720 both resolve to that record. KIDX index 205691 instead resolves to shard 27 / ordinal 9842, at payload delta 211 in a 49x43 parent record. Native ID 205694 shows the same pattern: capture parent 27/9873; linked KIDX refs 205722/205723 resolve there, but KIDX 205694 resolves to parent 27/9844.

This establishes that **native sprite IDs and KIDX indices are distinct identifier spaces**; number equality is not a valid bridge. It does not establish a universal arithmetic conversion. KDAT frame-group entries must be treated as KIDX references.

Reproduction: py pxg_audit_native_id_vs_kidx.py. Outputs:
- Saidas/pxg_native_id_kidx_collision_audit_20261222.csv
- Saidas/pxg_native_id_kidx_collision_audit_20261222.md

Boundary cross-check for object 843: the terminal FF FF at object-relative offset 4724 is not accepted because the computed reference end exceeds object_end; pxg_scan_kdat_frame_groups.py explicitly rejects such a candidate. The current scanner does not include this incomplete trailing marker in its group manifest. This is a verified rejection, not a scanner bug.

Limitations: 19 linked capture examples only; the all-500 exact-byte bridge is still incomplete. This namespace audit does not decode the KIDX intra-parent stream format and does not produce final SPR or DAT files.

## Inventory builder corrected to avoid native-ID/KIDX numeric joins

The prior pxg_build_500_sprite_inventory.py keyed the KIDX map directly with each native capture sprite_id. The 16/19 confirmed collision audit above proves that this is not a valid ID bridge and could attach an unrelated KIDX record to a capture.

The builder has been replaced. It now resolves KIDX records only through explicit KIDX references in pxg_native_capture_kdat_links_20261222.csv. Size-pair search results remain labelled as candidates, not exact matches. The new inventory is Saidas/pxg_500_sprite_inventory_safe_20261222.csv, with methodology in Saidas/pxg_500_sprite_inventory_safe_20261222.md.

Current manifest coverage: 500 capture rows, 19 parent-link rows, 16 rows with explicit KIDX references, 16 whose complete linked KIDX set resolves to the linked parent. The remaining rows are not assumed to be absent from the asset files.

Reproduce with py pxg_build_500_sprite_inventory.py. The script deliberately never calls mapping.get(native_sprite_id).
## KIDX deltas are inside continuous DEFLATE streams, not standalone zlib starts

Five KIDX references were tested against their parent outer payload bytes. Three distinct parents (shard 27 ordinals 9842, 9870, 9873) each decompress as a complete single zlib stream to width × height × 4 bytes. A low-level libz Z_BLOCK test found one DEFLATE block per parent. KIDX deltas 211, 29, 411, 35 and 416 all fall inside those blocks; the suffix from each delta is not a standalone zlib stream.

With the inflater started at payload byte zero, prefix output lengths at those KIDX offsets are respectively 817, 0, 501, 0 and 580 bytes. The 817- and 501-byte positions are not multiples of four, so KIDX deltas cannot be treated as raw RGBA byte offsets or as starts of independent compressed sprites.

Reproduction script: py pxg_audit_kidx_intra_deflate_offsets.py. Sample evidence: Saidas/pxg_kidx_intra_deflate_offset_samples_20261222.csv. Full manifest-driven audit output: Saidas/pxg_kidx_intra_deflate_offset_audit_20261222.csv.

Interpretation remains unresolved: the client must use some additional knowledge/state to resolve interior compressed positions, or KIDX carries another meaning than a direct substream start. Do not build the SPR converter by decompressing each KIDX suffix independently or slicing the RGBA array at the measured prefix output length.
## Native post-transform decompression call identified (runtime capture pending)

Disassembly file Saidas/pxg_disasm_sprite_iv_20261220_165524.jsonl covers parser entry RVA 0x29C9F0. In its sprite payload path:
- the native stream transform is called at RVA 0x29CBC9 (target module RVA 0x4BA2D0; IV init at RVA 0x4BA2B0);
- immediately afterward, the parser computes width * height * 4 and stores that as the expected output length;
- the next call is to module RVA 0x8093B0 (call site RVA 0x29CBF1, return address RVA 0x29CBF6).

At this call site, RCX is loaded from [r12+0x18], RDX points to the local output-length value, R8 is loaded from a global pointer and R9D from a global 32-bit value. This resembles an uncompress-style call (destination, destination length pointer, source, source length), but the callee signature is not yet confirmed. Do not label it zlib uncompress until a live capture proves the argument interpretation and status.

Added pxg_decompress_capture.py. It attaches to parser RVA 0x29C9F0 and candidate decompressor RVA 0x8093B0, associates calls with parser argument 2 (native sprite ID, matching the existing log values 145360..145363), saves candidate input/output buffers, records args/return status/output length, and disassembles the callee entry. Method note: Saidas/pxg_native_decompressor_hook_20261222.md.

Run on the PXG PC while the client is open: py pxg_decompress_capture.py --process pxgme.exe. The next required evidence is a successful call where output length equals width * height * 4 and input bytes match the stream produced by the existing transform capture. This runtime step cannot be completed from static GitHub files alone.

Current status: this identifies the native post-transform decode call, but does not yet resolve how interior KIDX deltas map to atlas regions and does not generate final `.spr` or `.dat` files.
## Four additional byte-exact native capture -> outer SPR matches

Direct byte comparison against the actual decrypted shard payloads confirms all four first captures:

- native 145360 -> shard 13 / ordinal 2097 / header 0x156F4A9 / 17x19 / 469 bytes;
- native 145361 -> shard 13 / ordinal 2098 / header 0x156F686 / 38x44 / 1666 bytes;
- native 145362 -> shard 13 / ordinal 2099 / header 0x156FD10 / 52x68 / 2940 bytes;
- native 145363 -> shard 13 / ordinal 2100 / header 0x1570894 / 54x71 / 2725 bytes.

For native 145363, the second size-pair candidate shard18/ordinal472/header0x27ABB3 is rejected by byte comparison (first mismatch at byte 4).

Parent-to-KIDX map: 13:2097 has KIDX 145375 at delta440; 13:2099 has KIDX 145376 and 145377 at deltas231 and2915; 13:2098 and 13:2100 have no KIDX rows in the current mapping. The numeric-equality KIDX rows instead point to 13:2082, 13:2083, 13:2084 and 13:2086 respectively. This independently confirms that native sprite IDs and KIDX indices are separate namespaces.

Evidence and sample rows: Saidas/pxg_native_exact_match_sample_20261222.md and .csv. The full 500-capture matcher already exists as pxg_match_native_captures_exact.py but its output CSV has not yet been generated.
## Exact 500-capture matcher now exports parent-based KIDX links

Updated pxg_match_native_captures_exact.py so a byte-exact match to an outer SPR payload is joined to KIDX rows only by exact (shard, ordinal) parent identity. It never joins by native_sprite_id == kidx_index. New output fields include kidx_parent_entry_count, kidx_indices_by_parent, kidx_deltas_by_parent, kidx_parent_links and kidx_parent_link_status.

Updated pxg_verify_native_spr_matches.py to consume that output, independently validate each header, compare full compressed bytes, zlib-inflate to width*height*4, and recompute KIDX parent links.

Run locally from the full repository checkout:
- py pxg_match_native_captures_exact.py
- py pxg_verify_native_spr_matches.py

Documentation: Saidas/pxg_native_exact_matcher_parent_kidx_bridge_20261222.md.

The 500-capture run has not yet been executed from the user's complete local checkout. Four independent matches are already byte-exact: 145360->13:2097 (KIDX145375@440), 145361->13:2098 (no KIDX row), 145362->13:2099 (KIDX145376@231 and 145377@2915), 145363->13:2100 (no KIDX row). The alternative parent for 145363 in shard18/record472 is rejected by a byte mismatch at offset4.

This bridge identifies KIDX entries sharing a parent; it still does not explain how interior DEFLATE offsets become sprite regions, and it does not yet produce final SPR/DAT files.
## Global KIDX pointer range audit

The full KIDX mapping has 291,937 MATCH entries grouped over 219,922 outer SPR parent records. Multiplicity: 148,306 parents have one KIDX index; 71,243 have two; 348 have three; 24 have four; and one has five. There are 71,616 parents with more than one KIDX index.

Relative to each outer record's payload start, 291,298 KIDX pointers are inside compressed payload bytes, 639 are inside the 8-byte outer header (deltas -8..-1), and zero are outside the parent range. Delta zero occurs 75 times. All 639 negative deltas are within the header, not before the record. Maximum multiplicity example: shard27/ordinal8738 has KIDX 204585, 204586, 204587, 204589 and 204590.

Added pxg_audit_kidx_pointer_ranges.py and Saidas/pxg_kidx_pointer_range_audit_20261222.md. The script groups and classifies each pointer by parent and writes Saidas/pxg_kidx_parent_pointer_ranges_20261222.csv.

The exact native capture matcher now adds columns for the number and IDs of KIDX entries inside the payload, inside the header, or outside the parent interval. The verifier recomputes those classifications. This is important because same-parent association alone does not mean the KIDX offset points to compressed sprite data; header pointers must be treated separately.

Reminder: even the 291,298 in-payload pointers are not proven sprite starts. Five sample deltas lie inside a continuous DEFLATE block and their suffixes are not standalone zlib streams.
## Flattened KDAT-to-KIDX reference usage committed

Reconstructed the full 5,702,099-byte KDAT image from the 2,967 physical record dump entries, followed all 2,966 object pointer intervals, and applied the accepted FF FF group grammar. This produced 43,321 accepted groups and 113,646 individual reference rows across 1,709 KDAT objects.

74,607 distinct KIDX indices occur in accepted groups; 217,330 mapped KIDX indices are not seen in these accepted groups. This is NOT proof that they are unused: other KDAT structures may reference them. The flattened table records object index/label, group descriptor, KDAT byte offset, KIDX ID, its A/B fields, mapped SPR parent, delta and pointer range.

Files: Saidas/pxg_kdat_kidx_reference_usage_part01.csv through part06.csv plus Saidas/pxg_kdat_kidx_reference_usage_20261222.md.

Specific object 838 check: 50 accepted groups and 52 refs (49 single groups, one multi group of three). Parent 27:8738 has five KIDX indices in the global map, but only 204585 and 204586 are accepted references in object 838 (deltas151 and120). Apparent raw u32 values 204587, 204589 and 204590 overlap the last descriptor byte of rejected FF FF candidates with phase values43,45,46; they are not accepted group references. This demonstrates why scanning raw u32 occurrences alone is not enough.
## Flattened reference exporter made reproducible

Added pxg_export_kdat_kidx_reference_usage.py. From the repository root run: py pxg_export_kdat_kidx_reference_usage.py. It reconstructs KDAT from the 2,967 physical record JSONL entries, reads the 2,966 mapped object intervals, validates the FF FF group descriptor/cardinality and every KIDX reference, then writes the six numbered CSV parts and refreshes the summary report. Expected baseline counts are 43,321 groups, 113,646 refs, 1,709 objects and 74,607 unique KIDX indices used.

The split output parts are already committed as Saidas/pxg_kdat_kidx_reference_usage_part01.csv through part06.csv. The exporter deliberately classifies the mapped parent pointer range; this does not infer that an in-payload delta is a standalone sprite boundary.
## KDAT per-reference fields A/B are strictly bounded to 0..31

Aggregated all six committed flattened-reference CSV parts (113,646 accepted KDAT reference rows across 1,709 objects):
- field_a minimum/maximum: 0..31; no out-of-range row;
- field_b minimum/maximum: 0..31; no out-of-range row;
- 676 distinct (A,B) pairs observed;
- 46,861 rows have (0,0); 46,577 have both fields nonzero; 20,208 have exactly one zero;
- 35,715 rows belong to single-reference groups; 77,931 to multi-reference groups.

Most frequent pairs begin (0,0)=46,861; (9,9)=3,869; (1,1)=2,553; (1,0)=2,472; (0,1)=2,209; (2,2)=1,607. This is consistent with two 5-bit-limited pixel-space destination offsets. The native consumer establishes A as X and B as Y in its U32 A/B tuple; do not label them as source crop origins or pivots.

Important counterexample to using outer parent dimensions as the crop size: object 838 references KIDX 204585 and 204586 in parent shard27/ordinal8738 (5x32) with fields (0,20) and (20,0). The A/B pair is a destination placement offset while the outer parent dimensions describe the source buffer; native blitter clipping determines the visible intersection. Do not enforce A+parent_width <=32 or B+parent_height <=32 as a source-origin rule.

Committed analysis artifacts:
- pxg_analyze_kdat_frame_ab_fields.py
- Saidas/pxg_kdat_frame_ab_field_analysis_20261222.md
- Saidas/pxg_kdat_frame_ab_pair_frequency_20261222.csv (676 pairs)
- Saidas/pxg_kdat_frame_ab_value_histogram_20261222.csv (32 values)
- Saidas/pxg_kdat_frame_ab_samples_20261222.csv (all accepted rows for objects 838 and 843).

Object 838 has 50 accepted groups / 52 references (49 single groups, one 3-reference group); object 843 has 413 accepted references. This analysis uses only structurally accepted group records, not raw four-byte occurrences.
## Accepted KDAT group references into SPR outer headers

Filtering the six flattened reference parts shows 286 accepted reference rows (225 distinct KIDX indices, across 123 KDAT objects) whose mapped absolute offsets fall inside the 8-byte outer SPR header. These are 0.252% of the 113,646 accepted KDAT reference rows. Their deltas span every header byte from -8 through -1. The full KIDX map contains 639 distinct header pointers, so 414 of those KIDX indices are absent from the accepted frame-group manifest.

These are not malformed KDAT group rows: they pass the strict group cardinality validation and resolve to KIDX indices in the map. But their mapped offset is not a zlib payload byte. Preserve OUTER_HEADER as its own class. Do not pass a negative delta to zlib or silently drop the KIDX reference. Exact native handling remains unknown.

Artifacts: Saidas/pxg_kdat_outer_header_reference_rows_20261222.csv (all 286 rows) and Saidas/pxg_kdat_outer_header_reference_analysis_20261222.md.
## Two accepted KDAT reference layouts share KIDX values and often transpose A/B

Cross-joined the validated 26,579-row u24 reference manifest (9,809 distinct KIDX across 597 objects) with the 113,646-row FF FF group manifest (74,607 distinct KIDX across 1,709 objects).

- KIDX indices present in both layouts: 2,609.
- Combined distinct KIDX coverage: 81,807 / 291,937 mapped sprite KIDX entries.
- The u24 pattern adds 7,200 unique KIDX indices not present in accepted FF FF groups.
- 210,130 mapped KIDX indices are still absent from both currently validated layouts; this is not proof they are unused.

For shared KIDX IDs, 1,409 are REVERSED_ONLY, 1,144 have both same-order and reversed pairs across uses, zero are SAME_ONLY, and 56 have neither. Thus a transposed A/B pair appears for 2,553/2,609 (97.85%) of overlapping IDs. Examples: KIDX39243 uses u24 (12,14) vs group (14,12); KIDX167909 uses (1,4) vs (4,1); KIDX166325 uses (5,4) vs (4,5); KIDX171536 uses (2,3) vs (3,2).

This strongly supports that the two KDAT layouts store related A/B metadata in opposite order for many shared KIDX references. It does not prove these are all coordinates or that one global pair applies to every usage. The u24 layout's A/B values range 1..64; FF FF group values range 0..31. Keep raw fields and layout-specific order in the eventual parser until native code/pixel reconstruction confirms semantics.

Artifacts: pxg_compare_kdat_reference_layouts.py, Saidas/pxg_kdat_reference_layout_overlap_20261222.csv and Saidas/pxg_kdat_reference_layout_comparison_20261222.md.
## Cross-check of proposed third 8-byte layout (u16 | u16 | u32 KIDX)

The raw KDAT u32 scan finds 35,310 object-local runs of 4+ valid KIDX-valued dwords at 8-byte stride, containing 460,502 candidate entries when scanning reconstructed object intervals continuously. A stride run alone cannot tell whether KIDX is at row offset 0 or +4.

Compared the two u16 values immediately before and after each KIDX hit against known A/B pairs for that same KIDX from the validated u24 and multi-reference FF FF layouts. The known-pair map covers 50,588 distinct KIDX indices. Of 35,310 candidate runs, 22,975 have no comparable known pair; among the remaining 12,335, 6,914 runs favor the pair after KIDX, 5,376 tie, and only 45 favor the pair before KIDX.

This does not support a broad third u16/u16/u32 KIDX layout. The cross-check favors the already-observed u32 KIDX followed by two u16 fields in many comparable runs. The 45 before-better runs remain isolated candidates and may be special cases or false positives; they need native-reader validation before promotion.

Artifacts: pxg_audit_kdat_u32_run_field_order.py, Saidas/pxg_kdat_u32_run_field_order_candidates_20261222.csv, Saidas/pxg_kdat_u32_run_field_order_audit_20261222.md. This is a field-order cross-check, not a complete parser for all raw u32 runs.
## Correction: KDAT 0x0090 post-tag u16 is length-derived, not a category ID

All 7,465 accepted tagged-string records were rechecked. The u16 immediately after tag 0x0090 equals text_length + 20 in 7,465/7,465 rows. Values 24..30 correspond exactly to string byte lengths 4..10; the same value is shared by different labels (e.g. Bags/Toys=24; Foods/Items/Books=25). The earlier field name category_code was misleading and must not be mapped as a Redemption category ID.

The category-like value is the ASCII label itself. The preceding eight bytes are diagnostic context only: object 6 has a Utilities record preceded by 74 65 6d 2e 90 00 1d 00, where 74 65 6d 2e is ASCII tem. from the previous text; these bytes cannot universally be interpreted as two u16 attributes.

Corrected artifacts: pxg_audit_kdat_tagged_string_post_tag_field.py, Saidas/pxg_kdat_tagged_string_fields_corrected_20261222.csv, Saidas/pxg_kdat_tagged_string_field_audit_20261222.md. The old report Saidas/pxg_kdat_tagged_strings_20261222.md was updated to mark the previous naming as superseded.
## Trace v3 isolates 1,013 sprite-parser transform calls

Reviewed Saidas/pxg_kdat_trace_v3_20261220_003950/metadata.jsonl. The trace contains 2,529 transform calls split by caller RVA:
- 1,013 calls from the sprite parser at RVA 0x29CBCE;
- 1,508 generic asset-loader calls at RVA 0x4B8BE6;
- 8 other calls from RVA 0x4B8E76.

Parser-origin compressed lengths range 47..6,952 bytes (median759; 555 distinct). Compared with 500 native captured `after.bin` records: 496 sizes occur at least once in the parser-origin trace; 4 capture sizes do not; 210 captures have multiple same-size trace candidates (up to16); deterministic longest common ordered size subsequence is 474/500.

The first four parser-origin trace calls are 469,1666,2940,2725 bytes, matching the first four native capture sizes for IDs145360–145363. Those native captures were already independently byte-exact matched to shard13 records2097–2100. However, trace v3 does not save full transform_before/after buffers for any of the 1,013 parser-origin sprite calls; the 3,016 transform binaries belong to the 1,508 generic asset-loader calls. The 128-byte intermediate_arg1 snapshots are reader object context and are not a substitute for the full sprite payload.

Conclusion: trace v3 confirms parser call classification and compressed sizes, but the ordered size sequence and repeated lengths cannot safely identify all sprite IDs. Need fresh runtime capture that saves the input/output buffer at the parser/decompressor with native sprite ID association. `pxg_decompress_capture.py` is the currently committed local Frida collector; runtime capture still needs to be executed on the PXG PC.

Artifacts: pxg_audit_trace_v3_sprite_parser_calls.py, Saidas/pxg_trace_v3_native_capture_size_candidates_20261222.csv, Saidas/pxg_trace_v3_sprite_parser_call_audit_20261222.md.
## Frida collector expanded to capture parser-origin sprite transform bytes

Updated pxg_decompress_capture.py to attach three stages with a per-invocation parserCallId:
- parser RVA 0x29C9F0 obtains the native sprite ID from argument 2;
- transform RVA 0x4BA2D0 captures its buffer (arg1, length arg2) before and after transformation, but only while a parser call is active;
- candidate decoder RVA 0x8093B0 captures input and output buffers, status, length and destination capacity, also only while a parser call is active.

Transform and decompressor events both include parserCallId, so repeated loads of the same native ID remain separable. Binary filenames also include parserCallId, sprite ID and the transform/decompress sequence ID.

Run on the PXG PC with `py pxg_decompress_capture.py --process pxgme.exe`. Detailed field and validation instructions: Saidas/pxg_native_decompressor_hook_20261222.md.

Trace_v3 had 1,013 parser-origin transform calls but did not save their transform bytes; it saved the generic asset-loader buffers instead. This collector specifically closes that data gap. Runtime output is still pending; no final SPR/DAT has been produced.
## Runtime capture now has validator and exact SPR parent matcher

Added two local post-processors for the expanded Frida collector:
- pxg_validate_native_sprite_capture.py groups by parserCallId, byte-compares transform-after against decoder-input, independently zlib-inflates the decoder input, and compares with the native decoder output. It records destination capacity, actual output length and status.
- pxg_match_parser_capture_to_spr.py reads the validator CSV, compares each captured transform-after buffer against complete payloads in all 45 decrypted SPR shards byte-for-byte, validates the outer header and RGBA size, then attaches KIDX entries by exact (shard, ordinal) parent. It never joins native sprite ID to KIDX numeric value and separates header pointers from payload pointers.

Local procedure documented in Saidas/pxg_native_decompressor_hook_20261222.md:
1. py pxg_decompress_capture.py --process pxgme.exe
2. py pxg_validate_native_sprite_capture.py --capture-dir <printed capture folder>
3. py pxg_match_parser_capture_to_spr.py --capture-dir <same capture folder>

Expected first validator success status is TRANSFORM_INPUT_AND_ZLIB_OUTPUT_VERIFIED, requiring transform-after == decoder-input byte-for-byte, full standalone zlib stream, and zlib output == native decoder output byte-for-byte. Do not assume the 0x8093B0 candidate is zlib until that test succeeds repeatedly.

Both post-processors are committed but have not yet run on a fresh live capture because the runtime is on the user's PXG PC. Their outputs must be committed back under Saidas after running. No final .spr or .dat exists yet.
## Runtime validation tightened

Updated pxg_validate_native_sprite_capture.py so a full decoder pass now also requires native return status 0, recorded output length equal to destination capacity, and saved output-file size equal to the recorded output length. A parserCallId is not marked TRANSFORM_INPUT_AND_ZLIB_OUTPUT_VERIFIED on byte equality alone if decoder status/capacity checks fail.

Updated pxg_match_parser_capture_to_spr.py to independently reverse the 8-byte outer header fields (width/height XOR 0xFACE, compressed-size XOR 0xBABACA11) and compare those values with the shard report before checking complete compressed payload byte equality. It also checks the captured zlib output size against width*height*4, then attaches KIDX rows only by exact parent shard/ordinal.

Both stricter versions are committed. Live capture is still pending; the scripts and documentation are ready for execution on the PXG PC. No final SPR/DAT artifacts have been produced.
## Salsa20/8-shaped stream state audited across 200 native parser calls

Inspected `Saidas/pxg_sprite_salsa_state_capture/sprite_state_20261220_163430.jsonl` (200 BEFORE/AFTER pairs):
- all 200 states use 8 rounds;
- all 200 use nonce word 0 = 0xDEADBEEF;
- all 200 use nonce word 1 = compressed_length XOR 0xBABACA11;
- all 200 start block counter words 8/9 at zero and finish at counter low = ceil(compressed_length/64), counter high = 0;
- the captured 256-bit key words and Salsa sigma constants are identical across all 200.

The captured Salsa state key words (little-endian u32 order) are `e15570f8 972c2283 139b53f2 fda4981e 50a70846 8306f895 ea91f9c8 99450906`.

Standard Salsa20/8 block replay was tested against complete transform outputs for native sprite IDs 145360, 145361, 145362 and 145363. It matches the interior bytes exactly in all four samples, for a total of 7,560 exact bytes. The initial `length mod 64` bytes are not reproduced by the standard Salsa stream; the final `length mod 64` bytes are byte-for-byte unchanged from the input. Therefore the evidence supports a Salsa20/8-compatible interior core, but the complete PXG transform at RVA 0x4BA2D0 is not recovered.

Reproducible artifacts: `pxg_audit_salsa8_state_capture.py`, `Saidas/pxg_salsa8_state_capture_audit_20261222.csv`, `Saidas/pxg_salsa8_transform_partial_replay_20261222.csv`, and `Saidas/pxg_salsa8_state_capture_audit_20261222.md`. Do not use the partial replay as a complete decryptor.

## Native collector now captures IV initialization and all parser arguments

Updated `pxg_decompress_capture.py` to hook IV/state initializer RVA 0x4BA2B0. The event stores its two pointer arguments, the 8-byte seed, state bytes before/after initialization, and caller registers R8/RSI/R15/R10. The collector disassembles this function at attach time.

`PARSER_ENTER` now records parser args 0..7. Static parser disassembly shows stack args 7 and 8 are used to get the stream reader and a flag/branch value. This should help identify KDAT stream cursor operations and clarify the unresolved prefix path.

Runtime still requires execution on the PXG PC. No final .spr or .dat has been produced.
## Collector now snapshots live transform state on both sides of 0x4BA2D0

Latest pxg_decompress_capture.py commit adds `stateBeforeHex` and `stateAfterHex` (80 bytes each) to SPRITE_TRANSFORM_ENTER/LEAVE, attached to the same parserCallId as the input/output buffers. It extends the IV-init function dump at 0x4BA2B0 to 180 instructions and the transform dump at 0x4BA2D0 to 512 instructions.

This should expose whether the unexplained leading partial-prefix path changes the state or calls a helper. Runtime capture is still pending; no complete transform implementation or final .spr/.dat has been produced.
## 200-call first-block audit confirms the Salsa20/8 interior alignment and zlib prefix

Extended the state-capture analysis to the first 64 logical bytes of all 200 paired BEFORE/AFTER sprite captures. The check ignores preview bytes past the logical buffer length; this is necessary for three samples shorter than 64 bytes.

- 200/200 output buffers start with zlib header bytes `78 01`.
- For the 197 calls with a nonempty region after the length remainder, every byte from `remainder_mod_64` through `min(length,64)-1` equals input XOR standard Salsa20/8 block 0 exactly.
- 6,245 valid first-block interior bytes checked; zero mismatches.
- Three captures are shorter than 64 bytes and have no interior after the prefix, so they contribute no interior bytes.
- The leading prefix regions total 6,517 bytes; 6,342 differ from standard Salsa20/8 output. The 25 bytes that remain equal to source are reported separately; do not call the whole prefix encrypted by Salsa20/8.

This strengthens the conclusion: the Salsa20/8-compatible stream begins at byte offset `length % 64` in the first block, while the leading region has a separate treatment that produces a zlib-compatible `78 01` header. The audit does not identify the prefix algorithm or prove the remaining blocks for all 200 calls. Four separate full-buffer examples still show exact Salsa20/8 output through their complete interior and unchanged trailing remainder.

Artifacts: `pxg_audit_salsa8_first64_200.py`, `Saidas/pxg_salsa8_first64_200_call_audit_20261222.csv`, `Saidas/pxg_salsa8_first64_200_call_audit_20261222.md`. The script's zlib-header check and report line endings were corrected; the committed CSV/report were regenerated with the corrected Salsa20/8 core.
## IV initializer register mapping confirmed on four byte-exact native SPR samples

Parsed five `IV_INIT_ENTRY` events from `Saidas/pxg_sprite_transform_capture.txt` (four unique native sprite IDs; 145363 was captured twice) and cross-checked against `decompression_report.json` and SPR shard13 outer records 2097–2100:
- R8 = compressed input length (469, 1666, 2940, 2725);
- R15 = outer SPR width (17, 38, 52, 54);
- RSI = outer SPR height (19, 44, 68, 71);
- R10 = R8 XOR 0xBABACA11;
- IV bytes = little-endian 0xDEADBEEF followed by little-endian R10;
- native RGBA output size = width * height * 4 (1292, 6688, 14144, 15336).

All six checks pass 5/5 IV_INIT_ENTRY events. These four native IDs are already independently byte-exact matched to shard13 records 2097–2100. Artifacts: `pxg_audit_iv_init_registers.py`, `Saidas/pxg_iv_init_register_correlation_20261222.csv`, `Saidas/pxg_iv_init_register_correlation_20261222.md`.

## Correct classification of generic helper at RVA 0x87E000

Added `Saidas/pxg_disasm_87e000_generic_block_helper_20261222.md`. The helper initializes four 32-byte state regions, uses a `0x80` padding byte and zero-fill, XORs buffered regions, then calls a state-held block callback. This is compatible with a generic block-digest/finalization context, but no exact algorithm was established. It is not the sprite transform RVA 0x4BA2D0 and must not be conflated with the Salsa20/8-compatible sprite stream state.
## RVA 0x4BA2D0 is shared with generic asset loading

Inspected old trace v1 calls to `TRANSFORM_4BA2D0` from caller RVA 0x4B8BE6. Their after-transform snapshots contain ordinary asset content: call2 starts with `/assets/modules/game_slotmachine/slotmachine.klua`, call6 starts with PNG signature and 250x250 IHDR, call8 starts with PNG signature and 70x490 IHDR, and call10 starts with `/assets/modules/game_textwindow/textwindow.klua`.

Thus 0x4BA2D0 is a shared stream/resource transform routine, not a sprite-only function. Trace_v3 properly separates generic caller 0x4B8BE6 from sprite-parser caller 0x29CBCE. Keep these classes separate; generic Lua/PNG outputs are not native SPR sprite records. The old trace stores only 128-byte snapshots and post-call RCX/RDX registers are clobbered.

Note: `Saidas/pxg_transform_4ba2d0_shared_generic_asset_paths_20261222.md`.
## Runtime validator and exact-parent matcher now cross-check the IV initializer

Updated `pxg_validate_native_sprite_capture.py` to group `SPRITE_IV_INIT_ENTER/LEAVE` by parserCallId and record R8, RSI, R15, R10, the 8-byte seed and state snapshots. It checks R10 = R8 XOR 0xBABACA11, seed = LE32(0xDEADBEEF)||LE32(R10), and R8 equals one of the transform input lengths in the same parser call.

Updated `pxg_match_parser_capture_to_spr.py` to carry these IV values into byte-exact parent matches and compare R8 with parent compressed size, R15 with parent width, RSI with parent height, and R10/seed formulas. Output includes `iv_exact_parent_checks` and `iv_exact_parent_status` (`IV_MATCHES_EXACT_PARENT`, `IV_PARENT_MISMATCH`, `IV_METADATA_MISSING`, `NO_DIMENSION_VALID_PARENT`). Missing IV data is separate from decoder integrity and does not by itself invalidate zlib byte checks.

These tools have not yet been executed on a fresh live capture. The runtime remains a required step on the PXG PC; no final `.spr` or `.dat` has been produced.
## Pipeline review follow-up (2026-12-22)

Fixed the validator's IV-event summary to derive the count from its returned per-parserCallId rows instead of referring to local variables from the analysis function. The matcher now reports R10 and seed formula checks independently, and exports the expected seed for each captured transform before comparing against the exact SPR parent.

Added `.github/workflows/pxg-python-syntax.yml` to compile the principal Python reverse-engineering scripts on push/manual dispatch. The GitHub connector did not return a workflow run for the recent commits, so this CI check is **not yet confirmed as executed/passed**. Do not claim CI approval until a run result is visible.

Final runtime validation still requires a fresh capture on the PXG PC. The capture, validator and SPR matcher have been updated, but their combined new live outputs are not yet available.
## Tested and rejected simple previous-Salsa-block prefix alignment

Compared the 2..remainder_mod_64 prefix bytes against Salsa20/8 keystream slices from counters -1, 0 and +1, both tail-aligned and (for -1) head-aligned, plus a no-feed-forward tail variant. On 180 calls / 6,135 prefix bytes, the best candidate matched only 40 bytes; no candidate exactly matched a full prefix. The prefix is therefore not just a simple head/tail slice of an adjacent standard Salsa20/8 block. This does not prove a second cipher; a separate helper or custom prefix derivation remains possible.

Report: `Saidas/pxg_salsa8_prefix_alignment_hypothesis_20261222.md`.

## Candidate narrowing for native IDs 137169 and 137172 (2026-12-23)

All 45 decrypted SPR shard reports were checked for matching compressed size, 17x19 dimensions and 1292-byte decoded RGBA length. Native ID 137169 (683 compressed bytes) has one metadata candidate: shard 11 / ordinal 6904 / header 0xf62d7f. Native ID 137172 (678 compressed bytes) has three: shard 11 / ordinal 6907 / header 0xf6359d, plus shard 12 / ordinals 1018 and 1086.

The known exact neighbors 137170 and 137171 are shard 11 / ordinals 6905 and 6906, respectively. This makes shard 11 ordinals 6904–6907 a strong contiguous candidate sequence, but size/dimension/adjacency are not byte-exact proof. KIDX 137181 is joined to candidate parent 11:6904 at delta 9; the known neighbors retain their previously verified KIDX rows. No KIDX row was found on 11:6907 or the two shard-12 alternatives in the mapping checked.

The capture and sprite-correlation directories contain identical committed blobs for the 137169 and 137172 input/output artifacts (same Git blob IDs). This corrects the earlier interpretation: the inconsistent base64 readback was a transport/encoding problem, not a difference in the stored artifacts. Both calls have complete 1292-byte native RGBA outputs and are reported successful by the 500/500 decompression batch.

Full compressed-payload equality is still required before either parent can be labeled BYTE_EXACT_UNIQUE. The existing matcher can perform this locally without a new capture: `py pxg_match_parser_capture_to_spr.py --capture-dir pxg_decompress_capture_20261222_222219`. Detailed evidence: `Saidas/pxg_decoder_capture_candidate_narrowing_20261223.md`. No final Redemption .spr/.dat has been produced.


## Cross-layout A/B synthesis (2026-12-23)

Compared the two validated KDAT sprite-reference layouts: the conservative u24 layout (26,579 rows / 9,809 distinct KIDX) and the FF FF frame-group layout (113,646 rows / 74,607 distinct KIDX). Their overlap is 2,609 KIDX values. For 2,553/2,609 (97.85%), a reversed A/B pair exists in the FF FF layout; 1,409 have only the reversed orientation, 1,144 have both orientations, zero are same-order-only, and 56 have neither. This supports related 2D metadata serialized in opposite order across the two layouts. For the native ThingType tuple, A affects horizontal clipping and B vertical clipping; the conservative u24 layout still requires its own field-order crosswalk before applying that naming.

The phase analysis remains consistent: 98.8153% of distinct KIDX values in the multi-reference groups have one A/B pair globally; among 436 group/KIDX combinations that vary within a group, 415 (95.18%) are in groups with multiple animation phases. Treat A/B as per-reference or phase/pattern-associated metadata, not as a fixed property of the KIDX. Preserve raw field order and layout type; do not normalize or emit them as standard DAT attributes yet.

Detailed report: `Saidas/pxg_kdat_ab_cross_layout_synthesis_20261223.md`. No final Redemption .dat/.spr has been generated.


## Disassembly triage correction (2026-12-23)

A targeted review of the prior `STREAM_*` investigative labels found that they were not reliable semantic identifications:
- RVA `0x87E000` is an in-place byte-reversal routine, not a DEFLATE decoder.
- RVA `0x87E200` copies a structured state/object with subregions at +0x08/+0x28/+0x48/+0x68 and a status field at +0x88; exact type/decoder role remains unproven.
- The two visible callers of `0x7ff76c928660` compute a hash-like value modulo a bucket-count-like field before calling it, then dereference the returned entry. This is more consistent with hash-table lookup. The actual callee body is missing from the supplied disassembly range; a nearby section labelled `STREAM_LOOKUP_928660` is at a different address and cannot be attributed to that target.
- RVA `0x87E500` has no instructions in the supplied dump.

Report: `Saidas/pxg_disasm_stream_label_triage_20261223.md`.

These corrections do not resolve KIDX intra-DEFLATE offsets. The direct zlib experiments remain unchanged: tested deltas are inside one DEFLATE block, and suffix inflation fails. Next target is a correctly mapped disassembly/runtime trace of the actual KIDX consumer and inflater seek/state operation. No final Redemption `.spr/.dat` has been generated.


## KIDX consumer case study (2026-12-23)

- Object 843 contains one accepted 1x1 group with patternX=3, patternY=2, patternZ=1 and six refs. Its six slots reuse three outer SPR parents and five unique KIDX entries: 205691 (twice), 205719, 205720, 205722, 205723. All A/B fields are zero. The five deltas (211, 29, 411, 35, 416) are inside the parents' single DEFLATE blocks; prefix output counts (817, 0, 501, 0, 580) are not crop coordinates.
- Exact native-capture parent KIDX IDs checked against the accepted flattened KDAT reference CSVs did not occur as exact KIDX fields. This only means absent from accepted groups, not globally unused.
- RVA 0x45BB40 is a generic resource/stream wrapper (buffer object + resource resolution + virtual stream calls), not proven to be a DEFLATE decoder. RVA 0x1BE2F0 appears to perform cache/resource lookup. RVA 0x4B7780 and 0x4B7830 are Adler-32 full/incremental helpers, but no direct KDAT call references were found in current excerpts.

Full evidence and limitations: `Saidas/pxg_kidx_consumer_case_study_20261223.md`.

Next target remains the exact native KIDX consumer with inflater bit-state capture. No final Redemption 10.98 `.spr/.dat` generated.


## Runtime reader offset correlation closes all 10 captured native IDs (2026-12-23)

The existing capture `pxg_decompress_capture_20261222_222219` contains 14 parser calls / 10 unique native IDs. At the first `READ_U16_CANDIDATE` helper entry, the observed RDX value equals the matching SPR report's `header_offset`; the second U16 call's value equals header_offset+2. The two U16 return values XOR 0xFACE give exact width/height; the U32 return XOR 0xBABACA11 gives exact compressed size; the subsequent buffer-read length equals that size. All 10 offset+header-field combinations are unique across the 45 shard report CSVs and every report has decoded_size=width*height*4.

Runtime-selected parents:
- 145360 -> shard 13 / ordinal 2097 (0x156f4a9)
- 145361 -> shard 13 / ordinal 2098 (0x156f686)
- 145362 -> shard 13 / ordinal 2099 (0x156fd10)
- 145363 -> shard 13 / ordinal 2100 (0x1570894)
- 136442 -> shard 11 / ordinal 6177 (0xe8fab7)
- 136443 -> shard 11 / ordinal 6178 (0xe8fcbb)
- 137169 -> shard 11 / ordinal 6904 (0xf62d7f)
- 137170 -> shard 11 / ordinal 6905 (0xf63032)
- 137171 -> shard 11 / ordinal 6906 (0xf632e6)
- 137172 -> shard 11 / ordinal 6907 (0xf6359d)

This resolves the previous three-way candidate ambiguity for 137172 and confirms 137169/137172 parents by the runtime parser's actual header offset and fields. It is a runtime-to-report parent join, not a new byte-for-byte compressed-payload comparison; the earlier eight BYTE_EXACT_UNIQUE statuses remain distinct. The 14 calls include repeated loads of 145363, 136442 and 137172.

Artifacts: `Saidas/pxg_runtime_reader_header_offset_matches_20261223.md` and `Saidas/pxg_runtime_reader_header_offset_matches_20261223.csv`.

This completes the native parser-to-outer-SPR parent mapping for the 10 captured IDs. KIDX interior-offset semantics, full object grammar and final Redemption 10.98 SPR/DAT generation remain unresolved.


## Next-stage instrumentation: parser caller and live reader cursor (2026-12-23)

Updated `pxg_decompress_capture.py` (commit `cef2cd5`) to extend the already-working collector without changing its capture/decompression logic:
- `PARSER_ENTER` now records the parser's return address (the caller), reader holder/object pointers and a safe snapshot of reader fields at +0x48 (cursor), +0x50 (buffer length), +0x58 (data pointer), and +0x4D (mode).
- Each hooked U16/U32/buffer reader helper now records the same reader snapshot before and after the call plus its return address.

This is the next necessary observation because the sprite parser reads a complete outer record from a reader already positioned by its caller. The parser-to-parent mapping for 10 IDs is now known, but the code that positions the reader from KIDX is upstream of the parser. The new return-address and cursor fields should identify that upstream call path and whether the reader cursor is positioned at a KIDX interior offset or at an outer record header.

No fresh capture is required for the 10 parent mappings already documented. To continue into the upstream KIDX consumer, run the updated collector on the PXG PC:
```powershell
py pxg_decompress_capture.py --process pxgme.exe
```
Load the relevant assets/sprites, then stop with Ctrl+C. The new metadata fields will be present automatically. No final Redemption .spr/.dat has been generated.


## KDAT wrapper-prefix structure audit (2026-12-23)

Fetched and decoded the committed decrypted `Saidas/pxg_kdat_decrypted/things.kdat` binary, then checked object 843 (record 842, absolute range 1,677,066..1,681,804) against the multi-reference group manifest.

Confirmed at the byte level for this object:
- The first validated group marker is at absolute offset 1,677,092 (relative +26).
- Eight bytes immediately precede the marker and are retained as `wrapper_prefix_hex`.
- The group header begins `FF FF`, followed by width/height/layers/patternX/patternY/patternZ/phases.
- Each reference is an 8-byte tuple `u32 KIDX | u16 A | u16 B`.
- The raw bytes agree with the manifest's absolute group offsets and listed references.
- A blind scan for `FF FF` is unsafe because the same pair also occurs inside compressed image payloads.

Across the 7,606 exported multi-reference groups, there are 1,949 distinct eight-byte wrapper prefixes. Treating the eight bytes as four little-endian u16 words reveals strongly nonuniform recurring values, but their meanings are not yet known. Prefix words sometimes overlap numerically with the first reference's A/B values, but no universal field equality exists. Keep the wrapper prefix and A/B as separate raw fields; do not map them to DAT attributes or coordinates without further evidence.

Object 843 provides controlled examples where the group pattern remains 3x2 while wrapper-prefix words and per-reference A/B values vary independently. This is a useful target set for native consumer tracing.

Detailed report: `Saidas/pxg_kdat_wrapper_prefix_structure_audit_20261223.md`.

This narrows the parser boundary, but does not yet recover the record-to-ThingType ID/attribute grammar. No final Redemption 10.98 `.spr/.dat` has been generated.


 
## Parser caller backtrace instrumentation (2026-12-23)

The shared sprite-reader collector `pxg_decompress_capture.py` now records a bounded native call stack in each `PARSER_ENTER` event:

- Tries Frida's accurate unwinder first and falls back to the fuzzy unwinder only if accurate unwinding throws.
- Captures up to 16 frames.
- Stores each frame's absolute address, owning module, module-relative RVA and Frida symbol string.
- Preserves the existing parser arguments, return address and reader snapshot (+0x48 cursor, +0x50 length, +0x58 data pointer, +0x4D mode).
- Does not change sprite transform, IV initialization, decompressor hooks, buffer contents or parser arguments. Existing validators ignore the additional JSON field, so prior capture compatibility is preserved.

Purpose: identify the native caller chain above parser RVA `0x29C9F0`, especially the KIDX consumer/resource reader that positions the reader before the outer SPR record parser. The direct parser return address alone identifies only the immediate callsite; the added stack should expose the higher-level lookup/seek path.

No new runtime capture was performed in this environment. This is instrumentation readiness, not proof that the KIDX consumer or interior-DEFLATE semantics have been recovered.

Next runtime capture (PXG PC):
```powershell
py pxg_decompress_capture.py --process pxgme.exe
```
Load the sprites/assets used by the previous capture, then stop with Ctrl+C. Inspect `nativeBacktrace.frames` in each `PARSER_ENTER` row and correlate module RVAs with the reader cursor and subsequent U16/U32/buffer helper events.

 
## Partial Redemption SPR source validation (2026-12-23)

Reviewed the partial writer added by the parallel workstream and checked both candidate shard files for shard 0:

- `assets/things/things0.spr` has the expected XOR-decoded outer header, but its first payload begins `69 CE` and fails the standard ZLIB header/decoder check.
- `Saidas/pxg_sprite_decrypted/things0_decrypted.spr` has the same outer header and first payload begins `78 01`; the payload decompresses to the expected `width * height * 4` RGBA length.

The original source selector preferred the encrypted `assets/things` path whenever it existed, so the partial builder could stop at ZLIB decompression even though a valid decrypted shard was present.

Correction in `pxg_build_redemption_partial_spr.py`:
- Default source directory now points to `Saidas/pxg_sprite_decrypted`.
- Source selection tries decrypted filenames first and verifies the first record by XOR-decoding its outer header, running ZLIB decompression and checking RGBA length.
- An encrypted/non-ZLIB candidate is rejected even if its path exists; alternate decrypted locations are tried next.
- Default SPR signature is now `0x57BBD603` for the 10.98 target. Override it with `--signature` only when targeting a client with a different signature.
- The existing `--self-test` is now included in GitHub Actions alongside Python compilation. It also synthesizes encrypted/non-ZLIB and valid/decrypted shard records to test the source selector.

This hardens input selection and verifies serialization mechanics. It does not validate the bottom-right crop hypothesis, exact mode-4 alpha blending, group-to-ThingType identity or final DAT. A/B X/Y destination offsets are now established by native disassembly. The partial output must still be inspected in the target client before being treated as final.

 
## Partial SPR RLE self-test diagnostic (2026-12-23)

The first GitHub Actions run of the new SPR writer self-test passed Python compilation but failed its independent SPR round-trip validator with an RLE run exceeding the 32x32 tile. The pure RLE encode/decode functions were separately reproduced against the test vectors, so the error is being localized at the serialized record boundary rather than assumed to be an encoder arithmetic defect.

The validator now reports the sprite ID, absolute record offset, declared pixel payload size, and first 24 payload bytes when an RLE record fails. This is diagnostic instrumentation only; no RLE format change or passing status is claimed yet.

## Partial SPR RLE self-test: transparent sprite sentinel (2026-12-23)

The RLE CI failure was localized to the self-test's second readback loop, not the encoder or the validator:

- The validate_spr_file pass decoded every nonzero-offset RLE record successfully.
- The self-test contains a real 32x32 RGBA image whose alpha is zero for all pixels. The writer correctly represents this as a blank sprite with offset 0.
- The second self-test loop only treated Python None as blank. It attempted to seek to offset 0 for the all-transparent RGBA image, then interpreted the SPR header/table bytes as an RLE record. The apparent run length (7,168) therefore came from the file header, not a sprite payload.

The readback loop now treats None and any image for which encode_rgba_runs() returns the blank sentinel as an expected zero-offset sprite. It also rejects a zero offset for any nonblank expected image. The existing per-record diagnostic context remains in the validator.

This is a test-harness correction. It does not alter the SPR RLE writer or claim that the full partial SPR output has been generated/validated yet.

## Reproducible partial Redemption SPR build workflow (2026-12-23)

Added `.github/workflows/pxg-build-partial-spr.yml` to run the conversion using the committed source assets:

1. Compile the corrected KDAT exporter, attribute-suffix audit and partial SPR writer.
2. Run the SPR writer self-test before processing repository assets.
3. Export the 55,258 physical-boundary KIDX/A/B references and 29,613 unique outer parents.
4. Audit the 10.98 attribute suffixes without discarding opaque PXG tails.
5. Build the 68,906-cell partial 32x32 SPR and native-parent-to-output-tile crosswalk.
6. Upload the SPR, crosswalk, export report, group/reference manifests and attribute audit as the `pxg-redemption-1098-partial-spr` workflow artifact (14-day retention).

The artifact is explicitly partial: it does not include a final DAT, ThingType client ID/category assignment, exact mode-4 alpha blending or runtime-confirmed group/frame composition. The workflow is triggered by relevant asset/script changes and can also be run manually from GitHub Actions.

## CI checkpoint: DAT writer and full Python toolchain self-tests pass (2026-12-23)

GitHub Actions run #113 for commit 8c5c110326b9dfa868af1de565d526b7923fd392 completed successfully:
https://github.com/SmiteBoost/pxgfiles/actions/runs/51374050093

Verified successful steps include:
- Python compilation of the reverse-engineering scripts.
- Partial Redemption SPR writer self-test.
- Redemption 10.98 DAT writer self-test.
- LuaJIT module index and prototype-tree self-tests.
- Dual-build init loader disassembly and g_things API audits.
- Rebuild/validation of client-ID crosswalks and const.klua enums.
- KDAT extended-attribute candidate audit and sound crosswalk rebuild.

This establishes that the existing deterministic DAT serialization writer is executable and its format/self-tests pass. It does not establish that PXG KDAT has been converted into a production manifest: the writer explicitly requires contiguous, correctly categorized ThingType IDs and fully decoded frame groups/attributes/sprite IDs.

Current critical blockers remain:
1. Prove the KDAT object/group -> ThingType client ID and category (Item/Creature/Effect/Missile) mapping.
2. Decode all object-level/group-level metadata, including wrapper prefixes, group count/type and PXG extensions; preserve unknown bytes rather than guessing.
3. Reproduce A/B X/Y destination placement and 0x00A4 animation-tail semantics against native runtime/render evidence.
4. Build the final DAT manifest using the already-tested writer, then validate the matching SPR/DAT pair in Redemption 10.98.

The native PE switch-table extraction has been added to the scanner, but the available successful native scan artifact predates that extraction commit; rerun the native PE workflow after the latest scanner change before treating the 185-case table artifact as CI-verified.

No final PXG things.dat or complete matching things.spr/things.dat pair is claimed.


## Case 144 / 0x0090 field distribution audit (2026-12-23)

GitHub Actions run #120 completed successfully after correcting the exact-gap frequency report tuple order:
https://github.com/SmiteBoost/pxgfiles/actions/runs/51380409559

The generated case-144 audit found 3,438 fully decoded records across 2,938 distinct object/group pairs. The native wire layout is confirmed as U16 size, U16-length-prefixed printable label, U64, U64, U8->bool, U8->bool; `declared_size == text_length + 20`.

Observed distributions:
- First U64 is zero in all 3,438 records.
- Second U64 is nonzero in 90 records and zero in 3,348.
- First bool is true in 278 records; second bool is always false in the sample.
- 2,333 records end exactly at the physical gap boundary.
- The labels are PXG taxonomy strings: Furnitures 974, Toys 724, Addons 553, Held Items 335, Bags 201, Utilities 120, Pokemon 113, Items 98, Foods 66, Stones 61, Books 54, Outfits 36, Supplies 28, Berries 27, Poke Balls 22, Students 16, Essences 10.

The second U64 has structured, label-dependent nonzero values (including 1,000,000,000 for Held Items, 5,000,000/50,000,000 for Stones, and smaller amount-like values for Foods/Poke Balls/Supplies). This could be economic or filter metadata, but no native consumer has established its meaning. The first bool's distribution also does not map cleanly to one category. Preserve all fields as opaque PXG metadata.

Important: these strings are not the Redemption `ThingCategory` enum (Item/Creature/Effect/Missile). They must not be used to populate DAT category counts. Detailed analysis: `Saidas/pxg_kdat_case144_value_field_analysis_20261223.md`.

Run #121 subsequently completed successfully and also audited the native zero-payload cases 103/134: 0x0067 appeared 1,320 times (1,130 at exact gap tails; 1,261 distinct object/group pairs), while 0x0086 appeared 7,701 times (3,537 at exact gap tails; 5,635 distinct object/group pairs). The native handler at RVA 0x28EE50 consumes no payload bytes for either case. The association is strongly supported by the native no-read control flow and KDAT occurrences, including repeated Pickupable (11 00) + tag patterns. Internal flag meanings remain unknown. See `Saidas/pxg_native_case_to_kdat_tag_crosswalk_20261223.md` and `Saidas/pxg_kdat_native_zero_payload_case_audit_20261223.md`.


## Case 164 / 0x00A4 full physical-gap field audit (CI run #122)

The full A4 audit was added to the Python workflow and completed successfully in run #122:
https://github.com/SmiteBoost/pxgfiles/actions/runs/51382571916

The audit found 4,082 raw `0x00A4` candidates, 1,369 complete six-byte records ending at the next accepted `FF FF` group boundary, and 2,713 occurrences inside larger gap regions. Of the exact-tail records, 1,345/1,369 (98.25%) precede groups with more than one animation phase.

Field distribution across the 1,369 exact-tail records:
- First U8: 0 in 844 records; 1 in 525.
- Second U8 normalized to bool: 0 in 182; 1 in 1,187.
- Final U16: 44 distinct values; top values 100 (382), 0 (378), 150 (117), 175 (89), 200 (78), 250 (64), 125 (36), 300 (35), 400 (24), 75 (21).
- The first U8 is only 0/1 in this sample, but native code stores it as U32 rather than explicitly normalizing it.
- The final U16 has timing-like magnitudes but its units/meaning are not proven. The two U8 fields also remain unnamed.

This strengthens the conclusion that 0x00A4 is animation/frame-group metadata, but it is not yet a Redemption Animator record. Detailed analysis is in `Saidas/pxg_kdat_a4_field_distribution_analysis_20261223.md`.

The next CI workflow revision additionally preserves the full physical-gap manifest and audits direct-reader cases 100, 128 and 174 as candidates. Do not treat their numeric tag matches as proven until the exact-tail results and native consumers have been checked.


## Direct-reader candidate audit: cases 100, 128 and 174 (CI run #123)

Run #123 completed successfully and uploaded the physical gap manifest plus the candidate audit:
https://github.com/SmiteBoost/pxgfiles/actions/runs/51383193941

The same-numbered KDAT tags were tested with the native reader widths:
- Case 100 / candidate `0x0064`, U8: 4,260 occurrences, 3,878 with payload available, 246 exact gap-tail records, 3,289 distinct object/group pairs.
- Case 128 / candidate `0x0080`, U32: 33 occurrences, zero exact gap-tail records.
- Case 174 / candidate `0x00AE`, U64: 17 occurrences, zero exact gap-tail records.

Case 100 is a plausible candidate: its 246 exact-tail U8 values are concentrated at 80 (151), 0 (53) and 70 (32). The matches span 58 object indices; 54/58 have a consistent value across all exact-tail groups. Native code converts this U8 to a float via a RIP-relative double constant and stores it at ThingType offset +0x8C. The constant is being extracted in the native PE audit before naming the field. Do not assume opacity/alpha or a Redemption mapping yet.

Cases 128 and 174 remain weak/unconfirmed because neither has exact-tail evidence. Detailed report: `Saidas/pxg_kdat_direct_reader_case_candidate_analysis_20261223.md`.


## Native case-100 scalar and parser vtable scan (CI run #51384334508)

The corrected native PE scan completed successfully:
https://github.com/SmiteBoost/pxgfiles/actions/runs/51384334508

The case-100 U8 conversion uses the RIP-relative double at RVA `0xFE5010`, raw bytes `7b 14 ae 47 e1 7a 84 3f`, decoded value **0.01**. The native field is therefore `float(U8 * 0.01)`, stored at ThingType offset `+0x8C`. This proves percentage-like normalization (e.g. 80 -> 0.8), but not whether the field is opacity, alpha or another normalized property. Leave it semantically unnamed pending consumer tracing.

The corrected vtable detector found 21 parser vtable candidates, including case-144 `0x121D740`, case-164 `0x121D920`, cases 103/134 `0x121DB00`, and case-174 `0x121DBF0`. MSVC RTTI still resolved zero class descriptors: all preceding 4-byte slots contain `01 00 00 00`, not a valid CompleteObjectLocator RVA. Method target RVAs are available in artifact `pxg-native-pe-loader-xrefs` ID `17683663735` (SHA-256 `ff81d12eca0da51c1e550cf07c7b563b8def81da7dc9a754d48e021a1e6a5ec9`). Standard RTTI is therefore not a productive route unless the vtable layout/locator convention is re-examined.

Detailed case-100 candidate analysis: `Saidas/pxg_kdat_direct_reader_case_candidate_analysis_20261223.md`.

## Frida runtime probe for ThingType parser (2026-12-23)

A diagnostic Frida probe was added as `pxg_capture_thingtype_runtime.py` (commit `f098e1ec16e07e5004890e3153ef0a6df4432b05`). It attaches to `pxgme.exe` and hooks the verified parser entry at RVA `0x28ECD0`. For each observed call it records the x64 entry registers (RCX, RDX, R8, R9), thread/stack pointers, and bounded readable-memory snapshots. It does not write to process memory.

The user confirmed Frida 17.5.1 is available. The probe supports:
- `--spawn`: start the known executable under Frida before initialization, to capture startup calls.
- attach mode: observe an already-running `pxgme.exe` (useful only if the parser is called again after attaching).
- bounded capture duration, event count, and memory dump size; JSONL output under `Saidas/`.

Suggested first run from the repository root (PowerShell):

```powershell
py -m py_compile pxg_capture_thingtype_runtime.py
py pxg_capture_thingtype_runtime.py --spawn --duration 180
```

If spawning the executable directly fails because the launcher is required, open PXG normally and run:

```powershell
py pxg_capture_thingtype_runtime.py --duration 180
```

Then trigger a client action that reloads ThingTypes if available. Send the resulting `Saidas/pxg_thingtype_runtime_capture.jsonl` to the project (or commit it). The capture is diagnostic: the parser entry's argument layout and object offsets are not assumed yet. We will decode the first trace before adding any category-specific hook. A successful hook proves parser activity only; it does not by itself establish the category for each ID.

Native category enum evidence remains: Item=0, Creature=1, Effect=2, Missile=3, Invalid=4. Per-ID category assignments are still not mapped.

## Repository organization checkpoint (2026-12-23)

The repository now has a root `README.md`, `docs/REPOSITORY_STRUCTURE.md`, and `docs/PROJECT_INDEX.md`. These are additive navigation/documentation changes; no existing source, capture, asset, binary or report was moved or deleted.

The current main-branch tree was checked recursively (25,047 entries at the audit point). It contains a large root-level set of analysis scripts, 15,450 files under `Saidas/`, 8,926 under `assets/`, and three active workflows. Because scripts and CI may depend on root-relative paths, bulk moves are explicitly deferred until imports, `__file__` assumptions, user commands and workflows are audited and migrated together.

A file named `update.txt` was not present anywhere in the recursive `main` tree at this checkpoint. No information from that file has been incorporated; provide its correct path or upload it before treating it as read/absorbed.

Organization commits:
- `afa91623f9157cfc170a8f7f5c11b6e9004d8b8c` — root README.
- `0c55d65a86b1489d7cda3d80e2327107cfdba3e6` — repository structure and safe migration policy.
- `0ba11c94e3d6761a8b8d8342a2a12fa062f97743` — project evidence index.

All paths linked from `docs/PROJECT_INDEX.md` were checked against the live tree and exist.


## Historical session log reviewed: update.txt (2026-12-23)

The root-level `update.txt` has now been found and read in full (1,378 lines; approximately 91 KB). It is a chronological working log containing native ThingType switch-table analysis, KDAT candidate scans, CI observations, disassembly excerpts, and earlier reasoning. It is historical context, not the current source of truth.

Important information recovered from the log:
- The native parser switch has 185 cases (0..184), 185 valid instruction-boundary targets, and 39 distinct target blocks. Reader-route counts are 120 shared size/skip, 19 virtual dispatch, 34 direct-reader, and 12 direct-reader plus indirect call.
- Case 144 / candidate KDAT tag `0x0090` reads U16 size, a U16-length-prefixed string, U64, U64, U8, U8. The full physical-gap audit in the current status supersedes the older 3,440-row figure in the log: 3,438 records fully decoded, with the documented field distributions and opaque suffixes.
- Cases 103 / `0x0067` and 134 / `0x0086` share a native zero-payload handler. Their flag semantics remain unknown.
- Case 164 / `0x00A4` reads U8, U8-as-boolean, U16 and correlates with multi-phase groups; its fields/units are not yet understood well enough to emit a Redemption Animator record.
- Case 100 reads U8, multiplies it by exactly 0.01, and stores a float at ThingType offset +0x8C. The current RTTI/native audit identifies this as opacity; stock Redemption 10.98 does not consume an opacity payload in DAT, so a client-side reader patch is required if this field is serialized.
- Cases 128 / `0x0080` and 174 / `0x00AE` remain unconfirmed KDAT tag matches without exact-gap-tail support.
- The log's early RTTI discussion is superseded by the later successful Itanium ABI audit: 21/21 parser vtable holder types resolved and 84/84 virtual targets disassembled. Do not repeat the earlier failed MSVC RTTI route.
- The log includes exploratory code and intermediate counts that were later corrected. Prefer the dedicated reports and this rolling status for current evidence.

The log's original statement that the 185-case table and certain audits still needed CI verification is also superseded by the successful workflow results recorded above. No final complete PXG `things.dat` plus matching `things.spr` pair is claimed.

Repository organization follow-up: `update.txt` remains at the root unchanged to avoid breaking references while other sessions may be using it. It is now indexed as a historical session log; a later archive/move should only happen after checking references across scripts, workflows, and parallel work.


## Native category enumeration path and partial SPR artifact (2026-12-23)

A further static route to the per-ID category inventory was identified from CI artifact `pxg-animations-luajit-disassembly` (Python workflow run `51397108930`, artifact ID `17690556575`). In both `animations.klua` and `animations.klua32`, prototype 25 calls `g_things:getThingTypes(ThingCategory.<category>)` and passes the return value to `table.size` for Creature, Effect and Missile. The Item branch is not present in this UI function and must be queried separately. The enum values remain Item=0, Creature=1, Effect=2, Missile=3, Invalid=4. UI adjustments of -2/-1 are for its displayed indexing only and must not be used as ID ranges.

This is a promising native API for obtaining real category membership from a running PXG client, but the current disassembly does not reveal returned table keys/values or actual category members. No runtime category dump is claimed. Next action: invoke `g_things:getThingTypes` for all four valid categories in a development/debug Lua context after the native things data is loaded, dump every key/value, then compare those ID sets with the candidate KDAT object crosswalk and native parser traces. Full evidence and an example runtime probe are recorded in `Saidas/pxg_getthingtypes_category_enumeration_path_20261223.md`.

The successful partial SPR workflow run `51362816778` (build commit `0da2aaaceaeb27462229d196580cae8a6364050b`, artifact `17674907900`) produced `things.spr` with 135,625,953 bytes, signature `0x57BBD603`, 68,906 sprite slots, 64,013 nonzero valid RLE records, 4,893 blank offsets, and zero errors in the independent binary validator. SHA-256: `0f529d841f0816acafbb79301359e3a353ed5741d136810b27f8d99fee887c85`. The tile crosswalk validator passed with 68,906 parent-tile rows, 29,613 parent sprites and 55,258 KDAT reference rows. All 55,258 reference rows remain unresolved at the KIDX intra-DEFLATE subimage/crop level; bottom-right tile anchoring is provisional and has not been visually verified in Redemption. This remains a partial atlas, not the final SPR, and there is no matching final DAT.

Do not regress: `getThingTypes` static API usage is not yet a runtime category manifest; the partial SPR passing structural validation is not visual/pair validation; and neither result resolves KDAT group ownership or final contiguous ThingType IDs.


### Native binding corroboration for `getThingTypes` (2026-12-23)

The 64-bit native PE artifact from workflow run `51387790539` (scan commit `6e4ba5028df0d638ec06832c309bf4c8b260519e`) contains Lua binder type signatures for `ThingTypeManager` and `ThingCategory`. Mangled template data at RVA `0x12032A0` identifies a singleton member adapter taking `ThingCategory` and returning `const vector<shared_ptr<ThingType>>&`; the matching binder specialization appears at RVA `0x11D9740`. This independently corroborates the native backing type for the Lua `g_things:getThingTypes(category)` call. It still does not expose the runtime ThingType IDs; those must be captured from the running client. See `Saidas/pxg_getthingtypes_category_enumeration_path_20261223.md`.


### Exact `g_things:getThingTypes` registration recovered (2026-12-23)

Successful native CI run #21 / `51401509241` resolves the plural getter's actual registration in the `g_things` setup function at RVA `0x285FD0..0x286992`. The name is assembled from overlapping immediates at `0x28658D` and `0x2865A4`; `g_things` is materialized at `0x2865B3`; the bound-method object address is referenced at `0x2865C2` (RVA `0x285070)); and the registration invokes the generic member-function binding wrapper at `0x2865F8` (RVA `0xBED310`). Native template types identify the method as `ThingTypeManager(ThingCategory) -> const vector<shared_ptr<ThingType>>&`. This proves the category getter's registration, but does not reveal its runtime collection values or member IDs. See `Saidas/pxg_getthingtypes_native_registration_audit_20261223.md`.


### Getter bound-object inspection tool added (2026-12-23)

Added `pxg_audit_getthingtypes_binding_target.py`. It validates the exact `g_things:getThingTypes` registration pattern in the pinned PE, re-derives the bound object RVA `0x285070`, exports 64 raw bytes and classifies QWORD candidates against the PE image and runtime-function table. This may reveal the actual member-function target or prove that the wrapper stores a more complex object; raw qwords are not interpreted as a function pointer without corroboration.

The native PE workflow now compiles, self-tests and runs this audit, then uploads the result folder. The Python syntax workflow runs the dependency-light self-test. Latest corrected-code native run: `51403288938`, commit `0574a12af549d2fb8842f7df5103e0c5d8176333`; result pending at checkpoint. Detailed rationale: `Saidas/pxg_getthingtypes_native_registration_audit_20261223.md`.


---

## Native getThingTypes implementation resolved; prior bound-object hypothesis corrected (2026-12-23)

The native PE artifact from successful run https://github.com/SmiteBoost/pokesprdat/actions/runs/51419490163, artifact ID 17700351800, establishes that RVA 0x285070 is executable code: the implementation of ThingTypeManager::getThingTypes(ThingCategory). It is not a static bound-method object. This supersedes the previous status/handoff text describing a 64-byte object and QWORD pointer candidates.

The getter validates categories 0..3 and returns a reference to one of four vector members using:

~~~text
return address = this + 0x60 + category * 0x18
~~~

| ThingCategory | Enum | Member offset |
|---|---:|---:|
| Item | 0 | 0x60 |
| Creature | 1 | 0x78 |
| Effect | 2 | 0x90 |
| Missile | 3 | 0xA8 |

Windows x64 ABI evidence: RCX holds the manager this pointer, DL the category, and RAX the returned vector-reference address. The four offsets and invalid-category branch are statically proven. The vector's internal STL layout, member contents, runtime ThingType IDs, and KDAT crosswalk are not.

Reproducibility:
- Corrected audit: pxg_audit_getthingtypes_binding_target.py.
- Output names: getthingtypes_getter.json and getthingtypes_getter.md in Saidas/pxg_getthingtypes_binding_target_20261223/.
- Full report: Saidas/pxg_getthingtypes_getter_implementation_20261223.md.
- Native CI run: 51419490163, artifact 17700351800.
- Artifact-reported PE raw SHA-1: 6e7bad969fdd98af9fc0a30ed44033da4d4714d2. Earlier notes cite a different value; do not assert binary identity without comparing raw bytes.

Next step: capture the result of g_things:getThingTypes(category) after client initialization for all four valid categories, preserving all returned values. Alternatively, hook RVA 0x285070 and record RCX, DL and RAX. Do not parse vector internals until the concrete container ABI is established.

This does not complete the category manifest and does not create a final compatible things.spr + things.dat pair.


---

## Read-only Frida probe prepared for native getThingTypes capture (2026-12-23)

Added pxg_capture_thingtypes_getter.py so the runtime inventory can be captured without relying on a Lua terminal being exposed by the retail PXG client.

The probe:
- attaches to pxgme.exe (or a supplied PID);
- validates a 20-byte instruction signature at RVA 0x28507A before installing the hook at RVA 0x285070; the Frida mapped-module size is logged only and is not compared with raw PE file size;
- records the manager pointer (RCX), category (DL), returned vector-reference address (RAX), formula check, selected 24-byte member, and 0x60 bytes containing all four adjacent category-vector records;
- avoids decoding the vector storage layout or element IDs until their ABI is independently confirmed.

Command from the repository root:

~~~powershell
py -m pip show frida
py pxg_capture_thingtypes_getter.py --process pxgme.exe --duration 300
~~~

If the module is not detected, check the process name/PID. If Frida access is denied, close PXG and run PowerShell as Administrator. During the capture window, open the UI that initializes animation/effect/missile preview lists. Output: Saidas/pxg_getthingtypes_runtime_capture.jsonl.

Next action after user capture: verify every return pointer equals manager + 0x60 + category*0x18, inspect the four 24-byte records without assuming STL layout, then use only the proven layout to dump element IDs. A log with no getter calls is not a successful inventory.


---

## First native getThingTypes Frida attempt: memory-read helper corrected (2026-12-23)

User ran the new Frida probe and attached successfully to pxgme.exe PID 37900, but startup validation returned actual_signature: null; no hook was installed and no getter calls were collected.

Diagnosis: the probe swallowed a memory-read exception and returned null because it called Memory.readByteArray(address, count). The current Frida JavaScript API documents this as address.readByteArray(count) on NativePointer. The helper now uses the NativePointer API and returns explicit diagnostics (module base/size, signature address, containing memory range/protection, bytes read, and exception text).

Corrected script commit: ca12f16a98a6497033ec875c19327f69b55d30dd.

This first failed capture does not show a client-binary mismatch. Wait for the next user log before changing RVA 0x285070 or the verified signature. Required next output is either ready followed by getthingtypes_return events, or the expanded read_diagnostic that identifies why memory could not be read.


---

## Native getter reached in user process; Frida threadId write fixed (2026-12-23)

User run attached to pxgme.exe, passed the exact native getter code signature check, and captured a Creature (category 1) return. Its return address matched manager + 0x60 + category*0x18, independently confirming the runtime object and static formula. Frida then emitted TypeError: no setter for property because the probe assigned to the built-in read-only InvocationContext.threadId field. Removed that assignment; the latest probe records the callback thread using Process.getCurrentThreadId() without accessing InvocationContext.threadId. The run yielded one useful event but is not a complete category inventory. Corrected script commit: 2c03f4874fc794bf0e7e2694c8395f6bf95bbacd. Next request: rerun updated script and collect events while opening the animation/effect/missile preview UI.


---

## First live getThingTypes vector snapshot decoded (2026-12-23)

The user's Frida output successfully attached to pxgme.exe, passed the getter code signature, and intercepted the Creature (category 1) call. RCX was 0x7FF76BDD6C40 and RAX was 0x7FF76BDD6CB8, exactly matching manager + 0x60 + 1*0x18. The same event exposed the 96-byte block containing all four 24-byte category vector headers.

The decoded begin/end/capacity triples imply 8-byte elements and these category counts:

| Category | begin | end | capacity_end | Data bytes | Count |
|---|---|---|---|---:|---:|
| Item | 0x000001F1B0771FF0 | 0x000001F1B07FB7F8 | 0x000001F1B07FB7F8 | 563,208 | 70,401 |
| Creature | 0x000001F126350080 | 0x000001F126366568 | 0x000001F126366568 | 91,368 | 11,421 |
| Effect | 0x000001F125B7C330 | 0x000001F125B88FB0 | 0x000001F125B88FB0 | 52,352 | 6,544 |
| Missile | 0x000001F126B9A050 | 0x000001F126B9B908 | 0x000001F126B9B908 | 6,328 | 791 |
| **Total** | | | | **713,256** | **89,157** |

All four capacity_end pointers equal end. The native type string identifies a vector of stdext::shared_object_ptr<ThingType>; the OTClient reference implementation stores one T* in shared_object_ptr, and Microsoft's STL vector stores begin/end/capacity as three pointers. These source/layout references strongly support the 8-byte stride; the next raw pointer-array capture will validate the actual PXG contents directly.

Correction to an earlier in-conversation arithmetic statement: Creature is 11,421 (not 11,445), and the corrected total is 89,157 (not 89,181).

Raw 96-byte header block SHA-256: 93673fefeca0edb99fdd7141a29bffb774e34590d158a13d250bf35b293523f4.

The element addresses have not yet been captured in this first user log, and none of these counts are numeric ThingType IDs. The ID member offset, object-to-KDAT crosswalk and final DAT IDs remain unresolved.

Added/updated:
- Saidas/pxg_getthingtypes_runtime_pointer_inventory_20261223.md
- pxg_capture_thingtypes_getter.py now captures each vector's raw element pointer array after validating bounds.
- pxg_analyze_getthingtypes_runtime_capture.py exports category/index/object-pointer CSV and a duplicate/overlap summary.
- Python CI compiles and self-tests the analyzer.

Next step: ask the user for one more capture with the updated probe. Then analyze unique object pointers and recover the numeric ThingType ID field from the native class layout.


---

## Full getThingTypes pointer arrays captured and audited (2026-12-23)

The user committed a complete runtime capture and analyzer outputs:
- Capture: Saidas/pxg_getthingtypes_runtime_capture_attempt3.jsonl.
- CSV: Saidas/pxg_getthingtypes_runtime_analysis_attempt3/getthingtypes_object_pointers.csv.
- Summary: Saidas/pxg_getthingtypes_runtime_analysis_attempt3/getthingtypes_pointer_summary.json.
- Detailed audit: Saidas/pxg_getthingtypes_runtime_pointer_array_audit_20261223.md.

Integrity: 89,157 pointer entries across the four vectors, 8-byte elements, zero null pointers, all four vectors fully captured, and one successful runtime return from getThingTypes(Creature) matching manager + 0x78.

| Category | Entries | Unique within category | Duplicate entries | Unique non-sentinel |
|---|---:|---:|---:|---:|
| Item | 70,401 | 70,302 | 99 | 70,301 |
| Creature | 11,421 | 11,421 | 0 | 11,420 |
| Effect | 6,544 | 6,544 | 0 | 6,543 |
| Missile | 791 | 791 | 0 | 790 |

There are 89,055 distinct pointer values globally and 89,054 distinct non-sentinel pointers. Every unique pointer is 16-byte aligned.

One shared object pointer 0x0000021D274F2640 appears at Item indices 0..99 and at index 0 of Creature, Effect and Missile. No other duplicates or category overlaps were found. It is a strong candidate for the shared invalid/empty ThingType placeholder, but its name/semantics are still unproven.

The leading-placeholder pattern strongly suggests, but does not prove, that vector index is the category-local ThingType ID: Item indices 0..99 share the placeholder, with unique objects starting at index 100; other categories have only index 0 as the placeholder. Do not publish a final numeric ID manifest until this is checked against object memory fields or the native vector insertion/lookup code.

Next: add sampled object-memory snapshots for representative indices to the Frida capture. Test whether a field inside each ThingType object equals its category vector index, especially Item 99/100/101 and the first entries of each other category. Preserve the shared placeholder separately.

## Runtime getThingTypes pointer inventory — attempt 3 (2026-12-23)

The user's attempt-3 Frida capture and analyzer outputs are now committed under `Saidas/`. All four live vectors were decoded: Item 70,401; Creature 11,421; Effect 6,544; Missile 791; total 89,157 8-byte entries. All entries are non-null and every vector has `end == capacity_end`. There are 89,055 unique pointers across categories. The only repeated pointer is `0x21D274F2640`: Item indices 0..99 and index 0 of Creature/Effect/Missile. This gives 99 repeated Item entries and one shared object across all four categories. It is likely a shared placeholder/default object, but that meaning is not yet proven. Do not equate vector index with serialized ThingType ID without validating object fields or native lookup/insertion code. Full evidence and exact counts: `Saidas/pxg_getthingtypes_runtime_attempt3_findings_20261223.md`.

The attempt-3 capture predates the sampled-object-memory addition to `pxg_capture_thingtypes_getter.py`; repeat capture with the current script to obtain 0x100-byte samples for representative indices and identify/validate the ID field.

## Runtime ThingType ID field recovered from attempt 4 (2026-12-23)

The new raw capture `Saidas/pxg_getthingtypes_runtime_capture_attempt4.jsonl` includes 87 sampled 0x100-byte object snapshots; all 87 reads succeeded. Excluding the shared placeholder (12 sampled references), 75 ordinary ThingType objects were checked across Item/Creature/Effect/Missile. At object offset `0x1C`, U32 equals the category enum; at offset `0x20`, U32 equals the sampled category-vector index. There were zero category or ID/index mismatches among all 75 ordinary samples. This is strong direct runtime confirmation that ordinary ThingType IDs are category-local vector indices. The shared sentinel at Item indices 0..99 and category index 0 is a special object and must be excluded from ordinary ID serialization. Full evidence and limits: `Saidas/pxg_getthingtypes_runtime_attempt4_id_field_20261223.md`. This is sampled validation, not yet a complete DAT mapping or exhaustive validation of every object.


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

## LuaJIT loader contract and native KIDX scan result (2026-12-23)

Report: Saidas/pxg_luajit_loader_signature_contract_20261223.md.

- Python workflow #90 (51480441714) completed successfully and uploaded the corrected KDAT physical export and candidate sprite reachability artifacts. Python workflow #91 (51480506007) also passed compilation and self-tests.
- Corrected physical export: 21,194 accepted groups; 55,258 raw KIDX/A/B refs; 29,613 distinct computed native sprite IDs. Numeric 32x32 expansion model: 172,697 padded DAT slots, maximum group 3,136 (below the 4,096 slot limit). This is feasibility only; A/B X/Y destination placement is resolved, while crop order and alpha treatment remain unresolved.
- Reachability artifact: 12,921 sprite-reference candidates (3,146 direct, 9,775 transitive), from 91 strict Item roots. Transitive candidates are not confirmed renderer expansion and must not be flattened into final DAT/SPR yet.
- LuaJIT disassembly proves separate startup APIs: g_sprites.loadSpr(path), g_things.loadDat(path), and (dev-server only) g_things.loadDatExtra(path). The protocol LuaJIT wrapper separately reads getDatSignature() and getSprSignature() and serializes each as U32. These signatures are not yet proven file headers/checksums; trace the native getters before using them.
- Native PE workflow #21 (51479464741) succeeded, but the immediate-constant scan returned zero xrefs for 2,967 / 294,904 / 294,903 in both checked-in x64 and x86 images. This rejects only the immediate-operand search approach; it does not show that the bounds are unused. Next trace native load/getter implementations through RTTI/vtables and pointer-slot references.

The static PE workflow analyzed the repository-root `pxgme.exe`, which the user confirmed is the updated runtime executable. Its 20,762,624-byte on-disk file size and Frida's 21,606,400-byte loaded-module extent are different measurements and are not directly comparable. Runtime memory hashing has not yet established byte-for-byte identity. The targeted attempt-3 parser capture remains the external evidence needed to validate candidate Item IDs 6,080 and 7,477–8,062.
## Native ThingAttr identity and Redemption compatibility (2026-12-23)

Report: Saidas/pxg_native_attribute_redemption_compatibility_20261223.md.

- RTTI confirms case 144 is holder<MarketData>, case 164 is holder<Animation>, and cases 103/134 are holder<bool>. Their KDAT candidate records are 0x0090, 0x00A4, 0x0067 and 0x0086 respectively; payload-shape evidence is documented in the native crosswalk.
- Case 100 / candidate tag 0x0064 reads U8, multiplies by exact native double 0.01, and stores float at ThingType +0x8C. The pinned Redemption enum identifies this as opacity. However, the stock Redemption 10.98 DAT reader does not consume an opacity payload. Do not write serialized ID 101 followed by U8 into an unmodified reader; patch the reader or preserve the property outside DAT.
- Case 164 / 0x00A4 is a six-byte record U8 | bool-U8 | U16. 1,345 of 1,369 exact-tail records precede multi-phase groups, supporting animation-related metadata, but field names, units and Animator conversion remain unknown.
- Case 144 / 0x0090 stores a PXG taxonomy label plus two U64 and two bool values. Labels such as Furnitures/Toys/Addons are not Redemption ThingType categories; preserve these as opaque metadata.
- Cases 103/134 / 0x0067/0x0086 are zero-payload bool holders; their semantic flag names remain unknown. Cases 128/174 remain unmatched/weak KDAT tag candidates.

CI correction: Python runs #88, #90 and #91 passed; native PE run #21 passed. Earlier entries in this file referring to #87/#88 as queued/in progress are historical and superseded by these completed runs.

## Native parser-to-vector insertion capture added (2026-12-23)

The parser caller disassembly identifies a runtime post-store observation point in the four-category loader loop. The parser callsite at RVA `0x28ACDC` returns at `0x28ACE1`; after computing the vector slot, the loader stores the parsed ThingType pointer with `mov qword ptr [r12], rsi`. RVA `0x28ACF9` is the instruction immediately after that store.

Commit `2f0c3f81aee50c4e2edc9ab8acb2940191ac247e` adds optional `--capture-vector-insertions` instrumentation to `pxg_capture_thingtype_runtime.py`. At RVA `0x28ACF9`, it records RBP (vector header), R12 (computed slot), RSI (parsed ThingType pointer), RDI (category-local ID), and R14 (category enum). It verifies that the slot equals vector-begin + ID * 8 and that the pointer stored at the slot equals RSI. The preceding parser return event is correlated by thread and parser sequence when its return address is `0x28ACE1`.

The experiment and bounded validation command are documented in `Saidas/pxg_thingtype_parser_capture_experiment_20261223.md`; documentation commit: `a25e8138189a68ecfca699b330664d735b0cf639`.

This adds a way to independently validate the native ThingType vector insertion, but no new user runtime capture has been collected yet. It does not itself prove KDAT ownership; parser cursor bytes must still be matched against the decrypted KDAT and mapped to physical segments. Python workflow #92 (run ID `51491250949`) for the instrumentation commit was still in progress at the time of this status update; verify it before marking the change green.


## Extended native ThingType parser/vector capture (2026-12-23)

- New user capture: `Saidas/pxg_thingtype_vector_insert_full.jsonl` (60,337,214 UTF-8 bytes; 30,001 JSONL records; blob SHA `cf219a803346bfed416654a4ee7cfb3023499cc7`).
- Counts: 10,000 parser-enter, 10,000 parser-leave, 10,000 vector-insert, plus one ready event. Sequences are continuous 1..10,000; all events are on thread 3244.
- Category 0 (Item) only, IDs 100..10,099, all unique. The command used `--max-events 10000`, so this is a hard capture cap: it stopped observing parser calls at exactly 10,000. It does **not** establish that the client had no Creature/Effect/Missile loads after that point.
- Independent aggregate validation: zero missing parser leaves/inserts, thread mismatches, parser argument/leave mismatches, category or ID mismatches, slot formula mismatches, stored-pointer mismatches, and read errors. All 10,000 insertions use the same vector header and begin pointer; indices 100..10,099 are unique and continuous. Input cursor consumption ranges 17..2,093 bytes per ThingType (184 distinct deltas).
- This validates the native Item parser-to-vector path at scale. It does not yet establish KDAT physical group ownership, nor exercise categories 1..3. Next capture should raise both `--max-events` and `--max-vector-events` above 10,000 (e.g. 50,000), use a new output filename, and preserve the current 10,000-event capture as evidence. If file size becomes a concern, reduce `--dump-bytes` only after deciding which KDAT byte windows must remain available.


## Follow-up native ThingType capture (9,633 Item objects; 2026-12-24)

- User committed `Saidas/pxg_thingtype_vector_insert_50k.jsonl` (58,150,196 UTF-8 bytes; 28,900 JSONL records; blob SHA `cc4513ab414df9a7eb5ceff7eed10bb95f99d248`). Despite the filename/command limit of 50,000, the capture ended at 9,633 parser calls; it did not reach the requested cap.
- Counts: 1 ready, 9,633 parser-enter, 9,633 parser-leave, 9,633 vector-insert. No malformed JSON lines. Sequence 1..9,633 is continuous; all events are on thread 23008. Category 0 (Item) only; IDs 100..9,732 are continuous and unique.
- Cross-event validation found zero missing leave/insert events, zero parser argument/leave mismatches, zero thread mismatches, zero slot-formula mismatches, zero stored-pointer mismatches, zero vector-bound violations and zero memory read errors. All insertions target the same Item vector header/begin pointer; 9,633 distinct slots.
- The Frida cleanup warning recurred: cleanup remained blocked after the 5-second join. This is separate from the captured data; all events above are present in the committed JSONL. It does mean unload/detach completion is not confirmed. Before another attach, verify whether the PXG process is still running and whether Frida remains attached; avoid repeated concurrent attaches.
- Important interpretation: the 9,633 count is not evidence that all 50,000 calls were attempted or that other categories are absent. The observed IDs stop at 9,732 and category remains 0. The run may have ended because the client completed the Item load stage, exited, or the capture process stopped; the JSONL alone does not distinguish these causes. Next step is to establish why the client/parser stopped at 9,633 and when the loader advances to category 1 (Creature), then categories 2/3. Do not simply increase the cap again without observing the game/client state and process lifecycle.

- User confirmed that after the 9,633-event capture emitted the cleanup warning, the PXG game remained open normally. This rules out the game closing together with the capture process, but does not prove whether the Frida script was unloaded or the session detached; the cleanup worker can still be blocked. Treat the captured data as valid and avoid launching another attach until process/session state is checked. The next investigation should determine why parser activity stopped at 9,633 during the 450-second window, rather than merely raising the event cap.

## Interpretation of the 9,633-event capture duration (2026-12-24)

The 50k-named vector capture was launched with `--duration 450` and `--max-events 50000`. Inspection of `pxg_capture_thingtype_runtime.py` confirms that the main loop waits only until the 450-second monotonic deadline; the event limits are ceilings and do not extend that deadline. Therefore, the observed 9,633 parser/insert events are consistent with the 7m30s capture window expiring before the 50,000-event ceiling. The observed count alone is not evidence that the Item loader stopped or reached the end of its category. The capture has no per-event wall-clock timestamps, so the exact end cause cannot be proven retrospectively from the JSONL alone.

The 9,633 events correspond to approximately 21.4 events/second if distributed across the full 450-second window. This is only an average-rate estimate, not a measured event timing profile. The client remaining open after the cleanup warning is consistent with the capture process reaching its timed shutdown while PXG continued running; it does not prove Frida unload/detach completed.

The independent attempt-4 native inventory reports 70,301 ordinary Item slots (IDs 100–70,400), plus 11,420 Creature, 6,543 Effect and 790 Missile slots. Thus the 9,633 Item capture is a partial time-window sample, not the complete Item inventory. The static loader path and attempt-4 inventory are based on the checked-in PE; revalidate against the updated runtime executable before assuming every static RVA/behavior is identical.

Next capture design: retain a fresh output filename, set a longer `--duration` separately from a sufficiently high `--max-events` / `--max-vector-events`, and add explicit elapsed-time/stop-reason reporting before using the result to infer loader completion. Do not overwrite the 9,633-event capture. Before another attach, ensure no previous capture Python process remains; the prior cleanup warning still leaves Frida detach completion unconfirmed.

## Capture termination telemetry added (2026-12-24)

The runtime probe now appends a final `capture_end` JSONL record after the bounded cleanup wait. It records `stop_reason` (`duration_elapsed`, `keyboard_interrupt`, `process_not_found`, or `setup_failed`), requested duration, measured capture elapsed time, event counters, cleanup elapsed time, and whether the cleanup worker actually completed within its timeout. This distinguishes capture-window expiration from a user interrupt and avoids reporting cleanup as successful when the worker remains blocked.

Code commits:
- `feb4f7de94c2ebd643d3a9dc72def0797b2a3ea9` — add capture stop-reason and elapsed-time telemetry.
- `15784687110fa430c105c536da6d69ce63903460` — report actual cleanup-worker completion.

No GitHub Actions run was returned for the latest code commit at the time of this update; do not describe CI as passed. The next local check is `py -m py_compile pxg_capture_thingtype_runtime.py`, followed by a short bounded smoke capture using a new output filename. The existing 9,633-event capture remains unchanged.

## Login-screen transition observed during bounded ThingType capture (2026-12-24)

The user reports that the PXG remains fully operational and that the Frida cleanup warning coincides exactly with the login screen appearing, immediately after the client finishes loading its files. In the short 30-second smoke capture, the console reported:

```text
Warning: Frida cleanup is still blocked after 5.0s; the capture log remains saved.
Summary: {"fatal": 0, "ready": 1, "thingtype_parser_enter": 627, "thingtype_parser_leave": 627, "thingtype_vector_insert": 627}
Stop reason: duration_elapsed
```

Interpretation and limits:
- 627 parser calls, parser returns and vector insertions were observed, with no fatal event reported.
- The capture stopped because its configured 30-second duration elapsed. The event cap was not reached.
- The user-observed timing places the login-screen transition at the same point as the cleanup warning. PXG itself remains open and responsive.
- This temporal coincidence does not prove that the login UI causes the Frida cleanup block, nor that the hook interferes with loading. The warning is emitted because the separate cleanup worker did not finish within its five-second wait.
- The 627 events are a bounded startup sample, not proof of complete Item loading or complete ThingType inventory. The JSONL needs to be retained and analyzed if committed; do not infer missing categories from this count.
- Next investigation should separate the timeline: record the capture start, first/last parser event, login-screen appearance, cleanup start and cleanup completion; then test whether cleanup remains blocked when the capture is stopped at a different point. Avoid another long capture or repeated concurrent attach until the short smoke JSONL and process/session state are checked.

## Distinguishing login transition from Frida cleanup timing (2026-12-24)

The user clarified that PXG remains responsive and that the login screen appears at the same moment as the Frida cleanup warning in the 30-second smoke run. The run ended with `stop_reason=duration_elapsed` and 627 parser-enter, 627 parser-leave and 627 vector-insert events.

Important timing distinction: the capture script starts cleanup only after its configured duration expires (or another stop condition is reached). Therefore, if the login screen appears at approximately the 30-second deadline, the cleanup warning will naturally occur at that same moment. This coincidence alone does not establish that the login screen triggers a Frida bug or that the hook causes the transition. The 627 events are only the observations accumulated during the 30-second window.

Probe instrumentation update: commit `d902c581cd36aaa9dacad322b35da137d4585738` adds a monotonic `capture_elapsed_seconds` value to received events and writes an explicit `cleanup_start` JSONL record with the stop reason and event counts before attempting Frida unload/detach. The existing `capture_end` record remains after the bounded cleanup wait. This gives the next capture a timestamped boundary between data collection and cleanup, without changing game memory or the hook addresses.

Next test should use a fresh output file and a capture duration long enough to continue past the login screen (for example, 90 seconds), with PXG launched under the same `--spawn` workflow. Compare the login-screen time against the event elapsed values and the `cleanup_start` record. Do not use the cleanup warning itself as a login-screen detector. Preserve the 30-second smoke capture unchanged. Before running, ensure no previous capture process is still active.


## JSONL cleanup marker newline correction (2026-12-24)

Reviewing the latest runtime probe after the 627-event smoke capture exposed a serialization defect in the new `cleanup_start` record: its writer appended a literal backslash-n sequence instead of an actual newline. That could concatenate `cleanup_start` and `capture_end` into one invalid JSONL line, even though the captured ThingType events before cleanup remained individually written and valid.

Fixed the writer to append a real newline. This is a log-format correction only; it does not change hook addresses, capture duration, parser behavior, or PXG runtime behavior. The next smoke capture should be checked for independently parseable `cleanup_start` and `capture_end` records.

Code commit: `0f86077f8d7d218168308cf6e34202c57e57762b` — `fix: write cleanup start as valid JSONL`.



## Distinguish hook time from host callback time (2026-12-24)

Review of the elapsed-time instrumentation found an important measurement distinction: a timestamp added only inside the Python Frida message callback is the time the host received/processed the message, not necessarily the instant the native hook executed. Frida message delivery and per-event disk writes can introduce queueing delay under load.

The runtime probe now records `hook_timestamp_ms` with `Date.now()` inside the Frida JavaScript handler for parser-enter, parser-leave and vector-insert events. The Python-side timestamp field is renamed to `host_receive_elapsed_seconds` to make its meaning explicit. Compare hook timestamps for event ordering/rate; use host receive elapsed only to diagnose callback backlog. This is wall-clock milliseconds from the injected JavaScript runtime, not a monotonic clock, so it should not be used to measure precise duration across system clock adjustments.

Code commit: `9e68605dddf0f484cb072b3d53484a024be46aa0` — `feat: timestamp ThingType events at hook execution`.

## Login state confirmed for the extended startup capture (2026-12-24)

The user confirmed that when the login screen appears, the client has finished loading its resources and is idle awaiting credentials. This resolves the earlier ambiguity about the 90-second run: the 1,676-event JSONL is a time-bounded startup capture that may have ended during resource loading or near the transition to the login screen. Its event count alone cannot show whether all Item ThingTypes were parsed, because the capture ended at the configured 90-second deadline and did not wait for the login-idle state.

The next experiment should keep the same spawn-from-start instrumentation but extend the observation window to 300 seconds, leaving the PXG client open at the login screen for the remainder of the capture. Use a new JSONL filename and keep both event ceilings high (50,000) so neither is the limiting factor. The key comparison is whether any ThingType parser/vector events occur after the login screen is visible, and whether new category enum values (1 Creature, 2 Effect, 3 Missile) appear. If the event stream becomes idle after login, that is evidence about this startup path only; it does not establish that other categories are never loaded by later game actions or other resource paths.

The previous 90-second capture and its cleanup warning remain valid evidence. The cleanup warning is emitted after the capture deadline when the script attempts unload/detach; it is not a signal that the client loading was cancelled. PXG continuing to the login screen is consistent with the capture ending independently of the game process.

## Five-minute ThingType capture through the login-idle window (2026-12-24)

New user capture: `Saidas/pxg_thingtype_login_idle_300s_20261224.jsonl` (15,625,016 UTF-8 characters; 7,480 JSONL records; blob SHA `45e059c6b5f10d318636f5b10341d75ee94ea6b2`).

Validation:
- 1 ready, 2,493 parser-enter, 2,492 parser-leave, 2,492 vector-insert, 1 cleanup_start and 1 capture_end; zero malformed JSON lines.
- All parser-enter sequence values are continuous from 1 to 2,493, all on thread 31428.
- Every captured parser event is category enum 0 (Item). IDs are continuous from 100 through 2,592, with no gaps or duplicates.
- All 2,492 completed parser calls have matching parser-leave and vector-insert evidence. All insertion checks passed: zero slot formula mismatches, zero stored-pointer mismatches and zero read errors.
- The final parser-enter (sequence 2,493, Item ID 2,592) has no matching leave/insert because the capture deadline arrived while that call was in progress. This is a boundary-truncated final event, not evidence of a parser failure.
- Hook timestamps span 290.181 seconds, from 2026-12-24 13:17:08.514Z to 13:21:58.695Z. Inter-event gaps: median 0.106 s, p95 0.193 s, maximum 0.328 s. Events appear in every 30-second bin across the five-minute window (counts: 273, 320, 293, 317, 228, 196, 283, 206, 208, 169). Thus the hooked parser remained active throughout almost the entire capture, not only at startup.
- The run ended as requested: `stop_reason=duration_elapsed`, measured capture 300.231 s. Cleanup remained unconfirmed after 5.014 s (`cleanup_completion_confirmed=false`); this does not invalidate the already-written JSONL or indicate that PXG closed.

Interpretation:
- The parser continued processing Item ThingTypes throughout the five-minute capture. If the login screen appeared before the end of this interval, this demonstrates parser activity after the login transition; the exact UI transition timestamp was not recorded in the JSONL, so the duration of post-login activity must be correlated with the user's observation.
- The capture still contains only category 0 (Item); no Creature, Effect or Missile parser calls were observed at this hook during this run.
- IDs 100..2,592 are only the observed prefix of the Item category. They do not represent the full Item inventory and must not be treated as a complete export.
- The capture's first parser event begins about 10 seconds after host capture start, while host callback receipt continues to about 300 seconds. Hook timestamps, rather than host receive timestamps, were used for parser event timing.

Next: correlate the approximate moment the login screen appeared during this five-minute run. If it appeared early (for example within the first 30-90 seconds), the remaining continuous parser events establish that this parser path continued after login. Then investigate why this single Item parser callsite is processing a long stream while categories 1-3 remain absent; do not yet infer that the other category vectors are not loaded by the client.

## Manual login-visible marker for parser capture (2026-12-24)

Because the five-minute JSONL does not contain a UI-state timestamp, the capture script now supports an optional manual marker file:
- New argument: `--login-marker-file PATH`.
- While capture is active, the Python loop checks the path every 250 ms. When the file first appears, it appends one valid JSONL record with `kind=manual_marker`, `marker=login_screen_visible`, wall-clock `timestamp_ms`, and `host_receive_elapsed_seconds`.
- This deliberately uses a human observation (user creates the file when the login screen is visible), rather than guessing an undocumented PXG UI function or adding an unverified native hook.
- The marker is written directly by the host script and does not require Frida agent instrumentation. It does not alter the PXG process or game files.

Suggested next run:
```powershell
Remove-Item Saidas\pxg_login_visible.marker -ErrorAction SilentlyContinue
py pxg_capture_thingtype_runtime.py --spawn --duration 300 --max-events 50000 --dump-bytes 0x100 --capture-vector-insertions --max-vector-events 50000 --login-marker-file Saidas\pxg_login_visible.marker --output Saidas/pxg_thingtype_login_marker_300s_20261224.jsonl
```
Keep the capture terminal running. As soon as the login screen is visible, open a second PowerShell window in the repository directory and run:
```powershell
New-Item -ItemType File -Path Saidas\pxg_login_visible.marker -Force
```
This gives an approximate login transition timestamp (polling resolution 250 ms). The client should remain open until the capture ends. Use a fresh output file for every run.

## Login transition capture — revised interpretation (2026-12-24)

The user clarified the observed runtime behavior: ThingType parser calls stop when the login screen appears. Therefore, the purpose of the manual login marker is **not** to search for parser calls after login or to classify a long post-login interval. It is to timestamp the visible login transition and compare it against the final parser activity.

For the next capture:
- Start PXG suspended under Frida so startup parsing is observed from the beginning.
- Create the marker file manually as soon as the login screen becomes visible.
- Identify the final `thingtype_parser_enter`, matching `thingtype_parser_leave` and `thingtype_vector_insert`, and compare their hook timestamps with the marker timestamp.
- Check whether the final parser call completed and whether its vector insertion was recorded. Distinguish a genuine final completed call from a capture cut-off or event-cap truncation.
- Check whether any parser events occur after the marker, but treat zero post-marker events as a consistency check, not the main objective.

The marker is written by the host polling loop at 250 ms intervals, so its timestamp has up to approximately 250 ms of observation delay. It does not instrument the login UI itself. The user's observation that parser activity stops at login is a working runtime observation to test against the capture, not yet a conclusion about whether every required ThingType or category was fully loaded.

The earlier five-minute idle capture cannot establish the login boundary because it did not include a login marker. Its 2,492 completed calls remain valid observations, but must not be interpreted as the final startup parser count.



## Confirmed login transition at capture duration boundary (2026-12-24)

The user has now explicitly confirmed that when the runtime probe reports `Stop reason: duration_elapsed`, PXG proceeds to / displays the login screen. For the current startup workflow, the configured capture deadline is therefore a usable operational boundary for the login transition; a separate visual detector or manual marker-file workflow is not needed to identify that boundary in these runs.

Interpretation:
- `duration_elapsed` is still the probe's own stop condition, not a native PXG login event. The association with the login screen is based on the user's direct runtime observation.
- The `cleanup_start` record is the best JSONL boundary for when the probe stopped collecting events and began Frida cleanup; `capture_end` is written after the bounded cleanup wait. Use these records and the final parser-enter/leave/vector-insert timestamps to audit the last captured parser operation.
- Do not interpret the Frida cleanup warning as the cause of the login transition. The warning means the cleanup worker did not finish within its wait; it is temporally downstream of the capture deadline.
- The earlier manual marker-file feature remains available for experiments where the capture duration is intentionally allowed to continue beyond the login transition, but it is unnecessary when using the confirmed duration-boundary workflow.
- This confirmation establishes the observed relationship for the user's current launch procedure. It does not, by itself, prove that the parser's final event is the final ThingType loaded by every resource subsystem or that all four ThingType categories have been captured.

Next: use a fresh capture with a duration chosen to end at the observed login transition, then inspect the last parser-enter and its matching parser-leave/vector-insert. Preserve the JSONL and compare the final completed ID/count against the prior runs.


## Static ThingType vector consumer investigation (2026-12-24)

A focused static investigation separated two vector layers that must not be conflated:

- The ThingTypeManager category-vector getter at RVA `0x285070` computes `this + 0x60 + category * 0x18`: Item `+0x60`, Creature `+0x78`, Effect `+0x90`, Missile `+0xA8`. It selects a category's collection of ThingType pointers; it does not resolve the frame KIDX values inside an individual ThingType.
- The parser's per-ThingType frame-reference vector begins at `ThingType+0xB0`, with begin/end/capacity at `+0xB0/+0xB8/+0xC0`. Entries are 12-byte native records containing U32 KIDX/A/B.
- The parser reads the corresponding wire record as U32 KIDX + U16 A + U16 B (8 bytes) and copies both namespaces into the same native vector. The parser's copy loop does not perform low/high namespace dispatch.

The prior native PE artifact `17724482618` predates the full function-context export for the `+0xB0/+0xB8/+0xC0` candidate scan. Commit `9cda8a5b1bb7324ead09d5c07aa86e84582aa36e` extends `pxg_scan_native_pe_loader_xrefs.py` to export full containing-function disassemblies as `thingtype_vector_field_functions.json`, so base-register provenance and call context can be inspected instead of treating a matching displacement as proof.

Detailed report: `Saidas/pxg_native_thingtype_vector_consumer_investigation_20261224.md`.

No native KIDX consumer or low/high dispatch branch is claimed yet. The next static step is to regenerate the scanner artifact from the current checked-in `pxgme.exe`, classify candidate field accesses by proving their base is a ThingType pointer, and then follow the relevant callers/callees. A narrowly targeted runtime hook should only be added after that static narrowing; no generic parser recapture is needed for this phase.


### First native vector-field scan metrics and artifact correction (2026-12-24)

The scanner run generated 17,294 candidate memory operands across `+0xB0/+0xB8/+0xC0`, grouped into 2,539 containing functions, with zero truncated disassemblies. The candidate CSV shows 13,120 `RSP`-based occurrences; these are stack-local false positives for the ThingType hypothesis. Excluding obvious `RSP/RBP` bases leaves 3,948 instructions in 1,109 functions, but non-stack bases still require provenance checks. A preliminary shortlist of 81 functions touches all three offsets; none is yet confirmed as a ThingType consumer.

The initial workflow artifact omitted the generated `thingtype_vector_field_functions.json` because its upload allowlist did not include the file. Commit `a4e165263a23811f49994a17ad6c31132ee2f167` fixes the artifact path. Workflow run 26 validates that correction. The detailed metrics and limitations are recorded in `Saidas/pxg_native_thingtype_vector_consumer_investigation_20261224.md`.

Do not treat displacement matches, non-stack base registers, or the 81-function shortlist as proof of KIDX resolution. Next step: inspect the newly published full function disassemblies and establish base-register provenance before identifying any consumer or low/high dispatch.


### Full-context artifact triage: offset collisions confirmed (2026-12-24)

Workflow run 26 (`51600258008`) completed successfully and published artifact `17773956858`, including the full `thingtype_vector_field_functions.json` export (2,539 functions; no truncated function records). Initial disassembly inspection found concrete offset collisions: RVA `0x780C0` treats `[RBX+0xB0]` as a pointer to a secondary structure, while RVA `0x86C30` initializes and walks a sentinel-linked structure rooted at `RSI+0xB0` and uses `+0xC0` numerically. Neither is promoted as the KIDX consumer. This confirms that displacement matches, including non-stack bases and three-offset matches, are insufficient without proving that the base register is the parsed ThingType pointer and that the function iterates 12-byte KIDX/A/B records. No resolver or namespace dispatch is identified yet. Detailed evidence: `Saidas/pxg_native_thingtype_vector_consumer_investigation_20261224.md`.


Additional triage from workflow artifact `17773956858`: RVA `0x83430` is a generic dynamic-array storage-management routine (begin/end/capacity comparisons, allocation/copy, pointer rewrites) without KIDX/A/B interpretation; RVA `0x7A880` treats the same offsets as floating-point values. Thus even a three-offset vector-header match is insufficient. Follow generic helpers only from callers whose base object is independently proven to be a parsed ThingType.


### Confirmed ThingType KIDX consumer found (2026-12-24)

Static full-context analysis identified RVA `0x28DC40..0x28E27C` as a confirmed reader of the per-ThingType frame-reference vector. It reads the pattern/count fields at `+0x70..+0x80`, computes the vector entry count from `(+0xB8 - +0xB0)/12`, checks the selected index, and forms the record address with a 12-byte stride. It loads the record's first U32 (KIDX) and passes it in `R8D` to RVA `0x29D2F0`. It then passes the record tail at `record+4` to RVA `0x23E870` on the successful path, so A/B processing follows the KIDX lookup. The function's error path contains the text `invalid sprite index %d for thing %d`.

This is the first confirmed native path from a ThingType's stored KIDX to a downstream lookup routine. The low/high namespace dispatch and KDAT recursion are still unknown; do not claim that RVA `0x29D2F0` implements either until its body is inspected. The scanner now exports direct callees of RVA `0x28DC40` in `thingtype_kidx_consumer_callees.json` (scanner commit `6e4e7aa4ab726c568a00f8281cc6eb00756ff9da`; workflow upload commit `c5750ee8932013e581a28eafea58839eb3bcb03f`).


## Downstream KIDX lookup body inspected — namespace still unresolved (2026-12-24)

The corrected native PE workflow run `51604586828` passed and published artifact `17776396856`. It confirms the previously identified ThingType consumer `0x28DC40..0x28E27C` and resolves its direct callee `0x29D2F0` as a complete PE runtime function (`0x29D2F0..0x29D8A2`, 1,458 bytes, no truncation). The consumer calls it at `0x28DD61` and `0x28DFB5`, passing the stored KIDX in `R8D`.

The resolver uses that KIDX as a key in a bucketed lookup with collision-chain traversal and a linked-list fallback. On a hit, it selects a payload entry, allocates an output buffer, and copies bytes into it. On a miss, it calls `0x29C9F0` with KIDX and ThingType/category context. This is a real keyed lookup/materialization path, not a simple KIDX-to-sprite arithmetic transform.

**Still unresolved:** no explicit branch against boundary 2967 (`0xB97`) is visible in this body. The code does not yet prove low-KIDX KDAT recursion or high-KIDX SPR-parent resolution. The immediate next targets are `0x29C9F0` and the initialization/population sites for the bucket table and fallback list. The downstream `0x23E870` path manipulates packed pixel payloads after lookup; its A/B semantics are not assigned yet.

Detailed instruction-level evidence and limitations: `Saidas/pxg_native_thingtype_vector_consumer_investigation_20261224.md`. No final SPR/DAT pair is claimed.


## KIDX lookup-miss path narrowed to indexed file loading (2026-12-24)

The lookup miss from `0x29D2F0` reaches `0x29C9F0` (range `0x29C9F0..0x29D2E9`, 2,297 bytes). Its disassembly shows a zero-index null return, derivation of resource-key values from a supplied context object, global cache lookup, and a load/decompression path. Embedded diagnostic strings decode to `file not found for index: %d` and `failed to uncompress data`. The function calls `0x8093B0` with a data pointer and size before publishing the resulting object through the output pointer.

This is evidence for an indexed file/resource loader behind the KIDX lookup miss. It is **not yet proof** that the file is KDAT, that low KIDX values recursively expand, or that the native resolver dispatches at boundary 2967. The next task is to inspect `0x29C9F0`'s callees, especially the resource-key derivation and data-load/decompression functions, then identify the cache/table initialization path.

Scanner export: commit `c6422bf4000ce77dc57145bff3dd08b68e26b8a3`; artifact allowlist: `2c3ff8249a1abd2c4e4e547882bee391394f53fe`. Workflow run `51609021847` is the validation run; its artifact is pending. Detailed analysis: `Saidas/pxg_native_thingtype_vector_consumer_investigation_20261224.md`.


The same commit's compile/audit workflow `51610872193` passed and regenerated the parser-observed low-KIDX graph (artifact `17779215066`, status PASS): 9,167 total reference rows, comprising 2,713 low-KIDX object references and 6,454 high-KIDX SPR-parent references. Of the low-KIDX rows, 2,712 target object indices resolve and one does not; source mapping is available for 1,091 rows, producing 847 distinct resolved edges from 45 source KDAT objects and 1,240 ThingType IDs. The remaining 1,622 low-KIDX rows lack source-object mapping. These are parser/KDAT crosswalk observations, not proof of native recursive expansion; do not flatten them into production SPR/DAT output. Detailed counts and limitations: `Saidas/pxg_native_thingtype_vector_consumer_investigation_20261224.md`.

The dedicated fallback-callee export is now validated. Workflow run `51609042100` completed successfully and published artifact `17776324658`, which contains `thingtype_kidx_fallback_callees.json` with the full `0x29C9F0` body (2,297 bytes, 479 instructions, no truncation) and 35 direct callees. Run `51609021847` also passed but its artifact predates the workflow allowlist update, so it does not contain the new fallback report.

The new callee analysis confirms `0x46FCA0` is a byte-stream reader, `0x8093B0` is only a wrapper around `0x809240`, and `0x240240` builds a size-based buffer object from two U32 fields. The fallback also derives additional values using XOR constants `0xDEADBEEF` and `0xBABACA11`; `0x4BA2B0/0x4BA2D0` form and process a state over 64-byte blocks, consistent with a hash/checksum-like transform but not yet identified. These observations narrow the indexed-resource load path but do not prove KDAT identity, recursive low-KIDX expansion, or dispatch at boundary 2967. Next: inspect `0x809240`, then trace resource/cache initialization and compare loaded bytes with the parsed KDAT corpus.

Detailed instruction-level evidence: `Saidas/pxg_native_thingtype_vector_consumer_investigation_20261224.md`. No final SPR/DAT pair is claimed.

## Native KIDX fallback decompression path narrowed (2026-12-24)

Static disassembly now follows the missing-key fallback at `0x29C9F0` into wrapper `0x8093B0` and its nested routine `0x809240`. The nested routine is 368 bytes and fully decoded. Its three-call pattern (stream initialization with version/size, repeated processing with flush zero, cleanup) and status handling (0, 1, 2, -5, -3) strongly match zlib's `inflateInit_`, `inflate`, and `inflateEnd` API family. This is the first concrete evidence that the missing-KIDX path decompresses a resource payload, rather than merely performing a key lookup or copying raw bytes.

Evidence artifact: workflow run `51610871994`, artifact `17777748177`; fallback callsite `0x29CBF1`, nested routine `0x809240..0x8093B0`. Scanner change to export the nested routine's direct callees: commit `b9b1efee650d5e895c8e8fc89d7756fdc03d7b4a`.

Still unknown: whether the decompressed resource is KDAT, the exact version/framing, input/output buffer semantics, and whether the routine is invoked for all low KIDX values. The namespace boundary at 2967 and recursive low-KIDX expansion remain unproven. Next artifact should contain full bodies for `0x802830`, `0x8029F0`, and `0x804F20`; compare the resulting byte stream with the known decrypted KDAT export before changing any production exporter.


The same fallback artifact also narrows the compressed record: it reads two U16 values (each XOR `0xFACE`) as image dimensions, reads a U32 compressed-byte length (XOR `0xBABACA11`), copies exactly that many following bytes from the stream, then inflates into a buffer with capacity `width * height * 4`. The direct stream helpers are `0x470130` (U32 read) and `0x46FCA0` (byte copy). This strongly identifies the fallback as a compressed four-byte-per-pixel image loader. Container ownership remains unresolved: do not label the stream KDAT or SPR until its source path and resource index mapping are proven.


### Native fallback identified as the SPR parent-image loader (2026-12-24)

The missing-KIDX fallback's stream record is now cross-validated against the recovered SPR corpus. Its native code reads two XOR-encoded U16 dimensions, an XOR-encoded U32 compressed length, then exactly that many compressed bytes, and inflates to `width * height * 4` RGBA bytes. The repository's 45 decrypted SPR shards contain 294,858 parent records, all reported as valid ZLIB payloads with exact RGBA sizes. The 500-entry native decompression capture has 500/500 successful outputs; its first four IDs/sizes (145360/469, 145361/1666, 145362/2940, 145363/2725) match shard-13 outer-record ordinals 2097–2100 byte-for-byte, with dimensions 17x19, 38x44, 52x68 and 54x71 and exact decoded sizes 1292, 6688, 14144 and 15336. The trace-v3 audit independently confirms this first-four match.

This identifies fallback `0x29C9F0` as the SPR parent-image loading path, not the parser for KDAT FF FF object groups. It does **not** yet settle how low KIDX object keys are registered/resolved before the fallback. Next: inspect `0x802830`, `0x8029F0`, `0x804F20` and trace KDAT cache population/lookup in `0x29D2F0`.


### zlib inflate engine confirmed in native fallback (2026-12-24)

Workflow run `51612194480`, artifact `17778787804`, exported the direct callees of wrapper `0x809240`: initializer `0x802830` (286 bytes; validates version prefix `'1'` and stream size `0x58`), inflate engine `0x8029F0` (9,516 bytes, fully decoded, DEFLATE block/Huffman state machine, calls fast helper `0x809440`), and cleanup `0x804F20` (149 bytes, releases state). This confirms a zlib-derived streaming inflate implementation, not just a status-code resemblance. Exact library version and source-file path are still unresolved.


### KDAT A/B fields are signed pixel-space destination offsets (2026-12-24)

ThingType consumer `0x28DC40` passes A/B at `record+4` to `0x23E870` after resolving KIDX. The caller supplies source origin `(0,0)` and clip sentinel `(-1,-1)` (no extra clip rectangle); destination dimensions come from the ThingType-sized image object. The blitter calculates destination start `(max(A,0), max(B,0))`, source start `(max(-A,0), max(-B,0))` (plus caller source origin), and clips width/height to source, destination and caller bounds. It then copies/composites RGBA pixels. Therefore A is the horizontal destination offset (X) and B is the vertical destination offset (Y), in pixel units. Positive values move the parent image right/down; negative values clip leading source pixels and begin at destination zero. The ThingType consumer passes blend mode 4.

The 77,931-entry multi-reference manifest fully joins to the all-shard KIDX parent map. Naive `A < parent_width` / `B < parent_height` tests fail for 1,062 X and 895 Y entries because A/B are destination offsets, not source crop origins. These failures are not invalid references. The exact alpha/blend arithmetic for mode 4 still needs independent replication before byte-identical output.



The parser now also proves the destination frame size source: parser RVA `0x28ECD0` reads two U8 values at `0x290E68/0x290E73` and stores them as U32 at ThingType `+0x4C/+0x50` (`0x290E93/0x290E97`). Consumer `0x28DC40` loads this pair and passes it to image initializer `0x240240`; the resulting image object stores width/height at `+0x30/+0x34` and RGBA storage at `+0x18`. This confirms the destination frame canvas is sized from ThingType's parsed U8 dimensions (subject to a still-unresolved scale constant). Combined with A/B semantics, native signed X/Y destination placement and destination dimensions are now known; exact mode-4 blending, group ordering and frame ownership remain.



### Direct ThingType frame-reference capture added (2026-12-24)

Updated `pxg_capture_thingtype_runtime.py` with opt-in `--capture-frame-references`. At parser return it reads the parsed ThingType's width/height (`+0x4C/+0x50`), five pattern/count bytes (`+0x70..+0x80`), and the complete native vector at `+0xB0/+0xB8/+0xC0`, exporting each 12-byte `KIDX/A/B` record. It validates vector byte length and the five-field product, with a 4,096-record safety cap. `pxg_analyze_thingtype_parser_capture.py` now adds dimension/reference counts and writes a flattened `thingtype_frame_references.csv` linking each KIDX/A/B to category and ThingType ID. Candidate namespace labels remain explicitly provisional.

Run instructions and validation gates: `Saidas/pxg_native_thingtype_frame_reference_capture_20261224.md`.

This is the next required local capture to close the direct KDAT-object-to-ThingType association and build the per-frame composition inputs without relying on the incomplete parser byte-interval crosswalk. Python CI is running for the capture/analyzer changes; do not treat them as validated until the latest workflow run passes.


The ThingType consumer passes blend mode 4 to `0x23E870`. Its mode-4 branch is high-confidence straight-alpha source-over: `Aout = As + Ad*(1-As)`, `Cout = (Cs*As + Cd*Ad*(1-As))/Aout` when output alpha is nonzero, then float-to-byte truncation and pixel packing. First layer over transparent destination reduces to the source pixels; overlapping later references blend in reference order. Exact channel order/constants/zero-alpha edge cases still require native output comparison.


PE string scan workflow `51614185443` / artifact `17780900119` finds embedded zlib `1.3.1` strings, including explicit `deflate 1.3.1` and `inflate 1.3.1` copyright strings. The native inflate engine is therefore identified as bundled zlib 1.3.1 with high confidence. The exact initializer version-string pointer at RVA `0x10E4000` is not yet matched, and no literal `things.spr` path was found in the 64-bit executable; resource stream selection remains unresolved.


Added `pxg_native_blit_geometry.py` to reproduce the `0x23E870` source/destination rectangle calculation from signed A/B offsets. It is geometry-only and does not yet perform pixel compositing. Its self-test is now part of the Python workflow; latest CI run is pending.


### Default SPR resource family identified from Lua loader (2026-12-24)

LuaJIT root prototype 19 captures `/assets/things/` in R0; child prototype 1 calls `g_sprites.loadSpr("/assets/things/things")`. Child prototype 2 calls the separate `g_things.loadDat("/assets/things/things")`. The repository contains 45 SPR shards `assets/things/things0.spr` through `things44.spr`, plus `things.kdat` and `things.kidx`. The native fallback record and 500-capture cross-check identify the image payload as the outer SPR parent record format, so the `0x29C9F0` path is strongly tied to the `g_sprites.loadSpr` shard family. Exact native shard enumeration/open order and KIDX-to-stream offset lookup remain to be disassembled; the Lua wrapper passes only the base path.


Native consumer `0x28DC40` also reveals the mixed-radix vector index: `i = ((((L*Pz + Z)*Py + Y)*Px + X)*F) + phase`, using ThingType fields `+0x70/+0x74/+0x78/+0x7C/+0x80). The observed path zeroes the phase term, and the layer input is reduced modulo L. This implies vector order phase-fastest, then X, Y, Z, layer. Caller argument naming and nonzero animation-phase paths remain to be verified.



### Exact native ThingType-to-KDAT group matcher added (2026-12-24)

Added `pxg_crosswalk_native_thingtypes_to_kdat_groups.py`. It compares each complete native parser vector's ordered `(KIDX,A,B)` tuples against individual KDAT frame groups and, secondarily, concatenated groups per KDAT object. A single-group exact match is accepted only when all five pattern/count fields and sprite count also match. Duplicate signatures remain ambiguous; concatenated-object matches are labeled weaker candidates because physical group order is inferred. The script emits a per-ThingType crosswalk and summary JSON. Its self-test is wired into Python CI; the crosswalk self-test is pending in workflow run `51616212128`.



### Current generation gate

The native composition path now has these pieces: ThingType frame dimensions from parser fields `+0x4C/+0x50`; per-reference KIDX/A/B vector at `+0xB0`; signed pixel-space destination offsets A=X/B=Y; vector mixed-radix order; parent-image loading through the `g_sprites.loadSpr("/assets/things/things")` resource family; and high-confidence source-over blend mode 4. The geometry helper reproduces the native clip rectangle.

The remaining immediate gate is the direct local parser capture and exact sequence crosswalk to KDAT frame groups. Once that produces unambiguous category/ThingType-to-group mappings, the next implementation is per-frame RGBA composition using the native placement geometry and blend mode, followed by the existing Redemption 10.98 DAT writer and SPR validation. Animation-phase call paths, exact blend byte behavior, attribute completeness, and final runtime validation remain open.


The KDAT multi-group manifest has 7,606 group rows, 6,467 unique ordered KIDX/A/B sequences, and 486 duplicate signatures (maximum multiplicity 160). The matcher was hardened to use the five pattern/count fields plus sprite count to disambiguate identical vector sequences; unresolved duplicate matches remain explicitly ambiguous.


The exact group matcher now also joins matched KDAT object indices to the existing old-to-new Item-ID candidate crosswalk and reports whether the candidate new Item ID equals the captured native Item ThingType ID. This is a separate validation signal only; it does not assign IDs or promote the candidate mapping automatically.



### Native A4 Animation type and consumers identified (2026-12-24)

Case 164 / tag `0x00A4` now has RTTI: parser node vtable `0x121D980` resolves to `stdext::any::holder<Animation>`. Its payload is U8 at `+8`, bool at `+0xC`, U16 at `+0xE`. Consumers `0x33A900`, `0x33AC30`, and `0x2D8D40` use the U16 as a per-frame time interval, multiply it by the ThingType count field at `+0x7C`, and use the bool to choose clamped versus wrapping phase behavior. The first U8 is compared with 1 to select special elapsed-time handling; its exact loop-count/mode convention remains open. This is a concrete bridge toward Redemption Animator, not yet a complete serialization mapping. Details: `Saidas/pxg_kdat_a4_animation_tail_audit_20261223.md`.

The Redemption 10.98 writer contract is now compared explicitly: `Animator` expects async byte, signed loop count, start phase, and one min/max duration pair per phase. A4 offers candidate loop-count/mode, clamp-wrap bool, and a single U16 frame interval; repeating `[delay,delay]` is a plausible duration conversion, but async equivalence and start-phase source remain unproven. Do not serialize this candidate mapping yet.


### Native case 117 ThingAnimationTypes layout recovered (2026-12-24)

Parser case 117 / candidate KDAT tag `0x0075` reads U16 count, then `count` U32 values, then U16 and U8->bool. RTTI resolves the 0x28-byte node to `stdext::any::holder<ThingAnimationTypes>`, linked at ThingType `+0x3A8`; its payload is a U32 vector plus trailing U32 and bool. Native consumers currently only establish presence checks, not the vector semantics. A physical KDAT gap audit is still needed to confirm tag occurrence boundaries. Keep this metadata opaque; do not map to Animator start phase yet. See `Saidas/pxg_native_case_object_layouts_20261223.md`.

A dedicated physical-gap scanner `pxg_audit_kdat_case117_thing_animation_types.py` now tests the parser-derived 0x0075 wire shape (`U16 count`, `count*U32`, `U16`, `U8->bool`), exports all candidate vector values and reports exact-gap-tail matches. Its self-test is wired into Python CI; the full KDAT audit is pending. The structure is preserved as opaque ThingAnimationTypes metadata until consumers reveal its meaning.

The Frida capture now optionally reads the native `Animation` node at ThingType `+0x520` and `ThingAnimationTypes` node at `+0x3A8`, including the U8/bool/U16 payload, U32 vector, trailing U16 and bool. The analyzer exports these fields into `parser_thingtype_candidates.csv` and summary counts. The capture command in `Saidas/pxg_native_thingtype_frame_reference_capture_20261224.md` now includes `--capture-animation-metadata`.

The first case-117 gap-only audit found zero 0x0075 candidates in the true inter-group gap manifest. This is not evidence that the attribute is absent; it may be embedded inside KDAT object segments. The scanner has been extended to scan the entire decrypted KDAT and attribute candidate offsets to physical object segments; CI is running this full scan.

A second exact crosswalk, `pxg_crosswalk_native_animation_to_kdat_a4.py`, now matches captured Animation nodes (`phases`, U8 mode, normalized bool, U16 delay) to KDAT `0x00A4` tail records and separately checks candidate Item-ID equality. It is wired into CI and will run automatically when the native parser capture analysis CSV is committed. Its self-test and workflow integration are pending validation.

The full decrypted-KDAT case-117 scan passed CI in run `51618921690` (artifact `17780983961`): 820 raw `0x0075` occurrences, 735 structurally decodable candidates, 286 candidates fitting within mapped object segments, 273 with bool byte 0/1, and zero ending exactly at a segment boundary. This is still only candidate discovery; the high false-positive surface means we need the exact ThingAnimationTypes vector captured at runtime and a byte-for-byte payload search before mapping any object to a ThingType.


## Current PXG reverse-engineering checkpoint (2026-12-24 15:56 UTC)

- Frida parser capture plus Animation/ThingAnimationTypes metadata instrumentation and analyzer self-tests passed Python CI run `51618575698`.
- Native blit geometry and exact ThingType-to-KDAT group crosswalk tests passed run `51618151600`.
- Full decrypted-KDAT case-117 scan and artifact upload passed run `51618921690` / artifact `17780983961`; results are candidate-only and require runtime byte-for-byte matching.
- Native Animation-to-KDAT-A4 crosswalk self-test and conditional workflow integration are being validated in runs `51619330367` and `51619366531`.
- The only immediate operation that cannot be completed by GitHub CI is the local PXG Frida capture. The exact PowerShell command is in `Saidas/pxg_native_thingtype_frame_reference_capture_20261224.md`; it now captures frame references and both animation metadata nodes.


The native Animation/KDAT A4 crosswalk self-test passed in workflow run `51619366531`; the same run also passed the ThingType/KDAT group crosswalk and case-117 scanner self-tests. The workflow now conditionally runs both crosswalks after rebuilding the KDAT A4 occurrence export whenever the parser capture analysis CSV is present.

The A4 tail audit contains 1,345 exact six-byte records across 352 distinct KDAT object indices; 1,277 rows have a candidate native Item ID. Their `(phases, U8, bool, U16)` key space has 286 unique keys, 141 duplicated keys, and maximum multiplicity 91. The native Animation crosswalk therefore needs the captured ThingType ID plus candidate Item-ID equality to resolve repeated signatures; it must not use the animation tuple alone as a ThingType assignment.

The native Animation-to-A4 crosswalk now separates object-level disambiguation from group-record-level disambiguation. Matching the candidate Item ID may isolate one KDAT object, but multiple identical A4 tail records can still exist inside that object; those remain explicitly ambiguous.

Correction to case-117 object layout: the native parser allocates 0x28 bytes and does not store a next pointer at `+0x28`. It passes the previous ThingType `+0x3A8` pointer separately to helper `0x28B8B0`. This is consistent with replacement/cleanup of a prior type-erased holder, but the helper body remains to be disassembled. The Frida capture reads only the current node snapshot, avoiding an out-of-bounds read.

CI integration safeguard: the native ThingType crosswalk outputs are now uploaded as a separate artifact only when `parser_thingtype_candidates.csv` exists. This prevents the regular KDAT audit artifact from failing before the user's local capture has been committed.

A recent analyzer self-test caught a missing `as_int` helper in the new ThingAnimationTypes summary aggregation. It has been corrected to use the captured integer field directly in commit `b9a7492`; the rerun is pending. The capture code itself was not implicated by that failure.

The scanner extension that exports native helper RVA `0x28B8B0` compiled and passed its parser RTTI/getThingTypes/Frida probe self-tests in workflow run `51620385721`; the full two-executable scan is still running. This will establish whether the previous type-erased holder is destroyed/replaced or retained elsewhere.

The native RTTI vtable-method report independently confirms the holder layouts: `ThingAnimationTypes` destructor `0xBAF840` and copy constructor `0xCA7770` operate on a `0x28`-byte holder with a U32 vector; `Animation` destructor `0xBAF9B0` and copy constructor `0xCA7AB0` operate on a `0x10`-byte holder with an eight-byte payload. Neither has an in-node link pointer. The `0x28B8B0` helper receives the prior holder after replacement and is consistent with a type-erased assignment/cleanup path, pending its own body.

The first scanner run `51620385721` resolved helper `0x28B8B0` in the PE runtime-function table as a 17-byte function (`0x28B8B0..0x28B8C1`), with no lookup error. The JSON disassembly was generated but its path was missing from the artifact allowlist; workflow commit `495b352` now includes it, and a rerun is pending. The helper's behavior remains unclassified until its instructions are inspected.

Analyzer fix validation: Python workflow run `51620792400` passed after replacing the missing helper call; the regular KDAT audit artifact uploaded successfully, and the conditional crosswalk artifact was correctly skipped because the local parser capture CSV has not yet been committed. Scanner rerun `51621299515` is now running with the helper disassembly path included in the artifact.

A stricter filter on full-file case-117 candidates leaves 75 records, but every one has an empty U32 vector and bool zero; 65 are repeated inside object index 525 at regular offsets. There are zero non-empty candidates under the conservative shape filter. Treat these as coincidental padding patterns, not case-117 hits. The exact runtime capture remains the decisive way to test whether this attribute is present in the loaded ThingTypes.

A third crosswalk, `pxg_crosswalk_native_thing_animation_types_to_kdat.py`, now constructs the exact case-117 wire payload from the runtime-captured ThingAnimationTypes vector and searches the decrypted KDAT byte-for-byte, then attributes matches to physical object segments and checks candidate Item-ID equality. It is wired into the same conditional CI crosswalk step; self-test validation is pending.

New A4 consumer interpretation: native consumers `0x33A900` and `0x33AC30` show the first U8 is a mode flag, not loop count; mode 1 applies a ThingType `+0x59` U32 time offset. The bool is clamp-versus-wrap (candidate OTClient loop_count 1 versus 0), and the U16 is fixed per-phase delay with a 250 ms zero fallback. OTClient async remains unresolved because native code uses global time plus an optional per-ThingType offset. The capture now needs to include ThingType `+0x59` to test whether that offset maps to start_phase.

The Frida capture and analyzer now also record the U32 at ThingType `+0x59`, which native animation consumers use as a time offset when the A4 mode U8 equals 1. The analyzer exports its per-value distribution to help determine whether it can be represented as an OTClient start phase.

The native Animation/KDAT A4 crosswalk now derives a candidate start phase from the captured ThingType `+0x59` time offset modulo total duration and reports the residual milliseconds. A nonzero remainder means OTClient's integer start_phase alone cannot represent the native offset exactly. It also exports candidate loop_count (0 for wrap, 1 for clamp) and fixed per-phase durations; async remains unresolved.

The rerun artifact `17783240715` contains the exact 17-byte helper `0x28B8B0..0x28B8C1`: it tests RCX, returns if null, otherwise loads the old holder's vtable and tail-jumps to vtable slot `+8` (virtual destructor). This proves the parser replaces and destroys the previous type-erased Animation/ThingAnimationTypes holder; it does not maintain a linked list. The single current-node snapshot at ThingType `+0x3A8` is therefore appropriate.

The first A4 offset-conversion self-test exposed a fixture mismatch in the new mode/offset case. The test now prints the full row on failure and the duplicate-key fixture uses mode 1 consistently; rerun is pending in commit `5a9a0dc`.

The corrected A4 crosswalk now passes its self-tests in run `51622718790`, including mode-1 time-offset derivation, loop-count mapping and separate object-versus-group ambiguity. The same run also passed the exact-byte case-117 crosswalk self-test. It is rebuilding the normal crosswalk artifacts now; direct native crosswalk outputs remain skipped until the local parser capture CSV is committed.

The existing parser-capture attempt-2 raw input windows provide an independent check: 20 raw 0x0075 hits, 16 bounded decodes, all count 0 / trailing U16 4 / bool byte 4, repeated twice for Item IDs 147-154. Flag 4 is invalid for the native case-117 bool (parser stores 0/1), so these are false positives. No reliable non-empty ThingAnimationTypes payload has been located in the committed decrypted KDAT or captured input windows.

An exploratory scan of the committed parser-capture attempt-2 byte windows found 1,168 bounded A4 records across 783 ThingType IDs, all with valid mode/bool bytes, and 34 distinct (mode, bool, delay) signatures. These signatures overlap strongly with the KDAT A4 tail audit. New CI script `pxg_audit_parser_capture_a4_crosswalk.py` now joins the parser-window signatures to A4 tail records and candidate Item IDs; because the windows are bounded and omit phase count, this remains a consistency audit rather than a final mapping.

To reduce the remaining local step to one action, `run_pxg_thingtype_capture.ps1` now automates Frida spawn/capture, parser analysis, KDAT gap/A4 audit regeneration, and all three native crosswalks. It validates the PXG executable and requires the running client to be closed. The documented invocation is `powershell -ExecutionPolicy Bypass -File .\\run_pxg_thingtype_capture.ps1` from the repository root.


## Native KIDX fallback: zlib inflate confirmed (2026-12-24)

- The successful native PE scan artifact `17782411939` includes the full nested fallback routine `0x809240` and its direct callees. The initializer `0x802830` checks a version string beginning with ASCII `1` and stream ABI size `0x58`; the streaming engine `0x8029F0` is fully decoded (9,516 bytes / 2,343 instructions); cleanup is `0x804F20`.
- The wrapper's return handling (`1`, `2`, `-5`) matches zlib stream-end / need-dictionary / buffer-error statuses. Embedded `inflate 1.3.1` and `deflate 1.3.1` copyright strings identify the bundled implementation as zlib 1.3.1.
- The fallback demonstrably inflates an outer SPR parent-image record: its read order and XOR fields match the validated 8-byte SPR header (`U16 width ^ 0xFACE`, `U16 height ^ 0xFACE`, `U32 compressed_size ^ 0xBABACA11`), followed by the zlib payload. Combined with the Lua `g_sprites.loadSpr("/assets/things/things")` loader and 45 `thingsN.spr` shards, this strongly attributes the stream to the SPR family rather than `things.kdat`. The KIDX interior-delta interpretation and exact stream-cursor selection remain unresolved.

The new parser-window A4 candidate crosswalk self-test passed in run `51623749958`. That workflow is now executing the full KDAT/A4 audit and will emit the parser-window signature crosswalk metrics as an artifact.


The KIDX fallback is now traced beyond the zlib call: `0x29C9F0` reads two XOR-`0xFACE` U16 dimensions, initializes a four-byte-per-pixel image object, reads a XOR-`0xBABACA11` compressed-length field, fetches that compressed payload from its stream, and calls the zlib 1.3.1 inflate wrapper with output capacity `width * height * 4`. The decompressed bytes land in the image object's pixel buffer, which is cached on success. This is direct evidence for a compressed sprite-image payload path; the outer resource identity, exact channel order and low-KIDX context behavior remain unproven. Detailed callsite and callee evidence is in `Saidas/pxg_native_thingtype_vector_consumer_investigation_20261224.md`.


The cache lookup `0x29D2F0..0x29D8A2` is now traced: it hashes/looks up the KIDX key in a per-context manager, returns the cached image object from slot `KIDX-1` on a hit, and calls `0x29C9F0` on a miss. It does not seek the stream or apply the KIDX interior `delta_payload`; that association must be established earlier in the SPR/KIDX loading path. This is the next static target: callers of the stream seek helper `0x46FEE0` and the loader that positions the SpriteManager stream before the fallback reads its outer SPR record.


## Native KIDX-to-SPR parent lookup resolved (2026-12-24)

The fallback `0x29C9F0` indexes an 8-byte per-KIDX mapping entry at `manager+0x10` using `KIDX-1`. Entry U32[0] selects a stream in the manager's stream vector (`manager+0x28`); entry U32[1] is passed to seek helper `0x46FEE0`. Immediately after the seek, the function reads the outer SPR header (two U16 values XOR `0xFACE`, then U32 size XOR `0xBABACA11`) and inflates the full parent image. This confirms that runtime KIDX lookup resolves to `(SPR stream/shard, outer record header offset)` and returns the whole parent image. The raw KIDX pointer's interior delta is not a crop coordinate or a DEFLATE restart offset in the image consumer. The loader of this normalized mapping vector is now identified: `0x29E2C0..0x29FF74` opens the `-cached-spr` metadata, opens each `things*.spr` shard, and fills `manager+0x10` with 8-byte `(shard_index, outer_record_header_offset)` entries while storing stream objects in `manager+0x28`. Per-shard counts and offsets are read from the cached metadata and decoded with XOR `0xBABACA11`. The remaining open part is the routine that initially generates this normalized cache from the raw on-disk KIDX pointer table. Detailed instructions: `Saidas/pxg_native_thingtype_vector_consumer_investigation_20261224.md`, artifact `17784171419`.


Native frame indexing is now resolved. Parser assignments and consumer arithmetic establish `ThingType+0x70=layers`, `+0x74=patternX`, `+0x78=patternY`, `+0x7C=patternZ`, `+0x80=phases`. The 12-byte reference vector is phase-fastest and indexed as `((((patternZ * patternY_count + patternY) * patternX_count + patternX) * layers_count + layer) * phases_count + phase)`. The consumer creates a `width*32` by `height*32` canvas, resolves the selected KIDX to a full parent image and composites it at A/B with mode 4. Creature animation has an additional runtime interpolation path that fetches the next phase; the DAT should preserve discrete phases rather than baking that interpolation into SPR. Exact consumer/caller evidence is in the investigation report.


The corrected KDAT export now provides a direct frame-composition basis: all 21,194 accepted groups satisfy `reference_count = layers * pattern_x * pattern_y * pattern_z * animation_phases` (zero mismatches), and every accepted group is 1x1. The export contains 55,258 KIDX/A/B references across 1,188 physical KDAT segments. With native KIDX parent lookup and A/B destination geometry, the next SPR intermediate should be one 32x32 canvas per reference (55,258 before deduplication), created by clipping/blitting the full parent image at signed A/B offsets. The existing 68,906-entry parent-tile atlas is now diagnostic only, not the final sprite conversion strategy. Group-to-ThingType IDs/categories, exact mode-4 pixel/channel behavior and low-KIDX object expansion remain open.


## Native frame-buffer zero initialization confirmed (2026-12-24)

The native 64-bit frame-buffer initializer at RVA `0x240240` clears its 24-byte pixel-vector header, computes the requested pixel count from the two U32 dimensions, and calls storage helper RVA `0xEA0800` with a pointer to a local U32 zero as the fill value. The helper reads that value at `0xEA0840`, allocates the empty vector and fills each 4-byte element with zero (`0xEA095B..0xEA098C`), then stores begin/end/capacity at `0xEA09E5..0xEA09ED`. This confirms the native destination canvas begins fully transparent for the 64-bit client; the 32-bit executable was not decoded by this artifact. Audit: `Saidas/pxg_native_frame_buffer_zero_init_audit_20261224.md`. Source: successful Actions run `51632283443`, artifact `17787048973`, commit `d04c899053b478fd690a7421de4c166a0806dbfa`. New report commit: `5a2d64a4190cb46b249546adfaa13a5a01fdf0a0`.


## Parser capture repeatability: KDAT alignment and crosswalk independently reproduced (2026-12-24)

Two additional 2026-12-24 captures reproduce the attempt-2 decrypted-KDAT alignment and physical-segment crosswalk exactly. The 90-second capture has 1,676/1,676 parser enter/leave/insert events (Item IDs 100–1775); all 1,676 full 256-byte windows match at decrypted-KDAT offset `cursor+8`. The 300-second capture has 2,493 enters and 2,492 completed leave/insert events (Item IDs 100–2591 complete; final enter ID 2592 has no leave/insert); all 2,493 lookahead windows match at `cursor+8`. The 1,676 shared IDs have identical cursor positions and identical 256-byte windows across both captures.

Completed consumed intervals reproduce the previous attempt-2 crosswalk exactly: 90s = 803 full segment containments, 69 partial overlaps, 804 outside; 300s = 1,226 full containments, 88 partial overlaps, 1,178 outside; zero ambiguous intervals. All 2,492 completed intervals in the 300s capture match the prior crosswalk's status and start/end offsets; all 1,226 full-containment rows match the same KDAT object index. All 2,492 vector-insert events also pass parser-event pairing, return RVA `0x28ACE1`, category/ID, vector layout, slot `begin + ID*8`, live-slot, stored-pointer and read-error checks.

Both captures stop with `duration_elapsed`; the longer capture extends the same deterministic Item stream. The logs do not contain a login-screen event, so do not attribute the capture stop to the UI transition. These captures cover Item category only; they do not provide Creature/Effect/Missile mappings. Full evidence, blob SHAs, counts and reproduction logic: `Saidas/pxg_parser_capture_repeatability_audit_20261224.md`. Report commit: `9069ada06ab7ca5035795f9e96b70c3c3aed4081`.


## Native A/B-composed partial frame SPR built and independently validated (2026-12-24)

Added `pxg_build_native_kdat_frame_sprites.py` and integrated it into `.github/workflows/pxg-build-partial-spr.yml`. Successful Actions run [51635556444](https://github.com/SmiteBoost/pokesprdat/actions/runs/51635556444), artifact ID `17788841733` (`pxg-redemption-1098-native-frame-sprites`). The artifact contains a 55,258-slot Redemption 10.98 SPR (54,851 nonblank RLE records, 407 blank offsets), 55,258-row group/reference-to-sprite map and independent validation JSON. File size 123,672,771 bytes; SHA-256 `903d856b24d6e868ff4be033db21eefaeff74e84465acdfccf01b1288ff97061`. Independent validation: PASS, zero errors, offsets strictly increasing, final record ends at EOF.

The build processes 21,194 accepted 1x1 KDAT groups, 55,258 high-KIDX references and 29,613 full native SPR parents. It uses zero-filled 32x32 canvases and signed A/B offsets with the native clipping geometry; the old provisional bottom-right parent tiling is not used. Report: `Saidas/pxg_native_frame_spr_build_20261224.md`.

Post-build exact RGBA hashing found 33,347 unique canvases (33,346 nonblank) across 55,258 reference slots: 21,911 duplicate slots, including 407 all-transparent references. Deduplication is the next safe optimization; this first artifact retains one slot per reference. Remaining blockers: group-to-ThingType ID crosswalk, low-KIDX expansion, exact native partial-alpha float32/channel-order verification, complete DAT attributes/animation and Redemption runtime validation. This is a validated partial frame bank, not a final SPR/DAT pair.

Build/workflow commit: `5732551d842f4a070c5ac671fc824e84f213d5fd`. Report commit: `a3abc09537b08da3801b55c5e0a127e9f1d288cb`.


## Deduplicated native A/B frame SPR built and independently validated (2026-12-24)

Updated `pxg_build_native_kdat_frame_sprites.py` to deduplicate exact 4,096-byte RGBA canvases by SHA-256, with full-byte comparison as a collision guard. All 55,258 KDAT references remain in the crosswalk; identical canvases share one output sprite ID. Successful full workflow: [51636560352](https://github.com/SmiteBoost/pokesprdat/actions/runs/51636560352). Artifact ID `17788592065` (`pxg-redemption-1098-native-frame-sprites`). Output: 33,347 SPR slots (33,346 nonblank, 1 blank), 21,911 duplicate reference rows, 407 blank source references, 74,686,526 bytes, SHA-256 `810e26e5137000b650d8adf231cb295ca0b381a448068844e0e688ef8ed34eea`. This is 39.61% smaller than the first non-deduplicated build. Independent validator PASS: 33,346 valid RLE records, 796,568 run pairs, offsets strictly increasing, final record ends at EOF, zero errors. The artifact includes the 55,258-row reference map and 33,347-row unique sprite manifest. Report: `Saidas/pxg_native_frame_spr_dedup_build_20261224.md`.

## Native common KIDX image resolver: no low/high branch in the frame consumer (2026-12-24)

Static 64-bit disassembly shows frame consumer RVA `0x28DC40` loads each KIDX from its 12-byte record and passes it directly to resolver RVA `0x29D2F0`; the same path then passes A/B to mode-4 blitter RVA `0x23E870`. No comparison against the observed KIDX boundary 2967 appears in this selected-reference path or in the inspected resolver. On cache miss, `0x29D2F0` converts the one-based KIDX to a zero-based index and calls fallback loader RVA `0x29C9F0`. The fallback reads XOR-encoded U16 dimensions (`0xFACE`), allocates a pixel buffer via `0x240240`, reads an XOR-encoded compressed payload size (`0xBABACA11`), reads the payload and decompresses one image record. It does not parse a KDAT group or recursively walk KDAT object references. Therefore the low-KIDX structural graph does not prove recursive rendering; low KIDX may be keys in the same image resolver/cache. Runtime resolver output for representative low and high KIDX values is now the required next experiment. Report: `Saidas/pxg_native_kidx_common_image_resolver_audit_20261224.md`.


## Full live ThingType frame-reference snapshot pipeline added (2026-12-24; runtime capture pending)

Extended `pxg_capture_thingtypes_getter.py` with opt-in `--capture-frame-references`. On the first valid `getThingTypes(category)` return, the Frida agent reads all four category vectors (manager offsets `0x60/0x78/0x90/0xA8`), deduplicates object pointers while retaining category/ID slots, and snapshots each object's vector at `ThingType + 0xB0` as 12-byte `{KIDX,A,B}` records. It validates begin/end/capacity, 12-byte alignment, readable bounds and the native five-field pattern product. Limits are 100,000 unique objects, 4,096 records per object and 2,000,000 total records; any omission/error/truncation produces an `INCOMPLETE` status.

Added `pxg_build_thingtype_frame_reference_candidates.py`, which joins the snapshot to the four-category ID inventory and emits `parser_thingtype_candidates.csv`, flattened `thingtype_frame_references.csv`, inventory CSV and strict summary JSON. It checks pointer and slot coverage, missing objects, vector errors, truncation, pattern-product mismatches and omitted records. The ordered native KIDX/A/B group crosswalk runs only when the snapshot summary is `PASS`.

Added one-command live runner `run_pxg_thingtype_snapshot.ps1`. Unlike the startup parser runner, it requires one already-running `pxgme.exe`, attaches to it, and waits for the user to open/reopen the animation/effect preview list. Default raw capture: `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl`; default analysis: `Saidas/pxg_thingtype_frame_reference_snapshot_analysis_20261224/`. It refuses to overwrite prior attempts and stops before crosswalking if the strict summary is incomplete. It captures frame references only, not Animation/ThingAnimationTypes metadata.

CI integration in `.github/workflows/pxg-python-syntax.yml` compiles the new analyzer, runs its self-test, generates the Frida agent with snapshot mode and checks its JavaScript syntax with Node, and validates the PowerShell runner syntax. When the default raw JSONL is committed, CI builds and uploads the snapshot analysis even if incomplete; it runs/uploads the group crosswalk only for a `PASS` snapshot. The existing startup parser capture remains the source for parser and animation metadata.

The final resolver-enabled pipeline passed in Actions run [51640377754](https://github.com/SmiteBoost/pokesprdat/actions/runs/51640377754): Python compilation, generated Frida JavaScript syntax, PowerShell runner syntax, candidate-builder self-tests including resolver-to-snapshot matching, and the existing KDAT audit step all succeeded. The live Frida snapshot has not yet been executed against the user's running PXG process.

Tool report: `Saidas/pxg_native_thingtype_frame_snapshot_tool_20261224.md`. Next user-side action: start PXG, reach the preview-list screen, then run `powershell -ExecutionPolicy Bypass -File .\\run_pxg_thingtype_snapshot.ps1`; reopen the preview list after the probe attaches, then commit the raw JSONL so CI can build the complete crosswalk.


## Runtime KIDX image-resolver hook added to the live snapshot (2026-12-24; live execution pending)

Extended the getter snapshot probe so the same one-command capture also instruments the native frame consumer and common image resolver. Before installing the optional resolver hook, it verifies 19-byte signatures for consumer RVA `0x28DC40` and resolver RVA `0x29D2F0`; mismatch is fatal and prevents an unsafe hook. At resolver entry it records R8D KIDX and attempts to validate caller R14 (ThingType pointer) and R15 (12-byte frame-reference record), including reference index and A/B. At resolver return it reads the output image pointer and validates the decoded image object's vector at `+0x18`, dimensions at `+0x30/+0x34`, pixel count, first pixel and vector bounds.

The hook records one row per unique KIDX, updates context if a later call supplies a valid ThingType/reference pair, and emits low/high call and resolved/unresolved totals after a 20-second observation window following the frame snapshot. The capture CLI now requires `--capture-frame-references` when `--capture-kidx-resolver` is enabled and waits for both snapshot and resolver-summary completion. `run_pxg_thingtype_snapshot.ps1` now enables this resolver capture automatically.

Extended `pxg_build_thingtype_frame_reference_candidates.py` to join resolver results back to the captured ThingType pointer and frame-reference index, verify the KIDX/A/B tuple against the snapshot, and emit `kidx_image_resolver_results.csv` plus `kidx_image_resolver_summary.json`. This will directly show whether low KIDX values used by the frame consumer return valid decoded images. One row is retained per unique KIDX; repeated calls are aggregated in the resolver summary.

The resolver-enabled generated Frida agent is included in the Node syntax CI check; the candidate-builder self-test now checks resolver-to-snapshot cross-referencing. Runtime evidence has not yet been collected because the probe must attach to the user's running PXG client and the preview UI must render frames during capture. Next user-side action remains:

```powershell
powershell -ExecutionPolicy Bypass -File .\\run_pxg_thingtype_snapshot.ps1
```

Open/reopen the animation/effect preview list after the probe attaches and leave it open through the 20-second resolver observation window after the frame snapshot completes. The output analysis folder will include the low/high resolver CSV and summary. If no low KIDX appears, open a preview for a ThingType known to contain low references and repeat with a new `-OutputPath` and `-AnalysisDir`.

Report: `Saidas/pxg_native_thingtype_frame_snapshot_tool_20261224.md`. Static resolver audit remains `Saidas/pxg_native_kidx_common_image_resolver_audit_20261224.md`.


## Raw ThingType object memory added to full snapshot (2026-12-24; live capture pending)

Extended each unique ThingType snapshot row to include the first `0xC8` bytes of inline object memory. This includes the inline fields through the MSVC vector header at `+0xB0`; the existing explicit field extraction and frame-reference records remain alongside it. The capture validates readable memory bounds and counts object-memory read failures in `thingtype_frame_reference_snapshot_complete`.

The analyzer now writes `thingtype_object_memory.csv`, one row per ordinary category/ID slot, with the raw `0xC8`-byte hex image. It cross-checks the three pointers at `+0xB0/+0xB8/+0xC0` inside the raw bytes against the separately parsed vector header. Strict `PASS` requires every ordinary pointer to have exactly 0xC8 readable bytes, zero header mismatches and zero object-memory errors. The analyzer self-test covers this export. The raw memory is not yet a decoded DAT schema: pointed-to dynamic structures and Animation/ThingAnimationTypes still require separate analysis/capture.

The one-command runner automatically includes this dump; no extra user flag is needed. It also preserves the resolver CSV and frame-reference crosswalk outputs. The base object-memory extension passed Python compilation, generated Frida JavaScript syntax, PowerShell runner syntax and the candidate-builder self-test in [Actions run 51641353274](https://github.com/SmiteBoost/pokesprdat/actions/runs/51641353274). The subsequent raw vector-header consistency check is being validated in [Actions run 51641789029](https://github.com/SmiteBoost/pokesprdat/actions/runs/51641789029).


## Direct-reader KDAT candidates joined to native ThingTypes (2026-12-24)

New reproducible join: `pxg_crosswalk_direct_reader_cases.py`. It joins exact physical-gap-tail candidate rows to the partial native ThingType/KDAT group crosswalk using KDAT object index plus the physical group reference offset, then retains `EXACT_SINGLE_GROUP_MATCH` and `AMBIGUOUS_SINGLE_GROUP_MATCH` classes separately. For crosswalk rows with one object and multiple group offsets, the object is paired with each offset; multi-object rows with a different number of offsets are left unresolved rather than guessed.

Inputs reviewed:
- KDAT attribute audit artifact ID `17795568294` (Actions run `51654180668`).
- Partial native ThingType/KDAT crosswalk artifact ID `17796660152` (Actions run `51654229156`).
- Native snapshot coverage: 6,911 object bodies from 89,055 inventory slots (7.76%).

Results from the reviewed artifacts:
- 417 native frame-group references expanded to physical gap rows.
- 171 exact-tail candidate rows joined; 151 distinct KDAT object/group pairs and 146 distinct native ThingType IDs.
- Case 25 / candidate tag `0x0019`: one exact group match, Item ThingType 4450; payload `F6 FF 86 00` (two U16 values 65526 and 134).
- Case 26 / candidate tag `0x001A`: one exact group match, Item ThingType 1775; payload U16 8. RTTI identifies its holder as `int`, not a semantic field name.
- Case 29 / candidate tag `0x001D`: 1,245 exact-tail candidates; 23 joined rows across 21 groups and 21 ThingType IDs (4 exact, 19 ambiguous). Native RTTI identifies a `uint16` holder. Joined values are led by 215 (14 rows), 90 (4), and 40 (2). This is the strongest new single-U16 lead by volume, but most joined rows remain ambiguous.
- Case 104 / candidate tag `0x0068`: 368 exact-tail candidates, no join in this partial snapshot. Its two-U16 aggregate estimate remains unproven.
- Case 100 / candidate tag `0x0064`: 246 exact-tail candidates, no join in this partial snapshot. The separate native scalar audit still identifies opacity as U8 × 0.01 stored at ThingType +0x8C; stock Redemption 10.98 does not consume a serialized opacity payload.
- Case 164 / candidate tag `0x00A4`: 135 joined rows across 117 groups and 113 ThingType IDs (74 exact, 61 ambiguous). Native consumer evidence identifies mode U8, clamp/wrap bool and fixed U16 delay; mode 1 uses ThingType +0x59 time offset, and zero delay falls back to 250 ms. Async/timebase and exact start-phase conversion remain unresolved.
- Case 22 / candidate tag `0x0016`: one exact group match, Item ThingType 841; native RTTI type is `Light`. This single association is not enough to promote the candidate tag.

Report: `Saidas/pxg_direct_reader_native_thingtype_crosswalk_20261224.md`.
The script has a synthetic self-test, passed locally, and is now included in Python compilation/self-test CI. The workflow also conditionally runs the join when the partial native group crosswalk is available and uploads its report/CSV. The CI run triggered by these commits has not yet been reviewed.

Interpretation boundary:
- Exact KIDX/A/B frame-vector matches are stronger than numeric ID equality, but the snapshot is partial.
- Same-number tag candidates and fixed-width gap-tail alignment are not a sequential KDAT parse; the case 25/26/29 tag associations remain candidate-only.
- Ambiguous matches are not unique ThingType assignments.
- No candidate is approved for the production DAT writer. Continue by tracing native field consumers for cases 25, 26, 29 and 104, and by extending the native snapshot before treating no-join results as negative evidence.


## Partial native ThingType-to-frame SPR crosswalk (2026-12-24)

The latest partial native-frame SPR build corrected the DAT frame-field mapping and completed an independently validated crosswalk on commit `73fa2510cab864ae87206ccb5d41ecb5874188f1` (Actions run `51656423735`).

The raw snapshot labels are shifted relative to DAT group semantics. The candidate builder now preserves both raw fields and explicit DAT aliases:
- DAT layers = raw `animation_phases`.
- DAT pattern X = raw `layers`.
- DAT pattern Y = raw `pattern_x`.
- DAT pattern Z = raw `pattern_y`.
- DAT phases = raw `pattern_z`.

Reference-index decoding uses phase-fastest order with these DAT aliases. The corrected builder self-test and Python syntax workflow passed (Actions run `51656423651`).

Build/crosswalk results from run `51656423735`:
- Native A/B-composed frame SPR: 33,347 sprites; independent validation passed.
- Partial native crosswalk: 6,911 ThingTypes, 18,704 native frame-reference records, 21,194 physical group rows and 55,258 physical reference rows.
- Exact ordered `(KIDX, A, B)` validation: zero physical-reference tuple mismatches and zero SPR-map reference mismatches.
- 491 `EXACT_SINGLE_GROUP_MATCH`, 234 `AMBIGUOUS_SINGLE_GROUP_MATCH`, and 6,186 `NO_EXACT_MATCH` ThingTypes.
- 258 verified ThingTypes, all in category Item, with 2,365 verified reference rows across 256 KDAT groups.
- The verified rows map 1,397 distinct native parent sprite IDs to 1,501 output sprite IDs (1,500 nonblank and one preserved blank record).
- 233 exact ThingType/group matches are absent from the physical export; do not infer their sprite IDs.
- Two ThingTypes (994 and 1004) each share two KDAT groups; the crosswalk preserves these as shared groups.

Artifact `pxg-partial-thingtype-native-frame-spr-crosswalk` ID `17796644568`; artifact `pxg-redemption-1098-native-frame-sprites` ID `17796604545`. The former's summary reports `PASS`; its validation requires ordered tuple equality across the native vector, physical KDAT references and native-frame SPR map, including native parent sprite IDs.

Interpretation boundary: this is a partial Item ThingType-to-SPR crosswalk, not a complete DAT or final client-ready asset pair. The artifact's mapping scope still marks the ThingType ID crosswalk as pending; do not promote all 2,365 rows directly into a production DAT without resolving the remaining object/group and category coverage.


## Full partial SPR build validation (2026-12-24)

Actions run `51656423735` completed with conclusion `success` on source commit `73fa2510cab864ae87206ccb5d41ecb5874188f1`. All 26 build steps passed, including the Redemption 10.98 DAT writer self-test.

Two distinct SPR outputs were validated; do not conflate them:

1. Native A/B-composed frame SPR: signature `0x57BBD603`, 33,347 sprite IDs, 33,346 nonblank RLE records, one blank offset, 74,686,526 bytes, SHA-256 `810e26e5137000b650d8adf231cb295ca0b381a448068844e0e688ef8ed34eea`. Independent SPR validation passed. Its ThingType crosswalk covers 258 Item ThingTypes and 2,365 references; 1,500 output IDs are nonblank and one deduplicated blank ID is preserved.
2. Partial KDAT parent-tile SPR: 68,906 sprite IDs, 64,013 nonblank RLE records, 4,893 blank offsets, 135,625,953 bytes, SHA-256 `0f529d841f0816acafbb79301359e3a353ed5741d136810b27f8d99fee887c85`. Independent SPR validation passed. The parent/tile crosswalk also passed with 68,906 parent-tile rows and 55,258 KDAT reference rows; all reference parent, tile sequence, count, first-ID and dimension mismatch counters were zero.

The parent/tile validator reports 55,258 `unresolved_scope_rows` by design: its scope note explicitly says it maps outer SPR parent tiles, not the final ThingType frame/tile map. This is not a byte-level validation failure, but it confirms the output is not a final DAT-ready mapping.

Artifacts from run `51656423735`:
- `pxg-redemption-1098-partial-spr`, ID `17797451530` (partial KDAT parent-tile SPR and manifests).
- `pxg-partial-thingtype-native-frame-spr-crosswalk`, ID `17796644568`.
- `pxg-redemption-1098-native-frame-sprites`, ID `17796604545`.

The workflow proves reproducible SPR generation and internal crosswalk consistency, not final pixel fidelity, complete ThingType coverage, full DAT attributes, or successful in-client loading. No production `things.dat` was emitted by this run.


## Native attribute semantics resolved for cases 22, 25, 26 and 29 (2026-12-24)

New native handler/RTTI analysis maps four parser cases to named Redemption 10.98 serialized attributes with matching payload widths:
- Case 22 = Light: two U16 fields; native RTTI holder<Light>; one exact KDAT/native group example, Item ThingType 841, payload `11 00 86 00`.
- Case 25 = Displacement: two U16 fields; both are sign-extended to int and stored at ThingType +0x54/+0x58; one exact example, Item ThingType 4450, payload `F6 FF 86 00` (-10, 134).
- Case 26 = Elevation: one U16, sign-extended to int in the native holder<int>; one exact example, Item ThingType 1775, payload `08 00`.
- Case 29 = MinimapColor: one U16 in native holder<uint16>, stored at attribute-vector slot 29; four exact joins include ThingTypes 3081=129, 5775=40, 6636=41 and 4828=40.

The native handler RVAs, holder vtables, candidate payloads and limitations are detailed in `Saidas/pxg_native_attribute_semantics_22_25_26_29_20261224.md`. Evidence inputs are in native PE artifact `17791295817` (run `51641338014`), combined with the pinned Redemption writer contract.

This resolves semantic names for the native parser cases, not a sequential KDAT grammar: candidate tags `0x0016`, `0x0019`, `0x001A` and `0x001D` remain heuristic same-number/fixed-width gap-tail associations. Do not extrapolate this mapping to all 185 cases.


## Additional U16 handler comparison: cases 0, 9, 10 and 33 (2026-12-24)

Cases 0, 9, 10 and 33 all share native handler RVA `0x28EEE8`: one U16 is read and stored as `stdext::any::holder<uint16>` in the attribute-vector slot indexed by the current case value. Their KDAT candidate evidence differs:
- Case 0: 2,887 exact-tail candidates across 510 objects; 8 joined rows (5 exact, 3 ambiguous), with values 0, 256, 134 and 24. Treat `0x0000` as high-noise, not a confirmed Ground-speed tag.
- Case 9: 10 exact-tail candidates across 8 objects; two exact native group joins, Item ThingTypes 3289 and 3290, both U16=134. This is a plausible WritableOnce-length compatibility candidate, not a proven sequential KDAT parse.
- Case 10: 15 candidates across 8 objects, no join. The native reader consumes U16, while target Redemption 10.98 ID 10 FluidContainer consumes no payload. This is a direct warning against numeric-ID-only mapping.
- Case 33: only 2 candidates across 2 objects and no native group join; target Cloth-slot U16 compatibility remains unconfirmed.

Report: `Saidas/pxg_native_u16_case_candidates_0_9_10_33_20261224.md`. Do not promote these cases to the production DAT mapping.


## Complete 185-case native parser evidence matrix (2026-12-24)

Added generator `pxg_build_native_case_matrix.py` (self-test included in the Python syntax workflow) and report `Saidas/pxg_native_case_matrix_20261224.md`.

Matrix coverage from native PE xref artifact `17791295817`, KDAT direct-reader candidate artifact `17795568294` and partial native ThingType/KDAT crosswalk artifact `17796660152`:
- All 185 switch cases represented.
- 39 distinct handler targets and 22 reachable stream-reader fingerprints.
- 57 cases have RTTI holder types.
- 12 cases have exact-tail KDAT candidates; 7 cases have native ThingType/KDAT joined rows.
- The report highlights native semantic/type evidence for cases 22, 25, 26, 29, 100, 104, 115, 116, 117, 144, 161, 162, 164, 171, 172, 181 and 182.

The matrix is triage, not a parser proof: reader fingerprints summarize reachable helper calls, RTTI types are not always semantic property names, KDAT same-number/fixed-width tails remain candidates, and the native snapshot is partial. Target 10.98 names are shown only as same-numeric-ID comparisons; case 10 is a direct example where native and target payload contracts differ.

Generator self-test passed locally. CI run `51658564738` is queued for the workflow change that adds its compile and self-test; do not mark that run passed until it completes.


## Generic native attribute skip handler identified (2026-12-24)

Exactly 120 switch cases share handler RVA `0x28EDD0`. It searches a native global tree by current U16 case ID, reads a U16 per-case skip value from node offset +0x22, then stores boolean true:
- no matching map entry: stores true without payload skip;
- value other than `0xFFFF`: skips that fixed number of bytes;
- value `0xFFFF`: reads a U16 length, then skips that many bytes.

The map node key is read at +0x20; tree links at +0x10/+0x18. This is consistent with a native map from case ID to fixed payload size or length-prefixed mode. Its initializer and entries are not yet recovered, so no per-case sizes are asserted.

Two other large shared groups:
- 19 cases share `0x28EE50`, which creates a boolean holder set to true with no direct stream-reader helper.
- 7 cases share `0x28EEE8`, which reads one U16 and stores holder<uint16>.

The exact case lists, control flow and limits are in `Saidas/pxg_native_generic_attribute_skip_handler_20261224.md`. This is the next high-value reverse-engineering target: recover the global map initializer and its 120-case size entries. The generic skip path explains why same-number fixed-width gap-tail candidates are noisy and must not be treated as dedicated attribute readers.


## Native skip-size map xref scan added (2026-12-24)

Added `pxg_scan_native_attribute_skip_map_xrefs.py` and wired it into `.github/workflows/pxg-native-pe-xrefs.yml`. The scanner targets the global map reference used by handler RVA `0x28EDD0` (global pointer slot RVA `0x1178990`) and inventories code references to the map base and its tree-header fields at +0x208/+0x210.

The scan is intended to locate the map initializer and recover the per-case U16 size entries. It does not assign any size values before the xrefs are inspected. Self-test and full PE scan are running in Actions run `51659172463`; results are pending.


## Native ThingType snapshot attempt 2: full inventory, partial vectors (2026-12-24)

Capture `Saidas/pxg_getthingtypes_frame_snapshot_20261224_attempt2.jsonl` now confirms the full native category inventory: Item 70,401; Creature 11,421; Effect 6,544; Missile 791; total 89,157 category slots and 89,055 unique object pointers. The snapshot planned 696 batches but contains only batches 0–48 (49/696), representing 6,272 objects and 6,374 category slots. Captured slots are strongly Item-biased (6,371 Item, one each Creature/Effect/Missile); do not treat this as complete or representative category coverage.

All captured reference vectors are internally complete: zero truncations, zero pattern-product mismatches and zero read errors. They contain 17,331 tuples: 3,735 low-KIDX references (0–2965; 2,133 distinct values) and 13,596 high-KIDX references. Low references occur in 1,844 captured ThingTypes. This is live native-vector evidence that low KIDX/A/B tuples are present in ThingTypes; it does not prove their expansion into SPR images.

The resolver hook recorded 31 calls, all high KIDX. All 31 returned non-null pointers and valid pixel vectors whose pixel counts match dimensions. No low-KIDX resolver calls were recorded. These resolver rows have `context_valid=false` and no ThingType/reference correlation, so they validate only the sampled high-key lookups.

Reproduction: `py pxg_summarize_thingtype_snapshot.py` or `py pxg_summarize_thingtype_snapshot.py --json`.

Detailed evidence and limitations: `Saidas/pxg_native_thingtype_snapshot_attempt2_audit_20261224.md`. The analyzer is `pxg_summarize_thingtype_snapshot.py`. Next decisive evidence is a resolver trace correlated with actual rendering of a ThingType containing low KIDX references; until then preserve low KIDX/A/B tuples and do not flatten them into SPR IDs.


## First independently validated partial static DAT/SPR pair (2026-12-24)

Build run `51659418957` completed successfully and included the independent DAT/SPR pair validator. Report: `Saidas/pxg_partial_static_dat_spr_validation_20261224.md`.

- DAT: signature 1098, 90,671 bytes, SHA-256 `10e896f2d19e596934a8446e12d67686bee27266cc5d5671a4d2e1599e369e3a`; parser consumed all 90,671 bytes, zero trailing.
- Paired native-frame SPR: signature `0x57BBD603`, 33,347 sprite IDs, 74,686,526 bytes, SHA-256 `810e26e5137000b650d8adf231cb295ca0b381a448068844e0e688ef8ed34eea`.
- Pair validation: PASS, zero errors; all mapped phase-zero sprite sequences and frame metadata match the native ThingType/KDAT crosswalk; no out-of-range IDs or blank-state mismatches.
- DAT contains 6,911 Item records (IDs 100..7010): 1,323 mapped ThingTypes and 5,588 empty placeholders.
- 3,657 crosswalk refs yield 1,928 static phase-zero refs and 1,534 unique mapped output sprite IDs. Twenty mapped refs share the one blank output ID 1854.
- 210 mapped multi-phase items are intentionally reduced to static phase zero. Creature, Effect and Missile categories are absent.
- 3,489 recognized standard attributes are emitted from parsed prefixes; 858 groups stop at unknown PXG tags, 56 at FF FF extension/nested data, 4 at odd trailing bytes. Opaque tails are omitted.

The latest crosswalk's unique best field permutation expands the unique metadata-compatible physical group matches to 1,323 (371 ambiguous, two single-vector metadata mismatches), adding 1,065 mappings beyond the earlier legacy physical subset. It reports zero native-reference, physical tuple, SPR-map, coordinate or output-ID-range mismatches.

Artifacts: DAT `17797278401`, native-frame SPR `17797083497`, crosswalk `17796454854`. This is a validated partial static Item pair, not a complete PXG pair or a visually verified in-client build.


## Partial DAT crosswalk range accounting corrected (2026-12-24)

The expanded native-frame crosswalk contains 6,557 reference rows for 3,293 unique Item ThingTypes across the full native ID space (ThingType IDs 115..13,401). The partial DAT intentionally emits only Item IDs 100..7,010, so the emitted range contains 3,657 crosswalk reference rows for 1,323 unique ThingTypes; 1,970 crosswalk ThingTypes and 2,900 reference rows lie outside that output range and are not DAT placeholders or missing IDs.

A build run exposed stale validator assumptions: it compared the full crosswalk against the old in-range row count (3,657), and compared all-range ThingType totals against the in-range DAT. The DAT bytes were structurally parseable, but independent validation correctly failed because the validator did not filter the crosswalk to the emitted ID range. Fixed:
- `pxg_build_partial_thingtype_dat.py` now reports mapped/placeholder counts only inside the emitted ID range and separately reports full-range/out-of-range crosswalk counts.
- `pxg_validate_partial_thingtype_dat_spr_pair.py` filters crosswalk rows to IDs 100..7,010 before validating expected sprite references, frame metadata and mapped Item count; it also reports all-range vs emitted-range totals.

The failed pre-fix run was `51662617501`; the failure was the stale range comparison, not a DAT parse/trailing-byte error. The post-validator-fix build run `51663228355` and the latest self-test/build run `51663676619` both completed successfully. In run `51663676619`, all builder, crosswalk, pair-validator, SPR writer, and independent output-validation steps passed; artifacts include the partial DAT, paired native-frame SPR, and crosswalk.


## Critical ID-namespace limitation retained for the partial DAT (2026-12-24)

The 3,293 all-range values and 1,323 in-range values above are **native ThingType IDs**, not proven final Redemption Item IDs. The frame-vector crosswalk proves that a native ThingType's ordered KIDX/A/B references and metadata match a physical KDAT group; it does not prove that the native ThingType ID equals that KDAT object's translated new/server ID.

The existing candidate object-index/OldClientId -> clientid.klua new/server ID relation is explicitly unproven for general objects. The crosswalk's comparison found 818 candidate Item rows with a numeric native ThingType ID comparison and zero equal values; this is not a validated alternative mapping, because the object-to-ThingType identity premise is still unproven. The sound-path subset corroborates only a subset of KDAT object-index == OldClientId, not the full identity mapping.

Therefore the current static DAT is a **structural experiment keyed by native ThingType IDs**, not a production-safe DAT with verified server Item IDs. Pair validation proves binary structure, phase-zero frame-vector agreement, SPR bounds and metadata consistency for the chosen IDs; it does not prove the final Item-ID assignment. Do not expand the emitted DAT range or promote it to production until runtime registration/lookup evidence ties a concrete KDAT object to a concrete `ThingType(category, id)` and server ID.


## Skip-map pointed-object reference scan extended (2026-12-24)

The first static xref artifact confirms the parser's global pointer slot at RVA `0x1178990` contains on-disk qword `0x1413B6C40`, pointing to image RVA `0x13B6C40`. The original xref pass found 110 code references to the pointer slot. The skip-map handler itself loads that pointer at RVA `0x28EDD0`.

Extended `pxg_scan_native_attribute_skip_map_xrefs.py` to also scan direct static code references to the pointed manager object and its embedded fields at +0x208 and +0x210, the fields used by the generic handler as tree sentinel/root. It also dumps the pointed object's first 0x240 on-disk bytes as qwords. This should reveal whether initialization or tree construction uses static addresses; on-disk bytes are not live post-initialization state. New scanner run `51663522989` completed successfully and uploaded artifact `17799064526` (`pxg-native-pe-loader-xrefs`). Its extended scan found 112 references total: 110 to the global pointer slot, one direct `lea` to the pointed address at source RVA `0x286054` inside function `0x285FD0`, and one read of the embedded +0x210 field at source RVA `0x286ACC` inside function `0x286A90`. No direct reference to +0x208 was found. These two additional xrefs narrow the next inspection targets but do not yet identify a completed initializer or recover any skip-size entries. The on-disk 0x240-byte dump at the pointed RVA must not be treated as live runtime object state; its bytes are code-like, so section mapping and instruction/data classification remain an explicit verification step.


## CI confirmation and skip-map xref result (2026-12-24)

The corrected partial DAT workflow run `51663676619` completed with conclusion `success`. All 31 substantive steps passed, including the new out-of-range ThingType accounting regression test, builder and validator self-tests, DAT construction, independent DAT/SPR pair validation, native-frame SPR validation, and final Redemption SPR validation. Artifacts uploaded: `17800611108` (partial SPR bundle), `17800531402` (ThingType/native-frame crosswalk), `17799903808` (native-frame SPR), and `17798834806` (partial static DAT). Python syntax workflow also passed on the same commit.

The extended skip-map scan run `51663522989` also completed successfully. It reports 110 references to global pointer slot RVA `0x1178990`, one direct reference to target RVA `0x13B6C40` from function RVA `0x285FD0`, and one reference to target RVA `0x13B6E50` (the +0x210 field) from function RVA `0x286A90`; there are no direct hits for +0x208. This is a useful narrowing result, not a recovered initializer: no per-case skip sizes have been extracted. The dumped bytes at `0x13B6C40` look instruction-like, so the next pass must classify the PE section and disassemble both referencing functions before assigning constructor/manager semantics.


## Skip-map lifecycle narrowed to the g_things global object (2026-12-24)

The completed extended scan (run [51664771869](https://github.com/SmiteBoost/pokesprdat/actions/runs/51664771869), artifact `17801055390`) classifies the global pointer target RVA `0x13B6C40` as a `.bss` object. Function `0x285FD0` references its base while registering Lua methods on `g_things` (`loadDat`, `loadDatExtra`, `loadKeys`, `liveReload`, etc.). Function `0x286A90` is a cleanup path for the same global object's embedded members; at offset `+0x210` it walks and frees nodes of size `0x28`. This is consistent with the generic parser handler's independently observed ordered-tree layout (links `+0x10/+0x18`, U16 key `+0x20`, U16 payload-size/mode `+0x22`). It supports the interpretation that the generic skip-size tree is a member of the `g_things` global object, but does not reveal its constructor or entries. Detailed evidence: [pxg_native_skip_map_lifecycle_20261224.md](pxg_native_skip_map_lifecycle_20261224.md).

The next scanner revision (commit `87c23ff`) expands code xrefs to every aligned qword offset in the first `0x300` bytes of the object and includes disassembly of parser handler `0x28EDD0` and cleanup helper `0x2849A0`. CI is pending. The aim is to find the tree constructor/initializer and trace insertions; no payload sizes are assigned yet.


## Blank native-frame canvas audit (2026-12-24)

The native-frame SPR contains one blank output canvas (sprite ID `1854`) used by 407 native frame-reference rows spanning 246 distinct native parent sprites. The partial DAT uses that blank output sprite in 20 mapped references. These are not missing offset-table entries: the SPR validator confirms a valid blank record, and the reference audit reports zero fully clipped rectangles. The source regions may be genuinely transparent, or pixel extraction/alpha handling may be wrong; this requires comparison with original parent pixel buffers or a native render. Details: [pxg_native_frame_blank_canvas_audit_20261224.md](pxg_native_frame_blank_canvas_audit_20261224.md).


## Skip-map lookup contract disassembled (2026-12-24)

The expanded xref/disassembly workflow [51665843255](https://github.com/SmiteBoost/pokesprdat/actions/runs/51665843255) completed successfully on scanner commit `87c23ff8591a18919ee3b11214e70ca9722a6aa2`; artifact `17799993189` has SHA-256 `04173f124851c0891f3bcb5345705fd7c989905eecdca64b00d45d61b198fd20`. The scan reports 183 references across 12 functions, including aligned qword fields throughout the first `0x300` bytes of the target object. The Python syntax/self-test workflow [51665843356](https://github.com/SmiteBoost/pokesprdat/actions/runs/51665843356) also passed.

The parser disassembly confirms that handler `0x28EDD0` loads the `g_things` tree root at object offset `+0x210`, uses the embedded header/sentinel at `+0x208`, follows node links at `+0x10/+0x18`, and compares the U16 key at node `+0x20`. On a match, node `+0x22` is a U16 fixed skip count; `0xFFFF` selects a U16 length-prefixed skip path. This confirms the lookup contract but yields no actual entries. The destructor at `0x286A90` and subtree cleanup helper `0x2849A0` confirm 0x28-byte tree nodes. No constructor/registration routine or direct write populating the root/key/value entries has yet been identified. Details and exact instruction RVAs: [pxg_native_skip_map_lookup_20261224.md](pxg_native_skip_map_lookup_20261224.md).

The previous scanner-pending note above is superseded: the workflow has completed successfully. The next static target is the PE CRT initializer table and its constructor call graph; if that does not expose tree insertion, a live post-initialization snapshot is still required. No per-case payload sizes are recovered; do not guess them.


## Targeted g_things tree caller scan added (2026-12-24)

Added `pxg_scan_gthings_tree_accesses.py` and wired it into `.github/workflows/pxg-native-pe-xrefs.yml`. The scanner enumerates every function containing a RIP-relative load of global pointer slot RVA `0x1178990`, then reports instructions that access displacements `+0x208` and `+0x210`, with local disassembly context and read/write access flags. This is intended to catch tree initialization or root updates performed through a register-held `g_things` pointer, which direct RIP-relative xref scanning cannot see.

The triggering workflow is [51672588295](https://github.com/SmiteBoost/pokesprdat/actions/runs/51672588295), on commit `c90f1765a5d5d1e969390c1df291eaa286c9dfb3`. At the time of this status update, the run is still in progress at checkout; no scanner output or pass/fail conclusion is claimed yet. Script self-test and full PE scan will be evaluated from that run's result before interpreting any candidate accesses.


## g_things tree caller scan: first pass and noise correction (2026-12-24)

The first targeted caller scan completed successfully ([workflow 51672588295](https://github.com/SmiteBoost/pokesprdat/actions/runs/51672588295), artifact `17804002142`). It found 110 references to global pointer slot `0x1178990` across 83 caller functions. Its broad offset scan reported 118 hits in 11 functions, but 105 were based on RSP stack-frame references and therefore false positives for the pointed object. Of the 13 remaining register-based candidates, parser `0x28ECD0` confirms the known tree lookup; `0x28E770` and `0x295430` appear to be tree iterator/helper paths; `0x242D00` increments the same offsets using elapsed-counter values and `0x306A10` reads a float at `+0x208`, so those are unrelated field collisions, not map insertion evidence. No constructor or insertion routine has been found.

The scanner now excludes RSP/RBP-based accesses. Corrected run [51674588600](https://github.com/SmiteBoost/pokesprdat/actions/runs/51674588600), commit `c1f2e5e5a3f2671cf97790100bd5abf265bad91b`, was queued at report time. Full analysis and limitations: [pxg_gthings_tree_caller_scan_20261224.md](pxg_gthings_tree_caller_scan_20261224.md). Next static targets are helper functions `0x28E770` / `0x295430`, their callees, and the PE CRT initializer/call graph. No skip sizes recovered; do not guess payload lengths.


## Tree helper disassembly queued (2026-12-24)

Added `pxg_disassemble_gthings_tree_helpers.py` to fully disassemble functions `0x28E770` and `0x295430`, enumerate their direct call targets, and disassemble each direct callee with runtime-function bounds. Wired syntax/self-test/full execution and artifact output into the native PE workflow. This follows the first caller scan, which narrowed the remaining useful candidates but did not identify a map insertion routine. Run [51674735349](https://github.com/SmiteBoost/pokesprdat/actions/runs/51674735349), commit `317d462837f8fdc2a3da54ee15bf968f85ab9223`, was still in progress at checkout when recorded; no output is claimed yet. The RSP/RBP-filtered caller scan run [51674588600](https://github.com/SmiteBoost/pokesprdat/actions/runs/51674588600) is also still pending. The next update should use the artifacts from these runs if they complete; no additional client capture is needed for this static pass.


## g_things tree caller and helper disassembly completed (2026-12-24)

The previously pending corrected scan, Python checks, and helper disassembly all completed successfully:
- Corrected caller scan [51674588600](https://github.com/SmiteBoost/pokesprdat/actions/runs/51674588600), artifact `17805020606`.
- Python syntax/self-tests [51674588627](https://github.com/SmiteBoost/pokesprdat/actions/runs/51674588627).
- Helper disassembly [51674735349](https://github.com/SmiteBoost/pokesprdat/actions/runs/51674735349), artifact `17805220056`.

The corrected scan retains 13 meaningful non-stack references across five functions; the 105 RSP-based false positives are excluded. Parser `0x28ECD0` is the confirmed generic skip-map lookup. Functions `0x28E770` and `0x295430` use an ordered-tree lower-bound helper at `0xEBB030`, but the helper compares a key at node +0x28 and is a lookup routine, not an insertion routine for the skip-map's distinct node layout (U16 key +0x20, U16 mode/value +0x22, 0x28-byte nodes). These functions do not expose the missing skip-size entries.

The other candidate field hits are false positives from unrelated data structures: `0x242D00` initializes and accumulates elapsed-time fields at +0x208/+0x210 using timestamp deltas, while `0x306A10` reads +0x208 as a floating-point value. Neither is skip-map initialization or insertion.

Detailed evidence and exact instruction RVAs: [pxg_gthings_tree_helper_disassembly_20261224.md](pxg_gthings_tree_helper_disassembly_20261224.md). This section supersedes the earlier queued/pending notes above. No per-case skip sizes were recovered. Next static target remains the PE CRT initializer table and the constructor call graph for the global `g_things` object; if that does not expose insertion, a live post-initialization memory snapshot is required. Do not infer sizes or change the partial DAT/SPR from these findings.


## CRT initializer pointer-array scan added (2026-12-24)

Added `pxg_scan_gthings_crt_initializers.py` and wired compile, self-test, execution, and artifact upload into the native PE workflow. The scanner inventories aligned 64-bit function-pointer runs in non-executable PE sections and records code references to those candidate ranges. It deliberately labels these only as candidates: C++ vtables and unrelated callback arrays can look similar, so no array is called a `.CRT$XCU` initializer table until its startup call path is confirmed.

Workflow run [51675832194](https://github.com/SmiteBoost/pokesprdat/actions/runs/51675832194), commit `4b60e1d7b8bb16d79810e98d61b6cdb367dff006`, was queued when this status update was written. Inspect its syntax/self-test result and candidate artifact before interpreting any pointer array. This pass is intended to narrow the CRT initializer table and the constructor call graph for the global `g_things` object; it does not alter the partial DAT/SPR.


## CRT initializer scan reviewed — no confirmed g_things constructor yet (2026-12-24)

Workflow [51675832194](https://github.com/SmiteBoost/pokesprdat/actions/runs/51675832194) completed successfully. The CRT candidate scanner found 1,746 aligned function-pointer runs across the PE's non-executable sections, but none is confirmed as the MSVC initializer callback range. The PE has no separately named `.CRT` section (its relevant sections are `.data` and `.rdata`; CRT subsections may be merged). The largest runs are dominated by SIMD/table reads and broad dispatch-style references, so ranking them as initializers would be a false positive.

The review records the top candidate families, evidence and limitations in [pxg_gthings_crt_initializer_review_20261224.md](pxg_gthings_crt_initializer_review_20261224.md). No constructor, skip-map insertion routine, per-case size, or actual skip-map entry was recovered. The 120 generic parser cases remain unresolved and the partial DAT/SPR is unchanged.

Next static route: inspect TLS/CRT startup dispatch data and trace the actual `_initterm`-style callback loop, then follow the relevant constructor to writes of the `g_things` tree. If that fails, a post-startup process-memory snapshot of the initialized tree is needed. Do not infer map sizes or production Item IDs.

## TLS callback startup path: CRT dispatcher found, g_things constructor not yet identified (2026-12-24)

The startup audit artifact from workflow run [51678441460](https://github.com/SmiteBoost/pokesprdat/actions/runs/51678441460) confirms three PE TLS callbacks (`0xAD1810`, `0xAD17E0`, `0xACE290`) and an import for `msvcrt.dll!_initterm` at IAT RVA `0x1479060`.

Important correction: the first audit's `iat_xrefs` list contained references to several KERNEL32 imports because it also records imports referenced by TLS callbacks. It found **zero** references to the `_initterm` IAT slot. Therefore `_initterm` is imported but no callsite has yet been established; do not describe it as called.

The TLS callback at RVA `0xAD1810` has a branch for reason 2 that walks an 8-byte callback-pointer range and invokes each non-null entry. Both computed range endpoints resolve to RVA `0x122BF08`, so this particular branch is empty in the captured image. The callback at RVA `0xAD1810` calls internal routine `0xAD2280` for process attach (reason 1). The callback at RVA `0xAD17E0` calls the same routine for process detach (reason 0) and thread detach (reason 3). This direct callee is the next concrete static target; it has not yet been shown to initialize `g_things`.

To avoid disassembling adjacent functions as if they were part of a TLS callback, `pxg_audit_native_pe_startup.py` now uses the PE32+ exception directory's runtime-function boundaries and emits direct TLS call targets plus separate callee disassemblies. Commits: `b1950a0` (runtime-function bounds and callees) and `767e256` (Capstone immediate-operand correction). Syntax and native scan workflows are running for the updated head; inspect their results before treating the new disassembly as validated.

Next: inspect routine `0xAD2280` and its direct callees for writes/references to the `g_things` pointer slot RVA `0x1178990`, the object RVA `0x13B6C40`, or its tree fields `+0x208/+0x210`. The 120 generic attribute cases and their payload sizes remain unresolved. The experimental partial DAT/SPR is unchanged.


## g_things TLS dispatch closed; Lua load callbacks identified (2026-12-24)

Native PE workflow [51679428784](https://github.com/SmiteBoost/pokesprdat/actions/runs/51679428784) completed successfully with the corrected PE32+ `.pdata` function boundaries. TLS callbacks `0xAD1810` and `0xAD17E0` call `0xAD2280`, but that routine is a CRT/TLS lifecycle dispatcher, not the `g_things` constructor: its RIP-relative data references resolve to `0x1474560`, `0x1474568`, and `0x1474580`, and it has no references to the `g_things` pointer slot `0x1178990`, object RVA `0x13B6C40`, or tree fields `+0x208/+0x210`. The earlier constructor hypothesis is rejected.

The more useful route is the Lua binding registration function `0x285FD0`. Its instruction sequence constructs the binding name `g_things`, registers `loadDat` with callback RVA `0x28A7B0` (LEA at `0x286074`), and registers `loadDatExtra` with callback RVA `0x287470` (LEA at `0x28611E`). These two methods are the next static targets because they may load or populate the generic attribute skip-size tree.

The cleanup routine `0x286A90` independently confirms that the tree root is stored at `g_things+0x210`; it walks nodes, recursively releases child links through `0x2849A0`, and frees nodes with size `0x28`. The generic parser's node fields remain U16 key at `+0x20` and U16 mode/value at `+0x22`.

### Correction to the previous object dump

The previous scanner's generic RVA-to-file-offset conversion could return unrelated file bytes for the pointed object at RVA `0x13B6C40`, because the target is in `.bss` with raw size zero. Those reported object dump bytes/qwords are invalid and must not be interpreted as live object contents. The static instruction xrefs and function disassembly remain valid. Commit `19d12a766a406286ce294a606cb08041ffad4321` adds a raw-section-backing check, explicit `not_file_backed` status, and a regression test. Validation is pending in workflow [51681122381](https://github.com/SmiteBoost/pokesprdat/actions/runs/51681122381).

Detailed evidence and next steps: [pxg_gthings_tls_and_lua_method_targets_20261224.md](pxg_gthings_tls_and_lua_method_targets_20261224.md). The 120 generic case sizes remain unresolved. The experimental partial DAT/SPR remains unchanged.


## g_things load method disassembly targets wired into scanner (2026-12-24)

Commit `52406798b3bd60d09294aee836a1ea90e3840a78` extends `pxg_scan_native_attribute_skip_map_xrefs.py` to include complete PE `.pdata` function dumps for the two callback targets recovered from `0x285FD0`: `0x28A7B0` (`g_things.loadDat`) and `0x287470` (`g_things.loadDatExtra`). The native scan is running as workflow [51681367884](https://github.com/SmiteBoost/pokesprdat/actions/runs/51681367884); inspect its artifact for each wrapper's direct calls and data references before inferring what populates the skip-size tree.

The `.bss` raw-backing guard and regression self-test are included in this scanner revision. The prior syntax/self-test workflow [51681122405](https://github.com/SmiteBoost/pokesprdat/actions/runs/51681122405) completed successfully; the corresponding native scan [51681122381](https://github.com/SmiteBoost/pokesprdat/actions/runs/51681122381) is still executing. No new payload sizes or DAT/SPR production mappings are claimed.


## g_things load methods and skip-map audit completed (2026-12-24)

The corrected native PE workflow [51681367884](https://github.com/SmiteBoost/pokesprdat/actions/runs/51681367884) completed successfully. Its artifact `pxg-native-pe-loader-xrefs` (ID `17806864888`) was inspected. The 64-bit skip-map scan reports 183 code references to global pointer slot RVA `0x1178990`; its initial qword points to RVA `0x13B6C40` in `.bss`, so the scanner correctly reports `not_file_backed` and emits no object bytes. This corrects the previous invalid zero-xref scan and prevents treating unbacked bytes as a live object dump.

The tree access audit finds 13 accesses across five functions. Tree header/sentinel is at `g_things+0x208`, root at `+0x210`. Parser `0x28ECD0`, lookup path `0x28E770`, and consumer `0x295430` read these fields. `loadDat` at `0x28A7B0–0x28B444` clears the previous tree via `0x2849A0`, zeros root `+0x210`, and restores header links `+0x218/+0x220` to `+0x208`. The two Lua callback targets are now bounded by PE `.pdata`: `loadDatExtra` `0x287470–0x28A2B9` and `loadDat` `0x28A7B0–0x28B444`. Both call ThingType parser `0x28ECD0`.

This validates the entry points and tree reset/consumer paths, but does not recover any of the 120 generic skip-size values or identify the insertion source. No production DAT/SPR output changed. Detailed evidence and next steps: [g_things load methods and skip-map audit](pxg_gthings_load_methods_skip_map_audit_20261224.md).


## Correction: attribute tree is embedded in ThingType (2026-12-24)

A register/data-flow re-review of native helper `0x28E770` corrects the previous broad interpretation of `+0x208/+0x210) as fields of the global `g_things` object. The function saves its incoming `rcx) as `rbx`, reads category/ID from `rbx+0x1C/+0x20`, and performs tree lookup using `rbx+0x208` with end/sentinel at `rbx+0x210`. Those offsets therefore belong to the ThingType instance passed to the helper. The global `g_things` pointer is loaded separately from slot RVA `0x1178990` and `g_things+0x230` is passed as a distinct lookup key/context. Function `0x295430` shows the same ThingType-relative base pattern.

The prior tree access audit must be interpreted with each instruction's base register; it is not valid to label every `+0x208/+0x210` access as global-manager fields. The corrected target is the per-ThingType tree. The next step is to establish whether `0x28CAD0` inserts nodes into it, using its caller and actual writes/arguments. No skip-size values are yet confirmed. Details: [ThingType-owned attribute tree correction](pxg_thingtype_owned_attribute_tree_correction_20261224.md).


## Generic attribute insertion helper is per-ThingType, not the global skip-size map (2026-12-24)

Native scan workflow [51682418972](https://github.com/SmiteBoost/pokesprdat/actions/runs/51682418972) completed successfully; Python syntax/self-tests [51682418938](https://github.com/SmiteBoost/pokesprdat/actions/runs/51682418938) also passed. Artifact `17807467440` was inspected, including full `.pdata` disassembly for helper `0x28CAD0`.

The helper is an ordered associative-container insertion routine (allocates a `0x48`-byte node, compares key ranges through `0xAE59A0`, links the node through `0xEE1500`, and increments the container count at `+0x28`). Its callsite in ThingType parser `0x28ECD0` at `0x290C65–0x290C7F` passes `rcx=&ThingType+0x208`, `rdx=r12` (current attribute ID), and `r8=&stack_temp` whose qword is the parsed value pointer. Parser entry sets the same object's category/ID fields at `+0x1C/+0x20`, confirming the base is the current ThingType instance, not global `g_things`.

**Conclusion:** `0x28CAD0` inserts per-ThingType attribute entries. It is not evidence for the global `g_things` skip-size tree, and must not be used to infer any of the 120 generic payload sizes. This rejects the previous tentative hypothesis that the `0x290C65` call populated the global skip-size map. The global manager's skip lookup remains the separate path in parser `0x28EDD0`, which loads the manager pointer from slot RVA `0x1178990` and looks up the U16 attribute key in the manager-owned tree.

The two Lua load callbacks remain validated as parser entry paths, but no insertion routine or table supplying the global skip-size values has yet been proven. Next work should trace `loadDatExtra` and manager initialization/lookup callers for writes to the manager-owned tree, keeping per-ThingType attribute maps separate. The experimental partial DAT/SPR is unchanged.


## 0x28CAD0 identified as ThingType string-map insertion, not skip-size table (2026-12-24)

Workflow [51682418972](https://github.com/SmiteBoost/pokesprdat/actions/runs/51682418972) completed successfully; artifact ID `17807467440` was inspected. The parser `0x28ECD0` calls `0x28CAD0` at `0x290C7F`, passing `ThingType+0x208` as the tree, an insertion hint, and a temporary string-range descriptor. The helper allocates a `0x48)-byte node, constructs a string key at `+0x20) (inline buffer at `+0x30)), initializes the U32 mapped field at `+0x40) to zero, compares string keys, and inserts into an ordered tree via `0xEE1500`.

Lookup helper `0x28E770` reads node `+0x40), validates it against the current category's ThingType vector length, and uses `0x284D00` to retrieve a ThingType by category/index. Thus the per-ThingType tree is a text-keyed ThingType lookup/remapping structure (or closely related name-to-category-index map), not the source of the 120 generic attribute skip sizes. Do not transfer these node values into the missing size table.

Detailed disassembly and argument evidence: [ThingType string-map helper 0x28CAD0](pxg_thingtype_string_map_helper_28cad0_20261224.md). The 120 dynamic sizes remain unresolved; resume analysis at the generic attribute parser dispatch and its actual size-table initialization/source.


## Distinguish the two +0x208/+0x210 trees (2026-12-24)

The ThingType-relative tree correction is scoped to the tree accessed by `0x28E770`, `0x295430), and `0x28CAD0): it is embedded in a ThingType and is string-keyed. A separate global tree is confirmed in the generic parser branch shared by 120 cases at `0x28EDD0`: `r9) is loaded from the global pointer slot `0x1178990`, the root is read from `[r9+0x210]`, and the sentinel is `r9+0x208). This global tree is searched by U16 attribute case key at node `+0x20); a matching node's U16 value is read from `+0x22) at `0x29114F). The value `0xFFFF) has a special branch; other values are passed to `0x46FF70).

Therefore there are two different structures with matching offsets:
- Per-ThingType string map: node key is textual, mapped U32 at `+0x40), insertion helper `0x28CAD0).
- Global generic-attribute map: U16 case key at node `+0x20), U16 mode/value at `+0x22), consulted by the 120 dynamic cases.

The 120-case lookup path is now confirmed, but the global map's population source and the meaning of all U16 values are still unresolved. Do not use `0x28CAD0) as its insertion helper. Updated interpretation: [ThingType-owned tree correction and dual-tree scope](pxg_thingtype_owned_attribute_tree_correction_20261224.md).


## g_things.loadKeys callback identified (2026-12-24)

The Lua binding registration function `0x285FD0` constructs the method name `loadKeys` (immediate bytes decode to ASCII `loadKeys`) and registers callback RVA `0x285760` through the function pointer LEA at `0x2861C5`. This is distinct from `loadDat` (`0x28A7B0`) and `loadDatExtra` (`0x287470`). Because a key-loading method may be related to the global generic-attribute skip metadata, scanner commit `23b4b3f4151f1aa583f9b94dfc91b4c2013f317c` adds `0x285760` as an explicit `.pdata`-bounded disassembly target. Its native scan and syntax workflow should be inspected before assigning semantics. The per-ThingType insertion helper `0x28CAD0` remains separate and is not evidence of global skip-size population.


## Generic attribute skip reader and loadKeys path audited (2026-12-24)

Successful native PE workflows [51683918197](https://github.com/SmiteBoost/pokesprdat/actions/runs/51683918197) and [51684122215](https://github.com/SmiteBoost/pokesprdat/actions/runs/51684122215) produced artifacts `17807758452` and `17808428848`; all scanner self-tests and both executable scans passed. The expanded artifact includes complete `.pdata`-bounded disassembly for `0x46FF70`, `0x28E880`, and `0x285760`.

The U16 value read from the global manager tree node `+0x22` and passed to `0x46FF70` is used as a position advance: the helper adds it to a stream offset/current position and dispatches to `0x46FEE0`. This is strong evidence for a byte-distance/skip role, not a ThingType ID or sprite dimension. The exact stream seek semantics still require the callee disassemblies of `0x46FEE0` and `0x7DE8E4`; do not publish guessed per-case values yet.

The complete `0x28E880` function initializes a ThingType-like object, including its own containers and tree sentinels, with category/ID written at `+0x1C/+0x20`. It is not evidence of global manager-tree population. The `g_things.loadKeys` callback `0x285760` opens a resource named ASCII `key`, reads structured records, and calls `0x2924B0` for record processing. Its own disassembly does not show direct writes to manager tree fields `+0x208/+0x210`; the helper `0x2924B0` remains unclassified, so `loadKeys` is a lead, not a proven insertion path.

Scanner commit `51356d6a14dff9ae28b06213cab4690e4ff1d0d6` adds explicit targets `0x46FEE0`, `0x7DE8E4`, `0x2924B0`, `0x45C700`, and `0x45A440`. Detailed evidence: [native generic-attribute skip reader and loadKeys audit](pxg_native_generic_attribute_skip_reader_loadkeys_audit_20261224.md). The next native workflow should be inspected for the stream helper and record parser contracts. The 120-case map values remain unrecovered; the partial DAT/SPR remains unchanged.


## Global generic-attribute map reset traced to loadDat (2026-12-24)

A follow-up review of native `loadDat` at RVA `0x28A7B0` confirms it receives the manager/`g_things` instance in RCX (saved to R13), destroys the existing tree rooted at `this+0x210` via `0x2849A0`, then resets the sentinel/root links at `this+0x208/+0x210/+0x218/+0x220` and clears the count at `this+0x228`. This occurs before the DAT stream parsing loop. The global generic-attribute skip map is therefore explicitly lifecycle-managed by `loadDat`; its population writer remains unidentified. The ThingType-owned `0x28CAD0` insertion is still unrelated. Evidence and exact instruction RVAs: [native generic-attribute skip reader and loadKeys audit](pxg_native_generic_attribute_skip_reader_loadkeys_audit_20261224.md).

Scanner commit `ad69d7c` adds bounded raw-backed disassembly windows for helper call targets that lack `.pdata` entries, including `0x2924B0` (loadKeys record helper), `0x46FEE0`, `0x7DE8E4`, `0x45A440`, and `0x45C700`. These windows are not asserted to be complete function boundaries. Inspect the workflow artifact before assigning semantics or changing DAT/SPR output.


### Follow-up: loadKeys is a key-file validator, not the global skip-map writer

The expanded native scan completed successfully. Full body `0x285760–0x285FC6` builds resource name `key`, opens it, creates a stream, validates checksum/header fields, iterates key records, and calls `0x2924B0` per record. The helper sets a per-record flag at `+0xA8`, updates `+0xA0`, and on an error path references global pointer slot `0x1178990` only to call `0x287290` with an error/context object. Neither function shows tree-link writes or insertion into the manager-owned tree. Thus `loadKeys` is not a supported explanation for the 120 generic attribute skip-size cases. Details: [loadKeys audit](pxg_native_generic_attribute_skip_reader_loadkeys_audit_20261224.md).


## Exact generic attribute skip/seek semantics confirmed (2026-12-24)

The disassembly from workflow `51687670064` confirms the byte-skip contract. `0x46FF70` computes current stream position plus the supplied byte count. `0x46FEE0` either bounds-checks against buffered stream size (`+0x50)) and updates current position (`+0x48), or invokes the backing stream's virtual seek operation. Thus non-`0xFFFF` values from global-tree node `+0x22` are fixed byte counts. The `0xFFFF` branch at parser `0x291530` reads a U16 length using `0x470070` and skips that many bytes: it means U16-length-prefixed payload.

The `loadKeys` callback record loop calls `0x2924B0`, which updates per-record object fields and delegates to `0x2921B0`; no direct global tree insertion is visible in the wrapper. Follow-up scanner commit `eab2fbd2ee756c688ba31fa5d593a6029d277e7b` adds `0x2921B0`, `0x292540`, `0x287290`, and `0x46F640`. Workflow [51688665767](https://github.com/SmiteBoost/pokesprdat/actions/runs/51688665767) is pending. Evidence and caveats: [generic skip reader/loadKeys audit](pxg_native_generic_attribute_skip_reader_loadkeys_audit_20261224.md), updated in commit `17c7b602ccd572f15feaeccf1b8dd75c01bc96ac`.

The global tree's actual U16 key/value entries remain unrecovered. Do not confuse the per-ThingType tree with the manager-global tree, and do not assign guessed byte counts to the 120 generic cases.


## Candidate 0x2B9F20 rejected as global skip-map writer (2026-12-25)

Native workflow [51716796861](https://github.com/SmiteBoost/pokesprdat/actions/runs/51716796861) completed successfully and produced artifact `17822485054`. Full disassembly of `0x2B9F20–0x2BAF34` and insertion helper `0xEE1500–0xEE17DF` shows that the call at `0x2BA90A` inserts into a function-local red-black tree, not the manager-global attribute skip map. The header/sentinel is stack-local (`[rsp+0x40]` points to the local structure at `[rsp+0x148]`); inserted nodes are `0x28` bytes and use a 32-bit sort key at node `+0x20`. This differs from the target skip-map's manager-relative header/root at `g_things+0x208/+0x210` and U16 key/value pair at node `+0x20/+0x22`. The global pointer load at `0x2BA650` is a separate operation and does not establish that the local insertion call targets the skip map.

Therefore `0x2B9F20` is rejected as the missing writer. The 120 dynamic cases and their U16 byte-skip/length-prefix values remain unresolved; no DAT/SPR output changed. Detailed evidence and next steps: [candidate 0x2B9F20 rejection report](pxg_native_candidate_2B9F20_rejected_global_skip_map_20261225.md). Artifact SHA-256: `9580d24ff2b3ddefdec14cef44b541c8ffcc29124a645f41c11704d96f83de44`.


## U16-key tree insertion candidates audited (2026-12-25)

Native workflow [51721203684](https://github.com/SmiteBoost/pokesprdat/actions/runs/51721203684) completed successfully (artifact `17823224697`). The functions `0x21EC30` and `0x21ECF0` are confirmed U16-key red-black-tree insertion methods: they receive a container object in RCX/RSI, allocate `0x28`-byte nodes, store the key at `node+0x20`, pass `this+8` as the tree header to `0xEE1500`, and increment a count at `this+0x28`. This receiver-relative layout is compatible with a tree container but does not prove that the receiver is `g_things` or that `this+8` is `g_things+0x208`. The high byte of the U16 field at `node+0x22/+0x23` is not explicitly initialized in the visible insertion routine; do not infer a skip value of zero. Candidate `0x21F4C0` has a different `0x48`-byte/string-like node layout and is lower priority.

Next step: scan all executable direct-call xrefs to `0x21EC30`, `0x21ECF0`, and search helper `0x21E890`; inspect callers to establish receiver provenance. The 120 generic attribute cases and their skip/length-prefix values remain unresolved. No DAT/SPR output changed. Detailed evidence: [U16-key tree insertion candidate audit](pxg_native_u16_tree_insert_candidates_20261225.md). Commit: `8daad04bbe6234489e7b591fcaf889481808ade1`.


## Global skip-map writer identified: 0x2851B0 (2026-12-25)

The missing writer for the manager-global generic-attribute skip map is identified as native function `0x2851B0`. In the main `loadDat` path (`0x28A7B0`), the manager pointer is saved in R13 at `0x28A7D2`; the caller resets the manager tree at `+0x208/+0x210/+0x218/+0x220` and count `+0x228`, then calls `0x2851B0` at `0x28ABA1` with `RCX=R13` and `RDX=R15`. The callee saves manager in R12 and reader-pointer holder in R14, sets R13 to `manager+0x208`, resets root/leftmost/rightmost/count, reads a U16 entry count via `0x470070`, then loops reading U16 key and U16 value pairs. It stores key at node `+0x20`, value at node `+0x22`, inserts with `0xEE1500` using `R9=manager+0x208`, and increments count at `manager+0x228`. This matches the exact global tree layout used by the generic attribute handler. `loadDatExtra` (`0x287470`) is a second caller at `0x287754`, but its receiver/auxiliary-map relationship still needs separate tracing. The actual U16 table values and their source bytes have not yet been extracted; no DAT/SPR output changed. Detailed disassembly and evidence: [global skip-map writer 0x2851B0](pxg_native_global_skip_map_writer_2851B0_20261225.md).


## Runtime capture prepared for the global skip map (2026-12-25)

The call path now gives an exact runtime capture point. In `loadDat`, `r15` is initialized as the address of the local reader pointer at `0x28A98A`; `0x45C700` creates the reader into that slot at `0x28A99E`. The stream is then initialized by `0x46F8F0`, and its buffered U16/U32 readers use cursor `+0x48`, buffer size `+0x50`, buffered flag `+0x4D`, and data pointer `+0x58`. Immediately before the skip-map call, the loader consumes signature/checksum and additional header metadata, so the map starts at the reader's live cursor at entry to `0x2851B0`, not at the beginning of the DAT file.

Added read-only Frida capture script [`pxg_capture_global_skip_map.py`](../pxg_capture_global_skip_map.py), commit `56f4f1e1fc6848f47a567c233dc78ee9b36f540b`. It hooks `pxgme.exe + 0x2851B0`, records the reader cursor/buffer metadata, extracts the U16 count and U16 key/value records when buffered bounds validate, and independently traverses the completed manager tree to cross-check the entries. It supports `--spawn` because attaching after the initial DAT load would miss the call. Python syntax workflow [51723934839](https://github.com/SmiteBoost/pokesprdat/actions/runs/51723934839) was queued at report time.

The `loadDatExtra` caller at `0x287754` passes its original `this` receiver unchanged from `[rsp+0x410]` to `0x2851B0`; its reader pointer holder is `[rsp+0xB8]`. This proves the helper is reused by both loader paths. Whether both calls target the same live manager instance and which call's map is ultimately active still needs runtime evidence. No actual map values have been captured yet, and no DAT/SPR output changed.


### Capture refinement: verify manager against g_things global pointer

Follow-up commit `490c22a49e3a52e8d62ff53f6155c531fb553403` extends `pxg_capture_global_skip_map.py` to read the live pointer slot at module RVA `0x1178990` and record whether the `0x2851B0` receiver equals the current global `g_things` pointer. This makes the runtime capture independently verify receiver identity instead of relying only on static caller provenance. The syntax workflow for the initial capture-script commit remains in progress at [51723934839](https://github.com/SmiteBoost/pokesprdat/actions/runs/51723934839); recheck it before asking the user to execute the script.


## Global skip map captured and cross-validated at runtime (2026-12-25)

The Frida log `Saidas/pxg_global_skip_map_capture.jsonl` now contains a complete invocation of `0x2851B0`. The receiver matched the live global pointer slot `0x1178990` (`manager_matches_global_things=true`). The stream table contained 67 U16 key/value entries beginning at reader cursor 14; its raw length was exactly 270 bytes (`2 + 67*4`). After the writer returned, an in-order traversal of the manager tree visited 67 nodes, matched the declared count, and reproduced every stream key/value pair in the same order with no traversal error.

Normalized exact mapping: [`pxg_global_skip_map_entries_20261225.csv`](pxg_global_skip_map_entries_20261225.csv). Detailed validation and distribution: [runtime capture report](pxg_global_skip_map_runtime_capture_20261225.md). The captured map contains 41 fixed-byte-skip entries and 26 `0xFFFF` U16-length-prefixed entries. Fixed skip frequency: 1 byte (8), 2 (11), 3 (1), 4 (15), 6 (1), 7 (1), 8 (1), 11 (1), 16 (2).

This validates one runtime `loadDat` map. It does not yet prove full coverage of all 120 shared dynamic parser cases or explain the relationship of the `loadDatExtra` call to an auxiliary/second map. Cross-reference the 67 captured keys against all 185 native attribute dispatch cases and the 120 shared dynamic arms, then investigate `loadDatExtra`. No final DAT/SPR output has been modified.

Commits: `0d5fe26274c1c3de88f77912e192d1d38a2966ec` (normalized CSV), `a9bc10f16a9030aaca13a30fe136c73cf0820d6c` (capture report).


## Runtime global skip-map table recovered (2026-12-25)

The committed runtime capture `Saidas/pxg_global_skip_map_capture.jsonl` (commit `d558646697e7301f381f89bac384b700542c3248`) confirms the `0x2851B0` receiver is the live `g_things` global pointer (`manager_matches_global_things=true`). The function reads 67 U16 key/value entries. After return, an independent traversal of the manager tree finds exactly 67 nodes, declared count 67, no traversal error/truncation, and the entries match the input table exactly. The raw table begins at reader cursor 14 in a 5,702,091-byte buffered stream.

Cross-reference against the previously verified 120 cases targeting generic handler `0x28EDD0` finds 22 IDs with explicit map entries and 98 absent IDs. The handler's map-miss branch was already verified to skip zero payload bytes and store boolean true. Therefore the captured build's generic cases divide into 22 explicit skip rules and 98 zero-byte skips. For present entries, values other than `0xFFFF` are fixed byte counts; `0xFFFF` means read a U16 length and skip that payload. This resolves the actual skip rule for all 120 generic cases in this captured build.

Artifacts:
- Full 67-entry table: `Saidas/pxg_global_skip_map_entries_20261225.csv` (already committed by concurrent work; verified against the capture).
- 120-case crosswalk: `Saidas/pxg_global_skip_map_generic_cases_20261225.csv`.
- Structured capture and intersection: `Saidas/pxg_global_skip_map_analysis_20261225.json`.
- Detailed report: `Saidas/pxg_global_skip_map_runtime_recovery_20261225.md`.

Commits from this update: `eb65f21531fb49659500d1a5c4e1757fb3363184`, `e9c6f3cd9642d65c3ad67aabb0fab37ed72b2068`, `69387afd33330ecffa65932c5af29adde0198733`. This is client-build-specific runtime evidence. It does not yet decode the semantic payloads or prove their conversion into Redemption 10.98 attributes. No partial DAT/SPR was modified.


### Dispatch cross-reference reveals incomplete key coverage (2026-12-25)

Compared the 67 runtime map keys with the 185 native U16 dispatch cases (39 unique destinations) from artifact `17823917707`. The shared lookup branch at `0x28EDD0` has 120 case arms. Only 22 captured keys overlap those 120 case values: 98, 99, 136, 137, 139, 141, 142, 148, 149, 150, 151, 152, 153, 154, 155, 157, 158, 159, 160, 170, 178, 180. The remaining 98 dynamic-branch values are absent from this runtime map. Conversely, 45 captured keys route to other switch destinations. This is a verified key-set mismatch; do not infer zero values or synthesize missing rows. Explanations such as data-build differences, conditional paths, an auxiliary `loadDatExtra` map, or differing key semantics remain hypotheses. Full comparison and next steps: [dispatch cross-reference report](pxg_global_skip_map_dispatch_crossref_20261225.md). Commit: `6e7270a0ece72d5004a6d53e35b0fd2e6beaee56`.

Next: inspect the not-found path of the `0x28EDD0` lookup and capture `loadDatExtra` independently before claiming the 120 dynamic cases are fully covered.


Follow-up disassembly of the `0x28EDD0` lookup miss path clarifies the 98 absent dynamic keys: on a miss, parser reaches `0x28EE38`, sets its local dispatch flag/current attribute ID, and continues to common handler `0xBAE4A0` without invoking the metadata-driven stream skip. A hit performs the fixed-byte or U16-length-prefixed skip, then continues to the same handler. Thus absence is not interpreted as value zero and does not immediately fail; the map appears to provide optional pre-skip metadata for selected attributes. This does not yet prove compatibility for every target data version. Detailed control-flow update is appended to [dispatch cross-reference report](pxg_global_skip_map_dispatch_crossref_20261225.md). Commit: `3a30f95db47ce9844b43d271e50d9840f174d2b5`.


### Reconciliation of earlier dispatch-correlation caution

The earlier note that said not to infer zero behavior was written before the lookup-miss branch had been fully traced. The follow-up disassembly now establishes the behavior directly: for this captured build, a missing map key causes zero metadata-driven pre-skip bytes and continues to the common attribute handler. Therefore all 120 generic cases are classified in the 120-case crosswalk: 22 explicit map rules and 98 no-pre-skip cases. This does not mean a missing numeric map value of zero was stored; the key is absent and the parser takes a separate miss branch. The dispatch report now records this final resolution. The rules are still build-specific and do not decode payload semantics or the Redemption conversion.


### Reproducible analyzer for the recovered skip map

Added `pxg_analyze_global_skip_map_capture.py` (commit `ada29d18b5468b96f0ba7869ce41727ef877d27d`). It validates the runtime manager identity, writer-entry vs post-load manager pointer, U16 count, raw table bytes, duplicate keys, full tree traversal, declared node count, and exact equality between serialized input pairs and the completed tree. It then emits the 67-entry map, a 120-case generic-handler crosswalk, and machine-readable JSON. The synthetic self-test checks the generic case inventory and map-hit/miss behavior. The script and self-test were added to `.github/workflows/pxg-python-syntax.yml` in commit `c7e2e0aad305d0f73ec721bb01bd2b1f5ae4214b`. CI runs [51725197340](https://github.com/SmiteBoost/pokesprdat/actions/runs/51725197340) (analyzer commit) and [51725213484](https://github.com/SmiteBoost/pokesprdat/actions/runs/51725213484) (workflow update) were queued/in progress at report time.


### CI now analyzes the committed runtime capture

The Python workflow now runs `pxg_analyze_global_skip_map_capture.py` against the committed `Saidas/pxg_global_skip_map_capture.jsonl` and uploads the generated map/crosswalk/JSON outputs as artifact `pxg-global-skip-map-runtime-analysis`. Workflow change commit: `d7456feef5e88d482cefe10a4e17478e8b33e235`. This turns the runtime evidence checks into a repeatable CI gate rather than relying on manual inspection alone.


### Skip-map capture callsite attributed to loadDat (2026-12-25)

The committed Frida log contains one complete call to `0x2851B0`. Its return address resolves from the recorded module base to RVA `0x28ABA6`, inside the known `loadDat` function range `0x28A7B0–0x28B444`. The receiver matches the live `g_things` pointer, and the serialized table and completed tree both contain 67 matching entries.

No event from the known `loadDatExtra` callsite at RVA `0x287754` appears in this log. The log ended with `keyboard_interrupt`, so this is bounded evidence about the recorded session, not proof that `loadDatExtra` is never invoked. The existing hook already records caller addresses and will distinguish a future second invocation. Detailed attribution and exact next test: [callsite report](pxg_global_skip_map_callsite_attribution_20261225.md).

No DAT/SPR or parser output was modified.


### loadDatExtra invocation tracing added to Frida capture (2026-12-25)

The skip-map capture agent now hooks both native loader entry points in addition to the shared map-reader helper:
- `loadDat`: RVA `0x28A7B0`.
- `loadDatExtra`: RVA `0x287470`.

It emits paired `load_method_enter` / `load_method_leave` events with method name, RVA, thread ID, return address, `this` pointer, first three remaining argument registers, and return value. This allows a capture to distinguish “extra loader was not invoked” from “extra loader ran but did not reach the shared skip-map reader.” Existing skip-map event format and read-only behavior are preserved.

Script commit: `15021991b3c4ed27dbf3c788436236e609786456`. CI run: [51726545081](https://github.com/SmiteBoost/pokesprdat/actions/runs/51726545081) (queued at report time).

Next capture command remains:
```powershell
py .\pxg_capture_global_skip_map.py --spawn --duration 180 --max-events 8
```
After startup, exercise the client action that loads extra/custom things data if one is available. Inspect `load_method_enter` for `loadDatExtra`, then correlate its thread and time with any `global_skip_map_enter` event. No new user capture has been made yet; no second map is claimed.

## Native KIDX resolver path traced (2026-12-25)

Static disassembly now connects the ThingType frame consumer to the shared KIDX resolver: `0x28DC40` loads each selected frame-record KIDX and calls `0x29D2F0` at `0x28DD61` / `0x28DFB5`. The resolver uses a KIDX-keyed cache and, on a miss, calls KDAT fallback loader `0x29C9F0` at `0x29D676`. The fallback reads two U16 values and passes them to frame-buffer initializer `0x240240`, which multiplies the pair and initializes pixel storage. This supports a KIDX-to-image/frame-buffer resolution path; it does **not** prove recursive expansion of nested low-KIDX group markers.

This changes how the low-KIDX graph must be used: its 1,697 nodes / 1,696 resolved object IDs / depth 4 remain structural candidate reachability only. Do not flatten its transitive high-KIDX references into production ThingType sprite arrays. Next native experiment: trace `0x29D2F0` and `0x29C9F0` at runtime for one low KIDX and one high KIDX, recording cache hit/miss, KDAT stream offset, the two U16 dimensions, and the returned frame-buffer metadata. Full evidence and limitations: [native KIDX resolver report](pxg_native_kidx_image_resolver_path_20261225.md).

Validation: the latest Python syntax/self-test workflow [51725303550](https://github.com/SmiteBoost/pokesprdat/actions/runs/51725303550) completed successfully. No production DAT/SPR bytes were changed.



### Second loader-boundary capture: loadDatExtra not entered (2026-12-25)

The updated capture was committed as `0ea6243c526a10b26b46a25b4d5718036d120737`. It contains one paired `loadDat` entry/exit, one complete shared skip-map read, and no `loadDatExtra` entry/exit. The only map-reader caller resolves to RVA `0x28ABA6` inside `loadDat`; the receiver matches the live global `g_things` pointer. The 67 serialized key/value pairs match the 67-node completed tree with no traversal error. This repeats the normal-loader evidence and does not establish a second map.

The log ended with `keyboard_interrupt`. The absence of `loadDatExtra` events means that method was not entered in this captured session; it does not prove that the method is unused. Do not request another identical startup-only capture. First identify the Lua/native call path or client feature that invokes registered `g_things.loadDatExtra`, then capture while exercising that path. Detailed audit: [second capture report](pxg_global_skip_map_second_capture_audit_20261225.md). No parser, DAT, or SPR output changed.



### loadDatExtra is conditionally invoked only for development servers (2026-12-25)

The startup LuaJIT prototype for `assets/init.klua` calls `gameutil.isDevServer()` and invokes `g_things.loadDatExtra(root .. "extra")` only on the truthy branch. The false branch returns from the prototype without entering the native loader. This was verified against LuaJIT's `ISF`/paired-`JMP` semantics in the existing loader disassembly report.

This explains why the second native capture contains `loadDat` but no `loadDatExtra`: it is consistent with an ordinary non-development-server session. The capture does not record the predicate's return value, so false is an inference, not a direct runtime observation. Do not repeat an ordinary startup capture. A useful extra-loader test requires a runtime where `gameutil.isDevServer()` is true; otherwise instrument the LuaJIT call boundary to observe the predicate and branch.

The native registration remains `loadDatExtra -> 0x287470`; the ordinary loader is `loadDat -> 0x28A7B0`. Even if the extra path is reached, do not assume it inserts a second global skip map: it may parse additional ThingTypes while reusing the global map. Detailed reconciliation: [loadDatExtra development-server gate](pxg_loadDatExtra_devserver_gate_20261225.md).

Commit: `e93429c54d3e0f9b7e8a391e6fc4fddc190337f4`. No DAT/SPR or parser output changed.

## Item 383 targeted KIDX resolver capture refined (2026-12-25)

The committed full frame snapshot contains Item ThingType 383 with exactly 18 frame references: low KIDX 171–179 at even reference indices 0,2,...,16, interleaved with high KIDX 200950 at odd indices 1,3,...,17. The low refs use A=0/B=0; the repeated high ref uses A=0/B=1. Its frame vector count matches 3 layers × 3 pattern-X × 1 pattern-Y × 1 pattern-Z × 2 phases. This makes Item 383 a controlled low/high resolver test in one ThingType.

Review of the earlier 32-row resolver capture found only high KIDX calls and zero valid ThingType context joins. Review of the current probe also exposed a deduplication issue: retaining only the first context per KIDX could hide Item 383 when a shared key had already been seen under another ThingType. The probe now emits `kidx_image_resolver_context_result` per unique (KIDX, ThingType pointer, reference index), including native category/ID fields at ThingType +0x1C/+0x20, A/B, and decoded image dimensions/pixel-vector validity. Repeated calls are counted and later image success can emit an update event. The console now prints these per-reference results.

Report and exact capture criteria: [Item 383 resolver capture refinement](pxg_item383_resolver_capture_refinement_20261225.md). Code commits: `091e7a2` and `7479aca`. The new syntax/self-test workflow is pending; no new live capture has yet been made. No production DAT/SPR outputs were changed.

Static resource cross-check for Item 383: high KIDX 200950 maps to shard 27 / ordinal 5100, source dimensions 7x32, compressed record size 516, header offset 0xDA9BDE. Low KIDX 171–179 each resolve to KDAT object segments; 172/173 share physical record 172 as adjacent ranges, and 177/178 share physical record 177. These are resource-location facts only, not proof that low keys resolve through the image loader. Added to the Item 383 report.



## Item 383 resolver capture attempt audited (2026-12-25)

The newly committed `Saidas/pxg_resolver_only_item383_20261225.jsonl` is not a valid Item 383 runtime capture. It has 13 records: ten aggregate resolver rows (all high namespace, all without valid ThingType context), one getter inventory, and one getter return identifying category 1 (`Creature`). No `kidx_image_resolver_context_result` rows were recorded. The ten unrelated high-KIDX image vectors are valid, but they do not establish anything about Item 383 or KIDX 171–179/200950 in its frame vector. The raw capture was preserved unchanged and audited in `Saidas/pxg_item383_resolver_capture_audit_20261225.md`. Retry with a new filename, explicitly opening/reopening the Item 383 preview after Frida attachment and keeping it rendering. No DAT/SPR production output changed.


### Item 383 per-reference resolver analyzer added (2026-12-25)

Added `pxg_analyze_item383_resolver_capture.py` to validate the exact 18-reference native frame vector for Item ThingType 383. It checks category/ThingType ID, reference index, KIDX, A/B, `context_valid`, and `kidx_argument_matches_record`; it merges later per-reference image-update events and reports decoded-image validity separately from tuple identity. Outputs are CSV, JSON, and Markdown. Its self-test covers all 18 expected references, a missing reference, and an A/B mismatch.

The PowerShell resolver-only runner now points to the new `kidx_image_resolver_context_result` event type and prints the analyzer command. The old file `Saidas/pxg_resolver_only_item383_20261225.jsonl` currently contains only 13 events from an earlier capture and has zero Item 383 context-result rows; it must not be mistaken for the new targeted capture.

Commits:
- `b29ee75` — analyzer.
- `f2fae8d` — runner instructions.
- `70f9d09` — CI compile/self-test integration.

Next runtime command, from repository root while PXG is open:
```powershell
powershell -ExecutionPolicy Bypass -File .\\run_pxg_thingtype_snapshot.ps1 -ResolverOnly -DurationSeconds 120 -OutputPath "Saidas\\pxg_resolver_only_item383_20261225.jsonl"
```
After attachment, open/reopen the preview that renders native Item 383 and keep it visible/rendering through the observation window. Analyze the resulting file:
```powershell
py .\\pxg_analyze_item383_resolver_capture.py --input "Saidas\\pxg_resolver_only_item383_20261225.jsonl" --output-dir "Saidas\\pxg_item383_resolver_analysis_20261225"
```
A complete capture should contain 18 valid per-reference context rows. The report distinguishes complete context mapping from successful image decoding. No DAT/SPR builder or production output was changed.


## Item 383 resolver capture: uploaded file is pre-instrumentation (2026-12-25)

Audit of `Saidas/pxg_resolver_only_item383_20261225.jsonl` at commit `98cf288ba9841e68d7aeb78ecbf900ae432a7b6d` found only 13 JSONL records: one ready event, ten `kidx_image_resolver_result` events, one ThingType inventory event, and one getter return event. There are zero `kidx_image_resolver_context_result` or `kidx_image_resolver_context_image_update` events. All ten resolver calls have `context_valid=false`, and none identifies Item category 0 / ThingType 383. KIDX 145360-145363 each resolved an image vector with dimensions/pixel count internally consistent, but this does not associate them with Item 383's 18 frame-reference records.

The capture commit predates the context-capture implementation commits `b29ee75f0a54c8f885259a7d00a7a26983f2bd67`, `f2fae8d51c669c65b0c9b4f85a96eef00f1a7d64`, and `70f9d09548c0e7bd178039d0950e92e6f4a065db`. The runner refuses to overwrite an existing output path. Therefore the next capture must use a NEW filename, for example:

```powershell
powershell -ExecutionPolicy Bypass -File .\\run_pxg_thingtype_snapshot.ps1 -ResolverOnly -DurationSeconds 120 -OutputPath "Saidas\\pxg_resolver_only_item383_context_20261225.jsonl"
```

After the probe attaches, open/reopen the native preview that renders Item 383 and keep it rendering during the observation window. Then analyze the new file:

```powershell
py .\\pxg_analyze_item383_resolver_capture.py --input "Saidas\\pxg_resolver_only_item383_context_20261225.jsonl" --output-dir "Saidas\\pxg_item383_resolver_context_analysis_20261225"
```

Do not treat the old capture as evidence of a ThingType-to-KIDX mapping. Preserve both raw captures; do not overwrite the earlier JSONL.


### Second Item 383 resolver capture: consumer correlation works, but preview was Creature (2026-12-25)

Audited the updated `Saidas/pxg_resolver_only_item383_20261225.jsonl` (commit `ecf8a74242b2cb8661a0fdab9a2e087aca8f058c`): 778 valid JSONL records, comprising 771 aggregate resolver results, three per-reference context results, and three context updates. All three valid contexts are category 1 / Creature ThingTypes 4999, 6292, and 5687, reference index 4. Their decoded image vectors are valid and dimensions match pixel counts. This proves the consumer-callsite context correlation works for these Creature renders.

There are zero context results for target category 0 / Item ThingType 383. None of the expected KIDX 171–179 or 200950 appears in a ThingType context row. The capture is not evidence that Item 383's references fail; it shows that the wrong previews were rendered during the observation window.

Also fixed the Item 383 analyzer to accept `kidx_image_resolver_context_update` events, which are emitted when a resolver's context becomes valid after its initial result. Added a delayed-context regression self-test. Code commit: `232169c9571c4b43b882f9472c9d0b4a08f2b30d`. Full audit and next capture instructions: [Item 383 resolver capture audit](pxg_item383_resolver_capture_audit_20261225.md).

Next capture must use a new filename and explicitly open/reopen the native Item preview for category 0 / ThingType 383 after the probe attaches. Command:
```powershell
powershell -ExecutionPolicy Bypass -File .\run_pxg_thingtype_snapshot.ps1 -ResolverOnly -DurationSeconds 120 -OutputPath "Saidas\pxg_resolver_only_item383_targeted_20261225.jsonl"
```
Then run the analyzer with `--require-complete`. No DAT/SPR production output changed.


### Third Item 383 resolver capture: category vector present, wrong consumer path (2026-12-25)

The targeted capture and analyzer outputs were committed at `ed8dc246f200271e963d5264bdce1a832afb43f2`. JSONL has 730 valid records: 721 aggregate resolver results, three context results, and three delayed context updates. The analyzer reports `INCOMPLETE`, with 0/18 expected category 0 / ThingType 383 reference contexts. The three valid contexts are Creature category 1, ThingTypes 5687, 4999, and 6292, reference index 4.

This capture's inventory snapshot shows the Item category vector contains 70,401 entries, while the observed getter return is category 1 / Creature. Therefore Item ThingTypes are present in the manager; this run simply did not execute the Item 383 image-resolution consumer path. It is not evidence that Item 383 is absent or that its KIDX references are invalid. Preserve this capture; do not repeat broad preview capture with the same setup.

The delayed-context analyzer fix passed CI: [run 51728491776](https://github.com/SmiteBoost/pokesprdat/actions/runs/51728491776). Full audit: `Saidas/pxg_item383_resolver_capture_audit_20261225.md`. Audit/status commit: `1f005d971691d12e9ed4e6296f8bbc016f175ac3`.

Next engineering task: identify which UI action/consumer path renders an Item-category ThingType preview, or statically instrument the Item preview consumer directly. Continue only after the hook can prove category 0 / ThingType 383. Acceptance remains all 18 exact KIDX/A/B contexts; no DAT/SPR production outputs changed.

### 2026-12-25 — Item 383 capture strategy correction

- User confirmed no ThingType viewer/preview tool is being used; previous instruction to open an Item preview was not actionable.
- The documented animation-management Lua code enumerates only Creature, Effect, and Missile categories; it does not request Item previews.
- Item category vector is directly reachable from the native manager at `manager + 0x60`. Latest runtime inventory contains 70,401 Item vector slots.
- Next step: targeted read-only inspection of Item vector slot 383; validate object category at `+0x1C`, ID at `+0x20`, and extract its 18 frame KIDX/A/B tuples from `+0xB0`.
- This snapshot will not be misrepresented as image resolution. A separate native invocation/reachability path to frame consumer RVA `0x28DC40` and resolver RVA `0x29D2F0` remains necessary.
- Audit: `Saidas/pxg_item383_resolver_capture_audit_20261225.md`. No production DAT/SPR artifacts changed.

### 2026-12-25 — targeted Item 383 frame snapshot implementation

- Commit `2779baa06415f3033221a474b2d8bcc87d3ad952` updates `pxg_capture_thingtypes_getter.py` to read Item vector slot 383 after the first getter call, validate category 0 / ID 383, and capture up to 18 KIDX/A/B frame records.
- New JSONL event: `item383_frame_reference_snapshot`. It does not claim image resolution; native consumer RVA `0x28DC40` still needs to be reached for resolver evidence.
- No Item preview UI is required. The capture triggers on any observed category getter call.
- CI run `51729580512` was queued at update time; verify final conclusion before claiming success.
- Audit: `Saidas/pxg_item383_resolver_capture_audit_20261225.md`.

### 2026-12-25 — Item 383 native frame references recovered

- Capture `Saidas/pxg_resolver_only_item383_direct_20261225.jsonl`: 660/660 JSON lines valid; one targeted Item 383 snapshot.
- Confirmed live object category 0 / ID 383, vector slot 383, 18/18 frame references, pattern dimensions 3 layers × 3 X × 1 Y × 1 Z × 2 phases.
- Exact references alternate low KIDX 171..179 (A=0,B=0) and high KIDX 200950 (A=0,B=1), beginning with 171 and ending with 179.
- 650 resolver calls in this capture did not include any of these ten KIDX values; no Item 383 resolver context. Do not claim its images are resolved.
- Next: statically enumerate callers of native frame consumer RVA `0x28DC40`, identify Item render path and a safe normal action that draws Item 383. Then capture its resolver calls at RVA `0x29D2F0`.
- Audit: `Saidas/pxg_item383_resolver_capture_audit_20261225.md`. Production DAT/SPR unchanged.

### 2026-12-25 — enumerate callers of native frame consumer

- Live Item 383 snapshot is complete: 18 exact KIDX/A/B frame tuples recovered and recorded in the audit.
- Added direct-caller scan for native consumer RVA `0x28DC40` to `pxg_scan_native_pe_loader_xrefs.py`; output `thingtype_frame_consumer_callers.json` preserves caller argument setup and is included in workflow artifacts.
- Commits: scanner `be8ddbba8a1d4b53463dd4f54243d640f8920df5`; workflow `a7d6ea2b82b133a26901aabadc907b0b9049c985`.
- CI: native PE scan run `51730230424` and Python syntax run `51730230252` queued at status update; verify before claiming pass.
- Next: inspect the new direct caller list and determine the safe render/action path to drive Item 383 through the consumer. No manual native invocation and no production DAT/SPR change.


### 2026-12-25 — native Item frame consumer and KIDX cache path

- Native PE scan completed successfully in [workflow run 51730234624](https://github.com/SmiteBoost/pokesprdat/actions/runs/51730234624); artifact `17826424858`.
- PE64 scan found 9 direct calls to consumer RVA `0x28DC40`, grouped in caller functions `0x0CBCE0` (1), `0x25C9A0` (2), and `0x25E900` (6). The PE32 caller report is empty because the scanner currently skips 32-bit images for this direct-call pass; do not infer no PE32 callers.
- Consumer `0x28DC40` calls resolver/cache `0x29D2F0` twice. Static call setup passes the selected frame record's first U32 (KIDX in the live tuple layout), ThingType ID, category/index, output pointer, global cache/manager pointer, and an additional ThingType pointer at offset `+0xA0`.
- `0x29D2F0` performs bucket modulo + linked collision-chain lookup on a 32-bit key; cache miss/invalid path calls `0x29C9F0` to build/fallback. Two extra stack arguments at `[rsp+0x2E0]` and `[rsp+0x2E8]` still need semantic identification.
- This establishes a static candidate route `frame tuple -> 0x28DC40 -> 0x29D2F0 -> 0x29C9F0 on miss`, not runtime resolution of Item 383. The ten expected KIDX values still need to be observed with category 0 / ThingType 383 context.
- Detailed report: `Saidas/pxg_item383_frame_consumer_cache_path_20261225.md`; capture audit updated in `Saidas/pxg_item383_resolver_capture_audit_20261225.md`.
- Next: trace the two extra stack args and the `0x29C9F0` fallback inputs; then identify a normal game action that reaches Item 383 through one of the three caller functions. Do not synthesize native calls until argument/lifetime contracts are proven. No production DAT/SPR output changed.


- Follow-up fallback disassembly: `0x29C9F0` calls native reader helpers `0x470070` (U16), `0x470130` (U32), and `0x46FCA0` (counted byte reads). It XORs the two U16 values with `0xFACE` and a U32 with `0xBABACA11`; transformed U32 is range-checked to `0xFFFFFF`. The exact mapping to physical SPR offsets is still unknown. Detailed update: `Saidas/pxg_item383_frame_consumer_cache_path_20261225.md`.

- Additional static inference in `0x29C9F0`: stream fallback reads two U16 fields (XOR `0xFACE`), one U32 (XOR `0xBABACA11`), then reads the decoded U32 number of payload bytes and calls `0x8093B0` with expected output size `U16_A * U16_B * 4`. Likely dimensions + encoded payload length, but field labels/codec require runtime confirmation. The decoded U32 is a read length, not a proven SPR offset. KIDX-to-record/offset mapping remains unresolved. See `Saidas/pxg_item383_frame_consumer_cache_path_20261225.md`.


### 2026-12-25 — KIDX to native SPR reader table mapping

- Static fallback `0x29C9F0` indexes a vector using `KIDX - 1`; each 8-byte row contains a U32 reader index and U32 byte offset.
- It selects a reader pointer from a second vector at cache-node offsets `+0x28/+0x30` and calls seek helper `0x46FEE0(reader, offset)`. First vector header is at cache-node `+0x10/+0x18`.
- This establishes the static mapping route `KIDX -> (reader_index, byte_offset) -> reader -> seek`. Actual Item 383 row values and offset basis remain unverified.
- The fallback then reads two U16 fields XOR `0xFACE`, one U32 XOR `0xBABACA11` (used as payload length), reads that payload, and passes it to `0x8093B0` with output size U16_A × U16_B × 4. Do not mistake payload length for seek offset.
- Capture script now instruments `0x29C9F0` and `0x46FEE0`, with signature checks and match flags. Commits: implementation `358f3eaaf36efe8231cbac9b1b361ef5c65c4aec`; event correction `5ac8de47408f39d7c2aa3b2c3c63be192b8fe801`.
- Detailed report: `Saidas/pxg_item383_kidx_table_mapping_20261225.md`. CI runs: Python `51732124314`, native PE `51732124359` (pending at update time).
- Next: validate the Frida agent JS/self-tests, then capture Item 383 KIDX fallback rows in a fresh file. Cache hits may bypass the fallback. No production DAT/SPR changed.


### 2026-12-25 — Item 383 KIDX reader-offset capture tooling

- Updated `run_pxg_thingtype_snapshot.ps1`: ResolverOnly mode now explains that a normal in-client action must render the target Item; it no longer assumes a dedicated ThingType preview UI exists. After capture it runs the new offset analyzer and prints PASS/INCOMPLETE/MISMATCH plus missing KIDX values. Runner commit `9700bfecc09d8999d925f7b938bbe0db6532df80`; instruction-only correction commit `f4c499b26d55b5e46ebd057c45972b1f2687bead`.
- Added `pxg_analyze_item383_kidx_offsets.py` to filter the ten expected Item 383 KIDX values, validate reader-pointer/seek-offset matches, and export CSV/JSON/Markdown. Analyzer commit `fb19d0f8304709038047d35d0caa889ee023ae38`; strict parse/self-test commits `0720f8f5bc589ef322604032e5fd357f5d0e3c83`, `665597b3f055382b0605f8bdb53d5de4a2fc8f37`.
- Added compile/self-test CI integration in commit `adf761ccaac866699633f9e7181bada929dbb162`.
- Latest Python run `51732359935` (head `665597b3f055382b0605f8bdb53d5de4a2fc8f37`) and native PE runs `51732124359` / `51732072259` were pending/in progress when recorded; verify conclusions before claiming validation.
- Detailed analysis: `Saidas/pxg_item383_kidx_table_mapping_20261225.md`; audit: `Saidas/pxg_item383_resolver_capture_audit_20261225.md`.
- Next: wait for final CI and then capture to a new JSONL path. A cache hit may bypass fallback seek; absence of seek events is inconclusive. No production DAT/SPR output changed.


### 2026-12-25 — broad live KIDX fallback/seek capture

- Committed user capture: `Saidas/pxg_resolver_only_item383_offsets_20261225.jsonl`, commit `2c8a3094edf68647ce2b4c7315fdcba210bd45f7`.
- Parsed 3,327 JSONL records: 1,283 fallback lookup entries and 1,283 corresponding native seeks.
- All 1,283 observed reader-pointer and seek-offset pairs matched the computed KIDX table rows; zero mismatches. Category counts: Item 845, Creature 423, Effect 15; 247 distinct ThingType IDs and 20 reader indexes.
- None of Item 383's ten target KIDX values (171–179 and 200950) appeared in fallback/seek events. The capture still confirms Item 383's 18 frame tuples, but does not resolve them.
- This validates the fallback table/seek instrumentation on real runtime traffic, including other Item-category ThingTypes; it does not prove the target Item 383 mapping.
- Audit updated in commit `b126174df6726ff4e0fe44882a4905e29d0d9910`: `Saidas/pxg_item383_resolver_capture_audit_20261225.md`.
- Next: correlate the consumer/resolver ThingType identity at `0x28DC40` / `0x29D2F0` with target KIDX requests and identify a normal game action that exercises Item 383. Do not synthesize native calls or promote experimental mappings.
- No production DAT/SPR output or crosswalk changed.


### 2026-12-25 — resolver context hook register correction

- Disassembly cross-check found the two `0x28DC40 -> 0x29D2F0` callsites use different selected-frame registers: `R15` at `0x28DD61`, `R13` at `0x28DFB5`.
- The Frida hook had incorrectly used `R15` at both sites. It now selects the correct register per callsite and records `frame_register`.
- Commits: `0524115412d6463e0d8ad3f7cd2a9e5f61e397ff`, `6276b452fc109499f995e1e38aabd996babf31bd`.
- This may explain missing/incorrect context attribution in prior captures, but is not proof that it caused the Creature-only observations. Re-capture after CI success.
- Detailed report: `Saidas/pxg_item383_frame_consumer_cache_path_20261225.md`; capture audit: `Saidas/pxg_item383_resolver_capture_audit_20261225.md`.
- CI runs for corrected code: Python `51733263067` and native PE `51733263109`; verify final conclusions before asking for a new capture.
- No production DAT/SPR output or crosswalk changed.


### 2026-12-25 — register-corrected Item 383 resolver capture

- New user capture: `Saidas/pxg_resolver_only_item383_registerfix_20261225.jsonl`, commit `b47b0a5d0ea5b7e109c232650b5c474639a33ab4`.
- 2,181 valid JSONL lines, no malformed records; 804 fallback lookups and 804 seeks. All 804 reader-pointer and offset pairs match the KIDX table.
- 596 Item, 207 Creature, 1 Effect seek events. The 596 Item events cover 226 ThingType IDs (1294–61359); Item ThingType 383 was not among them.
- Six context results and six updates were captured, all valid Creature contexts (5687, 4999, 6292). Both consumer callsites were observed with correct frame registers: R15 at `0x28DD61`, R13 at `0x28DFB5`.
- No target KIDX 171–179 or 200950 was exercised. This is a negative observation for this capture window only; Item 383 itself remains confirmed in the live Item vector with 18 frame refs.
- CI success: `51733263067` Python; `51733263109` native PE scanner.
- Audit commit `24b00784034a3f19831c2c07883220dbceb3b21b`: `Saidas/pxg_item383_resolver_capture_audit_20261225.md`.
- Next: identify an actual in-client scene/action using native Item ThingType 383. If the user-visible identity is unknown, inspect native object construction and the ID-selection path; do not simply increase capture duration or borrow mappings from unrelated items.
- No production DAT/SPR output or crosswalk changed.


### 2026-12-25 — trace one level above the frame consumer

- The register-fixed capture confirmed both resolver callsites can produce valid contexts, but the capture still did not exercise Item 383; 596 Item seeks covered 226 different ThingType IDs, none 383.
- Added parent-function disassembly and direct-caller enumeration for the three known consumer callers: `0x0CBCE0`, `0x25C9A0`, and `0x25E900`.
- Scanner commit: `ef333ad88c843e0349caef7b90cae2431f8d1f00`. It will emit each parent function's disassembly and separate caller JSON reports in the existing native PE artifact.
- Detailed report updated: `Saidas/pxg_item383_frame_consumer_cache_path_20261225.md`, commit `843d4e6f60e9505ac3284a4fd72624cdca8bf08a`.
- Next: inspect the new parent callers and determine the natural game action/scene that selects native Item ThingType 383. Do not extend capture duration blindly or infer UI semantics from function addresses alone.
- CI for register-fixed capture passed: Python `51733263067`, native PE `51733263109`. The new parent-caller scanner run is triggered by the latest scanner commit and must be checked separately.
- No production DAT/SPR output or crosswalk changed.


- Parent-caller scan run 51734488932 completed successfully, but artifact 17829170993 omitted the new parent-function reports because the workflow upload step has an explicit filename allowlist. Fixed .github/workflows/pxg-native-pe-xrefs.yml to include thingtype_frame_consumer_parent_*.json and thingtype_frame_consumer_parent_callers_*.json. Workflow fix commit f2f1043e1291a227561695da0d367aca2dcfc748. A replacement workflow run/artifact is still required before analyzing those reports. No Item 383 mapping or production DAT/SPR change resulted.


### 2026-12-25 — parent callers of native Item frame consumer chain recovered

- Corrected PE64 workflow [51735697934](https://github.com/SmiteBoost/pokesprdat/actions/runs/51735697934) completed successfully; artifact `17829009200` contains the newly generated parent disassemblies and caller lists (the explicit upload allowlist fix worked).
- Direct callers above `0x0CBCE0`: none found by the PE64 direct-call scan.
- `0x25C9A0`: three call sites, all inside `0x25E900` (`0x25ED3F`, `0x25EE9C`, `0x25EF9F`).
- `0x25E900`: four call sites from two unique callers: `0x25FB50–0x25FD74` at `0x25FC8D` / `0x25FCF3`, and `0x25FD80–0x261065` at `0x26082E` / `0x260FAF`. The larger `0x25FD80` also calls `0x25FB50` at `0x2601CE`.
- This narrows the static path to `0x25FD80 -> 0x25FB50 / 0x25E900 -> 0x25C9A0 -> 0x28DC40 -> 0x29D2F0`. It does not yet identify the C++ class, UI action, or runtime Item 383 use.
- PE32 caller reports remain empty because the current direct-caller scanner does not cover 32-bit images; do not infer absence of PE32 callers.
- Detailed evidence: `Saidas/pxg_item383_frame_consumer_cache_path_20261225.md`, updated in commit `84bba8f492b9280242c73c58ff6f149a8d8a6ac3`.
- Next: inspect argument/object flow in `0x25FD80` and `0x25FB50`, enumerate their callers, and identify category/type selectors or item/container/equipment data structures. Treat field semantics as hypotheses until confirmed. No Item 383 resolver event and no production DAT/SPR change.


- Follow-up scanner expansion: commit `65cb3182626a5071dbfc0933b2db1d9baa47cd22` adds `0x25FB50` and `0x25FD80` to the explicit parent-function/caller report list. CI runs [51737049486](https://github.com/SmiteBoost/pokesprdat/actions/runs/51737049486) and [51737049428](https://github.com/SmiteBoost/pokesprdat/actions/runs/51737049428) were queued. This follows the static chain from `0x25FD80` through `0x25FB50` / `0x25E900` to the frame consumer; direct callers above those two functions are still unknown. Detailed report updated in commit `a97db1966d532e9551ccfa62d8e6e9ead9046b2e`. No Item 383 resolver observation or production DAT/SPR change.


- Follow-up result: expanded PE64 caller scan run `51737049486` succeeded (artifact `17829921249`). `0x25FB50` has one direct caller (`0x25FD80`, callsite `0x2601CE`); `0x25FD80` has zero direct callers. Its caller chain still enters the frame composition path, so indirect dispatch/callback registration is a plausible next hypothesis only. The 548-byte `0x25FB50` calls `0x25E900` twice; its observed object offsets include `+0xA58`, `+0x870/+0x878`, `+0x858`, `+0x888/+0x890`, without assigning semantics.
- Added exact static absolute-function-pointer scan for the five frame-chain routines in commit `8e0d56740e5cbd955dec891a4f444c39354ade84`; artifact allowlist fix commit `8db3aabef43dc93c7e44390fb6b0fa4c81b570eb`. Detailed report: `Saidas/pxg_item383_frame_consumer_cache_path_20261225.md`, commit `e3066e73974a2c75be49987b06d46d38f91451ac`.
- Next: inspect static function-pointer slots/vtable candidates and then trace registration or indirect-call sites. No runtime Item 383 resolver observation; no production DAT/SPR change.


- New cross-audit lead: PE64 candidate function-pointer run in .rdata spans RVA 0x1219A20..0x1219BE8 with 57 entries; slot 0x1219A40 points to 0x25FD80, and function 0x261080 references the table start. This is only a heuristic startup/global-initialization table candidate, not proven CRT or vtable dispatch. Detailed report commit a1a0be4ea69bafa26141dac69d17d753e15fd7e8.
- Scanner now explicitly exports 0x261080 for inspection in commit 4760b3f49ffe49d07502b5193fc269dc871bde96. Pending workflow runs 51738393036 and 51738392906 include the function-pointer-slot scan; do not infer the table's semantics until the dispatcher is disassembled. No runtime Item 383 observation or production DAT/SPR changes.


### 2026-12-25 — corrigida a hipótese da tabela ligada a 0x25FD80

- O PE64 workflow [51738559860](https://github.com/SmiteBoost/pokesprdat/actions/runs/51738559860) passou; artifact `17830552467` contém a disassembly de `0x261080` e a varredura de ponteiros.
- A sequência `.rdata` em `0x1219A20` é fortemente identificada como **vtable**, não como dispatcher de inicializadores: `0x261080` calcula esse endereço e grava em `[RBX]`, após preservar o objeto recebido em `RCX`.
- O slot `0x1219A40` (offset `+0x20`) aponta para `0x25FD80`. Um caminho de limpeza em `0x261080` também faz chamada virtual por `[vptr + 8]`, reforçando a interpretação de objeto C++.
- Portanto, `0x25FD80` é provavelmente método virtual dessa classe. A hipótese anterior de que um walker percorre 57 inicializadores foi corrigida e não deve ser repetida.
- O slot `0x12182F0` aponta para `0x0CBCE0`, mas não foi demonstrado que pertence à mesma vtable.
- Nova pergunta: localizar dispatch virtual pelo slot `+0x20), referências à vtable `0x1219A20` e o caminho de criação/posse do objeto. Ainda não sabemos se a classe representa inventário, equipamento, renderização ou UI.
- Relatório detalhado atualizado em `Saidas/pxg_item383_frame_consumer_cache_path_20261225.md`, commit `590e3e0d44f33f0767f284197e859e0c233114c9`.
- Nenhum mapeamento runtime de Item 383 foi observado; nenhum DAT/SPR/crosswalk de produção foi alterado.


### 2026-12-25 — scanner de dispatch virtual da vtable

- Implementado scanner para referências de código à vtable `0x1219A20` e chamadas indiretas `call [reg + 0x20]`, slot que contém `0x25FD80`.
- Commit do scanner: `0445046cd5f75b85fa3c81ffbaff43ce839aece2`.
- Commit do allowlist de artefatos: `fab84fba0427bf1de2bbe0d34455eaa2d0d7ad6e`.
- Workflows `51739751212`, `51739751222` e `51739759735` estavam em execução/checkout e ainda sem artefato no momento do registro. Inspecionar conclusão e os dois novos JSONs antes de interpretar os candidatos.
- Cuidado: `call [reg + 0x20]` isolado não prova que o registrador aponta para instância dessa classe. Nenhuma associação a Item 383, inventário ou UI foi demonstrada. Nenhum DAT/SPR de produção foi alterado.
- Relatório detalhado: `Saidas/pxg_item383_frame_consumer_cache_path_20261225.md`, commit `4c72bebc8ba37dedfabcea237a731869174b627a`.


### 2026-12-25 — relação do construtor com o método virtual de Item frame

- PE64 workflow `51739759735` passou; artifact `17830669842` contém a varredura. Referência única à vtable `0x1219A20` está em `0x261080`; a função começa em `0x261070), e grava o endereço da vtable no primeiro campo do objeto.
- O método `0x25FD80` chama `0x25FB50` em `0x2601CE`, passando `RDX=RBX). O helper lê `+0xA58), `+0x858), `+0x870/+0x878), `+0x888/+0x890).
- O construtor `0x261070` inicializa esses mesmos offsets. Isso liga o construtor, o método virtual e o helper ao mesmo layout de objeto, sem ainda dar nome semântico à classe.
- A varredura sintática encontrou 300 chamadas `call [reg+0x20]`; são candidatos genéricos, não chamadas provadas para o slot desta vtable. A chamada em `0x260987` dentro de `0x25FD80` usa um objeto referenciado pelo método, não deve ser tratada como dispatch da própria classe.
- Corrigido o scan de chamadores: o alvo anterior `0x261080` ficava dentro da função; a entrada correta do construtor é `0x261070`. O relatório de chamadores anterior vazio não era evidência válida.
- Scanner commit `2de79be3ca9bf2a3038dbd92d63adcd1d51bc995`: recupera RTTI Itanium em `vtable[-1]`, enumera 57 slots, inclui contexto para candidatos de slot `+0x20` e procura chamadores do construtor no início correto.
- Workflows disparados por esse commit ainda precisam ser verificados antes de usar o novo artifact. Relatório detalhado atualizado em `Saidas/pxg_item383_frame_consumer_cache_path_20261225.md`, commit `2ab6bccbd91cfd829d202ce894103e8a3113799e`.
- Não há resolução runtime de Item 383 nem mudança em DAT/SPR/crosswalk de produção.


- Confirmação adicional: em `0x25FD80`, `mov rbx, rcx` preserva o ponteiro `this); no callsite `0x2601CE), `mov rdx, rbx` passa exatamente esse mesmo ponteiro ao helper `0x25FB50`. O helper lê os membros que o construtor `0x261070` inicializa. Relatório atualizado: commit `23d7787b3d7730f31be982fa4440b66299656bef`. Isso fecha a cadeia de identidade do objeto, mas não o nome RTTI nem o papel funcional em tela.


- Scanner adicional para referências ao entrypoint do construtor `0x261070): procura CALL/JMP diretos, referências de endereço e operandos RIP-relative. Commit `50f839b51ff324e1bc74e97bebae79e7eea27c18`; allowlist do artifact `b6405f533e2773e403f9d31155b081daa0a9d28a`. A saída será `thingtype_frame_consumer_constructor_code_refs.json`; workflows ainda pendentes. Relatório detalhado atualizado no commit `1d6051d04c1930910f6a489fb0a92dea98884f90`.


- Correção do teste sintético Itanium RTTI: as execuções nativas `51741488915`, `51741552343` e `51741767316/51741776652` falharam no self-test porque a fixture continha os caracteres literais `\\0`, não byte NUL. Corrigido usando `bytes((0,))` no commit `9955b42b42cf147cae5c51a66d09784c9dc78f0d`. Workflows `51741930533` (native PE) e `51741930453` (Python) ainda pendentes no momento da atualização. O nome RTTI da classe não está confirmado. Relatório detalhado: commit `ee0d7cd9875639b9cde349256a142528722b3927`.


- Expansão da análise do construtor `0x261070`: agora disassemble e enumera chamadores das funções `0x127E00), `0x2D22D0) e `0x450EE0), chamadas no início e na inicialização de membros. São apenas candidatos a construtores de base/membros. Scanner commit `5435280b6878658de993bf45d7d6e815ea6c9399`; allowlist `9205a14d3af08bacc6e3ee1d659e235dff5f8007`; relatório detalhado commit `2449b162977bf56aa249e7da1a5595a279eda8ca`. Aguardando artefato PE antes de atribuir semântica.


### 2026-12-25 — Item 383 ligado ao grupo KDAT parser e SPR parent nativo

- Nova auditoria independente: Saidas/pxg_item383_parser_kdat_group_match_20261225.md.
- Ferramenta pxg_audit_item383_parser_group_exact_match.py: commit 54303453a8686624af51f7c607fe217f500f4db2; self-test reforçado em a3159a61c1b0dfb184a0af9138b359b837d74aa9.
- Os 18 KIDX/A/B de Item 383 correspondem exatamente, na mesma ordem, ao grupo parser sequence 284 / group 0.
- Intervalo parser [11199,11370); grupo [11217,11370), 153 bytes. Objeto físico 18 cobre somente [11267,11287), 20 bytes; logo o NO_EXACT_MATCH / partial_overlap do crosswalk estrito continua correto e não contradiz a correspondência no intervalo parser.
- Dimensões após a permutação nativa->DAT validada: canvas 1x1, layers 2, pattern 3x3x1, phases 1.
- Low KIDX 171..179 resolvem para segmentos KDAT. High KIDX 200950 resolve para native outer SPR parent 200921 (shard 27, ordinal 5100, 7x32, compressed size 516, delta 287; 10 ocorrências na exportação física concordam). 200921 não é um final Redemption SPR ID.
- Workflow de audit foi integrado; primeiro run 51743558452 falhou por falta de barra de continuação no comando py_compile. Corrigido em c78f302a37bf3692b5747caeefc7ee75447a5aab. O follow-up deve ser validado na execução mais nova; ainda não marcar artefato como PASS.
- Nenhum DAT/SPR de produção ou crosswalk de produção mudou.

### 2026-12-25 — RTTI identifica a classe de renderização como UIOutfit

- Native PE run 51742372830, artifact 17831288955: Itanium RTTI aponta nome 8UIOutfit, demangled UIOutfit; type_info RVA 0x117C9F0, vtable RVA 0x1219A20.
- A vtable possui 57 entradas de código; slot índice 4 / deslocamento +0x20 aponta para 0x25FD80.
- Construtor 0x261070 instala essa vtable no objeto. O método preserva this em RBX e passa o mesmo ponteiro a 0x25FB50, cujos offsets são inicializados pelo construtor.
- 0x261070 chama helpers 0x127E00, 0x2D22D0 e 0x450EE0. 0x127E00 instala outro vptr e possui 15 chamadores diretos incluindo UIOutfit; classe base exata ainda não identificada.
- 300 chamadas sintáticas call [reg+0x20], com 174 marcadas pela heurística vptr/RCX, não equivalem a 174 chamadas UIOutfit. Não usar essa contagem como atribuição de classe.
- O frame-consumer chain investigado é UIOutfit, coerente com os contextos Creature anteriores. Não presumir que seja o caminho normal para Item 383; buscar consumidor separado da categoria Item e exigir contexto runtime Item/383.
- Relatório: Saidas/pxg_uioutfit_frame_consumer_rtti_20261225.md, commit d100f73a7967824432c01ca4d3ac8b154a7e308e.
- Relatório de cadeia atualizado: commit 2ab1873ef3a65564e3bee2b5c2bf438ee22ace2f.

- Scanner ampliado para desassemblar o decoder nativo chamado no cache-miss KIDX: 0x809240 e wrapper 0x8093B0, incluindo chamadores diretos. Scanner commit 317a75a49216f4fc1ca039931b7849fbd7757b66; artifact allowlist commit 485ec449f468b8f40af4821246ec55d5f87c1c4c; relatório detalhado commit a9f5c6abfab7e446ad5038c31a62d12c4975164d. Aguardar o novo PE artifact; codec ainda desconhecido.

- RTTI adicional para a vtable-base instalada por 0x127E00: destino RIP-relative calculado em RVA 0x1219C30; scanner commit 7f8d4e94a5b0978bf208e2bf0215bbefe07b1c6c, allowlist 8d1a6f28f99432e45ec8123444dc48252660fb1f, relatório detalhado 84de32f2929b63a4a9f8f57e148db9a21c65455e. Aguardando artifact; tipo base não nomeado ainda.

- Auditoria Item 383 executada com PASS em workflow Python 51744351941; artifact 17832980330 (pxg-item383-parser-kdat-group-audit). Resumo confirma 18/18 tuples, dimensões idênticas, parser sequence284/group0, low KIDX171..179 resolvidos e KIDX200950 -> parent200921 (10 ocorrências físicas). SHA-256 de todas as fontes no summary.json. Report commit ae1fdb8918e2259907f1b27de1998af1112fac91. Nenhum DAT/SPR de produção alterado.


### 2026-12-25 — objetos low-KIDX e candidatos sprite de Item 383

- Ferramenta `pxg_audit_item383_low_object_sprite_candidates.py` e workflow passaram nos passos próprios: workflow `51745215926`, artifact `17832692267` (`pxg-item383-low-object-sprite-candidates`). Self-test, build e upload concluídos com sucesso; o job ainda executava etapas posteriores não relacionadas quando inspecionado.
- A partir dos nove objetos diretos 171..179, fechamento estrutural tem 17 objetos (9 raízes + 8 filhos), 178 grupos `FF FF` aceitos, 25 referências low e 343 candidatas high no total. Grafo acíclico, profundidade máxima 1 para este conjunto, todos os 17 segmentos resolvidos.
- Nas nove raízes: 154 grupos aceitos, 228 referências high, 176 KIDX únicos. Todas as 228 ocorrências resolvem no mapa all-shard para 140 native outer SPR parent IDs.
- Exportação física filtrada aos segmentos 171..179 tem 211 linhas, 173 KIDX únicos e 139 parent IDs. Três KIDX não aparecem nesse export, em 17 ocorrências, mas todos resolvem no mapa all-shard: 7734 (1x, objeto172/grupo15, parent7732); 7916 (8x, objeto177/grupos53–60, parent7915); 7917 (8x, objeto177/grupos53–60, parent7916). Todos são entradas `COMPRESSED_PAYLOAD`, 32x32, shard0. Dados completos no relatório abaixo.
- Os mesmos objetos low 171..179 aparecem nos cinco Items nativos 354, 355, 383, 385 e 392, sempre A/B=0/0; offsets parser: 9928, 10021, 11217, 11419 e 11766, respectivamente. Pode ser família visual compartilhada, mas não atribuímos semântica/nome sem prova.
- Relatório: `Saidas/pxg_item383_low_kidx_object_sprite_candidates_20261225.md`; criação `b5ff8a3`, detalhamento/correção e CI `f851579`, `ebd7d73`, `e301a7f`.
- Limite: esta é análise estrutural de grupos aceitos, não prova de expansão recursiva pelo renderer; native outer parent IDs não são final Redemption SPR IDs. Nenhum DAT/SPR de produção foi modificado.


### 2026-12-25 — família Item 354/355/383/385/392 validada automaticamente

- Ferramenta `pxg_audit_item383_parser_group_exact_match.py` ampliada para validar também Items 354, 355, 385 e 392 junto com Item 383; commit `eafcc0831b973347c8043dacb41e29255c525920` e self-test reforçado `25be7898146e6abcc92779d8bbc2eec4a9c9ccd2`.
- CI workflow `51745900354` passou, artifact `17833087627` (`pxg-item383-parser-kdat-group-audit`). Os cinco Items têm sequência nativa/parser exata, dimensões idênticas e compartilham low KIDX 171..179.
- Items 354 e 355 têm 9 referências: uma camada, 3x3; sem high KIDX. Items 383, 385 e 392 têm 18 referências: duas layers, 3x3, alternando cada low KIDX com high KIDX 200950 (A/B=0/1). Parser seq/offset: 354→255/9928; 355→256/10021; 383→284/11217; 385→286/11419; 392→293/11766.
- Isso demonstra uma família estrutural de cinco ThingTypes nativos, mas não lhes atribui nome semântico nem `NewServerId`. Nenhum DAT/SPR de produção foi alterado.
- Relatório gerado no artifact e registro detalhado em `Saidas/pxg_item383_frame_consumer_cache_path_20261225.md`; validação CI foi concluída no run acima.

### 2026-12-25 — decoder de pixels identificado como zlib 1.3.1

- Native PE workflow `51745546840` passou; artifact `17833129622` contém os relatórios de decoder/zlib.
- `0x802830`: `inflateInit_`-compatível; verifica versão iniciada por `1` e tamanho `0x58` da stream.
- `0x8029F0`: núcleo `inflate` (9.516 bytes), invocado com `Z_NO_FLUSH` e tratando códigos compatíveis com `Z_OK`, `Z_STREAM_END`, `Z_NEED_DICT`, `Z_BUF_ERROR`.
- `0x804F20`: cleanup `inflateEnd`-compatível.
- RVA `0x10E4000` contém versão zlib `1.3.1`; strings vizinhas incluem `need dictionary` e `stream end`.
- `0x8093B0` envolve `0x809240` e converte o tamanho de entrada escalar em ponteiro local. O fallback KIDX `0x29C9F0` chama wrapper em `0x29CBF1`; `RCX=destination`, `RDX=&output_capacity`, `R8=compressed_input`, `R9D=input_length`. A capacidade é `width*height*4`, confirmando saída descomprimida de quatro bytes por pixel; canal e alpha ainda não identificados.
- Outros chamadores de `0x8093B0`: `0x2E3210`, `0x30C810`, `0x42A310`, `0x477040`. Contagem zlib PE64: 4 calls para init, 12 para inflate, 20 para end, incluindo usos não sprite.
- Scanner commit `c6b80a97aeec2a9ad96035fe06755e8a8c38dfbe`; allowlist commit `65e591f743a642e5db9f37ed7a2bcbadbe25f03d`; relatório dedicado `Saidas/pxg_native_sprite_inflate_zlib_20261225.md` commit `52637d9e9649f23245a42f59b4e053801230bd80`; relatório da cadeia atualizado em `d419ecd8c7a2b52af65f8ec5022cba05da9dca94`.
- Próximo passo: identificar ordem de canal/alpha e compositor A/B/blitter; native outer SPR parent IDs permanecem distintos de final Redemption SPR IDs.


### 2026-12-25 — scans seguintes: hierarquia UIWidget e blitter nativo

- O construtor-base `0x127E00` tem 15 callsites diretos PE64. O scanner agora percorre o prólogo após cada chamada, identifica stores de vptr para objetos e recupera RTTI Itanium das vtables derivadas. `UIOutfit` em `0x261070` é um exemplo confirmado; os demais nomes aguardam artifact. Scanner commit `8d5075b3c89f560358d6e9fb5ab0fbdb2a7465c3`; allowlist `b5f1690a1d57c7a59befcf05fc0aa4241afbc211`; relatório `Saidas/pxg_uiwidget_derived_vtable_inventory_20261225.md` commit `936eae29c0778e5549064f55f313a6db94a860e1`.
- Os seis handlers da jump table de blit mode em `0x23E870` foram adicionados ao scanner: mode0 `0x23F2C9`, mode1 `0x23EAA0`, mode2 `0x23F110`, mode3 `0x23ED70`, mode4 `0x23EF00`, mode5 `0x23EB40`. A meta é descobrir ordem dos canais/alpha e regras de composição após zlib. Scanner commit `1090a8b6260432ac9cd7ec345eba4a7e32cf8b7e`; allowlist `781d459c36ef86e8aabd75fc507bd5a0bf452378`.
- Workflows dos scanners: `51803956617`, `51803956717`, `51803968416`, `51804063690`, `51804063654`, `51804076453`; pendentes/in progress na última consulta. Relatório principal atualizado no commit `9a7826ca0387abcab972483b76f35c0e7da67c09`.
- Esta é uma etapa de análise; ainda não rotular channel order, A/B ou os outros tipos de UI sem inspecionar os relatórios. Nenhum DAT/SPR de produção foi modificado.


### 2026-12-25 — RTTI do consumidor alternativo 0x0CBCE0

- O slot de ponteiro estático para `0x0CBCE0` é `.rdata` RVA `0x12182F0`, presente no artifact PE antigo `17833015789`. A função chama o consumidor `0x28DC40` no callsite `0x0CC3EC`, mas prepara argumentos a partir de outro objeto e cria o literal `emit`; a evidência aponta para método de UI/evento, ainda sem nome RTTI ou semântica de renderer confirmada.
- Scanner agora procura o início da vtable Itanium a partir do slot de função e valida `vtable[-1] -> type_info -> mangled name`, enumerando os métodos adjacentes: commit `164da3d41414dd330f64a5a69bf7be488654ba57`; allowlist `202c972b75af0f503c064f5d479659d67fc0574f`. Saída prevista `alternate_item_frame_consumer_vtables.json`.
- Relatório principal documenta o caminho sem classificá-lo como renderer de Item: commit `359a83fa668c188c61c8a9bf60f81d9b1a007b10`.

### 2026-12-25 — novos scans de classes derivadas de UIWidget e handlers de blit

- UIWidget RTTI inventory scanner: commit `8d5075b3c89f560358d6e9fb5ab0fbdb2a7465c3`; allowlist `b5f1690a1d57c7a59befcf05fc0aa4241afbc211`; saída `uiwidget_derived_class_vtables.json`.
- Os 6 handlers do jump table do blitter `0x23E870` agora são exportados como disassemblies, callsites e summary: commit `1090a8b6260432ac9cd7ec345eba4a7e32cf8b7e`; allowlist `781d459c36ef86e8aabd75fc507bd5a0bf452378`. Alvos: mode0 `0x23F2C9`, mode1 `0x23EAA0`, mode2 `0x23F110`, mode3 `0x23ED70`, mode4 `0x23EF00`, mode5 `0x23EB40`.
- Workflows desses scans `51803956717`, `51803968416`, `51804063654`, `51804076453` ainda estavam em execução na última checagem. O mais completo `51804076453` usa o allowlist novo e deve publicar os seis relatórios se concluir.

- Análise do callsite alternativo `0x0CC3EC -> 0x28DC40`: `R8D=[object+0x2C]`, `[rsp+0x20]=byte[object+0x66]`, `[rsp+0x28]=byte[object+0x67]`, `R9D=byte[object+0x65]`, enquanto `RDX` vem do retorno de `call [rax+0xC0]` em `0x0CC3A7`. Campos/argumentos ainda sem semântica; isso pode ser outro caminho de render/UI, mas não comprova Item 383.
- Para identificar a classe, o scanner procura a vtable a partir do slot estático `.rdata` `0x12182F0` -> `0x0CBCE0`, com busca ampliada a 96 slots para trás e até 128 métodos à frente. Correções scanner commits `67a655d208e1ca88618835dfcad00d8e8f26e929`, `07dd9c4339b2da84d61bb5c597534382279b3c14`; relatórios detalhados commits `141373d83eaffddd830143aaa7a6ebd22a309b93` e `9c7dccd11ebeaf9ebde9ad12a03a43540dddbb6e`.
- Workflows recentes para confirmar RTTI/blitter: `51804709909` (PE, filtro RTTI corrigido) e `51804709829` (Python), com nova execução após ampliar busca ainda aguardando.

- Runs `51804589712` e `51804601883` falharam no self-test sintético da nova busca RTTI porque `FixtureImage` não definia `is_64`; não chegaram a gerar resultado para o executável. Corrigido no commit `cfc8a9cfc4ee3e69d9ebe9eb1300dd5fda9968b5`. Nova validação deverá concluir antes de aceitar `alternate_item_frame_consumer_vtables.json`. Detalhe no relatório principal commit `e73f3dfcaed56514da6532a78f5e4bd1618f22f6`.

- Contrato do cache-miss KIDX documentado: no callsite `0x29D676`, o valor comparado em `0x29CB79` (`r14w==4`) vem do U16 em `[node+8]`, colocado no oitavo argumento `[rsp+0x38]`. O valor relacionado à category é passado separadamente por `r11d` em `[rsp+0x28]`. Logo, o literal 4 não deve ser interpretado como `ThingCategory::Invalid`. Relatório `Saidas/pxg_kidx_cache_miss_argument_contract_20261225.md`, commit `ee519d0fbe28c696629446d75494aa38e7ba1004`; relatório principal commit `cfcd73efbdf18ded0dc194d9629308272325bb69`. Descriptor `[node+8]` segue sem nome semântico.


### 2026-12-25 — seis modos do blitter nativo identificados

- O blitter `0x23E870..0x23F33E` é uma única função de 2.766 bytes. O quarto argumento `R9D` é salvo em `R15D` e seleciona seis basic blocks pela jump table relativa em `0xFDAAA0`; não são seis funções separadas.
- Mode 0 `0x23F2C9`: substituição direta do pixel 32-bit, sem filtrar a escrita por alpha.
- Mode 1 `0x23EAA0`: substitui apenas quando o byte `+3` do pixel fonte é exatamente `0xFF`.
- Modes 2 `0x23F110` e 3 `0x23ED70`: mistura os três canais inferiores por `Csrc*Asrc + Cdst*(1-Asrc)`; mode2 usa `Asrc² + Adst*(1-Asrc)` para alpha de saída, mode3 usa `Asrc + Adst*(1-Asrc)`.
- Mode 4 `0x23EF00`: alpha combinado `Adst + Asrc - Adst*Asrc` e normalização do resultado de cor pelo alpha combinado.
- Mode 5 `0x23EB40`: transformação de quatro canais com quatro escalares de modulação e operações float `min/max` antes do pack; sem nome semântico confirmado.
- Byte alto do pixel 32-bit é alpha-like; ordem dos três canais inferiores ainda não atribuída. Referências escalares compartilhadas: `0xFDB260`, `0xFDB270`, `0xFDB19C`, `0xFDB264`; literais numéricos pendem leitura do PE bruto.
- Report `Saidas/pxg_native_blitter_modes_20261225.md`, commit `92fbadeda39250af1571ad9a339aed5d74b8e7c6`; relatório principal commit `ad01a07c449fbb26f8bcde9534ce234bdec98d86`. Artifact de suporte `17855558861`, workflow `51804076453`.
- Implicação: o builder diagnóstico `pxg_build_native_kdat_frame_sprites.py` copia pixels com alpha diferente de zero, mas isso não é regra universal do renderer. Capturar o modo real do blitter antes de reconstruir os frames finais. Item 383 ainda sem modo runtime correlacionado; nada de DAT/SPR de produção foi alterado.

### 2026-12-25 — investigação adicional de UIItem

- RTTI da hierarquia UIWidget mostrou uma classe derivada `UIItem`: vtable `0x1218420`, primeiro método virtual `0xBA5280`, constructor caller `0x26F7C0`. Isso é apenas evidência de uma classe UI chamada UIItem; não prova que ela consome native ThingType Item.
- Scanner atualizado para listar até 96 slots por cada uma das 14 vtables derivadas de UIWidget e cruzar métodos com chamadores diretos de `0x28DC40`, `0x29D2F0`, `0x29C9F0`, `0x0CBCE0`, `0x8093B0`. Scanner commit `8aeac5ee6ba3f342930b63a9b81c330e3d151a9c`; allowlist commit `31a3917409408bb4ce62519e955d40a4622d1736`.
- Artifacts/validação da enumeração expandida ainda pendentes nos runs `51805755976`, `51805755937` e `51805766999`. Arquivo esperado `uiwidget_derived_method_resolver_calls.json` e vtables ampliadas em `uiwidget_derived_class_vtables.json`.
- Próximo passo: ler todos os métodos de UIItem, verificar referências/callsites a `0x28DC40` e `0x29D2F0`, e comparar com os argumentos Category/ThingType ID. Só então atribuir a trilha como renderer de Item.

- UIItem é uma classe derivada RTTI de UIWidget: vtable `0x1218420`, primeiro método `0xBA5280`, constructor caller `0x26F7C0`. É só uma pista de UI; não assumir que seja o renderer de ThingType Item. Scanner expandido para 96 métodos/vtable e correlacionar métodos com chamadores de `0x28DC40`, `0x29D2F0`, `0x29C9F0`, `0x0CBCE0`, `0x8093B0`: commit `8aeac5ee6ba3f342930b63a9b81c330e3d151a9c`, allowlist `31a3917409408bb4ce62519e955d40a4622d1736`.
- Scanner adicional grava disassemblies e caller lists dos 14 construtores derivados UIWidget, incluindo `UIItem`/`0x26F7C0`: commit `0e37a8f51fd1242f8eca7e70c3729174c9baca26`; allowlist `7715ef662e5c07265158fb3c2332f881cfb9602b`. Runs `51805755937`, `51805766999`, `51806143844`, `51806160113` ainda pendentes/queued na última consulta. Relatório principal atualizado no commit `6e67a13344ee068414d6e6755c4165ec803dedd5`.

- Probe estático adicional para os valores float e bloco de modulação do blitter: leitor de `0xFDB260`, `0xFDB270`, `0xFDB19C`, `0xFDB264` e slot global `0x1176700`. Scanner commit `ca81436e6d2bdaac74554e30a237d9934afd4141`; allowlist `b80580aea1d6f6acbdeb50b82d49ac16661d5c9f`; saída esperada `native_frame_blitter_constants.json`. Report de modos atualizado em `2beb75deb0fcaa82fa6537130ffacf3ae7c98354`. Valores não devem ser alegados até inspecionar o artifact; ponteiro para `.bss` exige capture runtime.

- Primeiro workflow com matcher de métodos UIWidget `51805755937` falhou ao converter endereço hex textual `0xBA4CC0` com base decimal. Não indica falha de leitura do PE. Corrigido com `int(value,0)` para strings hex e tratamento de inteiros no commit `c1c7cdbdcd80c3daa8f2a015e180b22e1ca15595`; relatório principal commit `d3e407add9a793d62c14353bfc37f8a8af742e7b`. Repetir scanner antes de usar cruzamentos UIItem.

- Crosswalk dos métodos UIWidget ampliado para incluir chamadores do ThingType parser `0x28ECD0`, KIDX frame consumer `0x28DC40`, cache resolver `0x29D2F0`, fallback `0x29C9F0`, pixel blitter `0x23E870`, consumidor alternativo `0x0CBCE0`, decoder `0x809240` e wrapper `0x8093B0`. Scanner commit `26f8a1482819c39375c3208724d03b716af1ac07`; relatório principal `a1d10d9b3793fb39bba1fcf33f47df6aa22d8714`. Validar artifact nativo antes de usar os matches.

- UIItem call graph ampliado por uma camada: para cada slot virtual, o scanner exporta `direct_callees`, chamadas diretas aos endpoints e caminhos de um helper até parser/frame/KIDX/blitter/zlib. Scanner commit `92eec3b94912abb12b36a6e8e2c582c7aaf068c1`; artifact allowlist `3978cdafdd182c73a6f219ad3f349ce9f8d59598`; saída `uiitem_method_call_graph.json`. Relatório principal commit `7cccda7b69b02bf62ff98b633706a9eaf9048f07`. Aguardar o scan nativo para identificar se algum método UIItem entra no pipeline ThingType.


### 2026-12-25 — padrão interno de composição em KDAT object177

- Analisando os artefatos pxg-low-kidx-recursive-object-closure e pxg-item383-low-object-sprite-candidates, isolamos os low-reference occurrences do closure de Item383 por grupo/offset.
- Oito grupos consecutivos de object177 (53–60, offsets 310136–310479) têm layout 1x1, 2 layers, pattern1x1x1, 2 phases e 4 refs por grupo. Cada grupo contém 2 low refs para object1217 (A/B=4/4) e 2 high KIDX candidates (7916 e 7917, ambos A/B=0/0).
- No conjunto dos oito grupos: 16 low refs para object1217; 8 KIDX7916→native parent7915; 8 KIDX7917→native parent7916. Object1217 possui 7 grupos e 98 high candidates no audit estrutural.
- Outros low edges diretos: object171/group11→1690 (A/B4/6); object172/group15→404 (0/0, grupo 2 refs com high KIDX7734→parent7732 A/B9/6); object177/groups47,50,51→1878 (8/9), group52→object0 (0/0); object178/group2→1480 (15/18), group3→1182 (0/0), group4→1695 (9/9).
- A auditoria estrutural não prova que o renderer recursa nos low objects, nem a ordem das quatro refs no fluxo completo. Não usar esses dados para compor pixels sem runtime trace.
- Script ampliado com export low_object_reference_edges.csv, distribuição de shapes e validação do padrão object177. Commit 07694b4cacb684362aa2388b3d7fb086a377770d; report commit 7718aad6d791ce275011ef203966f2797c9ed23c; CI 51807558454 pendente.


### 2026-12-25 — distribuição de formas dos 154 grupos nos objetos KDAT 171..179

- Audit estrutural ampliado passou no CI Python `51807558454`, artifact `17857006791`. O audit conta 154 grupos `FF FF` aceitos nos nove objetos diretos, em 12 assinaturas estruturais.
- 121 grupos têm uma única referência (113 high-only e 8 low-only). Os demais cobrem patterns X/Y 2×1, 1×2, 2×2, 4×2; animações de 2/4 phases; e grupos multi-layer.
- Oito grupos de object177 (53–60) têm 2 layers × 2 phases, 4 refs, 2 low refs para object1217 e 2 high candidates KIDX7916/7917. O scanner valida este padrão como condição PASS.
- Relatório detalhado atualizado em `Saidas/pxg_item383_low_kidx_object_sprite_candidates_20261225.md`, commit `b96f13d0e02660de0429abf9ff02fa73e6e246b1`.
- A ordem original das refs low/high dentro do grupo ainda estava sendo adicionada: parser agora preserva `reference_index`/`all_refs` em commit `c31ace42eeaa66044979810e9d54c36f218c09f2`; novo audit usa essa ordem em commit `3877fab173a99698a27715a86e480101e3ade939`. Workflows `51807828870` e `51807890893` pendentes na última consulta.


### 2026-12-25 — ordem original low/high recuperada em object177 grupos53–60

- O scanner parser agora conserva `reference_index` em cada tuple e uma lista `all_refs`, mantendo a ordem misturada low/high. Commit `c31ace42eeaa66044979810e9d54c36f218c09f2`.
- Auditoria Item383 passou com nova saída `group_reference_order.csv`: workflow `51807890893`, artifact `17857596564`, 368 referências ordenadas no closure de 17 objetos. Script/audit commit `3877fab173a99698a27715a86e480101e3ade939`.
- Nos oito grupos object177 53–60, a sequência idêntica em índices 0..3 é: (low KDAT object1217, A/B4/4), (high KIDX7916→native parent7915, A/B0/0), (low KDAT object1217, A/B4/4), (high KIDX7917→native parent7916, A/B0/0).
- Aplicando o índice phase-fastest já validado, as posições 0/1 formam layer0 com phase0/phase1; posições2/3 formam layer1 com phase0/phase1. Isso descreve a organização no formato KDAT, não comprova que o native renderer recursa nos objetos low ou que a phase represente animação temporal convencional.
- Relatório detalhado atualizado em `Saidas/pxg_item383_low_kidx_object_sprite_candidates_20261225.md`, commit `c5836253f55dbddaceac862c1ae9b853474514a5`.


### 2026-12-25 — causa da omissão de KIDX high em grupos mistos no export físico

- Auditoria estática de `pxg_export_corrected_kdat_sprite_refs.py` explicou a divergência de KIDX 7734, 7916 e 7917 entre o scan estrutural/all-shard map e `pxg_kdat_physical_refs_20261223.csv`.
- Em `main()`, o exportador resolve cada tuple com `parents.get(kidx)`; se qualquer tuple do grupo não tiver parent no mapa SPR, define `valid = False` e rejeita o grupo inteiro antes de emitir qualquer linha física.
- Como o mapa de parents representa KIDX high de SPR e não os low KDAT object IDs, grupos mistos low/high são descartados por inteiro. Isso elimina também os high refs válidos do mesmo grupo.
- Casos reconciliados: object172/group15 contém low object404 + high KIDX7734; object177/groups53–60 contêm low object1217 nos índices originais 0 e 2 e high KIDX7916/7917 nos índices 1 e 3.
- Portanto, esses três KIDX não devem ser classificados como assets ausentes. O all-shard map resolve todos; a ausência física é consequência da rejeição do grupo misto no exportador.
- Não alteramos os totais nem a semântica do export físico nesta etapa. Correção segura futura: validar o grupo estruturalmente, preservar a ordem de todos os tuples e separar low refs para o grafo KDAT e high refs para o CSV SPR físico. Adicionar fixtures de regressão para os padrões mistos antes de mudar o exportador.
- Evidência detalhada e limites: `Saidas/pxg_item383_low_kidx_object_sprite_candidates_20261225.md`, seção “Physical-reference export omission explained by mixed low/high groups”. Commit desta descoberta: `511fc437c96eb6205deb3f082bdcc5be4b278094`.


### 2026-12-25 — UIItem sem chamadas diretas ao pipeline ThingType nos 57 métodos RTTI

- Artifact PE64 run `51806528068`, artifact `17857092273`, enumerou 57 métodos executáveis na vtable UIItem `0x1218420` (96 slots foram solicitados; 57 pointers contíguos e válidos).
- Nenhum dos 57 métodos é caller direto dos endpoints `0x28ECD0`, `0x28DC40`, `0x29D2F0`, `0x29C9F0`, `0x23E870`, `0x809240` ou `0x8093B0`.
- O único método de classe derivada UIWidget com match direto a um desses endpoints continua sendo UIHtml slot78 / `0x0CBCE0` → `0x28DC40`.
- Construtor UIItem `0x26F7C0` não tem CALL direto enumerado no PE64; factory/dispatch indireto ainda possível.
- Isso descarta apenas chamadas diretas a endpoints conhecidos. One-hop call graph `uiitem_method_call_graph.json` ainda está pendente para procurar helpers intermediários.
- Artifact/relatório principal atualizado em commit `e272ef18f746e009ef77e3af1dc15e07c4cdd3d0`; workflow one-hop com allowlist `51806699723` ainda em andamento.


### 2026-12-25 — roteador testável para grupos KDAT mistos low/high

- Adicionado `pxg_route_mixed_kdat_group_refs.py`, helper isolado que classifica cada tuple na ordem original: low KIDX (0..2966) vira aresta para objeto KDAT; high KIDX exige parent SPR validado e recebe native sprite ID/shard/ordinal.
- O helper não descarta o grupo quando encontra uma referência low. Também falha fechado se um high KIDX não tiver parent, se A/B sair de 0..31 ou se os índices originais não forem contíguos.
- Self-tests cobrem o padrão object172 `[(404,0,0),(7734,9,6)]` e object177 `[(1217,4,4),(7916,0,0),(1217,4,4),(7917,0,0)]`, verificando namespace, alvos e preservação de ordem.
- Workflow `.github/workflows/pxg-python-syntax.yml` agora compila o helper e executa seu self-test.
- Importante: nesta etapa o helper ainda não substitui nem altera `pxg_export_corrected_kdat_sprite_refs.py`; não foram regenerados CSVs físicos nem alterados os totais históricos. A integração de produção requer primeiro comparar os outputs separados low-object/high-sprite com o parser de grupos completos e reconciliar os invariantes 21.194 grupos / 55.258 tuples sem dupla contagem.
- Commit do helper: `4095d53e3811f370b4c9af9363307ce3b508440e`; CI integration: `949b54fbe71ae4d37f2c050fc232d3f473d9d812`; correção do argumento CLI do self-test: `cfa33036505bd8eb8a4f5c4599cf7801d045fdcf`.

- UIItem (`0x1218420`, 57 métodos) não chama diretamente nenhum dos endpoints parser/cache/blitter/zlib inspecionados; o único método derivado UIWidget com chamada direta a `0x28DC40` segue sendo UIHtml slot78. Artifact direto `17857092273`, workflow `51806528068`.
- Como o construtor UIItem `0x26F7C0` não tem callers CALL diretos enumerados, scanner ampliado para procurar slots estáticos de ponteiros de função para os 14 construtores derivados de UIWidget e xrefs de código a esses slots. Saída `uiwidget_derived_constructor_pointer_xrefs.json`; scanner commit `ad1d8f97d8646397162097d31782d95e8ceb3a8b`, allowlist `db615179eb2b5c107db7d7e00f4e8eda9953eef3`. Isso pode identificar registro/factory estático; ausência não elimina registro dinâmico/encoded.
- Relatório principal atualizado no commit `f0bc2a9bb52812d83c2d3d2c3758cb8ca14a994f`; one-hop graph `uiitem_method_call_graph.json` ainda aguardando o artifact de run `51806699723`.


### 2026-12-25 — RTTI completo da hierarquia UIWidget e auditoria UIItem

- PE64 RTTI identificou 14 classes derivadas de UIWidget, com 57–84 métodos executáveis por vtable: UIHtml, UIDebugBox, UITextEdit, UIPlot, UIPaintCanvas, UIGraph, UIJoystick, UIColor, UIBigImageView, UIProgressRect, UIOutfit, UIMinimap, UIMap e UIItem. Relatório `Saidas/pxg_uiwidget_derived_vtable_inventory_20261225.md`, commit `87fc5b9a5ecc5b9e3ec590fa48e70ec69cc138ff`.
- UIItem vtable `0x1218420` contém 57 métodos. Artifact PE64 run `51806699723`, artifact `17858050773`: zero métodos UIItem com chamadas diretas aos endpoints parser/cache/fallback/blitter/zlib e zero caminhos via um helper direto.
- Apenas UIHtml slot78 / `0x0CBCE0` tem match direto a `0x28DC40` no conjunto de classes derivadas; UIOutfit segue separado no caminho `0x25FD80`.
- Scanner ampliado para dois níveis de helpers: UIItem method -> direct callee -> second helper -> endpoint. Saídas `uiitem_method_call_graph.json` e `uiitem_method_call_graph_summary.json`, self-test sintético. Scanner commit `c024adb8b5251e1fcd4ea46ac32951cb5ee9cffd`; allowlist `4e4d11ae6fdfce529108eb62381a649f4ee6ecc5`; workflows `51809055799` (Python), `51809055752` e `51809066772` (PE) ainda precisam validar a nova versão.
- Um eventual caminho positivo ainda exige demonstrar argumentos/objeto de categoria Item e ID 383; resultado negativo de dois hops não exclui chamadas virtuais indiretas, factories/callbacks ou helpers mais profundos. Não houve modificação de DAT/SPR de produção.
- Relatório principal atualizado no commit `c3c62f3edb461e27966d0bcb066376ad85bd565d`.

- Extensão multi-hop de UIItem: segue CALLs diretos até 4 níveis, limitando 160 funções visitadas por método e cacheando disassembly; saída multi_hop_endpoint_paths dentro de uiitem_method_call_graph.json. Commits scanner a0fed32171f8db9fd579d91afad988940afbcf1b / 02c12254736221df33e6a2c4b5c96f82c577ddda.
- Scanner adicional de indireções: exporta CALL/JMP não-diretos em cada um dos 57 métodos UIItem, com 16 instruções anteriores, 6 seguintes e heurística conservadora de vptr/this. Saída uiitem_virtual_call_sites.json; scanner commit 037e8d267c4c2a56e7758d17bd0d548ec234ef37; allowlist 8e886f288d5b37d50fc9d9e27bc493d850f3f75d.
- Multi-hop só cobre CALL direto; não resolve virtual calls/function pointers/jump tables. A análise desses casos passa pelo novo relatório de chamadas indiretas. Workflows mais novos ainda precisam ser validados antes de aceitar resultados.

- Roteador auxiliar de grupos KDAT mixed low/high `pxg_route_mixed_kdat_group_refs.py` teve self-test corrigido: KIDX7734 usa native parent7732 (shard0/ordinal7731), KIDX7916→parent7915 (ordinal7914), KIDX7917→parent7916 (ordinal7915). Fixture anterior usava erroneamente 7733 para KIDX7734; corrigido em commit `9c4dc8273ea05ae58b1d89628e84f20e70ecbb88`.
- CI workflow `51809199514` passou; step `Run mixed KDAT low/high reference routing self-test` success. Valida original reference order, routing de low KIDX para KDAT object, high KIDX para native SPR parent via mapa validado e fail-closed sem mapeamento.
- Relatório `Saidas/pxg_item383_low_kidx_object_sprite_candidates_20261225.md` atualizado no commit `6b5f04b8a95e28d64c3bac1a579ceb923b11d742`; ferramenta é primitiva auxiliar, não substitui exporter físico de produção.


### 2026-12-25 — objeto KDAT 1217 tem sete sequências de 14 phases

- O objeto filho 1217, alcançado por object177 groups53–60, ocupa o segmento físico `[2507162,2508312)` (1.150 bytes) e contém exatamente sete grupos `FF FF` aceitos.
- Cada grupo tem canvas 1×1, uma layer, pattern1×1×1, 14 phases e 14 refs high. Os sete grupos cobrem 98 KIDXs distintos e consecutivos `218506..218603`; todos A/B=0/0; todos mapeiam para pais SPR nativos 32×32 no shard30.
- Os 98 KIDXs apontam para 78 native outer SPR parent IDs únicos, pois várias refs distintas compartilham o mesmo registro comprimido externo. Parent IDs não são IDs finais Redemption.
- Item383 atinge object1217 indiretamente por object177 groups53–60: cada grupo root contém duas refs low para 1217 (indexes0 e2, A/B4/4) intercaladas com high KIDX7916/7917 (indexes1/3, A/B0/0). Object1217 não tem low-object edges adicionais no scan estrutural.
- Essa estrutura sugere sequências indexadas por 14 phases, mas não prova expansão recursiva nativa, playback temporal convencional ou que todos os sete grupos sejam usados por Item383.
- Evidência: `group_reference_order.csv`, `objects.csv` e `sprite_candidate_references.csv` do artifact CI `17857596564`; relatório detalhado atualizado em `Saidas/pxg_item383_low_kidx_object_sprite_candidates_20261225.md`, commit `de87679ed83520c36ad3f259f51cdcc583298683`.
- Nenhum DAT/SPR de produção alterado.


### 2026-12-25 — KIDX para parent SPR nativo é um mapeamento um-para-muitos em object1217

- Nas 98 referências high únicas de object1217, todas resolvem a um native outer SPR parent, mas há apenas 78 pais únicos.
- Multiplicidade: 58 pais têm um KIDX; 20 pais têm dois KIDXs distintos, cada um com `parent_delta` diferente dentro do mesmo `COMPRESSED_PAYLOAD`.
- Os 98 deltas estão entre 19 e 2814 e dentro do `compressed_size` dos respetivos pais (tamanhos 2267..2843). Exemplo: parent218475 (size2691) contém KIDX218506/delta35 e KIDX218507/delta2456; parent218478 (size2843) contém 218509/delta33 e 218510/delta2814.
- Portanto KIDX é um locator de payload interno, não uma chave intercambiável com o native outer parent ID. Copiar parent IDs para final Redemption SPR IDs seria incorreto sem entender/decodificar os offsets internos.
- Script `pxg_audit_item383_low_object_sprite_candidates.py` ampliado para validar histograma 58/20, bounds de payload e offsets distintos para os pares; self-test sintético inclui parent compartilhado entre grupos. Scanner commits `85bdd0012f25653489586a23d6cb096e9284fc6c`, `b1ab94c5454cfdbb84052cc0bea404c46bde121d`; CI pendente.
- Relatório detalhado atualizado em `Saidas/pxg_item383_low_kidx_object_sprite_candidates_20261225.md`, commit `5264473a3609aaa451a011693f847387390b33f4`. Nenhum arquivo SPR/DAT de produção alterado.


### 2026-12-25 — auditoria de família de cinco Things nativos passou no CI

- O audit `pxg_audit_item383_parser_group_exact_match.py` agora compara o vetor nativo completo e o grupo parser para Items nativos 354, 355, 383, 385 e 392.
- Workflow Python `51809390182` passou e publicou artifact `17858270491` (`pxg-item383-parser-kdat-group-audit`), `summary.json status=PASS`.
- Todos os cinco: sequência ordenada KIDX/A/B igual entre native e parser, e dimensões idênticas após a permutação nativa->DAT validada.
- Item354: parser seq255, offset9928, 9 refs; Item355 seq256, offset10021, 9 refs. Item383 seq284, offset11217, 18 refs; Item385 seq286, offset11419, 18 refs; Item392 seq293, offset11766, 18 refs.
- Todos os cinco compartilham os nove low KIDXs171..179. IDs354/355 têm apenas uma camada e nenhum high KIDX; 383/385/392 têm duas camadas com KIDX200950 na camada high.
- Isso confirma uma família estrutural compartilhada de cinco native Item ThingTypes, mas não prova ThingType ID -> NewServerId, expansão recursiva do renderer ou pixels finais.
- Relatório atualizado em `Saidas/pxg_item383_parser_kdat_group_match_20261225.md`, commit `e4dd5534633894d666c6ddc07d5cb2c13f8e2307`.

- CI do audit de object1217 passou no workflow Python `51810296617`; artifact `17857967533` (`pxg-item383-low-object-sprite-candidates`). Self-test, build e upload concluídos com success; `summary.json.status=PASS`. A saída valida 7 grupos de 14 refs, 98 KIDXs, 78 pais nativos, histograma 58 pais com 1 KIDX / 20 pais com 2 KIDXs, e os 20 pares com `parent_delta` distintos e dentro de `COMPRESSED_PAYLOAD`. Relatório detalhado atualizado no commit `d4a43493d1a81db53d89121034a096e44830a7f9`.


### 2026-12-25 — UIItem slot4 alcança o renderer nativo de ThingType

- Artifact PE64 `17857424166` / run `51809055752` revelou caminho estático novo: `UIItem` vtable `0x1218420`, slot4 -> método `0x26F220` -> call `0x26F40A` para helper `0x294F90` -> call `0x294FE2` para helper `0x292540`.
- `0x292540` tem 6.883 bytes e usa campos do layout nativo ThingType: category `+0x1C`, ID `+0x20`, dimensões/padrões `+0x70..+0x80`, frame vector `+0xB0/+0xB8`, contexto `+0xA0`.
- O helper chama resolver KIDX `0x29D2F0` em `0x293158` e `0x29364C`; no primeiro callsite carrega KIDX do frame em R8D, ThingType ID de `[RBX+0x20]` para `[rsp+0x20]`, e a category de `[RBX+0x1C]` para `[rsp+0x28]`.
- A mesma função chama blitter `0x23E870` em `0x2931FC` e alternate blitter `0x23E5A0` em `0x2936A3`. Isso é forte candidato ao caminho normal de renderização do widget UIItem, separado do UIOutfit.
- Limites: ainda falta inspeção de fluxo de `this`/argumentos nos dois helpers intermediários e captura runtime que prove category=Item/ID383. O caminho identifica ThingType rendering, não a invocação específica de Item383.
- Scanner exporta disassembly e callers completos dos três endereços em novo PE artifact: scanner commit `169db0eaa2888453593f74819e5cbb43d0baf019`; allowlist commit `6c1565e98f1d7cba9964dbbd7288f348d2dd38a7`; workflow nativo pendente.
- Relatório principal atualizado em `Saidas/pxg_item383_frame_consumer_cache_path_20261225.md`, commit `5dc5ea7ff8028dfcbbb4e23b3c565d771116a2e7`. Nenhum DAT/SPR de produção foi alterado.


### 2026-12-25 — instrumentação runtime do caminho de renderização UIItem

- `pxg_capture_thingtypes_getter.py` foi ampliado para interceptar os callsites UIItem resolver `0x293158` (registro em RBP) e `0x29364C` (registro em RDI); `RBX` contém o objeto ThingType em ambos.
- Em cada chamada, lê categoria/ID no objeto (`+0x1C/+0x20`), KIDX/A/B do registro selecionado (stride12), e parâmetros na pilha (`[RSP+0x20]` ID; `[RSP+0x28]` categoria). Só considera contexto válido se KIDX, índice/range, ID e categoria coincidirem.
- Assinaturas de função e callsites são validadas antes de ativar hooks UIItem. Em caso de mismatch, emite warning e mantém a instrumentação legacy do resolver; não aborta a captura anterior.
- Commits: initial hooks `c18debe3271185a14d71733eeb625d3b6661f771`; fallback `5ef696ddb0ebcc055ab0e722deb99e0ab2324216`; permite captura UIItem sem getter events `f8927b6870748be85efca993fd0087a9671065d6`; conta só contextos UIItem validados `8117308b99c8cf7c18717db2e7cd2048d33da017`.
- Python self-test do primeiro hook (`51811554845`) passou. Follow-up Python runs `51811911265`, `51811933251` e `51812059360` ainda pendentes quando este status foi escrito; workflows nativos também aguardam o PE artifact para validar bytes dos callsites.
- Ainda não existe captura runtime confirmando category=Item / ID383 no `UIItem`. Depois do CI, executar com `--capture-kidx-resolver` enquanto um item estiver visível em widget/list UIItem; comando e saída serão registrados junto da evidência.

- CI Python `51812059360` (commit `8117308b99c8cf7c18717db2e7cd2048d33da017`) passou: self-test Frida e validação de sintaxe do agente JavaScript concluídos com success. As etapas posteriores gerais ainda rodavam ao consultar.
- Os workflows PE `51811169749`/`51811185894` falharam na análise adicional de chamadas indiretas UIItem por regex desbalanceada, não na prova do caminho de dois helpers já existente. Corrigido no scanner commit `9778e081de5fa440bba260af63b3d168314997da`, com extração de registrador-base sem escape frágil e self-test sintético. Validar workflows `51812514520` (Python) e `51812514529` (PE) antes de usar o novo artifact.
- A captura Frida agora só conta UIItem resolver contexts depois de validar categoria/ID do objeto e registro frame KIDX/A/B; também pode concluir sem evento getter quando há contexto UIItem validado. Categoria Item/ID383 ainda não foi observado em runtime.


### 2026-12-25 — CI do capturador runtime e correção do scanner indireto

- No workflow Python `51812514520` (commit do scanner `9778e081de5fa440bba260af63b3d168314997da`), os passos `Run native getThingTypes Frida capture probe self-test` e `Validate Frida frame snapshot agent JavaScript syntax` concluíram com success. O job ainda executava uploads gerais quando verificado.
- O workflow de varredura nativa `51812514529` ainda está no passo de análise PE; nenhum artifact novo com as três disassemblies de UIItem foi publicado ao registrar esta linha.
- A falha antiga das runs `51811169749/51811185894` foi causada pela regex desbalanceada no parser de chamadas indiretas UIItem. Corrigida pelo helper `extract_indirect_base_register()` e self-test em commit `9778e081de5fa440bba260af63b3d168314997da`.
- A revisão da captura runtime está no commit `8117308b99c8cf7c18717db2e7cd2048d33da017`; os hooks UIItem verificam assinatura, categoria/ID e tuple KIDX/A/B, e o modo UIItem não depende de evento `getThingTypes` para retornar sucesso se um contexto válido for observado.
- Ainda não solicitar captura do usuário até a análise PE confirmar os bytes dos callsites e a versão final da instrumentação. Nenhum arquivo `.dat`/`.spr` de produção foi modificado.



### 2026-12-25 — captura runtime confirmou o vetor nativo do Item 383

- Captura versionada em `Saidas/pxg_uiitem_runtime_capture_20261225.jsonl` (commit `68eb3f32b6b9`).
- O evento `item383_frame_reference_snapshot` registra `category=0` (Item), `thingtype_id=383`, `vector_slot=383`, `identity_valid=true`, sem erros de leitura do objeto ou do vetor.
- O vetor nativo contém exatamente 18 registros de frame; dimensões `layers=3`, `pattern_x=3`, `pattern_y=1`, `pattern_z=1`, `animation_phases=2`; o produto é 18 e `frame_ref_count_matches_pattern_product=true`.
- Sequência ordenada capturada: `(171,0,0),(200950,0,1),(172,0,0),(200950,0,1),...,(179,0,0),(200950,0,1)`. Isso confirma em memória a alternância dos nove low KIDX 171..179 com high KIDX 200950, preservando A/B e ordem.
- O log contém 4.032 linhas, 904 contextos UIItem do resolver validados no total (817 Item, 72 Creature, 15 Effect). Porém, **nenhum** contexto validado do resolver tem `thingtype_id=383`; os eventos de resolver Item registrados são de outros IDs. O snapshot direto do vetor Item383 não equivale a observar suas 18 chamadas de resolver/blitter.
- A captura também registrou `getthingtypes_inventory` com vetor Item de 70.401 entradas; `vector_slot=383` está dentro do range e coincide com o ThingType cujo ID observado é 383.
- Conclusão: a identidade e o frame-reference vector nativos de Item383 estão confirmados em runtime; o próximo passo é acionar especificamente o renderer UIItem com o Item383 selecionado/visível e capturar seus contextos de resolver, para provar a resolução das refs. Não inferir ainda NewServerId, composição final, pixels ou equivalência KIDX->sprite final.
- O CI Python `51812059360` concluiu com success; artefatos dessa execução incluem `pxg-partial-thingtype-kdat-crosswalk` (`17859275188`) e `pxg-corrected-kdat-sprite-references` (`17858971088`). Os passos de snapshot completo foram skipped, portanto não interpretar o crosswalk parcial como um novo DAT/SPR completo.
- Nenhum DAT/SPR de produção foi modificado.



### 2026-12-25 — ressalva: roteador mixed-KDAT ainda não está integrado ao exportador físico

- A revisão do código após a captura confirmou que `pxg_route_mixed_kdat_group_refs.py` continua sendo apenas uma primitiva testada: `pxg_export_corrected_kdat_sprite_refs.py` ainda faz `parents.get(kidx)` para todos os tuples e rejeita o grupo inteiro quando qualquer KIDX não possui parent SPR.
- O workflow Python `51812059360` executou com success o exportador antigo e publicou o artifact `17858971088`; totais reportados: 21.194 grupos aceitos, 55.258 referências aceitas, 6.050 candidatos rejeitados por KIDX não mapeado. Esses números não devem ser interpretados como cobertura completa de grupos mixed/low-KIDX.
- A auditoria de namespace do mesmo workflow identificou 22 grupos mixed entre 4.687 ThingTypes classificados (1.218 low-only, 1.840 high-only, 22 mixed, 1.607 sem grupo). Essa contagem tem escopo distinto do scan físico do exportador; não subtrair diretamente nem presumir que os 22 sejam exatamente os grupos rejeitados na varredura física.
- Portanto, o self-test do roteador passou, mas não alterou os CSVs físicos. A próxima implementação deve ser um export paralelo, preservando todos os tuples e `reference_index`, com saídas separadas para arestas low-KIDX -> objeto KDAT e referências high-KIDX -> parent SPR. Só depois de comparar invariantes e cobertura poderemos substituir o exportador legado.
- O CSV físico existente permanece inalterado; nenhum SPR/DAT de produção foi reconstruído.


### 2026-12-25 — exportador paralelo de grupos KDAT por namespace

- Criado `pxg_export_mixed_kdat_group_refs.py` como exportação paralela, sem sobrescrever os CSVs legados.
- O scanner preserva cada grupo estruturalmente válido e divide seus tuples em `kdat_object_edges.csv` (KIDX baixo -> índice de objeto KDAT) e `physical_sprite_refs.csv` (KIDX alto -> parent SPR validado), mantendo `group_id`, `reference_index`, KIDX e A/B brutos. `group_manifest.csv` registra cardinalidade e classificação low-only/high-only/mixed.
- Limite de namespace usado: KIDX < 2967, conforme a primitiva `pxg_route_mixed_kdat_group_refs.py` já existente. Esse limite continua sendo uma hipótese operacional documentada e deve ser confrontado com a auditoria de namespace e com a cadeia recursiva de objetos.
- Grupos com referência high-KIDX sem parent SPR validado são rejeitados como grupo completo; referências low-KIDX não são rejeitadas por ausência de parent SPR. O exportador não tenta converter low-KIDX em sprite final e não resolve ainda o fechamento recursivo dos objetos.
- Workflow atualizado para compilar, executar self-test e produzir artifact `pxg-mixed-kdat-namespace-export`. A execução CI deste commit ainda precisa ser verificada antes de declarar os totais ou o exportador validado.
- Os artefatos legados e quaisquer DAT/SPR de produção permanecem intocados.


### 2026-12-25 — validação do export mixed-KDAT e referência low órfã

- O workflow `51813296838` concluiu com sucesso e publicou o artifact `pxg-mixed-kdat-namespace-export` (ID `17859755278`). O export contém 24.964 grupos e 65.680 tuples: 21.194 grupos `high_only`, 3.433 `low_only` e 337 `mixed`. A divisão preservou 6.089 referências low-KIDX e 59.591 high-KIDX; a soma coincide exatamente com os 65.680 tuples declarados no manifesto.
- Comparação independente com o artifact legado `pxg-corrected-kdat-sprite-references` (ID `17859471003`): os 21.194 grupos `high_only` coincidem integralmente por `object_index`, `kdat_record_index` e `group_marker_offset`; as dimensões e os cinco campos de padrão/fases também coincidem. As 55.258 referências SPR desses grupos coincidem linha a linha em KIDX, A/B, native sprite ID, shard e ordinal. As 4.333 referências high adicionais pertencem aos 337 grupos mixed e não existem no export legado porque este rejeitava grupos com qualquer low KIDX.
- Auditoria dos 6.089 low edges: 1.099 índices-alvo distintos aparecem. Dois tuples apontam para o índice KDAT 2, nos grupos de origem `(object=263, record=263, offset=825)` e `(object=2965, record=2965, offset=1888)`. O índice 2 não existe em `pxg_kdat_object_segments.csv`, embora o record dump contenha um registro KDAT 2 com o rótulo `Stones`. A segmentação de objetos tem 2.966 índices distintos no intervalo 0..2966, com o índice 2 ausente. Não está provado se o índice 2 é objeto sem grupo de frames, referência especial ou outra exceção; manter esses dois edges como unresolved, sem descartar nem expandir.
- Commit `3ddd334e419223fb41c8a7c063b8a7c5fe0ece49` atualiza o exportador para registrar `target_segment_present` em cada low edge, contar referências low sem segmento-alvo e exercitar roteamento low/high, ordem, alvo ausente e parent high ausente no self-test. O CI deste novo commit ainda precisa ser observado.
- Os CSVs legados não foram alterados. O novo export continua sendo evidência estrutural, não prova de expansão recursiva nativa, composição de tiles ou ordem final do DAT.


### 2026-12-25 — correção pós-falha do exportador mixed-KDAT

- CI do commit `bb29841d76e56208f79ac99220269be4e9c738ff` falhou no passo `Export parallel mixed KDAT namespace references`. Compilação e self-tests anteriores passaram; os passos de upload foram corretamente ignorados.
- A revisão do código identificou erro de ordem: `unresolved_group_targets` era escrito no manifesto antes de ser calculado, causando falha durante a exportação real. A contagem e a acumulação de índices unresolved foram movidas para antes da criação da linha do manifesto, e permanecem restritas a grupos aceitos.
- Correção commitada em `8d7aada0df6ff1c65ea9ce7ab96a23518f1ecab6`. A execução CI desse commit ainda está pendente. Nenhum artefato produzido pelo run com falha foi tratado como export válido.



### 2026-12-25 — export mixed-KDAT confirmado após correção (CI 51815565493)

- O workflow `51815565493`, executado no commit `8d7aada0df6ff1c65ea9ce7ab96a23518f1ecab6`, concluiu com `success`. O passo `Export parallel mixed KDAT namespace references` e o upload do artifact também concluíram com sucesso; a falha de ordem de inicialização descrita acima está corrigida para a execução real, não apenas para o self-test.
- Artifact `pxg-mixed-kdat-namespace-export`, ID `17860066666`, SHA-256 `e7c50a8a6f3de9674675f4640caae5888db357d1f134ac4b85cdd281db15ffce`. Inspeção independente dos quatro arquivos do ZIP confirmou: 24.964 linhas de grupos no manifesto; 65.680 tuples totais; 6.089 arestas low-KIDX; 59.591 referências high-KIDX; classes: 21.194 high-only, 3.433 low-only e 337 mixed.
- Conservação confirmada diretamente nos CSVs: 6.089 + 59.591 = 65.680; a soma de `reference_count` do manifesto também é 65.680. O manifesto soma exatamente duas referências low sem segmento-alvo; o CSV de arestas identifica ambas como target KIDX 2. Não há outro índice unresolved nesta exportação.
- A execução reportou 9.690 candidatos rejeitados por cardinalidade, 10.969 por truncamento/limites e 2.280 grupos rejeitados por ausência de parent SPR em referência high. Esses contadores são categorias do scanner e não devem ser somados como grupos únicos sem verificar sobreposição/escopo.
- Resultado: o export paralelo mixed-KDAT está validado no CI e no artifact pós-correção. Continua sendo uma exportação de evidência/roteamento, não uma resolução recursiva dos low objects nem um DAT/SPR final. O índice 2 permanece explicitamente unresolved. CSVs legados e arquivos de produção não foram modificados.



### 2026-12-25 — proveniência adicional das duas referências low-KIDX para o índice 2

- A exportação mixed-KDAT pós-correção localiza exatamente dois tuples para o alvo 2:
  - objeto/registro 263, marker offset 825, grupo com 16 referências, tuple `reference_index=1`, A/B bruto `0/0`;
  - objeto/registro 2965, marker offset 1888, grupo com 9 referências, tuple `reference_index=1`, A/B bruto `3/3`.
- No artifact de fechamento recursivo `pxg-low-kidx-recursive-object-closure` (run `51815565493`, artifact `17858969493`), o objeto 2 aparece como nó unresolved: `resolved=false`, sem segmento, sem grupos aceitos e com fan-in 1. A aresta interna observada vem de objeto 2965, grupo 12, offset KDAT absoluto 5.698.808, A/B `3/3`; esse offset coincide com o segmento 2965 (início 5.696.920) + marker offset 1.888 da exportação mixed.
- A mesma auditoria de fechamento registra uma referência raiz direta ao alvo 2 na captura nativa: sequência 1, categoria Item, ThingType 100, offset de parser 322, grupo 0, A/B `0/0`. Essa é uma proveniência diferente da linha de exportação física do objeto 263; não assumir que os dois offsets representam a mesma estrutura.
- O dump de registros KDAT confirma que o registro de índice 2 existe (offset 235, tamanho 896, SHA-256 `24847e17a0db86cb300d99c453ae3a16576d45e5a21e6b395023b09fcb4f8dd8`) e contém a string `Stones`. A tabela de segmentos continua sem índice 2. Portanto, “registro KDAT 2 existe” e “objeto KIDX 2 tem segmento de frame-group” são fatos distintos; o segundo não foi demonstrado.
- O grafo recursivo completo do artifact contém 1.697 nós, 1.696 resolvidos e apenas o nó 2 unresolved; 3.039 ocorrências low-edge em objetos, 10.371 grupos aceitos, 23.271 tuples high candidatos, grafo acíclico na heurística atual e profundidade máxima 4. Esses resultados são estruturais e não provam semântica de expansão no renderer.
- Conclusão operacional: preservar as duas arestas low para o índice 2, inclusive A/B e proveniência; não converter o registro “Stones” em sprite nem inventar segmento vazio. Próxima investigação necessária é identificar o parser/consumidor nativo do registro 2 e o formato de seus 896 bytes, comparando-o com registros que possuem segmentos. Nenhum DAT/SPR de produção foi alterado.



### 2026-12-25 — correção importante: KIDX object 2 não é KDAT record 2

- Revisão da tabela `Saidas/pxg_kdat_object_segments.csv` mostrou que a coluna de identidade é `kidx_object_index`, e suas primeiras linhas são 0, 3, 4, 5...; não existe linha para `kidx_object_index=2`. O registro KDAT ordinal 2 é outra coluna/namespace e não pode ser usado para identificar o alvo low-KIDX 2.
- O relatório `Saidas/pxg_kdat_object_segmentation_20261222.txt` explica que dos 2.967 ponteiros de objeto, 2.966 foram resolvidos dentro de registros KDAT e um único offset decodificado é 4, fora dos intervalos. A ausência do objeto KIDX 2 na tabela de segmentos corresponde ao único ponteiro não resolvido (offset 4), conforme a ordem/índice da tabela; o registro ordinal KDAT 2, que tem string `Stones`, não é evidência sobre o conteúdo do objeto KIDX 2.
- Portanto, a observação anterior sobre o registro ordinal 2 (`Stones`, offset 235, tamanho 896) fica explicitamente rebaixada a dado independente e sem vínculo demonstrado com o alvo KIDX 2. Não chamar o alvo KIDX 2 de objeto “Stones”, nem inferir que seus 896 bytes são o payload dele.
- As duas arestas para KIDX 2 continuam válidas como referências observadas; o que permanece desconhecido é o destino real do ponteiro KIDX 2, cujo offset decodificado 4 não cai em nenhum registro KDAT. Próximo passo: rastrear a origem do offset 4 no KIDX e determinar se é sentinel/reserva/ponteiro inválido, sem atribuir semântica até obter evidência nativa.
- Esta correção substitui qualquer leitura que associe o KDAT record ordinal 2 ao low-KIDX object index 2. Nenhum arquivo de produção foi alterado.


### 2026-12-25 — KIDX 2: offset de metadados e referência nativa em Item 100

- Leitura binária direta de `Saidas/pxg_kdat_decrypted/things.kidx` confirma o valor bruto do dword de índice 2: `0xBABACA15`; XOR `0xBABACA11` resulta em offset `4`. A entrada fica no byte offset 24 do arquivo (array inicia no byte 16). Portanto, o alvo aponta para dentro dos primeiros 8 bytes do container KDAT, antes dos registros físicos. Nenhum segmento KDAT é associado a esse ponteiro.
- A captura nativa `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl` mostra que Item ThingType 100 possui 16 referências low consecutivas KIDX 1..16, todas A=0/B=0. KIDX 2 aparece explicitamente no vetor de frames de um ThingType Item válido e precisa ser tratado como uma chave que o runtime pode solicitar.
- O consumidor de frame envia o KIDX ao resolver/cache `0x29D2F0` sem branch explícito low/high nos dois callsites. No cache miss, fallback `0x29C9F0` consulta uma tabela por `KIDX - 1`, obtém reader/offset e busca os dados. A linha de tabela para KIDX 2 (índice de linha 1) é o próximo alvo; o ponteiro offset 4 do arquivo KIDX e essa tabela de seek são estruturas diferentes.
- A captura runtime ampla `pxg_resolver_only_item383_offsets_20261225.jsonl` contém 3.327 eventos, mas nenhum evento de fallback/seek/resolver para chave exatamente 2. Ela valida 1.283 seeks de outras chaves, não o comportamento de KIDX 2. Ainda não sabemos se KIDX 2 é aceito como imagem especial, usa uma linha sentinel, já está no cache ou se o fallback falha.
- Próximo passo: capturar especificamente a solicitação de Item 100 (ou outro consumidor real de KIDX 2), correlacionando ThingType/category/ID e reference index com `kidx_fallback_lookup_enter`, `kidx_fallback_seek` e `kidx_image_resolver_context_result`. A evidência decisiva será a linha KIDX-1, reader, offset, dimensões e buffer retornado. Não fabricar uma entrada SPR/DAT nem expandir o low object 2 antes disso.
- Nenhum arquivo de produção SPR/DAT foi alterado.


### 2026-12-25 — evidência adicional de resolução nativa para low-KIDX

- Reanálise estruturada dos 1.283 eventos `kidx_fallback_seek` da captura ampla encontrou 118 seeks low-KIDX (todos categoria Item), cobrindo 90 chaves distintas entre 937 e 2.525. Em todos os 118, `reader_pointer_actual` e `seek_offset_actual` coincidem com a linha calculada da tabela; zero divergências.
- Isso confirma que o fallback nativo não é exclusivo de KIDX high/SPR: várias chaves low são efetivamente consultadas e posicionam um reader. Não resolve, contudo, KIDX 1..16 do Item 100; nenhuma dessas chaves apareceu na captura e KIDX 2 continua sem observação runtime.
- O menor low KIDX observado nessa captura é 937. Portanto não se pode extrapolar a validação para os índices baixos 1..16. O fato de o KIDX 2 apontar para offset 4 no arquivo KIDX e o fato de o fallback usar a linha KIDX-1 são compatíveis com uma chave especial, mas não provam isso.
- O Item 100 tem vetor nativo completo de 16 entradas (KIDX 1..16, A/B=0/0), e é o alvo lógico para a próxima captura focada. Reutilizar o probe resolver-only já integrado; preservar um novo JSONL sem sobrescrever as capturas existentes e filtrar `thingtype_category=0`, `thingtype_id=100`, `reference_index` e KIDX.
- Nenhum arquivo de produção SPR/DAT foi alterado.


### 2026-12-25 — auditoria da captura UIItem nomeada para Item 100

- A captura `Saidas/pxg_uiitem_item100_resolver_capture_20261225.jsonl` foi encontrada no repositório (4.707.329 bytes, 4.562 linhas JSONL) e analisada integralmente. O arquivo contém 1.374 `kidx_fallback_lookup_enter`, 1.374 `kidx_fallback_seek`, 1.008 `kidx_image_resolver_context_result`, 802 `kidx_image_resolver_result`, além de inventário e snapshot de Item ThingType 383.
- Foram validados 1.810 eventos de contexto UIItem (`context_source=uiitem_thingtype_renderer_callsite`, `context_valid=true`), abrangendo 278 pares categoria/ThingType ID. Nenhum evento tem `thingtype_category=0` e `thingtype_id=100`; portanto, apesar do nome do arquivo, esta execução não capturou o Item ThingType 100.
- A captura contém snapshot incidental de Item 383, com 18 referências e produto de padrões 3 x 3 x 1 x 1 x 2 = 18. Não confundir esse snapshot com Item 100.
- Nos contextos UIItem, 193 linhas são low-KIDX (<2967), cobrindo 90 chaves distintas entre 937 e 2.525; todos esses contextos são categoria Item. O stream de fallback contém 110 eventos low-KIDX seek. Esses números pertencem a esta captura e não devem ser somados a capturas anteriores como chaves únicas sem deduplicação.
- A captura confirma que os hooks UIItem funcionam em renderização real e preservam identidade ThingType, reference index, KIDX, A/B e resultado do resolver. Amplia a evidência de uso nativo de low-KIDX em itens exibidos na UI, mas não observa KIDX 1..16 nem KIDX 2 e não resolve o comportamento do Item 100.
- Próximo passo: identificar a superfície/UI que realmente renderiza o ThingType interno 100 e repetir a captura com essa superfície visível. Não presumir que o ID do item de jogo/servidor seja 100. Filtrar categoria 0, ThingType 100, reference_index e KIDX, mantendo fallback/seek, reader/offset, dimensões e validade do vetor de pixels.
- Auditoria detalhada: `Saidas/pxg_uiitem_item100_resolver_capture_audit_20261225.md`. Nenhum SPR/DAT de produção foi alterado.


### 2026-12-25 — identidade e vetor nativo do Item ThingType 100

- Reexaminado o snapshot nativo completo do objeto Item ThingType 100 em `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl`. Ele é um objeto comum (não o placeholder compartilhado dos IDs 0–99), com frame width/height 1x1, layers=4, pattern_x=4, pattern_y=1, pattern_z=1, animation_phases=1 e vetor íntegro de 16 refs: KIDX 1..16, todos A/B=0/0.
- Cruzamento do parser: sequência 1, categoria Item, ThingType ID 100, intervalo de entrada KDAT 308–459. A linha está marcada `outside_known_segments`; portanto não existe atribuição física verificada a um segmento KDAT conhecido.
- Separado explicitamente o número 100 em três namespaces: (a) native ThingType ID 100; (b) KDAT object index 100, cuja linha candidata indica record index 99 e OldClientId candidato 100; (c) candidate crosswalk KDAT→native Item. A tabela verificada `clientid.klua` não contém OldClientId 100, então a linha do objeto KDAT 100 não produz New/Server ID e permanece `no_old_to_new_entry`, com categoria e identidade ThingType não provadas.
- Logo, a igualdade numérica não demonstra que ThingType 100 = KDAT object 100 = server Item ID 100. A origem parser do ThingType 100 (offsets 308–459) também não coincide com o segmento físico candidato do KDAT object index 100.
- As capturas UIItem já commitadas ainda não contêm contexto validado categoria Item / ThingType 100; nenhuma resolve KIDX 1..16 em runtime. KIDX 2 continua sem observação e com offset decodificado 4 fora dos intervalos físicos.
- Auditoria detalhada: `Saidas/pxg_thingtype_item100_identity_audit_20261225.md`. Próximo experimento é obter UIItem context real do ThingType 100 e, especialmente, reference_index=1/KIDX=2, registrando cache/fallback e resultado do resolver. Não gerar SPR/DAT por coincidência numérica.
- Nenhum arquivo de produção SPR/DAT foi alterado.


### 2026-12-25 — proveniencia da string Stones no Item ThingType 107

- Releitura do binario original `Saidas/pxg_kdat_decrypted/things.kdat` (5.797.135 bytes; blob SHA `772c930607e18394032e98eec0dec4694e7e2de4`) localizou a string ASCII `Stones` no offset absoluto 946.
- O crosswalk parser atribui a sequencia 8, categoria Item, ThingType ID 107 ao intervalo `[919, 1012)`; portanto os seis bytes ASCII de `Stones` estao dentro desse intervalo, e nao apenas em algum ponto indiferenciado do registro fisico.
- Os bytes ao redor da string sao `11 00 90 00 1a 00 06 00 53 74 6f 6e 65 73 00`; o prefixo imediato `06 00` e compativel com comprimento 6, embora a semantica do campo ainda dependa da interpretacao do parser.
- Isso refina a proveniencia da string anteriormente reportada no KDAT record ordinal 2: ela pertence ao intervalo parser do Item ThingType 107. Nao existe relacao demonstrada com low-KIDX object index 2. O offset KIDX 2 continua 4 e sem segmento resolvido.
- Auditoria reproduzivel: `Saidas/pxg_item107_stones_string_provenance_20261225.md`. Nenhum arquivo de producao SPR/DAT foi alterado.


### 2026-12-25 — correcao de decodificacao Base64 na proveniencia de Stones

- Correcao metodologica: a primeira leitura da resposta Base64 de `things.kdat` nao removeu quebras de linha antes da decodificacao, produzindo um fluxo binario deslocado. Os offsets e bytes daquela primeira leitura foram descartados.
- A decodificacao foi refeita removendo whitespace do Base64 e conferindo o tamanho exato do arquivo: 5.702.099 bytes, igual ao tamanho reportado pelo GitHub para `Saidas/pxg_kdat_decrypted/things.kdat`.
- Com os bytes corretos, `Stones` comeca no offset absoluto **931** (nao 946). Os oito bytes anteriores sao `11 00 90 00 1a 00 06 00`; o prefixo imediato de comprimento aparente e `06 00`, seguido de seis bytes ASCII e terminador zero.
- O offset 931 permanece dentro do intervalo parser do Item ThingType 107 `[919, 1012)`. Portanto a atribuicao ao Item 107 permanece valida, mas o offset anterior e o contexto ASCII anterior foram corrigidos no relatorio.
- Relatorio corrigido: `Saidas/pxg_item107_stones_string_provenance_20261225.md`. A primeira versao de leitura nao deve ser usada. Nenhum arquivo SPR/DAT de producao foi alterado.


### 2026-12-25 — topologia dos intervalos parser sobre multiplos segmentos KIDX

- Recalculada a intersecao dos 4.687 intervalos parser contra os 2.966 segmentos do manifesto, usando offsets absolutos e intervalos semiabertos.
- Reproduzida a distribuicao: 2.336 `unique_full_containment`, 193 `partial_overlap`, 2.158 `outside_known_segments`.
- Os 193 casos parciais se dividem em 157 intervalos que intersectam um unico segmento sem containment completo e 36 intervalos que intersectam multiplos segmentos. Todos os 36 sao Item.
- Entre os 36 multi-segmento, 21 tem cobertura continua pela uniao dos fragmentos e 15 tem lacunas reais; essas lacunas somam 1.234 bytes. Nenhum dos 36 tem um segmento individual contendo o intervalo parser inteiro.
- A lista exata dos 15 casos com lacunas, incluindo sequencia, ThingType ID, intervalo parser, KIDXs e offsets de lacuna, esta em `Saidas/pxg_parser_multi_segment_gap_audit_20261225.md`.
- Interpretacao: intersecao com multiplos segmentos nao prova ownership nem concatenacao logica. Casos contiguos sao apenas candidatos a uma relacao por fragmentos; casos com lacunas exigem investigar bytes fora do manifesto de segmentos. Nenhum desses dados resolve KIDX 2 ou ID de servidor.
- Nenhum arquivo de producao SPR/DAT foi alterado.


### 2026-12-25 — exportacao explicita das lacunas dos fragmentos KDAT

- O exportador `pxg_export_parser_kdat_fragments.py` foi ampliado para gravar `parser_record_gaps.csv` e `parser_segment_gaps.csv`, com offsets absolutos e relativos ao intervalo parser, ThingType/category, inicio/fim e tamanho de cada lacuna.
- `summary.json` agora registra contagem e bytes sem cobertura para registros e segmentos, alem das tabelas de fragmentos.
- O self-test cobre um intervalo com dois fragmentos e uma lacuna interna de 20 bytes, e tambem valida que cobertura completa nao produz lacunas.
- A execucao GitHub Actions para o commit `cc5bcfed` foi criada como run `51823403324`, inicialmente queued; validacao do script e artifact ainda pendentes.
- Auditoria de topologia multi-segmento: `Saidas/pxg_parser_multi_segment_gap_audit_20261225.md`. Nao alterar DAT/SPR de producao com base em simples intersecoes.

### 2026-12-25 — exportacao fragmentada com lacunas: CI concluido

- O workflow `51823403324`, para o commit `cc5bcfed3d05cee2b291d89a012f1752de98496c`, terminou com conclusao `success`. O self-test do exportador reportou `PASS: record/segment fragments and uncovered parser gaps`.
- O artifact `pxg-parser-kdat-fragment-export` foi publicado: ID `17863112372`, SHA-256 `40632795fb070861d82ba31261e21930ddb30a0bb42667018866688846e2490f`, tamanho 149.724 bytes.
- O log do build registra `record_gap_count=0`, `record_gap_bytes=0`, `segment_gap_count=2337`, `segment_gap_bytes=96623`. Assim, todos os intervalos do parser permanecem cobertos pelos registros fisicos, mas a manifestacao atual de segmentos KIDX deixa lacunas em 2.337 trechos, totalizando 96.623 bytes. Essas lacunas nao devem ser automaticamente tratadas como bytes de um objeto: ownership/semantica ainda precisa ser demonstrada.
- A execucao anterior `51821104199` continuava em `Checkout repository` com as demais 96 etapas pendentes e sem artifacts. Uma execucao posterior, `51823403324`, no commit mais novo, concluiu o mesmo workflow com sucesso e publicou os artifacts; portanto, usar a execucao nova como validacao, sem inferir sucesso da antiga.
- O HEAD atual no momento deste registro e `4a72fb0e6ae29dbd931013f5f3347b006ab2246d`. Nenhum arquivo de producao SPR/DAT foi alterado.

### 2026-12-25 — interpretacao detalhada da cobertura por segmentos

- O resumo completo do artifact confirma 4.687 intervalos parser e 2.565 fragmentos de segmento. A classificacao e 2.336 `unique_full_containment`, 193 `partial_overlap` e 2.158 `outside_known_segments`.
- Os 2.158 intervalos `outside_known_segments` nao intersectam nenhum segmento do manifesto atual. Logo, os 96.623 bytes sem cobertura por segmentos nao sao 96.623 bytes de lacunas fisicas comprovadamente livres no KDAT: incluem payloads inteiros fora do manifesto, alem de lacunas internas em intervalos com cobertura parcial.
- Os 2.337 registros de gap sao intervalos descobertos dentro dos intervalos parser; o numero e maior que os 2.158 intervalos sem intersecao porque alguns intervalos com intersecao parcial/multipla tambem possuem mais de um trecho descoberto.
- Em contraste, os registros fisicos cobrem os 4.687 intervalos integralmente: 4.810 fragmentos, 123 intervalos com multiplos fragmentos e zero bytes descobertos. Isso confirma que o gap export e um diagnostico de cobertura do manifesto KIDX, nao uma descoberta de buracos no arquivo KDAT.
- A auditoria multi-segmento anterior identificou separadamente 15 intervalos com lacunas entre segmentos dentro dos 36 intervalos que intersectam dois ou mais segmentos; esses 15 casos somam 1.234 bytes. Nao confundir esse subconjunto com os 96.623 bytes totais nao cobertos pelo manifesto.
- Nenhuma dessas classificacoes prova ownership logico dos bytes nem resolve KIDX 2. Nenhum arquivo de producao SPR/DAT foi alterado.

### 2026-12-25 — auditoria dos alvos low-KIDX

- Artifact do run `51823403324`: 9.167 referencias totais, 2.713 low-KIDX e 6.454 high-Spr-parent.
- Entre as 2.713 referencias low-KIDX, 2.712 alvos resolvem para indices de objeto; existe exatamente um alvo nao resolvido: Item ThingType 100, sequence 1, group 0, reference_index 1, KIDX 2, A/B=0/0, target index 2.
- As 1.622 referencias sem objeto-fonte mapeado nao sao 1.622 alvos desconhecidos: elas tem alvo resolvido, mas o source ThingType nao pode ser atribuido a um objeto por containment estrito. Apenas 1.091 referencias entram no grafo de arestas, formando 847 arestas distintas.
- O subgrafo mapeado tem 832 componentes fortemente conexas, zero ciclos e zero self-edges. Isso nao prova aciclicidade do grafo completo, pois referencias sem origem mapeada ficam fora dele.
- Grupos: 1.218 low-only, 1.840 high-only e 22 mixed. A/B varia em ambos namespaces; nao assumir A/B=0 nem atribuir semantica espacial sem evidencia.
- Auditoria detalhada: `Saidas/pxg_low_kidx_target_resolution_audit_20261225.md`. KIDX 2 continua pendente: indice-alvo 2 existe na interpretacao do grupo, mas o ponteiro bruto previamente decodificado resulta em offset 4, dentro do cabecalho KDAT. O caminho runtime de lookup ainda precisa ser capturado.
- Nenhum arquivo de producao SPR/DAT foi alterado.


### 2026-12-25 — crosscheck direto dos ponteiros KIDX 0..16 contra segmentos KDAT

- A tabela descriptografada `things.kidx` foi lida diretamente. Os DWORDs little-endian em `16 + 4 * index`, apos XOR `0xBABACA11`, foram comparados com o inicio absoluto de cada segmento no manifesto.
- KIDX 0, 1 e 3..16 (16 indices) coincidem exatamente com o inicio do segmento de mesmo indice. KIDX 2 e a unica excecao no intervalo: offset decodificado **4**, sem segmento de objeto 2.
- O cabecalho KDAT tem 8 bytes: bytes 0..3 guardam o tamanho do payload; bytes 4..7 guardam Adler-32 `0x9F28E071`; o payload comeca no offset 8. O offset 4 de KIDX 2 aponta precisamente para o campo Adler-32, nao para dados de sprite.
- Isso fortalece a classificacao de KIDX 2 como slot/sentinel invalido ou entrada de ponteiro anomala. Nao prova qual fallback o runtime usa e nao autoriza alterar a tabela ou criar objeto 2.
- Auditoria reproduzivel: `Saidas/pxg_kidx_initial_pointer_segment_crosscheck_20261225.md`. Nenhum arquivo SPR/DAT de producao foi alterado.


### 2026-12-25 — 45 entradas KIDX compartilham o offset 4 do cabecalho KDAT

- Varredura integral das 294.904 entradas DWORD de `things.kidx` encontrou exatamente **45** ponteiros cujo valor apos XOR `0xBABACA11` e offset **4**. Todas as 45 entradas tem o mesmo DWORD bruto `0xBABACA15`; nenhuma tem segmento correspondente no manifesto atual.
- O offset 4 e o campo Adler-32 do cabecalho externo KDAT; o payload comeca no offset 8. Nao e um inicio de objeto conhecido.
- O cruzamento das seis partes do manifesto de referencias parser encontrou 6 usos dessas entradas, envolvendo 5 indices distintos e 5 objetos-fonte. O indice 58042 aparece duas vezes no mesmo grupo. KIDX 2 e um dos casos.
- Isso indica um valor compartilhado de tabela para referencia vazia/invalida ou estado especial, e nao 45 offsets independentes. A semantica runtime ainda nao foi provada: pode haver skip, placeholder, retorno vazio ou fallback.
- Nao alterar offset 4 para 8, nao fabricar objetos e nao descartar referencias automaticamente. A auditoria detalhada e reproduzivel esta em `Saidas/pxg_kidx_offset4_shared_sentinel_audit_20261225.md`.
- Proximo passo: instrumentar o resolver com indices sentinel (KIDX 2, 11515 ou 58042) e registrar cache, fallback, seek e retorno. Nenhum arquivo SPR/DAT de producao foi alterado.

### 2026-12-25 — cobertura das capturas runtime para KIDX sentinel

- Varredura integral de cinco JSONL runtime ja versionados (duas capturas UIItem, uma resolver-only para Item 383 e duas capturas de login) nao encontrou nenhum dos 45 KIDX cujo offset decodificado e 4.
- Em particular, os logs anteriores nao contem KIDX 2 nem os outros indices sentinel com uso observado no manifesto parser. Portanto, nao ha evidência runtime de cache hit/miss, fallback, seek ou retorno para essas chaves.
- A ausencia de eventos e uma limitacao de cobertura da captura: o probe atual ja registra os KIDX e seus contextos nos callsites relevantes, mas as execucoes nao exercitaram ThingTypes com essas referencias durante a janela. Isso nao prova que o runtime rejeite ou ignore os sentinel.
- Auditoria reproduzivel: `Saidas/pxg_kidx_sentinel_runtime_coverage_audit_20261225.md`.
- Proximo passo: obter uma renderizacao real de um ThingType que use uma das chaves (Item ThingType 100 para KIDX 2) e correlacionar contexto, resolver, fallback, reader/offset e buffer. Se a UI nao acionar esses recursos, investigar o caminho nativo de carregamento/registro. Nao alterar KIDX nem produzir sprites sinteticos.
- Nenhum arquivo de producao SPR/DAT foi alterado.

### 2026-12-25 — correcao critica: KIDX offset 4 depende do namespace

- **A interpretacao anterior de 45 entradas como sentinel/offset KDAT invalido estava errada para 44 indices.** A varredura original decodificou corretamente 45 DWORDs para offset relativo 4, mas comparou todos com o manifesto KDAT sem separar a tabela low-KIDX da tabela high-KIDX/SPR.
- O conjunto contem exatamente 1 low-KIDX (KIDX 2) e 44 high-KIDX. O cruzamento dos 44 high com `Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv` encontrou 44/44 `MATCH`: cada chave aponta para ordinal 0 de um shard SPR diferente (shards 1..44), com seek offset 0x4, offset fisico 0xEB, payload offset 0xC e delta 223. Sao referencias validas ao primeiro registro de cada shard, nao sentinels invalidos.
- Os seis usos encontrados nos CSVs parser (cinco chaves distintas, KIDX 58042 repetido) sao todos high-KIDX validos. O KIDX 195849 pertence ao shard 27, ordinal 0, dimensoes 32x32 e registro externo de 1.204 bytes.
- **KIDX 2 e o unico caso low-KIDX ainda anomalo neste conjunto:** offset relativo 4 no KDAT aponta para o campo Adler-32 do cabecalho externo, nao tem segmento KDAT e nao aparece no mapa SPR. Seu comportamento runtime continua sem captura.
- Reanalise do snapshot `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl`: o arquivo contem apenas batches 0..53 de 696 previstos (6.912 objetos de 89.055 selecionados), portanto e parcial. Nesse prefixo, Item ThingType 100 referencia KIDX 2 (reference_index 1, A/B=0/0) e Item ThingType 4285 referencia KIDX 195849 (reference_index 10, A/B=14/14). O Item 4285 tem vetor completo de 32 referencias, dimensoes 2x2, layers 2, pattern 2x1x8 e phases 1.
- O parser crosswalk confirma Item 4285 na sequencia 4186, intervalo KDAT [172780,173103), objeto/segmento 81, record 81, `unique_full_containment` e `crosswalk_verified=true`. Isso liga o ThingType nativo 4285 a um intervalo KDAT verificado, sem provar OldClientId/NewServerId.
- Os cinco logs runtime auditados nao contem nenhum dos 45 KIDX. Isso continua sendo ausencia de amostragem, nao prova de falha. Para KIDX 2, priorizar Item ThingType 100; Item 4285/KIDX 195849 e alvo high SPR adicional para validar a captura.
- Auditoria corrigida: `Saidas/pxg_kidx_offset4_shared_sentinel_audit_20261225.md`. Cobertura runtime corrigida: `Saidas/pxg_kidx_sentinel_runtime_coverage_audit_20261225.md`. A interpretacao anterior de 45 sentinels fica formalmente supersedida por esta secao.
- Nenhum arquivo de producao SPR/DAT foi alterado.

### 2026-12-25 — resolucao do native sprite ID do primeiro registro do shard 27

- A validacao global registra 195.820 registros SPR nos shards 0..26. Pela formula do mapa nativo, o ordinal 0 do shard 27 tem native sprite ID **195821**.
- Portanto KIDX 195849 resolve para shard 27 / ordinal 0 / native sprite ID 195821, dimensoes 32x32. O KIDX e o native sprite ID nao sao o mesmo numero.
- O ThingType Item 4285 tem essa referencia em reference_index 10, A/B=14/14. A ligacao e entre ThingType nativo e frame SPR; nao estabelece OldClientId/NewServerId do item.
- Detalhe reproduzivel adicionado a `Saidas/pxg_kidx_offset4_shared_sentinel_audit_20261225.md`.

### 2026-12-25 — repeticao dos dois usos nativos no snapshot attempt2

- A segunda captura `pxg_getthingtypes_frame_snapshot_20261224_attempt2.jsonl` tambem foi analisada. Ela contem apenas 49/696 batches (6.272/89.055 objetos), mas repete os mesmos dois casos: Item 100/KIDX 2 e Item 4285/KIDX 195849, com os mesmos reference_index e A/B.
- As duas capturas nativas confirmam esses dois usos no prefixo coletado. Ambas sao parciais; nao inferir que os outros 43 indices nao sejam usados por ThingTypes ainda nao capturados.
- Resultado adicionado a `Saidas/pxg_kidx_offset4_shared_sentinel_audit_20261225.md`.

### 2026-12-25 — scanner nativo filtrado para 45 KIDX de offset 4

- `pxg_capture_thingtypes_getter.py` ganhou a opcao `--frame-reference-kidx-filter`, desativada por padrao. Quando ativada, o probe ainda percorre os vetores nativos das quatro categorias e examina as referencias completas de cada ThingType selecionado, mas emite somente objetos que contem uma das 45 chaves auditadas.
- O evento final `thingtype_frame_reference_snapshot_complete` agora informa `kidx_filter_enabled`, `matched_object_count` e `filtered_object_count`; cada lote emitido inclui `scanned_object_count` e `matched_object_count`. Lotes vazios nao sao emitidos, mas seus indices originais sao preservados nos lotes seguintes. A ausencia do evento final significa captura incompleta.
- `run_pxg_thingtype_snapshot.ps1` ganhou `-KidxFilterOnly`, que executa o scan com limite de 5.000.000 referencias e mantem o hook do resolver. O modo nao chama o construtor de crosswalk estrito porque a saida filtrada e intencionalmente parcial.
- Comando proposto para a proxima coleta: `powershell -ExecutionPolicy Bypass -File .\\run_pxg_thingtype_snapshot.ps1 -KidxFilterOnly -DurationSeconds 600 -OutputPath "Saidas\\pxg_offset4_kidx_filtered_scan_20261225.jsonl"`.
- Documentacao atualizada em `Saidas/pxg_native_thingtype_frame_snapshot_tool_20261224.md`.
- Limite: o filtro reduz fortemente o volume emitido, mas ainda examina os vetores de todos os objetos selecionados. Ele nao transforma um scan sem evento final em evidencia de ausencia. Nenhum arquivo de producao SPR/DAT foi alterado.

### 2026-12-25 — analisador e runner para o scan filtrado

- Novo `pxg_analyze_kidx_filtered_thingtype_scan.py`: lê o JSONL filtrado, extrai cada ocorrência por categoria/ThingType ID/reference_index/A/B, salva CSV de matches e eventos do resolver, e calcula as chaves ausentes.
- O analisador so retorna `PASS` se houver evento final, filtro habilitado e cobertura integral sem objetos omitidos, erros, truncamentos ou referencias omitidas. Sem evento final, ou com qualquer limite excedido, retorna `INCOMPLETE`, preservando os hits parciais e sem declarar ausencias.
- `run_pxg_thingtype_snapshot.ps1 -KidxFilterOnly` agora executa o self-test do analisador, coleta, analisa automaticamente e imprime PASS/INCOMPLETE, chaves ausentes e quantidade de matches. A pasta de analise usa o nome do JSONL mais o sufixo `_analysis`.
- Documentacao ampliada em `Saidas/pxg_native_thingtype_frame_snapshot_tool_20261224.md`.
- Self-test local reproduzivel: `py pxg_analyze_kidx_filtered_thingtype_scan.py --self-test`. A validacao CI correspondente foi concluida com sucesso nos runs `51829196713` e `51829266826`; ambos executaram o self-test do analisador filtrado, e o run mais recente tambem validou a sintaxe do agente Frida gerado.
- Nenhum arquivo de producao SPR/DAT foi alterado.

- O workflow `.github/workflows/pxg-python-syntax.yml` executa o self-test do novo analisador e valida a sintaxe Node do agente Frida gerado com o filtro ativado, alem das variantes anteriores. O run `51829266826` terminou com `success`; os passos `Run filtered KIDX ThingType scan analyzer self-test` e `Validate Frida frame snapshot agent JavaScript syntax` passaram. Isso valida testes/sintaxe, nao uma captura real do processo PXG.

### 2026-12-25 — reconciliacao final da tabela global de skip sizes

- A classificacao intermediaria de `0x2851B0` como arvore por ThingType e as notas subsequentes de que os pares ainda nao haviam sido capturados ficam **supersedidas** pelas evidencias runtime ja versionadas em `Saidas/pxg_global_skip_map_capture.jsonl`.
- A rotina `0x2851B0` popula a arvore global do `g_things`. A captura confirma receiver igual ao ponteiro global, 67 pares U16, 67 nos apos a insercao, contagem declarada 67, sem truncamento/erro e correspondencia exata entre fluxo serializado e arvore. A tabela ocupa 270 bytes e comeca no cursor 14 do reader.
- Semantica confirmada: cada chave e um attribute/case ID; o valor e skip size. Valores diferentes de `0xFFFF` pulam esse numero fixo de bytes; `0xFFFF` significa ler um U16 com o tamanho e pular o payload.
- Cruzamento com os 120 casos que compartilham o handler generico: 22 tem regra explicita na tabela; 98 nao tem entrada e seguem o ramo de zero bytes de pre-skip. As outras 45 chaves da tabela encaminham para handlers de switch diferentes. Nao sintetizar entradas ausentes.
- Artefatos canonicos: `Saidas/pxg_global_skip_map_entries_20261225.csv`, `Saidas/pxg_global_skip_map_generic_cases_20261225.csv`, `Saidas/pxg_global_skip_map_analysis_20261225.json`, `Saidas/pxg_global_skip_map_runtime_recovery_20261225.md` e `Saidas/pxg_global_skip_map_dispatch_crossref_20261225.md`.
- Para novas capturas, usar o probe ja existente `pxg_capture_global_skip_map.py`; o probe duplicado criado nesta continuacao foi removido. Nao repetir captura de inicializacao comum: ela ja confirmou `loadDat`.
- Proxima investigacao: `loadDatExtra` so e chamado pelo startup LuaJIT quando `gameutil.isDevServer()` retorna true. A segunda captura nao entrou nesse metodo; isso e consistente com uma sessao comum, mas o retorno do predicado nao foi observado diretamente. Investigar a chamada/predicado ou obter ambiente dev antes de pedir outra captura. Mesmo quando chamado, nao assumir que cria uma segunda tabela global.
- A recuperacao dos 67 pares e especifica para o build/dados capturados. Ainda falta converter atributos PXG para o modelo Redemption 10.98 e validar o DAT final. Nenhum arquivo de producao SPR/DAT foi alterado.


### 2026-12-25 — auditoria da captura KIDX filtrada e confirmacao do vetor nativo do Item 100

- A captura versionada `Saidas/pxg_offset4_kidx_filtered_scan_20261225.jsonl` foi inspecionada diretamente. Ela tem 60 registros JSONL e **nao** contem `thingtype_frame_reference_snapshot_complete`; portanto e parcial e nao pode ser classificada como PASS.
- O evento de inicio declara 89.055 objetos selecionados e 696 batches previstos. Somente o batch 0 foi gravado: 128 objetos examinados, um objeto correspondente. Os outros 695 batches nao estao presentes. Ausencia de KIDX nesse arquivo nao significa ausencia no conjunto completo.
- Achado positivo: o batch 0 contem Item ThingType 100 (categoria 0), com vetor nativo completo de 16 referencias: KIDX 1..16 em ordem, todos A=0/B=0. Assim, KIDX 2 e reference_index 1 (zero-based). Metadados capturados: frame 1x1, layers 4, pattern 4x1x1, phases 1.
- O evento `ready` confirma `resolver_hook_installed=true`; ha contextos UIItem e fallback seeks validos para outros ThingTypes. Entretanto, o arquivo nao contem evento runtime para KIDX 2 nem contexto UIItem valido para Item ThingType 100. Logo, ainda nao sabemos se KIDX 2 e cache hit, special case, fallback rejeitado ou retorno vazio.
- Auditoria reproduzivel: `Saidas/pxg_offset4_kidx_filtered_scan_capture_audit_20261225.md`.
- Proximos passos: repetir o scan filtrado com novo nome de saida ate obter o evento final e PASS; em paralelo, capturar uma acao UI que realmente renderize Item ThingType 100, exigindo contexto category 0 / ThingType 100 / reference_index 1 / KIDX 2 ate o resultado do resolver e eventual fallback/seek.
- Nenhum arquivo de producao DAT/SPR foi alterado.


### 2026-12-25 — retry da captura KIDX filtrada: novas associacoes nativas

- Inspecionada a captura versionada `Saidas/pxg_offset4_kidx_filtered_scan_20261225_retry.jsonl`: 178 linhas JSONL, snapshot start com 89.055 objetos e 696 batches previstos; apenas cinco batches com matches foram emitidos (indices 0, 32, 71, 85 e 98). Nao existe `thingtype_frame_reference_snapshot_complete`, portanto continua INCOMPLETE. Os batches sao emitidos apenas quando ha matches; indices nao contiguos, isoladamente, nao significam que os demais foram pulados. O arquivo nao prova que a varredura chegou ao final.
- Nova confirmacao: ThingTypes Item 100 e 12650 compartilham exatamente o vetor nativo KIDX 1..16, indices 0..15, A=0/B=0. KIDX 2 e reference_index 1 nos dois.
- Nova associacao: ThingTypes Item 4285 e 9270 compartilham a sequencia KIDX 195839..195870 (32 referencias). KIDX 195849 e reference_index 10, A=14/B=14, em ambos. Isso prova vetor compartilhado, nao identidade semantica dos itens.
- ThingType Item 10988 possui uma referencia: KIDX 11515, reference_index 0, A=5/B=2.
- Resolver: 43 fallback entries, 43 seeks, 43 context-result events e 39 result events. Nenhum evento de resolver para KIDX 2 e nenhum contexto runtime para ThingType 100/12650. Portanto, a questao runtime de KIDX 2 continua aberta.
- Auditoria detalhada: `Saidas/pxg_offset4_kidx_filtered_scan_retry_audit_20261225.md`.
- Proximo passo prioritario: provocar renderizacao UI real do ThingType 100 ou 12650 com o probe ativo, para capturar o KIDX 2 no resolver. A varredura global so deve ser declarada completa com evento final e analyzer PASS.


## 2026-12-25 — resolver-only UIItem capture (KIDX 2 follow-up)

A resolver-only capture was committed at `Saidas/pxg_kidx2_uiitem_resolver_only_20261225.jsonl` and audited in `Saidas/pxg_kidx2_uiitem_resolver_only_audit_20261225.md`.

The 2,948-line JSONL confirms the resolver hook installed and recorded 800 fallback entries, 800 fallback seeks, 726 ThingType-context resolver results, and 618 general resolver results. UIItem renderer contexts were observed, proving the reduced capture mode is active without the expensive 89,055-object frame-reference scan.

No event in this capture referenced KIDX 2, ThingType 100, or ThingType 12650. This is a non-observation only: it does not establish that the key or target ThingTypes are invalid. The next runtime attempt must deliberately render the actual item corresponding to ThingType 100 or 12650 while retaining resolver-only mode. Do not repeat the mass snapshot for this question.


### 2026-12-25 — layout do cache KIDX por categoria

- Nova leitura do disassembly PE64 de `0x29D2F0` confirma que o resolver calcula um slot por argumento 6 (campo relacionado a categoria no contrato de cache miss), com stride exato de `0x38` bytes: `this + category_index * 56`.
- Dentro do slot, o par em `+0x60/+0x68` relativo ao objeto manager e usado como bucket-array pointer / bucket count. O resolver calcula `KIDX % bucket_count` e seleciona o bucket.
- Os nos sao encadeados: proximo ponteiro em `+0`, chave KIDX U32 em `+8`; no cache hit, o vetor de recursos do no fica em `+0x10/+0x18` e o argumento 5 seleciona o elemento.
- O slot tambem possui campos em `+0x70/+0x78` usados em um guard/ramo alternativo; os nomes/semantica exatos ainda nao foram estabelecidos.
- Implicacao: KIDX 2 pode ser servido por cache hit sem seek para KDAT offset 4, caso exista um no para a categoria/slot correspondente. Ainda nao sabemos se esse no existe, qual categoria/selector e usado para Item ThingType 100, nem qual recurso o vetor retorna.
- Os CSVs de call xrefs do artifact `17833129622` nao mostram chamada direta para RVA `0x29D2F0`; uma invocacao indireta/virtual e possivel, mas nao provada. O artifact nao contem o PE original nem uma disassembly completa de todos os writers, portanto nao foi localizado construtor, allocator ou rotina de insercao do cache.
- Relatorio detalhado: `Saidas/pxg_kidx_resolver_cache_layout_audit_20261225.md`.
- Nao confundir o hash cache category-indexed com a arvore ordered-tree de `g_things`. Nenhum arquivo de producao DAT/SPR foi alterado.


### 2026-12-25 — auditoria do candidato 0x261070 e descarte como cache writer

- Inspecionado o artifact PE mais recente, workflow run `51849813885`, artifact `17873838862`, incluindo os relatorios expandidos dos pais do frame consumer.
- A funcao PE64 `0x261070–0x2613F9` tem 905 bytes e inicializa uma estrutura extensa em RBX, incluindo campos `+0x858..+0xAE6`, depois chama helpers de cleanup. Isso e compativel com inicializacao de um objeto de composicao/renderizacao, mas nao permite atribuir uma classe C++.
- O relatorio de callers diretos nao encontrou caller PE64 para `0x261070`. O scan PE32 nao e conclusivo para ausencia, pois a rotina de callers diretos nao cobre PE32.
- Os campos inicializados em `0x261070` nao provam escrita nos slots do cache KIDX por categoria (`+0x60/+0x68`, stride `0x38`). Portanto, `0x261070` nao deve ser rotulada como construtor do cache.
- Continua sem identificacao comprovada o construtor, allocator ou inserter do hash cache consumido por `0x29D2F0`. Tambem nao ha xref de chamada direta exportada para `0x29D2F0`; dispatch indireto/virtual e apenas possibilidade.
- Relatorio: `Saidas/pxg_kidx_cache_writer_false_lead_audit_20261225.md`.
- Sem nova evidencia runtime de KIDX 2 e sem nova associacao ThingType->SPR. Nenhum arquivo de producao DAT/SPR ou crosswalk foi alterado.


### 2026-12-25 — identificacao RTTI do caminho de frame consumer como UIOutfit

- O artifact PE atual (workflow run `51849813885`, artifact `17873838862`) permite identificar o proprietario virtual de `0x25FD80`: vtable RVA `0x1219A20`, RTTI `PASS`, nome demangled `UIOutfit`.
- O metodo esta no slot 4 da vtable e cobre `0x25FD80–0x261065` (4.837 bytes). A mesma vtable/slot aparece no relatorio de classes UIWidget e no candidato de inicializador CRT.
- Isso identifica a cadeia `0x25FD80 -> 0x25FB50 / 0x25E900 -> 0x25C9A0 -> 0x28DC40 -> 0x29D2F0` como um consumidor de KIDX usado por UIOutfit/outfit composition. Os calls a `0x25E900` dentro do metodo ocorrem em `0x26082E` e `0x260FAF`.
- Consequencia: nao usar esse caminho como prova de renderizacao de Item ThingType 100/KIDX 2. E uma trilha de outfit; precisamos identificar separadamente um consumidor da categoria Item ou provar os argumentos de categoria em um caminho compartilhado.
- O scan PE64 nao encontrou caller direto para `0x25FD80`, o que e compativel com dispatch virtual via vtable, mas o ponto runtime de dispatch ainda nao foi identificado.
- Relatorio: `Saidas/pxg_uioutfit_kidx_consumer_path_audit_20261225.md`.
- Nenhum evento runtime novo de KIDX 2, nenhuma nova associacao ThingType->SPR e nenhuma alteracao em dados de producao.


### 2026-12-25 — segundo caminho para o frame consumer: argumento de categoria vindo de objeto

- A auditoria do artifact PE64 `51849813885` / `17873838862` identificou um segundo caller direto de `0x28DC40`: funcao `0x0CBCE0–0x0CC8E5`, callsite `0x0CC3EC`. E separado do caminho RTTI-confirmado de UIOutfit.
- No callsite, RDX recebe o retorno de uma chamada virtual em `[vtable+0xC0]`; R8D recebe o DWORD em `[obj+0x2C]`; R9D recebe byte `[obj+0x65]`; os argumentos stack 5 e 6 recebem bytes `[obj+0x66]` e `[obj+0x67]`, respectivamente. O downstream consumer encaminha os argumentos 5/6 para as posicoes de selector e category-related do resolver.
- Antes da chamada virtual, o codigo compara o ponteiro em `[vtable+0xB8]` com RVA `0xB576C0`; se igual, chama o metodo em `[vtable+0xC0]`. A classe/vtable e a semantica dos campos ainda nao foram identificadas.
- Isso e um candidato separado para investigar um consumidor nao-UIOutfit, mas nao prova que seja Item, nem que o byte `+0x67` tenha valor 0. O caller direto de `0x0CBCE0` nao foi encontrado no scan PE64; dispatch indireto/virtual continua possivel.
- Relatorio: `Saidas/pxg_secondary_frame_consumer_0cbce0_argument_audit_20261225.md`.
- Proxima etapa estatica: identificar a classe/vtable do objeto usado em `0x0CC3A7` e a origem do objeto local em `[rsp+0xA0]`. A prova runtime desejada continua sendo ThingType Item 100 / reference 1 / KIDX 2 com category/selector observados.
- Nenhum evento runtime novo de KIDX 2 e nenhuma alteracao em dados de producao.


### 2026-12-25 — RTTI identifica segundo consumidor KIDX como UIHtml

- A funcao PE64 `0x0CBCE0–0x0CC8E5`, anteriormente descrita apenas como um caller nao identificado, pertence a classe `UIHtml`: vtable RVA `0x1218080`, RTTI `PASS`, nome demangled `UIHtml`, metodo no slot 78.
- O relatorio `uiwidget_derived_method_resolver_calls.json` liga independentemente o metodo UIHtml ao callsite `0x0CC3EC` de `0x28DC40`; `native_endpoint_caller_vtable_rtti.json` confirma RTTI e slot 78.
- Fluxo exato: o metodo UIHtml cria/obtem um objeto local em `[rsp+0xA0]`; verifica se o slot 23 do vtable desse objeto (offset `+0xB8`) aponta para RVA `0xB576C0`; se sim, chama slot 24 (`+0xC0`) com EDX=0. O retorno nao nulo em RAX e passado em RDX para `0x28DC40`.
- O frame consumer recebe R8D = DWORD do objeto `+0x2C`, R9D = byte `+0x65`, argumento stack 5 = byte `+0x66`, argumento stack 6 = byte `+0x67`, argumento stack 7 = zero. O byte `+0x67` e o argumento relacionado a categoria no caminho downstream, mas seu valor/semantica nao foram observados.
- Cuidado: RTTI UIHtml identifica o caller, nao o tipo do objeto local nested em `[rsp+0xA0]`. O alvo do slot 23 no vtable UIHtml e RVA `0x12A7B0`, diferente de `0xB576C0`; nao confundir os dois vtables.
- Os helpers que criam/populam o objeto local sao chamados em `0x0CC36C` (RVA `0x33A270`) e `0x0CC37E` (RVA `0x33F150`), mas seus corpos nao estao presentes como relatorios de funcao independentes no artifact atual.
- Relatorio: `Saidas/pxg_uihtml_kidx_consumer_rtti_audit_20261225.md`.
- Isso confirma um consumidor KIDX usado por UIHtml, separado de UIOutfit; nao prova categoria Item, runtime KIDX 2, nem associacao ThingType->SPR. Nenhum arquivo de producao DAT/SPR foi alterado.


### 2026-12-25 — contrato dos helpers do objeto interno de UIHtml

- No metodo RTTI-confirmado de `UIHtml` (`0x0CBCE0–0x0CC8E5`), o objeto local em `[rsp+0xA0]` e preparado por duas chamadas consecutivas: `0x33A270` recebe RCX = endereco do slot local e EDX = DWORD de `[rsp+0x80]`; `0x33F150` recebe RCX = ponteiro do objeto e EDX = word de `[rsp+0x58]` (valor 1 no caminho observado).
- Em seguida, o metodo consulta o vtable do objeto, compara slot 23 (`+0xB8`) com RVA `0xB576C0` e, se corresponder, chama slot 24 (`+0xC0`) com EDX=0. O retorno nao nulo e passado em RDX para `0x28DC40`.
- No frame-consumer call, R8D vem do DWORD `[obj+0x2C]`; R9D do byte `[obj+0x65]`; argumento 5 do byte `[obj+0x66]`; argumento 6 do byte `[obj+0x67]`; argumento 7 e zero. O ultimo continua category-related, sem semantica/valor confirmado.
- O scanner `pxg_scan_native_pe_loader_xrefs.py` foi ampliado para exportar disassembly e direct callers de `0x33A270` e `0x33F150` como `uihtml_nested_object_helper_*.json`. O workflow agora inclui esses arquivos no artifact.
- Commits: scanner `a30f06e`; workflow `ebac8c0`; contrato/callsite `b2ffb41`.
- Workflow run `51860971727` estava em andamento na verificacao; ainda nao declarar os novos relatorios disponiveis ou CI concluida.
- Relatorio: `Saidas/pxg_uihtml_nested_object_helper_call_contract_20261225.md`.
- Limite: o contrato no callsite nao nomeia o tipo do objeto nem a semantica dos campos. Nenhuma prova runtime de KIDX 2, Item 100 ou ThingType->SPR foi obtida; nenhum dado de producao foi alterado.


### 2026-12-25 — disassembly dos helpers do objeto interno UIHtml

- Artifact `17878850399` (workflow run `51860979413`) confirmou `0x33A270–0x33A684` como helper que solicita alocacao de `0x6A` bytes, chama `0x33A110` com o ponteiro alocado, guarda o ponteiro no slot de saida e invoca o virtual `vtable+0x28` com o EDX original.
- O helper compara `[vtable+0x30]` com o endereco RVA `0xB57790` e testa DWORD em `object+0x61`; se o estado e zero, segue um caminho de inicializacao mais longo. A classe e semantica do campo ainda nao foram identificadas.
- `0x33F150` e somente um thunk de 5 bytes que salta para `0x33F060`; portanto o destino real precisa ser analisado.
- No callsite UIHtml, o primeiro argumento EDX de `0x33A270` e zero; o segundo helper recebe EDX=1. Depois, UIHtml verifica `vtable+0xB8` contra `0xB576C0` e chama `vtable+0xC0`. Os enderecos `0xB57790` e `0xB576C0` pertencem a verificacoes diferentes e nao devem ser confundidos.
- Scanner ampliado para emitir disassembly/callers de `0x33A110` e `0x33F060`, mais RTTI vtables contendo `0xB576C0`. Commits scanner `e9f5ba8`, workflow `743554e`, relatorio `89c3724`.
- Runs `51867273856` e `51867281018` estavam queued na verificacao; novos artifacts ainda nao inspecionados.
- Relatorio: `Saidas/pxg_uihtml_nested_object_helper_disassembly_20261225.md`.
- Limite: sem classe RTTI confirmada, sem semantica para os campos +0x2C/+0x65/+0x66/+0x67, sem prova runtime de KIDX2 ou mapeamento ThingType->SPR.


### 2026-12-25 — assinatura de dois slots do vtable UIHtml

- Correcao de endereco RIP-relative: a LEA em `0x33A2B8` calcula RVA `0xB57790` (nao `0xB57797`). Esse e o alvo comparado com `[vtable+0x30]`, slot 6.
- A LEA em UIHtml calcula `0xB576C0`, comparado com `[vtable+0xB8]`, slot 23.
- O artifact CRT initializer existente tem uma tabela de ponteiros contigua em `.rdata` a partir de RVA `0x1217520`: slot 6 (RVA `0x1217550`) aponta para `0xB57790`; slot 23 (RVA `0x12175D8`) aponta para `0xB576C0`. A dupla coincidencia e uma evidencia estatica forte de que essa tabela e o vtable do objeto alocado em `0x33A270`; nome RTTI ainda depende da validacao automatizada.
- Scanner agora testa explicitamente a assinatura dupla (slot 6 = `0xB57790`, slot 23 = `0xB576C0`) e exporta `uihtml_nested_object_vtable_dual_slot_matches.json`.
- Commits scanner `2600a8f`, workflow `917f0f6`; runs pendentes/nao inspecionados.
- Relatorio atualizado: `Saidas/pxg_uihtml_nested_object_helper_disassembly_20261225.md`.


### 2026-12-26 — RTTI confirma objeto interno de UIHtml como Item

- O artifact PE64 do workflow [51867433541](https://github.com/SmiteBoost/pokesprdat/actions/runs/51867433541), artifact `17881255708`, confirma por RTTI que o objeto alocado pelo caminho UIHtml e da classe `Item`: vtable RVA `0x1217520`, typeinfo RVA `0x117C4F0`, nome mangled `4Item`.
- A vtable satisfaz simultaneamente as duas assinaturas usadas pelo codigo: slot 6 -> `0xB57790` (checado em `0x33A270`) e slot 23 -> `0xB576C0` (checado pelo caminho UIHtml e por `0x33F060`). Isso transforma a antiga correlacao de ponteiros em identificacao RTTI positiva.
- `0x33A270` aloca `0x6A` bytes, chama o construtor `0x33A110`, guarda o objeto no slot local e chama o virtual em vtable+`0x28`. O construtor instala a vtable Item, zera campos `+0x50/+0x58/+0x60` e inicializa o word `+0x68` com `0x00FF`; calcula valores em `+0x59` e `+0x5D` cuja semantica ainda nao foi nomeada.
- O thunk `0x33F150` leva a `0x33F060`. No caminho UIHtml, EDX=1: o helper percorre registros de 10 bytes apontados por Item+`0x50`, limitados pelo byte Item+`0x58`, comparando `record+9` com `0x25`. Se nao encontrar, pode consultar Item+`0x69` e chamar virtualmente slots 23/24 do objeto interno. O codigo `0x25` ainda nao tem semantica confirmada.
- Isso confirma a classe do objeto, mas nao prova que ele seja um ThingType nativo do DAT nem que o codigo `0x25` seja uma referencia SPR/KIDX. Os campos UIHtml `+0x2C/+0x65/+0x66/+0x67` ainda precisam de rastreamento de escrita. KIDX 2 e ThingType 100 continuam sem resultado runtime.
- Relatorio completo: [UIHtml nested Item RTTI and helper field audit](pxg_uihtml_item_rtti_and_helper_field_audit_20261226.md).
- Nenhum arquivo de producao DAT/SPR foi alterado.


### 2026-12-26 — propriedade dinamica Item 0x25

- Artifact PE64 do workflow [51870949793](https://github.com/SmiteBoost/pokesprdat/actions/runs/51870949793), artifact `17882603049`, confirma que `0x25` e uma chave do container generico de propriedades do objeto Item, nao um KIDX/ordinal SPR direto.
- O container fica em Item+`0x50`, com quantidade em Item+`0x58` e stride de 10 bytes. Cada registro guarda payload de 8 bytes, byte de estado/ownership em +8 e chave em +9.
- Setter `0x339EE0`: procura a chave em record+9; ao encontrar, grava um double de XMM2 em record+0 e marca record+8=1. Ao inserir, expande o container, copia registros, grava o double, estado e chave. `0x33F060` converte o argumento inteiro para double e usa a chave `0x25`.
- Depois da atualizacao, `0x33F060` chama `0x33E0E0` com EDX=0x25. Esse dispatcher implementa uma jump table para chaves `0x25..0x53`; a primeira entrada (caso 0x25) chama `0x296E90` e `0x276DD0`. A semantica de dominio desse caso ainda nao esta identificada.
- `0x33A7B0` nao executa operacao para chave 0x25: seu filtro aceita somente 0x39/0x3A. O caminho de copia Item em `0x33DE70` copia profundamente o container de registros, confirmando que e uma colecao de propriedades do objeto.
- Proxima trilha estatica: disassemblar `0x296E90`, `0x276DD0` e `0x33D9E0` para nomear o efeito do caso 0x25. Nao inferir relacao com graficos/KIDX ate achar consumidor comprovado.
- Relatorio: [UIHtml Item property 0x25 audit](pxg_uihtml_item_property_25_audit_20261226.md).
- Nenhum evento runtime novo de KIDX 2; nenhum arquivo de producao DAT/SPR alterado.


## 2026-12-26 — UIHtml Item property 0x25: wrappers resolved, implementation targets queued

- Native PE workflow run `51875573668` completed successfully at commit `494c93ff93ff4c8c63234bc885ed1165a4ac2b90`; artifact `17884461344` was inspected.
- The UIHtml Item dispatcher `0x33E0E0` calls `0x296E90` and `0x276DD0` in the property-code 0x25 branch. The first is a 16-byte tail-call wrapper: it passes `RCX+0x1C` as RDX, loads a global pointer into RCX, then jumps to RVA `0x315910`. The second checks bit 2 of byte `[global+0x26C]`; when clear it returns, and when set it tail-jumps to RVA `0x276BA0`.
- Thus, neither wrapper contains the substantive behavior. The actual targets are now added to the explicit-function scanner list in commit `ed4a97fa670aa887cde8f821e5801219031dec20`; the automatically triggered native PE workflow must complete before interpreting those bodies.
- This is still the RTTI-identified UIHtml `Item` object/property bag. No evidence yet links property 0x25 to a ThingType, KIDX, KDAT, SPR ID, or the native frame consumer. Do not treat it as a sprite reference.


## 2026-12-26 — Low-KIDX recursive sprite reachability export

- Python workflow run `51880216297` completed successfully (all executed self-tests passed); artifact `17885341584` (`pxg-low-kidx-candidate-sprite-reachability`) was inspected.
- Export summary: 91 root KDAT objects, 847 low-KIDX edges, 3,039 recursive-object edges, 1,295 unique combined edges; 1,188 reachable objects have direct sprite references; 75 roots have direct sprite references and 29 have transitive candidate sprite references. CSV contains 3,146 direct and 9,775 transitive candidate rows.
- The root ThingType ranges represented in this export start at ThingType 110/386 and do not include ThingType 100 or 12650. Therefore this artifact does not resolve the anomalous KIDX2 reference for ThingType 100/12650.
- Critical limitation from the artifact itself: transitive rows are candidate joins only. Parser-observed low-KIDX edges do not prove recursive renderer expansion, A/B semantics, or final DAT ordering. Do not promote these candidates directly into production SPR/DAT.


## 2026-12-26 — UIHtml Item property 0x25 resolves to spatial-grid operations

- Native PE workflow [51880216310](https://github.com/SmiteBoost/pokesprdat/actions/runs/51880216310) completed successfully; all 14 scanner/self-test stages and the PE64/PE32 scan passed. Artifact `17885563908` was inspected.
- The real target `0x315910` is a coordinate-keyed hash lookup: it reads a three-DWORD key, partitions X/Y into 32-unit cells (shift by 5), hashes into 0x38-byte table slots, and searches collision chains. Its caller census contains 77 PE64 callsites, including independent coordinate/grid consumers.
- Target `0x276BA0` converts floating-point positions to integer grid coordinates, iterates positions, and calls `0x315910` at RVA `0x276CEC`. Its only direct caller in the current scan is `0x280340`, which gates the call on global flag bit 2 at `[global+0x26C]`.
- This resolves the two wrappers from the Item property-0x25 dispatcher to a spatial/map-grid path. The inspected bodies contain no KIDX lookup, KDAT seek, SPR ordinal lookup, zlib decode, or native ThingType frame-consumer call. Do not interpret property key 0x25 as a sprite/KIDX reference.
- Plausible but not yet proven: the property update registers or refreshes a coordinate-associated grid entry. Exact coordinate semantics, stored value, and user-visible behavior remain unknown.
- Detailed evidence: [UIHtml Item property 0x25 spatial-grid audit](pxg_uihtml_item_property_25_spatial_grid_audit_20261226.md).
- Next: inspect `0x276A50`, identify writers/inserters for the table consumed by `0x315910`, and trace reads/writes of the nested Item coordinate fields +0x1C..+0x27. Keep this spatial-grid path separate from the native KIDX resource cache.
- No runtime hooks/captures were used; no production DAT/SPR files were modified.


## 2026-12-26 — Spatial-grid collection helper clarified

- Workflow [51883443143](https://github.com/SmiteBoost/pokesprdat/actions/runs/51883443143) completed successfully; artifact `17887062891` inspected.
- Explicit disassembly of `0x276A50` shows pointer-vector management, not coordinate hashing: it acquires a candidate object reference, appends it to a resized pointer array tracked by count `[object+0x3A]` and backing pointer `[object+0x3C]`, transfers existing entries, releases old references/storage, and dispatches a notification/update through `0x318510` with `object+0x64` and flag 1.
- Its PE64 direct caller census contains one caller: `0x276BA0`, at RVA `0x276BFD`. Therefore `0x276A50` is a collection helper used by the spatial-grid traversal, not a separate coordinate lookup.
- The spatial-grid interpretation remains based on `0x315910` (coordinate-keyed hash lookup) and `0x276BA0` (float/integer grid traversal calling that lookup). The object type stored in the vector and notification semantics remain unknown.
- Detailed correction appended to [spatial-grid audit](pxg_uihtml_item_property_25_spatial_grid_audit_20261226.md).
- Scanner now includes `0x318510`; commit `f65cbc0e6b0cb1abfe46cf56336fe35dbc30b372`. Workflow [51886048722](https://github.com/SmiteBoost/pokesprdat/actions/runs/51886048722) was queued at last check; inspect its result before interpreting `0x318510`.
- This branch still does not resolve ThingType 100 / KIDX 2 or produce a new ThingType-to-SPR mapping.


## 2026-12-26 — UIHtml property 0x25 grid update branches decoded (workflow #206)

- Native PE workflow [51894340997](https://github.com/SmiteBoost/pokesprdat/actions/runs/51894340997) completed successfully; artifact `17892590356` was inspected at commit `6740748a039571578db01eb36e219ae983e9c80b`.
- Dispatcher `0x2E56C0` selects `0x2E5430` or `0x2E5120` based on global flag bit 2 at `[global+0x26E]`.
- `0x2E5430` derives a grid key from the supplied coordinate triple, reads extent bytes from object+`0x74` and object+`0x75`, computes a multi-cell coverage rectangle, iterates the covered cells, and sets byte `+0x3C` on the corresponding grid slots. This supports a multi-cell grid coverage/update interpretation; exact units and flag semantics remain unknown.
- `0x2E5120` validates the third coordinate component (maximum 15), computes a cell index, and compares/updates a three-byte per-cell record in a grid slot. On change it marks slot flags `+0x3C` and `+0x3D`. The three record bytes and their high-level meaning remain unidentified.
- `0x274C60` is a nine-byte predicate returning true exactly when the U16 at object+`0x1C` is zero. Its caller iterates object pointers and skips entries for which the predicate is true; objects passing it proceed through processing using fields +`0x64` and +`0x68`. The semantic name of +`0x1C` is unknown.
- Together with the prior `0x315910` coordinate hash lookup and `0x276BA0` coordinate traversal, this confirms the UIHtml Item property-`0x25` branch is a spatial/grid-state path. The inspected code has no KIDX lookup, KDAT seek, SPR ordinal lookup, zlib decode, or ThingType frame-consumer call. Do not use this branch to infer sprite references.
- Detailed instruction-level evidence: [UIHtml Item property 0x25 spatial-grid audit](pxg_uihtml_item_property_25_spatial_grid_audit_20261226.md).
- No runtime hooks/captures were used; no production DAT/SPR files were modified.
- Priority returns to the main blocker: identify how the native KIDX resolver cache is populated and how the Item-category consumer maps ThingType references to actual SPR data. The grid branch can be paused unless its metadata becomes relevant.


## 2026-12-26 — UIItem renderer provides direct ThingType-to-KIDX resolver path

- Reinspection of the PE64 artifact from workflow [51894340997](https://github.com/SmiteBoost/pokesprdat/actions/runs/51894340997), artifact `17892590356`, found the RTTI-confirmed `UIItem` vtable slot-4 method at `0x26F220`, which calls helper `0x294F90`, then the ThingType renderer `0x292540`.
- The renderer reads the native ThingType layout: category byte at `+0x1C`, category-local ID at `+0x20`, dimensions/pattern/phase fields in `+0x70..+0x80`, and frame-reference vector bounds at `+0xB0/+0xB8`.
- It makes direct calls to the KIDX resolver `0x29D2F0` at callsites `0x293158` and `0x29364C`, and calls native blitter `0x23E870` at `0x2931FC`. This is the concrete UIItem rendering path to prioritize over the unrelated UIHtml property-0x25 spatial-grid branch.
- At both resolver callsites, R8D is loaded from the current 12-byte frame-reference entry's first DWORD (candidate KIDX); stack argument 5 is loaded from ThingType+`0x20` (category-local ID); stack argument 6 is loaded from the category byte at ThingType+`0x1C`. RCX is an output/local context pointer. RDX is loaded from RIP-relative global RVA `0x1178970` at both callsites; R9 is loaded from ThingType+`0xA0`. These register/stack assignments are directly visible in the disassembly. The semantic role of R9 and the precise resolver argument names still need confirmation.
- The renderer's blitter call and the subsequent use of resolver output make this a real composition path; this does not yet prove the specific KIDX 2 runtime result for ThingType 100.
- Scanner commit `5285036c6df60f8935a99d544100c051410e8db1` adds a PE64 RIP-relative xref scan for global RVA `0x1178970` and explicit exports for `0x292540` / `0x28DC40`. Workflow artifact inclusion was added in commit `da8809d3452059337dd49d7a6db90dd9e3e8e473`.
- Workflow [51897667014](https://github.com/SmiteBoost/pokesprdat/actions/runs/51897667014) (run #209) was queued at the time of this entry. Its output is required to identify code that reads/writes/initializes the global manager/context pointer at `0x1178970`.
- Next: inspect every xref to `0x1178970`, identify its initializer/writer and object layout, then trace cache population. Keep the UIItem renderer as the main route for validating category Item / ThingType 100 / KIDX 2. No runtime hooks/captures were used and no production DAT/SPR data was modified.


## 2026-12-26 — global 0x1178970 xrefs identify resource-loader candidate (workflow #209)

- Native PE workflow [51897667014](https://github.com/SmiteBoost/pokesprdat/actions/runs/51897667014) completed successfully; artifact `17893670405` was inspected.
- The PE64 xref export contains 12 references to global RVA `0x1178970` across six functions.
- Function `0x287470` is the strongest new cache/resource-loader candidate: at `0x2882A9` it reads a U32 at global-object+8 and compares it with a parsed U16 version; nearby error text includes "sprite version %d is different". At `0x28844E` it passes the same global object to KIDX fallback `0x29C9F0`. At `0x2884C9` it computes a category-indexed slot using `category * 0x38 + 0x60` and replaces three pointer fields in a returned structure. Exact type and ownership remain unknown.
- Function `0x28A7B0` traverses a linked collection at global-object+0x70 and releases referenced objects, consistent with cleanup/teardown. `0x3AF590` also clears fields +0xD8..+0xE8 after calling cleanup functions. Neither establishes the global object's constructor.
- UIItem renderer `0x292540` and consumer `0x28DC40` independently pass the same global object to resolver `0x29D2F0`. This ties the global context to the render/resource-resolution path.
- The global object's initialization, the exact category-cache layout, and whether `0x287470` populates the precise cache searched by `0x29D2F0` remain unproven. No runtime result for ThingType 100 / KIDX 2 was obtained.
- Next: inspect direct callers and full control flow of `0x287470`; disassemble helper `0x287030` and the helper called at `0x2884E8`; trace writes/initialization of global RVA `0x1178970`; keep the unrelated spatial-grid branch paused.
- Detailed report: [global 0x1178970 / UIItem KIDX audit](pxg_uiitem_kidx_global_1178970_audit_20261226.md).
- No runtime capture was performed and no production DAT/SPR data was modified.


## ThingType loader populates the resolver's category cache (2026-12-26)

Workflow [#210](https://github.com/SmiteBoost/pokesprdat/actions/runs/51900388003) confirms that loader `0x287470` inserts a 32-bit key into the category-indexed hash map at `global + category*0x38 + 0x60`, using helper `0xECBE50`. That helper creates/finds nodes with key at +8 and a dynamic-vector value at +0x10/+0x18/+0x20. This matches the bucket and node layout used by resolver `0x29D2F0`; thus the cache's loader-side population path is now identified.

The same loader calls ThingType parser `0x28ECD0` at `0x288239`, passing the ThingType object, ID, category, reader/context and a version/value. Before inserting into the category map, it computes the map key by calling `0xBA7340` at `0x288000` with RCX=`[rsp+0x110]+0x20`, EDX=`0xFFFFFFFF`; the returned EAX is adjusted by +1 for categories 2 and 3. **The key is not yet semantically identified**; do not label it KIDX or sprite ID before inspecting `0xBA7340`.

Helper `0x287030` is a vector/shared-reference cleanup helper, not a sprite decoder. The parser's ThingType sprite-reference vector remains a distinct 12-byte-record structure at ThingType +0xB0/+0xB8/+0xC0.

Detailed report: [ThingType loader/cache population audit](pxg_thingtype_loader_cache_population_audit_20261226.md). Scanner update commit: [9af0de7](https://github.com/SmiteBoost/pokesprdat/commit/9af0de78f20227fd988f51b048822c77022f68af); report commit: [21080d5](https://github.com/SmiteBoost/pokesprdat/commit/21080d559f3abb198cd1c2ec68d765f8ab281e0a).

Workflow [#211](https://github.com/SmiteBoost/pokesprdat/actions/runs/51903718170) was queued to inspect `0xBA7340`, the ThingType constructor, parser and file loader. At the last check it had passed scanner compilation and all self-tests and was running the native executable scan. No production DAT/SPR bytes were modified.


### Scope correction: cache insertion found in dev-only loadDatExtra path (2026-12-26)

The cache population evidence from workflow #210 must be scoped correctly. Function `0x287470` is registered as `g_things.loadDatExtra`, while ordinary `g_things.loadDat` is `0x28A7B0`. The LuaJIT startup wrapper invokes `loadDatExtra("/assets/things/extra")` only when `gameutil.isDevServer()` is true. The default startup path separately calls `g_sprites.loadSpr("/assets/things/things")` and loads the 45 standard SPR shards.

Thus #210 proves that the development-only extra loader inserts into a category-strided map on global `0x1178970`, whose geometry matches the resolver's lookup table. It does **not** prove that this auxiliary path populates the normal cache entries for the default 45-shard resource set. The default `g_sprites.loadSpr` callback and its cache population path remain the priority target. Do not call the key from `0xBA7340` a KIDX or sprite ID until its body and callers are analyzed.

The full report now includes this qualification: [ThingType loader/cache population audit](pxg_thingtype_loader_cache_population_audit_20261226.md). Correction commit: [d7012b2](https://github.com/SmiteBoost/pokesprdat/commit/d7012b29550a56084faff6bd7e6f1190714c4e3e). No production DAT/SPR bytes were modified.

### KIDX 2 renderer null-resource branch identified (2026-12-26)

Workflow #210 artifact `17894632271` also contains the complete native UIItem ThingType renderer at `0x292540`. At the first resolver callsite `0x293158`, the renderer tests the output pointer at `[rsp+0xC0]`; a null result branches to `0x2935A0`, updates frame bounds and continues at `0x293238`, bypassing the blitter call at `0x2931FC`. At the second resolver callsite `0x29364C`, a null result in `[rsp+0x100]` branches to `0x293718`, which clears/cleans the temporary pointer and returns to the render loop without composing that reference.

This makes a missing/null low-KIDX resource a viable, non-fatal rendering case. KIDX 2 is the only absent low-KIDX object pointer; if it reaches the generic KDAT fallback at relative offset 4, the decoded payload length 616,437,736 exceeds the native 0xFFFFFF size guard and the fallback cannot produce an image. Combined with the renderer's explicit null branches, the best current hypothesis is that Item 100's KIDX 2 slot is skipped as an empty/unresolved component.

**Not proven:** whether KIDX 2 actually reaches the fallback in a real render, whether it is intentionally authored as blank, or whether a cache/context-specific entry exists. Keep the raw KIDX 2 tuple and order. Do not synthesize a sprite or convert this hypothesis to production behavior yet.

Detailed report: [KIDX 2 null-resource render-path audit](pxg_kidx2_null_resource_render_path_audit_20261226.md). Report commit: [ccdd767](https://github.com/SmiteBoost/pokesprdat/commit/ccdd767a5f567cf405a42dee628520ff6fe57b1e). No production DAT/SPR bytes were modified.
### Resolver cache lookup contract: category + ThingType ID + KIDX (2026-12-26)

A reinspection of the frame-consumer and resolver callsites establishes the exact roles of the resolver arguments. `0x28DC40` passes the selected frame KIDX in `R8D`, ThingType ID from `[ThingType+0x20]` as stack arg `[rsp+0x20]`, category from `[ThingType+0x1C]` as stack arg `[rsp+0x28]` (confirmed at the second callsite), the global SpriteManager context in `RDX`, and `[ThingType+0xA0]` in `R9`.

Inside `0x29D2F0`, category selects the table at `global + category*0x38 + 0x60`; the ThingType ID is the hash key compared against node `+8`; the node's vector is at `+0x10..+0x18`; and KIDX is a 1-based element selector (`KIDX-1`) within that vector. On a miss/out-of-range selection the resolver calls fallback `0x29C9F0` with the manager, KIDX, ThingType key/category and context.

This corrects the earlier shorthand that a cache hit is simply keyed by KIDX. The optional cache is keyed by **ThingType ID + category**, with a KIDX-indexed value vector. This is important for KIDX2: the raw `things.kidx` offset 4 is not the hash key checked by `0x29D2F0`; a per-ThingType cache entry may resolve `(Item, ThingType 100, KIDX 2)` before the global SPR fallback is consulted. The actual KIDX2 result remains unobserved.

Detailed evidence added to [KIDX 2 null-resource render-path audit](pxg_kidx2_null_resource_render_path_audit_20261226.md). Report commit: [763122b](https://github.com/SmiteBoost/pokesprdat/commit/763122b9afddbc9f7e2eec9effc12e21433c4699).
### Read-only live probe for Item 100 / KIDX 2 cache state (2026-12-26)

Added `pxg_probe_item100_kidx2_live_cache.py`. It attaches to a running `pxgme.exe`, reads the global SpriteManager pointer at RVA `0x1178970`, then snapshots:

- the category-Item (`0`) cache table and exact ThingType ID (`100`) hash/list lookup, using the resolver's actual mode flag at category-base `+0x78`;
- the ThingType's cached KIDX vector and slot 2 pointer (vector index 1);
- the global normalized KIDX-to-SPR mapping vector at manager `+0x10`, including entries KIDX 1..16 and high-KIDX 145360;
- the stream vector at manager `+0x28`, including whether each selected shard stream pointer is non-null.

The probe calls no game/native function, installs no hooks, writes no process memory, and detaches immediately after the snapshot. It is designed to run after the resource load completes; it does not require Item 100 to be placed in inventory or rendered in a UI widget.

Run from the local repository root while `pxgme.exe` is open:

```powershell
py .\pxg_probe_item100_kidx2_live_cache.py --process pxgme.exe
```

Default output: `Saidas/pxg_item100_kidx2_live_cache_probe_20261226.json`. The JSON records whether `(category=Item, ThingType=100)` exists in the resolver cache, the KIDX vector count and slot 2 pointer, plus KIDX 2's normalized `(shard, outer_record_header_offset)` if present. It also checks that KIDX 145360 matches the independent offline mapping (shard 13, header offset `0x1562998`) so a bad manager/vector offset is detected rather than misreported as a KIDX2 discovery.

Validation: run [#464](https://github.com/SmiteBoost/pokesprdat/actions/runs/51907720965) passed `py_compile` for the probe and `node --check` for its generated Frida agent; the full syntax workflow was still running its broader repository audits at the last check. Latest probe code commit: [f5bd380](https://github.com/SmiteBoost/pokesprdat/commit/f5bd3802829fa286509d4f7b7b55340e1f8144d3).

No runtime snapshot has been collected yet. Do not infer KIDX2 cache presence or its fallback mapping from static data alone; the probe's live JSON is the next evidence needed. No production DAT/SPR bytes were modified.
### Mixed-namespace export confirms two KIDX2 low-object references (2026-12-26)

Workflow [#461](https://github.com/SmiteBoost/pokesprdat/actions/runs/51907465026), artifact `17896635484`, generated the additive mixed-namespace KDAT export: 24,964 accepted groups, 65,680 tuples, 6,089 low-object edges, 59,591 high-SPR references, 3,433 low-only groups, 21,194 high-only groups and 337 mixed groups.

The export reports exactly two low references whose target segment is absent; both target KIDX/object index 2. They are:

- group 4054, source object 263, group index 31, 4x4 pattern, 16 references, KIDX2 at reference index 1, A/B=0/0;
- group 24961, source object 2965, group index 12, 3x3 pattern, 9 references, KIDX2 at reference index 1, A/B=3/3.

Both groups are low-only, so there is no high SPR-parent reference in either group. A separate object-to-ClientID candidate crosswalk suggests source object 263 -> candidate Item ID 7614 and object 2965 -> candidate Item ID 2085; both are `candidate_join` with `object_to_thingtype_identity_proven=0`, so these identities are not confirmed.

This makes KIDX2 a repeated unresolved tuple in two structurally accepted KDAT groups, not simply an unused raw pointer. The different A/B values and the renderer's explicit null-resource branches keep the empty/unresolved-component hypothesis plausible, but not proven. Preserve both tuples and do not synthesize a segment.

Detailed update: [KIDX2 null-resource render-path audit](pxg_kidx2_null_resource_render_path_audit_20261226.md). Report commit: [2067f70](https://github.com/SmiteBoost/pokesprdat/commit/2067f7049f75010760229b178801b90517ad92fe). No production DAT/SPR bytes were modified.
### Live Item 100 resolver input 2 maps to a valid SPR record (2026-12-26)

Read-only snapshot `Saidas/pxg_item100_kidx2_live_cache_probe_20261226.json` returned `status=PASS` from running `pxgme.exe` after resource loading. For category Item (`0`), ThingType ID `100`, the per-ThingType cache uses the linked-list path; its category list head is null and no node for ThingType 100 exists. Resolver disassembly `0x29D600..0x29D676` confirms that a null linked-list result reaches fallback `0x29C9F0`.

The same snapshot shows 294,858 normalized global mapping entries and 45 loaded SPR streams. Resolver input ID `2` maps to shard `0`, outer header offset decimal `1156` (`0x484`). `Saidas/pxg_shard0_spr_record_index.csv` confirms `0x484` is outer record ordinal `1`, 32x32, compressed payload 829 bytes. Resolver IDs 1..16 in the snapshot match the first 16 record-header offsets in shard 0 exactly.

The original probe's control check for 145360 was incorrectly compared to raw KIDX-table row 145360 (header `0x1562998`). That is not the matching ID domain. Native Sprite ID 145360 has an exact captured shard-13 record at ordinal 2097/header `0x156F4A9`; the live resolver mapping at input ID 145360 matches shard 13 / `0x156F4A9`. This confirms the live vector is a normalized native Sprite ID -> outer SPR parent map, not a direct copy of raw `things.kidx` pointer-table rows.

**Corrected Item 100 conclusion:** on the observed client state, resolver input 2 takes the global fallback route and maps to a valid 32x32 outer SPR parent (shard 0, ordinal 1). Do not synthesize an empty/null sprite for this reference. The raw KDAT pointer-map row indexed 2 still independently decodes to offset 4 and has no KDAT object segment, but that separate structural anomaly does not control this SpriteManager fallback result.

The probe does not itself invoke the renderer or capture its final pixel buffer; the fallback route is inferred from the exact disassembly branch plus the live cache and mapping snapshot. The two other accepted KDAT groups containing low reference 2 still need their own confirmed ThingType/cache context before extrapolation.

Detailed audit: [Item 100 / resolver input 2 live-resolution audit](pxg_item100_kidx2_live_resolution_20261226.md). The older null-resource report now includes a superseding correction. Report commit `2ac955b`; correction commit `7789e0e`. Probe namespace correction commit: `6a1dc29`. No production DAT/SPR bytes were modified.

### KIDX2 groups 4054 and 24961 crosswalk update (2026-12-26)

The mixed namespace export (artifact `17896635484`, run `51907720965`) identifies two additional accepted low-only groups with a KIDX2 reference:

- group 4054: source KDAT object 263, group index 31, marker offset 825, 1x1, layers 1, patterns 4x4x1, 16 references;
- group 24961: source KDAT object 2965, group index 12, marker offset 1888, 1x1, layers 1, patterns 3x3x1, 9 references.

An ordered tuple join against the 6,911 complete ThingType rows in artifact `17896113724` found an exact match for group 4054 to Item ThingType 100: all 16 tuples are KIDX 1..16 with A/B=0/0; after the independently validated native-to-DAT field permutation, all pattern fields also match. This is exact signature evidence in the partial snapshot, not proof that source object 263 is owned by Item 100 or Item 7614.

Group 24961 has zero exact ordered-vector matches in the 6,911-row partial snapshot. Its nine tuples are `(1,3,3),(2,3,3),(3,4,3),(4,3,3),(0,0,0),(5,4,3),(6,3,3),(7,3,3),(8,4,3)`. Numeric candidate Item ThingType IDs 2085, 2965, 263 and 4054 each have different one-reference native vectors in that snapshot. The object 2965 → OldClientId 2965 → NewServerId 2085 join remains unproven and the lack of a match does not disprove it, because group 24961 may be nested metadata rather than a top-level frame group.

Important: the older `pxg_kdat_frame_group_manifest_multi_20261222.csv` is a different scanner output and omits group 4054. Its previous `NO_EXACT_MATCH` results cannot be used to reject the new mixed-export group signature.

Next step: execute the all-ThingType KIDX2 filtered getter scan using:
`powershell -ExecutionPolicy Bypass -File .\\run_pxg_thingtype_snapshot.ps1 -KidxFilterOnly -DurationSeconds 600 -OutputPath "Saidas\\pxg_kidx2_full_native_scan_20261226.jsonl"`
Then commit the raw JSONL and generated `_analysis` directory. The filter includes KIDX2 and retains each matching ThingType's complete reference vector. Only a final completion event with complete inventory scan permits a meaningful negative conclusion.

Detailed report: `Saidas/pxg_kidx2_group4054_group24961_crosswalk_20261226.md`. No production DAT/SPR bytes were modified.
