# Native ThingType parser arguments and InputMessage cursor

Date: 2026-12-23
Repository: `SmiteBoost/pokesprdat`
Target binary: `pxgme.exe` (PE32+, image base `0x140000000`, 20,762,624 bytes)

## Discovery

Static disassembly establishes the first four native arguments to the ThingType parser at RVA `0x28ECD0` and the live KDAT/InputMessage cursor layout used by its attribute reader.

This is the missing instrumentation contract for P0. It does not yet provide a captured KDAT-object-to-ThingType crosswalk, because a new runtime trace must still be collected and correlated with the decrypted KDAT bytes.

## Parser argument contract

The function prologue preserves the Windows x64 argument registers:

| Register | Meaning | Native evidence |
|---|---|---|
| RCX | destination `ThingType*` | `0x28ED2A: mov r14, rcx`; subsequent stores through `[rcx+...] ` |
| EDX | category-local numeric ThingType ID | `0x28ED5C: mov dword ptr [rcx+0x20], edx` |
| R8B | native ThingCategory enum | `0x28ED5F: mov byte ptr [rcx+0x1C], r8b` |
| R9 | pointer to the InputMessage shared-object wrapper | `0x28ED2D: mov rbx, r9`; parser later dereferences `[rbx]` before calling the U16 reader |

Additional initialization at parser entry:
- `0x28ED58: mov byte ptr [rcx+0x24], 0`
- `0x28ED5C: mov dword ptr [rcx+0x20], edx`
- `0x28ED5F: mov byte ptr [rcx+0x1C], r8b`

Therefore the parser itself writes the same category and ID fields that were previously validated only through 75 sampled object snapshots. A runtime hook can record the destination pointer, category, ID and input-message cursor for every parser invocation.

Category enum values already established independently: Item=0, Creature=1, Effect=2, Missile=3.

## InputMessage wrapper and cursor layout

At the parser's attribute loop:
- `0x28EDA0: mov rcx, qword ptr [rbx]`
- `0x28EDA3: call 0x140470070`

Here RBX is the saved R9 value. The U16 reader at RVA `0x470070` confirms the object layout on its fast-buffer path:

| InputMessage offset | Meaning | Reader instruction |
|---|---|---|
| `+0x4D` | mode flag selecting the alternate read path | `cmp byte ptr [rcx+0x4D], 0` |
| `+0x48` | current byte cursor | `mov eax, dword ptr [rcx+0x48]` |
| `+0x50` | buffer length | `cmp dword ptr [rcx+0x50], edx` |
| `+0x58` | data buffer pointer | `mov rcx, qword ptr [rcx+0x58]` |

Fast-path U16 read:
1. Read the current cursor at `InputMessage+0x48`.
2. Check that cursor + 2 does not exceed the length at `+0x50`.
3. Read the U16 from `data_ptr + cursor`.
4. Advance the cursor at `+0x48` by two bytes.

The alternate path is selected when byte `+0x4D` is nonzero and delegates to another reader method through the object at `+0x40`. A probe must record this flag and must not assume the direct data pointer is authoritative in that mode.

## Why this advances the KDAT → ThingType join

For each parser invocation, a Frida probe can now record:
- destination ThingType pointer (RCX);
- category enum (R8B);
- category-local ThingType ID (EDX);
- R9 wrapper pointer and its first-qword InputMessage pointer;
- InputMessage cursor, length, mode flag and data pointer;
- bytes beginning at `data_ptr + cursor` (when fast-buffer mode is active);
- cursor after parser return and the destination object's category/ID fields after parsing.

The tuple `(category, id, destination pointer)` directly identifies the native ThingType being parsed. The tuple `(data pointer, cursor, leading bytes)` can be matched against the decrypted `things.kdat` buffer or a known subrange. That match should identify the physical KDAT segment and remove the need to infer identity from OldClientId or group counts.

Do not use event order alone. Match the captured byte window to the raw KDAT bytes, verify the cursor boundary, and reject non-unique matches. If the data pointer is a copied/decompressed sub-buffer rather than the original KDAT allocation, use the captured leading bytes and surrounding boundaries to locate its exact source range.

## Evidence provenance

- Native PE workflow: [run 11](https://github.com/SmiteBoost/pokesprdat/actions/runs/51438099738).
- Artifact: `pxg-native-pe-loader-xrefs`, ID `17706673265`.
- Artifact binary: `pxgme.exe`, 20,762,624 bytes, PE32+, image base `0x140000000`.
- The artifact's `xref_functions.json` contains the complete parser disassembly at RVA `0x28ECD0` and the called reader helper at RVA `0x470070`.
- The same artifact records 185 ThingType switch cases and 45,151 PE runtime-function entries.

## Implementation status and next action

The implementation is now committed:
- `pxg_capture_thingtype_runtime.py` captures the named parser arguments, caller, InputMessage wrapper/state, a bounded cursor byte window, and post-return ThingType category/ID fields.
- `pxg_analyze_thingtype_parser_capture.py` pairs enter/leave events, validates post-return fields and cursor movement, and searches the captured fast-path window in `assets/things/things.kdat`. It reports unique/ambiguous match counts, source offsets, candidate buffer-base offsets, and the KDAT SHA-256.
- The parser ABI/cursor probe and analyzer self-tests passed Python workflow #29 (`51449797242`). The follow-up exact KDAT byte-window matcher was added in commit `35d7472d8f20520b97e37df7b3ba3c1ea0c75468`; workflow #32 (`51450323854`) is pending.

Next action: collect one fresh runtime capture using a new attempt-specific JSONL path. A production crosswalk still requires a unique KDAT byte-window match inside a validated physical segment, consistent cursor progression, matching post-return ThingType fields, and no conflicting assignments. Preserve the raw capture unchanged.

## Limits

- This static result proves the parser argument meanings and the InputMessage fast-path cursor fields.
- It does not yet prove that every parser invocation corresponds to exactly one KDAT physical segment.
- It does not decode all KDAT group ownership, frame-group metadata, attributes or sprite crops.
- It does not produce a production DAT manifest or a complete matching SPR/DAT pair.
