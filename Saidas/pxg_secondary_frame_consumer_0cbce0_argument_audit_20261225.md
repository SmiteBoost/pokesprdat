# Secondary frame-consumer path at 0x0CBCE0: argument-flow audit

Date: 2026-12-25

## Result

The current PE64 artifact exposes a second, distinct direct caller of frame consumer `0x28DC40`, in function `0x0CBCE0–0x0CC8E5`. Unlike the previously identified `UIOutfit` path, this function is not RTTI-labeled by the reports inspected so far. Its caller-list report is empty, so a direct-call entry point was not found; virtual/indirect dispatch remains possible.

The call at RVA `0x0CC3EC` has a useful argument setup:

| Consumer argument | Source at callsite | What is established |
|---|---|---|
| RCX | `&[rsp+0xC0]` | local output/result object |
| RDX | return value from virtual call `[vtable+0xC0]` at `0x0CC3A7` | object/resource pointer returned by that virtual method |
| R8D | `dword ptr [local_object+0x2C]` | 32-bit field passed as consumer argument 3 |
| R9D | `byte ptr [local_object+0x65]` | byte field passed as argument 4 |
| stack arg 5 | `byte ptr [local_object+0x66]` | forwarded to resolver selector position by the downstream consumer |
| stack arg 6 | `byte ptr [local_object+0x67]` | forwarded to resolver category-related position |
| stack arg 7 | zero | additional consumer argument |

Before the call, the function checks the virtual function pointer at vtable offset `+0xB8` against module RVA `0xB576C0`. On equality it invokes the virtual method at vtable offset `+0xC0`, then passes that return value as RDX to `0x28DC40`.

The static call chain therefore provides a second route into the KIDX resolver, with a category-related byte sourced directly from offset `+0x67` of the local object. The meaning of that byte, the object class, and the returned resource pointer are not yet identified. Do not call it an Item category or assume its value is zero without runtime evidence.

## Why this matters

This is a better candidate to investigate than the `UIOutfit` branch when looking for a non-outfit consumer: it is a separate caller and passes a category-like byte from an object field. It may be a generic UI/rendering consumer, but that is not proven.

The next focused static step is to identify the object/vtable at the `0x0CC3A7` virtual dispatch, determine the owner of the vtable whose slot `+0xB8` equals `0xB576C0`, and trace how the object at `[rsp+0xA0]` is constructed/populated. The runtime acceptance condition remains a resolver observation correlated to native Item ThingType 100, reference index 1, KIDX 2, with category and selector values recorded.

## Evidence and limits

Source artifact: workflow run `51849813885`, artifact `17873838862`, report `thingtype_frame_consumer_parent_0cbce0.json`.

This is PE64 static argument-flow evidence. It does not establish a runtime call, class name, semantic meaning of fields `+0x2C/+0x65/+0x66/+0x67`, or any KIDX 2 result. No production DAT/SPR output or crosswalk was modified.
