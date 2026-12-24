# Reconstruction work before the full client capture

Date: 2026-12-24
Repository: `SmiteBoost/pokesprdat`

## Agreed execution order

The complete `getThingTypes` client snapshot is intentionally deferred. It is useful for filling the remaining native ThingType inventory, but requires a live client run and is the slowest collection step. The static/resource-side work should be exhausted first.

### Phase 1 — Finish KDAT structure and ownership

1. Recover a sequential, physically bounded parser for each KDAT object segment:
   - standard 10.98 attribute records;
   - confirmed PXG/native records `0x0067` and `0x0086` (zero payload);
   - case 144 / `0x0090` (U16 size, length-prefixed label, U64, U64, bool, bool);
   - case 164 / `0x00A4` (U8, bool-U8, U16);
   - candidate case 100 / `0x0064` (U8; preserve as candidate until sequential boundary parsing confirms it);
   - unknown tags and nested payloads preserved byte-for-byte.
2. Establish the owner of each attribute/gap and frame group. Do not equate KDAT object index with ThingType ID from numeric range alone. Keep object index, physical record index, absolute offset, group marker offset, and candidate ID as separate fields.
3. Resolve unframed preamble runs separately. The 896 preamble KIDX/A/B candidates are not to be appended to framed ThingType sprite arrays without decoding their six-byte header and ownership.
4. Reconcile the 233 exact native/manifest matches absent from the current physical export; retain all ambiguous matches.

### Phase 2 — Finish sprite reconstruction from existing resources

1. Use the 258 strictly verified native ThingType-to-physical-group joins (2,365 exact KIDX/A/B rows) as the first pixel-validation corpus.
2. Resolve each KIDX through its exact outer SPR parent; do not treat KIDX as a sprite ID or use its interior payload delta as a crop coordinate.
3. Apply the proven A/B convention as signed pixel-space destination offsets (A=X, B=Y), including clipping and blend mode 4. Validate pixel arithmetic, alpha handling, and output frame hashes against native runtime examples before promoting the builder.
4. Generate the Redemption 32x32 output tile bank and its explicit source-reference-to-output-sprite crosswalk. The existing 74,686,526-byte partial SPR is a validated serialization artifact, not yet a final frame/tile bank.

### Phase 3 — Build a conservative partial DAT

1. Use only ThingTypes with proven identity, category, complete standard attributes, complete frame-group metadata, and output sprite IDs.
2. Keep unsupported PXG-only fields (including case 100 opacity until a target-client conversion is selected, and unresolved case-144 fields) in sidecar metadata; do not emit invented standard attributes.
3. Convert case-164 Animation to Redemption Animator only for cases where loop mode, phase durations, time offset/start phase, and async/timebase are all representable and independently validated.
4. Write and parse back a partial 10.98 DAT; load it with the matching partial SPR in Redemption and test representative objects. A successful file write alone is not a successful reconstruction.

### Phase 4 — Full live client capture

Only after Phases 1–3 have been advanced as far as static assets permit, run the complete `getThingTypes` snapshot to fill missing Item IDs and the Creature, Effect, and Missile vectors. Then rerun the same deterministic crosswalk and builders.

## Current evidence to use

- Partial native snapshot: 6,911 ordinary Item objects, IDs 100–7,010; incomplete by design.
- Exact native/KDAT manifest matches: 491; 234 ambiguous; 6,186 without an exact single-group match.
- Strict physical-group bridge: 258 ThingTypes, 2,365 references, 1,397 native sprite IDs, zero tuple mismatches.
- 233 exact manifest matches are not present in the current physical export.
- A/B are signed destination offsets, not crop coordinates.
- Case 144, case 164, zero-payload cases 103/134, and candidate case 100 have different confidence levels; do not collapse them into one generic attribute grammar.
- The contiguous `new_server_id + group_index` allocation hypothesis is falsified and must not be used.

## Stop conditions

- No speculative KDAT object-to-ThingType identity.
- No promotion of ambiguous physical group matches.
- No assumption that every FF FF group is a standalone ThingType.
- No assumption that every preamble tuple is a DAT sprite reference.
- No final `.spr/.dat` claim until the pair loads and representative runtime objects are validated.

This work plan records the agreed order of operations; it does not claim that the unresolved phases above have already been completed.
