# UIHtml frame-consumer path: RTTI and nested virtual-call audit

Date: 2026-12-25

## Confirmed owner of the caller

The PE64 method at RVA `0x0CBCE0–0x0CC8E5` is owned by **`UIHtml`**.

Evidence:
- Artifact: workflow run `51849813885`, artifact `17873838862`.
- UIHtml vtable RVA: `0x1218080`.
- RTTI status: `PASS`; mangled name `6UIHtml`; demangled name `UIHtml`.
- The vtable's slot 78 points to method RVA `0x0CBCE0`.
- `uiwidget_derived_method_resolver_calls.json` independently matches the same UIHtml method to the direct call of frame consumer `0x28DC40` at `0x0CC3EC`.
- `native_endpoint_caller_vtable_rtti.json` independently records the UIHtml RTTI and slot-78 target.

This supersedes the earlier description of `0x0CBCE0` as an unidentified UI/rendering function. The caller is specifically a UIHtml method.

## Exact argument flow at 0x0CC3EC

The callsite first obtains a nested object pointer from the local object at `[rsp+0xA0]`:

1. At `0x0CC38B`, it computes the address of RVA `0xB576C0`.
2. At `0x0CC395`, it reads the nested object's vtable pointer.
3. At `0x0CC39C`, it reads vtable slot 23 (offset `+0xB8`) and compares it with `0xB576C0`.
4. If equal, `0x0CC3A5` sets EDX to zero, then `0x0CC3A7` invokes vtable slot 24 (offset `+0xC0`).
5. The returned RAX is copied to RDX at `0x0CC3AD`; null return branches away before the frame-consumer call.

The consumer call at `0x0CC3EC` therefore receives:

| Argument | Exact source |
|---|---|
| RCX | address of local output at `[rsp+0xC0]` |
| RDX | non-null return value from nested object's virtual slot 24 |
| R8D | DWORD at nested object `+0x2C` |
| R9D | byte at nested object `+0x65` |
| stack argument 5 | byte at nested object `+0x66` |
| stack argument 6 | byte at nested object `+0x67` |
| stack argument 7 | zero |

The nested object's class/vtable is **not** established by the UIHtml RTTI. The UIHtml vtable is the caller's vtable, not necessarily the vtable of the local nested object at `[rsp+0xA0]`. In particular, do not infer that UIHtml vtable slot 23 is the compared `0xB576C0) method: the reported UIHtml slot-23 target is RVA `0x12A7B0`, a different address.

## Why this is relevant to KIDX 2

The confirmed chain is:

`UIHtml virtual method (slot 78) -> nested-object virtual slot 24 -> 0x28DC40 -> 0x29D2F0`

This is a second concrete UI consumer of the KIDX resolver, distinct from UIOutfit. It is associated with UIHtml processing, but that alone does not prove the consumer category is Item. The category-related argument is the byte at nested-object offset `+0x67`; its runtime value and semantic mapping remain unknown.

The next useful static target is the nested object created/populated by calls at `0x0CC36C` (RVA `0x33A270`) and `0x0CC37E` (RVA `0x33F150`). Their implementations were not included as standalone function bodies in this artifact, so no class or field semantics are assigned here.

## Evidence limits

This is static PE64/RTTI evidence. It does not prove a runtime invocation, the value of the category/selector bytes, a KIDX 2 result, or a ThingType-to-SPR mapping. No production DAT/SPR output or crosswalk was modified.
