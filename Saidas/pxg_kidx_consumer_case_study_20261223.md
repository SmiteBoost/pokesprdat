# KIDX consumer investigation: stream wrapper and multi-pattern case study

Date: 2026-12-23

## 1. The KIDX sample is a single 3x2 pattern group

The accepted flattened KDAT reference rows for object 843 contain one group with:

- width=1, height=1, layers=1
- patternX=3, patternY=2, patternZ=1
- animation_phases=1
- group_reference_count=6

The six references are stored in reference order 0..5. Their KIDX-to-SPR parent mapping is:

| Ref ordinal | KIDX | SPR parent | Parent size | Parent dimensions | KIDX delta |
|---:|---:|---|---:|---:|---:|
| 0 | 205691 | 27:9842 | 2146 | 49x43 | 211 |
| 1 | 205719 | 27:9870 | 634 | 16x17 | 29 |
| 2 | 205720 | 27:9870 | 634 | 16x17 | 411 |
| 3 | 205722 | 27:9873 | 635 | 17x16 | 35 |
| 4 | 205723 | 27:9873 | 635 | 17x16 | 416 |
| 5 | 205691 | 27:9842 | 2146 | 49x43 | 211 |

All six references have field_a=0 and field_b=0 in this group. Reference 0 and 5 reuse the same KIDX. This is a useful concrete example: the six logical pattern slots do not correspond to six independent outer SPR records; they reuse three parent records and five distinct KIDX indices.

The three parents are each one complete zlib stream, each inflates to width*height*4 RGBA bytes, and each has one DEFLATE block. The KIDX deltas 211, 29, 411, 35 and 416 are interior positions, not independent zlib starts. Existing prefix-output results for these deltas are respectively 817, 0, 501, 0 and 580 bytes.

This pattern is consistent with KIDX entries acting as intra-parent references or subimage/stream positions. It does not yet prove whether the positions identify compressed subranges, decoder checkpoints, or another native structure. In particular, the prefix byte count is not a crop coordinate and must not be used as one.

## 2. KIDX links from exact native captures are sparse in accepted KDAT groups

A cross-check of the native-capture exact-parent KIDX IDs against the six flattened accepted KDAT reference CSV parts found no accepted-group rows for:

- 145375, 145376, 145377
- 136455, 136456
- 137181, 137182, 137183, 137184

Caution: a substring search can match other numeric columns (for example KDAT byte offsets). The cross-check was based on exact comma-delimited field matches and only identifies accepted-group KIDX fields. This does not establish that these KIDX entries are globally unused: other KDAT structures, objects or index tables may refer to them.

This is a useful warning against assuming that the native sprite IDs captured during one parser path are the same namespace or population as all KDAT accepted-group references.

## 3. Stream reader call-path correction

The routine at module RVA 0x45BB40 is reached by many callers, including RVA 0x1BE389. Its body creates/initializes a small-buffer object, resolves a resource-like object, obtains a size, allocates a destination buffer, and invokes virtual methods at vtable offset +0x48. This looks like a generic resource/stream wrapper, not a DEFLATE decoder. It is part of the asset/file access path, but the shown instructions do not expose the KIDX intra-DEFLATE consumer.

The caller at RVA 0x1BE2F0 contains a linked-list/cache lookup path and invokes a hash helper with constant 0xC70F6907 before bucket selection. This appears to be a cache/resource lookup. It is not evidence of a KIDX offset decoder.

## 4. Adler-32 helper classification

A separate helper at RVA 0x4B7780 performs the Adler-32 algorithm: it maintains two sums, processes chunks of at most 0x15B0 bytes, reduces both modulo 65521 (0xFFF1), and returns (sum2 << 16) | sum1. The adjacent RVA 0x4B7830 updates a two-sum Adler state incrementally.

No direct call reference from the current KDAT disassembly excerpts to these helper addresses was found. Therefore, despite the exact algorithm identification, these helpers are not currently linked to KIDX resolution. They may belong to generic resource validation or another subsystem.

## 5. Current conclusion and next target

The useful result is a concrete example of a 3x2 KDAT group whose six slots reuse three compressed SPR parents and whose KIDX pointers land inside each parent's single DEFLATE block. The native stream wrapper and Adler helper are now classified more narrowly and should not be mistaken for the missing inflater/checkpoint code.

The remaining required observation is at the moment the native client consumes one of these interior KIDX pointers. The next runtime trace should correlate:
- KIDX numeric index and decoded file offset;
- selected SPR shard and parent record;
- compressed input pointer and bit offset;
- inflater state (bit buffer/count, Huffman decode state, history window);
- output pointer/byte count and final RGBA/crop rectangle.

Without that runtime state or the exact native consumer implementation, reconstructing independent sprite payloads from the KIDX interior offsets remains unsupported. No final Redemption 10.98 things.spr or things.dat has been generated.
