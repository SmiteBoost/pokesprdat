# LuaJIT callers of the native g_things API

Date: 2026-12-23

## Verified callers and literal API names

The full literal-string index identifies these independent Lua-side call sites:

| Module | Prototype | KGC anchors | What is established |
|---|---:|---|---|
| `assets/init.klua` / `.klua32` | 2 | `g_things`, `loadDat`, `things` | Calls `g_things:loadDat(things .. root)` during startup. |
| `assets/init.klua` / `.klua32` | 3 | `g_things`, `loadDatExtra`, `extra`, `gameutil`, `isDevServer` | Calls `g_things:loadDatExtra(extra .. root)` only when `gameutil.isDevServer()` is true. |
| `assets/init.klua` / `.klua32` | 7 | `g_things`, `g_sprites`, `liveReload` | Runtime live-reload / item-collision UI path references the global managers. |
| `assets/initlib.klua` / `.klua32` | 8 | `g_things`, `g_sprites`, `enableLiveReload`, `liveReload` | Startup/live-reload option path references both native managers. |
| `assets/init.klua` / `.klua32` | 19 | `addCustomThingsPath`, `setupCustomThingsPath`, `getCustomThingsPath` | Manages additional things resource paths; this may affect which DAT/SPR pair is loaded. |
| `assets/modules/menu_login/protocollogin.klua` / `.klua32` | 4 | `g_things`, `getDatSignature`, `g_sprites`, `getSprSignature` | Login protocol reads the DAT and SPR signatures from the native managers. |
| `assets/modules/game_management/animations.klua` / `.klua32` | 25 | `ThingCategory`, `getThingTypes`, `g_things` | UI enumeration of Missile/Effect/Creature ThingTypes; not the parser. |

## Why these callers matter

They establish that the client exposes at least the Lua-visible native methods `loadDat`, `loadDatExtra`, `getDatSignature`, `getSprSignature`, `getThingTypes` and live-reload methods on or near the global `g_things` / `g_sprites` managers.

The startup wrapper confirms two DAT inputs: the ordinary `things` resource and a developer-server-only `extra` resource. The custom things-path helpers also show that the client can modify resource search paths, which may affect resolution of those files.

## Limits

The Lua wrappers do **not** reveal the C++/native parsing implementation behind `loadDat` and `loadDatExtra`. They do not prove the ThingType record grammar, category ordering, per-group ownership, or numeric mapping from KDAT objects/groups to final DAT IDs. The login signature getters verify only that the managers expose signatures; they are not parsers.

The CI workflow disassembles these callers in both 32-bit and 64-bit builds, checks their required literal anchors, and uploads the JSON/CSV/Markdown outputs as `pxg-g-things-api-disassembly`.

