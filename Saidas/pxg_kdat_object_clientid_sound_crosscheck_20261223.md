# KDAT object-index to client-ID alignment: independent sound-path cross-check

Date: 2026-12-23

## Result

The KDAT candidate join `kidx_object_index == OldClientId` is no longer supported by numeric overlap alone. A semantic cross-check found item-sound resource paths inside the same KDAT object labels and matched them against independently shipped sound files in `assets/sounds/items/`.

## Counts

- KDAT object-segment rows: **2,966**; object-index range **0..2966**, with index 2 absent.
- Candidate KDAT object-index -> OldClientId -> new/server map rows: **2,834 / 2,966**.
- Unmapped object indices: **132** (102 below the map start 103; 30 internal holes at/above 103).
- KDAT object records containing an `items/...` label: **106**; of these **92** have a candidate client-ID mapping.
- `items/...` path occurrences: **245** across **22** distinct tokens.
- Sound files independently present in `assets/sounds/items/`: **48**.
- Path occurrences whose normalized basename matches an existing `.kogg`: **240 / 245** across **20 / 22** distinct tokens.
- Path occurrences with a client-ID map entry: **218 / 245**.
- Unmapped path occurrences: **27**, all on 14 distinct object indices below 103.
- Five mapped path occurrences remain unresolved as a sound filename (`fire<` and `waterf` variants).

All 27 unmapped sound-path occurrences nevertheless resolve to real sound files; their objects are all below the initial OldClientId mapping range. This is consistent with reserved/legacy KDAT resource IDs that predate the client-ID crosswalk.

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

## Interpretation

This is strong evidence that, for the sound-labeled KDAT objects, `kidx_object_index` is the old client ID used as the key in `OldClientIdToServerId`. The mapping therefore yields a candidate new/server ID for those records.

However, this is not yet a complete KDAT-to-DAT ThingType map:

- Sound-name metadata does not prove that every KDAT object is a serializable ThingType.
- The mapping does not identify Item vs Creature vs Effect vs Missile.
- It does not assign KDAT attribute groups and frame groups to the correct final ThingType record.
- The standard DAT writer can serialize a supplied, complete ThingType manifest, but it does not infer one from KDAT.
- KDAT objects without item-sound labels still need independent ID confirmation, and the 30 internal OldClientId mapping holes require explicit handling.

Do not serialize all 2,966 candidate rows into DAT merely because the numeric IDs join. Keep the candidate distinction until category, attribute scope and group ownership are resolved.

## Reproduction

```powershell
py pxg_audit_kdat_object_clientid_crosswalk.py
```

Outputs:

- `Saidas/pxg_kdat_object_clientid_candidate_20261223.csv`
- `Saidas/pxg_kdat_object_clientid_sound_crosswalk_20261223.csv`
- `Saidas/pxg_kdat_object_clientid_crosswalk_audit_20261223.md`
