# PXG LuaJIT module literal-string index

Date: 2026-12-23

## First complete scan

GitHub Actions run #63 performed the first complete scan of the encrypted LuaJIT resources after the transform and parser were validated against the critical fixtures.

- Resources found: **730**
- Successfully indexed: **726**
- Parse/decrypt exceptions: **4**
- LuaJIT prototypes: **19,700**
- Literal string constants: **286,090**
- Distinct string values: **39,795**
- Keyword-hit rows: **826**
- Paired 32/64-bit module stems: **363**
- Paired modules with identical literal-string sets: **363/363**
- Paired modules with different literal-string sets: **0**

The full index wrote its CSV/JSON/Markdown output, but the first CI attempt stopped before artifact upload because the workflow called the indexer with `--strict`. The eight critical self-test fixtures all passed. The workflow now publishes a PARTIAL index with the noncritical parser/decryption exceptions visible in both the JSON summary and the job log; failures in critical fixtures remain fatal.

The next CI run publishes the full `pxg-luajit-string-index` artifact, including the exact paths and reasons for the four exceptions.

## Interpretation

All **363/363** paired 32/64-bit modules have identical literal-string sets. This is a strong consistency check between the two builds, but it does not establish instruction/data-flow equivalence.

Keyword matches include `g_things`, `ThingCategory`, `ThingType`, `getThingType`, `itemId`, `creatureId` and `effectId`. The CSV preserves module, prototype and KGC constant provenance so these strings can be examined in context.

This remains a literal-constant index, not a LuaJIT source decompiler. String presence does not prove execution or numeric argument semantics. It does not yet map KDAT physical groups to ThingType IDs/categories and does not generate a matching DAT.

## Follow-up: valid debug-stripped login modules

The initial full scan listed `assets/modules/menu_login/protocollogin.klua` and its `.klua32` variant as failures because both parsed with an empty chunk name. Inspection of the shared LuaJIT parser shows that header flag `0x02` explicitly suppresses the chunk-name field. These two resources are valid LuaJIT v2 chunks; an empty name is expected when that flag is set.

The indexer now accepts an empty chunk name only when flag `0x02` is present, still enforcing the path suffix whenever a name is present. Both protocol-login variants were added to the self-test and must contain at least one parsed prototype. The next CI run will verify that they move from the error list into the indexed module set. The two `assets/init-repair.klua` variants remain unrecognized by the LuaJIT v2 parser and are not force-decoded.
