# Partial native ThingType frame snapshot audit — 2026-12-24

## Scope and source

Audited the committed raw capture:

- Input: `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl`
- Input blob SHA: `a655eb158aa8bae803fed9b7fcb9a086823893ba`
- Format: JSONL; 90 non-empty records; zero malformed records.
- This is an interrupted/partial snapshot. It contains no `thingtype_frame_reference_snapshot_complete` marker and must not be treated as a complete ThingType inventory.

## Capture coverage

The capture declares 89,055 unique objects selected across 696 batches, with a batch size of 128. The committed file contains batches 0 through 53 inclusive:

- 54 complete batch records × 128 objects = 6,912 captured object bodies.
- 6,912 / 89,055 = 7.76% of the selected unique-object inventory.
- 7,014 distinct ThingType category/ID slots are represented by those bodies.
- The 7,014 slots comprise Item IDs 0–7,010 (7,011 slots), Creature ID 0, Effect ID 0, and Missile ID 0.

The 6,912 object bodies map to 7,014 slots because one shared placeholder object is referenced by 103 slots: Item IDs 0–99 plus Creature/Effect/Missile ID 0. The other 6,911 bodies each map to one slot. Do not count the 103 placeholder slots as 103 independent native object bodies.

## Frame-reference data

The 6,912 captured bodies contain:

- 18,704 parsed KIDX/A/B frame-reference records.
- 3,783 low-KIDX references (KIDX 0–2,966).
- 14,921 high-KIDX references (KIDX 2,967 and above).
- 12,031 distinct KIDX values across the captured references.

All 6,912 bodies passed the structural checks present in the raw capture:

- no object-memory read errors;
- no frame-reference vector read errors;
- no truncated frame-reference vectors;
- every captured frame-reference count equals the product of its pattern dimensions/counts.

These checks establish that the captured records are internally readable and structurally consistent. They do not prove that low-KIDX references are recursively expanded by the renderer or establish the final DAT mapping.

## Resolver observations

The JSONL contains 32 `kidx_image_resolver_result` records. All 32 report a non-null image pointer, a valid image vector, and a pixel count equal to width × height.

However, all 32 have `context_valid=false` and `kidx_argument_matches_record=false`. They are high-KIDX observations and cannot be reliably joined to a specific ThingType frame-reference row. Treat them as proof that those KIDX requests resolved to image buffers, not as a validated ThingType-to-image crosswalk.

## Reproduction

Run the following from the repository root to inspect the committed raw file without modifying it:

```powershell
@'
import json
from pathlib import Path

p = Path("Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl")
rows = [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
batches = [row for row in rows if row.get("kind") == "thingtype_frame_reference_batch"]
objects = [obj for batch in batches for obj in batch.get("objects", [])]
refs = [ref for obj in objects for ref in obj.get("frame_ref_records", [])]
invalid = [
    obj for obj in objects
    if obj.get("object_memory_error")
    or obj.get("frame_ref_vector_error")
    or obj.get("frame_ref_vector_truncated")
    or not obj.get("frame_ref_count_matches_pattern_product")
]
print({
    "jsonl_records": len(rows),
    "batches": len(batches),
    "batch_range": [batches[0]["batch_index"], batches[-1]["batch_index"]],
    "captured_object_bodies": len(objects),
    "thingtype_slots": sum(len(obj.get("slots", [])) for obj in objects),
    "frame_references": len(refs),
    "low_kidx": sum(ref["kidx"] < 2967 for ref in refs),
    "high_kidx": sum(ref["kidx"] >= 2967 for ref in refs),
    "invalid_objects": len(invalid),
})
'@ | py -
```

## Next technical action

The immediate value is in the partial candidate/crosswalk pipeline already added to `.github/workflows/pxg-python-syntax.yml` by the parallel session. Let that workflow finish and inspect its `pxg-partial-thingtype-kdat-crosswalk` artifact, especially:

- `frame_snapshot_summary.json` and candidate counts;
- exact ordered KIDX/A/B matches;
- single physical group occurrences versus ambiguous multiple occurrences;
- the newly preserved physical group-relative offsets.

Do not promote ambiguous rows or the 32 resolver observations into production mappings. The next runtime capture should resume with a new output filename and obtain the remaining batches, ideally through the full 696-batch inventory. Preserve this raw partial capture unchanged.
