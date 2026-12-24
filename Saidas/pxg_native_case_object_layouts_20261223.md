# Native ThingType custom-attribute object layouts

Date: 2026-12-23

Source: PE64 parser and RTTI disassembly from workflow run #17, artifact `pxg-native-pe-loader-xrefs` ID `17685396241`, files `thingtype_parser_vtable_rtti.json` and `thingtype_parser_vtable_methods.json`. The parser function spans RVA `0x28ECD0..0x2921AD`.

This note records native allocation and member offsets for the three custom attribute cases whose KDAT wire shapes have been matched.

## Case 144 / KDAT 0x0090

Handler target: `0x28FB9C`. Allocation size: `0x40` bytes.

Wire reader sequence:
1. U16 declared size.
2. U16-length-prefixed string.
3. U64.
4. U64.
5. U8 normalized to bool.
6. U8 normalized to bool.

The resulting linked node is laid out as:

| Offset | Width | Stored value |
|---:|---:|---|
| `+0x00` | 8 | vtable pointer (`0x121D740`, `stdext::any::holder<MarketData>`) |
| `+0x08` | 0x20 | native string object |
| `+0x28` | 8 | first U64 |
| `+0x30` | 8 | second U64 |
| `+0x38` | 1 | first normalized boolean |
| `+0x39` | 1 | second normalized boolean |
| `+0x3A..0x3F` | 6 | unused/padding in this handler |

The string is constructed in-place at node offset +8. The two U64 values are copied as a 16-byte pair to +0x28, and the two normalized booleans are stored together as a 16-bit word at +0x38.

The declared-size U16 is read before the string but is not stored as a member in this node; it is used as part of the parsing/validation path.

## Case 164 / KDAT 0x00A4

Handler target: `0x28F997`. Allocation size: `0x10` bytes.

Wire payload after the tag: U8, U8 normalized to bool, U16.

| Offset | Width | Stored value |
|---:|---:|---|
| `+0x00` | 8 | vtable pointer (`0x121D980`, `stdext::any::holder<Animation>`) |
| `+0x08` | 4 | first U8 zero-extended to U32 |
| `+0x0C` | 1 | second U8 normalized to bool |
| `+0x0D` | 1 | padding |
| `+0x0E` | 2 | final U16 |

This confirms that the former little-endian composite of the first two bytes is not a native U16 member.

## Cases 103 / 134 / KDAT 0x0067 and 0x0086

Both dispatch values target `0x28EE50` and share the same allocation path.

| Offset | Width | Stored value |
|---:|---:|---|
| `+0x00` | 8 | vtable pointer (`0x121DB00`, `stdext::any::holder<bool>`) |
| `+0x08` | 1 | constant 1 |
| `+0x09..0x0F` | 7 | not written by this handler |

The handler allocates 0x10 bytes, stores the node in an indexed pointer slot and may invoke virtual method slot +8 on a prior node. It performs no KDAT stream reads. The meanings of the indexed slots and virtual method remain unknown.

## Interpretation boundary

The layouts are native in-memory object shapes, not serialized Redemption DAT structures. Do not copy these offsets, vtable pointers or object nodes into the output DAT. They are useful only to distinguish parser behavior and to guide future consumer/vtable analysis.

KDAT wire crosswalk and occurrence counts are documented in `Saidas/pxg_native_case_to_kdat_tag_crosswalk_20261223.md`.

## RTTI type map for all vtables referenced by the ThingType parser

The native Itanium RTTI audit resolved 21 distinct `stdext::any::holder<T>` instances:

| Vtable RVA | Native holder type | Case values |
|---:|---|---:|
| `0x121D740` | `MarketData` | 144 |
| `0x121D770` | `FadeVisibility` | 162 |
| `0x121D7A0` | `DayCycleTransition` | 182 |
| `0x121D7D0` | `ThingAnimationTypes` | 117 |
| `0x121D830` | `Light` | 22 |
| `0x121D8C0` | `Shadow` | 161 |
| `0x121D920` | `TPoint<int>` | 125, 163, 166, 167 |
| `0x121D980` | `Animation` | 164 |
| `0x121D9B0` | `SoundData` | 115 |
| `0x121D9E0` | `std::string` | 102, 105, 109, 165 |
| `0x121DA10` | `std::list<std::pair<CollisionRect,uint8>>` | 181 |
| `0x121DA40` | `std::map<std::string,std::string>` | 116 |
| `0x121DA70` | `std::pair<int,int>` | 173, 176 |
| `0x121DAA0` | `std::vector<std::string>` | 117, 171, 172 |
| `0x121DAD0` | `std::vector<std::tuple<uint8,uint32>>` | 171 |
| `0x121DB00` | `bool` | 35, 101, 103, 107-114, 118-120, 123, 126, 127, 130, 134, 135, 169, 183 |
| `0x121DB30` | `float` | 124, 184 |
| `0x121DB60` | `uint8` | 168 |
| `0x121DB90` | `int` | 26, 121 |
| `0x121DBC0` | `uint16` | 0, 9, 10, 29, 33, 156, 177, 179 |
| `0x121DBF0` | `uint64` | 174 |

The parser calls vtable slot 1 (`vtable + 8`) when replacing a previous node. Disassembly shows this is holder cleanup/deletion: e.g. the bool and Animation nodes free 0x10 bytes, while MarketData releases its string and then its 0x40-byte holder. These are lifecycle methods, not attribute value consumers.

Report and method disassembly: `Saidas/pxg_native_parser_itanium_rtti_audit_20261223.md` and workflow artifact `17685396241`.


## Case 117 / KDAT 0x0075 — ThingAnimationTypes

Handler begins at RVA `0x290382`. The parser reads a U16 count. If nonzero, it reads exactly `count` U32 values into a vector. It then reads a second U16 and a U8 normalized to bool. RTTI identifies the allocated 0x28-byte node as `stdext::any::holder<ThingAnimationTypes>` (vtable `0x121D7D0`).

Native node layout:

| Offset | Width | Stored value |
|---:|---:|---|
| `+0x00` | 8 | vtable pointer (`stdext::any::holder<ThingAnimationTypes>`) |
| `+0x08` | 8 | U32 vector begin |
| `+0x10` | 8 | U32 vector end |
| `+0x18` | 8 | U32 vector capacity/end |
| `+0x20` | 4 | second U16 zero-extended to U32 |
| `+0x24` | 1 | final U8 normalized to bool |
| `+0x25..0x27` | 3 | padding |

The node is linked through ThingType `+0x3A8`. Native functions `0x3818C0` and `0x381D00` test whether this field is present, but the current disassembly does not yet establish the meaning of the U32 list, trailing U16, or bool. Preserve these as opaque `ThingAnimationTypes` metadata; do not map them to Animator start phase or animation names yet.

Physical-location note: the first scan of the true inter-group gap manifest found no 0x0075 candidates. This does not show the attribute is absent; the case may live inside the physical object segment rather than the inter-group gap. A full decrypted-KDAT scan with segment attribution is now being added.

Full-file location audit (CI run `51618921690`, artifact `17780983961`) scanned the decrypted KDAT: 820 raw `0x0075` occurrences, 735 structurally decodable candidates, 286 candidates whose decoded record fits inside a mapped physical object segment, and 273 with a bool byte of 0 or 1. None ended exactly at a segment boundary. These counts are still far too permissive to establish real case-117 records; many candidates are likely coincidental byte patterns. The exact runtime-captured U32 vector plus trailing U16/bool must be matched byte-for-byte before assigning an object index.

The parser allocates exactly 0x28 bytes for this node. There is no in-node next pointer at `+0x28`; the previous ThingType `+0x3A8` pointer is passed separately to helper `0x28B8B0` after the new node is stored. The helper body at RVA `0x28B8B0` is now confirmed: it tests RCX, returns if null, otherwise loads the holder vtable and tail-jumps to vtable slot `+8` (the virtual destructor). Thus the parser replaces the prior type-erased holder and destroys it; it does not retain an in-node linked list. The runtime capture of the current node at `+0x3A8` is the correct snapshot.

RTTI vtable-method corroboration from the native parser vtable report:

- `ThingAnimationTypes` vtable `0x121D7D0`: destructor `0xBAF840` releases the vector allocation using begin/end/capacity fields and deletes a `0x28`-byte holder; copy constructor `0xCA7770` allocates a `0x28`-byte holder and copies the vector payload.
- `Animation` vtable `0x121D980`: destructor `0xBAF9B0` deletes a `0x10`-byte holder; copy constructor `0xCA7AB0` allocates a `0x10`-byte holder and copies the eight-byte payload at `+8`.

This confirms the two holder sizes and that neither payload has an in-node link field. The parser's `0x28B8B0` helper receives the previous holder pointer after the new holder is installed; this is consistent with a type-erased replacement/assignment path, though the helper body is still pending direct disassembly.

A conservative post-filter of the full-file candidates (record inside segment, bool byte 0/1, all vector U32 values below 100,000, count <=64 and trailing U16 <=4096) leaves 75 rows. All 75 have count zero and flag zero; 65 are repeated within object index 525 at regular offsets. There are zero non-empty vectors under this filter. This strongly suggests the remaining rows are coincidental zero/padding patterns, not reliable case-117 records. No KDAT object assignment is made from this scan.


### Helper 0x28B8B0 — confirmed type-erased holder destruction

The function is 17 bytes (`0x28B8B0..0x28B8C1`): `test rcx,rcx`; `je return`; `mov rax,[rcx]`; `jmp [rax+8]`; `ret`. It is a generic virtual-destructor dispatcher for the old holder pointer. Both A4 Animation and case-117 ThingAnimationTypes parser branches install the new holder and pass the previous pointer to this helper. This confirms replacement semantics and validates capturing only the current holder pointer from the ThingType field.

A second independent check against the committed parser-capture attempt-2 input windows found 20 raw 0x0075 byte-pair hits and 16 structurally bounded candidates. All 16 decode as count 0, trailing U16 4, bool byte 4, repeated twice for Item ThingType IDs 147-154. Since the parser normalizes this bool to 0/1, raw flag 4 is incompatible with the native case-117 payload. These are additional false positives, not valid ThingAnimationTypes records.
