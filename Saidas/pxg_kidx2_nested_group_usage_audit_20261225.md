# KIDX 2 usage inside accepted KDAT object groups — 2026-12-25

## Result

All six committed parts of the flattened KDAT reference-usage export were checked, covering **113,646 accepted 8-byte reference tuples** from the conservative FF FF group scanner.

- KIDX 2 occurrences: **0**.
- Rows scanned: 113,646.
- CSV parts: 6 (20,000 rows in each of parts 01–05; 13,646 rows in part 06).
- The source report records 74,607 distinct KIDX values across the accepted reference export.
- The separate recursive low-KIDX graph also has KIDX 2 as its only unresolved node: it has no object-segment row and therefore no accepted nested groups to scan.

This is a negative result within the accepted physical-object group export only. It does not prove that no opaque, unframed, or otherwise unparsed KDAT structure contains the numeric value 2.

## Contrast with the native Item ThingType 100 vector

The native parser crosswalk and raw KDAT bytes independently establish that Item ThingType 100 contains one valid frame group at absolute interval [308,459):

- Marker at 322: FF FF.
- Descriptor at 324: 01 01 01 04 04 01 01.
- Sixteen 8-byte tuples begin at 331.
- Their KIDX values are 1 through 16 in order, with A=0 and B=0.
- KIDX 2 is reference_index 1 (zero-based), at absolute byte interval [339,347).

Therefore, KIDX 2 is present in the top-level native ThingType 100 frame vector, but absent from all 113,646 accepted references found inside the scanned physical KDAT object groups.

## Pointer and segment cross-check

The decrypted KIDX pointer table uses the DWORD at file offset 16 + 4*KIDX, decoded with XOR 0xBABACA11. For KIDX 2, the decoded value is 4. The pointer map has no physical KDAT record or object segment for this index; the decoded value lands in the 8-byte KDAT container header's Adler-32 field.

Keep these identities separate:
- KIDX index 2;
- physical KDAT record ordinal 2, which occupies [235,1131);
- native Item ThingType ID 100;
- the second reference in Item 100's vector.

The physical record ordinal 2 is not the missing KIDX object 2.

## Interpretation

The evidence is consistent with KIDX 2 being a reserved/empty/special top-level reference rather than a normal nested KDAT object. It is not enough to select among those meanings. In particular, the absence of a nested group does not prove the native resolver returns a blank image: it could use a cache path, a special-case entry, a default buffer, or another behavior not represented by the static group export.

Do not remove the reference, change its pointer, reinterpret offset 4 as offset 8, or synthesize a sprite/object. The decisive missing evidence remains a valid UIItem runtime context for category Item, ThingType ID 100, reference_index 1, KIDX 2, followed through the resolver result and any fallback lookup/seek.

## Reproduction

The result was reproduced by reading the header and all data rows from:

- Saidas/pxg_kdat_kidx_reference_usage_part01.csv
- Saidas/pxg_kdat_kidx_reference_usage_part02.csv
- Saidas/pxg_kdat_kidx_reference_usage_part03.csv
- Saidas/pxg_kdat_kidx_reference_usage_part04.csv
- Saidas/pxg_kdat_kidx_reference_usage_part05.csv
- Saidas/pxg_kdat_kidx_reference_usage_part06.csv

Filter the `kidx_index` column for the exact string `2`. All six parts return zero rows. Then compare the result with the Item 100 parser interval and the pointer map row for KIDX 2.

No production SPR/DAT artifact was modified.

## Conditional decode if the generic image fallback seeks to KDAT offset 4

The audited common image fallback reads two U16 values and XOR-decodes each with 0xFACE, then reads a U32 payload size and XOR-decodes it with 0xBABACA11. It rejects decoded payload sizes above 0xFFFFFF before reading/decompressing the payload (fallback RVA 0x29C9F0, size check at RVA 0x29CB0F).

If the runtime KIDX-2 table row selects the KDAT reader and seeks to the raw pointer offset 4, the eight bytes at that location decode as:

| Field | Encoded bytes/value | Decoded value |
|---|---|---:|
| Width | 0xE071 XOR 0xFACE | 6,847 |
| Height | 0x9F28 XOR 0xFACE | 26,086 |
| Payload size | 0x9E04DDF9 XOR 0xBABACA11 | 616,437,736 bytes |

The decoded payload size exceeds the native fallback's 0xFFFFFF (16,777,215-byte) limit by a wide margin. Thus, **if** KIDX 2 reaches this generic fallback using that KDAT reader/offset pair, it cannot produce a valid image through this path; the fallback should reject it at the size check. This does not prove that the runtime selects that reader for KIDX 2, nor does it exclude a cache hit or a separate special-case path. No valid Item 100/KIDX 2 runtime context has been captured yet.
