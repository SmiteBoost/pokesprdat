# Complete getThingTypes vector inventory — attempt 4

Date: 2026-12-23  
Source: `Saidas/pxg_getthingtypes_runtime_capture_attempt4.jsonl`  
Builder: `pxg_build_getthingtypes_id_inventory.py`

## Result

The attempt-4 capture contains all four native category vectors and **89,157 pointer slots**. A deterministic decode of the captured pointer arrays found:

- Item: 70,401 slots
- Creature: 11,421 slots
- Effect: 6,544 slots
- Missile: 791 slots
- Null pointers: 0
- Unique object pointers: 89,055
- Repeated pointer values: exactly 1

The only repeated pointer is `0x14EEDBA2290`, appearing 103 times:
- Item indices 0 through 99 (100 entries)
- Creature index 0
- Effect index 0
- Missile index 0

This is consistent with the shared placeholder already observed in the 87 bounded object samples. The remaining ordinary-object slots are:

| Category | Vector slots | Shared sentinel slots | Ordinary slots | Native ID range |
|---|---:|---:|---:|---:|
| Item | 70,401 | 100 | 70,301 | 100–70,400 |
| Creature | 11,421 | 1 | 11,420 | 1–11,420 |
| Effect | 6,544 | 1 | 6,543 | 1–6,543 |
| Missile | 791 | 1 | 790 | 1–790 |
| **Total** | **89,157** | **103** | **89,054** | category-local |

Correction to note: the number of unique pointers is 89,055, while ordinary slots are 89,054. The extra unique pointer count includes the one shared sentinel pointer.

## Interpretation

The native category-local ThingType ID is the vector index for ordinary entries. This is no longer based only on the 75 object samples: the complete static loader function `0x28A7B0..0x28B444` iterates the four category vectors, passes the current vector index as the parser ID, and stores the parsed pointer at `vector_begin + index*8`.

The loader starts at:
- Item: ID/index 100.
- Creature: ID/index 1.
- Effect: ID/index 1.
- Missile: ID/index 1.

It advances the category enum from 0 through 3 and the vector header by 0x18 bytes. The resulting expected ordinary counts are exactly 70,301 Item + 11,420 Creature + 6,543 Effect + 790 Missile = **89,054**. This matches the pointer inventory after excluding the 103 shared-sentinel slots.

Independent runtime object samples also validate the object fields: 75 ordinary objects had U32 at offset `0x1C` equal to category enum and U32 at `0x20` equal to vector index, with zero mismatches.

The static loader proof applies to the checked-in 20,762,624-byte PE. The updated runtime executable reported 21,606,400 bytes; re-scan that exact binary before assuming the surrounding loader implementation is identical.

This establishes native category-local IDs and expected vector counts, **not KDAT object/group ownership**. The 2,336 strict attempt-2 KDAT-segment mappings remain the only runtime-backed KDAT-to-ThingType assignments in the current crosswalk.


## Reproducible output

Run from the repository root:

```powershell
py pxg_build_getthingtypes_id_inventory.py --input Saidas/pxg_getthingtypes_runtime_capture_attempt4.jsonl
```

Outputs:
- `Saidas/pxg_getthingtypes_id_inventory_20261223/getthingtypes_id_inventory.csv`
- `Saidas/pxg_getthingtypes_id_inventory_20261223/getthingtypes_id_inventory_summary.json`

The CSV preserves every vector slot, pointer, category enum, vector index, sentinel flag, legacy candidate ID, proven `native_thingtype_id`, assignment basis, and whether that exact slot was among the directly verified memory samples.

## Limits / next work

- Do not treat the shared sentinel as a real ThingType or assign it a production DAT record.
- Native category-local IDs are proven as vector indices for the checked-in static loader; they are not equal by definition to KDAT object indices or final Redemption DAT IDs.
- Next, join this inventory against KDAT/KIDX/OldClientId evidence, preserving ambiguous joins and category uncertainty.
- ThingType attributes, frame groups, animation data, and sprite references remain separate decoding tasks.
- No final matching `.spr` + `.dat` pair is produced by this inventory.

