# Native KIDX namespace constant scan — binary-version limitation

Date: 2026-12-23
Repository: `SmiteBoost/pokesprdat`

## Checked-in binary result

The native PE loader/xref workflow completed successfully on the checked-in binaries.

For the checked-in 64-bit `pxgme.exe`:
- File size: 20,762,624 bytes.
- PE32+.
- KIDX namespace-bound constant xrefs found: **0**.

For the checked-in 32-bit `win32/pxgme32.exe`:
- File size: 22,440,448 bytes.
- KIDX namespace-bound constant xrefs found: **0**.

The scanner checks executable-code immediate constants matching the observed KIDX namespace boundary/count values. The absence of hits is a negative result for these checked-in files only; it does not prove the runtime client has no such logic.

## Why this does not settle the runtime resolver

The latest runtime capture used a `pxgme.exe` module size of **21,606,400 bytes**, which differs from the checked-in 20,762,624-byte executable. The checked-in PE scan therefore cannot be used to assign or rule out the low-KIDX resolver in the updated runtime binary.

The parser entry RVA and ThingType caller RVAs were observed in the runtime capture, but KIDX namespace-bound constant xrefs must be rerun against the exact updated executable before using static addresses to instrument its low/high lookup path.

## Exact command for the updated client

Run from the repository root on the PXG machine:

```powershell
py pxg_scan_native_pe_loader_xrefs.py --input "C:\Users\iago_\AppData\Local\Programs\PokeXGames\pxgme.exe" --output-dir "Saidas\pxg_native_pe_loader_xrefs_updated_20261223"
```

If the executable is installed in a different folder, substitute the actual updated `pxgme.exe` path. Then commit the generated output directory (or upload it as a workflow artifact) so the exact runtime binary's parser, call-target, and KIDX-constant xrefs can be reviewed together.

## Interpretation

Do not infer that low KIDX values are unused or resolved in a particular way from the zero-hit scan. The current evidence establishes the two KIDX namespaces from data layout and table coverage; the native lookup/expansion behavior remains an open question.
