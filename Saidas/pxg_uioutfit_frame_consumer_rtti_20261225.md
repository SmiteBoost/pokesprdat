# UIOutfit: RTTI identification of the native frame consumer class

Date: 2026-12-25

## Result

**PASS — native RTTI identifies the class whose vtable slot +0x20 points to frame consumer method 0x25FD80 as UIOutfit.**

Source: native PE workflow run 51742372830, artifact 17831288955, PE64 report.

## RTTI and vtable evidence

- Vtable start: RVA 0x1219A20.
- Itanium type_info: RVA 0x117C9F0.
- type_info vtable: RVA 0x121A7D0.
- RTTI name string: 8UIOutfit at RVA 0x118F310.
- Demangled class name: UIOutfit.
- Enumerated vtable entries: 57.
- Entries resolving to executable code: 57/57.
- Slot index 4 (byte offset +0x20) points to function 0x25FD80.

The constructor function starts at RVA 0x261070. At RVA 0x261080 it computes vtable address 0x1219A20 and writes it to [this], establishing the vptr for this object. The previous scan mistakenly searched direct callers of 0x261080, which is inside the constructor rather than its entry. The corrected target is 0x261070.

## Frame consumer path

The statically recovered path remains:

    UIOutfit slot +0x20 -> 0x25FD80
    0x25FD80 -> 0x25FB50 / 0x25E900
    0x25E900 -> 0x25C9A0
    0x25C9A0 -> 0x28DC40
    0x28DC40 -> 0x29D2F0

Function 0x25FD80 preserves its this pointer in RBX. At callsite 0x2601CE it passes RDX=RBX to 0x25FB50. That helper uses RDX to read members at +0xA58, +0x870/+0x878, +0x858 and +0x888/+0x890. The UIOutfit constructor initializes the same object fields. This ties the frame consumer and helper to the UIOutfit object layout.

## Constructor and subobject initialization

Constructor 0x261070 calls 0x127E00 before installing its own vtable. Helper 0x127E00 also installs a vptr at [this] and has 15 direct callers across the executable, including the UIOutfit constructor. This is consistent with a shared base-class constructor, although its RTTI/type name has not yet been recovered.

Constructor 0x261070 also calls 0x2D22D0 to initialize a container-like region and 0x450EE0 to allocate/store a 0x30-byte member object. Those helpers have multiple callsites in other functions; their exact member types remain unlabelled.

The scanner found zero code references to constructor entry 0x261070 outside the constructor's own body. This does not prove the class is never constructed: allocation/constructor invocation may be indirect, or the factory path may use an untracked dispatch mechanism.

## Important scope limitation

The broader scanner counted 300 syntactic call instructions of the form call [register+0x20], with 174 flagged by a heuristic that looks for a vptr load and RCX setup. Those counts are not a census of UIOutfit calls: the same offset is used by many unrelated classes and interfaces. A candidate must be tied to the UIOutfit vtable or a proven UIOutfit object before attribution.

The chain above is therefore identified as UIOutfit rendering/composition, not as a generic item renderer. It is consistent with the observed Creature-category resolver contexts from prior captures. It does not yet prove that it can or cannot request Item ThingType 383, but it is no longer a good assumption that this is the natural Item 383 path.

## Revised next investigation

1. Find the UIOutfit factory/creation path and the indirect caller of constructor 0x261070.
2. Keep UIOutfit rendering as a separate Creature/outfit path unless Item-category ThingTypes are observed there.
3. Locate a distinct consumer path for Item-category ThingTypes and route it to 0x28DC40/0x29D2F0 with category 0 / ThingType 383 context.
4. Do not infer UI class names or item-render behavior from the 300 generic slot+0x20 calls.

No production DAT/SPR or crosswalk was modified.
