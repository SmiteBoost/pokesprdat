# KDAT tagged text marker (corrected interpretation)

Date: 2026-12-22

## Confirmed byte layout

Across the mapped KDAT object intervals, the scan found 7,465 accepted tagged text records. The validated byte structure is:

    u16 tag = 0x0090 | u16 post_tag_value | u16 text_length | ASCII bytes | 0x00

The value previously called category_code is exactly text_length + 20 for all 7,465/7,465 records. It is not an independent category identifier. For example, Bags and Toys both have length 4 and post-tag value 24; Foods, Items and Books all have length 5 and value 25.

Coverage:
- Mapped object intervals: 2,966
- Physical KDAT records: 2,967
- KDAT absolute extent: 5,702,099 bytes
- Candidate u16-length strings checked: 1,212,161
- Records preceded by tag 0x0090: 7,480
- Accepted printable tagged text records: 7,465
- Unique labels: 18
- Objects containing accepted labels: 742

## Important correction

Do not use the old category_code field as a Redemption category ID. The corrected manifest renames it post_tag_u16 and includes post_tag_minus_text_length, which is always 20.

The eight preceding bytes are preserved as raw diagnostic context only. They are not a fixed pair of u16 attributes: object 6 has a Utilities record preceded by 74 65 6d 2e 90 00 1d 00, where the first four bytes are the ASCII tail tem. from the previous text.

## Artifacts

- Original scan: pxg_scan_kdat_tagged_strings.py
- Original source manifest (legacy column naming): Saidas/pxg_kdat_tagged_strings_20261222.csv
- Corrected manifest: Saidas/pxg_kdat_tagged_string_fields_corrected_20261222.csv
- Reproducible field audit: pxg_audit_kdat_tagged_string_post_tag_field.py
- Analysis: Saidas/pxg_kdat_tagged_string_field_audit_20261222.md

Attribute grammar and mapping to Redemption remain unresolved; the string labels are usable text values, but their surrounding object context still needs native-reader verification.
