# PXG project index

This index points to the current evidence rather than duplicating every report.

## Source of truth
- [End-to-end roadmap to final SPR + DAT](../Saidas/ROADMAP_TO_FINAL_SPR_DAT_20261223.md)
- [Remaining final SPR/DAT blockers and execution plan](../Saidas/FINAL_DAT_SPR_BLOCKERS_AND_EXECUTION_PLAN_20261223.md)

- [Rolling reverse-engineering status](../Saidas/REVERSE_ENGINEERING_STATUS.md)
- [Parallel-work continuation handoff](../Saidas/CONTINUATION_HANDOFF_20261224.md)
- [Repository structure and migration rules](REPOSITORY_STRUCTURE.md)

## Historical working log

- [update.txt — chronological session log](../update.txt). Read in full on 2026-12-23; use it for historical reasoning only. The rolling status and dedicated audit reports supersede intermediate hypotheses and counts in the log.

## Native ThingType and categories
- [Final SPR/DAT blocker roadmap](../Saidas/FINAL_DAT_SPR_BLOCKERS_AND_EXECUTION_PLAN_20261223.md)

- [Native parser RTTI / 21 vtable holder types](../Saidas/pxg_native_parser_itanium_rtti_audit_20261223.md)
- [ThingType parser ABI arguments and InputMessage cursor offsets](../Saidas/pxg_thingtype_parser_input_cursor_20261223.md)
- [Native ThingType case reader fingerprints](../Saidas/pxg_native_thingtype_case_reader_fingerprints_20261223.md)
- [ThingCategory enum IDs](../Saidas/pxg_thing_category_ids_20261223.csv)
- [Client-ID mapping audit](../Saidas/pxg_clientid_mapping_audit_20261223.md)
- [KDAT object ↔ client-ID candidate crosswalk](../Saidas/pxg_kdat_object_clientid_crosswalk_audit_20261223.md)

Native enum values are known: Item=0, Creature=1, Effect=2, Missile=3, Invalid=4. The per-ID category table is not yet proven; do not mistake the enum table for a complete assignment manifest.
- [Runtime category enumeration path and partial SPR artifact evidence](../Saidas/pxg_getthingtypes_category_enumeration_path_20261223.md)
- [Exact native getThingTypes registration site](../Saidas/pxg_getthingtypes_native_registration_audit_20261223.md)
- [Native getThingTypes getter implementation and category vector offsets](../Saidas/pxg_getthingtypes_getter_implementation_20261223.md)
- [First live vector header capture](../Saidas/pxg_getthingtypes_runtime_pointer_inventory_20261223.md)
- [Full runtime pointer-array audit and ID-index hypothesis](../Saidas/pxg_getthingtypes_runtime_pointer_array_audit_20261223.md)


## KDAT structures and attributes

- [Native case ↔ KDAT tag crosswalk](../Saidas/pxg_native_case_to_kdat_tag_crosswalk_20261223.md)
- [Case 144 / MarketData physical-gap audit](../Saidas/pxg_native_parser_itanium_rtti_audit_20261223.md)
- [Case 164 / Animation payload distribution](../Saidas/pxg_kdat_a4_field_distribution_analysis_20261223.md)
- [Cases 103 and 134 zero-payload audit](../Saidas/pxg_kdat_native_zero_payload_case_audit_20261223.md)
- [Direct-reader candidate analysis for cases 100, 128 and 174](../Saidas/pxg_kdat_direct_reader_case_candidate_analysis_20261223.md)
- [KDAT A/B frame-field audit](../Saidas/pxg_kdat_wrapper_prefix_structure_audit_20261223.md)
- [Native parser confirmation of the KIDX/A/B wire tuple and 12-byte in-memory record](../Saidas/pxg_native_thingtype_kidx_ab_reader_20261223.md)

Unknown bytes and fields must remain preserved; candidate tag matches are not automatically production DAT attributes.

## SPR and DAT output pipeline

- [Partial Redemption SPR builder (provisional parent-tile atlas)](../pxg_build_redemption_partial_spr.py)
- [Native A/B-composed, exact-RGBA-deduplicated frame SPR builder](../pxg_build_native_kdat_frame_sprites.py)
- [First native frame SPR build report](../Saidas/pxg_native_frame_spr_build_20261224.md)
- [Deduplicated native frame SPR build report](../Saidas/pxg_native_frame_spr_dedup_build_20261224.md)
- [Native frame-buffer zero initialization audit](../Saidas/pxg_native_frame_buffer_zero_init_audit_20261224.md)
- [Redemption 10.98 DAT writer](../pxg_write_redemption_1098_dat.py)
- [SPR artifact validator](../pxg_validate_redemption_spr_artifact.py)
- [Global SPR ID validator](../pxg_validate_spr_global_ids.py)
- [Native SPR match verifier](../pxg_verify_native_spr_matches.py)

A partial SPR is not a complete output. The latest diagnostic frame bank has 33,347 unique slots covering 55,258 high-KIDX KDAT references; its map is keyed by KDAT group/reference, not final ThingType IDs. The final DAT must reference these reindexed SPR IDs, not KIDX values or native parent IDs.

- [Updated executable and parser capture findings (5,963 calls; nonzero-mode cursor diagnosis)](../Saidas/pxg_updated_exe_parser_capture_findings_20261223.md)
- [Attempt-2 decrypted KDAT stream alignment breakthrough (4,687 parser calls)](../Saidas/pxg_parser_capture_attempt2_decrypted_kdat_alignment_20261223.md)
- [Attempt-2 runtime parser → KDAT interval crosswalk (4,687 rows; 2,336 verified)](../Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv)
- [Attempt-2 parser ranges versus KIDX-derived KDAT offset envelopes](../Saidas/pxg_parser_capture_attempt2_record_envelope_audit_20261223.md)
- [2026-12-24 parser capture repeatability audit](../Saidas/pxg_parser_capture_repeatability_audit_20261224.md)
- [Attempt-2 ThingType frame-group low/high KIDX namespace audit](../Saidas/pxg_parser_group_kidx_namespace_audit_20261223.md)
- [Low-KIDX object-reference tuple audit](../Saidas/pxg_parser_low_kidx_object_reference_audit_20261223.md)
- [Recursive low-KIDX object-reference graph audit](../Saidas/pxg_low_kidx_object_graph_audit_20261223.md)
- [Recursive low-KIDX object graph audit tool](../pxg_audit_low_kidx_object_graph.py)
- [Candidate sprite reachability audit](../Saidas/pxg_low_kidx_candidate_sprite_reachability_20261223.md)
- [Candidate sprite reachability tool](../pxg_audit_low_kidx_candidate_sprite_reachability.py)
- [Corrected 2026-12-23 KDAT sprite-reference exporter](../pxg_export_corrected_kdat_sprite_refs.py)
- [Corrected KDAT physical sprite-reference export audit](../Saidas/pxg_kdat_physical_export_audit_20261223.md)
- [ThingType frame-group KIDX namespace audit tool](../pxg_audit_parser_group_kidx_namespaces.py)
- [Low-KIDX ThingType object reference graph analyzer](../pxg_analyze_parser_group_kidx_graph.py)
- [Reproducible parser/KDAT offset-envelope audit script](../pxg_audit_parser_kdat_offset_envelopes.py)
- [Verified KDAT object → Item ID range summary (91 objects)](../Saidas/pxg_parser_capture_attempt2_kdat_object_item_ranges_20261223.csv)
## Runtime instrumentation

- [Native parser capture correlation experiment](../Saidas/pxg_thingtype_parser_capture_experiment_20261223.md)
- [Confirmed parser ABI and KDAT cursor analysis](../Saidas/pxg_thingtype_parser_input_cursor_20261223.md)

- [ThingType parser Frida capture probe with optional post-store vector hook](../pxg_capture_thingtype_runtime.py)
- [Runtime ThingType vector insertion capture plan](../Saidas/pxg_thingtype_vector_insert_capture_plan_20261223.md)
- [Runtime vector insertion capture analyzer](../pxg_analyze_thingtype_vector_insert_capture.py)
- [Native ThingType parser callers and vector insertion evidence](../Saidas/pxg_native_thingtype_parser_callers_20261223.md)
- [Native ThingType frame-reference consumer investigation](../Saidas/pxg_native_thingtype_vector_consumer_investigation_20261224.md)
- [Native ThingType frame-reference capture guide](../Saidas/pxg_native_thingtype_frame_reference_capture_20261224.md)
- [One-command ThingType parser capture runner](../run_pxg_thingtype_capture.ps1)
- [Live getThingTypes frame snapshot runner](../run_pxg_thingtype_snapshot.ps1)
- [Full ThingType frame snapshot tool report](../Saidas/pxg_native_thingtype_frame_snapshot_tool_20261224.md)
- [ThingType frame snapshot candidate builder](../pxg_build_thingtype_frame_reference_candidates.py)
- [Verified parser crosswalk object-range consistency audit](../Saidas/pxg_parser_crosswalk_object_range_audit_20261223.md)
- [Parser crosswalk object-range audit tool](../pxg_audit_parser_crosswalk_object_ranges.py)
- [Parser capture analyzer with exact KDAT byte-window lookup](../pxg_analyze_thingtype_parser_capture.py)
- [KDAT parser offset-envelope audit and self-test](../pxg_audit_parser_kdat_offset_envelopes.py)
- [Native getThingTypes vector Frida capture probe](../pxg_capture_thingtypes_getter.py)
- [Native getThingTypes pointer-array analyzer](../pxg_analyze_getthingtypes_runtime_capture.py)
- [First runtime vector-header capture and counts](../Saidas/pxg_getthingtypes_runtime_pointer_inventory_20261223.md)
- [Native getThingTypes getter implementation](../Saidas/pxg_getthingtypes_getter_implementation_20261223.md)
- [getThingTypes native getter audit (historical script filename)](../pxg_audit_getthingtypes_binding_target.py)
- [Native getThingTypes implementation report](../Saidas/pxg_getthingtypes_getter_implementation_20261223.md)
- [Native getThingTypes registration evidence](../Saidas/pxg_getthingtypes_native_registration_audit_20261223.md)
- [Native PE loader/xref scanner](../pxg_scan_native_pe_loader_xrefs.py)
- [Revalidated repository pxgme.exe, parser callers and image-size clarification](../Saidas/pxg_native_pxgme_updated_binary_revalidation_20261223.md)
- [Native KIDX namespace-bound constant scan](../Saidas/pxg_native_kidx_namespace_constant_scan_20261223.md)
- [Native common KIDX image resolver audit (no 2967 branch in frame consumer)](../Saidas/pxg_native_kidx_common_image_resolver_audit_20261224.md)
- [Historical KIDX scan size-comparison note (superseded by pxgme revalidation)](../Saidas/pxg_native_kidx_constant_scan_binary_limit_20261223.md)

The Frida probe hooks parser RVA `0x28ECD0`. RCX/EDX/R8B/R9 meanings and InputMessage cursor offsets are statically verified. Attempt-2 runtime capture now correlates all 4,687 parser calls to the decrypted KDAT stream at `cursor + 8`; 2,336 calls have strict KIDX-segment-to-Item-ID mappings. Remaining partial/uncovered intervals are still unresolved.

## Reproduction and CI
- [Successful native ThingType inventory CI run #18](https://github.com/SmiteBoost/pokesprdat/actions/runs/51446908154)
- [Successful native A/B frame SPR build #51635556444](https://github.com/SmiteBoost/pokesprdat/actions/runs/51635556444)
- [Successful deduplicated native frame SPR build #51636560352](https://github.com/SmiteBoost/pokesprdat/actions/runs/51636560352)

- [Python syntax workflow](../.github/workflows/pxg-python-syntax.yml)
- [Native PE workflow](../.github/workflows/pxg-native-pe-xrefs.yml)
- [Partial SPR workflow](../.github/workflows/pxg-build-partial-spr.yml)

Check the current branch head and workflow run status before relying on an artifact; workflow run IDs and output manifests are recorded in the rolling status file. The low-KIDX object graph is structural evidence only; the native frame consumer uses one common image resolver and low-key success still requires runtime capture.

## Runtime ThingType pointer inventory

- [getThingTypes attempt-3 pointer inventory and duplicate-placeholder analysis](../Saidas/pxg_getthingtypes_runtime_attempt3_findings_20261223.md)
- [Runtime pointer-array audit](../Saidas/pxg_getthingtypes_runtime_pointer_array_audit_20261223.md)

## Runtime ThingType ID recovery
- [Generated KDAT → native Item candidate CSV (2,966 rows)](../Saidas/pxg_kdat_native_item_id_candidate_crosswalk_20261223.csv)
- [Generated candidate crosswalk summary](../Saidas/pxg_kdat_native_item_id_candidate_crosswalk_summary_20261223.json)
- [KDAT → native Item ID range-consistency candidate crosswalk](../Saidas/pxg_kdat_native_item_id_candidate_crosswalk_20261223.md)
- [KDAT/native Item candidate crosswalk builder](../pxg_build_kdat_native_item_id_candidate_crosswalk.py)
- [Attempt-4 complete 89,157-slot native vector inventory](../Saidas/pxg_getthingtypes_runtime_attempt4_full_vector_inventory_20261223.md)
- [Reproducible native ID inventory builder](../pxg_build_getthingtypes_id_inventory.py)

- [Attempt-4 runtime ThingType category and numeric ID field discovery](../Saidas/pxg_getthingtypes_runtime_attempt4_id_field_20261223.md)


## Automated native ThingType field validation

- [Attempt-4 sampled category/ID field audit](../Saidas/pxg_getthingtypes_runtime_attempt4_field_audit_20261223.md)
