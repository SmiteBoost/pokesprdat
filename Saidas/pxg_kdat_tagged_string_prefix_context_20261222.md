# KDAT tagged-text prefix context

Date: 2026-12-22

This report supplements the confirmed tagged text-field layout:

`u16 0x0090 | u16 code | u16 length | ASCII | NUL`

For each accepted text occurrence, it records the u16 word immediately before the tag and the u16 word eight bytes before the text-length field. The raw values are **not yet mapped to attributes**.

## Most common word immediately before tag 0x0090

- `0x0086`: 1173 occurrences across 74 objects (e.g. Toys, code 0x0018)
- `0x0086`: 1012 occurrences across 166 objects (e.g. Furnitures, code 0x001e)
- `0x0011`: 809 occurrences across 228 objects (e.g. Addons, code 0x001a)
- `0x0008`: 451 occurrences across 113 objects (e.g. Furnitures, code 0x001e)
- `0x0086`: 361 occurrences across 45 objects (e.g. Pokemon, code 0x001b)
- `0x0086`: 311 occurrences across 21 objects (e.g. Held Items, code 0x001e)
- `0x0011`: 304 occurrences across 48 objects (e.g. Held Items, code 0x001e)
- `0x0015`: 244 occurrences across 54 objects (e.g. Furnitures, code 0x001e)
- `0x0011`: 234 occurrences across 131 objects (e.g. Bags, code 0x0018)
- `0x0086`: 208 occurrences across 10 objects (e.g. Addons, code 0x001a)
- `0x0011`: 203 occurrences across 22 objects (e.g. Foods, code 0x0019)
- `0x0012`: 187 occurrences across 68 objects (e.g. Furnitures, code 0x001e)
- `0x0011`: 117 occurrences across 63 objects (e.g. Items, code 0x0019)
- `0x0086`: 108 occurrences across 22 objects (e.g. Bags, code 0x0018)
- `0x000e`: 106 occurrences across 29 objects (e.g. Furnitures, code 0x001e)
- `0x0011`: 106 occurrences across 78 objects (e.g. Utilities, code 0x001d)
- `0x0011`: 94 occurrences across 16 objects (e.g. Stones, code 0x001a)
- `0x0005`: 92 occurrences across 26 objects (e.g. Furnitures, code 0x001e)
- `0x0006`: 91 occurrences across 33 objects (e.g. Furnitures, code 0x001e)
- `0x0000`: 90 occurrences across 35 objects (e.g. Outfits, code 0x001b)
- `0x0086`: 86 occurrences across 31 objects (e.g. Utilities, code 0x001d)
- `0x0011`: 75 occurrences across 26 objects (e.g. Furnitures, code 0x001e)
- `0x0011`: 72 occurrences across 11 objects (e.g. Books, code 0x0019)
- `0x000c`: 69 occurrences across 12 objects (e.g. Furnitures, code 0x001e)
- `0x0086`: 55 occurrences across 11 objects (e.g. Students, code 0x001c)
- `0x0011`: 50 occurrences across 2 objects (e.g. Students, code 0x001c)
- `0x0004`: 48 occurrences across 25 objects (e.g. Furnitures, code 0x001e)
- `0x0086`: 33 occurrences across 12 objects (e.g. Items, code 0x0019)
- `0x0002`: 32 occurrences across 12 objects (e.g. Furnitures, code 0x001e)
- `0x0011`: 32 occurrences across 9 objects (e.g. Supplies, code 0x001c)

## Most common word eight bytes before the text-length field

- `0x0011`: 1109 occurrences across 73 objects (e.g. Toys, code 0x0018)
- `0x0007`: 802 occurrences across 225 objects (e.g. Addons, code 0x001a)
- `0x0008`: 616 occurrences across 126 objects (e.g. Furnitures, code 0x001e)
- `0x001a`: 601 occurrences across 128 objects (e.g. Furnitures, code 0x001e)
- `0x0011`: 455 occurrences across 120 objects (e.g. Furnitures, code 0x001e)
- `0x0011`: 309 occurrences across 19 objects (e.g. Held Items, code 0x001e)
- `0x0011`: 297 occurrences across 39 objects (e.g. Pokemon, code 0x001b)
- `0x0007`: 295 occurrences across 45 objects (e.g. Held Items, code 0x001e)
- `0x0015`: 285 occurrences across 36 objects (e.g. Furnitures, code 0x001e)
- `0x0004`: 234 occurrences across 131 objects (e.g. Bags, code 0x0018)
- `0x0011`: 208 occurrences across 10 objects (e.g. Addons, code 0x001a)
- `0x0007`: 201 occurrences across 22 objects (e.g. Foods, code 0x0019)
- `0x0012`: 149 occurrences across 41 objects (e.g. Furnitures, code 0x001e)
- `0x0002`: 90 occurrences across 35 objects (e.g. Outfits, code 0x001b)
- `0x0011`: 87 occurrences across 28 objects (e.g. Bags, code 0x0018)
- `0x0005`: 81 occurrences across 29 objects (e.g. Furnitures, code 0x001e)
- `0x0006`: 68 occurrences across 31 objects (e.g. Furnitures, code 0x001e)
- `0x0000`: 60 occurrences across 26 objects (e.g. Furnitures, code 0x001e)
- `0x0005`: 60 occurrences across 33 objects (e.g. Items, code 0x0019)
- `0x0011`: 55 occurrences across 11 objects (e.g. Students, code 0x001c)
- `0x0000`: 55 occurrences across 36 objects (e.g. Utilities, code 0x001d)
- `0x0067`: 53 occurrences across 11 objects (e.g. Pokemon, code 0x001b)
- `0x0007`: 50 occurrences across 8 objects (e.g. Stones, code 0x001a)
- `0x0004`: 49 occurrences across 24 objects (e.g. Furnitures, code 0x001e)
- `0x0067`: 48 occurrences across 5 objects (e.g. Bags, code 0x0018)
- `0x000a`: 48 occurrences across 18 objects (e.g. Furnitures, code 0x001e)
- `0x0002`: 47 occurrences across 1 objects (e.g. Students, code 0x001c)
- `0x0005`: 44 occurrences across 8 objects (e.g. Stones, code 0x001a)
- `0x0002`: 37 occurrences across 15 objects (e.g. Furnitures, code 0x001e)
- `0x0000`: 37 occurrences across 14 objects (e.g. Toys, code 0x0018)

The full cross-tab is in `Saidas/pxg_kdat_tagged_string_prefix_context_20261222.csv`. Frequent values such as `0x0011` and `0x0086` are evidence of repeated context, not yet named fields.
