# Roadmap to generate the final PXG SPR + DAT

Date: 2026-12-23
Repository: `SmiteBoost/pokesprdat`
Target: a matching `things.spr` + `things.dat` pair loadable by OTClient Redemption 10.98.

## Executive status

The project has recovered most of the container formats and several important mappings, but it has **not** yet produced a semantically correct, matching final pair. There is a structurally valid partial legacy SPR and a reusable DAT writer; the remaining work is primarily semantic reconstruction and runtime validation, not simply writing two files.

### What is already solved or substantially narrowed

- Decryption/transform pipeline for the currently tracked 45 SPR shards and KDAT/KIDX resources is reproducible.
- 45 outer SPR shards contain 294,858 parent image records. The complete KIDX resolver maps 291,937 valid KIDX entries to owning `(shard, ordinal)` parents; 291,298 point inside parent payloads and 639 point into outer headers. No KIDX pointer is outside its parent record.
- The parent-to-native sprite ID formula is validated by 20/20 direct native samples and 16/16 KDAT-linked native capture rows. KIDX aliases are real: multiple KIDX values may point to one outer parent/native sprite ID.
- The complete KIDX resolver is valid for 291,937 KIDX entries. The corrected physical-boundary KDAT export supersedes earlier broader scans: 21,194 accepted group candidates and 55,258 accepted reference rows, with 0 missing KIDX mappings in that corrected export. Preserve KIDX, A and B alongside the resolved parent/native ID. Do not use the superseded 113,646-row count.
- Runtime `getThingTypes` inventory contains 89,157 slots: Item 70,401; Creature 11,421; Effect 6,544; Missile 791. Attempt-4 sampled 75 ordinary objects with category at `object+0x1C` and category-local ID at `object+0x20`, with zero mismatches. 103 slots share one placeholder pointer and must not be serialized as ordinary records.
- KDAT native direct-reader matches include `0x0090` / case 144 (`holder<MarketData>`, opaque label/economic metadata), `0x00A4` / case 164 (`holder<Animation>`, U8, bool-U8, U16; member meanings/units unknown), and zero-payload cases `0x0067` / 103 and `0x0086` / 134 (`holder<bool>`). Case 100 reads U8 and stores `float(U8*0.01)` at ThingType offset `+0x8C`; the native field is strongly identified as opacity, but stock Redemption 10.98 does not consume a serialized opacity byte.
- The Redemption 10.98 DAT writer and structural round-trip validator exist and pass their own golden-fixture self-tests. It requires a normalized, complete, category-correct manifest.
- A partial Redemption SPR exists: signature `0x57BBD603`, 68,906 slots, 64,013 valid RLE records, 4,893 blank slots, and zero structural errors in an independent validator. Its current parent tiling/alignment is provisional, so it is not the final sprite output.

## Latest runtime capture update — decrypted KDAT alignment confirmed (2026-12-23)

The second capture resolves the previous zero-match issue: the analyzer had been pointed at the encrypted container `assets/things/things.kdat`, not the decrypted stream `Saidas/pxg_kdat_decrypted/things.kdat`. All 4,687 captured 256-byte windows match the decrypted file at `cursor + 8`; 4,502 are globally unique and 185 repeat elsewhere but still match at the same cursor-derived offset. Cursor progression is contiguous across all 4,687 calls.

Mapping each parser-consumed interval `[cursor_before+8, cursor_after+8)` against the 2,966-row physical segment manifest yields 2,336 intervals fully contained in one segment, 193 partial overlaps and 2,158 outside currently known segments. The fully contained intervals span 91 KDAT object indices; all 2,336 also have matching post-parse category/ID fields after correcting the category read width to U8. This is the first runtime-backed KDAT object → native Item ID evidence. It covers only Item IDs 100–4,786, not the complete client inventory.

Full report: [attempt-2 decrypted KDAT alignment](pxg_parser_capture_attempt2_decrypted_kdat_alignment_20261223.md). The parser analyzer now defaults to the decrypted KDAT, infers the shared +8 stream offset, and validates the category byte as U8. CI validation of the category-width correction is pending. No complete production DAT manifest or final SPR/DAT pair exists yet.

## Latest KDAT group/graph refinement (2026-12-23)

The attempt-2 parser capture now has two complementary layers of evidence:

- Complete KDAT offset-envelope audit: all 4,687 parser-consumed intervals fall inside exactly one KIDX-derived envelope (4,564) or cross an envelope boundary (123); none fall outside all envelopes. These are KIDX-derived offset envelopes, not independently proven native ThingType record boundaries. Of the 2,158 intervals outside KIDX-derived segments, 909 are before the first KIDX segment in records that do contain segments and 1,229 are in records with no KIDX segment. The 193 partial overlaps split into 90 inside one envelope and 103 crossing boundaries. Keep the 2,336 strict segment mappings unchanged.
- Frame-group namespace scan: 3,080 accepted groups across 4,687 parser intervals: 1,218 low-KIDX-only, 1,840 high-KIDX-only, 22 mixed, and 1,607 with no accepted group. Tuple layout is `u32 KIDX | u16 A | u16 B`. Low KIDX 0..2966 addresses the KDAT object-pointer namespace; high KIDX 2967..294903 addresses SPR parent entries. The capture contains 2,713 low references (2,712 resolve to a segment; the only unresolved value is KIDX 2) and 6,454 high SPR-parent references.
- Recursive low-KIDX candidate graph: 1,697 nodes, 1,696 resolved and one unresolved (KIDX 2), 1,229 unique object edges, no cycles detected, maximum depth 4. The closure contains 23,271 high SPR-parent reference occurrences (17,716 distinct high KIDX values). This is structural candidate evidence only; it does not prove native recursive expansion or final layer ordering.
- Candidate sprite reachability tooling joins high-KIDX sprite-reference rows reachable from the 91 strict Item roots. It remains exploratory until native low-KIDX object expansion and final ThingType/group ownership are proven.

Reports/tools:
- [KDAT offset-envelope audit](pxg_parser_capture_attempt2_record_envelope_audit_20261223.md)
- [Low/high frame-group namespace audit](pxg_parser_group_kidx_namespace_audit_20261223.md)
- [Recursive low-KIDX object graph audit](pxg_low_kidx_object_graph_audit_20261223.md)
- [Candidate sprite reachability audit](pxg_low_kidx_candidate_sprite_reachability_20261223.md)

## Critical path (ordered)

### P0 — Establish a trustworthy KDAT object/group → native ThingType mapping

**Why this blocks DAT:** the DAT writer needs exact category-local ThingType IDs and the record content belonging to each ID. KDAT object index, OldClientId, NewServerId and native ThingType ID are not interchangeable without proof.

Already available:
- Complete native category vectors and a static loader audit proving category-local ID/index iteration for Item, Creature, Effect and Missile in the checked-in executable. Item starts at 100; the other categories start at 1.
- Parser ABI at RVA `0x28ECD0`: RCX destination ThingType, EDX category-local ID, R8B category, R9 InputMessage wrapper; post-parse category U8 and ID U32 checks pass for the attempt-2 capture.
- 2,336 strict runtime KDAT-segment → Item ID mappings across 91 KDAT object indices; all 2,336 post-parse category/ID fields match.
- Low/high KIDX frame-group tuple export and a 1,697-node recursive low-KIDX candidate graph, with cycle detection.
- Candidate KDAT ↔ ClientId crosswalks, explicitly marked as candidates and not production truth.

Still required:
1. Trace the native consumer of low KIDX references. Determine whether it dereferences the KDAT object-pointer namespace recursively, preserves a separate layer/resource relation, or uses another lookup. Confirm behavior with the checked-in native executable and, where possible, the exact updated runtime executable.
2. A/B semantics are now resolved at the native compositor as signed pixel-space destination offsets. Preserve raw values and apply them during frame composition; low-KIDX object expansion and layer ordering remain to be proven.
3. Explain the 193 partial KIDX-segment overlaps and 2,158 intervals outside known KIDX segments. The complete offset-envelope audit narrows these: 909 lie before the first KIDX segment in records that contain segments; 1,229 lie in records with no KIDX segment; 123 parser intervals cross envelope boundaries. Do not promote envelope membership alone to object ownership.
4. Extend parser capture beyond Item IDs 100–4,786 and cover all remaining Item IDs plus Creature, Effect and Missile. Rebuild the crosswalk with strict, category-correct source assignments and explicit unresolved/ambiguous rows.
5. Produce the complete normalized manifest with category, native ID, attributes, frame groups, low/high references, sprite mapping, evidence and confidence. Reject duplicate/conflicting assignments and keep unknown PXG payloads losslessly preserved.

Acceptance: every serialized ThingType has exactly one proven native `(category, id)` assignment and a complete, semantically decoded attribute/frame record; no candidate-only or ambiguous row enters the production manifest.

### P1 — Recover frame composition, tile order and final SPR output

**Why this blocks SPR and DAT:** native parent records are variable-size images whose compressed payloads are inflated by bundled zlib 1.3.1 into width × height × 4 byte buffers. The native KIDX consumer normalizes each KIDX to a `(SPR stream index, outer record header offset)` and returns the full parent image; its interior pointer delta is not a crop coordinate. The native frame compositor then places those full parent images using signed A/B offsets. The current 32x32 bottom-right tiling is only a structural placeholder.

Already available:
- 294,858 outer parent records and the complete KIDX → parent resolver.
- 55,258 accepted KDAT references resolved to native parent/native sprite IDs in the corrected physical-boundary export (supersedes the earlier 113,646-row candidate scan).
- Native decompressor captures and a 500/500 successful decode report.
- Metadata narrowing for unresolved native sprite IDs 137169 and 137172; exact compressed-payload matching remains required for promotion.
- A/B are resolved as signed pixel-space destination offsets (A=X, B=Y) in the native compositor; they are not crop origins. The ThingType-sized destination canvas is composed first, then must be tiled for Redemption.

Still required:
1. Trace the writer/generator of the `-cached-spr` offset cache from the raw on-disk KIDX pointer table. The native cache loader `0x29E2C0` and consumer `0x29C9F0` are now proven: the cache supplies `(U32 stream_index, U32 outer_record_header_offset)` for each KIDX.
2. Cross-validate the offline KIDX resolver against the native `(stream_index, outer_record_header_offset)` cache layout, including all holes and aliases. The consumer selects a whole parent record; the interior pointer delta is not a crop/restart coordinate.
3. Confirm full parent-image pixel layout (channel order, row stride, alpha representation and transparent padding) against native decompression captures. Do not split parent images into final sprites before ThingType frame composition.
4. Implement the proven frame-index formula and phase-fastest order (`patternZ, patternY, patternX, layer, phase`), apply signed A/B destination offsets, and preserve low-KIDX object expansion. Blend mode 4 is identified; byte-exact alpha/channel behavior still needs validation.
5. Build a golden corpus of native ThingType frames with byte-exact parent inputs and composed canvas outputs; include multi-phase, multi-layer, negative-offset and multi-tile examples.
6. Expand to all accepted references and report unresolved/header-pointing cases separately.

Acceptance: each production sprite ID points to exact RGBA pixels and dimensions matching native decode/render evidence; no guessed tiling or alignment remains.

### P2 — Finish KDAT group boundaries, attributes and frame-group grammar

**Why this blocks DAT:** a KDAT physical segment may contain multiple groups, attribute prefixes/suffixes and opaque PXG extensions. An accepted `FF FF` group candidate is not automatically a complete ThingType record or final frame group.

Already available:
- 2,966 physical KDAT object segments.
- Corrected export accepted 21,194 group candidates and 55,258 reference rows under strict segment bounds and KIDX resolution rules.
- Other scans include 7,606 multi-reference groups / 77,931 entries; these are a separate older manifest subset and must not be conflated with the corrected physical export. Earlier totals of 43,321 groups / 113,646 refs are explicitly superseded by the corrected 21,194 / 55,258 counts.
- Known native tag candidates 0x0090, 0x00A4, 0x0067, 0x0086 and 0x0064, with the evidence/limitations described above.

Still required:
1. Identify the exact start/end of each ThingType object and every group within it; explain all bytes between group arrays and object boundaries.
2. Determine which group descriptors are real frame groups versus nested arrays, patterns, layers, phases or extension data.
3. Decode every native attribute that is serialized in the production objects, including payload widths, ordering, optionality and duplicates. Keep unknown tags losslessly in the evidence model; do not map opaque PXG metadata to similarly named Redemption attributes.
4. Trace downstream consumers for native cases 100, 103, 134, 144 and 164 to identify meanings, not merely payload widths.
5. Reconcile the 21,194 accepted physical groups / 55,258 refs with the 7,606 broader multi-reference scan / 77,931 entries; document inclusion/exclusion rules and avoid mixing counts in a production manifest.

Acceptance: a parser can consume every production KDAT segment with exact byte boundaries, no unexplained trailing bytes, and a lossless normalized representation of all groups and attributes.

### P3 — Decode animation and convert to Redemption Animator

**Why this blocks DAT:** case 0x00A4 has an exact U8/bool/U16 payload shape and strong correlation with multi-phase groups, but its semantic fields and units are unknown. Redemption Animator expects a different, explicit structure.

Required:
1. Trace the native handler/consumer for case 164 and identify the three fields' meanings, units, defaults and scope (object, group, phase or animation).
2. Determine how PXG phase order, loop behavior, async behavior, start phase and duration map to Redemption's Animator fields.
3. Validate conversion on native-captured animations with 1, 2 and many phases, including idle/moving/initial creature groups where applicable.
4. Reject or explicitly preserve cases that cannot be represented by the target 10.98 Animator.

Acceptance: all multi-phase production groups serialize to Animator data whose timing and playback match native PXG behavior.

### P4 — Build the final SPR and DAT manifests and artifacts

Required:
1. Produce a normalized manifest with exact native category/ID, ThingType attributes, frame groups, phase/pattern/layer dimensions and resolved sprite references.
2. Generate SPR using exact native-decoded RGBA crops, a stable one-based/native ID mapping, correct blank-slot behavior, and the Redemption U32/RGBA encoding.
3. Generate DAT with contiguous per-category IDs and the exact 10.98 reader contract; no synthetic filler records or candidate-only joins.
4. Check every DAT sprite reference exists in the generated SPR and points to the intended image.
5. Record source hashes, tool versions, commands, output hashes and validation JSON beside each build.

Acceptance: deterministic build from committed inputs produces a matching pair with no missing IDs, missing sprite references, invalid offsets, unexplained bytes or count mismatches.

### P5 — Runtime integration and visual validation

Required:
1. Use a Redemption build with the required RGBA SPR feature enabled (feature 56 / `GameSpritesAlphaChannel`) and matching U32 sprite-ID support.
2. Load the generated pair and validate category counts, IDs, attributes, frame groups and animation metadata.
3. Render a golden scene containing representative items, outfits/creatures, effects, missiles, multi-tile sprites, transparent edges, animation phases and sprites that use non-zero A/B.
4. Compare rendered output against native PXG captures; investigate all differences in crop, pivot, offsets, alpha, palette and timing.
5. Test normal map loading, inventory, outfit preview, effects and animation playback; run a full client smoke test.

Acceptance: no parse errors or missing sprites; golden renders and animation timing match the native client within documented tolerances.

## Current blockers by output

| Output | What exists | What prevents finalization |
|---|---|---|
| SPR | Full parent/shard inventory, KIDX parent resolver, native zlib 1.3.1 inflate path into RGBA buffers, A/B destination-offset semantics, native decode samples and structurally valid partial RLE file | Exact KIDX interior-offset-to-subimage mapping, frame composition/order, final ID coverage and runtime visual validation |
| DAT | Native category/ID inventory, KDAT physical group/reference export, tag audits, reusable 10.98 writer | Proven KDAT→ThingType category/ID crosswalk, exact object/group boundaries, complete attributes/frame groups and animation conversion |
| Matching pair | Independent structural SPR validator and DAT writer self-test | Correct shared sprite-ID namespace, complete manifests, all DAT references present in SPR, Redemption runtime/visual validation |

## CI incident recorded during this work

Workflows #21 and #22 failed at Python compilation because a generated dictionary entry in `pxg_analyze_getthingtypes_runtime_capture.py` contained literal backslash-n characters instead of actual newlines. This was a syntax-only tooling defect, not a failure of the underlying capture or SPR/DAT data. It was corrected in commit `0d2d500031a87c73812ca37698950a729bdf1c9c`; workflow #23 is now running against that fix. Mark the incident resolved only after #23 passes compilation and the sample audit.

## Immediate next actions

1. Confirm the workflow after commit `0d2d500` passes; do not trust the new audit artifact until then.
2. Use the updated parser hook at RVA `0x28ECD0` to capture RCX/EDX/R8B/R9, InputMessage cursor state, bytes at the cursor, and post-return object fields. Entry-time RCX memory must not be treated as the final category/ID because the parser prologue writes those fields after the hook fires.
3. Trace native vector insertion/lookup and parser call sites statically before asking for another user capture. If a runtime capture is required, provide one exact command, expected interaction and required output fields.
4. In parallel, complete the full exact compressed-payload comparison for the unresolved native sprite samples (including 137169 and 137172) and preserve only byte-exact matches.
5. Keep the production manifests blocked until P0 and P1 evidence is sufficient; do not feed the candidate ClientId crosswalk into the DAT writer.

Parser instrumentation evidence: `Saidas/pxg_thingtype_parser_input_cursor_20261223.md`; capture procedure: `Saidas/pxg_thingtype_parser_capture_experiment_20261223.md`.

## Key reports and tools

- `Saidas/pxg_kidx_to_native_sprite_id_resolution_20261223.md`
- `Saidas/pxg_kdat_physical_export_audit_20261223.md`
- `Saidas/pxg_native_case_to_kdat_tag_crosswalk_20261223.md`
- `Saidas/pxg_native_parser_itanium_rtti_audit_20261223.md` (confirms `MarketData`, `Animation`, and `bool` holder types)
- `Saidas/pxg_getthingtypes_runtime_attempt4_full_vector_inventory_20261223.md`
- `Saidas/pxg_getthingtypes_runtime_attempt4_field_audit_20261223.md`
- `Saidas/pxg_thingtype_parser_capture_experiment_20261223.md`
- `Saidas/pxg_redemption_1098_dat_writer_contract_20261223.md`
- `Saidas/pxg_redemption_1098_partial_spr_independent_audit_20261223.md`
- `pxg_capture_thingtype_runtime.py`
- `pxg_analyze_getthingtypes_runtime_capture.py`
- `pxg_export_corrected_kdat_sprite_refs.py`
- `pxg_build_redemption_partial_spr.py`
- `pxg_write_redemption_1098_dat.py`

Do not mark the project complete until all P0–P5 acceptance criteria are met.