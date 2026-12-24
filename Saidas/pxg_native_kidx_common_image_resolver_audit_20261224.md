# Native KIDX common image-resolver audit (2026-12-24)

## Result

The 64-bit native frame consumer does not branch on the observed low/high KIDX boundary (2967). It loads each KIDX from the 12-byte ThingType reference record and passes it to the same cache resolver. On cache miss, that resolver uses the same image-record loader, which reads dimensions and a compressed pixel payload and returns one decoded image. The inspected consumer/fallback path does not recursively parse a KDAT object or walk child references.

This does not prove that every low KIDX resolves successfully. It does show that the KDAT structural graph's low-KIDX edges are not, by themselves, proof of recursive frame composition. A runtime resolver capture is required before treating low-KIDX objects as recursive sprite layers.

## Evidence source

- Actions artifact: `17787048973`
- Workflow run: `51632283443`
- Extracted source:
  - `pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_kidx_consumer_callees.json`
  - `pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_kidx_cache_lookup_29d2f0.json`
  - `pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_kidx_fallback_callees.json`

## Call path

### Frame consumer: RVA 0x28DC40

Relevant instructions:
- `0x28DD48`: loads the U32 KIDX from the selected 12-byte reference record.
- `0x28DD4F`: passes the output-image pointer slot as RCX.
- `0x28DD61`: calls resolver RVA `0x29D2F0` with the KIDX in R8D.
- `0x28DD66`: checks whether the resolver returned a non-null image.
- `0x28DD87`: passes the reference's A/B fields at `record + 4` to the blitter.
- `0x28DD93`: selects blend mode 4.
- `0x28DDB1`: calls blitter RVA `0x23E870`.

There is no comparison against 2967 in this selected-reference path. The same resolver call is used before the A/B composition.

### Cache resolver: RVA 0x29D2F0

- The incoming KIDX is copied from R8D at `0x29D311`.
- Zero is rejected at `0x29D31C`.
- The resolver performs its cache/table lookup.
- On the cache-miss path, the one-based KIDX is converted to a zero-based index at `0x29D514`.
- The fallback loader is called at `0x29D676` (target RVA `0x29C9F0`) with that zero-based index and the selected resource record context.
- No immediate threshold comparison against 2967 was found in the inspected resolver function.

### Image-record fallback: RVA 0x29C9F0

The fallback is an image loader, not a KDAT group parser:
- It rejects a zero index at `0x29CA29`.
- It reads two U16 header fields through `0x470070` at `0x29CA3E` and `0x29CA4E`.
- Each U16 dimension is XOR-decoded with `0xFACE` at `0x29CA46` and `0x29CA53`.
- It initializes an image/pixel buffer by calling `0x240240` at `0x29CA84`.
- It reads a U32 payload-size field through `0x470130` at `0x29CAFD`.
- The payload size is XOR-decoded with `0xBABACA11` at `0x29CB08` and checked against the `0xFFFFFF` upper bound at `0x29CB0F`.
- It reads the compressed payload through helper `0x46FCA0` at `0x29CB5A`.
- It computes the RGBA output byte count as `width * height * 4` at `0x29CBCE..0x29CBEA`.
- It calls decompression wrapper `0x8093B0` at `0x29CBF1` and returns the decoded image pointer.

The loader does not inspect KDAT group headers, KDAT object indices, or nested KIDX/A/B records. It loads one image record from the resource stream.

## Consequence for low-KIDX interpretation

The existing KDAT graph audit finds low KIDX values that coincide with KDAT object indices and can reach other objects. That is useful structural evidence, but it does not establish that the renderer recursively expands those objects.

The native consumer sends every selected KIDX through one image resolver. Possible explanations still open:
1. low KIDX values are valid keys in the same image cache/resource table;
2. a separate prebuilt alias table maps low KIDX values to image records;
3. low KIDX values are invalid or empty for this rendering path and are handled elsewhere;
4. the low-KIDX object graph is a separate data structure that is not the per-frame image resolver.

Do not add transitive low-KIDX graph edges to the production SPR reference map until the resolver's runtime output is captured.

## Next runtime experiment

Instrument RVA `0x29D2F0` while the client renders known ThingTypes:
- on entry, record the KIDX from R8D and the output-pointer argument from RCX;
- on leave, read the image pointer from the saved output-pointer slot;
- record whether the pointer is null, plus the returned image dimensions and pixel-buffer length;
- correlate low KIDX values (1–2966) with high KIDX values (2967+) from the same ThingType;
- include at least one low-KIDX value with a known KDAT object-graph child and one high-KIDX value with a known SPR parent;
- optionally hook RVA `0x23E870` to capture the final 32x32 destination canvas and validate A/B, alpha and channel order.

A successful non-null low-KIDX image pointer with valid dimensions/pixels would directly disprove the assumption that every low KIDX must be recursively expanded as a KDAT object. A null result would still require checking whether the cache table was populated and whether the selected frame was valid.

## Limits

- This is static 64-bit disassembly evidence, not a runtime resolver capture.
- The 32-bit executable was not checked.
- It does not identify the file path/resource table or prove which low KIDX values resolve.
- It does not complete the ThingType-to-KDAT-group crosswalk, DAT attributes or final SPR/DAT output.
