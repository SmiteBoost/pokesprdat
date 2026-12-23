# Native implementation of g_things:getThingTypes

Date: 2026-12-23  
Repository: SmiteBoost/pokesprdat

## Result

The address previously called the getThingTypes bound-method object is executable code. RVA 0x285070 is the beginning of the native implementation of ThingTypeManager::getThingTypes(ThingCategory), not a static data object.

The implementation returns a reference to one of four category vectors. The vector-object address is calculated directly from the ThingTypeManager this pointer and the category enum:

~~~text
return address = this + 0x60 + category * 0x18
~~~

| ThingCategory | Enum value | Member offset |
|---|---:|---:|
| Item | 0 | 0x60 |
| Creature | 1 | 0x78 |
| Effect | 2 | 0x90 |
| Missile | 3 | 0xA8 |

The getter rejects categories greater than 3. These offsets identify the four vector members; they do not reveal their elements, runtime ThingType IDs, or the internal begin/end/capacity representation.

## Evidence and provenance

The result was recovered from the successful native PE workflow in this repository:

- Workflow run: https://github.com/SmiteBoost/pokesprdat/actions/runs/51419490163
- Artifact ID: 17700351800
- Artifact name: pxg-native-pe-loader-xrefs
- Downloaded artifact ZIP SHA-256: 977b67e3283849e59bf6d81ca9d73f91324d39f3cae148b9a3f4d49e96ce6ff5
- Artifact binary: pxgme.exe, 20,762,624 bytes
- Artifact-reported raw binary SHA-1: 6e7bad969fdd98af9fc0a30ed44033da4d4714d2
- Image base: 0x140000000

The artifact also reports 45,151 runtime functions and a ThingType parser switch with 185 cases. The getter finding is independent of those switch-case semantics.

A previous registration note cited e4f24c36873c00908e7f85207dee8195cf6f1878 as a binary hash. The fresh artifact reports a different raw-file SHA-1. Do not claim the two executable inputs are byte-identical until their raw bytes are compared. A Git blob object ID is not interchangeable with a SHA-1 computed over the raw file.

## Registration path

The g_things registration function is at RVA 0x285FD0..0x286992.

- Getter name construction: RVAs 0x28658D and 0x2865A4.
- Owner g_things: RVA 0x2865B3.
- RIP-relative LEA that resolves to the getter implementation: RVA 0x2865C2.
- Generic binding wrapper call: RVA 0x2865F8, target RVA 0xBED310.
- Resolved getter target: RVA 0x285070.

The existing native type/binder evidence identifies the callable signature as:

~~~cpp
const std::vector<std::shared_ptr<ThingType>>&
ThingTypeManager::getThingTypes(ThingCategory category);
~~~

## Getter instructions

| RVA | Instruction | Meaning |
|---:|---|---|
| 0x28507A | movzx edi, dl | Preserve the category argument |
| 0x28507D | cmp dl, 3 | Highest valid enum is 3 |
| 0x285080 | ja 0x1402850a0 | Reject invalid category |
| 0x285082 | movzx edx, dl | Zero-extend category |
| 0x285085 | lea rax, [rdx + rdx*2] | Compute category × 3 |
| 0x285089 | lea rax, [rcx + rax*8 + 0x60] | Compute this + 0x60 + category × 0x18 |
| 0x285098 | ret | Return vector reference address in RAX |

Under the Windows x64 member-function ABI, RCX is the this pointer and DL contains the low byte of the category argument. The return value in RAX is the address of the vector object because the function returns a reference.

For invalid categories, the branch beginning at RVA 0x2850A0 constructs the error text: invalid thing type category %d.

## Correction to the previous audit

The earlier getthingtypes_bound_object interpretation was wrong. It treated the first 64 bytes at RVA 0x285070 as a possible static bound-method data structure and classified QWORDs. That address is inside the executable .text section and is the getter's machine code. Those QWORD classifications must not be used as evidence of a member-function pointer or a bound-object layout.

The historical script filename pxg_audit_getthingtypes_binding_target.py is retained so existing workflow references remain valid. Its behavior is corrected: it now disassembles and validates the getter implementation, calculates category offsets, and emits getthingtypes_getter.json / getthingtypes_getter.md. The old artifact file names may remain in previously completed CI artifacts only.

## What this establishes — and what it does not

Established:

1. Exact registration of g_things:getThingTypes.
2. Exact native getter implementation at RVA 0x285070.
3. Four valid enum values and vector member offsets 0x60, 0x78, 0x90 and 0xA8.
4. The return value is a reference to the selected vector.

Not established:

1. Any runtime ThingType ID or the elements of any category vector.
2. The vector begin/end/capacity fields or a safe raw-memory decoding method.
3. A KDAT object/group → ThingType ID crosswalk.
4. A complete category assignment manifest.
5. A finished compatible things.spr + things.dat pair.

## Next experiment

Use the verified function as a runtime capture point, or call the Lua-bound getter after the manager has loaded:

- Hook RVA 0x285070 and capture RCX (this), DL (category), and RAX (returned vector-reference address).
- Exercise only valid category values 0–3.
- Prefer a Lua-side enumeration through g_things:getThingTypes(category) and preserve every returned key/value if the client exposes the table safely.
- Determine the concrete vector implementation/layout from runtime type/debug information or observed memory before reading container fields. Do not assume an STL ABI from the 24-byte member stride alone.
- Join captured ThingType IDs to KDAT/KIDX and sprite references only after the capture has been validated.

The existing partial SPR remains partial; this getter result does not turn it into a complete SPR or supply a matching DAT.
