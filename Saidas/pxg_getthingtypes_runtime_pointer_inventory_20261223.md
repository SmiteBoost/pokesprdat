# Runtime getThingTypes vector header capture

Date: 2026-12-23  
Repository: SmiteBoost/pokesprdat  
Evidence source: user-provided Frida runtime output from the PXG process

## Result

The native getter was reached inside the user's running PXG process. The code signature matched the pinned getter at RVA 0x285070. The Creature call returned the exact address predicted by the previously recovered formula.

The first runtime snapshot also exposed the three pointer fields of all four category vectors. The 96-byte block was decoded as four 24-byte vector headers.

## Runtime call evidence

- Module: pxgme.exe
- Module base: 0x7FF76AA20000
- Mapped module size reported by Frida: 21,606,400 bytes
- Getter RVA: 0x285070
- Getter address: 0x7FF76ACA5070
- Validated instruction signature: 0fb6fa80fa03771e0fb6d2488d0452488d44c160
- Captured category: Creature (enum 1)
- Manager pointer (RCX): 0x7FF76BDD6C40
- Returned vector-reference address (RAX): 0x7FF76BDD6CB8
- Formula address: manager + 0x60 + 1*0x18 = 0x7FF76BDD6CB8
- Formula comparison: PASS

This independently confirms the runtime manager address, category argument and getter return calculation.

## Interpreting the four vector headers

The 96 raw bytes contain four consecutive 24-byte records. Each record decodes as three little-endian 64-bit pointers:

1. begin — first element address
2. end — one past the last live element
3. capacity_end — one past allocated storage

This matches the Microsoft STL vector representation (_Myfirst, _Mylast, _Myend) and is consistent with the native function type std::vector<stdext::shared_object_ptr<ThingType>>&.

Microsoft STL reference: https://github.com/microsoft/STL/blob/main/stl/inc/vector  
Microsoft implementation explanation: https://devblogs.microsoft.com/oldnewthing/20230802-00/?p=108524

The native type is stdext::shared_object_ptr<ThingType>. In the OTClient reference implementation, shared_object_ptr<T> has a single data member, T* px, so it is one pointer wide on x64. This supports an 8-byte vector element stride. This source is a reference implementation; the next full pointer-array capture will independently validate the expected stride in the PXG process.

Reference: https://github.com/edubart/otclient/blob/master/src/framework/stdext/shared_object.h

## Decoded snapshot

| Category | begin | end | capacity_end | Data bytes | Count at 8 bytes |
|---|---|---|---|---:|---:|
| Item (0) | 0x000001F1B0771FF0 | 0x000001F1B07FB7F8 | 0x000001F1B07FB7F8 | 563,208 | 70,401 |
| Creature (1) | 0x000001F126350080 | 0x000001F126366568 | 0x000001F126366568 | 91,368 | 11,421 |
| Effect (2) | 0x000001F125B7C330 | 0x000001F125B88FB0 | 0x000001F125B88FB0 | 52,352 | 6,544 |
| Missile (3) | 0x000001F126B9A050 | 0x000001F126B9B908 | 0x000001F126B9B908 | 6,328 | 791 |
| **Total** | | | | **713,256** | **89,157** |

For all four categories, end equals capacity_end. The captured vectors therefore had no unused capacity in this snapshot.

The raw 96-byte block SHA-256 is:

93673fefeca0edb99fdd7141a29bffb774e34590d158a13d250bf35b293523f4

## What this proves and what remains open

Proven by this capture:

- The hook runs against the expected native getter.
- Category 1 (Creature) returned manager + 0x78 exactly.
- All four category vector headers are readable from the same ThingTypeManager instance.
- Each observed vector spans a byte count divisible by 8.
- The 24-byte / three-pointer header interpretation fits the captured addresses.
- The expected 8-byte element stride is supported by the native element type and reference implementation.

Not yet proven:

- The captured element values have not yet been exported in this first user log.
- The elements are object pointers, not numeric ThingType IDs.
- The numeric ID field offset inside each ThingType object remains unknown.
- Vector order must not be assumed to equal final Redemption DAT IDs.
- This does not yet map KDAT objects/groups to ThingType IDs.
- This is not a complete ThingType manifest or final SPR/DAT pair.

## Next capture

The probe pxg_capture_thingtypes_getter.py has been extended to read the bytes between each vector's begin and end pointers. It validates pointer order, pointer-size alignment, conservative size limits, and readable memory-range bounds before reading. It will emit one getthingtypes_inventory event containing the four raw pointer arrays.

Then run:

~~~powershell
py pxg_capture_thingtypes_getter.py --process pxgme.exe --duration 300 --output Saidas/pxg_getthingtypes_runtime_capture_attempt3.jsonl
~~~

While attached, open the PXG interface that initializes the animation/effect/missile preview lists. Analyze the resulting file with:

~~~powershell
py pxg_analyze_getthingtypes_runtime_capture.py --input Saidas/pxg_getthingtypes_runtime_capture_attempt3.jsonl
~~~

The analyzer exports the raw object addresses to CSV and reports per-category counts, duplicate addresses and cross-category overlaps. It intentionally does not invent numeric IDs. The next reverse-engineering pass must establish the ThingType ID field from the actual class layout or native code.
