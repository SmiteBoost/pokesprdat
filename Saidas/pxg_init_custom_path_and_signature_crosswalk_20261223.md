# PXG init custom-things path and login signature crosswalk

Date: 2026-12-23

## Scope and source evidence

Inputs were decrypted with the verified generic K-resource Salsa20/8 transform. The selected LuaJIT v2.1 prototypes were checked against their 8-byte size/Adler-32 envelopes in both `assets/init.klua` / `assets/init.klua32` and `assets/modules/menu_login/protocollogin.klua` / `.klua32`.

Relevant artifacts:
- `Saidas/pxg_init_loader_luajit_disassembly_20261223.md`
- `Saidas/pxg_g_things_lua_surface_audit_20261223.md`
- CI artifact `pxg-init-loader-luajit-disassembly`
- CI artifact `pxg-g-things-api-disassembly`

## 1. Native SPR and DAT loader entry points

The init bytecode uses separate managers and methods:

- Prototype 1: `g_sprites.loadSpr(path_prefix .. "things")`.
- Prototype 2: `g_things.loadDat(path_prefix .. "things")`.
- Prototype 3: `g_things.loadDatExtra(path_prefix .. "extra")`, only when `gameutil.isDevServer()` returns true.

The last branch direction is verified from LuaJIT v2.1 VM semantics, not inferred from the opcode name alone. The `ISF` handler skips the paired `JMP` for a truthy result; when `isDevServer()` is true, execution falls through to the extra-DAT call. When false, the `JMP` with `D=0x8006` targets `RET0` and skips it.

## 2. Custom things/assets path configuration

Init prototype 19 establishes the following globals and defaults:

| Global / constant | Initial value |
|---|---|
| `CUSTOM_ASSETS_PATH` | `nil` |
| `CUSTOM_THINGS_PATH` | `nil` |
| built-in things path | `/assets/things/` |
| alternate data path | `/mydata/` |

At bytecode PCs 5 and 7, the initializer sets `CUSTOM_ASSETS_PATH` and `CUSTOM_THINGS_PATH` to nil. PCs 8 and 9 load the two path literals. These defaults are distinct from the later custom path setup functions.

The initializer registers the following globals as closures:

| Function | Purpose indicated by its name |
|---|---|
| `setupCustomThingsPath` | initialize custom things path configuration |
| `getCustomThingsPath` | retrieve custom things path configuration |
| `addCustomThingsPath` | add a custom things path |
| `removeCustomThingsPath` | remove a custom things path |
| `setupCustomAssetsPath` | initialize custom assets path configuration |
| `getCustomAssetsPath` | retrieve custom assets path configuration |
| `addCustomAssetsPath` | add a custom assets path |
| `removeCustomAssetsPath` | remove a custom assets path |
| `globalInit` / `globalTerminate` | module lifecycle callbacks |

The same prototype defines CLI option tables:

| Resource family | Option table entries |
|---|---|
| Things | `-things`, `-custom-things-path`, `-ctp` |
| Assets | `-assets`, `-custom-assets-path`, `-cap` |

This confirms a configurable path layer for both the ThingType data and general assets. The exact path precedence, normalization and deduplication rules are not yet assigned because the child closures still need to be disassembled and followed to their native resource calls.

## 3. Login protocol carries separate DAT and SPR signatures

Login prototype 4 in `protocollogin.klua` performs the following operations:

- `g_things:getDatSignature()` and then `OutputMessage:addU32(...)`.
- `g_sprites:getSprSignature()` and then `OutputMessage:addU32(...)`.

These are two independent U32 fields; the script does not derive the DAT signature from the SPR signature or vice versa.

The same prototype has a protocol-version branch around the numeric threshold 971 that controls a separate `getClientVersion()` U32 field. The DAT and SPR signature calls occur after that branch and are therefore distinct from the conditional client-version field.

## 4. What this means for the reconstruction

- The runtime loader explicitly separates SPR from DAT; `g_sprites` and `g_things` have separate APIs and signatures.
- The root path is not necessarily a fixed `assets/things` directory: custom things paths are registered as independent globals and have CLI flags `-ctp` / `-custom-things-path`.
- The native `loadDat`/`loadSpr` implementations remain the conversion points. This Lua analysis identifies their call sites and path controls but does not reveal their C++ parsing logic.
- A partial SPR built under `assets/things` is not automatically paired with the right DAT if custom path configuration changes the resource root.

## 5. Next verification

1. Disassemble all prototypes of `assets/init.klua` and `.klua32`, then map the child prototypes referenced by the eight custom path closures.
2. Determine the exact order and normalization of custom paths (append/prepend, duplicate handling, fallback behavior).
3. Follow the native registration and implementation of `g_things.loadDat`, `g_sprites.loadSpr`, `getDatSignature` and `getSprSignature` in both PE builds.
4. Compare those native paths with the physical KDAT/KIDX parser and only then build a production ThingType manifest.

Do not use this report as evidence that a final `things.dat` has been generated or that KDAT groups have been assigned to final Item/Creature/Effect/Missile ThingTypes.