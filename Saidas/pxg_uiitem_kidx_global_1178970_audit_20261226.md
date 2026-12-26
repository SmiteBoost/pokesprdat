# UIItem KIDX global RVA 0x1178970 audit (2026-12-26)

## Result

Native PE workflow [51897667014](https://github.com/SmiteBoost/pokesprdat/actions/runs/51897667014) completed successfully; artifact `17893670405` was inspected (PE64). The xref export contains 12 references to global RVA `0x1178970` across six functions.

The strongest new resource-loader/cache candidate is function `0x287470`. It reads a version field from the object referenced by the global, calls KIDX fallback `0x29C9F0`, and updates category-indexed pointer storage. The UIItem renderer `0x292540` and consumer `0x28DC40` independently pass the same global object to resolver `0x29D2F0`.

## RVA 0x287470: loader/version and category storage path

- At `0x2882A9`, the function loads the pointer stored at global `0x1178970`, then reads a U32 at object+8 and compares it with a U16 value obtained from the current input. The surrounding error-formatting path contains the text fragments "sprite version %d is different", supporting a version-compatibility check associated with this global object.
- At `0x28844E`, it loads the same global pointer into RDX and calls `0x29C9F0` with KIDX in the remaining arguments. This is a direct fallback/resource-read call from the larger routine.
- At `0x2884C9`, it loads another global pointer and computes a category-indexed slot using `category * 0x38 + 0x60`; it then passes that slot to a helper and replaces/updates three pointer fields in the returned structure. This is evidence of category-partitioned storage or registration, but the exact structure type and ownership contract are not yet established.
- At `0x28866A` and subsequent instructions, it loads the global pointer and passes it into another helper while processing entries from an input collection. The exact semantic role of that helper remains unresolved.

## Other global consumers

- `0x28A7B0` reads the global object, accesses a collection pointer at +`0x70`, walks linked nodes, and releases referenced objects from each node's vector. This looks like collection cleanup/teardown, but no constructor/initializer was identified from this xref alone.
- `0x28DC40` and `0x292540` both pass the same global pointer as RDX to `0x29D2F0`; the latter is the UIItem ThingType renderer. This independently ties the global manager/context to both rendering and resource-resolution paths.
- `0x2AF2E0` uses the global pointer to inspect a field at +8 and branches on its value while handling a separate object/resource path. Its relationship to the Item KIDX cache is not yet established.
- `0x3AF590` invokes a sequence of cleanup functions, then clears pointer-sized fields around +`0xD8`..+`0xE8` on the object loaded from the global. This is consistent with teardown/cleanup, not proof of initialization.

## Conclusion and next target

The strongest new candidate is `0x287470`: it performs a version check against the object at global `0x1178970`, calls native KIDX fallback `0x29C9F0`, and updates category-indexed storage. The global is therefore part of a broader resource-loading/cache-management context used by the UIItem renderer and KIDX resolver.

Still unproven: the constructor/initializer of the global object; the exact type and ownership of the category slots; whether `0x287470` populates the exact cache searched by `0x29D2F0`; and the runtime result for ThingType 100 / KIDX 2.

Next static targets: inspect the full control/data flow and direct callers of `0x287470`; inspect helper `0x287030`; inspect the helper called at `0x2884E8` and callee `0x29C9F0` in the context of `0x287470`; then search for writes/initialization of global RVA `0x1178970`, not only reads. Keep the spatial-grid branch paused.

No runtime capture was performed and no production DAT/SPR data was modified.
