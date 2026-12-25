# UIHtml nested-object helper call contract

Date: 2026-12-25

## Static callsite evidence

In the RTTI-confirmed UIHtml method `0x0CBCE0–0x0CC8E5`, the local object at `[rsp+0xA0]` is prepared by two direct calls immediately before its vtable is inspected and its resource getter is invoked.

Exact instructions from PE64 disassembly:

- `0x0CC35D: mov edx, dword ptr [rsp+0x80]`
- `0x0CC364: lea rcx, [rsp+0xA0]`
- `0x0CC36C: call 0x33A270`
- `0x0CC371: movzx edx, word ptr [rsp+0x58]`
- `0x0CC376: mov rcx, qword ptr [rsp+0xA0]`
- `0x0CC37E: call 0x33F150`
- `0x0CC383: mov rcx, qword ptr [rsp+0xA0]`

The code then reads the object's vtable, checks vtable slot 23 (`+0xB8`) against RVA `0xB576C0`, and, on equality, invokes slot 24 (`+0xC0`) with EDX=0. A non-null return is passed in RDX to `0x28DC40`.

At the frame-consumer call:
- R8D = DWORD at object `+0x2C`
- R9D = byte at object `+0x65`
- stack argument 5 = byte at object `+0x66`
- stack argument 6 = byte at object `+0x67`
- stack argument 7 = zero

This establishes the helper call contract at the callsite. It does not establish the semantic names of the object fields, nor whether the object is a ThingType, image, UI node, or another resource wrapper.

## Scanner expansion

The existing PE scanner previously exported the UIHtml caller but not standalone disassemblies/caller lists for the two helper targets. The scanner was expanded to emit:
- `uihtml_nested_object_helper_33a270.json`
- `uihtml_nested_object_helper_33a270_callers.json`
- `uihtml_nested_object_helper_33f150.json`
- `uihtml_nested_object_helper_33f150_callers.json`

The workflow artifact upload glob was extended for these files. The new reports are pending the GitHub Actions run triggered by the scanner change.

Commits:
- Scanner: `a30f06e21f77239fb74f7328b04e43c381a1b713`
- Workflow artifact inclusion: `ebac8c08a798085175b6948ca60cb28e852767d5`

Workflow run `51860971727` was observed in progress at the time this report was written; no success or artifact availability is claimed yet.

## Limits and next step

The next decision depends on the emitted helper reports:
1. determine whether `0x33A270` and `0x33F150` are constructors, setters, wrappers, or generic container operations;
2. inspect all direct callers for other object types and possible Item-category call paths;
3. trace writes to object offsets `+0x2C`, `+0x65`, `+0x66`, and `+0x67`;
4. only then assign category/selector semantics.

No runtime KIDX 2 result, ThingType 100 render, or ThingType-to-SPR mapping is established by this static callsite. No production DAT/SPR bytes or crosswalk were modified.
