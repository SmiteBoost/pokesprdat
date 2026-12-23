# KDAT 0x00A4 field distribution and animation-phase correlation

Date: 2026-12-23

Source: CI run #122, artifact `pxg-kdat-native-case-attribute-audit`, ID `17683826324`. The artifact contains the complete 0x00A4 occurrence CSV and tail summary generated from the rebuilt physical KDAT gap manifest.

## Population

- 4,082 raw `0x00A4` candidates occur in accepted physical gaps.
- 1,369 complete six-byte records end exactly at the next accepted `FF FF` group marker.
- 1,345/1,369 (98.25%) exact-tail records precede groups with more than one animation phase.
- 24/1,369 precede one-phase groups.
- 2,713 occurrences are inside larger gap regions and are not exact-tail records.

The six-byte wire record is `A4 00 | u8_0 | u8_1 | u16_le`. Native case 164 reads U8, U8 normalized to bool, U16, and stores the fields at offsets +8 (U32), +0x0C (bool), and +0x0E (U16) in a 0x10-byte node.

## Field distributions among the 1,369 exact-tail records

| Native field | Distribution |
|---|---|
| First U8 | 0: 844; 1: 525 |
| Second U8 / bool | 0: 182; 1: 1,187 |
| Final U16 | 44 distinct values; most common: 100 (382), 0 (378), 150 (117), 175 (89), 200 (78), 250 (64), 125 (36), 300 (35), 400 (24), 75 (21) |

The first U8 is only 0 or 1 in the current exact-tail sample, even though native code stores it as a U32 rather than explicitly normalizing it to bool. The second byte is normalized by native code and is true in 86.7% of exact-tail records. The two fields are not redundant: combinations include (0,1), (1,0), and (1,1).

## Phase correlation

The exact-tail records span 47 distinct animation-phase counts. Most common phase counts are 4 (189 records), 10 (140), 6 (126), 14 (100), 8 (99), 2 (96), 20 (75), 30 (71), 5 (66), and 3 (61).

Examples of final-U16 distributions by phase count:
- 30 phases: U16=100 in 69/71 records.
- 14 phases: U16=175 in 61/100 records.
- 20 phases: U16=0 in 63/75 records.
- 10 phases: U16=0 in 93/140 records.
- 6 phases: U16 values are more distributed, led by 250 (25), 100 (24), 150 (19), and 200 (17).

The U16 values look duration-/timing-like (many common values in the 50-600 range), but that is only a numerical observation. Zero values and phase-dependent distributions mean it must not be treated as a universal frame delay without tracing the native consumer. Likewise, the two U8 fields have not been semantically named.

## Conversion boundary

This strongly associates 0x00A4 with animation/frame-group metadata, but does not establish the meaning or units of the three fields. Do not copy them directly into Redemption's Animator structure. Preserve all three fields losslessly until the consumer and conversion rules are proven.

## Reproduction

```powershell
py pxg_audit_kdat_true_intergroup_gaps.py
py pxg_audit_kdat_a4_animation_tail.py --self-test
py pxg_audit_kdat_a4_animation_tail.py
```

The generated CSVs are `Saidas/pxg_kdat_a4_occurrences_20261223.csv` and `Saidas/pxg_kdat_a4_tail_summary_20261223.csv`.
CI run #122: https://github.com/SmiteBoost/pxgfiles/actions/runs/51382571916
