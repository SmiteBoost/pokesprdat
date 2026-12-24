# Native ThingType parser caller analysis

Date: 2026-12-23
Repository: `SmiteBoost/pokesprdat`
Static analysis workflow: [PXG native PE loader xrefs #15](https://github.com/SmiteBoost/pokesprdat/actions/runs/51450972673)
Artifact: `pxg-native-pe-loader-xrefs` (artifact ID `17713935241`)

## Scope and binary identity

The successful native PE workflow analyzed the repository's `pxgme.exe` as PE32+, image base `0x140000000`, file size 20,762,624 bytes. The scanner found exactly two direct CALL instructions to the native ThingType parser at RVA `0x28ECD0`, in two distinct caller functions. Both caller contexts were decoded successfully.

This is static evidence for that exact checked-in binary. A separate runtime capture from the updated executable reported image size 21,606,400 bytes. Although its observed parser return address `0x28ACE1` equals the return address after static callsite `0x28ACDC`, the binaries are not byte-identical by size. Treat the matching RVA as a useful correlation, not proof that all surrounding code is identical. Re-run the static scanner against the exact updated executable before promoting the complete caller interpretation.

## Caller 1 — dynamic category/ID path

- Caller function: `0x287470..0x28A2B9`
- Parser callsite: `0x288239`
- Parser target: `0x28ECD0`

The instructions immediately before the call set:

```asm
movzx r8d, sil
mov    edx, edi
mov    rcx, rbp
mov    r9, qword ptr [rsp + 0x98]
call   0x14028ecd0
```

This path supplies category from a byte register, ID from EDI, destination ThingType pointer in RCX, and the InputMessage wrapper in R9. The code immediately proceeds to call the U16 reader at RVA `0x470070`. This is consistent with a generic parser caller whose category and ID are selected dynamically.

## Caller 2 — complete four-category indexed vector insertion loop

- Caller function: `0x28A7B0..0x28B444`
- Parser callsite: `0x28ACDC`
- Parser return address: `0x28ACE1`
- Full function: 650 decoded instructions in the successful follow-up artifact from native PE workflow [#51476847424](https://github.com/SmiteBoost/pokesprdat/actions/runs/51476847424).

The parser call setup is:

```asm
mov    r9, r15
mov    r8d, r14d
mov    edx, edi
mov    rcx, rsi
mov    dword ptr [rsp + 0x20], eax
call   0x14028ecd0
```

The complete function reveals the loop state:

- R14D is the category enum and iterates from 0 through 3.
- EDI is the category-local ThingType ID passed in EDX.
- R12D is the vector slot index used after the parser returns.
- RBP points to the current 24-byte vector header; it advances by 0x18 to the next category.
- The vector's element count is computed as `(end - begin) / 8`, and each shared pointer occupies 8 bytes.

The loop initialization and category transition are explicit:

```asm
xor    r14d, r14d       ; category 0 = Item
mov    r12d, 0x64       ; first Item index = 100
mov    edi, 0x64        ; first Item ID = 100
...
add    r14d, 1          ; next category
add    rbp, 0x18        ; next 24-byte vector header
mov    edi, 1           ; other categories begin at ID 1
mov    r12d, 1          ; and vector index 1
cmp    r14d, 4
jne    0x14028ad12
```

After each parser call, the loader calculates and writes the exact category-vector slot:

```asm
mov    rax, qword ptr [rbp] ; vector begin
lea    r12, [rax + r12*8]   ; begin + index * sizeof(shared_ptr)
...
mov    qword ptr [r12], rsi ; store parsed ThingType pointer
...
lea    r12d, [rdi + 1]      ; next category-local index
mov    rdi, r12
```

The four category starts are therefore:

| Category enum | Native category | First parsed ID/index |
|---:|---|---:|
| 0 | Item | 100 |
| 1 | Creature | 1 |
| 2 | Effect | 1 |
| 3 | Missile | 1 |

This is now stronger than the earlier one-call example: the complete static function shows the category loop, vector traversal, category-local ID progression and pointer insertion for all four categories. Together with the parser body (which stores R8B at `ThingType+0x1C` and EDX at `ThingType+0x20`), it establishes the category-local ID/index contract for this loader path.

The other direct caller at `0x288239` remains a dynamic category/ID path. Its complete disassembly is also retained in the JSON artifact.

The helper calls around shared-pointer release/replacement are not fully semantically named, but they do not change the observed slot calculation or pointer store.

## Relationship to the attempt-2 KDAT capture

The attempt-2 capture independently validates 4,687 parser enter/leave pairs and the post-parse category/ID fields. Its 4,687 full 256-byte windows match the decrypted KDAT stream at `cursor + 8`; 2,336 consumed intervals are fully contained in one currently indexed physical KDAT segment and pass the post-parse category/ID check.

The two evidence sets complement one another:

1. The parser capture links native category/ID to the exact KDAT byte interval being consumed.
2. The physical segment manifest links 2,336 of those intervals to one KDAT object segment.
3. The caller disassembly shows a concrete native insertion path that places a parsed ThingType pointer at a category-vector index.

Do not extrapolate the one Item/100 caller example to all 89,157 vector slots or all KDAT objects. The remaining 2,351 parser intervals (193 partial overlaps + 2,158 uncovered intervals) are not promoted to KDAT object assignments by this report.

## Reproduction and next steps

The successful workflow exports:

- `thingtype_parser_callers.csv`
- `thingtype_parser_callers.json`
- `thingtype_parser_vtable_methods.md`
- `thingtype_parser_vtable_rtti.md`

Next static/runtime work:

1. Run `pxg_scan_native_pe_loader_xrefs.py` against the exact updated `pxgme.exe` build used by the 5,963-call runtime capture; verify image hash, size, parser callsites and caller function bounds.
2. Extend the Frida capture to correlate the parser return address with the vector slot write immediately after return. Capture category, category-local index, destination pointer, vector base and the KDAT cursor interval in one event.
3. Determine whether the second caller is the Item-specific loader and locate analogous insertion callers for Creature, Effect and Missile.
4. Use the combined evidence to expand the KDAT-segment-to-native-ThingType crosswalk. Preserve partial and uncovered intervals as unresolved.

## Limits

- The artifact's static binary is 20,762,624 bytes; the updated runtime executable is 21,606,400 bytes.
- Matching return-address RVA `0x28ACE1` is a correlation, not build identity. The four-category loop is proven for the checked-in static PE, not yet revalidated against the larger updated runtime executable.
- This report does not decode all KDAT attribute payloads, frame-group semantics, animation conversion, sprite crops or A/B placement.
- No complete DAT manifest or final matching SPR/DAT pair is produced by this work.
