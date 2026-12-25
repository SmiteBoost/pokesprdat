# Item 383: exact native ThingType to parser KDAT group match

Date: 2026-12-25

## Result

**PASS — the 18 ordered frame-reference tuples of native Item ThingType 383 match exactly one parser-captured KDAT frame group.**

This joins independent native ThingType frame-snapshot data with the parser interval crosswalk, the KIDX namespace audit, and the corrected physical KDAT sprite-reference export. It proves the native frame vector's KDAT group, but does not prove native ThingType ID 383 to NewServerId or final Redemption sprite IDs.

## Exact ordered reference sequence

| Index | KIDX | A | B |
|---:|---:|---:|---:|
| 0 | 171 | 0 | 0 |
| 1 | 200950 | 0 | 1 |
| 2 | 172 | 0 | 0 |
| 3 | 200950 | 0 | 1 |
| 4 | 173 | 0 | 0 |
| 5 | 200950 | 0 | 1 |
| 6 | 174 | 0 | 0 |
| 7 | 200950 | 0 | 1 |
| 8 | 175 | 0 | 0 |
| 9 | 200950 | 0 | 1 |
| 10 | 176 | 0 | 0 |
| 11 | 200950 | 0 | 1 |
| 12 | 177 | 0 | 0 |
| 13 | 200950 | 0 | 1 |
| 14 | 178 | 0 | 0 |
| 15 | 200950 | 0 | 1 |
| 16 | 179 | 0 | 0 |
| 17 | 200950 | 0 | 1 |

All 18 native tuples equal the parser tuples at the same reference index. The native vector is complete, not truncated, and its count matches the pattern product. Low KIDX values 171–179 all resolve to KDAT object segments; high KIDX 200950 appears nine times with A/B=0/1.

## Dimensions after the validated native-to-DAT field permutation

The raw native snapshot field labels do not match the KDAT descriptor order. The permutation was independently tested across all 120 possibilities, and its resulting coordinate tuples matched the native-frame SPR map:

| Raw native field | KDAT/DAT field |
|---|---|
| animation_phases | layers |
| layers | pattern_x |
| pattern_x | pattern_y |
| pattern_y | pattern_z |
| pattern_z | phases |

| Field | Native after permutation | Parser group |
|---|---:|---:|
| width | 1 | 1 |
| height | 1 | 1 |
| layers | 2 | 2 |
| pattern_x | 3 | 3 |
| pattern_y | 3 | 3 |
| pattern_z | 1 | 1 |
| phases | 1 | 1 |

Both cardinalities are 1 × 1 × 2 × 3 × 3 × 1 × 1 = 18.

## Parser interval and partial physical-object overlap

- ThingType: Item / 383.
- Parser sequence: 284, group 0.
- Source KDAT object index: 18; source record index: 17.
- Parser interval: [11199, 11370).
- Frame group: [11217, 11370), 153 bytes.
- Physical segment for object 18: [11267, 11287), 20 bytes.

The physical segment lies inside the parser group but covers only 20 of its 153 bytes. This explains the strict physical object-segment crosswalk's partial_overlap / NO_EXACT_MATCH result: a 20-byte segment must not be treated as owning the complete group. It does not contradict the exact native-vector-to-parser-interval match.

## High KIDX resolution

KIDX 200950 resolves through the all-shard mapping to native outer SPR parent 200921:

- Shard 27, outer ordinal 5100.
- Dimensions 7 × 32.
- Compressed record size 516 bytes.
- KIDX delta into parent: 287 bytes.
- Pointer range: COMPRESSED_PAYLOAD.
- Ten occurrences in the corrected physical KDAT export all map to native parent 200921.

200921 is a native outer SPR parent ID, not a proven final Redemption SPR ID. Pixel decoding, native blitter placement and A/B composition are still required.

## Next work

1. Determine how low KDAT objects 171–179 are expanded or composed by the native renderer.
2. Determine how the repeated high KIDX 200950 parent and B=1 selector contribute to the final frame.
3. Recover native pixel decoding and blitter placement, then map the result to final Redemption SPR IDs.
4. Separately prove native ThingType ID 383 to NewServerId.

## Reproduction

From repository root:

    py pxg_audit_item383_parser_group_exact_match.py --self-test
    py pxg_audit_item383_parser_group_exact_match.py

The audit records SHA-256 hashes of all source files in summary.json. Its output is for reverse-engineering only and does not modify production DAT, SPR or production crosswalk files.

## Limitation

The complete 89,055-pointer ThingType snapshot remains partial. Only the targeted Item 383 vector is complete. The parser group match does not establish NewServerId, final Redemption sprite IDs, or the final rendered pixels.


## Automação da auditoria Item 383 executada com PASS (2026-12-25)

O workflow Python 51744351941 concluiu com sucesso e publicou o artifact pxg-item383-parser-kdat-group-audit, ID 17832980330. O summary.json dentro do artifact informa status PASS.

Checks efetivamente executados:
- 18 referências nativas e 18 referências parser.
- 18/18 tuples KIDX/A/B idênticos e na mesma ordem.
- Dimensões após a permutação validada exatamente iguais.
- Parser sequence 284 / group 0.
- Nove low KIDX 171..179 resolvidos; zero unresolved.
- KIDX 200950 -> native parent 200921, com dez ocorrências físicas concordantes.
- A sobreposição de 20 bytes do objeto físico 18 dentro do grupo de 153 bytes foi medida; a condição de NO_EXACT_MATCH estrita continua justificada.

Hashes SHA-256 das fontes foram gravados no summary.json do artifact para reprodução. A auditoria automatizada passou sem modificar DAT/SPR de produção.


## Shared native Item family audit passed in CI

The expanded audit also validates five complete native/parser Item matches, not only Item 383. Workflow `51809390182` completed successfully and published artifact `17858270491` (`pxg-item383-parser-kdat-group-audit`). Its `summary.json` has `status=PASS` and reports exact ordered tuple matching and exact transformed dimensions for all five Items:

| Native Item ThingType | Parser sequence | Group offset | Refs | Shared low KIDX | High KIDX layer |
|---:|---:|---:|---:|---|---|
| 354 | 255 | 9,928 | 9 | 171–179 | none |
| 355 | 256 | 10,021 | 9 | 171–179 | none |
| 383 | 284 | 11,217 | 18 | 171–179 | 200950 |
| 385 | 286 | 11,419 | 18 | 171–179 | 200950 |
| 392 | 293 | 11,766 | 18 | 171–179 | 200950 |

All five comparisons have the exact native/parser ordered KIDX/A/B sequence and identical dimensions after the validated native-to-DAT field permutation. Items354/355 have one layer, pattern3×3×1 and one phase; Items383/385/392 have two layers, pattern3×3×1 and one phase.

This strengthens the interpretation that objects171..179 are a shared KDAT component family used by these five native Items. It still does not map any native ThingType ID to `NewServerId`, and it does not prove native recursive expansion or final pixel composition.
