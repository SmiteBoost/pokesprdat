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

## Caller 2 — indexed category-vector insertion path

- Caller function: `0x28A7B0..0x28B444`
- Parser callsite: `0x28ACDC`
- Parser return address: `0x28ACE1`

The local setup includes:

```asm
xor    r14d, r14d
mov    r12d, 0x64
mov    edi, 0x64
...
mov    r9, r15
mov    r8d, r14d
mov    edx, edi
mov    rcx, rsi
mov    dword ptr [rsp + 0x20], eax
call   0x14028ecd0
```

At this call, the observed values are category `0` (Item) and ID `100`, with the new ThingType pointer in RSI/RCX. The post-call instructions then load a vector data pointer from `[rbp]`, calculate an 8-byte slot using the saved index in R12, and store RSI into that slot:

```asm
mov    rax, qword ptr [rbp]
mov    rcx, rsi
lea    r12, [rax + r12*8]
call   0x1404b73a0
mov    rcx, qword ptr [r12]
mov    qword ptr [r12], rsi
```

This is strong evidence that this caller constructs a ThingType with category-local index 100 and installs its shared pointer into the corresponding 8-byte category-vector slot. It is a concrete example of the parser's output being assigned to a native vector index, rather than an inference from KDAT object index or OldClientId arithmetic.

The snippet alone does not establish the full loop bounds, every category's loader path, or the semantics of the helper calls around vector replacement. Those require the complete caller function from the exact target executable or a runtime capture at the insertion site.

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
- Matching return-address RVA `0x28ACE1` is a correlation, not build identity.
- This report does not decode all KDAT attribute payloads, frame-group semantics, animation conversion, sprite crops or A/B placement.
- No complete DAT manifest or final matching SPR/DAT pair is produced by this work.
