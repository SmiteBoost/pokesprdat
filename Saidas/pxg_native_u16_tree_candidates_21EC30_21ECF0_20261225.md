# Candidate analysis: U16-key trees at 0x21EC30 and 0x21ECF0 (2026-12-25)

## Source artifact

- Workflow: [51721203684](https://github.com/SmiteBoost/pokesprdat/actions/runs/51721203684)
- Artifact: `17823224697` (`pxg-native-pe-loader-xrefs`)
- Artifact SHA-256: `f6ab04a8b05c9a12243b18c290c7c3654390242254ced6f66c4ed6c9acf9e9f3`
- Scanner output: `pxg_native_attribute_skip_map_xrefs_20261224/native_attribute_skip_map_xrefs.json`

## Findings

The two candidates `0x21EC30–0x21ECE1` and `0x21ECF0–0x21EDA1` are structurally very similar insertion wrappers:

- RCX is copied to RSI and used as the tree/container object.
- A node of `0x28` bytes is allocated through `0xEEF700`.
- The U16 key is loaded from the input record and stored at node `+0x20`.
- A zero byte is written at node `+0x22`.
- The insertion helper `0xEE1500` is called with R9 = RSI + 8 as the tree header and RDX = the new node.
- The container count at RSI `+0x28` is incremented.

This layout is a strong structural match for the global tree **if and only if** the receiver RSI is `g_things + 0x200`: then RSI `+8` is the known global sentinel/header at `g_things + 0x208`, and RSI `+0x28` is the known count field at `g_things + 0x228`. This is the most promising candidate found in the current insertion-caller census.

However, the current artifact does not establish the receiver identity at the callsites of these wrappers. Their `this` pointer comes from RCX; the function bodies do not themselves load the global manager pointer. We therefore **do not yet classify either function as the global skip-map writer**. The next required proof is a direct-call xref/caller trace showing the argument passed in RCX, ideally resolving it to `g_things + 0x200`.

The node initialization is also incomplete evidence for the skip-map payload: only the low byte at `+0x22` is explicitly zeroed in these wrappers. Do not infer a complete U16 value or publish skip sizes from this alone; inspect allocator `0xEEF700`, helper `0x21E890`, and all stores to node `+0x22/+0x23`.

## Separate candidate 0x21F4C0

Function `0x21F4C0–0x21F581` allocates a `0x48`-byte node, stores its U16 key at `+0x20`, initializes a pointer at `+0x28`, and uses `0x21E770`. Although it also inserts through `0xEE1500` with a header at RSI `+8`, its larger node layout and separate value initializer make it a different container type. It is not currently evidence for the parser's compact U16 key/value skip map.

## What is and is not established

Established:
- Two compact U16-key insertion wrappers use a container header at `this + 8`.
- Their count is at `this + 0x28`.
- This exactly matches the *relative offsets* of the global tree when `this = g_things + 0x200`.

Not established:
- That either wrapper receives `g_things + 0x200`.
- That the U16 at node `+0x22` is fully initialized to a meaningful skip length.
- Any actual key/value entries or the 120 dynamic-attribute skip lengths.

No DAT or SPR output was changed. Do not synthesize the missing skip-map entries from these candidates yet.
