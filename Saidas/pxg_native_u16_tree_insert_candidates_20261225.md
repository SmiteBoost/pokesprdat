# Audit of U16-key tree insertion candidates (2026-12-25)

## Scope

Inspected the successful native PE scan from workflow [51721203684](https://github.com/SmiteBoost/pokesprdat/actions/runs/51721203684), artifact `17823224697`, for the three candidates previously identified among callers of `0xEE1500`.

## Confirmed instruction-level facts

### `0x21EC30–0x21ECE1`

- `RCX` is copied to `RSI` at `0x21EC38`; this is the routine's receiver/containing object.
- A `0x28`-byte node is allocated through `0xEEF700`.
- The key is loaded as U16 from the input cursor and stored at `node+0x20`.
- A byte zero is written at `node+0x22`.
- `0x21E890` is called with the U16 key and appears to perform the tree search / insertion-position discovery.
- The generic RB-tree insertion helper `0xEE1500` receives `r9 = RSI+8` as the tree header and `rdx = node`.
- The receiver count at `this+0x28` is incremented after insertion.

### `0x21ECF0–0x21EDA1`

The same receiver-relative layout and insertion pattern are present: `this` in `RSI`, node allocation size `0x28`, U16 key at `+0x20`, byte zero at `+0x22`, header at `this+8`, count at `this+0x28`.

### `0x21F4C0–0x21F581`

This is a different node layout: it allocates `0x48` bytes, writes a pointer at `node+0x28`, initializes a string-like inline region at `+0x30/+0x38`, and stores the U16 key at `+0x20`. It is not a direct match for the target skip-map node layout and is lower priority.

## Interpretation and limits

The two `0x28`-byte routines are genuine U16-key RB-tree insertion methods. Their receiver-relative tree header at `this+8` resembles a standalone tree/container object. This is **not yet proof** that the receiver is the `g_things` manager or that `this+8` aliases `g_things+0x208`.

The current artifact does not establish the call sites that pass the receiver to `0x21EC30` / `0x21ECF0`. The next required analysis is a full executable call-xref scan for these two functions and their search helper `0x21E890`, followed by inspection of the caller's construction/receiver provenance. Do not classify them as the global skip-map writer until that identity is demonstrated.

The zero byte at `node+0x22` is also insufficient to recover a U16 skip size: the high byte at `+0x23` is not explicitly initialized in the visible routine. Do not infer a zero skip value from this store alone.

## Artifact

- Workflow: `51721203684` (success)
- Artifact: `17823224697`
- Artifact digest: `sha256:f6ab04a8b05c9a12243b18c290c7c3654390242254ced6f66c4ed6c9acf9e9f3`

## Status

The 120 generic attribute cases remain unresolved. No values were added to the DAT/SPR outputs.
