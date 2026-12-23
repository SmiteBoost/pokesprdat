# PXG init LuaJIT prototype tree and loader closure captures

Date: 2026-12-23

## Method

LuaJIT v2.1's writer in src/lj_bcwrite.c recursively serializes child prototypes before their parent, traversing child references in reverse KGC order. The reader in src/lj_bcread.c processes each prototype's KGC entries forward and pops one parsed child for every KGC_CHILD marker. Replaying those operations reconstructs the exact parent/child tree.

The lj_obj.h and lj_func.c contracts define the upvalue descriptor:
- 0x8000: local register in the parent closure.
- 0x4000: immutable capture.
- Low byte: local register slot, or inherited parent-upvalue index when the local flag is clear.

The new parser preserves each prototype's U16 upvalue descriptors so this audit does not infer captures from register use alone.

## Recovered tree

Both 64-bit and 32-bit init modules have 20 prototypes. Prototype 19 is the root initializer; prototype 0 is a child routine, not the root.

| Module | Encrypted bytes | Adler-32 | Root prototype |
|---|---:|---|---:|
| assets/init.klua | 8,320 | 71d5eae9 | 19 |
| assets/init.klua32 | 8,322 | 245ceaa7 | 19 |

The root's child KGC slots map the three loader closures as follows:

| Child prototype | Parent KGC slot | Root FNEW PC | Child method | Upvalue descriptor |
|---:|---:|---:|---|---|
| 1 | 29 | 41 | loadSpr | 0x8000 = local R0 |
| 2 | 28 | 43 | loadDat | 0x8000 = local R0 |
| 3 | 27 | 45 | loadDatExtra | 0x8000 = local R0 |

The same relationship holds in both architectures.

## Captured path prefix: resolved

The last writer of root register R0 before each FNEW is the same instruction:

- Root prototype 19, PC 8: KSTR A=0, D=4.
- Resolved literal: /assets/things/.

All three closures capture that exact local register. Therefore the native loader calls proven by the separate child-prototype disassembly become:

- g_sprites.loadSpr("/assets/things/things")
- g_things.loadDat("/assets/things/things")
- g_things.loadDatExtra("/assets/things/extra"), only when gameutil.isDevServer() returns true.

This is the default built-in path. Custom path APIs and command-line switches can alter resource-path configuration, so this does not prove every runtime session uses the built-in path.

## What this establishes

1. The loader closures are children of root prototype 19 in both builds.
2. Their upvalue 0 is a local capture of root register R0, not an inherited upvalue.
3. R0 is assigned the literal /assets/things/ at root PC 8 before the closures are created.
4. The default resource prefix passed to both the SPR and DAT native managers is therefore known exactly.

## What remains unresolved

- The Lua wrapper passes a base resource name without an extension. The native code still determines whether loadDat resolves this to .dat, .kdat, .kidx, a compound resource or another container.
- Custom-path precedence, normalization, fallback and duplicate handling are not yet reconstructed.
- The candidate native ThingType parser and helper readers still need complete field and dispatch mapping.
- This finding does not provide the ThingType category/ID manifest and does not generate a final matching things.dat.

Do not rename the KDAT payload to things.dat based only on the Lua-side base path.

## Reproduction

    py pxg_reconstruct_luajit_proto_tree.py --self-test
    py pxg_reconstruct_luajit_proto_tree.py

The Python CI runs the tree self-test, rebuilds the 64/32-bit outputs and uploads them as pxg-init-luajit-proto-tree.

## Upstream LuaJIT source contracts

- src/lj_bcwrite.c: recursive child-before-parent write.
- src/lj_bcread.c: KGC child stack-pop reconstruction.
- src/lj_obj.h: PROTO_UV_LOCAL and PROTO_UV_IMMUTABLE.
- src/lj_func.c: local vs inherited closure-upvalue binding.

Pinned upstream repository: https://github.com/LuaJIT/LuaJIT/tree/v2.1
