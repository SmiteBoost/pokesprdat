# Targeted LuaJIT bytecode disassembly: game-management animations

Date: 2026-12-23

## Why this module

The full literal-string index found these anchors in both animations.klua builds:

- Prototype 25: ThingCategory, getThingTypes and g_things.
- Prototypes 27 and 28: setEffectId and setMissileId.

These are the best currently identified Lua-side references to ThingType categories and effect/missile assignment.

## Reproducible disassembler

pxg_disassemble_animations_luajit.py decrypts both generic K resources, validates their size/Adler-32 envelope, parses LuaJIT v2, and disassembles prototypes 25, 27 and 28. It annotates C-field KGC/KNUM references, signed immediates and relative jump targets. It preserves raw instruction words and register operands.

Opcode numbering follows the BCDEF order from LuaJIT v2.1 src/lj_bc.h. The script is not a decompiler and does not attempt to reconstruct high-level control flow beyond direct relative branch targets.

## CI

The syntax workflow compiles the script, checks literal anchors and prototype bounds in both architectures, generates JSON/Markdown disassembly, and uploads it as pxg-animations-luajit-disassembly.

Reproduce locally:

    py pxg_disassemble_animations_luajit.py --self-test
    py pxg_disassemble_animations_luajit.py

## Interpretation limit

The disassembly can show operand values and how category strings/functions are referenced within these three prototypes. It does not automatically prove function return semantics, ThingType ownership, KDAT group ownership, or PXG-specific serialization grammar. Any mapping extracted from it still requires a cross-check against KDAT data and the client reader.


## Operand-mode correction (2026-12-23)

The LuaJIT v2.1 BCDEF mode table declares both `ADDVN` and `ADDNV` as `(dst, var, num)`, so **both** use the C field for the KNUM operand. The earlier local annotation treated the ADDNV-family constant as a B-field operand; that was incorrect. The disassembler now maps all ten ADDVN/ADDNV arithmetic opcodes to KNUM_C and removes KNUM_B.

Synthetic self-tests distinguish:
- GGET: KGC_D, with B=0.
- TGETS: KGC_C while B holds a register.
- KNUM: KNUM_D.
- ADDNV: KNUM_C while B holds a register.
- Biased jump: D=0x800A resolves to offset +10 and target PC 18 from PC 7.

The writer uses explicit line separators for JSON and Markdown output.
