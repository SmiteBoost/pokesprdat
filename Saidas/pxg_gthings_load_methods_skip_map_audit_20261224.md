# g_things load methods and skip-map xref audit (2026-12-24)

## Validation

The native PE scan workflow [51681367884](https://github.com/SmiteBoost/pokesprdat/actions/runs/51681367884) completed successfully. Artifact `pxg-native-pe-loader-xrefs` (ID `17806864888`, SHA-256 `7d7f76389c8b2b1c9006b4b88eb858f42cdd7dfca88c052783125a143940c788`) contains the 64-bit and 32-bit reports and the targeted tree/skip-map outputs.

The corrected 64-bit skip-map report now finds 183 code references to the global pointer slot RVA `0x1178990`. Its initial image qword is `0x1413B6C40`, pointing into `.bss` (raw size zero). The scanner correctly emits `not_file_backed` and zero object bytes. Do not interpret the old raw dump as object state.

## Confirmed tree layout and access paths

The targeted tree-field scan finds 13 accesses across five functions:

- `g_things+0x208`: tree header/sentinel.
- `g_things+0x210`: tree root.
- `0x242D00`: initializes the tree header and root fields; its observed `add [object+0x208/+0x210], rdx` instructions are relocation/fixup handling, not proof of populated entries.
- `0x28E770`: traverses the tree and performs a lookup path.
- `0x28ECD0`: ThingType parser reads the root at `+0x210` and header at `+0x208`.
- `0x295430`: another consumer reads the same tree fields.
- `0x28A7B0` resets the tree before loading: it calls recursive cleanup `0x2849A0`, zeros root `+0x210`, restores header links at `+0x218/+0x220` to `+0x208`, and clears `+0x228`.

## Load method boundaries and parser calls

The Lua registration function `0x285FD0` registers:

- `loadDat` -> `0x28A7B0`, exact PE runtime-function range `0x28A7B0–0x28B444`.
- `loadDatExtra` -> `0x287470`, exact PE runtime-function range `0x287470–0x28A2B9`.

Both paths call the ThingType parser `0x28ECD0`: `loadDatExtra` at `0x288239`, and `loadDat` at `0x28ACDC`. The extra loader also has parser calls through `0x28E880` at `0x288094`, `0x289464`, and `0x289566`.

This proves the correct load-method entry points and the tree reset/consumer paths. It does **not** yet identify the routine or serialized source that inserts the 120 generic attribute skip sizes. No skip-size values have been recovered from this scan, and the partial DAT/SPR outputs remain unchanged.

## Next investigation

1. Trace the direct and indirect callees of `loadDat` and `loadDatExtra` that handle the extra metadata stream; identify any call receiving the tree object or its root.
2. Follow the tree lookup helper `0x28E770` backward to its matching insertion/update helper and find every caller of that helper.
3. If the tree is populated from a sidecar/resource, recover its exact filename, record widths, key/value semantics and all entries; otherwise capture the live tree immediately after each load method.
4. Keep all 120 generic case sizes unresolved until supported by a complete table or runtime node capture.
