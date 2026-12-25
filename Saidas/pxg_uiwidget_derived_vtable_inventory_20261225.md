# UIWidget derived-class vtable inventory

Date: 2026-12-25

## Current evidence

The constructor at RVA `0x127E00` installs the base vtable at RVA `0x1219C30`, whose RTTI resolves to `UIWidget`. Its direct-caller scan found 15 call sites across the PE64 executable. Each is a candidate derived constructor that invokes the UIWidget base constructor.

Already confirmed example:
- Caller constructor RVA `0x261070` installs vtable RVA `0x1219A20` after the base call.
- That RTTI resolves to `UIOutfit`.
- The UIOutfit vtable slot `+0x20` dispatches to `0x25FD80`.

Other direct callers include constructor candidates at `0x0CA3B0`, `0x0EEDB0`, `0x156530`, `0x15D880`, `0x161350`, `0x16C8E0`, `0x1745B0`, `0x17E180`, `0x17FC60`, `0x1846A0`, `0x2529F0`, `0x267A10`, `0x26DD90` and `0x26F7C0`.

## Automated RTTI enumeration

The native PE scanner now examines the first post-base-constructor vptr write in each caller, computes the RIP-relative vtable address, validates that the pointer is stored into an object field, and reads the Itanium RTTI name for that vtable. Ambiguous `this`-register relationships are preserved as an explicit boolean rather than silently promoted to confirmed.

Expected output: `uiwidget_derived_class_vtables.json`, with the direct caller count, recovered vptr initializers, deduplicated vtable addresses and RTTI names.

Scanner commit: `8d5075b3c89f560358d6e9fb5ab0fbdb2a7465c3`.
Workflow artifact allowlist commit: `b5f1690a1d57c7a59befcf05fc0aa4241afbc211`.
Native PE and Python workflows: `51803956717`, `51803968416`, `51803956617` (pending at the time of this report).

## Scope

This is an interface hierarchy inventory. It does not mean all 15 derived types are outfit renderers, and it does not identify the native Item ThingType renderer. The purpose is to map UI classes accurately and prevent UI/outfit methods from being mistaken for the Item 383 rendering path.

No production DAT/SPR or crosswalk has changed.


## RTTI-enumerated UIWidget-derived class list

Successful PE64 artifact `51806687620` / `17857127600` resolves 14 distinct derived vtables from the 15 direct base-constructor call sites. All 14 names are recovered from Itanium RTTI and all requested table entries in each bounded table point to executable code:

| Class | Vtable RVA | Code methods enumerated |
|---|---:|---:|
| UIHtml | `0x1218080` | 84 |
| UIDebugBox | `0x1211680` | 57 |
| UITextEdit | `0x1211A40` | 59 |
| UIPlot | `0x1218600` | 58 |
| UIPaintCanvas | `0x12143D0` | 57 |
| UIGraph | `0x12192C0` | 57 |
| UIJoystick | `0x1211860` | 57 |
| UIColor | `0x12190E0` | 57 |
| UIBigImageView | `0x1214CD0` | 60 |
| UIProgressRect | `0x1214EC0` | 57 |
| UIOutfit | `0x1219A20` | 57 |
| UIMinimap | `0x121A290` | 59 |
| UIMap | `0x1217AC0` | 57 |
| UIItem | `0x1218420` | 57 |

Only UIHtml has a direct vtable-method match to the resolver endpoint set used in this investigation (`0x28DC40`), through method `0x0CBCE0` / slot 78. UIOutfit has its own separate class path through slot +0x20 / `0x25FD80`. UIItem is now being investigated independently; zero direct calls from its methods do not exclude delegation through deeper helpers or a different endpoint.

Source artifact: native PE run `51806687620`, artifact `17857127600`. A separate run `51806699723`, artifact `17858050773`, contains the UIItem direct/one-hop call graph.
