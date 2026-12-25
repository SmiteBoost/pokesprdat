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
