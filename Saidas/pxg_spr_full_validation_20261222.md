# PXG SPR full report audit

Date: 2026-12-22  
Repository: `SmiteBoost/pxgfiles`  
Scope: all 45 saved per-shard report CSVs for `things0.spr` through `things44.spr`.

## Result

- Shards audited: **45**
- Reported outer records: **294,858**
- Records with `zlib_ok=True`: **294,858**
- Records with `size_ok=True`: **294,858**
- Records where `expected_raw_size == width * height * 4`: **294,858**
- Records where `decoded_size == expected_raw_size`: **294,858**
- Rows with non-empty error field: **0**
- Aggregate decoded RGBA data reported: **4,173,747,760 bytes** (about 3.89 GiB)
- Failed checks: **0**

Per-shard values are in `Saidas/pxg_spr_full_validation_20261222.csv`.

## Method and scope

The audit parsed every row from:

`Saidas/pxg_sprite_decrypted/thingsN_report.csv`, for every N from 0 to 44.

For every row it checked the stored decompression-success flag, the stored size-success flag, positive dimensions, the mathematical RGBA byte count, equality of the decoded and expected byte counts, and an empty error field. It also checked that each shard's ordinal sequence starts at zero and is contiguous.

The audit is reproducible with:

```powershell
py pxg_audit_spr_reports.py
```

**Scope limitation:** these are saved results from the prior per-record decompression runs. This audit rechecks every reported row and its consistency; it does not independently decompress all underlying binary shards again during this session. A direct binary re-inflation pass remains a separate follow-up.

## Additional sample evidence

`Saidas/pxg_sprite_correlate/decompression_report.json` reports 500 native capture buffers, 500 successful decompressions, and zero errors. The associated raw buffers are stored under `Saidas/pxg_sprite_correlate/decompressed/`.

## What this does not solve

This validates the compressed outer-record payloads reported by the extractor. It does **not** yet establish the final mapping from KDAT object references to each Redemption sprite ID, the meaning of the KDAT 8-byte candidate fields, or the full DAT grammar. No final Redemption `.spr` or `.dat` has been generated yet.
