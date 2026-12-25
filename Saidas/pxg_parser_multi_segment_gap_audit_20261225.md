# Auditoria de intervalos parser que intersectam multiplos segmentos KIDX

Data: 2026-12-25

## Fontes

- `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv` — 4.687 intervalos parser.
- `Saidas/pxg_kdat_object_segments.csv` — 2.966 segmentos, convertidos para offsets absolutos por `kdat_record_offset + local_start/end`.

Todos os intervalos sao semiabertos `[start,end)`. Para cada intervalo parser, foram coletados todos os segmentos com intersecao positiva; a cobertura foi calculada pela uniao dos fragmentos, sem contar bytes sobrepostos duas vezes.

## Resultado geral

A classificacao de cobertura por segmentos e:

| Status | Intervalos |
|---|---:|
| `unique_full_containment` | 2.336 |
| `partial_overlap` | 193 |
| `outside_known_segments` | 2.158 |
| Total | 4.687 |

Detalhamento da geometria das intersecoes:

- 2.336 intervalos estao integralmente contidos em exatamente um segmento.
- 157 intervalos intersectam exatamente um segmento, mas esse segmento cobre apenas parte do intervalo parser.
- 36 intervalos intersectam dois ou mais segmentos.
  - 21 desses 36 possuem cobertura continua pela uniao dos segmentos.
  - 15 possuem lacunas reais entre os fragmentos; a soma dos bytes sem cobertura nesses 15 intervalos e 1.234.
- Os 36 intervalos multi-segmento sao todos da categoria Item.
- 2.158 intervalos nao intersectam nenhum segmento conhecido.

A contagem 193 de `partial_overlap` e composta por 157 casos de intersecao com um unico segmento sem containment completo e 36 casos multi-segmento sem um unico segmento que contenha o intervalo completo. Nenhum dos 36 multi-segmento tem um segmento individual que contenha o intervalo inteiro.

## Os 15 intervalos multi-segmento com lacunas

| Sequencia | ThingType Item | Intervalo parser | Segmentos intersectados (KIDX) | Lacuna(s) |
|---:|---:|---:|---|---|
| 221 | 320 | [8556,8581) | 13, 14 | [8557,8578) |
| 608 | 707 | [29234,29493) | 25, 26 | [29362,29493) |
| 1835 | 1934 | [81201,81284) | 45, 46 | [81281,81284) |
| 2832 | 2931 | [122202,122263) | 62, 63 | [122233,122262) |
| 2852 | 2951 | [123344,123609) | 63, 64 | [123459,123564) |
| 2925 | 3024 | [127740,128255) | 65, 66 | [127882,128255) |
| 3608 | 3707 | [154442,154635) | 74, 75 | [154506,154635) |
| 4225 | 4324 | [175121,175305) | 81, 82 | [175289,175305) |
| 4530 | 4629 | [190714,190865) | 104, 105 | [190827,190852) |
| 4534 | 4633 | [191310,191453) | 105, 106 | [191332,191371) |
| 4541 | 4640 | [192311,192454) | 107, 108 | [192371,192412) |
| 4546 | 4645 | [193198,193513) | 109, 110 | [193374,193457) |
| 4548 | 4647 | [193828,194143) | 110, 111 | [193858,193965) |
| 4558 | 4657 | [195396,195537) | 113, 114 | [195414,195513) |
| 4612 | 4711 | [199744,199863) | 121, 122 | [199799,199832) |

## Exemplos de continuidade

- Item 165, intervalo `[2911,2940)`: KIDX 5 cobre `[2911,2928)` e KIDX 6 cobre `[2928,2940)`; a uniao cobre o intervalo parser inteiro, sem lacuna.
- Item 234, intervalo `[5741,5762)`: KIDX 9 cobre `[5741,5749)` e KIDX 10 cobre `[5749,5762)`; tambem ha continuidade exata.
- Item 109 e um caso diferente: cruza registros fisicos KDAT 2/3, mas o intervalo parser `[1105,1200)` tem somente intersecao parcial com o segmento KIDX 3 em `[1156,1200)`. A fronteira do registro fisico e a fronteira do segmento KIDX nao sao intercambiaveis.

## Interpretacao e limites

- Um ThingType que intersecta dois segmentos nao deve ser atribuido automaticamente a qualquer um deles nem tratado como concatenacao integral dos dois.
- Os 21 casos continuos sao candidatos a uma relacao por fragmentos adjacentes, nao prova de ownership logico ou de que os segmentos pertençam ao mesmo objeto.
- Nos 15 casos com lacunas, os segmentos conhecidos nao explicam todos os bytes do intervalo parser. As lacunas podem corresponder a bytes nao indexados, areas de registro sem segmento, ou outro mecanismo; esta auditoria nao determina qual.
- `outside_known_segments` continua significando ausencia no manifesto atual de segmentos, nao ausencia fisica no KDAT.
- Esta auditoria nao resolve KIDX 2, nao determina IDs de servidor e nao autoriza alterar DAT/SPR de producao.

## Reproducao

1. Ler os dois CSVs listados em Fontes.
2. Converter cada segmento para offset absoluto: `[kdat_record_offset + local_start, kdat_record_offset + local_end)`.
3. Para cada intervalo parser, obter todas as intersecoes positivas.
4. Ordenar as intersecoes por inicio, unir intervalos sobrepostos/adjacentes e identificar lacunas ate o fim do intervalo parser.
5. Separar casos com zero, um ou multiplos segmentos; para multiplos, distinguir uniao continua de cobertura com lacunas.

Nenhum arquivo de producao SPR/DAT foi alterado.
