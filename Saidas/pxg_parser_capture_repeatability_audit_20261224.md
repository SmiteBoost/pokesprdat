# Parser capture repeatability and KDAT crosswalk audit (2026-12-24)

## Result

Two independent Frida captures from 2026-12-24 reproduce the existing attempt-2 parser-to-decrypted-KDAT alignment and physical-segment crosswalk exactly. This validates that the earlier 2,336 full-containment mappings are not an artifact of one capture run or event ordering.

The 90-second capture is an exact prefix of the 300-second capture for all 1,676 shared Item IDs: each shared ID has the same InputMessage cursor and the same full 256-byte lookahead window. Both captures use the same decrypted KDAT stream base offset of +8 bytes.

This audit is a repeatability check, not a new assignment of previously unknown KDAT objects to ThingTypes. It also does not capture Creature, Effect or Missile parser events.

## Inputs and immutable source hashes

- 90-second capture: `Saidas/pxg_thingtype_post_login_90s_20261224.jsonl`
  - Blob SHA: `59c33a34bcc70da5a23fb888eca8892393db2932`
- 300-second capture: `Saidas/pxg_thingtype_login_idle_300s_20261224.jsonl`
  - Blob SHA: `45e059c6b5f10d318636f5b10341d75ee94ea6b2`
- Decrypted KDAT: `Saidas/pxg_kdat_decrypted/things.kdat`
  - Blob SHA: `772c930607e18394032e98eec0dec4694e7e2de4`
  - File size: 5,702,099 bytes; runtime InputMessage payload: 5,702,091 bytes (8-byte outer header excluded).
- Physical segment manifest: `Saidas/pxg_kdat_object_segments.csv`
  - Blob SHA: `b3045a95b50c079496784aec8077703aa65b58d9`
  - Rows: 2,966.
- Prior attempt-2 crosswalk: `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv`
  - Blob SHA: `e0e55946b39caffc54046ac909535761f401e5b1`
  - Rows: 4,687.

## Exact stream alignment

For each parser enter event, the captured candidate window at `data_ptr + cursor` was compared byte-for-byte with the decrypted KDAT file at `cursor + 8`.

| Capture | Parser enters | Full 256-byte windows matching at cursor + 8 |
|---|---:|---:|
| 90 seconds | 1,676 | 1,676 |
| 300 seconds | 2,493 | 2,493 |

The shared 1,676 Item IDs (100–1775) have identical cursor values and identical 256-byte windows in both captures. There are zero prefix mismatches.

The 300-second capture has 2,493 parser-enter events but only 2,492 parser-leave and vector-insert events. The final enter is Item ID 2592 and has no matching leave/insert before capture cleanup. Do not count it as a completed parser record. The 90-second capture has 1,676 matched enter/leave/insert events.

## Repeated physical-segment crosswalk

For every completed parser event, the consumed decrypted-KDAT interval is:

`[cursor_before + 8, cursor_after + 8)`

The interval was independently rechecked against the 2,966-row physical segment manifest. Each new capture was then compared by native ThingType ID with the existing attempt-2 crosswalk.

| Result | 90-second capture | 300-second capture |
|---|---:|---:|
| Completed parser intervals | 1,676 | 2,492 |
| Fully contained in exactly one physical segment | 803 | 1,226 |
| Partial overlap | 69 | 88 |
| Outside known segments | 804 | 1,178 |
| Ambiguous full containment | 0 | 0 |
| IDs matched to prior crosswalk | 1,676 | 2,492 |
| Exact interval and status agreement | 1,676 | 2,492 |
| Full-containment object-index agreement | 803 | 1,226 |
| Mismatches | 0 | 0 |

Every full-containment mapping in the new captures resolves to the same KDAT object index as the previous attempt-2 crosswalk. The consumed interval start/end and segment status also match exactly for every completed ID. The 90-second and 300-second captures therefore independently reproduce the existing direct mappings without relying on parser event order.

## Native vector insertion validation

The 300-second capture's 2,492 vector-insert events were checked against their matching parser-leave events and the known native insertion contract. All 2,492 pass every check:

- parser leave matches the insertion event's thread, sequence, object pointer, category and ID;
- parser return address equals module base + RVA `0x28ACE1`;
- category/ID pair is valid for the Item category;
- vector begin/end/capacity pointers are ordered and the live byte length is divisible by 8;
- slot pointer equals `vector_begin + ThingType_ID * 8`;
- the slot lies inside the live vector;
- the stored shared pointer equals the parsed ThingType object pointer;
- no insertion event reports a memory-read error.

This independently revalidates the Item category's category-local ID-to-vector-slot rule for this capture.

## Interpretation of the capture stop

Both logs record `stop_reason: duration_elapsed`. The longer capture records a longer prefix of the same deterministic Item parser stream. This supports treating the configured duration as the capture stop condition; the logs do not show a login-screen event or prove that the login screen itself terminates parser activity. The PXG client continuing normally after Frida cleanup is consistent with the capture ending independently of the client process.

Do not infer category completion from these Item-only captures. The captures contain category enum 0 (Item) only, IDs 100 onward. Creature, Effect and Missile remain absent from this particular evidence set and require the already documented category-vector/getter path or a runtime interaction that loads those categories.

## Reproduction logic

1. Parse each JSONL capture and pair parser-enter / parser-leave events by sequence.
2. Match each 256-byte candidate input window at decrypted KDAT offset `cursor + 8`.
3. Build each completed consumed interval as `[cursor_before + 8, cursor_after + 8)`.
4. Compare the interval with each physical segment's `record_offset + local_start/local_end`.
5. Join by native Item ID to the attempt-2 crosswalk and require exact status, interval and (for full containment) object-index equality.
6. For vector insertion, check the parser leave, return RVA, vector pointer triplet, slot formula and stored object pointer.

The committed raw captures and input manifests are sufficient to reproduce this audit; no additional Frida capture is required for this repeatability check.

## Limits

- The 1,226 / 803 full-containment rows reproduce existing direct mappings; they do not solve the remaining 2,351 unassigned Item IDs from attempt 2.
- Partial-overlap and outside-segment rows remain unassigned.
- No new Creature, Effect or Missile mappings are produced.
- This does not decode low-KIDX object expansion, all ThingType attributes, or animation serialization.
- This does not establish a complete matching SPR/DAT pair.
