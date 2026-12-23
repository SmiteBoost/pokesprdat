# PXG client ID crosswalk extracted from clientid.klua

Date: 2026-12-23

## Decryption and bytecode validation

Both versioned modules were decrypted with the verified generic K-resource transform in `pxg_salsa20_8.py`. The first 8 output bytes validate as payload length plus Adler-32 over the remainder, and the body parses as LuaJIT bytecode v2.1.

| Module | Encrypted bytes | Chunk flags | Adler-32 | Parsed mapping |
|---|---:|---:|---|---:|
| `clientid.klua` | 192,670 | 8 (FR2) | `ce66689f` | 51,242 pairs |
| `clientid.klua32` | 192,672 | 0 | `537d68fc` | 51,242 pairs |

The 32-bit and 64-bit variants produce byte-identical old/new ID arrays.

## Bytecode semantics

The module has one LuaJIT prototype containing a 52,794-entry KGC array table and a 13-instruction initializer. The string constants include:

- `OldClientIdToServerId`
- `NewClientIdToOldClientId`
- `pairs`

The initializer first assigns the constant array to `OldClientIdToServerId`, creates an empty `NewClientIdToOldClientId` table, and iterates the first table with `pairs`. The final `TSETV` uses A=3, B=5, C=4: the value in register 3 is written into table register 5 under key register 4.

This follows the LuaJIT interpreter contract in upstream `src/vm_x64.dasc`:
- `ITERN` writes the iteration key and value to adjacent registers (lines 4314-4362).
- `TSETV` defines RA as source, RB as table and RC as key (lines 3998-4002).

Consequently the module's two maps are:

- `OldClientIdToServerId[old_client_id] = new_client_id`
- `NewClientIdToOldClientId[new_client_id] = old_client_id`

In this data, the table value is the identifier used as the reverse map's key. The client module names it `ServerId`; the reverse map calls the same value `NewClientId`.

Upstream source: https://github.com/LuaJIT/LuaJIT/blob/v2.1/src/vm_x64.dasc

## Verified counts

- Mapped pairs: **51,242**
- Array slots: **52,794**
- Nil/unmapped old IDs: **1,552**
- Old ID range: **103..52,794**
- New/server ID range: **371..53,549**
- Unique old IDs: **51,242**
- Unique new/server IDs: **51,242**
- Duplicate old IDs: **0**
- Duplicate new/server IDs: **0**

The mapping rows use the one-based KGC array slot as the old client ID. Nil slots are omitted from the CSV but counted by the audit.

## Outputs

- `Saidas/pxg_clientid_old_to_new_20261223.csv` — old ID to new/server ID.
- `Saidas/pxg_clientid_new_to_old_20261223.csv` — reverse lookup.
- `Saidas/pxg_clientid_mapping_summary_20261223.json` — validation summary.
- `pxg_extract_clientid_mappings.py` — reproducible decrypt, parser, bytecode checks and CSV exporter.

## Reproduction

```powershell
py pxg_extract_clientid_mappings.py
```

The Python syntax CI now compiles this extractor.

## Important interpretation limit

This is a verified client-ID translation table, not yet a category map. It does not identify which IDs are item, creature, effect, missile, outfit, or another client-side type. The next required test is to correlate KDAT object/segment IDs and named resource labels against this crosswalk, then prove the category and ThingType ordering before writing final DAT entries.
