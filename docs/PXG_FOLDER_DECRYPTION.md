# PXG folder decryption

## What this stage supports

`pxg_decrypt_client_folder.py` applies the repository's verified generic Salsa20/8 transform to:
- `things.kdat`
- `things.kidx`
- `.klua`, `.klua32` and `.klmod` resources when `--include-modules` is enabled.

Each output is accepted only when its 8-byte size/Adler-32 envelope validates. The original source folder is never modified. A JSON report records input/output hashes and validation.

## Run on Windows

Double-click `DECRYPTAR_CLIENTE_PXG.bat`, then paste or drag the client folder into the prompt. Or run:

```powershell
py -3 pxg_decrypt_client_folder.py "C:\caminho\do\cliente" --include-modules -o "C:\PXG_decrypted"
```

Run the implementation self-test:

```powershell
py -3 pxg_decrypt_client_folder.py . --self-test
```

## Important SPR limitation

Do not apply `transform_sprite()` to an entire `thingsN.spr` shard. The verified sprite transform operates on each compressed sprite payload after the native parser has identified its record and compressed length. The shard-level record table and KIDX-to-payload extraction must be applied first. This batch command therefore leaves `thingsN.spr` untouched and says so in `decrypt_report.json`; it does not label the client fully decrypted.

The next implementation step is a record-aware SPR shard reader that reuses the already verified Salsa20/8 sprite transform, validates each ZLIB stream and its `width * height * 4` output, then writes a documented decoded payload corpus without pretending it is a final Redemption SPR.
