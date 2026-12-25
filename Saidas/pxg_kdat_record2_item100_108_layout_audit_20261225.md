# KDAT record 2 contains consecutive Item ThingTypes 100–108 — 2026-12-25

## Finding

The decrypted KDAT record dump and native parser crosswalk show that KDAT record ordinal 2 (absolute byte interval [235,1131), 896 bytes) contains nine consecutive, contiguous native parser intervals:

| Native ThingType | KDAT start | KDAT end | Bytes |
|---:|---:|---:|---:|
| Item 100 | 308 | 459 | 151 |
| Item 101 | 459 | 514 | 55 |
| Item 102 | 514 | 533 | 19 |
| Item 103 | 533 | 650 | 117 |
| Item 104 | 650 | 801 | 151 |
| Item 105 | 801 | 826 | 25 |
| Item 106 | 826 | 919 | 93 |
| Item 107 | 919 | 1012 | 93 |
| Item 108 | 1012 | 1105 | 93 |

The nine intervals for Items 100–108 are contiguous with no gaps or overlaps, and all are fully contained in record ordinal 2. The 73-byte prefix [235,308) remains outside the currently captured parser intervals and is not assigned here. The apparent 26-byte suffix [1105,1131) is not unclassified: it is the first 26 bytes of Item ThingType 109, whose complete parser interval is [1105,1200) and continues 69 bytes into physical record ordinal 3.

## Item 100 frame vector decoded from raw record bytes

The Item 100 interval begins at absolute KDAT offset 308. Its frame-group marker/descriptor sequence includes:

- marker `FF FF` at absolute offset 322;
- descriptor bytes `01 01 01 04 04 01 01`, matching the captured 1×1 frame dimensions, 4 layers, pattern X=4, pattern Y=1, pattern Z=1, and 1 animation phase;
- sixteen consecutive 8-byte little-endian entries beginning at absolute offset 331.

The low 32-bit values of those entries are exactly KIDX 1 through KIDX 16. Their absolute entry starts are 331, 339, 347, ..., 451. Each entry occupies 8 bytes, so the final entry ends at 459, exactly the parser interval boundary.

In particular, KIDX 2 is the second vector entry (zero-based reference index 1) at absolute KDAT offset 339. This matches the native snapshot's second reference and identifies the exact serialized location of the anomalous reference. It does not explain the KIDX seek-table behavior or the decoded KIDX pointer offset 4.

## Significance and limits

This is stronger than merely locating Item 100's parser window inside a record: the raw record bytes directly preserve the same 16-entry KIDX vector and dimension tuple observed in the native ThingType snapshot. The neighboring parser intervals establish that record ordinal 2 contains Items 100–108 in full and the beginning of Item 109. Item 109 crosses into record ordinal 3 at absolute offset 1131; KIDX 73 itself spans [1128,1136), with 3 bytes in record 2 and 5 in record 3.

Do not equate KDAT record ordinal 2 with KIDX object index 2. The fact that the KIDX 2 entry occurs inside Item 100's serialized vector does not establish that KIDX object 2 owns record ordinal 2 or that the record's extracted string `Stones` names Item 100. The 73-byte prefix remains unassigned. The former 26-byte suffix is now identified as the start of Item 109, not as a separate record trailer.

## Reproduction sources

- `Saidas/pxg_kdat_record_dump/kdat_records.jsonl`: record index 2, offset 235, end 1131, size 896, SHA-256 `24847e17a0db86cb300d99c453ae3a16576d45e5a21e6b395023b09fcb4f8dd8`.
- `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv`: parser sequences 1–10, Item IDs 100–109; Item 109 spans [1105,1200).
- `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl`: native Item 100 vector shape and references.
- `Saidas/pxg_thingtype_item100_identity_audit_20261225.md`: identity caveats and resolver-capture limitations.
- `Saidas/pxg_item100_kdat_record2_interval_audit_20261225.md`: initial containment finding.

## Next steps

1. Explain the 73-byte prefix [235,308) without assuming it is a ThingType payload.
2. Compare the serialized record structures for Items 100–108 with the native frame-vector snapshots and parser field writes.
3. Trace KIDX 2 through the runtime lookup/cache path; its serialized location is now known, but its sprite resolution remains unobserved.
4. Keep all record/object/ThingType/server-ID namespaces separate. Do not synthesize production DAT/SPR entries from this finding.

No production SPR/DAT artifact was modified.
