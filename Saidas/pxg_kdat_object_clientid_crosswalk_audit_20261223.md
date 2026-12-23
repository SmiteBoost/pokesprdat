# Candidate KDAT object-index to client-ID crosswalk audit

Date: 2026-12-23

## Detection being tested

This audit tests the candidate equality `KDAT kidx_object_index == OldClientId`. When the old-ID lookup exists, it emits the corresponding new/server ID from `clientid.klua`.

This remains a **candidate crosswalk**, not a proven ThingType/category assignment. The independent sound-resource test below provides semantic corroboration for the subset of objects whose KDAT labels contain `items/...` paths; it does not establish all object classes.

## Counts

- KDAT object-segment rows: **2,966**.
- Distinct KDAT object indices: **2,966**, range `0..2966`; index `2` is absent.
- Candidate joins with an old-to-new entry: **2,834 / 2,966**.
- Candidate joins without an old-to-new entry: **132** (102 below map start 103; 30 internal mapping holes at/above 103).
- KDAT segment labels containing an `items/` path: **106**; **92** of these have a candidate client-ID map entry.
- Non-empty KDAT labels with a candidate map entry: **816**.

## Independent item-sound path cross-check

The KDAT labels name files under `assets/sounds/items/`. The sound files are independently present in the client tree as `.kogg` assets.

- Sound files available: **48**.
- `items/...` path occurrences: **245** across **22** distinct tokens.
- Occurrences matching a real `.kogg` basename after conservative suffix normalization: **240 / 245**, across **20 / 22** distinct tokens.
- Occurrences whose candidate KDAT object index has an OldClientId map entry: **218 / 245**.
- Of those mapped sound-path occurrences, **213 / 218** match a real `.kogg` file.
- Unmapped sound-path occurrences: **27 / 27** match a real `.kogg` file; they belong to 14 object indices, all below the first old-ID map entry (103).
- The five `.kogg` misses are among mapped references (`fire<`/`waterf` variants); these names are retained raw in the crosswalk for review.

## Independent examples

| KDAT object index | OldClientId candidate | New/server ID | KDAT label | Existing sound asset |
|---:|---:|---:|---|---|
| 843 | 843 | 7911 | `items/hoothootd` | `hoothoot.kogg` |
| 1128 | 1128 | 918 | `items/powerGenerator` | `powerGenerator.kogg` |
| 169 | 169 | 1094 | `items/gazerd` | `gazer.kogg` |
| 169 | 169 | 1094 | `items/jumpfishd` | `jumpfish.kogg` |
| 170 | 170 | 2696 | `items/jumpfishd` | `jumpfish.kogg` |
| 296 | 296 | 7644 | `items/clonetubed` | `clonetube.kogg` |
| 343 | 343 | 7691 | `items/clonetubed` | `clonetube.kogg` |

## Interpretation and limits

The sound-resource cross-check is independent of numeric overlap alone: the same KDAT objects that yield candidate old-client IDs also name sound assets that exist in the shipped client tree. This strongly supports `kidx_object_index == OldClientId` for the sound-labeled subset.

It still does **not** prove that every KDAT object is a serializable ThingType or that the translated new/server ID is the final DAT ID for every object. It also does not assign Item vs Creature vs Effect vs Missile, explain the 30 internal mapping holes, or prove how KDAT attribute/frame-group records attach to ThingTypes.

Do not feed all 2,966 candidate rows into the DAT writer as a production manifest. Keep the candidate label until category, attribute ownership, frame-group semantics and sprite references have been independently validated.

## Outputs and reproduction

- `Saidas/pxg_kdat_object_clientid_candidate_20261223.csv` — object-level candidate join.
- `Saidas/pxg_kdat_object_clientid_sound_crosswalk_20261223.csv` — one row per `items/...` path occurrence, including normalized sound basename and candidate IDs.

```powershell
py pxg_audit_kdat_object_clientid_crosswalk.py
```

The CI auditor now checks the 245 path occurrences, at least 240 `.kogg` matches, 218 mapped and 27 unmapped sound references, and verifies that every unmapped sound reference still resolves to a real `.kogg` file.