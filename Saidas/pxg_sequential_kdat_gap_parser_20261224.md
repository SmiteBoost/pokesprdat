# Sequential KDAT gap parser — first implementation

Date: 2026-12-24

## Purpose

This adds a conservative sequential decoder for the known native PXG records
at the exact boundary where the existing 10.98 standard-attribute decoder
stops. It does not scan arbitrary gap bytes for tag signatures.

## Record layouts accepted

| KDAT tag | Native case | Consumed bytes | Interpretation |
|---|---:|---:|---|
| `0x0067` | 103 | 2 | zero-payload record |
| `0x0086` | 134 | 2 | zero-payload record |
| `0x0064` | 100 | 3 | U8 percentage; native conversion is `float(U8 * 0.01)`, stored at ThingType +0x8C |
| `0x0090` | 144 | 24 + label bytes | U16 size, U16 label length, label, U64, U64, U8, U8 |
| `0x00A4` | 164 | 6 | U8, U8 normalized to bool, U16 |

The case-100 payload is now semantically identified as the native opacity
percentage by the PE scalar constant and native destination member. This does
**not** mean the value can be written as standard Redemption DAT attribute
101: the pinned Redemption reader does not consume that payload in its
ThingType switch. Target-client support remains necessary.

The case-144 U64 values and flags remain opaque. Case-164 field units and
conversion to Redemption Animator remain unresolved. The two zero-payload
records have confirmed native reader shape, but their semantic names remain
unknown.

## Safety properties

- Standard attribute parsing is delegated to the existing 10.98 decoder.
- PXG records are parsed only in contiguous sequence from that decoder's stop
  offset.
- A malformed or size-mismatched record stops parsing; it is not skipped.
- Unknown bytes are returned unchanged as `unparsed_tail_hex`.
- A tag-like byte sequence inside an unknown tail is never searched or
  promoted into a record.
- All parsed records retain their original offsets, lengths and payload bytes.

## Validation

Run:

```powershell
py -m py_compile pxg_parse_kdat_gap_records.py
py pxg_parse_kdat_gap_records.py --self-test
py pxg_audit_kdat_true_intergroup_gaps.py
py pxg_parse_kdat_gap_records.py
```

The self-test covers a mixed attribute/extension sequence, all five known
record tags, truncated records, a case-144 size mismatch, and an unknown tail
containing a fake `0x0064` signature.

## Current limit

The script can process the regenerated physical gap manifest and emit one
JSONL record per group gap, with object/record/group identity, offsets, decoded
records, and the exact unparsed tail. It still is not a complete
segment-to-ThingType parser. It deliberately does not infer record ownership,
ThingType IDs, frame-group association, or preamble semantics. Those remain
separate Phase 1 tasks.
