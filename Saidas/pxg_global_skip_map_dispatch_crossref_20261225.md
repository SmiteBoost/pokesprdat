# Cross-reference: captured skip-map keys vs. native attribute dispatch (2026-12-25)

## Inputs

- Runtime table: `Saidas/pxg_global_skip_map_entries_20261225.csv` (67 verified entries).
- Native dispatch audit: workflow artifact `17823917707`, file `pxg_native_pe_loader_xrefs_20261223/pxgme/thingtype_u16_dispatch.json` (185 cases; 39 unique handler targets).
- The shared dynamic lookup branch is RVA `0x28EDD0`, with 120 switch cases.

## Exact key comparison

- Captured map entries: **67**.
- Dispatch cases routed to `0x28EDD0`: **120**.
- Captured keys that are also one of those 120 case values: **22** (`98`, `99`, `136`, `137`, `139`, `141`, `142`, `148`, `149`, `150`, `151`, `152`, `153`, `154`, `155`, `157`, `158`, `159`, `160`, `170`, `178`, `180`).
- Dynamic-branch case values absent from this runtime map: **98**.
- Captured map keys that route to other switch handlers: **45** (`0`, `9`, `10`, `22`, `25`, `26`, `29`, `100`, `102`, `104`, `105`, `109`, `115`, `116`, `117`, `121`, `124`, `125`, `128`, `129`, `130`, `131`, `132`, `133`, `135`, `144`, `156`, `161`, `162`, `163`, `164`, `165`, `166`, `167`, `168`, `171`, `172`, `173`, `174`, `176`, `177`, `179`, `181`, `182`, `184`).

## Interpretation guardrail

The key sets do not match one-to-one. This is a real and important observation, not a reason to fabricate entries or assume the 98 missing values are zero. The runtime capture proves exactly 67 entries were loaded into this manager map for this data load. The native switch has 120 case arms sharing the lookup branch, but only 22 of those case values occur in this particular map. The other 45 map keys are handled by other switch destinations.

Possible explanations still to test include version/data-set differences, conditional parser paths, an auxiliary map populated by `loadDatExtra`, or the fact that switch-case IDs and map keys do not have identical semantic domains in every branch. None is selected as fact yet.

## Next investigations

1. Inspect the parser's full control flow from switch dispatch through the `0x28EDD0` lookup and its not-found branch; determine what happens for a dynamic case with no matching map key.
2. Capture and compare the `loadDatExtra` invocation at `0x287754`, including its receiver identity and resulting tree.
3. Confirm that the executable and DAT used for this capture are the exact target build for the reconstruction.
4. Preserve all 67 runtime values as evidence, but do not synthesize the 98 absent keys or mark the 120-case coverage complete.

No DAT/SPR output was changed.


## Follow-up: behavior when a dynamic key is absent

The full parser disassembly in artifact `17823917707` resolves an important part of the mismatch. In the `0x28EDD0` lookup path:

- If the manager tree is empty or the key is not found, control reaches `0x28EE38`. It sets the parser's local attribute-present/dispatch flag and copies the current attribute ID, then continues to the common attribute handler call at `0x28F0C9` (`0xBAE4A0`). It does **not** call the stream-advance helper on this not-found path.
- If a key is found, the parser reads node U16 value at `+0x22`; a normal value invokes `0x46FF70` to advance the fixed byte count, while `0xFFFF` reads a U16 length and advances by that payload length. It then continues to the same common handler.

Therefore an absent map key is not treated as a zero-valued entry and does not immediately error; it bypasses the metadata-driven pre-skip and continues through the common handler. This is consistent with the map being an optional pre-skip metadata table for selected attributes, rather than a requirement to contain every switch case. It does not by itself prove that all 98 absent dynamic cases are safe for every file/version; the common handler's per-attribute behavior and target data build still need validation.


## Final resolution for the captured build

The lookup-miss branch has now been inspected in the full parser body. For this captured build, the 98 absent dynamic case IDs explicitly take the no-match path and perform **zero metadata-driven payload bytes of pre-skip**, then continue to the common attribute handler. Thus the captured build's 120 generic cases are completely classified: 22 use explicit table entries (fixed-byte or U16-length-prefixed), and 98 perform no pre-skip. This is not a guess that missing map values equal numeric zero; it is the observed branch behavior. The detailed 120-case machine-readable crosswalk is `Saidas/pxg_global_skip_map_generic_cases_20261225.csv`, and the complete runtime recovery is documented in `Saidas/pxg_global_skip_map_runtime_recovery_20261225.md`.

The earlier caution above should be read as applying before the lookup-miss disassembly was inspected. These rules remain specific to the captured executable/data build and do not decode the payload semantics or establish Redemption 10.98 conversion.
