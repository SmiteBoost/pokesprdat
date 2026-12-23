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

| Category | Vector slots | Shared sentinel slots | Ordinary slots | Candidate ID range |
|---|---:|---:|---:|---:|
| Item | 70,401 | 100 | 70,301 | 100–70,400 |
| Creature | 11,421 | 1 | 11,420 | 1–11,420 |
| Effect | 6,544 | 1 | 6,543 | 1–6,543 |
| Missile | 791 | 1 | 790 | 1–790 |
| **Total** | **89,157** | **103** | **89,054** | category-local |

Correction to note: the number of unique pointers is 89,055, while ordinary slots are 89,054. The extra unique pointer count includes the one shared sentinel pointer.

## Interpretation

The category-local vector index is now a strong candidate for the numeric ThingType ID across the complete runtime inventory. This inference combines:
1. Direct runtime object samples: 75 ordinary objects had U32 at object offset `0x1C` equal to category enum and U32 at `0x20` equal to vector index, with zero mismatches.
2. Full vector inventory: all 89,157 slots were captured; exactly 103 entries reference the single shared sentinel pointer, in the positions listed above.
3. All remaining 89,054 slots have unique non-sentinel object pointers.

The full capture did **not** dereference the ID/category fields for every object. Therefore the 75 sampled field checks plus complete vector order establish a strong index-derived candidate inventory, not exhaustive direct validation of every object's fields.

## Reproducible output

Run from the repository root:

```powershell
py pxg_build_getthingtypes_id_inventory.py --input Saidas/pxg_getthingtypes_runtime_capture_attempt4.jsonl
```

Outputs:
- `Saidas/pxg_getthingtypes_id_inventory_20261223/getthingtypes_id_inventory.csv`
- `Saidas/pxg_getthingtypes_id_inventory_20261223/getthingtypes_id_inventory_summary.json`

The CSV preserves every vector slot, pointer, category enum, vector index, sentinel flag, candidate ID, and whether that exact slot was among the directly verified memory samples.

## Limits / next work

- Do not treat the shared sentinel as a real ThingType or assign it a production DAT record.
- The index-derived IDs are native category-local IDs; they are not yet proven to equal the KDAT object index or final Redemption DAT ID.
- Next, join this inventory against KDAT/KIDX/OldClientId evidence, preserving ambiguous joins and category uncertainty.
- ThingType attributes, frame groups, animation data, and sprite references remain separate decoding tasks.
- No final matching `.spr` + `.dat` pair is produced by this inventory.

