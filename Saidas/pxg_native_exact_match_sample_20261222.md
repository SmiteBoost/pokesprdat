# Byte-exact native capture sample: IDs 145360-145363

Date: 2026-12-22

## Result

All four captured post-transform byte buffers match complete outer SPR payloads exactly, including the full compressed byte length:

- Native ID 145360 -> shard 13, outer record 2097, header 0x156F4A9, 17x19, 469 bytes.
- Native ID 145361 -> shard 13, outer record 2098, header 0x156F686, 38x44, 1666 bytes.
- Native ID 145362 -> shard 13, outer record 2099, header 0x156FD10, 52x68, 2940 bytes.
- Native ID 145363 -> shard 13, outer record 2100, header 0x1570894, 54x71, 2725 bytes.

For native ID 145363, the size-pair candidate in shard 18 / record 472 (header 0x27ABB3, 54x71) is a false match: it differs from the captured stream at byte offset 4. The shard 13 candidate is byte-exact.

## Parent-to-KIDX cross-reference

The current KIDX-to-SPR map contains:

- Parent 13:2097: KIDX 145375 at payload delta 440.
- Parent 13:2099: KIDX 145376 at delta 231 and KIDX 145377 at delta 2915.
- Parents 13:2098 and 13:2100: no KIDX rows in the current all-shards mapping.

The same-number KIDX rows are different records:

- KIDX 145360 -> parent 13:2082.
- KIDX 145361 -> parent 13:2083.
- KIDX 145362 -> parent 13:2084.
- KIDX 145363 -> parent 13:2086.

This is another direct counterexample to joining native sprite IDs to KIDX indices by numeric equality. The useful bridge is exact native payload -> outer SPR parent -> KIDX entries that point to the same parent. It is a parent-level association, not proof that a given KIDX interior offset identifies a complete standalone sprite.

## Reproduction

Run the full exact matcher from the repository root:

    py pxg_match_native_captures_exact.py

The matcher compares every captured post-transform buffer against complete outer payloads from all 45 decrypted SPR shards. The full 500-capture result has not yet been generated in this remote analysis session; the four rows in the accompanying CSV were checked directly against the actual decrypted shard bytes.

