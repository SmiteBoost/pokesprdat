# KDAT 0x00A4 native ThingAttr case-164 cross-check

Date: 2026-12-23

## Result

The KDAT six-byte record `A4 00 | four payload bytes` now has a direct structural match in the native PE64 ThingType parser.

The native U16 dispatch table has 185 cases (0..184). Case **164 / 0x00A4** targets RVA **0x28F997** in the parser at RVA **0x28ECD0**. Its instructions call:

1. `0x46FFB0` — native U8 reader.
2. `0x46FFB0` — native U8 reader.
3. `0x470070` — native U16 reader.

The second byte is normalized to a boolean by `test al, al; setne`. The native object stores the first byte as a 32-bit value, the normalized second byte as a boolean, and the final U16 as a 16-bit value. The exact wire payload is therefore:

```text
A4 00 | u8_0 | bool_u8_1 | u16_le
```

This matches the six-byte KDAT record length exactly. It also corrects the previous interpretation: the old `field_a_u16` was only the little-endian composite of the first two payload bytes, not a native U16 field. The old `field_b_u16` is the final native U16.

## KDAT phase correlation

The corrected physical-segment scan previously established:

- **1,369** six-byte A4 records end exactly at a group gap boundary.
- **1,345 / 1,369 (98.25%)** precede a frame group with more than one animation phase.
- **24 / 1,369** precede a one-phase group.

The phase correlation supports an animation-related role for this native attribute, but does not reveal its semantic name or the meaning/units of the three payload fields.

## Evidence provenance

- Native scanner workflow: https://github.com/SmiteBoost/pxgfiles/actions/runs/51370044771
- Artifact: `pxg-native-pe-loader-xrefs`, artifact ID `17679605159`.
- Artifact SHA-256: `843ee2e8bd8117f1b9e58795f80b8a7fcefd060927a4f1458b36e106df4d3bf7`.
- Native outputs: `pxgme/thingtype_u16_dispatch.json`, `pxgme/thingtype_u16_dispatch.csv`, `pxgme/xref_functions.json`.
- The scanner confirms all 185 switch targets are inside the parser and on decoded instruction boundaries; 39 distinct target blocks serve those 185 case values.

## Reproduction

Run from the repository root:

```powershell
py pxg_audit_kdat_true_intergroup_gaps.py
py pxg_audit_kdat_a4_animation_tail.py --self-test
py pxg_audit_kdat_a4_animation_tail.py
```

The self-test validates the native payload decoder with examples `01 00 28 00` and `00 01 3c 00`. The full audit writes:

- `Saidas/pxg_kdat_a4_occurrences_20261223.csv`
- `Saidas/pxg_kdat_a4_tail_summary_20261223.csv`

## Conversion boundary

This is a native attribute wire-layout match, not a complete animation decoder. The attribute's semantic name, relationship to animation phases, units, loop behavior, and per-frame duration model remain unresolved. It must not be copied directly into Redemption's standard Animator block. The next step is to compare case 164's native runtime object behavior with the KDAT group/phase fields and then define an explicit conversion or preservation policy for Redemption.


## Native RTTI and consumer follow-up (2026-12-24)

The parser's case-164 node is no longer an anonymous payload. The `lea` at RVA `0x28F9DB` loads vtable `0x121D980`, whose RTTI resolves to `stdext::any::holder<Animation>` and whose native case list is `[164]`. The parser stores the first U8 as a U32 at node `+8`, the second U8 normalized to bool at `+0xC`, and the U16 at `+0xE`.

Consumers of the ThingType animation node at `ThingType+0x520` provide additional semantics:

- `0x33A900` reads node `+8`, `+0xC`, `+0xE`; it multiplies the U16 value by the ThingType count field at `+0x7C`, and uses the U8/bool values in elapsed-time and clamp/wrap phase selection.
- `0x33AC30` computes a total duration as the `+0x7C` count × U16 delay; when the delay is zero, this path uses 250 ms per frame. The U8 at node `+8` is compared with 1 to select the elapsed-time branch.
- `0x2D8D40` also uses the U16 as a frame interval (250 ms fallback) and the bool branch to choose clamped versus wrapping phase selection.
- `0x3806C0` returns true only when node `+8` equals 1 and node `+0xC` is true.

**Updated interpretation:** case 164 is an `Animation` payload with a U8 mode/count field, a boolean that controls clamp-versus-wrap phase behavior, and a U16 per-frame time interval. The U16 is multiplied by the ThingType count field at `+0x7C` to form a total duration; zero falls back to 250 ms in the observed timing paths. The bool's control-flow role is now clear (false clamps at the final phase; true wraps), but its source-level name is not proven. The U8 is compared with 1 to select special elapsed-time behavior, but its exact loop-count convention (including 0 and values above 1) remains unknown. This is a strong bridge toward Redemption `Animator`, not yet a complete conversion rule.


## Redemption 10.98 Animator comparison

The pinned OTClient Animator::unserialize contract reads an async byte, signed I32 loop count, signed I8 start phase, then one U32 min/max duration pair per phase. In that implementation, loop count 0 means infinite forward looping, positive 1 means one pass, and negative values select ping-pong behavior.

The native A4 payload is not a direct (loop_count, async, delay) tuple. Further control-flow tracing in consumers 0x33A900 and 0x33AC30 establishes:

- The U8 stored at Animation node +8 is a mode flag. Only value 1 activates a time offset read as a U32 from ThingType +0x59; it is not the loop count.
- The bool at Animation node +0xC controls clamp versus wrap. False clamps elapsed time to total_duration - 1 before phase division; true allows elapsed time to wrap modulo total duration. This is consistent with OTClient loop_count=1 when false and loop_count=0 when true.
- The U16 at Animation node +0xE is the fixed per-phase interval. The consumers calculate phase_count * delay; when delay is zero, the observed paths use 250 ms. Candidate durations are therefore [delay, delay] repeated for each phase, with 250 ms as the zero-delay fallback.
- When mode is 1, the consumers subtract the ThingType +0x59 U32 from elapsed time; another path returns that value modulo total duration. This is a per-ThingType time offset. Its exact source-level name and how it should map to OTClient start_phase are not yet proven.
- OTClient async is a separate internal-clock versus global-clock behavior. The native code observed here uses global time plus an optional ThingType offset, so equating mode 1 directly with Animator.async=true would be premature.

Candidate conversion, still not production-safe: map the bool to loop count (0 for wrap, 1 for clamp); repeat the fixed delay as [min,max] per phase; capture ThingType +0x59 and determine whether it is always aligned to the delay so it can be converted to a phase index. Keep Animator.async unresolved until the timebase behavior is compared. Do not emit this mapping into final DAT before runtime capture and rendered timing validation.


## A4 key multiplicity and candidate Item crosswalk (2026-12-24)

Joining the 1,345 exact six-byte A4 tail records to the existing KDAT object-ID candidate crosswalk yields 352 distinct KDAT object indices; 1,277 of the 1,345 rows have a candidate native Item ID. The animation key `(animation_phases, first_U8, normalized_bool, U16_delay)` has only 286 unique values; 141 keys are duplicated, with maximum multiplicity 91. Therefore, metadata equality alone is not enough for many ThingTypes. The new runtime crosswalk also compares candidate new Item ID with the captured native ThingType ID to disambiguate where possible; this remains a validation signal, not an automatic ID assignment.

The crosswalk now distinguishes object-level and group-record-level resolution. A candidate Item-ID equality can isolate one KDAT object index while multiple A4 tail records within that same object remain; those cases are labeled `CANDIDATE_ID_DISAMBIGUATED_OBJECT_GROUP_AMBIGUOUS` rather than treated as a unique A4 record.

The runtime A4 crosswalk now exports the candidate start phase derived from `(ThingType[+0x59] % (phases * effective_delay)) // effective_delay`, plus the remaining milliseconds within that phase. If the remainder is nonzero, this cannot be represented exactly by OTClient's integer start_phase alone. The candidate loop count and repeated fixed durations are also emitted, while async remains null/unresolved.


## Existing parser-window A4 evidence

A scan of the committed parser-capture attempt-2 windows found 1,168 raw A4 tag occurrences across 783 distinct ThingType IDs. All 1,168 had a bounded six-byte record with mode U8 <=1 and bool U8 <=1; there are 34 distinct (mode, bool, delay) signatures, and 273 ThingType IDs have multiple hits (maximum five). The most frequent signatures overlap strongly with the KDAT A4 tail audit, including (0,1,100), (1,1,100), (0,1,175), (1,1,150), and (0,1,200).

This is useful independent evidence that the parser-capture byte windows contain real A4 metadata, but the windows are bounded diagnostic slices and do not include phase count. The new CI audit `pxg_audit_parser_capture_a4_crosswalk.py` joins these signatures to KDAT A4 tail rows and the candidate object-to-Item-ID map. It is a consistency check, not a final ThingType assignment; repeated signatures remain ambiguous.
