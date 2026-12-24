# Independent ThingType ID field verification from partial object memory

Date: 2026-12-24
Input: workflow #235 artifact `pxg-partial-thingtype-kdat-crosswalk`, file `pxg_thingtype_frame_reference_partial_analysis_20261224/thingtype_object_memory.csv`.

## Result

The captured object-memory records contain the native ThingType ID as a little-endian U32 at object offset `+0x20`.

Independent verification across all 6,911 captured ordinary Item objects:
- Rows checked: 6,911.
- IDs read from `+0x20): 6,911/6,911 match the captured category-vector ThingType ID.
- Unique IDs: 6,911.
- ID range: 100–7,010.
- Coverage: exactly contiguous, no gaps or duplicates.
- Memory size: 200 bytes per captured object; all rows already passed the vector-header consistency checks in the snapshot builder.

This is stronger than the earlier 87-object sample audit for the ID field: it verifies the ID offset across every ordinary Item object in the partial memory snapshot.

## Caution about offset +0x1C

A previous 87-object sample audit found a category-like U32 at `+0x1C` for the sampled ordinary objects. In the larger 6,911-object sample, `+0x1C` is zero for 6,803 objects but nonzero for 108 objects. Many of those four-byte values contain printable ASCII fragments (for example `00 6f 72 79` and `00 74 65 78`), so `+0x1C` must not be treated as an unconditional category field without understanding the object layout/union or inline string storage.

The `+0x20` ID field remains consistent across all 6,911 records. This report does not infer category from `+0x1C`; category continues to come from the authoritative category-vector slot captured by `getThingTypes`.

## Reproduction

After extracting the workflow artifact, read each `object_memory_hex` field as bytes and compare:

```python
thingtype_id = int.from_bytes(memory[0x20:0x24], "little")
assert thingtype_id == int(row["thingtype_id"])
```

The check must be restricted to complete 200-byte object-memory rows. It verifies the ID field for this captured Item range only; it does not establish KDAT-object ownership, cross-category semantics, or a complete ThingType snapshot.
