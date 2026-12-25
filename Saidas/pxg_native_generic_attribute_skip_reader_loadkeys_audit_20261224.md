# Native generic-attribute skip reader and loadKeys audit (2026-12-24)

## Scope and artifacts

Reviewed the successful native PE scan artifacts from workflow runs [51683918197](https://github.com/SmiteBoost/pokesprdat/actions/runs/51683918197) (artifact `17807758452`) and [51684122215](https://github.com/SmiteBoost/pokesprdat/actions/runs/51684122215) (artifact `17808428848`). Both completed all scanner self-tests and the executable scan successfully. The second artifact contains the expanded disassembly targets added in commit `54b44cea63730908edb54ab0b15794293af3b543`.

## Findings

### 1. `0x46FF70` is a stream-position skip helper

The generic parser's global-tree branch reads a U16 value from node `+0x22` at `0x29114F`, checks for `0xFFFF`, and otherwise passes the value in `edx` to `0x46FF70`.

The complete `0x46FF70–0x46FFA3` disassembly shows:

- It saves the incoming U16 in `ebx`.
- It tests a mode/state byte at stream object `+0x4D`.
- In the stateful branch, it reads the current position/offset from `+0x48`, adds the U16, and tail-jumps to `0x46FEE0`.
- In the alternate branch, it obtains a backing object from `+0x40`, calls `0x7DE8E4`, adds the U16 to the returned/current position, then tail-jumps to `0x46FEE0`.

This is strong evidence that the U16 is a byte-distance/position advance for the current input stream, not a ThingType ID or a sprite dimension. The exact lower-level seek contract is still pending inspection of `0x46FEE0` and `0x7DE8E4`; therefore this report does not publish a table of numeric values or claim that every value is a literal payload length independent of stream mode.

### 2. `0x28E880` is a ThingType initializer

The full function initializes a ThingType-like object: it stores a vtable, initializes inline/dynamic buffers and container sentinels, clears many fields, and writes category and ID from its incoming arguments to `+0x1C` and `+0x20`. Its own tree sentinel/root are initialized around `+0x210/+0x220/+0x228`. It is called by `loadDatExtra`, but its writes are relative to the ThingType object passed in `rbx`, not proof of global `g_things` skip-map population.

This reinforces the need to distinguish ThingType-owned structures from the manager-owned global U16 map used by the 120 generic parser cases.

### 3. `g_things.loadKeys` (`0x285760`) opens a resource named `key`

The registered callback builds the ASCII resource name `key`, resolves/opens it through helpers `0x45A440` and `0x45C700`, reads structured records, and invokes `0x2924B0` while processing record entries. It updates fields and vector-like storage relative to its incoming `this` pointer.

The disassembly of `0x285760` itself does not show direct writes to the manager tree at `+0x208/+0x210`; however, the per-record helper `0x2924B0` has not yet been classified. Thus `loadKeys` is now a concrete data-loading path to investigate, but it is not yet proven to populate the global generic-attribute map.

## Confirmed structure distinction

- Global generic-attribute map: manager-relative `g_things+0x208/+0x210`, U16 key at node `+0x20`, U16 skip/mode value at `+0x22`; searched by the 120 generic cases.
- Per-ThingType map/container: ThingType-relative fields at matching offsets; do not confuse these with the global map.
- `0x28CAD0` remains a per-ThingType string-keyed insertion helper and is not the global skip-map writer.

## Next static targets

The scanner has been extended to emit complete `.pdata`-bounded disassembly for `0x46FEE0`, `0x7DE8E4`, `0x2924B0`, `0x45C700`, and `0x45A440`, in addition to the existing targets. Review the next workflow artifact to establish (a) whether `0x46FEE0` performs a seek/skip and the precise stream semantics, and (b) whether `0x2924B0` inserts or builds the global key table.

No numeric values for the 120 cases have been recovered in this pass. Do not substitute guessed values or alter the partial DAT/SPR outputs.


### 4. `g_things.loadDat` explicitly resets the global skip-map tree

A second pass over the complete `.pdata`-bounded body of `loadDat` at RVA `0x28A7B0` confirms that its incoming `this` pointer is preserved in `r13` and the manager-owned tree is cleared before the DAT stream is parsed:

- `0x28A7D2`: `r13 = rcx` (the manager / `g_things` instance).
- `0x28A7E2`: loads the existing root from `[this+0x210]` and passes it to cleanup helper `0x2849A0`.
- `0x28A7EE`: forms the sentinel address `this+0x208`.
- `0x28A7F5`: clears `this+0x210` (root).
- `0x28A800` and `0x28A807`: resets the tree's left/right sentinel links to `this+0x208`.
- `0x28A80E`: clears the associated count/size field at `this+0x228`.

This ties the global tree lifecycle directly to `loadDat`: it is destroyed and reinitialized at the beginning of a DAT load. It does **not** identify the writer that repopulates it. The parser later consults this tree for the 120 generic attribute cases, while the only confirmed `0x28CAD0` insertion call remains the separate ThingType-owned string map.

This narrows the missing path: identify what populates the manager tree after this reset and before/during generic attribute parsing. `loadKeys` remains a candidate because it processes a resource named `key`, but its record helper `0x2924B0` still needs a bounded disassembly. The new scanner commit adds raw-backed windows for targets without `.pdata` entries; those windows are explicitly labeled as bounded code windows, not complete function bodies.


### 5. The `loadKeys` callback is a key-file reader, not the skip-map writer

The expanded scan provides the complete `.pdata`-bounded body for `loadKeys` at RVA `0x285760–0x285FC6`. Its flow reads and validates a separate key resource:

- `0x285794–0x2857F2` builds the resource name `key` and opens it through `0x45A440`.
- `0x2858AA–0x2858B8` creates a stream with `0x45C700`.
- `0x2858BD–0x28591D` reads header/checksum-related values and validates a checksum.
- `0x28592E–0x285966` reads record counts/fields; `0x285980–0x2859C9` iterates the record vector and calls `0x2924B0` per record.
- Error strings later in the function include invalid ThingType/category and missing-sprite diagnostics, consistent with key/index validation rather than generic DAT payload sizing.

The helper `0x2924B0–0x29253D` sets a per-record flag at `+0xA8`, compares/updates a field at `+0xA0`, and calls `0x2921B0`. Its positive-result path loads global pointer slot `0x1178990` and calls `0x287290` with an error/context object. This is a manager reference on an error path, not evidence of insertion into the manager tree at `+0x208/+0x210`. No tree-link writes or calls to the known ordered-tree insertion helper were found in `loadKeys` or its record helper.

Conclusion: `loadKeys` is not supported as the source of the 120 generic attribute skip-size entries. The key file may still carry a distinct mapping, but the global skip-map population writer remains unidentified. Do not conflate per-record fields with the manager tree or per-ThingType attribute map.


## Follow-up: exact seek contract and loadKeys record helper (2026-12-24)

The expanded disassembly resolves the lower-level seek behavior:

- `0x46FF70` computes `target = current_position + byte_count`. In the buffered/stateful stream mode it reads current position from `+0x48); in the alternate mode it obtains the current backing-stream position through `0x7DE8E4`.
- `0x46FEE0` performs the seek. In buffered mode it checks `target <= stream_size` at `+0x50` and writes the new position to `+0x48`. In backing-stream mode it calls the stream vtable seek method at `0x7DE958`; failure follows an error-reporting path.
- Therefore the non-`0xFFFF` U16 value is a fixed byte count to skip from the current position.
- The `0xFFFF` path branches to parser RVA `0x291530`, reads a U16 length through `0x470070`, then uses the same skip helper. This is a U16-length-prefixed payload, not a sentinel value to skip literally.

The `loadKeys` callback's record loop calls `0x2924B0`; that wrapper marks a per-record object at `+0xA8), updates its `+0xA0` key/reference and delegates to `0x2921B0`. It does not itself show writes to the global manager tree sentinel/root. The newly added scanner targets `0x2921B0`, `0x292540`, `0x287290`, and `0x46F640` to determine whether any deeper helper mutates the global tree or whether this is an unrelated key/resource cache.

Scanner extension commit: `eab2fbd2ee756c688ba31fa5d593a6029d277e7b`; workflow run [51688665767](https://github.com/SmiteBoost/pokesprdat/actions/runs/51688665767) is the follow-up native scan. Its artifact is pending at report time.

No global-tree key/value entries have been recovered in this follow-up. The 120 case IDs remain unresolved for their actual fixed byte counts or length-prefixed mode; do not infer values from the per-ThingType tree or from the unrelated `loadKeys` resource path.


## Follow-up: classify loadKeys helpers (2026-12-24, artifact 17810845794)

Workflow [51688665767](https://github.com/SmiteBoost/pokesprdat/actions/runs/51688665767) completed successfully. Its artifact includes complete disassembly for `0x2921B0`, `0x2924B0`, `0x287290`, and `0x292540`.

### 1. `0x2921B0` is cleanup/accounting, not skip-map insertion

The function walks reference-counted pointer arrays and nested allocations, clears entries, releases buffers/objects, and accumulates a byte-like total in `r12d`. It does not read or write the manager tree at `+0x208/+0x210`.

### 2. `0x2924B0` is a record/cache update wrapper

It sets byte `[rcx+0xA8]`, compares and replaces `[rcx+0xA0]`, calls `0x2921B0` for the previous value, then (when the returned amount is positive) calls `0x287290` with the global manager pointer loaded from the global slot. This is not a direct tree update.

### 3. `0x287290` operates a different manager cache

The helper traverses and updates structures rooted at manager offsets `+0xF8`, `+0x100`, `+0x108`, `+0x110`, and counters `+0x130..`. It inserts a 0x18-byte node through helper `0xD121B0` with `lea rcx,[rbx+0xF8]`. This establishes that the `loadKeys` path reaches a manager-owned cache at `+0xF8`, not the attribute skip tree at `+0x208/+0x210`.

### 4. `0x292540` is not the missing writer

It accesses manager globals/fields around `+0x2A0`, `+0x2A8`, `+0x2B8`, and `+0x2C8`, performs category/id and checksum-related validation, and resolves a cached object. No write to the skip tree fields was identified in this function.

### Conclusion

The `loadKeys` lead is now classified as a separate cache/resource-management path. It must not be cited as the source of the 120 dynamic-attribute skip values. The skip-map writer remains unresolved; the known reset in `loadDat` and reader in `0x28ECD0` still bracket an unlocated population path.

### Next static-analysis target

Trace all callers of generic tree insertion helper `0xD121B0` and other tree helpers, recording the effective `this` pointer passed at each call. Specifically search for call sites whose first argument is derived from the global manager base plus `0x208` (or whose root/header argument is `g_things+0x208`). A raw search for direct RIP-relative references is insufficient because the writer may pass an interior address to a generic helper. If no such call site exists, extend the search to indirect/vtable calls and constructor/helper callbacks.

Artifact: [17810845794](https://github.com/SmiteBoost/pokesprdat/actions/runs/51688665767).


## Follow-up: generic insertion caller census (2026-12-25)

The new scanner `pxg_scan_generic_tree_insert_callers.py` ran successfully in native workflow [51712680286](https://github.com/SmiteBoost/pokesprdat/actions/runs/51712680286), artifact `17819553409`.

### Results

- 101 direct call sites were found across the two examined generic insertion helpers.
- `0xD121B0` has one direct call site: `0x287410` in `0x287290`. Its `this` argument is `manager+0xF8`, confirming the separate cache already attributed to `loadKeys`.
- `0xEE1500` has 100 direct call sites. Three occur inside the ThingType parser `0x28ECD0`; their argument setup belongs to the parser's ThingType attribute-container construction, not proof of a manager-global skip-map insertion.
- Cross-correlating the 100 `0xEE1500` callers with functions that reference the global `g_things` pointer slot leaves three overlapping functions: `0x28ECD0`, `0x295430`, and `0x2B9F20`.
- `0x28ECD0` and `0x295430` are already classified as parser / per-ThingType paths. `0x2B9F20` is a new candidate requiring full disassembly: it loads the global manager pointer at `0x2BA650` and calls `0xEE1500` at `0x2BA90A`, passing `r12` (the loaded manager pointer) as the third insertion argument.

### Interpretation and limits

The `0x2B9F20` call is the first new cross-reference candidate that combines a global manager pointer with the generic insertion helper. This is **not yet proof** that it inserts into `g_things+0x208`: the insertion helper's argument contract and the function's full dataflow must be resolved. In particular, the current callsite context does not establish which manager substructure the insertion operation owns.

### Next action

The native scanner has been extended to include complete `.pdata`-bounded disassembly for `0x2B9F20` and the helper bodies `0xEE1500` / `0xD121B0`. Workflow [51716796861](https://github.com/SmiteBoost/pokesprdat/actions/runs/51716796861) is running; its artifact will determine whether `0x2B9F20` is the missing writer or another unrelated manager cache.

Artifact for the caller census: [17819553409](https://github.com/SmiteBoost/pokesprdat/actions/runs/51712680286).
