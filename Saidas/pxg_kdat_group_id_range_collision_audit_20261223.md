# KDAT group-to-ThingType contiguous ID allocation test

Date: 2026-12-23

## Hypothesis tested

For each KDAT object with accepted FF FF groups and a ClientID map entry, test whether its groups could occupy a contiguous DAT ID range beginning at the translated new/server ID. Only starts of other group-bearing mapped KDAT objects are treated as competing starts:

`[new_server_id, new_server_id + kdat_group_count - 1]`

This is a negative falsification test, not a DAT ID generator.

## Results

- Accepted physical FF FF group rows: **21,194**.
- KDAT object indexes with at least one accepted group: **1,188**.
- Grouped object indexes with a ClientID map entry: **1,107**.
- Group rows across mapped grouped objects: **19,830**.
- Hypothetical ranges containing at least one other group-bearing mapped object start: **774 / 1,107 (69.92%)**.
- Other group-bearing mapped object starts falling inside those ranges: **9,838**.
- Pairwise overlaps among the mapped group-bearing hypothetical ranges: **9,838**.
- Hypothetical ranges with no other group-bearing mapped object start inside: **333 / 1,107**.

The comparison universe is restricted to the **1,107 group-bearing KDAT object indexes with a ClientID map entry**. It deliberately excludes unrelated IDs elsewhere in the 51,242-row ClientID translation table.

## Corrected example counts

| KDAT object index | Physical KDAT record index | Candidate new/server ID | FF FF groups | Reference rows |
|---:|---:|---:|---:|---:|
| 169 | 169 | 1,094 | 28 | 43 |
| 170 | — | 2,696 | 0 | 0 |
| 296 | 296 | 7,644 | 38 | 38 |
| 343 | 343 | 7,691 | 27 | 31 |
| 843 | 842 | 7,911 | 3 | 18 |
| 1,128 | 1,128 | 918 | 54 | 210 |
| 476 | 476 | 461 | 18 | 26 |
| 857 | 856 | 7,925 | 1 | 9 |
| 1,460 | 1,460 | 3,370 | 5 | 103 |
| 2,105 | 2,105 | 3,739 | 1 | 12 |
| 2,365 | 2,365 | 1,656 | 1 | 12 |

The `kdat_object_index` and `kdat_record_index` are deliberately kept as separate fields. They are not universally identical: for example, KDAT object 843 is contained in physical record 842, and object 857 is contained in physical record 856.

## Concrete collision examples

- Object 1128 maps to new/server ID 918 and has 54 groups. Its hypothetical range 918–971 contains **32** other group-bearing mapped object starts.
- Object 343 maps to new/server ID 7691 and has 27 groups. Its hypothetical range contains **20** other group-bearing mapped starts.
- Object 169 maps to new/server ID 1094 and has 28 groups; its hypothetical range contains **18** other group-bearing mapped starts.
- Object 296 maps to new/server ID 7644 and has 38 groups; its hypothetical range contains **29** other group-bearing mapped starts.
- Object 843 maps to new/server ID 7911 and has 3 groups; its hypothetical range contains **2** other group-bearing mapped starts.

## Conclusion

The simple contiguous allocation hypothesis is **rejected**. A KDAT object's group count cannot safely be used to allocate `new_server_id + group_index` as final DAT ThingType IDs: 69.92% of mapped grouped-object ranges contain another group-bearing mapped object start.

This does not prove that a KDAT object is one ThingType, nor that each FF FF group is a child ThingType. It only rejects this simple contiguous-ID interpretation. A separate KDAT group-to-ThingType lookup, index, or native conversion routine is still needed.

KDAT group blocks may be internal animation/appearance subrecords, variants, layers or other resource descriptors. Their exact DAT-level ownership remains open. Do not serialize one DAT ThingType per FF FF group or allocate a contiguous ID range from the group count.

## Reproduction

Run these from the repository root after the physical-group export and ClientID extraction:

`py pxg_export_corrected_kdat_sprite_refs.py`

`py pxg_extract_clientid_mappings.py`

`py pxg_audit_kdat_group_id_range_collisions.py`

Outputs:

- `Saidas/pxg_kdat_group_id_range_collisions_20261223.csv`
- `Saidas/pxg_kdat_group_id_range_collision_audit_20261223.md`