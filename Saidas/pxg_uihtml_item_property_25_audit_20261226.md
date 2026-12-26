# UIHtml Item property 0x25 audit (2026-12-26)

## Summary

The PE64 disassembly from workflow run [51870949793](https://github.com/SmiteBoost/pokesprdat/actions/runs/51870949793), artifact `17882603049`, establishes that `0x25` is a key in the Item object's generic property-record collection. It is not itself a KIDX, SPR ordinal, or sprite identifier.

## Record layout and setter

The Item object stores a collection at:
- pointer: Item+`0x50`
- count: byte Item+`0x58`
- record stride: `0x0A` bytes

The setter at RVA `0x339EE0` receives the collection pointer in RCX, property key in DL, and numeric value in XMM2. It searches records by comparing `record+9` with DL. On a match it:
- sets `record+8` to 1,
- writes the 64-bit double from XMM2 to `record+0`,
- releases a previous pointer-like value through its virtual slot 1 when the old state byte was zero and the old pointer was non-null.

When no record matches, it allocates a larger collection, copies existing 10-byte records, writes the new double into the first 8 bytes, sets the state byte at +8, writes the key at +9, and updates the Item collection pointer/count.

The helper at `0x33F060` uses this setter with key `0x25` and converts its integer argument to double. Its EDX=1 branch searches the primary collection for key `0x25`; if not present, it may query the nested object through virtual slots 23/24 and search a secondary 10-byte record collection.

## Property dispatch

After updating the record, `0x33F060` tail-calls `0x33E0E0` with EDX=`0x25`.

The dispatcher at `0x33E0E0` subtracts `0x25` from EDX and uses a relative jump table for keys `0x25..0x53`. The `0x25` case is the first table entry at `0x33E110`. It calls helpers `0x296E90` and `0x276DD0` using the Item object and a referenced shared object. This is consistent with a property-change/registration side effect, but the exact domain meaning of property `0x25` is not identified yet.

The function at `0x33A7B0`, also called by `0x33F060`, subtracts `0x39` and immediately returns unless the key is `0x39` or `0x3A`. Therefore it does not perform a substantive operation for key `0x25`.

## Copy semantics

The function beginning at `0x33DE70` allocates another `0x6A`-byte Item, invokes the Item constructor, copies scalar fields including offsets `+0x1C`, `+0x24`, `+0x28`, and `+0x61`, then deep-copies the 10-byte property records at `+0x50`. It preserves each record's state byte and key byte and retains/releases referenced objects according to the state byte. This independently confirms the collection is a general Item property container, not a flat array of sprite IDs.

## Conclusions and limits

Established:
- `0x25` is a generic Item property key with a double-valued payload in the observed setter path.
- The record key is at byte +9; the payload occupies bytes +0..+7; byte +8 controls value ownership/state.
- Updating this property triggers a dedicated switch-dispatch case.
- The collection is copied as part of Item copy construction.

Not established:
- The user-facing/domain name of property `0x25`.
- Whether the value ultimately influences rendering indirectly.
- Any direct mapping from property `0x25` to KIDX, SPR, or ThingType.
- Any runtime result for KIDX 2 or ThingType 100.

## Next static targets

Trace `0x296E90`, `0x276DD0`, and the Item update/notification helper `0x33D9E0` to identify the side effect of property `0x25`. Do not label the property as a sprite/KIDX field until a caller or consumer proves that relationship.

No production DAT/SPR files were modified.
