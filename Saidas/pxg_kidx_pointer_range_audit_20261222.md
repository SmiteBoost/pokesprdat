# KIDX pointer ranges relative to outer SPR records

Date: 2026-12-22

## Global counts

The full KIDX-to-SPR mapping has 291,937 entries, all with status `MATCH`. Grouping them by exact outer parent (`shard`, `ordinal`) gives 219,922 distinct parent records.

| Measure | Count |
|---|---:|
| KIDX entries | 291,937 |
| Unique outer parent records | 219,922 |
| KIDX pointers inside compressed payload | 291,298 |
| KIDX pointers inside the 8-byte outer header | 639 |
| KIDX pointers outside the parent range | 0 |
| Parents with more than one KIDX entry | 71,616 |

Parent multiplicity:

| KIDX entries on one parent | Parent records |
|---:|---:|
| 1 | 148,306 |
| 2 | 71,243 |
| 3 | 348 |
| 4 | 24 |
| 5 | 1 |

The maximum observed multiplicity is five KIDX indices on parent shard 27 / ordinal 8738 (indices 204585, 204586, 204587, 204589, 204590).

## Pointer classification

For each mapped KIDX entry, `delta_payload` is measured relative to the first byte after the 8-byte SPR outer header. The classification is:

- `COMPRESSED_PAYLOAD`: `0 <= delta_payload < record_size`.
- `OUTER_HEADER`: `-8 <= delta_payload < 0`.
- `OUTSIDE_PARENT`: any other value.

Observed delta range is -8 to 588545. There are 75 pointers at delta zero. All 639 negative pointers land inside the outer record header; none are before the header. No pointer is at or beyond the end of its mapped compressed payload.

Examples of header pointers include KIDX 6558 at delta -8 (shard 0 / record 6557) and KIDX 2988 at delta -1 (shard 0 / record 2985). These must not be handled as byte offsets into zlib data.

## Interpretation boundary

Most KIDX pointers are physically inside the parent compressed payload, but this does not mean they start standalone zlib streams. Separate tests on five references show that their offsets lie inside one continuous DEFLATE block and suffix decompression fails. The parent grouping is a trustworthy physical association; the semantic interpretation of an in-payload KIDX offset is still unresolved.

Do not turn all in-payload offsets directly into sprite starts or raw RGBA offsets. The exact native-capture matcher now exports pointer-range status and separates header pointers from payload pointers.

## Reproduction

Run:

    py pxg_audit_kidx_pointer_ranges.py

The script writes `Saidas/pxg_kidx_parent_pointer_ranges_20261222.csv`, one row per outer parent, with the KIDX count and each pointer range classification.
