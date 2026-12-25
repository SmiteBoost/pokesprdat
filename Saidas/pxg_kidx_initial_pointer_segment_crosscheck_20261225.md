# KIDX 0–16: confronto direto entre ponteiros e segmentos KDAT — 2026-12-25

## Resultado

A tabela descriptografada `Saidas/pxg_kdat_decrypted/things.kidx` foi lida diretamente. Para cada entrada, o DWORD little-endian em `16 + 4 * index` foi decodificado com XOR `0xBABACA11`.

Os offsets decodificados de KIDX 0, 1 e 3–16 coincidem exatamente com o inicio absoluto do segmento de mesmo indice em `Saidas/pxg_kdat_object_segments.csv`. KIDX 2 e a unica excecao no intervalo inicial:

| KIDX | Offset decodificado | Inicio do segmento do mesmo indice | Resultado |
|---:|---:|---:|---|
| 0 | 294858 | 294858 | coincide |
| 1 | 11512 | 11512 | coincide |
| 2 | **4** | **ausente** | **offset no cabecalho KDAT** |
| 3 | 1156 | 1156 | coincide |
| 4 | 1993 | 1993 | coincide |
| 5 | 2441 | 2441 | coincide |
| 6 | 2928 | 2928 | coincide |
| 7 | 3454 | 3454 | coincide |
| 8 | 4204 | 4204 | coincide |
| 9 | 5117 | 5117 | coincide |
| 10 | 5749 | 5749 | coincide |
| 11 | 6209 | 6209 | coincide |
| 12 | 6894 | 6894 | coincide |
| 13 | 7882 | 7882 | coincide |
| 14 | 8578 | 8578 | coincide |
| 15 | 9460 | 9460 | coincide |
| 16 | 10092 | 10092 | coincide |

Portanto, para 16 das 17 entradas verificadas (KIDX 0..16), a formula de ponteiro e o manifesto de segmentos concordam exatamente. Nao e apenas uma proximidade de offsets: cada ponteiro valido aponta para o inicio do segmento de mesmo indice.

## Interpretacao do offset 4

O cabecalho do KDAT descriptografado tem 8 bytes:

- bytes 0..3: tamanho do payload, little-endian (`0x005701cb`, 5.702.091 bytes);
- bytes 4..7: Adler-32 (`71 e0 28 9f` em little-endian), valor `0x9F28E071`;
- bytes 8 em diante: inicio do payload.

O relatorio de descriptografia confirma payload de 5.702.091 bytes e Adler-32 `9F28E071`. Assim, o offset 4 de KIDX 2 aponta precisamente para o campo Adler-32 do cabecalho externo, nao para um segmento de objeto dentro do payload.

## Conclusao

- O mapeamento de KIDX 0..16 esta diretamente confirmado para 16 indices: ponteiro decodificado = inicio do segmento do mesmo indice.
- KIDX 2 e uma anomalia isolada e estrutural na tabela: seu ponteiro decodificado e 4, dentro do cabecalho KDAT, e nao ha segmento de objeto 2 no manifesto.
- O parser do Item ThingType 100 referencia KIDX 2 como segunda referencia de seu grupo de 16. Isso nao transforma o campo Adler-32 em sprite nem prova qual comportamento o runtime aplica.
- A evidencia favorece um sentinel/slot invalido ou uma entrada de ponteiro corrompida/incompleta. A distincao entre essas hipoteses depende do caminho runtime (cache, fallback e seek); nao corrigir o ponteiro nem inventar um objeto 2 sem essa prova.

## Reproducao

1. Ler `Saidas/pxg_kdat_decrypted/things.kidx` (SHA-256 descriptografado no relatorio: `5ab0be7fae1c6053afd4dde888d1cac2135d6149bfd4abe97550188546d65bd9`).
2. Para cada indice `i`, ler DWORD little-endian em `16 + 4*i` e calcular `raw ^ 0xBABACA11`.
3. Ler `Saidas/pxg_kdat_object_segments.csv`; calcular inicio absoluto como `kdat_record_offset + local_start`.
4. Comparar os dois valores para indices 0..16.
5. Conferir o cabecalho de `Saidas/pxg_kdat_decrypted/things.kdat` e o `adler32` em `Saidas/pxg_kdat_decrypted/report.json`.

Arquivos SPR/DAT de producao nao foram alterados.
