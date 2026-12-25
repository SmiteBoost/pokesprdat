# Repository structure and organization policy

Date: 2026-12-23

## Why the repository needs organization

The current default branch has roughly 25,000 tracked tree entries and several gigabytes of tracked content. The root contains many standalone Python analysis scripts, while `Saidas/` contains large generated datasets and reports. This is workable for ongoing discovery but makes it difficult to find the current source of truth and safe reproduction path.

The current root-level inventory includes:
- 74 files and 9 directories at the root.
- 15,450 files under `Saidas/` (large evidence, reports, generated indexes and intermediate outputs).
- 8,926 files under `assets/` (client assets/modules).
- 151 files under `mydata/`.
- Windows/Linux client binaries and DLLs at the root and under `win32/`.
- Three active GitHub Actions workflows: partial SPR build, native PE xrefs, and Python syntax checks.

These are repository-tree counts at the time of this audit, not a claim that every item is source code or safe to relocate.

## Important constraint: no bulk moves yet

Do not bulk-move the current root scripts or rename `Saidas/` in this first organization pass. Existing scripts frequently resolve inputs and outputs relative to their own `__file__`; workflows and prior user commands also refer to root paths. Moving them without a dependency migration could silently break reproducibility.

This first pass is intentionally additive: root README, project index, and this map. A later migration should move one coherent group at a time, update every path/import/workflow, run the full relevant tests, and only then remove the old path.

## Current layout

| Path | Role | Policy |
|---|---|---|
| `README.md` | Repository entry point | Keep concise; link to live status and indexes |
| `ABRIR_PROJETO.bat` | Windows launcher menu | Double-click to open the dashboard, repository/output folders or current status |
| `docs/PAINEL_DO_PROJETO.html` | Browser-based project dashboard | Navigation to current status, ThingType capture tools, SPR/DAT builders and evidence |
| `docs/` | Stable documentation and navigation | Add architecture, workflow and evidence indexes |
| `Saidas/REVERSE_ENGINEERING_STATUS.md` | Rolling factual status | Authoritative current state; update with each meaningful discovery |
| `Saidas/CONTINUATION_HANDOFF_20261223.md` | Parallel-session handoff | Coordination notes; append dated checkpoints |
| `Saidas/` | Reports, captures, CSV/JSON manifests and generated outputs | Preserve existing paths; label generated vs source evidence |
| `assets/` | Extracted client assets and modules | Do not mix with analysis scripts |
| `mydata/` | Client/runtime data | Preserve original layout and bytes |
| root `pxg_*.py` | Current analysis/build/validation scripts | Keep paths stable until staged migration |
| root and `win32/` binaries | PE inputs and client components | Treat as source evidence; do not replace casually |
| `.github/workflows/` | CI automation | Every path change must be reflected and tested |

## Target organization (staged, not yet applied)

Once path dependencies have been audited, the intended logical structure is:

```text
.
├── README.md
├── docs/
│   ├── REPOSITORY_STRUCTURE.md
│   ├── PROJECT_INDEX.md
│   ├── formats/
│   └── findings/
├── tools/
│   ├── kdat/
│   ├── kidx/
│   ├── spr/
│   ├── native/
│   ├── luajit/
│   ├── crosswalk/
│   └── dat_writer/
├── captures/
│   ├── runtime/
│   └── native/
├── Saidas/
│   ├── reports/
│   ├── manifests/
│   ├── indexes/
│   └── artifacts/
├── assets/
├── mydata/
├── win32/
└── .github/workflows/
```

This is a logical target. Do not create empty directories just for appearance, and do not relocate the large existing `Saidas/` tree until the compatibility plan is complete.

## Naming and evidence conventions

- Keep executable scripts named by action and subject, e.g. `pxg_audit_kdat_...`, `pxg_build_...`, `pxg_validate_...`.
- Reports use descriptive subject names and a date suffix: `pxg_<subject>_YYYYMMDD.md`.
- Keep raw captures immutable. Derived/normalized data must be a separate file and identify its source capture and script version.
- For each discovery, document: claim, evidence, confidence, unresolved alternatives, reproduction command, input hashes and output paths.
- Distinguish `verified`, `strong candidate`, `hypothesis` and `unknown`. Numeric coincidence is not proof.
- Preserve unknown KDAT bytes, including wrapper prefixes and A/B fields, in all intermediate manifests.

## Migration checklist

Before moving a script:
1. Search all Python imports and `Path(__file__)` / current-working-directory assumptions.
2. Search workflows, shell commands, documentation and other scripts for the old path.
3. Decide whether output paths should remain in `Saidas/` or move to a stable output subfolder.
4. Add compatibility wrappers only if they are needed for existing user commands.
5. Update the workflow and run syntax checks plus that tool's self-test / data audit.
6. Commit the move and all reference changes together.
7. Verify the new paths from a clean checkout.

Before deleting any generated file:
1. Confirm it is reproducible from tracked inputs.
2. Confirm no report, workflow, other session or user process consumes it.
3. Keep an archive or manifest if it contains unique evidence.
4. Obtain explicit project-owner approval for irreversible deletion.

## Current unresolved project blockers

1. Prove final ThingType identity and category for every KDAT object/group.
2. Decode object/group wrapper metadata and preserve unknown extension bytes.
3. Resolve A/B placement fields and animation payload semantics.
4. Build the complete contiguous Redemption DAT manifest and output SPR sprite-ID mapping.
5. Validate representative and edge-case Things in Redemption 10.98 with the matching SPR/DAT pair.
