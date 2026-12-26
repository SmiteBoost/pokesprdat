# UIHtml nested object: RTTI Item and helper field audit (2026-12-26)

## Result

The latest PE64 artifact from workflow run [51867433541](https://github.com/SmiteBoost/pokesprdat/actions/runs/51867433541), artifact `17881255708`, resolves the nested object created by the UIHtml path to RTTI class **Item**.

The automated dual-slot match is:

- vtable address point RVA: `0x1217520`
- typeinfo RVA: `0x117C4F0`
- mangled / demangled RTTI name: `4Item` / `Item`
- slot 6 target: `0xB57790`
- slot 23 target: `0xB576C0`

This is a stronger result than the earlier pointer-run correlation: both independently checked virtual targets match the same RTTI-resolved Item vtable. The two slot checks are also present in the relevant helper code: `0x33A270` checks slot 6, while the UIHtml path and `0x33F060` check slot 23.

## Allocation and constructor

UIHtml method `0x0CBCE0` calls `0x33A270` with the address of its local output slot and EDX=0. The helper:

1. Requests `0x6A` bytes from allocator wrapper `0xEEF700`.
2. Calls `0x33A110` with the allocated pointer.
3. Stores the pointer in the caller's local slot.
4. Calls virtual slot 5 (vtable offset `+0x28`) with the original EDX.
5. Verifies that vtable slot 6 points to `0xB57790`.

The constructor `0x33A110` writes the Item vtable pointer at object offset `+0x00`, clears pointer-sized fields at `+0x50`, `+0x58`, and `+0x60`, and initializes the word at `+0x68` to `0x00FF`. It also computes two integer values at `+0x59` and `+0x5D` from a global range/array calculation. Their semantic names are not established.

## Property helper behavior

The thunk `0x33F150` jumps to `0x33F060`. In the UIHtml path it is called with EDX=1.

For EDX=1, `0x33F060`:
- Reads a count byte from Item+`0x58`.
- Reads the data pointer from Item+`0x50`.
- Walks fixed-size 10-byte records, checking byte `record+9` against `0x25`.
- If no matching record is found, checks Item+`0x69`.
- If that byte is nonzero, it verifies the nested object's vtable slot 23 against `0xB576C0`, calls slot 24, and scans another 10-byte record array returned by that virtual method.

For EDX other than 1, the same helper calls routines with constant `0x25`, then tail-calls `0x33E0E0`. This indicates a property/attribute-oriented operation, but the exact meaning of code `0x25` and the record layout is not yet proven.

## What this establishes, and what it does not

Established statically:
- The nested object constructed by this UIHtml path has RTTI class Item.
- The helper's Item property storage uses a pointer at `+0x50`, a count byte at `+0x58`, and 10-byte records whose byte at `+9` is compared with `0x25`.
- Item field `+0x69` gates a secondary virtual lookup through slot 23/24.

Not established:
- Whether this UIHtml Item instance corresponds to a native DAT ThingType, a game inventory Item, or a temporary UI representation.
- Whether property code `0x25` is a sprite/frame/KIDX reference or an unrelated attribute.
- The meanings of Item fields `+0x2C`, `+0x65`, `+0x66`, and `+0x67` passed by the UIHtml caller to the frame consumer.
- Any runtime result for KIDX 2 or ThingType 100.
- Any new ThingType-to-SPR association.

## Next static targets

1. Inspect the Item virtual methods at `0xB57790` (slot 6), `0xB576C0` (slot 23), and the slot-24 target `0x33E0D0` to recover the secondary lookup contract.
2. Trace writes to Item offsets `+0x2C`, `+0x65`, `+0x66`, and `+0x67` from the UIHtml local-object construction/population path.
3. Decode the 10-byte record producer and the helper `0x33E0E0` before assigning semantics to property code `0x25`.
4. Keep KIDX 2 unresolved until a concrete cache entry or runtime resolver result is observed.

No production DAT/SPR files were modified. No KIDX 2 runtime observation is claimed.
