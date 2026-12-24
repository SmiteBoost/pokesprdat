# Direct-reader KDAT candidates joined to native ThingTypes

Date: 2026-12-24

## Scope

This follow-up joins the existing fixed-width KDAT gap-tail candidates to the partial native ThingType/KDAT frame-group crosswalk. The join key is the KDAT object index plus the physical group reference offset (refs_absolute_start), then group_index_in_object. It uses exact ordered KIDX/A/B vector matches and retains ambiguous signatures separately.

Inputs:
- Actions artifact pxg-kdat-native-case-attribute-audit, ID 17795568294.
- Actions artifact pxg-partial-thingtype-kdat-crosswalk, ID 17796660152.
- Native frame snapshot: 6,911 object bodies from an inventory of 89,055 slots (7.76%).
- Native crosswalk: 491 EXACT_SINGLE_GROUP_MATCH and 234 AMBIGUOUS_SINGLE_GROUP_MATCH ThingType rows before group expansion.

## Aggregate join

- Native frame groups expanded to physical KDAT gap rows: 417.
- Exact-tail candidate rows joined to native ThingTypes: 171.
- Distinct KDAT object/group pairs: 151.
- Distinct native ThingType IDs: 146.

| Native case | Candidate tag | Exact-tail candidates | Joined rows | KDAT groups | ThingType IDs | Exact | Ambiguous |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 25 | 0x0019 | 402 | 1 | 1 | 1 | 1 | 0 |
| 26 | 0x001A | 764 | 1 | 1 | 1 | 1 | 0 |
| 29 | 0x001D | 1,245 | 23 | 21 | 21 | 4 | 19 |
| 100 | 0x0064 | 246 | 0 | 0 | 0 | 0 | 0 |
| 104 | 0x0068 | 368 | 0 | 0 | 0 | 0 | 0 |
| 164 | 0x00A4 | 1,369 | 135 | 117 | 113 | 74 | 61 |

Other low-volume observations: case 22 / candidate 0x0016 joined one exact group (ThingType 841); cases 0 and 9 also joined, but their tag/width evidence is weak and case 0 is a high-noise control.

## Priority findings

### Case 25 / candidate 0x0019

One exact single-group match joins the candidate record to Item ThingType 4450. The four payload bytes are F6 FF 86 00, interpreted by the native reader fingerprint as two U16 values: 65526 and 134. This is one mapped example only. Case 25's semantic field name and any KDAT tag equivalence remain unproven.

### Case 26 / candidate 0x001A

One exact single-group match joins the candidate record to Item ThingType 1775. Its U16 payload is 8. Native RTTI identifies the case-26 holder type as int, but that storage type alone does not name the property. The 764 exact-tail candidates are a useful scan population; only one joined to this partial native snapshot.

### Case 29 / candidate 0x001D

The scan found 1,245 exact-tail candidates. The partial frame crosswalk joins 23 rows across 21 KDAT groups and 21 ThingType IDs: 4 exact and 19 ambiguous. The most common joined payload is U16 215 (14 rows), followed by 90 (4), 40 (2), 129, 210 and 41. RTTI identifies the native holder type as uint16. This is the strongest new single-U16 lead by exact-tail volume, but most joined associations remain ambiguous and its semantic name is unknown.

### Case 104 / candidate 0x0068

There are 368 exact-tail candidates across 120 object indices, but none joins to a ThingType in the partial frame snapshot. The two-U16 aggregate payload has mixed values in many repeated-object groups (50 of 60 multi-match objects were internally mixed in the prior audit). Do not infer two independent fields or assign semantics yet. The lack of a join is not a negative result because the native snapshot is only 7.76% complete.

### Case 100 / candidate 0x0064

The candidate remains strongly associated with native opacity: the handler scales U8 by 0.01 and stores a float at ThingType +0x8C. The physical-gap scan has 246 exact-tail examples across 58 objects, with 54/58 objects internally consistent. None joined in this partial frame crosswalk. This does not weaken the native opacity interpretation; it only means the current partial frame snapshot did not cover a matching group. Stock Redemption 10.98 does not consume a serialized opacity payload, so do not write ID 101 followed by U8 into an unmodified client.

### Case 164 / candidate 0x00A4 — strongest semantic result

The join found 135 rows across 117 KDAT groups and 113 ThingType IDs (74 exact and 61 ambiguous). The most common payload bytes are:
- 00 01 AF 00: mode 0, wrap true, delay 175 (55 rows).
- 01 01 96 00: mode 1, wrap true, delay 150 (32 rows).
- 01 01 64 00: mode 1, wrap true, delay 100 (16 rows).

The native holder is Animation. Consumer disassembly establishes:
- The first U8 is a mode flag, not a loop count. Mode 1 enables a ThingType +0x59 time offset.
- The bool controls clamp versus wrap phase selection.
- The U16 is a fixed per-phase interval; zero uses a 250 ms fallback in the observed timing paths.
- Candidate OTClient loop_count is 1 for clamp and 0 for wrap, but async/timebase and exact start-phase conversion remain unresolved. A nonzero millisecond remainder cannot be represented by integer start_phase alone.

This is a meaningful bridge toward Animator conversion, but not a production-safe conversion rule.

## What this proves — and what it does not

1. The exact KIDX/A/B frame-vector join is stronger than equating KDAT object indices with ThingType IDs.
2. The 25, 26 and 29 candidate tag associations each have at least one exact native frame-group example; case 29 has substantial tag/width support but mostly ambiguous native associations.
3. Case 164 is independently identified as Animation and its payload consumers are substantially understood.
4. Same-number tag equality plus fixed-width gap-tail alignment is still not a sequential KDAT parse. Multi-reader aggregate widths may hide conditional branches or nested payloads.
5. The snapshot is partial. A case with no joined row cannot be treated as absent from the client.
6. No candidate in this report is approved for the production DAT writer.

## Reproduction

The new script is pxg_crosswalk_direct_reader_cases.py. Its self-test is included in the Python syntax workflow. To regenerate the join, provide the three CSV inputs from the two Actions artifacts:
- pxg_kdat_direct_reader_case_candidates_20261223.csv
- pxg_kdat_true_group_gap_manifest_20261223.csv
- pxg_native_thingtype_kdat_group_crosswalk_partial_20261224.csv

The script emits a joined CSV preserving native case, candidate tag, payload bytes, ThingType ID, exact/ambiguous match class and group metadata. No raw captures or source artifacts were modified.
