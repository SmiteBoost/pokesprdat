# PXG init LuaJIT loader disassembly: SPR, DAT and extra DAT

Date: 2026-12-23

## Validation

The generic K-resource transform and 8-byte size/Adler envelope were checked for both startup modules. Both parse as LuaJIT v2 bytecode with 20 prototypes.

| Module | Encrypted bytes | Chunk flags | Chunk name | Adler-32 |
|---|---:|---:|---|---|
| \`assets/init.klua\` | 8,320 | 8 (FR2) | \`@/assets/init.klua\` | \`71d5eae9\` |
| \`assets/init.klua32\` | 8,322 | 0 | \`@/assets/init.klua32\` | \`245ceaa7\` |

The targeted CI run validates the expected KGC strings inside prototypes 1, 2 and 3 for both builds and uploads the complete JSON/CSV/Markdown disassembly as \`pxg-init-loader-luajit-disassembly\`.

CI run: #85, commit \`1e7495a089b9e5aacb82e9e284be556b8b8ccc96\`, success.

## Recovered loader calls

The three small prototypes are unambiguous from their global lookups, constant strings and instructions.

### Prototype 1: sprite load

64-bit FR2:

| PC | Instruction | Meaning |
|---:|---|---|
| 0 | \`GGET A=0, D=0\` | Load global \`g_sprites\` into R0 |
| 1 | \`TGETS A=0, B=0, C=1\` | Get \`g_sprites.loadSpr\` |
| 2 | \`UGET A=2, D=0\` | Load upvalue 0 into R2 |
| 3 | \`KSTR A=3, D=2\` | Load literal \`things\` into R3 |
| 4 | \`CAT A=2, B=2, C=3\` | Concatenate upvalue 0 and \`things\` |
| 5 | \`CALL A=0, B=1, C=2\` | Call with one argument and zero results |
| 6 | \`RET0\` | Return |

### Prototype 2: DAT load

The same instruction shape is used, with the native receiver/method changed:

| PC | Instruction | Meaning |
|---:|---|---|
| 0 | \`GGET A=0, D=0\` | Load global \`g_things\` into R0 |
| 1 | \`TGETS A=0, B=0, C=1\` | Get \`g_things.loadDat\` |
| 2 | \`UGET A=2, D=0\` | Load upvalue 0 into R2 |
| 3 | \`KSTR A=3, D=2\` | Load literal \`things\` into R3 |
| 4 | \`CAT A=2, B=2, C=3\` | Concatenate upvalue 0 and \`things\` |
| 5 | \`CALL A=0, B=1, C=2\` | Call with one argument and zero results |
| 6 | \`RET0\` | Return |

### Prototype 3: development extra data

| PC | Instruction | Meaning |
|---:|---|---|
| 0 | \`GGET A=0, D=0\` | Load global \`gameutil\` |
| 1 | \`TGETS A=0, B=0, C=1\` | Get \`gameutil.isDevServer\` |
| 2 | \`CALL A=0, B=2, C=1\` | Call with no arguments and one result |
| 3 | \`ISF A=0, D=0\` | Test the returned boolean |
| 4 | \`JMP A=1, D=0x8006\` | Conditional branch in the loader path |
| 5 | \`GGET A=0, D=2\` | Load global \`g_things\` |
| 6 | \`TGETS A=0, B=0, C=3\` | Get \`g_things.loadDatExtra\` |
| 7 | \`UGET A=2, D=0\` | Load upvalue 0 |
| 8 | \`KSTR A=3, D=4\` | Load literal \`extra\` |
| 9 | \`CAT A=2, B=2, C=3\` | Concatenate upvalue 0 and \`extra\` |
| 10 | \`CALL A=0, B=1, C=2\` | Call with one argument and zero results |
| 11 | \`RET0\` | Return |

The test/branch direction is confirmed from LuaJIT v2.1's interpreter semantics:

- \`LJ_TISTRUECOND\` is defined as \`LJ_TFALSE\` in \`lj_obj.h\`.
- The \`ISF\` handler compares the source tag against that threshold and uses the truthy case to skip the following paired JMP.
- When \`isDevServer()\` returns true, PC 3 falls through to PC 5, skipping the paired JMP at PC 4 and executing \`g_things.loadDatExtra\`.
- When it returns false, PC 3 consumes the following JMP operand \`D=0x8006\`. With \`BCBIAS_J=0x8000\`, the relative offset is +6 from PC 5, reaching PC 11 (\`RET0\`) and skipping the extra-data load.

Thus \`loadDatExtra(root .. "extra")\` is called only when \`gameutil.isDevServer()\` returns true. The bytecode branch and the official VM handler agree.

## 32-bit and 64-bit equivalence

The method names, literal suffixes, prototype indices, instruction counts and call argument counts agree in both builds. The main register difference is the destination chosen for the concatenated path:

| Build | Upvalue result | Literal result | Concatenated path |
|---|---:|---:|---:|
| 64-bit FR2 | R2 | R3 | R2 |
| 32-bit | R1 | R2 | R1 |

This difference is expected from the LuaJIT frame layout. Upstream LuaJIT documents the call operands as \`RA = base\`, \`RB = nresults+1\`, \`RC = nargs+1\`:
- 64-bit FR2 call frame: \`src/vm_x64.dasc\`, \`BC_CALL\` handler, lines 4219-4227; arguments begin at \`BASE + RA*8 + 16\`.
- 32-bit call frame: \`src/vm_x86.dasc\`, \`BC_CALL\` handler, lines 5007-5016; arguments begin at \`BASE + RA*8 + 8\`.

References:
- https://github.com/LuaJIT/LuaJIT/blob/v2.1/src/vm_x64.dasc#L4219-L4227
- https://github.com/LuaJIT/LuaJIT/blob/v2.1/src/vm_x86.dasc#L5007-L5016

Thus \`B=1\` means zero return values and \`C=2\` means one argument. The concatenated value is the argument passed to the native loader in each build.

## What this establishes

1. The Lua startup layer routes sprite loading through \`g_sprites.loadSpr(upvalue0 .. "things")\`.
2. It routes ThingType DAT loading through \`g_things.loadDat(upvalue0 .. "things")\`.
3. It conditionally routes an additional resource through \`g_things.loadDatExtra(upvalue0 .. "extra")\`.
4. \`loadDat\` and \`loadSpr\` share the same captured path prefix and the same suffix, but are separate native methods.
5. \`loadDatExtra\` is a separate native path; it is not part of the ordinary \`loadDat\` invocation.

## Remaining unknowns

- The actual runtime value and origin of upvalue 0 have not yet been identified. The current result only proves that it is concatenated with the suffix.
- The native \`g_things.loadDat\` implementation has not yet been disassembled to determine whether it reads \`.kdat\`, \`.kidx\`, \`.dat\`, or a compound resource.
- The native \`g_things.loadDatExtra\` implementation and its wire format remain unknown.
- No final ThingType ID/category ownership or final DAT manifest is derived from these wrapper calls alone.

Do not rename the KDAT payload to \`things.dat\` based on this result. First resolve the native file-selection and parser contract.

## Reproduction

\`\`\`powershell
py pxg_disassemble_luajit_module.py --input assets/init.klua --prototype 2 --require-string things --require-string loadDat --require-string g_things
py pxg_disassemble_luajit_module.py --input assets/init.klua32 --prototype 2 --require-string things --require-string loadDat --require-string g_things
\`\`\`

The syntax workflow runs the six loader disassemblies for prototypes 1-3 in both architectures and uploads the full outputs in \`pxg-init-loader-luajit-disassembly\`.


## Next-step capture: root chunk / closure factory

Added prototype 0 of both startup chunks to the same CI artifact. The three loader functions (prototypes 1-3) use upvalue 0 for the shared resource prefix; prototype 0 is the root chunk and the most direct place to inspect closure creation, FNEW references and the capture of that upvalue.

The new root disassemblies are intended to answer:
- Which FNEW instructions instantiate prototypes 1, 2 and 3?
- Which parent registers/upvalues are captured by those closures?
- Where is the shared prefix value placed before closure creation?
- Is the prefix assembled by a string literal, config value, platform-specific directory or resource manager call?

No assumption is made about the actual prefix until the bytecode evidence is inspected. This does not yet identify the native file extension or loadDat file-selection behavior.
