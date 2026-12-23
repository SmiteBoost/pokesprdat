# Independent validation of the partial Redemption 10.98 SPR

Date: 2026-12-23

## Artifact audited

- GitHub Actions workflow: `Build partial Redemption 10.98 SPR`
- Run: [#4](https://github.com/SmiteBoost/pxgfiles/actions/runs/51348826147)
- Build commit: `004c8204064f1f2d475c09a081fd57243b40188d`
- Artifact: `pxg-redemption-1098-partial-spr`
- Artifact ZIP SHA-256: `64d06dd29b8ad8e7e25b14a8736d55d547ada40b52a52c237e7f05585ffbf8b2`
- SPR file: `redemption_1098_partial/things.spr`
- SPR file SHA-256: `0f529d841f0816acafbb79301359e3a353ed5741d136810b27f8d99fee887c85`
- SPR file size: **135,625,953 bytes**

Run #4 completed successfully through tool compilation, writer self-test, corrected KDAT export, attribute audits, SPR generation and artifact upload. This is a reproducible partial output, not a final client data set.

## Independent checks

The new standalone validator `pxg_validate_redemption_spr_artifact.py` was run against the downloaded artifact, independently of the builder's own checks.

| Check | Result |
|---|---:|
| Signature | `0x57BBD603` |
| U32 sprite count | 68,906 |
| Offset table end | 275,632 |
| Nonzero sprite offsets | 64,013 |
| Blank/zero offsets | 4,893 |
| Valid RLE records | 64,013 |
| Transparent/colored run pairs | 1,377,998 |
| RLE payload bytes | 135,030,256 |
| RGBA bytes represented | 262,197,248 |
| Offsets strictly increasing | Yes |
| Last record ends exactly at EOF | Yes |
| Structural errors | **0** |

For each nonzero offset, the validator checks the 3-byte RGB key boundary, U16 payload length, each little-endian U16 transparent/U16 colored pair, every four-byte RGBA pixel, the exact 1,024-pixel decoded count, contiguous record boundaries and strict offset ordering.

Reproduce locally:

```powershell
py pxg_validate_redemption_spr_artifact.py Saidas/redemption_1098_partial/things.spr --expected-count 68906 --json Saidas/redemption_1098_partial/independent_spr_validation.json
```

The build workflow now compiles this validator and runs it immediately after writing `things.spr`. Its JSON result is uploaded with the artifact.

## Interpretation and limits

This independently establishes that the partial SPR is structurally self-consistent as a legacy 10.98 U32/RGBA RLE file. It does **not** establish that provisional bottom-right parent tiling matches PXG native crop/anchor behavior, that all KIDX interior offsets resolve to correct subimages, or that the output renders correctly in Redemption.

This is not a matching DAT. ThingType client IDs/categories, object-to-ThingType mapping, full frame-group grammar, A/B semantics and PXG animation metadata remain unresolved. Do not treat this audit as evidence that a complete `things.spr` + `things.dat` pair exists.
