# Native ThingType parser confirms the KIDX/A/B wire tuple

Date: 2026-12-23
Repository: `SmiteBoost/pokesprdat`
Binary: repository-root `pxgme.exe`
Evidence: native PE artifact `pxg-native-pe-loader-xrefs`, artifact ID `17724482618`, workflow run `51479464741`
Parser function: `0x28ECD0..0x2921AD`

## Finding

The full native parser disassembly directly confirms the physical frame-reference tuple used by the KDAT exporter:

```text
U32 KIDX | U16 A | U16 B
```

After the attribute loop exits on U16 terminator `0xFFFF` (the terminator check is at `0x28EDAA`, with the branch to post-attribute parsing at `0x290E68`), the parser reads the frame metadata and determines how many reference records to consume.

The reference-count calculation at `0x291020..0x29102D` multiplies the five U8 fields stored at ThingType offsets:
- `+0x70`
- `+0x74`
- `+0x78`
- `+0x7C`
- `+0x80`

The resulting count is held in ESI. The parser reserves/resizes the native vector beginning at ThingType `+0xB0`; its native record stride is 12 bytes.

## Exact read/store loop

At `0x291340..0x291392`, the loop reads one tuple per record:

| RVA | Operation | Meaning established by read width |
|---:|---|---|
| `0x291340` | call `0x470130` | Read U32 |
| `0x29134D` | call `0x470070` | Read U16 |
| `0x291358` | call `0x470070` | Read U16 |
| `0x29136A` | store ESI at entry `+0` | U32 field |
| `0x29136C` | store EBP at entry `+4` | widened U16 field |
| `0x29136F` | store EAX at entry `+8` | widened U16 field |

The corresponding native operations are:

```asm
mov rcx, qword ptr [rbx]
call 0x140470130       ; U32
mov rcx, qword ptr [rbx]
call 0x140470070       ; U16
mov rcx, qword ptr [rbx]
call 0x140470070       ; U16
...
mov dword ptr [rcx], esi
mov dword ptr [rcx + 4], ebp
mov dword ptr [rcx + 8], eax
```

The loop advances by `0xC` bytes per native record and stops after the computed number of records. The input stream consumption is 4 + 2 + 2 = 8 bytes per record, matching the physical KDAT tuple size exactly.

## What this proves

1. The corrected KDAT physical-reference export's 8-byte tuple layout is not merely a heuristic: the native ThingType parser reads the same widths in the same order.
2. The first U32 is retained as the first native field; the two U16 values are zero-extended into separate U32 fields in the native 12-byte record.
3. The native parser stores these tuples in a vector owned by the ThingType object, beginning at offset `+0xB0).
4. The number of tuples is determined from the product of the five U8 pattern/count fields above, not by reading an independent U32 tuple count immediately before every tuple sequence.

## What this does not prove

- The exact high-level names/convention of A and B remain unknown, but downstream consumer `0x23E870` proves they are pixel-space clipping/offset inputs. For nonnegative values A reduces the remaining destination width and B reduces the remaining destination height; negative values shift the copy start to clip the opposite edge. They are not direct source crop-origin coordinates.
- The first U32 is a KIDX value, not yet a final Redemption SPR ID.
- This read/store loop does not resolve KIDX namespaces. Low KIDX values (0..2966) and high KIDX values (2967..294903) are copied into the same native tuple field; the lookup/expansion behavior must be traced in downstream consumers.
- The exact mapping from each parsed ThingType to its KDAT physical object remains incomplete. The attempt-2 strict crosswalk still has 2,336 fully verified intervals out of 4,687 parser calls.
- This is not a complete production DAT manifest and does not establish crop order, alpha handling or A/B placement.

## Consequences for the reconstruction pipeline

- Keep the KDAT source record as 8 bytes: `u32 kidx, u16 a, u16 b`.
- Keep the native parsed record as 12 bytes: `u32 kidx, u32 a, u32 b` (zero-extended).
- Preserve A/B as raw U16 values in the source export. In the native composition model, widen them as the parser does and reproduce the clipping arithmetic in `0x23E870`; do not convert them directly to source crop origins or DAT pivots.
- Preserve both low and high KIDX values in the same tuple list; do not filter low KIDX rows out of the native model.
- The DAT writer should model the parser's five pattern/count fields and tuple cardinality together. It must not guess an independent tuple count if the source format does not contain one at that location.

## Next native investigation

Trace code that reads the ThingType vector at `+0xB0` (and its end/capacity fields) after parser return. Determine where each stored KIDX is dispatched to either the low KDAT-object namespace or the high SPR-parent namespace, and whether low references recursively expand into another ThingType/object. The parser's copy loop itself performs no such resolution.
