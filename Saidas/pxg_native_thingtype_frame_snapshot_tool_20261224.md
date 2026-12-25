# Full ThingType frame-reference snapshot tool (2026-12-24)

## Purpose

The startup parser hook captures only ThingTypes whose parser is called during the capture window. To map every native ThingType vector to KDAT groups, the new live getter snapshot attaches to an already-running PXG process and snapshots the four category vectors after the preview-list getter is triggered.

This is a read-only capture. It does not patch the client or write to its memory.

## One-command run

1. Start PXG and reach the screen where the animation/effect preview lists can be opened.
2. Open PowerShell in the repository root.
3. Run:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_pxg_thingtype_snapshot.ps1
```

The runner attaches to the existing `pxgme.exe` process. After the probe attaches, open or reopen the animation/effect preview list so the native `getThingTypes(category)` getter is called, then leave the preview open through the 20-second resolver observation window after the frame snapshot completes. The first valid getter return snapshots all four category vectors and every unique object pointer in those vectors. The same probe also hooks the native frame consumer and KIDX image resolver, capturing image outputs for keys used by the frame renderer.

The runner refuses to overwrite an existing raw capture or analysis directory. Use `-OutputPath` and `-AnalysisDir` to create a separately named attempt. Defaults:

- Raw capture: `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl`
- Analysis: `Saidas/pxg_thingtype_frame_reference_snapshot_analysis_20261224/`

## Captured native layout

The probe hooks getter RVA `0x285070` and reads the four manager vectors:

| Category | Vector header offset |
|---|---:|
| Item | `0x60` |
| Creature | `0x78` |
| Effect | `0x90` |
| Missile | `0xA8` |

It deduplicates object pointers while retaining every category/ID slot that references each pointer. For each unique object it also captures the first `0xC8` bytes, which include inline fields and the complete vector header. The previous attempt-4 inventory baseline is 89,157 slots, 89,055 unique pointers and 89,054 ordinary ThingTypes (Item 70,401 slots; Creature 11,421; Effect 6,544; Missile 791). These are comparison values, not hard-coded assumptions; the new capture's own four-vector inventory is authoritative. For each unique object it reads:

- raw first `0xC8` bytes of the inline ThingType object
- frame width/height bytes at `+0x4C` and `+0x50`;
- layers at `+0x70`;
- pattern X/Y/Z at `+0x74`, `+0x78`, `+0x7C`;
- animation phase count at `+0x80`;
- MSVC vector header at `+0xB0` (begin/end/capacity);
- 12-byte records `{ KIDX: U32, A: U32, B: U32 }`.

The probe checks begin/end/capacity ordering, 12-byte alignment, readable memory bounds and the native vector-count product. It emits object batches of 128, with a maximum of 4,096 records per object and 2,000,000 records total. Any omitted object, unreadable object-memory range, unreadable vector, truncated record list or pattern-product mismatch causes the strict analyzer to report `INCOMPLETE` rather than silently accepting partial data.

When resolver capture is enabled, it verifies the native frame consumer signature at RVA `0x28DC40` and image resolver signature at RVA `0x29D2F0` before hooking. At resolver entry it captures R8D KIDX and the caller's R14/R15 ThingType/reference-record context. At resolver return it reads the output image pointer, dimensions at image `+0x30/+0x34`, pixel vector at `+0x18`, pixel count, vector validity and first pixel. The `image_resolved` flag is true only when the pixel vector is readable, dimensions are nonzero, pixel count is nonzero and `pixel_count == width * height`. It records one result per unique KIDX, plus a context update if a later call supplies a valid ThingType/reference pair. A summary is emitted after a 20-second observation window following the frame snapshot.

## Generated analysis

`pxg_build_thingtype_frame_reference_candidates.py` joins the snapshot rows to the four-vector ID inventory and writes:

- `getthingtypes_id_inventory.csv`
- `parser_thingtype_candidates.csv` — the schema consumed by `pxg_crosswalk_native_thingtypes_to_kdat_groups.py`
- `thingtype_frame_references.csv` — flattened category/ID/reference/KIDX/A/B rows
- `thingtype_object_memory.csv` — raw `0xC8`-byte inline memory image for each ordinary ThingType slot, with parsed vector-header pointer cross-check fields
- `kidx_image_resolver_results.csv` — runtime resolver results cross-referenced to ThingType pointer/reference index where possible
- `kidx_image_resolver_summary.json` — low/high KIDX resolution totals and resolver call counts
- `getthingtypes_id_inventory_summary.json`
- `frame_snapshot_summary.json`

The strict status requires:
- the snapshot pointer count to equal the ID-inventory unique pointer count;
- all vector slots to be represented;
- no omitted objects, vector read errors or truncated vectors;
- no omitted frame-reference records;
- every ordinary ThingType vector count to match the product of its five pattern fields.

The runner then performs the ordered KIDX/A/B KDAT-group crosswalk and writes its CSV/summary into the analysis directory.

## CI integration

When `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl` is committed, `.github/workflows/pxg-python-syntax.yml` rebuilds the analysis and uploads the raw capture plus analysis even if the snapshot is incomplete. The direct group crosswalk runs only when the summary status is `PASS`. It uploads:
- `pxg-getthingtypes-frame-reference-snapshot`
- `pxg-native-thingtype-kdat-group-crosswalk`

The workflow also compiles the Python tools, runs the candidate-builder self-test, checks the resolver-enabled generated Frida JavaScript syntax with Node and parses the PowerShell runner with PowerShell's language parser. The resolver-enabled pipeline passed in [Actions run 51640377754](https://github.com/SmiteBoost/pokesprdat/actions/runs/51640377754). The base object-memory extension passed Python compilation, generated Frida JavaScript syntax, PowerShell runner syntax and the candidate-builder self-test in [Actions run 51641353274](https://github.com/SmiteBoost/pokesprdat/actions/runs/51641353274). The later raw vector-header consistency check is being validated in [Actions run 51641789029](https://github.com/SmiteBoost/pokesprdat/actions/runs/51641789029).

## Scope and limits

- The `thingtype_object_memory.csv` file is a raw `0xC8`-byte memory dump, not a fully decoded DAT schema. It captures inline object fields but not all pointed-to dynamic structures or Animation/ThingAnimationTypes metadata; the startup parser capture remains the source for those fields.
- It records the native vectors as they exist when the getter is triggered. Reopen the preview list after the probe attaches so the getter runs during capture.
- The snapshot does not recursively expand low KIDX values. It records whether the common native resolver returns a valid decoded image for each low/high KIDX actually used by the frame renderer. See `pxg_native_kidx_common_image_resolver_audit_20261224.md` for the static call path and interpret the runtime CSV alongside it.
- Resolver results are opportunistic: only KIDX values requested while the preview UI renders during capture are observed. If the target low-KIDX values are absent, open the relevant ThingType preview and repeat with a new output path.
- One resolver row is retained per unique KIDX, with the first valid ThingType context; repeated calls are counted in the summary rather than stored as duplicate rows. If an early call returns no valid image but a later call resolves successfully, the stored row is upgraded to the successful image result.
- A complete pointer/frame snapshot does not itself prove a KDAT group match. The ordered KIDX/A/B crosswalk must produce exact matches.
- This is a data-capture and mapping step, not a final `things.spr`/`things.dat` generator.


## Targeted scan for the 45 offset-4 KIDX keys (2026-12-25)

The standard full snapshot emits every object and up to 2,000,000 frame records. For the offset-4 investigation, `pxg_capture_thingtypes_getter.py` now supports `--frame-reference-kidx-filter`. It still enumerates the four native category vectors and scans each selected object's complete frame-reference vector, but emits only objects containing one of the 45 audited KIDX keys. The filter is explicit and includes KIDX 2 plus the 44 high-KIDX shard-first-record keys.

The capture completion event adds:
- `kidx_filter_enabled`;
- `matched_object_count`;
- `filtered_object_count`.

Each emitted batch includes `scanned_object_count` and `matched_object_count`. Batch indices retain their original scan positions; empty batches are intentionally not emitted. The final completion event is authoritative for whether all selected objects were scanned. If no completion event exists, treat the capture as incomplete, regardless of how many matches were already emitted.

### One-command run

Run from the repository root with PXG open. The normal preview-list getter must be triggered after attachment; no separate ThingType viewer is required.

```powershell
powershell -ExecutionPolicy Bypass -File .\\run_pxg_thingtype_snapshot.ps1 -KidxFilterOnly -DurationSeconds 600 -OutputPath "Saidas\\pxg_offset4_kidx_filtered_scan_20261225.jsonl"
```

This mode:
- reads up to 100,000 unique ThingType objects;
- scans up to 4,096 references per object and a total budget of 5,000,000 records;
- preserves each matched object's category/ThingType ID, object memory, full captured frame-reference vector, dimensions and pattern metadata;
- keeps the native resolver hook enabled for the 20-second observation window;
- does not run the strict full-snapshot candidate/crosswalk builder, because filtered output is intentionally incomplete by design.

### Interpretation

The primary target is KIDX 2. A hit must be checked for category, ThingType ID, reference index, A/B values, and complete vector metadata. High-KIDX hits must be cross-referenced against the SPR shard map; they are not missing KDAT objects. If the completion event reports nonzero omitted objects, vector errors or truncated records, investigate those limits before treating the scan as exhaustive.

The scan is read-only. It does not patch client memory, alter KIDX entries, or modify production SPR/DAT files.


### Analise automatica da captura filtrada

O runner executa `pxg_analyze_kidx_filtered_thingtype_scan.py` apos a coleta e grava uma pasta ao lado do JSONL, com sufixo `_analysis`:
- `kidx_matches.csv`: uma linha por referencia encontrada, preservando categoria, ThingType ID, indice da referencia, A/B, dimensoes, patterns e ponteiro nativo;
- `kidx_resolver_events.json`: eventos do resolver para as chaves-alvo;
- `kidx_filtered_scan_summary.json`: completude, chaves observadas/ausentes, contagens e indices dos lotes emitidos.

O analisador retorna `PASS` somente se existir evento final e todos os objetos selecionados tiverem sido examinados sem objetos omitidos, erros de vetor, truncamento ou referencias omitidas, com o filtro explicitamente habilitado. Se a captura for parcial, ainda exporta os hits encontrados, mas marca `INCOMPLETE` e retorna codigo 3; chaves ausentes nesse caso nao significam que nao existam em outros ThingTypes.

Self-test disponivel: `py pxg_analyze_kidx_filtered_thingtype_scan.py --self-test`.
