# Native KIDX namespace-bound constant scan

Date: 2026-12-23
Branch: `main`

## Purpose

The parser-consumed frame-group audit identified two KIDX namespaces with a boundary at 2,967 entries and a total pointer-map extent of 294,904 entries. The checked-in PE scanner now searches executable instructions in the checked-in 64-bit client for immediate operands equal to:

| Decimal | Hex | Candidate interpretation |
|---:|---:|---|
| 2,967 | `0xB97` | Low KDAT-object pointer count or namespace boundary |
| 294,904 | `0x47FF8` | Total KIDX pointer count or upper boundary |
| 294,903 | `0x47FF7` | Maximum observed KIDX index |

The scan retains the instruction RVA, containing runtime function when available, and surrounding disassembly. It exports `kidx_namespace_constant_xrefs.json` and `kidx_namespace_constant_xrefs.csv` under the native PE scan output folder.

## Reproduction

The scan runs as part of the existing `PXG native PE loader xrefs` workflow whenever `pxg_scan_native_pe_loader_xrefs.py` changes. It also uploads both new outputs with the other native disassembly artifacts.

## Limits and next step

No native lookup semantics are established merely because an instruction embeds one of these values. A match may be unrelated data or a different array bound. Inspect each hit's containing function and callers, identify whether it branches between low KDAT-object and high SPR-parent handling, and compare against the exact updated runtime executable. The checked-in `pxgme.exe` is 20,762,624 bytes, while the recent runtime capture reported a 21,606,400-byte executable; static results from the older checked-in binary must not be assumed to match the updated client.

This scan is a narrowing tool for locating the native KIDX resolver. It does not itself decode sprite crops, group ownership, or final DAT serialization.
