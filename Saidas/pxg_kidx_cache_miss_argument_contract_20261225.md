# KIDX cache-miss call contract: stack argument distinction

Date: 2026-12-25

## Result

The `cmp r14w, 4` inside native fallback `0x29C9F0` is **not** a ThingCategory check. The compared U16 comes from a separate descriptor field at `[node+8]`, copied by its caller `0x29D2F0` as the eighth argument.

Evidence source: PE64 native scan artifact `17833129622` (workflow `51745546840`), reports `thingtype_kidx_cache_lookup_29d2f0.json` and `thingtype_kidx_fallback_callees.json`.

## Caller setup at `0x29D676 -> 0x29C9F0`

| Instruction | Role |
|---|---|
| `0x29D640 movzx eax, word ptr [rcx+8]` | Reads the U16 descriptor field from the lookup node. |
| `0x29D644 mov dword ptr [rsp+0x20], r8d` | Copies one request/context value to fallback stack argument 5. |
| `0x29D649 mov rdx, rcx` | Passes the lookup node pointer. |
| `0x29D64C mov r8d, ebx` | Passes the selected KIDX as argument 3. |
| `0x29D64F mov dword ptr [rsp+0x28], r11d` | Passes the other request/context value as argument 6 (the category-related field in the resolver contract). |
| `0x29D654 mov rcx, rdi` | Passes output/result object as argument 1. |
| `0x29D657 mov r9, [rsp+0x2D8]` | Passes the existing reader/resource pointer as argument 4. |
| `0x29D65F mov dword ptr [rsp+0x38], eax` | Passes `[node+8]` as argument 8. |
| `0x29D663 lea rax, [rsp+0x48]`; `0x29D668 mov [rsp+0x30], rax` | Passes the output data pointer slot as argument 7. |
| `0x29D676 call 0x29C9F0` | Calls the cache-miss decoder. |

Inside `0x29C9F0`, after eight register pushes and stack allocation, the original argument 8 is loaded with `mov r14d, dword ptr [rsp+0x308]`. At `0x29CB79`, `cmp r14w, 4` branches the descriptor-specific decode path. It is therefore a U16 descriptor/mode from the lookup node, not the ThingCategory value.

## Why this matters

The fallback also reads width/height, validates the encoded payload length, creates an output buffer of `width × height × 4`, and calls the zlib wrapper `0x8093B0`. Those pixel-decompression steps are distinct from the request's ThingType ID/category arguments.

Do not use the literal `4` at `0x29CB79` as evidence for `ThingCategory::Invalid` or any category branch. The category-related request field is passed separately by `0x29D64F` at the callsite.

## Limitations

This resolves the argument origin of the `r14w==4` branch, but does not yet identify the semantic name of the node descriptor field at `+8` or the exact operation it selects. The category field itself still needs a runtime-correlated value trace.

No production DAT/SPR or crosswalk was modified.
