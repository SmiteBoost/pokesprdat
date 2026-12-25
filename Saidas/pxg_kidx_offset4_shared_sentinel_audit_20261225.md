# Correcao: interpretar KIDX offset 4 por namespace — 2026-12-25

## Resumo da correcao

A auditoria inicial `pxg_kidx_offset4_shared_sentinel_audit_20261225.md` decodificou corretamente 45 DWORDs de `things.kidx` como offset relativo 4, mas comparou todos eles com segmentos KDAT sem primeiro separar os dois namespaces. Essa comparacao foi incorreta para os 44 indices altos: eles pertencem ao mapa SPR, nao ao mapa de objetos KDAT.

**Resultado corrigido:**
- 1 indice low-KIDX: KIDX **2**, offset 4 relativo ao KDAT; nao tem segmento de objeto e continua anomalo.
- 44 indices high-KIDX: offset 4 relativo ao stream SPR correspondente; todos estao mapeados com status `MATCH` para o primeiro registro (ordinal 0) de um shard SPR.
- Portanto, nao existe evidencia de 45 slots sentinel compartilhados. O unico caso estruturalmente nao resolvido neste conjunto e KIDX 2.

## Por que o mesmo valor 4 tem dois significados

A tabela KIDX e dividida em namespaces:
- low KIDX 0..2966: ponteiros para objetos/intervalos KDAT;
- high KIDX 2967..294903: referencias do mapa SPR.

O DWORD bruto `0xBABACA15` decodifica para 4 com XOR `0xBABACA11`. Para low KIDX 2, esse valor e relativo ao KDAT e cai no campo Adler-32 do cabecalho externo, antes do payload e fora de qualquer segmento.

Para high KIDX, o mapa global `Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv` resolve o par stream/shard + offset de seek. Os 44 casos tem:
- `status=MATCH`;
- `ordinal=0`;
- `offset=0xeb` (235 no arquivo do shard);
- `header_offset=0x4` (offset usado pelo stream nativo);
- `payload_offset=0xc`;
- `delta_payload=223`.

A diferenca entre o offset fisico 235 e o offset de seek 4 e 231 bytes. Logo, o valor 4 e o inicio relativo do primeiro registro no stream SPR, nao um ponteiro para o cabecalho KDAT. O script `pxg_build_kidx_to_native_sprite_map.py` confirma que o mapa nativo usa `(stream_index, outer_record_header_offset)` e que o seek ocorre no offset de cabecalho do registro.

## Os 44 indices high-KIDX

Cada linha aponta para ordinal 0 de um shard diferente. As dimensoes sao as do primeiro registro externo do shard.

| KIDX | Shard | Ordinal | Offset no arquivo | Dimensoes |
|---:|---:|---:|---:|---:|
| 11515 | 1 | 0 | 0xEB | 24x24 |
| 25302 | 2 | 0 | 0xEB | 51x40 |
| 35615 | 3 | 0 | 0xEB | 64x52 |
| 45549 | 4 | 0 | 0xEB | 26x33 |
| 58042 | 5 | 0 | 0xEB | 32x32 |
| 68357 | 6 | 0 | 0xEB | 37x46 |
| 84406 | 7 | 0 | 0xEB | 60x57 |
| 99160 | 8 | 0 | 0xEB | 32x33 |
| 110940 | 9 | 0 | 0xEB | 24x36 |
| 120524 | 10 | 0 | 0xEB | 45x91 |
| 130277 | 11 | 0 | 0xEB | 43x48 |
| 139864 | 12 | 0 | 0xEB | 96x78 |
| 143277 | 13 | 0 | 0xEB | 180x173 |
| 146035 | 14 | 0 | 0xEB | 90x76 |
| 148507 | 15 | 0 | 0xEB | 179x182 |
| 150045 | 16 | 0 | 0xEB | 87x86 |
| 151978 | 17 | 0 | 0xEB | 221x220 |
| 153534 | 18 | 0 | 0xEB | 182x186 |
| 156033 | 19 | 0 | 0xEB | 152x152 |
| 158698 | 20 | 0 | 0xEB | 134x140 |
| 162290 | 21 | 0 | 0xEB | 73x63 |
| 168705 | 22 | 0 | 0xEB | 92x115 |
| 174036 | 23 | 0 | 0xEB | 192x145 |
| 177877 | 24 | 0 | 0xEB | 220x221 |
| 183841 | 25 | 0 | 0xEB | 222x224 |
| 188879 | 26 | 0 | 0xEB | 197x190 |
| 195849 | 27 | 0 | 0xEB | 32x32 |
| 205999 | 28 | 0 | 0xEB | 27x22 |
| 217009 | 29 | 0 | 0xEB | 79x82 |
| 218286 | 30 | 0 | 0xEB | 639x64 |
| 228897 | 31 | 0 | 0xEB | 57x69 |
| 236749 | 32 | 0 | 0xEB | 46x46 |
| 239433 | 33 | 0 | 0xEB | 384x384 |
| 241146 | 34 | 0 | 0xEB | 294x292 |
| 244552 | 35 | 0 | 0xEB | 109x101 |
| 247927 | 36 | 0 | 0xEB | 81x75 |
| 252216 | 37 | 0 | 0xEB | 256x260 |
| 258515 | 38 | 0 | 0xEB | 75x96 |
| 265798 | 39 | 0 | 0xEB | 69x100 |
| 270648 | 40 | 0 | 0xEB | 182x74 |
| 275431 | 41 | 0 | 0xEB | 219x219 |
| 286150 | 42 | 0 | 0xEB | 32x25 |
| 291482 | 43 | 0 | 0xEB | 227x233 |
| 292236 | 44 | 0 | 0xEB | 96x99 |

## Reinterpretacao das seis referencias do manifesto parser

As seis linhas que a auditoria inicial chamou de usos sentinel sao referencias high-KIDX validas:
- KIDX 11515 -> shard 1, primeiro registro;
- KIDX 205999 -> shard 28, primeiro registro;
- KIDX 58042 -> shard 5, primeiro registro (duas referencias no mesmo grupo);
- KIDX 286150 -> shard 42, primeiro registro;
- KIDX 174036 -> shard 23, primeiro registro.

A variacao de A/B continua valida e nao muda a interpretacao do KIDX.

## Evidencia nativa adicional: Item ThingType 4285

O snapshot `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl` contem um ThingType Item 4285 com:
- frame 2x2, layers 2, pattern_x 2, pattern_y 1, pattern_z 8, phases 1;
- 32 referencias completas e sem erro de vetor;
- KIDX 195849 na reference_index 10, A=14/B=14;
- referencias adjacentes KIDX 195848 e 195850.

O mapa SPR resolve KIDX 195849 para shard 27, ordinal 0, registro 32x32, tamanho externo 1.204 bytes. Portanto, esta referencia e consistente com um recurso SPR real, nao com um objeto KDAT ausente.

O crosswalk parser independente registra ThingType Item 4285 na sequencia 4186, intervalo KDAT `[172780, 173103)`, segmento/objeto KDAT 81, record 81, `unique_full_containment` e `crosswalk_verified=true`.

**Limite da captura:** o evento de inicio do snapshot declara 89.055 objetos selecionados e 696 batches, mas o JSONL commitado contem apenas batches 0..53 (54 batches, 6.912 objetos). Logo, os dois casos encontrados (Item 100/KIDX 2 e Item 4285/KIDX 195849) sao os casos presentes nesse prefixo capturado; nao se afirma que sejam os unicos em todo o inventario.

## Estado real e proximo passo

- KIDX 2 continua sem segmento KDAT e sem comportamento runtime observado. E o unico membro low-KIDX do conjunto de 45.
- Os outros 44 valores nao devem mais ser tratados como sentinel ou objeto vazio: todos tem mapeamento SPR valido para o primeiro registro de um shard.
- A captura runtime anterior nao observou nenhum desses 45 KIDX; isso e apenas ausencia de amostragem. Item 4285 oferece um segundo caminho nativo concreto para tentar observar KIDX 195849, mas a prioridade para resolver o caso low-KIDX continua Item 100/KIDX 2.
- Nao converter offset 4 em 8, nao remover referencias e nao fabricar recursos. Nenhum arquivo de producao SPR/DAT foi alterado.

## Fontes reproduziveis

- `Saidas/pxg_kidx_all_shards_analysis/all_shards_mapping.csv`
- `pxg_build_kidx_to_native_sprite_map.py`
- `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl`
- `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv`
- `Saidas/pxg_kdat_native_item_id_candidate_crosswalk_20261223.csv` (nao estabelece Old/New server ID para Item 4285)
- `Saidas/pxg_kidx_sentinel_runtime_coverage_audit_20261225.md` (a cobertura runtime e valida, mas a terminologia/interpretacao foi atualizada por esta correcao)

Nenhum arquivo de producao SPR/DAT foi alterado.


## Native sprite ID de KIDX 195849

O mapa global de SPR tambem permite resolver o ID nativo do primeiro registro do shard 27. A validacao de shards registra 195.820 registros nos shards 0..26; aplicando a formula do script `pxg_build_kidx_to_native_sprite_map.py`:

```text
native_sprite_id = 1 + sum(records dos shards anteriores) + ordinal
                 = 1 + 195820 + 0
                 = 195821
```

Assim, **KIDX 195849 -> shard 27 / ordinal 0 -> native sprite ID 195821**, dimensoes 32x32. Isso confirma novamente que KIDX nao deve ser confundido numericamente com native sprite ID. O resultado deriva de `Saidas/pxg_spr_full_validation_20261222.csv`, `all_shards_mapping.csv` e da formula implementada no script de mapa; nao e uma atribuicao de OldClientId/NewServerId ao ThingType 4285.


## Reproducao em uma segunda captura nativa

A segunda captura `Saidas/pxg_getthingtypes_frame_snapshot_20261224_attempt2.jsonl` foi analisada independentemente:
- inicio declara 89.055 objetos selecionados e 696 batches;
- arquivo contem batches 0..48 (49 batches, 6.272 objetos), portanto tambem e parcial;
- encontrou novamente Item ThingType 100 / KIDX 2 / reference_index 1 / A/B=0/0;
- encontrou novamente Item ThingType 4285 / KIDX 195849 / reference_index 10 / A/B=14/14.

As duas execucoes independentes confirmam os mesmos dois casos no prefixo de inventario efetivamente gravado. Como ambas param antes do fim dos batches, nao usar a ausencia de outros indices como prova de que eles nao aparecem em outros ThingTypes.
