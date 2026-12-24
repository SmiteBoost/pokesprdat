# Revalidated native PE analysis of the repository pxgme.exe

Date: 2026-12-23
Repository: `SmiteBoost/pokesprdat`
Binary: root `pxgme.exe`
Static workflow: [PXG native PE loader xrefs](https://github.com/SmiteBoost/pokesprdat/actions/runs/51479464741)
Artifact: `pxg-native-pe-loader-xrefs` (artifact ID `17724482618`)

## Binary-size clarification

The repository's root `pxgme.exe` is the executable identified by the user as the updated client used for runtime capture. Its on-disk size is 20,762,624 bytes. The Frida capture's 21,606,400-byte module size is a loaded-image/module extent, not the on-disk file length. These measurements are not directly comparable and the difference is not evidence that the checked-in executable is an older build.

The static scan below is therefore the current checked-in-executable baseline. A runtime memory image hash or matching PE timestamp/checksum was not present in the parser capture, so byte-for-byte runtime identity is not independently proven here; the user's identification and matching parser return RVA provide the current working correlation.

## Scan result

The successful native PE workflow analyzed the root `pxgme.exe` as PE32+ with image base `0x140000000`.

- File bytes: 20,762,624.
- Runtime-function entries: 45,151.
- Candidate strings: 74.
- Direct code references to candidate strings: 3.
- Data pointer slots resolving to candidate strings/RTTI anchors: 161.
- Code references to those pointer slots: 0.
- Exact raw keyword occurrences: 84; mapped into 2 functions.
- Direct calls in raw-keyword functions: 94; 23 unique mapped callees.
- Mapped call sites: 346; 58 unique mapped callees.
- One relative jump table decoded with 185 valid ThingType U16 dispatch cases across 39 unique targets.
- Two direct call sites to ThingType parser RVA `0x28ECD0`, in two distinct caller functions.
- KIDX namespace immediate-constant hits for `0xB97`, `0x47FF8` and `0x47FF7`: zero.

The zero constant-hit result remains a narrow negative result: this scanner searches immediate operands only. It does not rule out bounds held in data, computed values, indirect dispatch, or a lookup implemented in a helper.

## Parser caller 1 — dynamic category/ID path

- Caller: `0x287470..0x28A2B9`.
- Parser callsite: `0x288239`.
- Setup immediately before the call:

```asm
movzx r8d, sil
mov    edx, edi
mov    rcx, rbp
mov    r9, qword ptr [rsp + 0x98]
call   0x14028ecd0
```

This supplies category in R8D (from SIL), category-local ID in EDX (EDI), destination ThingType pointer in RCX (RBP), and InputMessage wrapper in R9. The caller continues by reading a U16 after the parser returns. The caller's complete 2,406-instruction body is retained in the artifact.

## Parser caller 2 — four-category vector population

- Caller: `0x28A7B0..0x28B444`.
- Parser callsite: `0x28ACDC`.
- Return address: `0x28ACE1` (same RVA observed by the runtime parser capture).

The full 650-instruction caller shows a category loop over enum values 0 through 3. The parser receives category in R8D, category-local ID in EDX, destination ThingType pointer in RCX and InputMessage wrapper in R9.

The loop begins with Item ID/index 100. After category 0, it increments the category and resets the next category's ID and vector index to 1. It advances the vector header by `0x18` bytes and stores each parsed shared-object pointer at `vector_begin + index * 8`.

| Category enum | Category | First ID/index |
|---:|---|---:|
| 0 | Item | 100 |
| 1 | Creature | 1 |
| 2 | Effect | 1 |
| 3 | Missile | 1 |

This statically establishes the category-local ID/vector-index insertion contract for this loader path. It does not establish the KDAT object identity for every slot, and it does not decode the low/high KIDX resolver.

## KDAT preamble observations in caller 2

Before the category loop, this routine:
1. Reads a U16 value and stores it at manager offset `+0x1F8` (the version field used by the subsequent branch).
2. Reads a U32 value and stores it at manager offset `+0x1F4`.
3. Calls the length-prefixed byte-string reader at `0x470320`.
4. Reads a U8 flag, and reads one additional U8 when the version field is greater than 9.
5. Calls helper `0x2851B0` before entering the four-category vector population loop.

The semantic names of the U32 field, string and U8 flags are not assigned by this observation alone. Preserve the raw field values in future captures.

## What this advances — and what remains open

Confirmed by the current static PE artifact:
- Both direct parser callsites and their caller bounds.
- The four-category iteration order and initial category-local IDs.
- The vector header stride (24 bytes), shared pointer stride (8 bytes), and post-parse insertion slot formula.
- A static callsite return RVA (`0x28ACE1`) matching the runtime parser capture.

Still unresolved:
- The exact native lookup/expansion behavior for low KIDX values (0..2966) versus high KIDX values (2967..294903).
- Whether the native renderer recursively expands low-KIDX object references, and how mixed low/high groups are handled.
- Complete ownership for all ThingType IDs; the attempt-2 strict crosswalk still verifies only 2,336 of 4,687 captured parser intervals.
- Sprite crop rectangles, A/B placement, alpha and final SPR ordering.
- A complete normalized production DAT manifest and a final validated SPR/DAT pair.

## Reproduction and artifacts

The static analysis artifact contains:
- `thingtype_parser_callers.json/csv`
- `switch_tables.json` and `switch_cases.csv`
- `thingtype_u16_dispatch.json/csv`
- `kidx_namespace_constant_xrefs.json/csv`
- caller disassembly, call-target tables, candidate strings and RTTI pointer-slot evidence.

Re-run from the repository root:

```powershell
py pxg_scan_native_pe_loader_xrefs.py --input pxgme.exe --output-dir Saidas/pxg_native_pe_loader_xrefs_updated_20261223
```

No new Frida capture is required to reproduce the static caller and vector-loop evidence. For the next runtime step, correlate the parser return with the vector slot write immediately after return, capturing category, ID, destination pointer, vector base/index and KDAT cursor interval in one event. Then trace the native consumer of the low/high KIDX tuple.
