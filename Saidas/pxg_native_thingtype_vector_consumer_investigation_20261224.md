# Native ThingType sprite-reference consumer investigation

Date: 2026-12-24
Repository: `SmiteBoost/pokesprdat`
Binary baseline: repository-root `pxgme.exe` (PE32+, image base `0x140000000`)
Evidence: native PE loader xrefs artifact `17724482618`; reports `pxg_native_pxgme_updated_binary_revalidation_20261223.md`, `pxg_native_thingtype_kidx_ab_reader_20261223.md`, and `pxg_native_thingtype_parser_callers_20261223.md`.

## Separate the two vector layers

The current evidence identifies two different vector structures. They must not be conflated:

1. **ThingTypeManager category vectors:** native getter at RVA `0x285070` computes `this + 0x60 + category * 0x18`. Category offsets are Item `+0x60`, Creature `+0x78`, Effect `+0x90`, Missile `+0xA8`. This returns the category's collection of shared ThingType pointers.
2. **Per-ThingType frame-reference vector:** the parser stores the parsed KIDX/A/B records inside each ThingType at `+0xB0`, with vector begin/end/capacity fields at `+0xB0/+0xB8/+0xC0`. Each native entry is 12 bytes: three U32 fields (KIDX, zero-extended A, zero-extended B).

The manager getter therefore identifies how to find a ThingType by category and ID; it does not itself resolve any frame KIDX stored inside that ThingType.

## Confirmed parser contract

The parser at RVA `0x28ECD0` reads each frame reference as `U32 KIDX | U16 A | U16 B` (8 bytes from the input stream) and stores it as `U32 KIDX | U32 A | U32 B` (12 bytes in native memory). The tuple count is the product of the five U8 pattern/count fields at ThingType offsets `+0x70`, `+0x74`, `+0x78`, `+0x7C`, and `+0x80`.

The parser copies the KIDX value; the read/store loop does not dispatch low and high namespaces. Both namespaces therefore enter the same per-ThingType vector and must be distinguished by a later consumer or helper.

The observed namespace ranges remain:
- Low KIDX `0..2966`: pointer namespace for KDAT object segments (KIDX 2 remains unresolved in the physical segment map).
- High KIDX `2967..294903`: SPR parent namespace.

These ranges are established by the corrected structural exports; their native runtime dispatch semantics are not yet established.

## Static search result and its current limit

The native PE scanner already contains a broad operand scan for memory displacements `+0xB0`, `+0xB8`, and `+0xC0`. It excludes RIP-relative and indexed operands, records the base register, access size, instruction RVA, and containing runtime-function bounds. A displacement hit alone is not proof that the base register is a ThingType pointer.

The previously downloaded native PE artifact `17724482618` predates the complete field-consumer disassembly export, so it cannot be used to enumerate or classify those candidate functions. The scanner was extended in commit `9cda8a5b1bb7324ead09d5c07aa86e84582aa36e` to export every containing function's full disassembly in `thingtype_vector_field_functions.json`, alongside the existing candidate CSV/JSON. This output is required to follow the base register back to the ThingType pointer and inspect the surrounding loops/calls.

No consumer RVA or low/high dispatch branch is claimed from the current artifact. The namespace-bound immediate scan returned zero hits for `0xB97`, `0x47FF8`, and `0x47FF7`; this is only a narrow negative result because bounds may be loaded from data or computed indirectly.

## Next static analysis

1. Re-run `pxg_scan_native_pe_loader_xrefs.py` against the checked-in `pxgme.exe` to produce `thingtype_vector_field_xrefs.json/csv` and the new `thingtype_vector_field_functions.json`.
2. For each candidate function, inspect the base-register provenance. Promote a hit to a ThingType consumer only when the base is demonstrably the ThingType object (for example, passed from a ThingType getter or loaded from a category vector slot).
3. Trace callers and callees around confirmed reads at `+0xB0/+0xB8/+0xC0`. Look for KIDX bounds checks, pointer-table indexing, object recursion, and SPR-parent lookup.
4. Keep separate branches for low KDAT-object KIDX and high SPR-parent KIDX only when the machine code proves the dispatch. Do not infer dispatch from the numeric ranges alone.
5. Once the resolver is understood, use a narrowly targeted Frida hook at the actual consumer to confirm a few representative low, high, and mixed-group cases. A new generic parser capture is not needed for this static phase.

## Current conclusion

The parser's per-ThingType reference vector and the manager's four category vectors are now clearly separated. The remaining blocker is not how the parser stores KIDX/A/B; that is known. The blocker is the native code that consumes each ThingType's `+0xB0` vector and resolves its KIDX values into KDAT objects or SPR parents. No final SPR/DAT pair is produced by this investigation.


## First full-scan metrics and artifact correction (2026-12-24)

The run from scanner commit `9cda8a5b1bb7324ead09d5c07aa86e84582aa36e` completed successfully and the generated Markdown report records:

- 17,294 memory-operand candidates across offsets `+0xB0/+0xB8/+0xC0`.
- 2,539 containing functions with full disassembly generated by the scanner.
- 0 truncated containing-function disassemblies.
- The candidate CSV shows 13,120 occurrences based on `RSP`, which are predominantly stack-local false positives and cannot be treated as ThingType accesses.
- Removing the obvious `RSP/RBP` base-register cases leaves 3,948 instructions across 1,109 functions. This is only a triage filter: a non-stack base register still does not prove a ThingType pointer.
- 81 non-stack functions touch all three offsets; this is a useful shortlist for full-context inspection, not a confirmed consumer set.

The first artifact did not contain `thingtype_vector_field_functions.json` because the workflow's upload-artifact allowlist omitted that path, even though the scanner had generated it. This was corrected in commit `a4e165263a23811f49994a17ad6c31132ee2f167` by adding the JSON to the workflow artifact paths. Workflow run 26 is the validation run for that correction. Do not classify any candidate function until its full instructions and base-register provenance are available from that artifact.

The current metrics are a first-pass static scan of the checked-in PE. They are not evidence that all 17,294 operands refer to ThingTypes, and the 81-function shortlist must not be labeled as the KIDX resolver without further machine-code proof.


## Full-context artifact triage: offset collisions confirmed (2026-12-24)

Workflow run 26 completed successfully (run ID `51600258008`, artifact ID `17773956858`). The corrected ZIP contains `pxgme/thingtype_vector_field_functions.json` (139,940,296 bytes), with 2,539 function records and full instruction sequences. The export has no truncated function records, so this is now the first artifact suitable for base-register and local-control-flow triage.

Initial inspection confirms why displacement-only matching is unsafe:

- Function RVA `0x780C0..0x79397` reads `[RBX+0xB0]` as a pointer to a secondary structure, then reads fields such as `[RCX+4]` and `[RDX+0x20]`. The access pattern is not the ThingType vector header contract by itself; this is not promoted as a KIDX consumer.
- Function RVA `0x86C30..0x872AA` initializes a sentinel-like linked structure at `RSI+0xB0`, clears `RSI+0xC0`, walks nodes through the first qword of each node, and reads node fields around `+0x28/+0x30`. It also reads pattern/dimension-like fields on the base object. This is a concrete offset collision with a non-vector/list-shaped use and must not be labeled the KIDX resolver based on offsets alone.
- The broad non-stack filter still yields 1,109 functions. Even a function touching all three offsets is only a candidate until the base register is proven to be the parsed ThingType pointer and the code is shown to read 12-byte KIDX/A/B records.

These two functions are negative triage examples, not claims about the exact C++ class names. No KIDX consumer, low/high namespace dispatch, or KDAT-to-SPR resolver is identified yet. Next analysis must prioritize provenance of the candidate base pointer (getter/category-vector slot or parser destination) and evidence of record iteration/stride 12, rather than sorting by offset frequency.


Further triage examples from the same artifact:

- RVA `0x83430..0x8390D` has the shape of a generic dynamic-array growth/cleanup routine: it compares begin/end/capacity at `+0xB0/+0xB8/+0xC0`, allocates/copies storage, and rewrites those three pointers. Its inspected path manages container storage; it does not expose KIDX/A/B element interpretation. This is a vector-layout match, not a KIDX resolver.
- RVA `0x7A880..0x7ABE2` interprets values at `+0xB0/+0xB8/+0xC0` as floating-point inputs, another unrelated offset collision.

The practical filter must therefore go beyond identifying a three-pointer vector header: it must establish that the container belongs to the parsed ThingType and that a caller/callee consumes its elements as 12-byte records. Generic allocator/vector helpers should be followed only when a caller supplies a proven ThingType base.


## Confirmed ThingType frame-reference consumer at RVA 0x28DC40 (2026-12-24)

The full-context artifact from workflow run 26 contains a decisive consumer candidate at RVA `0x28DC40..0x28E27C`. This is promoted from candidate to **confirmed reader of the per-ThingType frame-reference vector** based on the following instruction-level chain:

1. The function receives the object pointer in `RDX` and preserves it as `R14` (`0x28DC53: mov r14, rdx`). It reads the same pattern/count fields previously established by the parser at `ThingType+0x70`, `+0x74`, `+0x78`, `+0x7C`, and `+0x80` to calculate a frame-reference index.
2. It loads vector end from `[R14+0xB8]` and begin from `[R14+0xB0]`, computes the byte span, and converts it to a count of 12-byte entries. The arithmetic is `(end-begin)/4/3`; the second division uses the 64-bit reciprocal constant `0xAAAAAAAAAAAAAAAB`.
3. It checks the computed index against that count, then forms the record address as `begin + index*12`: `lea rax,[rax+rax*2]` followed by `lea r15,[r8+rax*4]`.
4. It reads the first U32 at `[R15]` into `R8D`, which is the KIDX field, and calls `0x14029D2F0` (RVA `0x29D2F0`). The call also receives the ThingType ID/category-related values and the ThingType's `+0xA0` field. This is the first statically proven handoff of a stored KIDX to a downstream resolver-like function.
5. On the subsequent successful path, it passes `R15+4` to RVA `0x23E870`, corresponding to the remaining A/B words in the 12-byte native record. This places A/B handling downstream of the KIDX lookup.

The same function has an error path that constructs the message `invalid sprite index %d for thing %d`, supporting the interpretation that this routine is selecting a sprite frame for a ThingType. The index bounds check and 12-byte stride are independent structural confirmation; this is not a displacement-only match.

### What is and is not established

- **Established:** RVA `0x28DC40` reads the ThingType frame-reference vector, computes the selected 12-byte record, extracts its U32 KIDX, and passes that KIDX to RVA `0x29D2F0`.
- **Not yet established:** whether `0x29D2F0` dispatches low KDAT-object KIDX versus high SPR-parent KIDX, whether it recursively expands KDAT objects, or the exact meaning of A/B.
- **Next:** the scanner now exports the complete disassembly of every direct callee invoked by `0x28DC40` to `thingtype_kidx_consumer_callees.json`. Inspect RVA `0x29D2F0` first, then follow any helper it calls for namespace checks, KDAT lookup, SPR parent lookup, and recursion. Workflow artifact upload was extended for this output in commit `c5750ee8932013e581a28eafea58839eb3bcb03f`; scanner export was added in `6e4e7aa4ab726c568a00f8281cc6eb00756ff9da`.


## First downstream KIDX resolver body inspected (2026-12-24)

Evidence: native PE workflow run `51604586828` (successful), artifact `17776396856`, binary `pxgme.exe`, scanner commit `6b46501dab2419cef7fcd7c4733c2a91652b87ba`.

The corrected artifact now resolves the consumer range without relying on the failing primary lookup: `0x28DC40..0x28E27C`, 1,596 bytes. It exports 17 direct callees; the important target `0x29D2F0` is a real PE runtime-function entry, range `0x29D2F0..0x29D8A2` (1,458 bytes), decoded completely with no truncation. The two consumer callsites are `0x28DD61` and `0x28DFB5`.

### What the resolver body proves

At entry, `0x29D2F0` receives the KIDX in `R8D` (copied to `EBX`), an output pointer in `RCX`, a manager/index structure in `RDX`, and a further pointer in `R9`. It uses the KIDX as a key in a lookup structure:

- It selects a per-key bucket using the supplied index metadata and a modulo/division operation.
- It follows a collision chain and compares the node's key at `[node+8]` with the requested KIDX.
- A second linked-list path is used when the primary bucket structure is unavailable.
- On a successful lookup, it selects an entry from the resolved object's pointer array, allocates an output buffer, and copies the selected byte payload into that output. The success path stores the resulting buffer pointer through the caller's output pointer.
- If lookup fails, it calls `0x29C9F0` with the KIDX and associated ThingType/category/context values. This helper has not yet been disassembled in the current artifact.

This establishes that `0x29D2F0` is a keyed native lookup plus payload materialization path, rather than merely a trivial integer-to-sprite arithmetic conversion.

### What remains unproven

The body does **not** expose an explicit comparison against the observed namespace boundary `2967` (`0xB97`) or the upper KIDX bound. It does not yet prove that low keys are KDAT object IDs, that high keys are SPR parent IDs, or that the missing-key helper recursively expands KDAT objects. The lookup's internal data structure may encode the namespace indirectly; that requires tracing its initialization/population and the failure helper.

The function at `0x23E870` is downstream of successful KIDX lookup and consumes the remaining A/B words plus image/frame metadata while manipulating packed pixel values. It is consistent with placement/cropping or image composition, but A/B semantics must not be assigned from this alone.

### Next static targets

1. Disassemble `0x29C9F0` and its direct callees; this is the immediate missing-key path.
2. Trace writes/population of the bucket table and fallback linked list used by `0x29D2F0`; determine whether key ranges are stored separately or normalized before insertion.
3. Inspect the manager/index object passed in `RDX` and the pointer passed in `R9` at the two consumer callsites.
4. Follow the object payload layout used by the successful copy path, then correlate it with KDAT object records and SPR parent payloads.
5. Only after static narrowing, add a bounded runtime observation of the resolver for representative low, high, and mixed ThingType groups.

No final SPR/DAT output is claimed. The lookup body is now inspected, but the low/high namespace semantics, missing-key recursion, payload layout, and A/B meaning remain blockers.


## Missing-key fallback `0x29C9F0`: indexed file loading and decompression path (2026-12-24)

Static evidence: full function disassembly in the native PE artifact from workflow run `51604586828`, artifact `17776396856`. The function range is `0x29C9F0..0x29D2E9` (2,297 bytes; 479 decoded instructions). The confirmed ThingType KIDX consumer's lookup-miss branch at `0x29D676` calls it with the requested KIDX and context/output arguments.

### Confirmed behavior from the body

- A zero KIDX returns a null output immediately.
- The function derives two 16-bit values from calls through the supplied resource/context object, combines them into a small temporary key structure, and computes an additional 32-bit derived value using XOR with `0xBABACA11`.
- It consults global cached state keyed by that derived value; if the entry is not already available, it performs another lookup/load path.
- It invokes `0x8093B0` with a data pointer, size and related metadata. On the success path it stores the newly built resource object through the caller's output pointer.
- Embedded diagnostic strings assembled directly by immediate operands decode to **"file not found for index: %d"** and **"failed to uncompress data"**. These strings, together with the load call and error paths, identify this as an indexed file/resource loading and decompression fallback, rather than a simple KIDX arithmetic conversion.

### Interpretation boundary

This materially narrows the resolver: a cache miss in `0x29D2F0` can fall through to an indexed file/resource loader that attempts to retrieve and decompress data. It is consistent with a KDAT-backed object/resource path, but the current disassembly alone does **not** identify the file format or prove that the loaded data is a KDAT object. It also does not prove recursive expansion of low KIDX references, nor does it show the low/high namespace boundary at 2967.

### Reproducibility improvement

Scanner commit `c6422bf4000ce77dc57145bff3dd08b68e26b8a3` adds a dedicated export of `0x29C9F0` and its direct callees to `thingtype_kidx_fallback_callees.json`. Workflow allowlist commit `2c3ff8249a1abd2c4e4e547882bee391394f53fe` includes the file in the artifact. The scanner workflow is run `51609021847`; its artifact must be checked before promoting the new export as CI-validated.

Next: inspect direct callees for resource identity, file selection and decompression; then trace who populates the cache/table consumed by `0x29D2F0`. Do not label the loaded resource as KDAT until its bytes/layout are correlated with the independently parsed KDAT corpus.


### Follow-up: the fallback reads an encoded binary header (2026-12-24)

The previous artifact also contains the complete bodies of helper functions `0x470070..0x470122` and `0x470130..0x4701E1` in `called_functions.json`. Their instruction sequences clarify the first part of `0x29C9F0`:

- `0x470070` reads a U16 from a stream-like object. It either advances a cursor at object offset `+0x48` and reads from the buffer at `+0x58), or invokes the object's read callback.
- `0x470130` follows the same pattern for a U32.
- `0x29C9F0` invokes the U16 reader twice and XORs each result with `0xFACE`; it then invokes the U32 reader and XORs that result with `0xBABACA11`.

Therefore, the key material is being parsed from a binary stream and decoded, not simply calculated from the KIDX. The resulting values feed the cache/resource lookup and subsequent load/decompression path. This is consistent with an encoded resource/index record, but the exact format and its relationship to KDAT remain unknown. The stream helper evidence is from the already-published native PE artifact; the new dedicated fallback-callee export is still being validated by workflow run `51609021847`.


### Follow-up: byte-stream reads, resource metadata transform, and load wrapper (2026-12-24)

The dedicated fallback-callee export is now confirmed in successful workflow run `51609042100`, artifact `17776324658` (scanner commit `c6422bf4000ce77dc57145bff3dd08b68e26b8a3`; workflow allowlist commit `2c3ff8249a1abd2c4e4e547882bee391394f53fe`). The report contains the full `0x29C9F0..0x29D2E9` body (2,297 bytes, 479 instructions, no truncation) and 35 direct callees. The other run, `51609021847`, also passed the scanner tests but its artifact predates the upload-allowlist change and does not contain the dedicated fallback file; use artifact `17776324658` for this analysis.

New instruction-level observations:

- `0x46FCA0..0x46FDB0` reads bytes from the stream-like object into a caller-provided output buffer. In buffer-backed mode it advances the cursor at object offset `+0x48` and reads from the data pointer at `+0x58`; the alternate path invokes a callback. This is a byte-read helper, not the decompressor.
- At callsite `0x29CB5A`, `0x29C9F0` invokes `0x46FCA0` with the stream/context object, destination buffer, a length/count value, and a final argument of 1. It then derives a value from the returned 64-bit result: the low dword is XORed with `0xDEADBEEF`; when the 16-bit mode field equals 4, the high dword is XORed with the previously read U32 and `0xBABACA11`. This follows the earlier two U16 XOR-`0xFACE` reads and U32 XOR-`0xBABACA11` read, so the fallback's key/metadata derivation is more involved than the three scalar reads alone.
- `0x4BA2B0` copies two U32 values into a context at offsets `+0x18/+0x1C`, clears a qword at `+0x20`, and sets a flag at `+0x44`. `0x4BA2D0` consumes that context and a data pointer/length, processing data in 64-byte blocks with a multi-round state transform. This is consistent with a checksum/hash-like transform, but the algorithm and semantic role are not identified; do not label it as a specific hash or encryption scheme.
- `0x8093B0..0x8093C8` is a six-instruction wrapper: it places the caller's `R9D` value on the stack, passes its address as the fourth argument, and calls `0x809240`. Therefore `0x809240`, not `0x8093B0`, is the next function to inspect to identify the actual data transform/decompression operation.
- `0x240240..0x2402E1` initializes a temporary object using two U32 values from the caller's structure, stores them together at object offset `+0x30`, multiplies them to calculate a byte count, and allocates/initializes a buffer at `+0x18). This suggests a dimensions/size-based buffer object, but the two fields' exact meaning is not yet established.

The call path now supports the following conservative description: KIDX fallback reads encoded stream metadata and additional bytes, derives/cache-keys the resource, prepares a size-based buffer object, and invokes a lower-level load/decompression wrapper. The indexed-resource diagnostics remain evidence for a file/resource loader. **Still unproven:** the file format, whether the data is KDAT, the exact semantics of the transform/hash context, whether low KIDX recursively expands, and any native dispatch at boundary 2967.

Next static targets: inspect `0x809240` and its callees; inspect the stream/resource object setup and cache population path; correlate the resulting buffer format against known KDAT segment bytes before assigning KDAT identity.


### Refreshed parser-observed low-KIDX graph (workflow run 51610872193, 2026-12-24)

The compile/audit workflow for scanner commit `0aded02f520eaed4a93e9cb3c41a3d275f6c3034` regenerated artifact `pxg-thingtype-low-kidx-object-graph` (artifact ID `17779215066`; summary status `PASS`). Its current summary reports 9,167 parser-observed reference rows: 2,713 low-KIDX/KDAT-object references and 6,454 high-KIDX/SPR-parent references. The low-KIDX subset targets 1,568 distinct object indices in the range 0..2965; 2,712 resolve in the physical target-object map and one does not. Source-object mapping is available for 1,091 low-KIDX reference rows and unavailable for 1,622; the mapped subset forms 847 distinct resolved object edges from 45 distinct source KDAT objects and 1,240 distinct source ThingType IDs. No self-reference edges were found.

This refresh is useful for quantifying the observed parser graph, but does not change the native interpretation boundary: source mapping is incomplete, the graph is derived from parser observations plus strict KDAT segment mappings, and recursive expansion/rendering behavior is not established by these counts. Do not flatten these edges into final SPR references or production DAT records. The unresolved single target and the 1,622 unmapped source references remain explicit limitations.


## Missing-KIDX fallback reaches a zlib-compatible streaming inflate wrapper (2026-12-24)

Evidence: native PE artifact from workflow run `51610871994`, artifact `17777748177`, binary `pxgme.exe`; scanner commit `0aded02f520eaed4a93e9cb3c41a3d275f6c3034`.

The complete fallback body at RVA `0x29C9F0..0x29D2E9` calls RVA `0x8093B0` at `0x29CBF1`. The latter is a short wrapper that forwards to RVA `0x809240`. The exported body of `0x809240` is 368 bytes (`0x809240..0x8093B0`), fully decoded with no truncation.

The wrapper's call pattern is strongly consistent with the zlib streaming inflate API:

- It initializes a stack-resident stream-like structure, passes its address plus a pointer to a version string and size `0x58` to RVA `0x802830`. The three-argument shape matches `inflateInit_` (stream, version, structure size).
- It repeatedly calls RVA `0x8029F0` with the stream and flush value zero, matching `inflate(stream, Z_NO_FLUSH)`.
- It handles return values `0`, `1`, `2`, `-5`, and `-3`. These align with zlib's `Z_OK`, `Z_STREAM_END`, `Z_NEED_DICT`, `Z_BUF_ERROR`, and `Z_DATA_ERROR` status values.
- It calls RVA `0x804F20` on cleanup, matching the one-argument shape of `inflateEnd`.

This is strong evidence that the missing-KIDX fallback reads a compressed resource payload and invokes a zlib-compatible streaming decompressor before materializing the result. It does **not yet** prove that the resource is specifically KDAT, identify the exact compressed framing/headers, or establish the meaning of the preceding hash/cache-key derivation. The initialization, inflate, and cleanup callees still need their own disassembly and cross-check against the version string and known resource bytes.

### Next static checks

1. Export and inspect the direct callees at `0x802830`, `0x8029F0`, and `0x804F20` from the nested `0x809240` wrapper.
2. Resolve the version-string address passed to `0x802830` and check whether it identifies zlib and a concrete version.
3. Trace the input pointer/length and output pointer/capacity from `0x29C9F0` through `0x8093B0`; compare the compressed input and decompressed output against the checked-in KDAT decrypted bytes.
4. Keep the KIDX namespace boundary and recursive object expansion unproven until the lookup and resource ownership paths are traced.



### Fallback resource record layout narrowed further

The direct callees already present in the same artifact clarify the stream record consumed before inflate:

- RVA `0x470130` reads one U32 from the stream cursor (buffer-backed stream cursor at `+0x48`, data pointer at `+0x58)); the fallback XORs this value with `0xBABACA11` to recover the following byte count.
- RVA `0x46FCA0` copies bytes from that same stream into a caller-provided buffer. At the fallback callsite, the recovered byte count is passed as the item width and the item count is one, so this reads one compressed payload block of that exact length.
- Before that, two U16 fields are read and each XORed with `0xFACE`. They are passed to RVA `0x240240`, which stores the pair as dimensions and creates a pixel buffer sized for the dimension product (the allocation helper is a typed/vector allocation path).
- The decompressor receives the pixel buffer, a capacity of `width * height * 4`, the compressed input buffer, and its length pointer. The output capacity therefore matches four bytes per pixel.

The observed record is consequently consistent with: two encoded U16 dimensions, one encoded U32 compressed-byte length, then that many compressed bytes; zlib-compatible inflate expands the payload into a width-by-height, four-byte-per-pixel buffer. This is strong sprite-image-loader evidence. It still does not identify which on-disk container supplies the stream, prove the record is a KDAT object rather than a SPR resource, or establish how low KIDX values map to these records.



### Cross-check against the already recovered 45-shard SPR corpus

This stream layout can now be tied to the actual SPR corpus rather than left as a generic image-loader hypothesis:

- The repository has all 45 decrypted outer SPR shards, with 294,858 parent records. The full report audit records 294,858/294,858 successful ZLIB decompressions and 294,858/294,858 decoded sizes equal to `width * height * 4`.
- The existing 500-entry native sprite capture report records 500 successful decompressions, zero errors, and four-byte-aligned output sizes.
- The first four native captures have IDs 145360–145363 and compressed sizes 469, 1666, 2940, and 2725 bytes. The shard-13 outer-record index independently identifies the same four native sprite IDs as record ordinals 2097–2100, with matching dimensions 17x19, 38x44, 52x68, and 54x71. The separate KIDX index is not interchangeable with the native sprite ID; for example, KIDX 145360 maps to a different outer record. Their expected RGBA output lengths are exactly 1292, 6688, 14144, and 15336 bytes, matching the native capture report.
- The trace-v3 audit independently states that those first four native captures are byte-exact against shard-13 records 2097–2100 and that the first four parser-origin trace calls have the same ordered compressed lengths.

This closes the identity of the fallback's compressed record format: it is the outer SPR parent-image record shape (encoded dimensions, encoded compressed length, compressed bytes, ZLIB RGBA output), not a KDAT FF FF object-group record. The fallback therefore represents the native SPR-image load path. It still does not by itself prove the low-KIDX object-namespace behavior; that requires tracing the cache population/lookup paths in `0x29D2F0` and the KDAT object registration path.

Supporting reports: `Saidas/pxg_spr_full_validation_20261222.md`, `Saidas/pxg_sprite_correlate/decompression_report.json`, `Saidas/pxg_trace_v3_sprite_parser_call_audit_20261222.md`, and `Saidas/pxg_kidx_shard13_analysis/kidx_to_spr.csv`.



### Direct zlib implementation bodies confirmed (workflow run 32)

The follow-up scanner commit `b9b1efee650d5e895c8e8fc89d7756fdc03d7b4a` exported all three direct callees of `0x809240` into artifact `17778787804`:

| RVA | Size | Native behavior |
|---|---:|---|
| `0x802830` | 286 bytes | Three-argument stream initializer. Validates a version string beginning with ASCII `'1'` and exact stream structure size `0x58`, allocates/initializes the inflate state, and returns initialization status. |
| `0x8029F0` | 9,516 bytes | Full streaming DEFLATE inflate implementation; decoded completely, with no truncation. It maintains inflate state, parses DEFLATE blocks/Huffman tables, and calls the fast decode helper at `0x809440`. |
| `0x804F20` | 149 bytes | Validates and tears down the stream state, invoking the configured release callbacks and clearing the state pointer. |

This removes the remaining ambiguity about whether the wrapper merely resembles zlib: the actual 9.5-KB callee is the inflate engine, while the initializer checks the zlib-compatible `0x58` stream ABI and the cleanup function releases that state. The exact zlib version string at the initializer's RIP-relative address is still to be resolved.

Artifact: workflow run `51612194480`, artifact `17778787804`. Scanner CI passed, including Python compilation and native scanner self-tests. The scan and artifact are complete; no live PXG recapture was needed for this static confirmation.



## A/B fields are signed pixel-space destination offsets (2026-12-24)

The native consumer call chain resolves the two U32 values in each 12-byte ThingType frame-reference record as per-reference draw offsets:

1. In `0x28DC40`, after resolving KIDX through `0x29D2F0`, the caller passes `R15+4` to `0x23E870`. This points to A at offset 0 and B at offset 4 in `U32 KIDX | U32 A | U32 B`.
2. The caller supplies source origin `(0,0)` and a clip sentinel `(-1,-1)` (no extra clip rectangle); the destination image object's dimensions come from ThingType `+0x4C/+0x50`. `0x23E870` reads A/B and calculates:
   - destination start: `(max(A,0), max(B,0))`;
   - source start: `(source_origin_x + max(-A,0), source_origin_y + max(-B,0))`;
   - copy width/height: the minimum remaining extent across source, destination and caller clip bounds.
3. The pixel loop indexes the source RGBA buffer from the adjusted source start and writes/composites to the destination RGBA buffer from the adjusted destination start. Thus positive A/B move the parent image right/down in the ThingType frame; negative values clip the corresponding leading source pixels and begin at destination coordinate zero.
4. The routine uses four-byte pixel strides and handles multiple blend modes; this ThingType consumer passes mode `4`.

**Conclusion:** A is the horizontal destination offset (X); B is the vertical destination offset (Y), in pixel units. They are not source crop-origin coordinates or normalized values. The accepted KDAT frame-group rows currently contain A/B values 0..31, so those rows use nonnegative right/down placement offsets. The native blitter performs the required clipping when the placed parent extends beyond the frame canvas.

The 77,931-entry multi-reference manifest fully joins to the all-shard KIDX parent map. A naive test of `A < parent_width` / `B < parent_height` fails for 1,062 X and 895 Y entries; that test was invalid because A/B are destination offsets, not source crop origins. The failures are not evidence of bad KDAT references.

Evidence: `0x28DC40` callsites `0x28DD61` and `0x28DFB5`; A/B handoff at `0x28DD87`; caller source origin initialized at `0x28DDA5`; `0x23E870` body `0x23E870..0x23F35E` (2,766 bytes, fully decoded); artifact `17778787804`.


### Destination frame dimensions traced back to the native parser

The ThingType parser body `0x28ECD0..0x2921AD` writes the two fields used to size the destination image:

- At `0x290E68` and `0x290E73`, it reads two successive U8 values through `0x46FFB0`.
- At `0x290E93`, the first value is stored at `ThingType+0x4C`; at `0x290E97`, the second is stored at `ThingType+0x50`. Both are zero-extended into U32 fields.
- At `0x28DC71..0x28DC9B`, the frame consumer loads the pair from `ThingType+0x4C`, converts/scales it, and passes the two dimensions to the image-object initializer `0x240240`.
- The image object created by `0x240240` stores dimensions at `+0x30/+0x34` and allocates a four-byte-per-pixel buffer at `+0x18`.

Therefore the native composition target is sized from the ThingType's two U8 frame dimensions, not from the outer SPR parent dimensions. The exact scale constant loaded at `0x28DC7A` remains to be read from PE data, but the parser source fields and their widths are proven.

Combined with the A/B trace, the per-reference operation is now: resolve the parent image, apply the A/B pixel-space clipping/offset arithmetic, and composite the valid intersection into the ThingType-sized RGBA frame buffer. The ThingType caller's source origin `(0,0)` and no-extra-clip sentinel are now known; group ordering and frame ownership still need to be traced before implementing every multi-tile/pattern case.



### Blend mode 4 is a straight-alpha source-over compositor (high-confidence)

The ThingType consumer calls `0x23E870` with `R9D=4`. The mode-4 branch extracts source and destination channel bytes, normalizes them to floats, and performs the standard source-over sequence:

[
A_o = A_s + A_d(1-A_s)
]

[
C_o = \frac{C_s A_s + C_d A_d(1-A_s)}{A_o}
quad\text{when }A_o>0
]

It then scales the result back to 8-bit channels and uses `cvttss2si` (truncate) before packing the output pixel. If the destination is initially transparent, the first source layer reduces to the original source pixel; subsequent overlapping layers are alpha-composited in reference order.

This is high-confidence from the arithmetic in `0x23EF28..0x23F019`, but exact byte-channel ordering, constant bit patterns, and any edge-case behavior at zero alpha still need a byte-level comparison against a native `0x23E870` output capture before claiming byte-identical replication.



### Embedded zlib version strings and resource-path scan

The follow-up PE string scan (scanner commit `86c39ae527d96d5cebee0db3320b2230f67665c8`, workflow run `51614185443`, artifact `17780900119`) finds embedded `1.3.1` version strings and the explicit strings `deflate 1.3.1 Copyright 1995-2024 Jean-loup Gailly and Mark Adler` and `inflate 1.3.1 Copyright 1995-2024 Mark Adler` in the 64-bit client. This identifies the bundled zlib code as 1.3.1 with high confidence.

The subsequent fallback-callee export (scanner commit `b9b1efee650d5e895c8e8fc89d7756fdc03d7b4a`, workflow run `51612194480`, artifact `17778787804`, refreshed by run `51620385721` / artifact `17782411939`) disassembles the full nested routine `0x809240..0x8093B0` and its three direct callees:

- `0x802830..0x802947` (286 bytes, fully decoded) is the stream initializer. It requires a non-null version pointer whose first byte is ASCII `1`, and an ABI-size argument of `0x58`; it allocates and initializes a state object and returns zlib-compatible status values.
- `0x8029F0..0x804F1C` (9,516 bytes, 2,343 instructions, fully decoded) is the large streaming decode engine. It validates the stream/state pointers and runs a state machine over the input bytes; the calling wrapper treats return values `1`, `2`, and `-5` as the familiar stream-end, dictionary-needed, and buffer-error cases.
- `0x804F20..0x804FB5` (149 bytes, fully decoded) releases the stream state and invokes the configured allocator/free callbacks.

The callsite in `0x29C9F0` now establishes what is being decompressed:

1. The fallback reads two U16 stream fields at `0x29CA3E` and `0x29CA4E`, each decoded with XOR `0xFACE`. Those values are passed as the two dimensions to image-object initializer `0x240240` at `0x29CA84`.
2. The initialized image object's pixel buffer is obtained from `object+0x18` at `0x29CAF0`. The object initializer stores the dimensions and allocates a four-byte-per-pixel buffer.
3. The next U32 stream field is decoded with XOR `0xBABACA11` at `0x29CB08`; it is range-checked and used as the compressed input length. `0x46FCA0` reads that many compressed bytes from the selected stream at `0x29CB5A`.
4. At `0x29CBE3..0x29CBF1`, the fallback computes the destination capacity as `width * height * 4` and calls `0x8093B0` with the image pixel buffer, output-capacity pointer, compressed-input buffer and compressed-input length.
5. `0x8093B0` forwards to `0x809240`; the latter initializes the zlib stream, repeatedly invokes the inflate engine `0x8029F0`, and writes back consumed input and produced output counts. On success the image object is inserted into the KIDX cache.

**Conclusion:** this fallback path inflates a compressed, dimensioned image payload into a four-byte-per-pixel image buffer. The two XOR-`0xFACE` dimensions followed by the XOR-`0xBABACA11` compressed length and zlib payload exactly match the validated 8-byte outer SPR record grammar. Combined with the Lua loader calling `g_sprites.loadSpr("/assets/things/things")` and the 45 `thingsN.spr` shards, the fallback is strongly attributed to the outer SPR parent-image stream, not to decompression of the whole `things.kdat` file. The unresolved part is how a KIDX interior delta selects/addresses data relative to this full parent stream, and whether every low-KIDX context reaches the same loader. Do not assume channel order without a byte-level comparison.

The same scan did not find literal `things.spr` or `things0.spr` strings in the 64-bit executable. The fallback's stream record remains compatible with the recovered outer SPR records, but the actual resource path may be assembled or selected by the resource manager and remains unresolved.



### Native blit geometry helper added

Added `pxg_native_blit_geometry.py` to encode the geometry observed in `0x23E870`: signed A/B destination offsets, source-origin compensation for negative offsets, source/destination bounds intersection, and optional clip rectangle handling. The helper is deliberately geometry-only; it does not yet implement blend-mode-4 pixel arithmetic or final ThingType/group ordering. It includes cases for positive, negative, fully clipped and optional-clip scenarios and is wired into Python CI.



### Lua loader closes the SPR resource path

The recovered LuaJIT root/closure audit resolves the default base path and the native manager that receives it:

- Root prototype 19 sets local R0 to `/assets/things/` before creating the loader closures.
- Child prototype 1 captures that R0 and calls `g_sprites.loadSpr(R0 .. "things")`, i.e. `g_sprites.loadSpr("/assets/things/things")`.
- Child prototype 2 separately calls `g_things.loadDat("/assets/things/things")`; the DAT manager is a separate path.
- The repository contains exactly 45 outer SPR shards under `assets/things/`: `things0.spr` through `things44.spr`, alongside `things.kdat` and `things.kidx`.

This ties the previously identified SPR-parent fallback to the `g_sprites.loadSpr` resource family. Together with the exact parent-record/decompression matches, the fallback stream is now strongly attributable to the `/assets/things/thingsN.spr` shard family. The native `loadSpr` implementation still needs to be disassembled to prove the exact shard enumeration, open order, and KIDX-to-stream offset lookup; the Lua wrapper passes only the base path without an extension.

Supporting evidence: `Saidas/pxg_init_proto_tree_and_loader_capture_20261223.md`; 45 files in `assets/things/`; SPR record/capture cross-check above.



### Native vector linearization order recovered (caller argument names still pending)

The `0x28DC40` consumer computes a linear frame-reference index before multiplying it by the 12-byte record stride. The arithmetic is:

[
i = ((((L\cdot P_z + Z)\cdot P_y + Y)\cdot P_x + X)\cdot F) + \phi
]

where `P_x/P_y/P_z/L/F` are the ThingType fields at `+0x70/+0x74/+0x78/+0x7C/+0x80`. In the observed path, the raw layer input is reduced modulo `L`; the raw Z/Y/X inputs are added at their respective mixed-radix stages; the final phase term is `R8D`, which this path explicitly zeros. The computed index selects `vector_begin + index*12`.

This indicates the native vector's fastest-varying dimension is phase, then X, then Y, then Z, then layer. It gives a candidate inverse mapping from vector slot to pattern/layer/phase coordinates and explains the five-field product used by the parser. The exact caller argument names and nonzero animation-phase path still need callsite/vtable tracing; do not assume this single path covers every animated renderer entry.



### KIDX cache lookup does not consume the interior delta

The full cache lookup `0x29D2F0..0x29D8A2` (1,458 bytes / 331 instructions) is present in the consumer-callee artifact. It selects a per-context manager (`context * 56`), hashes/looks up the KIDX key, and on a cache hit indexes the manager's pointer array at `KIDX - 1` to obtain the cached image object. If no hash table is present it searches the manager's linked list using the same KIDX key. On a miss it calls `0x29C9F0` with the manager/context, KIDX and output slot.

There is no direct seek call and no arithmetic using the KIDX-to-parent `delta_payload` in `0x29D2F0` itself. On a miss, `0x29C9F0` performs a second lookup in the manager's 8-byte mapping vector, selects the SPR stream and seeks to the normalized outer-record header offset before reading the record. The raw interior delta is therefore not consumed by the cache lookup or passed to the image decoder; it has already been collapsed to the parent header offset by the cache/index preparation stage. Do not treat the delta as a crop coordinate.

Evidence: workflow run `51620385721`, artifact `17782411939`, `thingtype_kidx_consumer_callees.json`, function `0x29D2F0..0x29D8A2`; cache-miss callsite `0x29D676` to `0x29C9F0`.


### Native KIDX entry resolves to a whole outer SPR record (delta is not a crop offset)

The full fallback `0x29C9F0..0x29D2E9` reveals the KIDX-to-stream lookup. When the incoming stream pointer is absent, the function indexes a per-context mapping vector at `manager+0x10` using `KIDX-1` (8-byte entries). Each entry is two U32 fields:

- `entry+0`: index into the manager's stream vector at `manager+0x28`;
- `entry+4`: seek offset within that selected stream.

The code validates the stream index against the stream-vector length, obtains/refcounts the selected stream object, reads `entry+4` into EDX at `0x29CF8B`, calls stream seek helper `0x46FEE0` at `0x29CF8E`, and jumps back to `0x29CA3E`. It then reads two U16 header fields, decodes each with XOR `0xFACE`, reads the U32 length and decodes it with XOR `0xBABACA11`, reads that many compressed bytes, and inflates the complete parent image into its four-byte-per-pixel buffer.

Because the seek is immediately followed by the outer SPR header read, the in-memory entry's second field is the outer record header offset, not an interior pixel/crop offset. The first field selects the SPR shard/stream. Thus the runtime's effective KIDX mapping is `(stream_index, outer_record_header_offset) -> full parent image`. The raw KIDX pointer may lie inside the compressed payload in the on-disk index, but the runtime consumer uses a normalized parent-record location; it does not pass the interior delta to zlib or the compositor as a crop coordinate. This agrees with the offline containment resolver and explains why multiple KIDX aliases can resolve to the same parent image.

The code that builds/populates this in-memory 8-byte mapping vector is still to be located. Until then, the exact normalization algorithm is strongly supported by the consumer layout and the complete offline parent map, but its producer remains an open static target.

Evidence: fallback function `0x29C9F0..0x29D2E9`, instructions `0x29CC08..0x29CCDE` (mapping lookup), `0x29CF50..0x29CF96` (stream selection/seek), and `0x29CA3E..0x29CBF1` (outer record read/inflate), in workflow artifact `17784171419`.

### SpriteManager cache loader populates the native KIDX mapping vector

The stream-seek caller scan identifies `0x29E2C0..0x29FF74` as the loader for the `-cached-spr` metadata and the `things*.spr` shard streams. Its setup and loop explain the manager layout consumed by `0x29C9F0`:

- It opens the `-cached-spr` metadata stream at `0x29E3D3` and validates/reads its header. The header fields include a version U16, a shard-count U16 decoded with XOR `0xFACE`, and a total mapping-entry count U32 decoded with XOR `0xBABACA11` (`0x29E669..0x29E6A2`).
- It allocates the KIDX mapping vector at manager `+0x10` with 8-byte entries and the per-shard stream vector at manager `+0x28`.
- For each shard, it opens the corresponding `things*.spr` stream (`0x29EBE0`), reads/validates the shard stream header and size, then reads a per-shard mapping count from the cached metadata stream at `0x29EC76` (U32 XOR `0xBABACA11`).
- For each mapping entry, it writes the current shard index (`EBP`) to the first U32 at `manager+0x10 + index*8`, reads the next cached U32 offset, decodes it with XOR `0xBABACA11`, and writes it to the second U32 (`0x29ECB0..0x29ECD6`). It then stores the opened shard stream object at `manager+0x28 + shard_index*8` (`0x29ECD8..0x29ED05`).

This is the producer of the in-memory mapping vector used by the KIDX fallback: each KIDX slot contains `(shard_index, outer_record_header_offset)`, and the fallback uses those fields to select the stream and seek before reading the outer SPR record. The on-disk `-cached-spr` file is therefore a normalized per-shard offset cache. The routine that initially generates this cache from the raw KIDX pointer table is still not identified; the native cache consumer and its exact in-memory layout are now established.

Evidence: function `0x29E2C0..0x29FF74` and stream-seek callsites `0x29E64A` / `0x29F00E`; mapping writes `0x29EC76..0x29ED05`; workflow run `51625246533`, artifact `17785035820` (`sprite_stream_seek_callers.json`).


### Native ThingType frame assembly order and animation interpolation

The consumer `0x28DC40..0x28E27C` also exposes the frame assembly path:

- It creates a destination image with pixel dimensions `ThingType.width * 32` by `ThingType.height * 32`, using the two U32 values at ThingType `+0x4C/+0x50` and initializer `0x240240`.
- The reference vector is still 12-byte records `(KIDX, A, B)` at `+0xB0`; its count is `(end-begin)/12`.
- The parser `0x28ECD0` assigns the five counts as `+0x70=layers`, `+0x74=patternX`, `+0x78=patternY`, `+0x7C=patternZ`, `+0x80=phases`. It reads the phase count first into `+0x80`, then layers/patternX/patternY/patternZ into the other fields; it later multiplies all five counts to validate the reference-vector size. The base reference index is the standard phase-fastest flattening:

`index = ((((patternZ * patternY_count + patternY) * patternX_count + patternX) * layers_count + layer) * phases_count + phase)`

At the consumer callsite, `patternZ = arg_2e0 % field_7C`, `patternY = arg_2d8`, `patternX = arg_2d0`, `layer = arg_r9d`, and `phase = arg_r8d` (except for the special Creature interpolation path, where the phase argument is forced to zero and the next phase is fetched separately). The caller `0x25C9A0` iterates the `+0x78` patternY dimension and passes the other pattern/layer/phase indices through to `0x28DC40`. The result is bounds-checked against the 12-byte vector.
- The selected KIDX is resolved through `0x29D2F0`; if an image object is returned, the normal path calls `0x23E870` with the record's A/B pair and blend mode `4` to composite the full parent image into the destination canvas.
- For category byte `ThingType+0x1C == 1` (Creature) with positive incoming `r8d`, a special interpolation path is enabled. It fetches the next reference (`index + 1`), reads both images, computes the A/B delta between the two records, obtains an interpolation coefficient from a global table, and calls `0x23E5A0`. This is runtime interpolation between adjacent animation frames; it is not a crop operation and should not be baked into the stored SPR frames. The DAT should preserve the discrete animation phases so the target client can animate them.

This confirms the conversion sequence: for each ThingType pattern/layer/phase tuple, compute the phase-fastest vector slot with the formula above, resolve its KIDX to the full parent image, and blit that image at A/B onto the `width*32` by `height*32` destination canvas using blend mode 4. Repeat the required layer/pattern combinations in the caller's order, while keeping animation phases discrete; only after a complete frame canvas exists should it be split into 32x32 output sprites in the target's required tile order. The native callers show the pattern loops, but the complete category-specific iteration and target tile order still need cross-validation against native captures and the 10.98 DAT writer.


### Blend mode 4 is straight-alpha source-over

The six-way dispatch in `0x23E870` was decoded from its relative jump table. Mode `4` targets `0x23EF00`. That block reads source and destination RGBA channels, normalizes them by 255, and computes straight-alpha source-over:

- `outA = srcA + dstA - srcA*dstA`
- `outRGB = (srcRGB*srcA + dstRGB*dstA*(1-srcA)) / outA`

The result is converted back to 8-bit channels. This confirms that the per-reference image path is alpha compositing, not additive blending or a mask-only copy. The ThingType image initializer `0x240240` allocates/initializes the destination canvas, but its zero-fill behavior still needs an explicit function-body check. If the canvas is transparent before the first/only source blit for a per-reference sprite, source-over is mathematically equivalent to copying the clipped source RGBA pixels into the destination rectangle. The native implementation uses float32 arithmetic, so partial-alpha pixels may differ by one unit from an exact/integer implementation due to truncation; opaque/transparent pixel-art data is unaffected.

The mode dispatch table and mode-4 body are in workflow artifact `17785907699`, file `blit_mode_switch_23e870.json`, with mode-4 target RVA `0x23EF00` and instructions `0x23EF00..0x23F110`. The 32-bit executable's corresponding table was not decoded by this pass; the confirmed mode-4 body is from the 64-bit client.
