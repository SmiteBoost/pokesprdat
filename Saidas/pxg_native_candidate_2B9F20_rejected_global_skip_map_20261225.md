# Candidate 0x2B9F20 rejected as the global attribute skip-map writer (2026-12-25)

## Workflow and artifact

- Native PE workflow: [51716796861](https://github.com/SmiteBoost/pokesprdat/actions/runs/51716796861), completed successfully.
- Artifact: [17822485054](https://github.com/SmiteBoost/pokesprdat/actions/runs/51716796861).
- Artifact ZIP SHA-256: `9580d24ff2b3ddefdec14cef44b541c8ffcc29124a645f41c11704d96f83de44`.
- The artifact contains the complete `.pdata`-bounded function `0x2B9F20–0x2BAF34` and the complete helper `0xEE1500–0xEE17DF`.

## What the candidate actually inserts

The call at `0x2BA90A` is indeed a call to the generic red-black-tree insertion helper `0xEE1500`. Its arguments at the call site are:

```asm
0x2BA8F0  mov rax, qword ptr [rsp + 0x40]
0x2BA8F5  mov ecx, 1
0x2BA8FA  cmp r12, rax
0x2BA8FD  jne 0x2BA920
0x2BA8FF  mov r9, qword ptr [rsp + 0x40]
0x2BA904  mov r8, r12
0x2BA907  mov rdx, r13
0x2BA90A  call 0xEE1500
```

However, dataflow earlier in the same function proves that this is a **function-local tree**, not the manager-global skip map:

- At `0x2BA13B`, `rax = &stack[0x148]`.
- At `0x2BA16E`, that address is saved as the local tree header/sentinel in `[rsp+0x40]`.
- At `0x2BA17B`, the local header's left/right boundary fields are initialized from the same local address.
- At `0x2BA150` / `0x2BA162`, the local root/count state is initialized on the stack.
- Each inserted node is allocated with size `0x28` at `0x2BA220`; its sort key is a **32-bit value** written at node `+0x20` by `0x2BA232`.
- The search loop at `0x2BA280–0x2BA2C1` traverses this local tree using child links at `+0x10/+0x18` and compares the 32-bit key at `+0x20`.
- At insertion, `r12` is the selected parent in that local tree, and `r9` is the local header at `[rsp+0x40]`. The call does not use `g_things+0x208` or `g_things+0x210` as its header/root.

The helper `0xEE1500` confirms the generic red-black-tree mechanics: it initializes node parent/left/right links at `+0x08/+0x10/+0x18`, updates the color/flag dword at `+0x00`, and adjusts the supplied header links. This is compatible with a generic tree helper, but does not make every call site an attribute skip-map insertion.

## Why the global pointer reference was misleading

The function separately loads the global `g_things` pointer at `0x2BA650`. That reference caused `0x2B9F20` to appear in the intersection of functions that reference `g_things` and call `0xEE1500`. The function contains multiple branches/operations; the global pointer load is not the header argument for the local-tree insertion at `0x2BA90A`.

The target skip-map has a different proven payload contract: U16 case key at node `+0x20), U16 skip mode/value at node `+0x22), with its header/sentinel rooted in manager fields `+0x208/+0x210). The local tree in `0x2B9F20` uses a 32-bit sort key at `+0x20` and a stack-local header. It is therefore not the missing writer.

## Conclusion

- `0x2B9F20` is **rejected** as the global generic-attribute skip-map population path.
- `0xEE1500` is a generic red-black-tree insertion helper; a call to it is not sufficient evidence of skip-map mutation.
- The 120 dynamic attribute cases and their U16 skip values remain unresolved.
- No DAT/SPR output was changed.

## Next static-analysis direction

Continue the search using the exact skip-map contract rather than only generic insertion-helper cross-references:

1. Find writers of the manager-relative header/root fields `g_things+0x208/+0x210`, including writes through aliases or constructor arguments.
2. Find construction of nodes with the paired U16 payload at `+0x20/+0x22`, distinguishing them from the 32-bit key nodes used by `0x2B9F20`.
3. Trace all constructor/init paths reachable from `loadDat`, which resets this tree before parsing.
4. If no static initializer/writer is found, capture the live manager tree after initialization and before/after DAT parsing, recording sentinel/root links and every node's U16 key/value.

Do not infer values from case IDs or unrelated local/cache trees.
