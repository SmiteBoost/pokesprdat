# Partial ThingType frame snapshot and KDAT metadata-order correction (2026-12-24)

## Source capture

The user committed the interrupted runtime capture at:

- `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl`
- Blob SHA: `a655eb158aa8bae803fed9b7fcb9a086823893ba`
- Size: 8,961,486 bytes
- 90 valid JSONL records; no malformed JSON lines.

The user stopped the PowerShell capture with Ctrl+C while the console showed approximately batch 50/696. Because each received event is flushed immediately, the committed file retained 54 complete batches (indices 0–53), each containing 128 objects: 6,912 unique ThingType pointers and 18,704 frame-reference records. There is no `thingtype_frame_reference_snapshot_complete` event, so this is explicitly a partial snapshot and must not be presented as the full inventory.

The initial inventory event describes 89,157 category slots and 89,055 unique pointers across:
- Item: 70,401 slots
- Creature: 11,421 slots
- Effect: 6,544 slots
- Missile: 791 slots

The first 6,912 unique objects captured are from the Item vector (plus the shared zero-ID sentinel slots). The captured object rows account for 7,011 Item slot references and one shared sentinel slot in each other category. This partial run does not capture ordinary Creature, Effect, or Missile objects.

## Partial snapshot integrity

Across the 6,912 captured object rows:
- 0 object-memory read errors; all captured object-memory samples are 0xC8 bytes.
- 0 frame-reference vector read errors.
- 0 truncated frame-reference vectors.
- 0 five-field pattern-product mismatches.
- 18,704 frame-reference records captured.
- 12,031 distinct KIDX values: 2,139 low-range values (<2967) and 9,892 high-range values.
- 3,783 reference rows use low-range KIDX values, distributed across 1,871 captured objects.
- 32 runtime resolver results were recorded; all were high-range calls with invalid ThingType context. No low-KIDX resolver result was observed. Do not use these resolver events to infer low-key resolution.

The capture is therefore useful for partial native/KDAT matching, but cannot pass the full-snapshot completeness gate.

## Exact native ThingType to KDAT matches

The 6,911 ordinary captured Item slots (excluding the shared placeholder object referenced by Item IDs 0–99 and category ID 0 in Creature/Effect/Missile) all have complete frame vectors. Comparing their ordered KIDX/A/B sequences against the 7,606 rows in `pxg_kdat_frame_group_manifest_multi_20261222.csv` produced 725 exact sequence matches.

A metadata-order discrepancy was found. The KDAT manifest fields are serialized in a cyclic order relative to the native ThingType fields. The empirically validated correspondence is:

| Native ThingType field | KDAT manifest field |
|---|---|
| layers | pattern_x |
| pattern_x | pattern_y |
| pattern_y | pattern_z |
| pattern_z | animation_phases |
| animation_phases | layers |

This mapping was identical for all 725 exact KIDX/A/B sequence matches. Before this correction, the crosswalk compared identically named fields and incorrectly labeled these rows as metadata mismatches.

After applying the corrected field mapping:
- 725 exact KIDX/A/B + metadata matches.
- 491 ThingTypes have exactly one distinct physical group occurrence (identified by object index + reference offset).
- 234 ThingTypes have multiple physical group occurrences and remain ambiguous at the group-occurrence level.
- At the containing KDAT-object level, 499 ThingTypes have one distinct object candidate and 226 have multiple object candidates.
- These distinctions matter because a single KDAT object can contain multiple physical groups with the same KDAT record index; the reference offset must be retained to distinguish them.
- No ambiguous physical-group occurrence should be promoted without additional evidence.

This is direct evidence for the native frame-reference to KDAT group relationship for the 499 unique-group rows. It is not yet a complete category/ID map or final DAT schema.

## Candidate ID caution

The older KDAT candidate-ID crosswalk disagreed with the native ThingType IDs for all 410 of these matched rows where a candidate native item ID was present. Those candidate ID fields are not validated by this experiment and must not override the live native category/ID slots. Keep the exact sequence/group evidence separate from speculative ID candidates.

## Tool correction

Updated `pxg_crosswalk_native_thingtypes_to_kdat_groups.py` to compare the native fields against the empirically observed cyclic KDAT manifest order above. Updated both the synthetic self-test fixture and its real-manifest fixture so the test validates the corrected correspondence. The crosswalk output now also preserves each matched physical group's reference offset in `matched_group_relative_offsets_json`, instead of relying only on the KDAT record index.

The corrected script still:
- Requires complete, non-truncated native reference vectors.
- Requires exact ordered KIDX/A/B sequence equality.
- Requires metadata agreement under the corrected field correspondence before assigning `EXACT_SINGLE_GROUP_MATCH`.
- Keeps duplicate physical groups as ambiguous.
- Does not claim final DAT serialization or low-KIDX resolver semantics.

## Next steps

1. Run the corrected crosswalk self-test and Python syntax checks in CI.
2. Run the corrected crosswalk against this partial capture in a dedicated partial-snapshot mode or offline analysis; do not bypass the full-capture completeness check in the production runner.
3. Preserve this raw capture unchanged.
4. For remaining work, reduce per-run object limits and/or capture batches to separate immutable output files. Do not restart into this same JSONL path.
5. Obtain the remaining Item objects and then ordinary Creature, Effect, and Missile vectors, plus Animation/ThingAnimationTypes metadata, before attempting a full DAT build.


## Shared placeholder exclusion clarification

The native inventory contains one shared placeholder ThingType pointer used by Item IDs 0–99 and ID 0 in each of Creature, Effect, and Missile. The partial capture contains 6,912 unique object bodies but 7,014 category/ID slots. Exactly 6,911 captured object bodies are ordinary Item ThingTypes (IDs 100–7,010); the remaining body is the shared placeholder. The 725 exact KIDX/A/B matches reported above were recomputed after excluding that shared placeholder body, so they correspond to 725 distinct ordinary Item IDs in the captured range (180–6,838). The crosswalk builder already excludes inventory rows marked as shared sentinel; future partial analysis must preserve that behavior.
