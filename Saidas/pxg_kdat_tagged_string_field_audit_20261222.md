# KDAT tagged text marker: corrected post-tag field interpretation

Date: 2026-12-22

## Confirmed byte structure

Across all 7,465 accepted records, the repeated structure is:

    u16 tag = 0x0090 | u16 post_tag_u16 | u16 text_length | ASCII bytes | 0x00

**The post-tag u16 is exactly text_length + 20 in 7,465/7,465 records.** It is therefore not an independent category identifier. Earlier artifacts called it category_code; that name was misleading and is superseded by this audit.

Examples:

| Label | Text length | Post-tag u16 | Difference |
|---|---:|---:|---:|
| Bags | 4 | 24 (0x0018) | 20 |
| Toys | 4 | 24 (0x0018) | 20 |
| Foods | 5 | 25 (0x0019) | 20 |
| Items | 5 | 25 (0x0019) | 20 |
| Addons | 6 | 26 (0x001A) | 20 |
| Pokemon | 7 | 27 (0x001B) | 20 |
| Students | 8 | 28 (0x001C) | 20 |
| Utilities | 9 | 29 (0x001D) | 20 |
| Furnitures | 10 | 30 (0x001E) | 20 |

The same post-tag value is shared by different labels whenever their text lengths match. This confirms the value is length-derived, not a category ID.

## Coverage

- Accepted tagged text records: **7,465**.
- Unique text labels: **18**.
- Objects containing these labels: **742**.
- Post-tag value range: **24..30**.
- Distinct post-tag values: **7**, exactly one per observed text length 4..10.
- The first four bytes of the recorded preceding-8-byte context are all printable ASCII in **10** rows; all eight bytes are printable ASCII in **0** rows.
- Blindly decoding those first four preceding bytes as two u16 values yields **257** distinct pairs; this context is not a guaranteed attribute pair.

Concrete counterexample: object 6 has a Utilities record whose preceding bytes are `74 65 6d 2e 90 00 1d 00`. The first four bytes are ASCII `tem.` from the previous text, followed by the 0x0090 marker. Therefore the bytes immediately before the tag cannot universally be interpreted as two u16 properties.

## Corrected terminology

- `tag_u16`: the confirmed marker 0x0090.
- `post_tag_u16`: the following 16-bit value, always text_length + 20.
- `text_length`: the following 16-bit byte length, exactly equal to the ASCII label length.
- `label`: the actual category-like text value.
- `preceding_8_hex_raw`: diagnostic context only; do not parse it as a fixed pair of attributes.

## Reproduction

    py pxg_audit_kdat_tagged_string_post_tag_field.py

Outputs:
- `Saidas/pxg_kdat_tagged_string_fields_corrected_20261222.csv`
- `Saidas/pxg_kdat_tagged_string_field_audit_20261222.md`

The script verifies the marker, the exact text length, and the +20 relation for every row. It preserves preceding bytes as raw context instead of assigning unverified semantics.

## Native ThingType case-144 cross-check (2026-12-23)

The PE64 ThingType dispatch table identifies case 144 (`0x0090`) with a handler at RVA `0x28FB9C`. The handler reads a U16 size field, a U16-length-prefixed string, two U64 values, and two U8 values normalized to booleans.

The existing equation `post_tag_u16 == text_length + 20` now has a direct structural explanation: the 20 bytes are the two-byte string length prefix plus the 18-byte U64/U64/U8/U8 tail. This strongly supports interpreting the post-tag U16 as the remaining payload size, not a category identifier.

The old tagged-string scanner also required a zero byte immediately after the text. Under the native layout, that byte is the low byte of the first U64, not a wire NUL terminator. The 7,465 accepted records therefore represent a scan filtered by that byte condition; a new exact-physical-gap audit is being run without the NUL assumption to measure the full distribution.

Native crosswalk report: `Saidas/pxg_native_case_to_kdat_tag_crosswalk_20261223.md`.
