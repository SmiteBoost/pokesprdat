# Item 100 parser interval inside KDAT record 2 — 2026-12-25

## Finding

The native parser crosswalk for Item ThingType 100 is not merely an unmatched byte window. Its exact consumed interval is physically contained inside a known top-level KDAT record:

- Parser sequence: 1
- Native category / ID: Item / 100
- Input cursor: 300 -> 451
- Decrypted KDAT stream base: +8
- Exact KDAT interval: [308, 459)
- Exact 256-byte window match: true
- Global window occurrences: 1
- Current physical segment mapping: `outside_known_segments`

The KDAT record dump independently identifies record index 2 as byte interval [235, 1131), size 896, with extracted string metadata `Stones`. Therefore [308,459) is fully inside record 2. This is a containment fact only: the string `Stones` does not prove that native ThingType 100 is the Stones item, and no identity is assigned from the string.

## Why the segment map misses it

The current `pxg_kdat_object_segments.csv` has no row for KIDX object index 2. The KDAT record dump, however, does contain record index 2 at [235,1131). The record index and KIDX object index are separate namespaces. The existing low-KIDX audit established that the KIDX pointer entry for object index 2 decodes to offset 4, inside the container header, and must not be silently equated with the record ordinal 2.

The new evidence narrows the gap: Item 100's parser input is in the bytes of KDAT record ordinal 2, while the existing object-segment manifest has no validated internal segment for KIDX object 2. It does not establish that KIDX object 2 owns the entire record, or that the parser interval is a frame-group payload.

## Reproduction sources

- `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv`: first row records Item/100, cursor 300..451, KDAT offset 308..459, stream base 8, unique exact 256-byte window, and `outside_known_segments`.
- `Saidas/pxg_kdat_record_dump/kdat_records.csv`: record index 2 has offset 235, end 1131, size 896, string metadata `Stones`.
- `Saidas/pxg_kdat_object_segments.csv`: no row for KIDX object index 2; the first rows include object 0 and object 3, with object 2 absent.
- `Saidas/pxg_thingtype_item100_identity_audit_20261225.md`: prior identity and runtime-resolver limitations remain in force.

## Next technical step

Inspect and decode record 2's internal structure over [235,1131), correlating parser-consumed ranges for adjacent ThingTypes with group markers and descriptor cardinalities. Keep the following identities separate throughout:

1. KDAT record ordinal 2;
2. KIDX object index 2;
3. native Item ThingType ID 100;
4. any OldClientId/NewServerId mapping.

Only promote an ownership edge if byte boundaries, parser consumption, and the native frame-reference vector agree. Do not synthesize KIDX 2 or any production SPR/DAT record from this containment result.
