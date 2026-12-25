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

## SPR shard decryption

`pxg_decrypt_sprite_shards.py` reads each `thingsN.spr` sequentially from byte offset 4. Each record has an 8-byte header: U16 width XOR `0xFACE`, U16 height XOR `0xFACE`, and U32 compressed length XOR `0xBABACA11`. It preserves the 4-byte shard prefix and record headers, applies the verified sprite Salsa20/8 transform only to the compressed payload, and requires a complete ZLIB stream yielding exactly `width * height * 4` bytes. The resulting files are decrypted PXG shard files, not final Redemption SPR files.

The combined Windows launcher runs both generic-resource and sprite-shard stages into a sibling folder named `<client>_decrypted`. Each stage writes a JSON report. A failed record prevents that shard from being marked valid.

The record layout is corroborated by the committed per-shard reports in `Saidas/pxg_sprite_decrypted/`; for example, the first record begins at offset 4 and the next header offset equals `4 + 8 + compressed_size`. The implementation also has a synthetic self-test for the sprite transform and ZLIB size validation.
