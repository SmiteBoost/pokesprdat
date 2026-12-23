# KDAT object 843 case study: cross-record frame groups

Date: 2026-12-22

Object label: `items/hoothootd`
Object index: `843`
Absolute KDAT interval: `[1677066, 1681804)`
Object interval length: `4738` bytes

## Physical record boundaries

The logical object interval crosses three physical KDAT records:

| Physical record index | Absolute range |
|---:|---:|
| 842 | `[1671990, 1677285)` |
| 843 | `[1677285, 1681763)` |
| 844 | `[1681763, 1686740)` |

This demonstrates why parsing each physical record independently can truncate a logical KDAT object or a frame group. The scanner reconstructs the contiguous KDAT address space before processing object-pointer intervals.

## Parsed frame-group candidates

- Total candidate blocks: **80**
- Sprite references: **413**
- Single-reference candidates: **19**
- Multi-reference blocks: **61**
- Non-unit width/height blocks: **0**
- Maximum references in one block: **12**

The first four multi-reference blocks are at object-relative offsets 26, 87, 148 and 209. Each has header:

`FF FF | 01 01 01 03 02 01 01`

Interpreted structurally as width=1, height=1, layers=1, patternX=3, patternY=2, patternZ=1, animationPhases=1. The cardinality is six references, each encoded as `u32 KIDX | u16 A | u16 B`.

Example entries:

- Offset 26: `205691:0,0; 205692:0,0; 205693:0,0; 205692:0,0; 205693:0,0; 205691:0,0`
- Offset 87: `205694:15,0; 205695:17,0; 205696:19,0; 205695:17,0; 205696:19,0; 205694:15,0`
- Offset 148: `205697:0,16; 205698:0,16; 205699:0,20; ...`
- Offset 209: `205700:16,15; 205701:16,17; 205702:20,19; ...`

## Inter-block bytes still undecoded

A recurring 4-byte gap after groups is `01 00 0e 00`. Other gaps include the 12-byte sequence `00 00 78 00 0e 00 1d 00 81 00 1f 00`. Prefix bytes before the first group include repeated 8-byte patterns such as `03 00 00 00 00 00 79 23`.

These bytes are recorded as raw structures only. Their mapping to standard DAT attributes is not established.

## Reproduction

`py pxg_scan_kdat_frame_groups.py`

Inputs: `Saidas/pxg_kdat_record_dump/kdat_records.jsonl`, `Saidas/pxg_kidx_kdat_pointer_map.csv` and `Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv`.

## Additional verification: native-ID/KIDX namespace collision

The linked native capture ID 205691 is not KIDX 205691. The captured native sprite belongs to shard 27 / outer record ordinal 9870; KIDX refs 205719 and 205720 resolve to that parent. Numeric KIDX 205691 instead resolves to parent ordinal 9842. Across the 19 current native-capture links, 16 show this same confirmed numeric-collision pattern and three are unclassified because they have no linked KIDX references. See Saidas/pxg_native_id_kidx_collision_audit_20261222.md.

The trailing FF FF marker at object-relative offset 4724 is correctly rejected by the scanner because its computed reference range exceeds the object interval end; it is not an accepted group.
