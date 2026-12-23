# Disassembly triage: stream-labeled routines are not yet proven DEFLATE handlers

Date: 2026-12-23

## Purpose

Revisit the functions previously grouped under STREAM_* labels in
`Saidas/pxg_kdat_disasm_v2/disassembly.txt`. The labels were investigative
names, not symbols recovered from the PXG binary. This pass checks the actual
instructions and call sites before treating any routine as a KIDX/DEFLATE
decoder.

## Confirmed correction: RVA 0x87E000 reverses bytes

At address `0x7ff76cfee000` (labelled `STREAM_TRANSFORM_87E000`), the code:

- halves R8 with `shr r8, 1`;
- sets an end pointer from RCX and R8;
- repeatedly reads one byte from each end of the buffer;
- writes the two bytes to the opposite positions;
- advances the start pointer and decrements the end pointer until they meet.

This is an in-place byte reversal over the supplied range. It is not a DEFLATE
inflater, a zlib restart routine, or evidence that KIDX deltas are stream
boundaries. The name `STREAM_TRANSFORM_87E000` must not be interpreted as a
semantic identification.

## RVA 0x87E200: state-copy candidate, not a decoder

The code at `0x7ff76cfee210` copies a structured object. It checks a status
field at offset `+0x88`, calls helper routines, copies four regions at offsets
`+0x08`, `+0x28`, `+0x48`, and `+0x68` with a length derived from a
returned value, then copies the status field. Nearby code initializes an
object of size `0x90` and initializes subobjects at those same offsets.

This is consistent with construction/copying of a stateful object with several
substates, but the available excerpt does not establish that it is a zlib
inflate state. No direct call references to this exact address were found in
the supplied disassembly text. Treat it as an unclassified state-management
routine, not as a confirmed decoder.

## RVA 0x928660: callers look like hash-table lookup

The two visible callers are at:

- `0x7ff76c92e459`
- `0x7ff76d6397c6`

Both prepare arguments by loading a pointer and a bucket-count-like value,
dividing a hash-like 64-bit value by that count, and passing the remainder
along with the original value/key context to `0x7ff76c928660`. The caller then
checks the returned pointer and dereferences an entry.

That call pattern is much more consistent with a hash-table bucket lookup than
with a DEFLATE stream operation. The body at the actual call target
`0x7ff76c928660` is not present in this disassembly excerpt: the nearby
section labelled `STREAM_LOOKUP_928660` contains instructions at a different
address (`0x7ff76c78b660`; its header reports RVA `0x1B660`). Therefore
that section cannot safely be attributed to the call target without resolving
the module/base-address mismatch.

The label `STREAM_LOOKUP_928660` is withdrawn as a semantic claim. The
routine at the call target is provisionally classified as a hash-table lookup
based on its callers, pending disassembly of the correct address range.

## RVA 0x87E500

The supplied text contains only a section header at
`0x7ff76cfee500`, followed immediately by a different labelled routine.
There are no instructions to classify. Do not use this label as evidence of
stream decoding.

## Consequence for KIDX interior offsets

This pass does not explain the KIDX offsets inside DEFLATE blocks. It does,
however, remove three misleading leads:

1. `0x87E000` is byte reversal, not decompression.
2. `0x87E200` is presently only an unclassified object/state-copy routine.
3. The visible callers of `0x928660` indicate hash lookup, and the body at the
   called address is missing from the supplied disassembly range.

The earlier direct zlib tests remain authoritative: tested KIDX deltas lie
inside a single DEFLATE block, and inflating a suffix from the delta fails.
No KIDX delta should be emitted as an independent sprite stream or treated as
an RGBA offset.

## Next concrete reverse-engineering target

Rebuild the disassembly map with module identity plus RVA, not just an address
label. Specifically:

- disassemble the actual call target `0x7ff76c928660` from the correct module;
- identify the caller at `0x7ff76c92e370` and trace how its hash/key is built;
- inspect the actual call graph around the parser's post-transform decode
  call at RVA `0x8093B0`, separately from generic container/hash helpers;
- seek a runtime hook at the KIDX consumer/seek operation, capturing the
  inflater state (input pointer, bit buffer/count, output pointer/count) at
  the instant a KIDX offset is resolved.

## Confidence

- Byte reversal at 0x87E000: high; directly visible in instructions.
- 0x87E200 is a state/object copy: medium-high; directly visible copying and
  status checks, exact class semantics unknown.
- 0x928660 caller pattern is hash lookup: medium-high; both callers use
  modulo/bucket-style preparation, but the callee body is absent.
- Any connection of these routines to KIDX/DEFLATE decoding: unproven.
