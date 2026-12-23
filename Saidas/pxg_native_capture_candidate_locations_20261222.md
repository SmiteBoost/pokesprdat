# Native sprite capture correlation with all 45 decrypted SPR shards

Date: 2026-12-22  
Input native capture set: `Saidas/pxg_sprite_correlate/decompression_report.json` (500 records)  
Shard reports: `Saidas/pxg_sprite_decrypted/things0_report.csv` through `things44_report.csv`

## Result

Every native capture was joined against every record reported in the 45 shards using this key:

`(compressed_size, decoded_rgba_bytes)`

- Native captures: **500**
- Captures with at least one candidate: **500/500**
- Unique parent record candidates by size pair: **227**
- Captures where all candidates agree on the same dimensions: **419**
- Captures with no size-pair candidate: **0**
- Candidate-count histogram: `{"1":227,"2":92,"3":37,"4":24,"5":10,"6":1,"7":6,"8":12,"9":13,"10":17,"11":9,"12":12,"13":8,"14":6,"15":2,"16":3,"17":6,"18":5,"19":3,"21":1,"22":3,"24":1,"25":1,"30":1}`

The complete per-capture result is `Saidas/pxg_native_capture_candidate_locations_20261222.csv`.

## Important limitation

This is a **size-pair correlation**, not a byte-for-byte verification. Repeated compressed and decoded sizes occur in different shard records, so several native captures still have multiple possible parent locations. Where candidates differ in dimensions, the dimensions remain ambiguous; where they agree, the dimensions are uniquely determined by this report join even though the exact parent record may not be.

The 20 independent byte-for-byte native capture matches already committed in `Saidas/pxg_native_spr_exact_matches_20261222.csv` remain stronger evidence and are not replaced by this broader size-pair table.

## Reproduce

From repository root:

```powershell
py pxg_match_native_captures_to_shards.py
```

The script reads only the committed native decompression report and the 45 shard report CSVs. It regenerates the candidate location CSV; it does not read or re-decompress the underlying binary shard data.

## Next step

Disambiguate repeated candidates by comparing exact compressed native source buffers to the candidate shard payloads, then associate the proven shard payloads with KDAT sprite-reference entries. Only after that can the variable-size RGBA images be assembled into the fixed-canvas sprite representation expected by standard Redemption SPR.
