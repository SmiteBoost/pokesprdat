# What remains to generate the final PXG Redemption 10.98 SPR + DAT

Date: 2026-12-23  
Branch: `main`  
Purpose: shared execution roadmap for parallel workstreams. This report separates completed infrastructure from unresolved source semantics; it does not claim that final files exist.

## Executive state

We have enough verified input and tooling to build structurally valid candidate output, but not enough semantic mapping to claim a correct matching pair.

| Area | Verified progress | Still missing |
|---|---|---|
| PXG resource decryption | Generic resource/Salsa20/8 transform recovered; 45 outer SPR shards and KDAT/KIDX inputs are available. | No fundamental decryption blocker remains for the currently checked assets. |
| Outer SPR records | 294,858 parent records across 45 shards; per-shard reports validate ZLIB output size against width × height × 4. | KIDX interior offsets do not identify standalone compressed images; the referenced subimage/crop must be recovered. |
| KIDX → parent SPR | All 291,937 KIDX indices resolve to an owning outer parent by shard/ordinal; native global parent ID formula has independent exact-capture checks. | The compressed-stream delta and native crop/decoder-state semantics remain unresolved. |
| KDAT sprite references | Correct physical-boundary export has 21,194 accepted groups and 55,258 accepted KIDX/A/B reference rows; 29,613 unique outer parents are used. | A/B meaning, group ownership/order, and exact crop/placement remain unknown. |
| Partial Redemption SPR | Candidate file is 135,625,953 bytes; U32 count 68,906; 64,013 valid nonblank RLE records and 4,893 zero offsets; independent validator reports zero structural errors. | It uses provisional parent tiling/bottom-right alignment and does not prove correct PXG crops or in-game appearance. |
| Native ThingType IDs | Runtime vectors captured: Item 70,401; Creature 11,421; Effect 6,544; Missile 791. 75 normal object samples match category at +0x1C and vector index/ID at +0x20. | No exhaustive native-object ↔ KDAT-object/group crosswalk; category and final DAT record ownership are still unproven. |
| KDAT object ↔ client ID | 2,966 KDAT segments; 2,834 candidate object-index/OldClientId joins; sound-resource labels independently support a subset. All 51,242 new/server IDs fit numerically inside the ordinary Item vector range. | Numeric equality/range consistency is not identity proof. A KDAT object may aggregate multiple groups/appearances; contiguous group-to-ID allocation was disproven. |
| DAT grammar | Redemption 10.98 writer and round-trip validator exist. Several native KDAT tags have strong wire-layout matches. | Full ThingType boundary, category, attributes, frame groups, animation conversion and sprite-reference order are not decoded for all objects. |
| Target compatibility | 10.98 DAT/SPR serialization contracts are pinned; U32 sprite IDs and enhanced animations are accounted for. | RGBA needs feature 56 enabled/patched; opacity is not read as a serialized DAT payload by stock Redemption; runtime validation is still required. |

## 1. SPR: remaining blockers

### 1.1 Recover the actual image referenced by each KIDX

The KIDX index resolves to an outer parent record, but its delta commonly points inside the parent's compressed ZLIB/DEFLATE stream. Five low-level examples showed that the delta is inside a continuous DEFLATE block, not at a new ZLIB stream boundary; decompressing the suffix from that byte fails. Some KDAT references even point into the 8-byte outer header and must remain a separately classified case.

Confirmed native path:
- The native fallback reads XOR-`0xFACE` width/height, allocates a four-byte-per-pixel image buffer, reads a XOR-`0xBABACA11` compressed length and inflates the full compressed payload with bundled zlib 1.3.1.
- The decompressed output is written to the image object's RGBA-sized buffer and cached. Exact callsites and the complete inflate callee chain are recorded in `Saidas/pxg_native_thingtype_vector_consumer_investigation_20261224.md`.

Still required:
- Trace the writer/generator of the `-cached-spr` offset cache from the raw on-disk KIDX pointer table. The native cache loader `0x29E2C0` and consumer `0x29C9F0` are proven: the cache supplies `(U32 stream_index, U32 outer_record_header_offset)` for each KIDX, and the consumer inflates the complete parent record. Cross-validate the offline map against this native layout, including holes and aliases.
- Confirm native parent pixel layout (channel order, row stride, alpha representation and transparent padding) against byte-exact captures.
- Compose ThingType frames with the proven phase-fastest index order (`patternZ, patternY, patternX, layer, phase`) and signed A/B destination offsets; preserve low-KIDX object expansion and validate 32x32 tile extraction/order against native frame captures.

Do not treat the KIDX delta as an RGBA byte offset or feed every KIDX as a separate sprite.

### 1.2 A/B placement — resolved at the native compositor

The native consumer trace resolves A/B as signed pixel-space destination offsets, not crop origins or normalized coordinates. In `0x28DC40`, the consumer passes the address of A/B to `0x23E870`; that routine clips negative offsets against the source origin and places positive offsets at the corresponding destination X/Y. The ThingType destination canvas dimensions come from its parser fields `+0x4C/+0x50`. The native call uses source origin `(0,0)` and blend mode 4.

Consequences for the converter:
- Preserve raw A/B as signed offsets per frame reference.
- Do not use A/B to infer crop rectangles or bottom-right alignment.
- Apply A/B while composing each frame into the ThingType-sized canvas; then split the composed canvas into the target 32x32 tile order.
- Blend mode 4 is a high-confidence straight-alpha source-over compositor, but exact byte/channel order still needs a byte-level native output comparison.

Evidence and exact callsites are documented in `Saidas/pxg_native_thingtype_vector_consumer_investigation_20261224.md`.

### 1.3 Validate the partial SPR before promoting it

The current 68,906-sprite output is structurally valid, not semantically final. It tiles full variable-size parent images on a 32×32 canvas with bottom-right alignment, a provisional convention. Its independent parser proves the RLE structure only.

Required:
- Replace provisional tiles with actual native subimages/crops and placement.
- Preserve correct transparency/alpha. Feature 56 must be enabled in Redemption or the reader must be patched to consume RGBA.
- Rebuild the SPR and validate both structure and in-game appearance.
- Recompute the KDAT-reference → output-sprite ID crosswalk after final crop/tile decisions.

## 2. DAT: remaining blockers

### 2.1 Prove the ThingType identity, category and ID for every source record

The native category vectors and ID field offsets are known. The attempt-4 samples establish that ordinary objects store category at +0x1C and category-local ID at +0x20, with 75/75 sampled objects matching their vector index. That does not say which KDAT object or group created each native ThingType.

The KDAT object-index == OldClientId relation is a candidate supported by sound-resource evidence for a subset. The 2,834 candidate joins and the 51,242-entry client-ID table fitting the Item vector range are not sufficient proof. The simple rule `new_server_id + group_index` is disproven by overlaps.

Required:
- Capture the native parser/registration flow with a live client after resources load.
- Identify parser arguments, KDAT record/object identity, and the native ThingType object/vector slot created or updated.
- Build a four-category crosswalk: Item, Creature, Effect and Missile.
- Account for placeholder entries and missing ClientID map slots; do not fabricate contiguous IDs.

A diagnostic Frida probe already exists: `pxg_capture_thingtype_runtime.py`, hook RVA `0x28ECD0`. Its current output is diagnostic register/memory snapshots only; its argument layout is not yet assumed. A live capture may be required to close this blocker.

### 2.2 Decode object boundaries, group count/type and frame metadata

The corrected physical KDAT parser found 21,194 accepted FF FF group candidates across 1,188 object indexes and 55,258 sprite-reference rows. These are candidate groups, not yet a complete ThingType/frame-group grammar.

Physical gaps include:
- 9,302 complete attribute-only gaps;
- 9,747 gaps with a standard attribute prefix followed by opaque PXG data;
- 1,330 non-empty gaps without a recognized standard prefix.

Required:
- Recover how many actual ThingTypes/frame groups each KDAT object owns.
- Decode group type (default/moving/initial or PXG-specific), dimensions, layers, patterns and phase counts.
- Decode the wrapper prefixes and nested extension records, preserving unknown bytes.
- Establish exact group ordering and association with native category-local IDs.

### 2.3 Finish the native attribute crosswalk

The native ThingType parser has 185 U16 dispatch cases (0..184), with 39 distinct handler targets. The project has resolved several important cases, but not the complete attribute grammar.

Current high-confidence examples:
- KDAT `0x0090` ↔ native case 144: U16 size, length-prefixed string, U64, U64, U8, U8. Values remain PXG metadata; do not mistake labels such as Furnitures/Items for ThingCategory.
- KDAT `0x00A4` ↔ native case 164: U8, bool-U8, U16. It correlates strongly with multi-phase groups, but is not yet the Redemption Animator layout.
- KDAT `0x0067` and `0x0086` ↔ native zero-payload cases 103/134 are strongly supported structurally; flag meanings remain unknown.
- Case 100 reads U8, multiplies by 0.01 and stores a float at ThingType +0x8C. The native type audit identifies opacity; stock Redemption 10.98 does not consume an opacity payload in DAT, so use OTML or patch the reader rather than emitting an unsupported payload.

Required:
- Continue matching the remaining direct-reader and virtual-dispatch cases to physical KDAT gaps.
- Recover semantic meaning and target 10.98 conversion for each field.
- Do not serialize a numeric tag merely because it equals a Redemption enum or a native case number.

### 2.4 Convert PXG animation to Redemption Animator

The writer already implements the target Animator format, but PXG `0x00A4` has only been decoded as U8/bool/U16. The first U8, boolean and U16 units/meaning are not sufficiently understood to create correct min/max durations, loop count, async mode or start phase.

Required:
- Trace the native Animation holder's consumers or runtime state.
- Correlate fields with actual animation phase counts and rendered playback.
- Build a conversion table and validate representative multi-phase things.

## 3. Output-side work already implemented

The repository already has:
- `pxg_build_redemption_partial_spr.py` — provisional 32×32 tile-based SPR writer.
- `pxg_validate_redemption_spr_artifact.py` — independent SPR structure validator.
- `pxg_write_redemption_1098_dat.py` — deterministic DAT writer and round-trip validator.
- Native case, KDAT gap, KIDX mapping and ThingType runtime audit scripts.

The DAT writer expects a complete normalized manifest with contiguous IDs per category, attributes already converted to serialized 10.98 IDs/payloads, complete frame groups/Animator values, and U32 sprite IDs that actually exist in the matching SPR. It intentionally refuses sparse IDs and does not infer missing data.

## 4. Recommended execution order

1. **Native identity capture (highest leverage):** decode the parser hook arguments and link a concrete KDAT object/group to the created native ThingType pointer, category and ID. This unlocks the DAT record ownership model.
2. **Native sprite decoder/crop capture:** resolve one KIDX interior offset end-to-end, including the DEFLATE state and exact pixel rectangle. Repeat on representative dimensions and then generalize.
3. **A/B semantics:** use the same controlled native examples to establish the coordinate transform.
4. **KDAT grammar:** decode group counts/types, wrapper prefixes, direct-reader attributes and extension ownership, keeping unknown payloads losslessly.
5. **Animation conversion:** map PXG Animation holder state to the target Animator structure.
6. **Generate a small golden pair:** create a DAT containing a few proven Things and a matching SPR subset; load in Redemption 10.98 with RGBA feature support.
7. **Scale to the complete manifest:** enforce category counts, contiguous IDs, sprite-reference bounds, frame cardinality and zero trailing bytes; then validate representative Items, Creatures, Effects, Missiles, outfits and animations.

## 5. What may require the user

Most static parsing, crosswalk construction, script implementation and CI work can continue without user action. The likely external dependency is a fresh Frida capture on the user's PXG machine, because the native parser/decompressor must be observed while the real client loads/uses the assets. The existing probes and exact commands will be used; do not ask for another capture until the static preparation has narrowed the required event and output fields.

## Definition of done

Do not call the files final until all of the following pass:
- A complete per-category ThingType manifest has no invented/sparse IDs and each KDAT source mapping has direct evidence.
- Every emitted DAT sprite reference resolves to a real nonblank sprite in the matching SPR.
- Crop, A/B placement, tile order, dimensions, layers, patterns and phases match native output.
- All supported attributes and animations are converted without dropping unknown required semantics.
- The DAT writer round-trips with zero trailing bytes and the SPR validator reports zero structural errors.
- The pair loads in Redemption 10.98 with RGBA enabled, and representative examples render correctly.

