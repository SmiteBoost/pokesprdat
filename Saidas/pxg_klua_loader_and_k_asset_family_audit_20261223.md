# PXG .klua startup path and shared K-asset family audit

Date: 2026-12-23

## Findings

### 1. PXG bootstrap prefers `assets/init.klua` and falls back to `assets/init.lua`

The executable `pxgme.exe` was inspected as a PE64 image. Its bootstrap routine is at RVA `0xEF0530..0xEF2908` (raw offset `0xEEF930`). The routine contains RIP-relative references to:
- `assets/init.klua` at raw `0xF45839`, RVA `0xF47839`;
- `assets/init.lua` at raw `0xF45850`, RVA `0xF47850`.

The control flow calls the helper at RVA `0x460D00` with the `.klua` path, tests the returned status, and calls the same helper with the `.lua` path on the failure branch. This proves that `.klua` is the preferred bootstrap resource and ordinary `.lua` is a fallback. It does not by itself identify the bytes-to-Lua transformation.

### 2. The `Failed to load script` path matches upstream OTClient LuaInterface structure

PXG contains the string `Failed to load script '%s': %s` and a related exception message `Caught C++ exception from a lua_pcall: %s`. In upstream OTClient at commit `bce8cd213cf2e309137f3be5d4431a562626971c`, `LuaInterface::safeRunScript` catches an exception from `runScript` and emits the matching “Failed to load script” message. `runScript` calls `loadScript` and then `safeCall`; `loadScript` reads the resource buffer and calls `loadBuffer`; `loadBuffer` calls `luaL_loadbuffer`.

This is a strong structural analogue, not proof that the PXG fork uses identical internals. PXG has its own `LuaEngine` class and its own resource path, so the custom loader still needs to be disassembled.

Upstream reference files:
- `src/framework/luaengine/luainterface.cpp`
- `src/framework/luaengine/luainterface.h`
- `src/framework/core/resourcemanager.cpp`

### 3. The public K-prefixed asset family is shared with another client

SteamDB's Drakantos Playtest depot (3830121, build 23373506, last public update 23 May 2026) lists the same unusual family of asset extensions:
- `.klua` and `.klua32` (347 of each)
- `.krev` (one file, 18 bytes)
- `.kdat`, `.kidx`
- `.spr`
- plus `.kpng`, `.klml`, `.kttf`, `.klfont`, `.klminimap`, `.kotcm`, `.klmod`, `.klui`, `.kogg`, `.klpe`, `.kfrag`.

This supports the hypothesis that the K-prefixed extensions are part of a reusable proprietary client asset pipeline rather than a PXG-specific ad-hoc file scheme. It does not prove identical versions, encryption keys, compression wrappers, or byte-level file layouts between the games.

Public evidence:
- SteamDB Drakantos depot 3830121: `https://steamdb.info/depot/3830121/`
- SteamDB 23 May 2026 patch file list: `https://steamdb.info/patchnotes/23373506/`

### 4. The exposed `g_crypt.xorCrypt` is not yet linked to asset loading

PXG's executable registers `g_crypt.xorCrypt`, implemented as repeating-key byte XOR. Direct native call references found so far associate it with telemetry/ping and credential-related helpers. No call from the bootstrap or the identified script-loading path was found. The separate `xteaDec` symbols belong to network cryptography.

Therefore do not use XOR or XTEA to transform `.klua` files without a loader call-site or a native buffer cross-check.

## Remaining unknowns

1. Which code path reads the raw `.klua` bytes after the bootstrap's path lookup.
2. Whether the resource manager applies decryption, decompression, integrity checks, or a combination before the Lua compiler sees the bytes.
3. What the 18-byte `appbuild.krev` stores and how it participates in resource selection/integrity.
4. Whether `.klua32` is only a 32-bit Lua bytecode build or also has a distinct encryption/container header.
5. The relationship between the K-family asset format and the actual ThingType-ID/category tables in KDAT.

## Reproduction trail

- PE image: `pxgme.exe` in repository root.
- Bootstrap function RVA: `0xEF0530..0xEF2908`.
- Preferred/fallback strings: raw `0xF45839` and `0xF45850`.
- Common helper target: RVA `0x460D00`.
- Upstream OTClient reference commit: `bce8cd213cf2e309137f3be5d4431a562626971c`.

No `.klua` source was decrypted in this audit, and no final `things.spr` / `things.dat` is claimed.
