# ThingType Item 100 identity and frame-vector audit — 2026-12-25

## Evidence inspected

- Native frame snapshot: `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl`, blob `a655eb158aa8bae803fed9b7fcb9a086823893ba`.
- Parser/KDAT crosswalk: `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv`, blob `e0e55946b39caffc54046ac909535761f401e5b1`.
- KDAT object/client-ID candidate map: `Saidas/pxg_kdat_object_clientid_candidate_20261223.csv`, blob `c23d06b3e5de36e0804ac3f3f110197e49a79517`.
- Verified clientid translation: `Saidas/pxg_clientid_old_to_new_20261223.csv`, blob `8afdcd926b3137ee9c9c72260f767ace0c331dfb`.
- Native Item ID candidate crosswalk: `Saidas/pxg_kdat_native_item_id_candidate_crosswalk_20261223.csv`, blob `6c1cde7fcfe6da0401b0678b4e5b13050df62317`.

## Exact native ThingType 100 record

The native snapshot contains Item category, ThingType ID 100 in batch 0. It is an ordinary object (not the shared placeholder used by Item IDs 0–99) and its frame vector is complete:

- Frame width/height: 1 x 1.
- Pattern fields: layers=4, pattern_x=4, pattern_y=1, pattern_z=1, animation_phases=1.
- Expected and captured frame-reference count: 16.
- Ordered KIDX references: 1, 2, 3, ..., 16.
- Every A/B pair is 0/0.
- No object-memory or frame-vector read error; vector is not truncated.

This confirms the 16-reference shape directly from the native object snapshot.

## Important ID namespace distinction

Three separate records contain the number 100, but they do not establish the same identity:

1. **Native ThingType ID 100:** parser crosswalk sequence 1, category Item, ThingType ID 100. Its parser input interval is KDAT offset 308–459. The row is marked `outside_known_segments`, not crosswalk-verified to a physical KDAT object segment.
2. **KDAT object index 100:** candidate crosswalk row `100,99,100,,0,0,` (object index 100, KDAT record index 99, candidate OldClientId 100). The verified clientid map has no OldClientId 100 entry, so there is no New/Server ID from this candidate.
3. **Native Item ID candidate:** the candidate crosswalk row for KDAT object 100 has `no_old_to_new_entry`; both category assignment and object-to-ThingType identity remain unproven.

The equality of these numeric values is not evidence that native ThingType 100 is KDAT object 100, nor that either is server Item ID 100. The parser input interval for native ThingType 100 lies outside the known physical segment map; KDAT object index 100 is a different candidate row with no verified clientid translation.

## Resolver capture status

The UIItem capture files currently committed under `Saidas/pxg_uiitem_*20261225.jsonl` do not contain a validated UIItem context for category Item / ThingType ID 100. The broader capture includes other Item IDs and confirms that the hooks work, but it does not show the resolver consuming KIDX 1..16 for this ThingType.

KIDX 2 remains the one known low-KIDX pointer whose decoded KDAT offset is 4, outside all physical KDAT record intervals. The native ThingType 100 vector makes it a concrete target, but no runtime result for that reference has yet been captured.

## Conclusions and next experiment

- Proven: native Item ThingType 100 is a real, non-placeholder object with a complete 16-entry frame vector containing low KIDX 1..16.
- Proven: the parser crosswalk's first event is ThingType 100 at input offsets 308–459, but it is outside the currently known physical segment map.
- Proven: KDAT object index 100's OldClientId=100 candidate does not translate through the verified clientid map.
- Not proven: the game/server item identity for ThingType 100; its visual appearance; whether its KIDX 1..16 are resolved from cache, via fallback, or by a special path; and the decoded image data for KIDX 2.
- Next: capture the actual UI surface that renders this native ThingType ID, not a guessed game item number. Preserve the exact category/ThingType/reference index/KIDX tuple and resolver/cache/fallback result. In particular, a valid context for ThingType 100 with reference_index=1 and KIDX=2 would resolve the immediate uncertainty.

Do not synthesize SPR/DAT records from numeric coincidence or from the KIDX pointer offset alone.
