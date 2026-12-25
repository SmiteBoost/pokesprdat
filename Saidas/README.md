# Saidas — evidence and generated outputs

This is the canonical location for PXG reverse-engineering evidence. The existing tree is intentionally kept stable because multiple sessions, scripts and workflows may reference historical paths.

## Content classes

- **Raw captures:** Frida JSONL, call stacks, disassembly dumps, native memory captures and resource snapshots. Treat these as immutable.
- **Derived data:** CSV/JSON inventories, crosswalks, histograms, manifests and validation summaries. Each should identify its source capture and generating script.
- **Reports:** Markdown findings with evidence, confidence, limitations, reproduction commands and next action.
- **Build artifacts:** partial/final SPR or DAT candidates plus independent validation output. Structural validity alone does not make an artifact final.

## Current navigation

1. [Rolling reverse-engineering status](REVERSE_ENGINEERING_STATUS.md)
2. [Continuation handoff](CONTINUATION_HANDOFF_20261224.md)
3. [Final SPR/DAT blockers and execution plan](FINAL_DAT_SPR_BLOCKERS_AND_EXECUTION_PLAN_20261223.md)
4. [Native ThingType parser arguments and InputMessage cursor](pxg_thingtype_parser_input_cursor_20261223.md)
5. [Expanded native KDAT direct-reader candidate scan](pxg_kdat_direct_reader_expanded_case_scan_20261223.md)
6. [Repository structure and migration policy](../docs/REPOSITORY_STRUCTURE.md)
7. [Project evidence index](../docs/PROJECT_INDEX.md)
8. [Low/high KIDX namespace audit](pxg_parser_group_kidx_namespace_audit_20261223.md)
9. [Recursive low-KIDX object graph](pxg_low_kidx_object_graph_audit_20261223.md)
10. [Candidate sprite reachability through low-KIDX objects](pxg_low_kidx_candidate_sprite_reachability_20261223.md)
11. [Native KIDX namespace constant scan](pxg_native_kidx_namespace_constant_scan_20261223.md)
12. [Native ThingType frame-reference consumer investigation](pxg_native_thingtype_vector_consumer_investigation_20261224.md)
13. [Native frame-buffer zero initialization audit](pxg_native_frame_buffer_zero_init_audit_20261224.md)
14. [Parser capture repeatability and KDAT crosswalk audit](pxg_parser_capture_repeatability_audit_20261224.md)
15. [Native A/B-composed partial frame SPR build](pxg_native_frame_spr_build_20261224.md)
16. [Native ThingType frame-reference capture guide](pxg_native_thingtype_frame_reference_capture_20261224.md)
17. [Native ThingType frame sprite builder](../pxg_build_native_kdat_frame_sprites.py)
18. [Deduplicated native A/B-composed frame SPR build](pxg_native_frame_spr_dedup_build_20261224.md)
19. [Native common KIDX image resolver audit](pxg_native_kidx_common_image_resolver_audit_20261224.md)
20. [Current continuation handoff](CONTINUATION_HANDOFF_20261224.md)
21. [Full native ThingType frame-reference snapshot tool](pxg_native_thingtype_frame_snapshot_tool_20261224.md)
22. [Live getThingTypes Frida capture probe](../pxg_capture_thingtypes_getter.py)
23. [ThingType frame snapshot candidate builder](../pxg_build_thingtype_frame_reference_candidates.py)
24. [One-command live ThingType snapshot runner](../run_pxg_thingtype_snapshot.ps1)
25. [Filtered KIDX ThingType scan analyzer](../pxg_analyze_kidx_filtered_thingtype_scan.py)
26. [Shared KIDX offset-4 audit and namespace correction](pxg_kidx_offset4_shared_sentinel_audit_20261225.md)
27. [Native ThingType filtered snapshot capture guide](pxg_native_thingtype_frame_snapshot_tool_20261224.md)
28. [Focused KIDX 2 runtime analyzer](pxg_kidx2_runtime_capture_analyzer_20261225.md)
29. [KIDX 2 runtime analyzer source](../pxg_analyze_kidx2_runtime_capture.py)
30. [KDAT record 2 and Item 109 boundary correction](pxg_kdat_record2_item100_108_layout_audit_20261225.md)
31. [KIDX 2 nested KDAT group usage audit](pxg_kidx2_nested_group_usage_audit_20261225.md)
32. [KIDX 2 runtime capture hook-collision audit](pxg_kidx2_capture_hook_collision_audit_20261225.md)
33. [KIDX resolver capture preflight hardening](pxg_kidx2_capture_preflight_hardening_20261225.md)

## Rules for new files

- Use the prefix pxg_ and a descriptive subject; add YYYYMMDD to dated reports and datasets.
- New raw captures should go under captures/<topic>/<attempt>/ when a workflow is ready to use that layout.
- New normalized datasets should go under data/<topic>/; new reports under reports/; new candidate builds under builds/<target>/<build-id>/.
- Do not move legacy files until every script, workflow, documentation link and parallel session reference has been audited.
- Do not delete or replace raw evidence as a cleanup operation. Preserve original bytes and create derived files separately.
- Record input hashes, command line, tool version, output hashes and validation result for generated artifacts.