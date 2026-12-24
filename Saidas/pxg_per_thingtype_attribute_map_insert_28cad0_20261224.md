# Per-ThingType attribute map insertion helper 0x28CAD0 (2026-12-24)

## Workflow evidence

- Native PE scan: [51682418972](https://github.com/SmiteBoost/pokesprdat/actions/runs/51682418972), success.
- Python syntax/self-tests: [51682418938](https://github.com/SmiteBoost/pokesprdat/actions/runs/51682418938), success.
- Artifact: `pxg-native-pe-loader-xrefs`, ID `17807467440`.
- Scanner commit: `fc78798cd9228cb48555470c83a8355e27a02812`, which added `0x28CAD0` as an explicit disassembly target.

## Callsite and arguments

ThingType parser `0x28ECD0` begins by saving incoming `rcx` as `r14`, then writes the current object's category and ID at `+0x1C` and `+0x20`. At callsite `0x290C65–0x290C7F`:

| Register | Value | Meaning supported by data flow |
|---|---|---|
| RCX | `&r14+0x208` | map/container embedded in the current ThingType |
| RDX | `r12` | current U16 attribute ID from parser dispatch |
| R8 | `&stack+0x140` | temporary whose first qword is the parsed value pointer |

The parser returns from the helper at `0x290C84` and continues processing the ThingType. This base is the current ThingType object, not the global `g_things` manager pointer loaded from slot RVA `0x1178990`.

## Helper behavior

Function `0x28CAD0–0x28CF17` is a generic ordered associative-container insertion helper:

- Allocates a `0x48`-byte node.
- Initializes the key/value storage at node offsets `+0x20/+0x30`.
- Compares the existing key range with the incoming key using helper `0xAE59A0`.
- Links the new node through `0xEE1500`.
- Increments the container element count at `+0x28`.
- Returns the inserted node/iterator state.

This is consistent with the per-ThingType map receiving parsed attribute values.

## Important distinction

There are two separate structures with superficially similar offsets:

1. The global manager's generic skip-size lookup tree, reached by loading `g_things` from pointer slot RVA `0x1178990`. Generic parser case handler `0x28EDD0` searches this manager-owned tree by U16 attribute key and reads the U16 payload mode/size from a node.
2. The per-ThingType attribute-value map embedded at `ThingType+0x208`, populated by `0x28CAD0` during parsing of a ThingType.

Therefore `0x28CAD0` is **not** evidence of insertion into the global skip-size tree and does not reveal any of the 120 generic payload sizes. The earlier tentative interpretation of this call as the manager skip-map insertion path is rejected.

## Next steps

- Trace the manager-owned tree lookup helper `0x28E770` to its matching insertion/update routine and all callers.
- Inspect `loadDatExtra` and manager initialization for a sidecar/table or a routine that populates the manager-owned skip-size tree.
- If no static source is found, capture the manager-owned tree at runtime after `loadDat` and `loadDatExtra`.
- Keep the 120 generic payload sizes unresolved until actual key/value entries or a complete serialized table are observed.

The experimental partial DAT/SPR is unchanged.
