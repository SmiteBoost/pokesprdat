# Runtime ThingType vector insertion capture

Date: 2026-12-23
Repository: `SmiteBoost/pokesprdat`
Probe: `pxg_capture_thingtype_runtime.py`
Static basis: `Saidas/pxg_native_pxgme_updated_binary_revalidation_20261223.md`

## Purpose

The native PE disassembly shows that the four-category loader calls parser RVA `0x28ECD0` at `0x28ACDC`, returns at `0x28ACE1`, calculates the vector slot, and stores the parsed shared-object pointer at `0x28ACF5`.

The runtime probe now has an optional hook at `0x28ACF9`, immediately after that pointer store. This allows one event to compare:
- category and ThingType ID preserved in R14D / EDI;
- parsed object pointer in RSI;
- current category vector header in RBP;
- actual destination slot in R12;
- pointer actually stored at that slot;
- parser event sequence and return address.

The additional hook is opt-in to avoid increasing overhead in ordinary parser captures. It is bounded by `--max-vector-events`.

## New command

Run from the repository root with PXG closed:

```powershell
py pxg_capture_thingtype_runtime.py --spawn --duration 450 --max-events 10000 --dump-bytes 0x100 --capture-vector-insertions --max-vector-events 10000 --output Saidas/pxg_thingtype_vector_insert_capture_20261223.jsonl
```

This records the existing parser enter/leave events plus `thingtype_vector_insert` events. It does not patch process memory or modify game files.

## Expected validation

For each vector-insertion event:
- `parser_return_address` should be the module base plus RVA `0x28ACE1`.
- `slot_matches_category_id` should be true when `slot_pointer == vector_begin + thingtype_id * 8`.
- `stored_pointer_matches_parser_object` should be true when the value at the destination slot equals RSI / the parsed ThingType pointer.
- `parser_sequence` should link to the preceding parser leave event on the same thread.
- `category_enum` should be 0..3. Item IDs should begin at 100; Creature, Effect and Missile should begin at 1.

The probe records `vector_end` and `vector_capacity_end` so the destination can also be checked against the live vector bounds. A missing parser correlation, failed memory read, unexpected return address, or false slot/pointer check must remain visible as a failed/unresolved row; do not silently discard it.

## Limits

The hook targets the statically identified four-category insertion path only. It does not capture the other dynamic parser caller at `0x288239`. It also does not identify which KDAT physical object owns every ThingType, nor decode low/high KIDX resolution. The user's bounded validation capture is now committed at `Saidas/pxg_thingtype_vector_insert_validation.jsonl`: 1,000 Items (IDs 100–1099), with 1,000 parser-enter/leave pairs and 1,000 insertions. All 1,000 insertions pass parser correlation, category/ID, vector layout, slot formula, live bounds and pointer identity; zero read errors. This validates the Item insertion path only, not the complete four-category load. The analyzer's ASLR return-address check was fixed in commit `158fb87e17d8703d3e27c3e4778243331a43ad14` to compare the absolute address against `ready.base + 0x28ACE1`. Next: capture the full loader with higher limits and verify categories 0–3, then correlate cursor windows to decrypted KDAT segments.
