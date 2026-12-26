# KIDX 2 nested-group crosswalk: groups 4054 and 24961 (2026-12-26)

## Scope and source artifacts

This audit follows the two remaining accepted low-KIDX groups containing resolver input 2:

- mixed namespace export artifact `pxg-mixed-kdat-namespace-export`, ID `17896635484`, Actions run `51907720965`;
- partial native ThingType frame snapshot artifact `pxg-partial-thingtype-kdat-crosswalk`, ID `17896113724`;
- candidate object/client-ID artifact `pxg-native-thingtype-id-crosswalk`, ID `17896671067`.

The mixed export contains 24,964 accepted groups. Its own `group_manifest.csv`, `kdat_object_edges.csv` and `physical_sprite_refs.csv` are used here. Do not substitute the older `Saidas/pxg_kdat_frame_group_manifest_multi_20261222.csv`: it is a different scanner/export and does not contain the new group 4054 row.

The native partial snapshot contains 6,911 complete ThingType frame vectors. It is not the full native inventory (89,055 unique object pointers).

## Group 4054: exact native vector match

Group manifest row:

| Field | Value |
|---|---:|
| Group ID | 4054 |
| Source KDAT object / record index | 263 |
| Group index inside segment | 31 |
| Marker offset inside object | 825 |
| Frame width × height | 1 × 1 |
| Layers | 1 |
| Pattern X × Y × Z | 4 × 4 × 1 |
| Animation phases | 1 |
| Reference count | 16 |
| Low KDAT object references | 16 |

Ordered group references are exactly:

`(1,0,0), (2,0,0), ..., (16,0,0)`

where each tuple is `(KIDX,A,B)`. KIDX 2 is at zero-based reference index 1. The target object segment for KIDX2 is absent in the raw KDAT object map; the other 15 references have target segments.

The partial native snapshot contains one exact complete vector match in the 6,911 captured ThingTypes:

- Category: Item
- Native ThingType ID: 100
- Native frame dimensions: 1 × 1
- Native raw pattern fields: layers=4, pattern_x=4, pattern_y=1, pattern_z=1, phases=1
- Validated DAT-field permutation: DAT layers=1, pattern_x=4, pattern_y=4, pattern_z=1, phases=1
- Ordered vector: KIDX 1..16, all A/B=0/0

After the validated field permutation, every group descriptor field and all 16 ordered `(KIDX,A,B)` tuples match group 4054 exactly. No other exact vector match to group 4054 appears in the 6,911-row partial native snapshot.

This is positive native-frame signature evidence for group 4054 ↔ Item ThingType 100 in the current sampled set. It does **not** prove that KDAT source object index 263 is owned by Item ThingType 100: the match is by exact full frame signature, and separate groups/objects may share a signature.

## Group 24961: no exact match in the partial native snapshot

Group manifest row:

| Field | Value |
|---|---:|
| Group ID | 24961 |
| Source KDAT object / record index | 2965 |
| Group index inside segment | 12 |
| Marker offset inside object | 1888 |
| Frame width × height | 1 × 1 |
| Layers | 1 |
| Pattern X × Y × Z | 3 × 3 × 1 |
| Animation phases | 1 |
| Reference count | 9 |
| Low KDAT object references | 9 |

The complete ordered sequence is:

`(1,3,3), (2,3,3), (3,4,3), (4,3,3), (0,0,0), (5,4,3), (6,3,3), (7,3,3), (8,4,3)`

KIDX 2 is at reference index 1. The KDAT object map has no target segment for KIDX2. KIDX 0 is present as a separate zero-valued reference and maps to target object index 0; do not collapse KIDX0 and KIDX2 into one missing-target case.

An exact ordered-vector search against all 6,911 complete native ThingType vectors in the partial snapshot returned **zero matches**.

Specific numeric candidates also do not match this group:

- Item ThingType 2085 has one native frame reference `(1816,0,26)`.
- Item ThingType 2965 has one native frame reference `(184206,18,17)`.
- Item ThingType 263 has one native frame reference `(200936,0,0)`.
- Item ThingType 4054 has one native frame reference `(174996,6,0)`.

The crosswalk candidate table separately suggests source object 2965 → OldClientId 2965 → NewServerId 2085. However, `object_to_thingtype_identity_proven=0` and `category_assignment_proven=0`. The failed exact group comparison against native ThingType 2085 does not prove that the candidate mapping itself is false, because group 24961 may be nested metadata rather than that ThingType's top-level frame group. It does mean the group cannot be assigned to ThingType 2085 from the current evidence.

## Interpretation of the two source-object candidates

The candidate translations currently are:

| Source KDAT object | Candidate OldClientId | Candidate NewServerId / Item ID | Identity proven? |
|---:|---:|---:|---|
| 263 | 263 | 7614 | No |
| 2965 | 2965 | 2085 | No |

The exact group 4054 signature match to Item ThingType 100 is not evidence that object 263 equals Item 100 or Item 7614. Likewise, the lack of an exact group 24961 match to the sampled Item 2085 is not a valid identity rejection: the scanner may be seeing nested groups not used as top-level frame vectors.

Keep four dimensions separate: source KDAT object index, native ThingType category/ID, candidate OldClientId/NewServerId, and ordered frame-vector signature.

## Next targeted capture

The partial snapshot has 6,911 native ThingTypes while the known ID inventory has 89,055 unique object pointers. It is insufficient to exclude an exact native vector match for group 24961 elsewhere.

The existing filtered getter runner already scans every native ThingType frame-reference vector and includes KIDX 2 in its fixed target set. Run it in filtered mode to find every full native frame vector containing KIDX2:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_pxg_thingtype_snapshot.ps1 -KidxFilterOnly -DurationSeconds 600 -OutputPath "Saidas\pxg_kidx2_full_native_scan_20261226.jsonl"
```

Start PXG first. After the probe attaches, open or reopen the animation/effect preview list so the native getter runs during capture. The filtered scanner preserves the full frame-reference vector for every matched ThingType and emits a final completion event only after it has scanned its selected inventory. It also records resolver observations while the preview renders.

When the capture is complete, preserve both:
- `Saidas/pxg_kidx2_full_native_scan_20261226.jsonl`
- `Saidas/pxg_kidx2_full_native_scan_20261226_analysis/`

The automatically generated analysis summary must be checked for `status=PASS`, `observed_kidx_count`, `missing_kidx`, and `match_row_count`. Only after the completion event confirms a full scan can absence of KIDX2 be treated as a meaningful negative result. The full-vector hits can then be compared to group 24961 using the same ordered tuple and DAT-field permutation rules as group 4054.

## Current conclusions

1. Group 4054 has an exact complete frame-vector signature match to Item ThingType 100 in the 6,911-row partial native snapshot.
2. Group 24961 has no exact match in that partial snapshot; its full-inventory status remains open.
3. The source-object mappings 263 → 7614 and 2965 → 2085 remain candidates only.
4. Neither occurrence of KIDX2 should be deleted, zeroed, or synthesized as a blank sprite on the basis of the raw KDAT pointer map.
5. No production DAT/SPR bytes were modified.
