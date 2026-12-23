# Runtime getThingTypes pointer-array audit

Date: 2026-12-23  
Source: user-provided PXG runtime capture committed to this repository  
Capture: Saidas/pxg_getthingtypes_runtime_capture_attempt3.jsonl  
Analyzer output: Saidas/pxg_getthingtypes_runtime_analysis_attempt3/

## Capture integrity

The uploaded JSONL contains three events: the validated module-ready event, one complete getthingtypes_inventory event and the matching getthingtypes_return event.

- Module: pxgme.exe
- Module base in this run: 0x7FF727100000
- Getter RVA: 0x285070
- Getter signature: 0fb6fa80fa03771e0fb6d2488d0452488d44c160
- Manager pointer: 0x7FF7284B6C40
- Returned category: Creature (1)
- Returned vector pointer: 0x7FF7284B6CB8
- Formula check: PASS
- Four category vector records: all captured without an error
- Pointer element size: 8 bytes
- Total entries: 89,157

The JSONL contains the full element byte array for every category; the CSV is a decoded row export, not a hand-entered or sampled list.

## Exact pointer-array results

The CSV has 89,158 lines including its header, so it contains exactly 89,157 data rows.

| Category | Entries | Unique pointers in category | Duplicate entries | Nulls | Unique non-sentinel pointers |
|---|---:|---:|---:|---:|---:|
| Item | 70,401 | 70,302 | 99 | 0 | 70,301 |
| Creature | 11,421 | 11,421 | 0 | 0 | 11,420 |
| Effect | 6,544 | 6,544 | 0 | 0 | 6,543 |
| Missile | 791 | 791 | 0 | 0 | 790 |
| **Total rows** | **89,157** | | **99 local duplicate entries** | **0** | **89,054** |

Across all categories there are 89,055 distinct pointer values, including one shared placeholder/sentinel pointer. All 89,055 distinct addresses are 16-byte aligned.

## Shared pointer anomaly

Exactly one pointer occurs in more than one category:

0x0000021D274F2640

Its occurrences:

- Item indices 0 through 99 inclusive (100 references).
- Creature index 0 (1 reference).
- Effect index 0 (1 reference).
- Missile index 0 (1 reference).

No other pointer is duplicated within a category, and no other cross-category pointer overlap was found.

This strongly resembles a shared invalid/empty ThingType placeholder. Its exact semantic name is not established yet. Do not serialize it as 103 different ThingTypes: it is one object referenced by 103 vector positions.

## Important hypothesis: category-vector index may be the category-local ThingType ID

The index pattern is consistent with direct category-local ID indexing:

- Item has 100 leading slots (0..99) all containing the same placeholder; the first unique Item object occurs at index 100.
- Creature, Effect and Missile each have one leading placeholder at index 0; unique objects begin at index 1.
- All later entries in each category vector are unique within that category.

This matches the familiar shape of item namespaces that reserve IDs below 100 and other ThingCategory namespaces that reserve ID zero. However, the captured pointer table alone does not prove that vector index is the native ThingType numeric ID. It could still be a load-order or manager-index structure with a reserved prefix.

Treat the following as a high-priority, testable hypothesis rather than a production mapping:

ThingTypeId candidate = category vector index

The next capture must inspect the object contents at selected vector indices and establish the ID field or find the native insertion/lookup routine that assigns entries into these vectors. Cross-check at least:
- Item indices 99, 100, 101, 102.
- Creature indices 0, 1, 2, 100, 101.
- Effect indices 0, 1, 2, 100.
- Missile indices 0, 1, 2, 100.

Expected diagnostic: if an ID field exists and tracks the category-local index, the hypothesis becomes directly testable. The shared object at 0x0000021D274F2640 should be inspected separately as the candidate placeholder.

## Reproduction

The analysis was independently recomputed from getthingtypes_object_pointers.csv:
- Data rows: 89,157.
- Per-category counts and duplicate counts match getthingtypes_pointer_summary.json.
- No null pointer rows.
- Every distinct pointer is aligned to 16 bytes.
- The only cross-category overlap is the shared pointer listed above.

The analyzer remains conservative: it exports native object addresses and does not label them as numeric IDs.
