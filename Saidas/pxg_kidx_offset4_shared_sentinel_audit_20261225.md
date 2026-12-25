# Auditoria de entradas KIDX que apontam para offset 4 — 2026-12-25

## Metodo

Foi lido o arquivo descriptografado `Saidas/pxg_kdat_decrypted/things.kidx` (1.179.632 bytes; 294.904 DWORDs depois do cabecalho de 16 bytes). Para cada indice `i`, o ponteiro foi calculado como:

```python
offset = read_u32_le(things_kidx, 16 + 4 * i) ^ 0xBABACA11
```

Os offsets foram comparados com os inicios absolutos de `Saidas/pxg_kdat_object_segments.csv`, calculados por `kdat_record_offset + local_start`. Em seguida, os seis CSVs `pxg_kdat_kidx_reference_usage_part01..06.csv` foram cruzados pelo campo `kidx_index`.

## Resultado global

- Entradas KIDX: **294.904**.
- Segmentos no manifesto: **2.966**.
- Entradas cujo offset decodificado e exatamente **4**: **45**.
- Nenhuma dessas 45 entradas tem segmento correspondente.
- Todas as 45 tem o mesmo DWORD bruto `0xBABACA15` (little-endian bytes `15 ca ba ba`).
- Nao foi encontrada entrada com offset decodificado 0.
- Para os indices 0..16, 16 dos 17 ponteiros coincidem exatamente com o inicio do segmento de mesmo indice; o unico desvio e KIDX 2, que pertence ao conjunto de 45 entradas com offset 4.

## Indices com offset 4

```
2, 11515, 25302, 35615, 45549, 58042, 68357, 84406, 99160,
110940, 120524, 130277, 139864, 143277, 146035, 148507, 150045,
151978, 153534, 156033, 158698, 162290, 168705, 174036, 177877,
183841, 188879, 195849, 205999, 217009, 218286, 228897, 236749,
239433, 241146, 244552, 247927, 252216, 258515, 265798, 270648,
275431, 286150, 291482, 292236
```

## Uso observado no parser

O cruzamento com as 6 partes do manifesto de referencias encontrou **6 linhas** que usam esses 45 indices:

| KDAT source object | Group marker abs. | Reference index | KIDX | A/B | Reference abs. |
|---:|---:|---:|---:|---:|---:|
| 224 | 3735 | 0 | 11515 | 5/2 | 427724 |
| 844 | 124 | 4 | 205999 | 0/0 | 1681969 |
| 919 | 471 | 1 | 58042 | 12/12 | 1862286 |
| 919 | 471 | 3 | 58042 | 12/12 | 1862302 |
| 1432 | 182 | 42 | 286150 | 7/0 | 2863497 |
| 2862 | 14637 | 5 | 174036 | 0/1 | 5195826 |

Sao 5 indices distintos e 5 objetos-fonte distintos; o indice 58042 aparece duas vezes no mesmo grupo do objeto 919. Os campos A/B variam, logo nao se deve inferir que um ponteiro invalido so pode ocorrer com A/B zero.

KIDX 2 e usado pelo grupo do Item ThingType 100 descrito na auditoria de alvos low-KIDX. As outras quatro entradas distintas observadas no manifesto sao 11515, 205999, 58042 e 286150; a sexta linha repete 58042.

## Interpretacao e limites

A igualdade exata do DWORD bruto nas 45 entradas, o offset 4 dentro do cabecalho KDAT e a ausencia de segmentos correspondentes sustentam fortemente a existencia de um valor de tabela compartilhado que representa uma referencia sem payload/sem objeto ou um estado invalido.

Ainda nao e possivel nomea-lo como "null object" com certeza: o comportamento de runtime pode ser skip, placeholder, retorno vazio ou fallback. As 45 entradas podem ser slots reservados, dados removidos ou referencias intencionalmente vazias. O manifesto de referencias parser tambem nao garante que todas as leituras runtime estejam representadas nele.

**Nao** converter offset 4 em offset 8, nao fabricar segmentos para esses indices e nao descartar silenciosamente suas referencias. O proximo passo e identificar o comportamento do resolver quando recebe um dos indices sentinel (preferencialmente KIDX 2, 11515 ou 58042), registrando cache hit/miss, fallback, seek e retorno.

## Reproducao

1. Decodificar Base64 sem whitespace de `Saidas/pxg_kdat_decrypted/things.kidx`.
2. Ler 294.904 DWORDs little-endian a partir do offset 16.
3. Aplicar XOR `0xBABACA11`.
4. Filtrar offsets iguais a 4.
5. Cruzar indices com `kidx_index` nas seis partes do manifesto de referencias.
6. Comparar offsets com `kdat_record_offset + local_start` no manifesto de segmentos.

Nenhum arquivo SPR/DAT de producao foi alterado.
