# KDAT unframed preamble KIDX/A/B reference audit

Date: 2026-12-23

## Detection rule

The audit reads the corrected physical KDAT object segments and locates the first structurally valid `FF FF` frame-group marker in each segment. It then inspects the six bytes at the segment start as a possible preamble header and reads consecutive 8-byte tuples from offset +6:

- U32 sprite KIDX
- U16 field A
- U16 field B

A tuple is retained only when its KIDX exists in the 291,937-entry sprite KIDX-to-outer-parent map and both A/B are in the range 0..31. To reduce false detections inside printable resource labels, a segment is excluded if any of the first six header bytes is printable ASCII.

This is a conservative candidate rule, not a decoded schema. A run of two or more entries is stronger evidence than a single tuple.

## Results

- Physical KDAT object segments: **2,966**
- Segments containing a valid first FF FF group: **1,188**
- Segments with candidate preamble reference runs: **66**
- Runs containing at least two entries: **39**
- Single-entry candidates: **27**
- Total candidate preamble KIDX/A/B rows: **896**
- Distinct KIDX values: **754**
- Distinct outer sprite parents: **575**

### Sequence correlation with the first framed group

The audit script also records the first KIDX in the first valid FF FF group and compares it with the candidate preamble run:

| Relation | Segments |
|---|---:|
| First framed KIDX is exactly the next KIDX after the preamble | 24 |
| First framed KIDX falls inside the preamble KIDX range | 2 |
| First framed KIDX is greater than the preamble end with a gap | 27 |
| First framed KIDX is before the preamble range | 13 |

Among the 39 multi-entry candidate runs, **16** are strictly contiguous ascending KIDX sequences. (Single-entry candidates are not counted as contiguous sequences.)

Examples:
- Object 843 (`items/hoothootd`): preamble KIDXs 205689 and 205690; the first framed-group KIDX is 205691 — the immediate successor.
- Object 1128 (`items/powerGenerator`): 17 contiguous preamble KIDXs 189181..189197; the first framed-group KIDX is 189198.
- Object 476: 520 preamble tuples; the first framed group begins at KIDX 26299, not immediately after the preamble. This is evidence that the sequence relation is not universal.

This correlation suggests that some preamble rows and the first framed group may form a common ordered sprite sequence. It does not identify whether those references are base sprites, an atlas/table, a render list, or final ThingType references.

## Candidate run lengths

| Entries | Segments |
|---:|---:|
| 520 | 1 |
| 35 | 1 |
| 22 | 1 |
| 20 | 1 |
| 19 | 2 |
| 17 | 1 |
| 14 | 1 |
| 13 | 2 |
| 12 | 3 |
| 11 | 1 |
| 10 | 3 |
| 8 | 3 |
| 7 | 1 |
| 6 | 3 |
| 5 | 3 |
| 4 | 4 |
| 3 | 4 |
| 2 | 4 |
| 1 | 27 |

### Frequent six-byte headers

| Header | Candidate segments |
|---|---:|
| `01 01 01 01 01 01` | 14 |
| `00 00 00 00 00 00` | 6 |
| `03 00 00 00 00 00` | 5 |
| `02 01 01 01 01 01` | 4 |
| `02 00 01 00 00 00` | 3 |
| `02 00 00 00 00 00` | 2 |

The rest of the retained header patterns occur once each. The header fields have not been decoded.

## Concrete examples

### Object 843 — `items/hoothootd`

The six-byte preamble header is `03 00 00 00 00 00`. It is followed by two KIDX/A/B tuples:

- KIDX **205689**, A=0, B=0, outer parent (shard 27, ordinal 9839), dimensions 49×43.
- KIDX **205690**, A=0, B=0, outer parent (shard 27, ordinal 9841), dimensions 49×43.

The first framed group begins immediately afterward, at segment offset **26**, and its KIDX sequence starts at 205691. This is consistent with a preamble list preceding the first frame group.

### Object 476 — long list

The six-byte header is also `03 00 00 00 00 00`. A run of **520** tuples begins at offset +6. Most entries point to 32×32 outer parents and have A=B=0. The first framed group starts at segment offset **4168**.

### Other examples

Objects 857, 1128, 1460, 2105 and 2365 also contain candidate preamble runs with different six-byte headers and, in some cases, nonzero A/B values. Some runs include repeated KIDX values, so the structure is not always a simple list of unique sprites.

## What this establishes — and what it does not

The physical KDAT segment can contain a KIDX/A/B sequence before the first `FF FF` frame group. The old group-only reference export therefore does not necessarily account for every sprite-like reference in a resource segment.

However:
- The six-byte header grammar is unknown.
- The preamble list's semantic role is unknown; it may be an image list, palette/variant list, or another resource-specific structure.
- The run may be followed by standard attributes, opaque PXG tags or nested frame groups.
- KIDX deltas can point inside a shared DEFLATE parent. These rows cannot yet be converted into independent 32×32 image IDs.
- These 896 rows are kept separate from the definitive 55,258 framed-group reference rows. Do not add them blindly to DAT sprite arrays or assume each is a final ThingType.

## Reproduction

Run from the repository root:

```powershell
py pxg_audit_kdat_unframed_preamble_refs.py
```

Outputs:
- `Saidas/pxg_kdat_unframed_preamble_refs_20261223.csv`
- `Saidas/pxg_kdat_unframed_preamble_objects_20261223.csv`

The CSV files are generated local outputs; the script and this report are committed to the repository.
