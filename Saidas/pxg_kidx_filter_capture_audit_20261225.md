# Auditoria das capturas KIDX filtradas e do ThingType 100

Data: 2026-12-25

## Resultado principal

Foi possivel recuperar a identidade estrutural do alvo diretamente das capturas ja versionadas, sem iniciar o cliente:

- Categoria nativa: `Item` (0).
- ThingType nativo: `100`.
- Quantidade de referencias de frame: `16`.
- `frame_ref_count_matches_pattern_product=true`.
- `frame_ref_vector_truncated=false`.
- `frame_ref_vector_error=null`.
- Referencias em ordem: KIDX `1..16`.
- KIDX `2` esta em `reference_index=1` (indice zero-based).

O mesmo resultado aparece em duas capturas parciais independentes:
- `Saidas/pxg_getthingtypes_frame_snapshot_20261224.jsonl`, ThingType pointer `0x206dbe09f50`.
- `Saidas/pxg_getthingtypes_frame_snapshot_20261224_attempt2.jsonl`, ThingType pointer `0x1823cee0fe0`.

Em ambas, o objeto Item ThingType 100 tem frame geometry `1x1`, `layers=4`, `pattern_x=4`, `pattern_y=1`, `pattern_z=1` e `animation_phases=1`. Os 16 registros possuem `a=0` e `b=0`.

## Auditoria dos arquivos chamados de KIDX filter

O arquivo `Saidas/pxg_kidx_filter_20261225_03.jsonl` foi lido diretamente do GitHub:
- 402 linhas JSON validas.
- Eventos: 144 `kidx_fallback_lookup_enter`, 144 `kidx_fallback_seek`, 63 `kidx_image_resolver_context_result`, 50 `kidx_image_resolver_result`, 1 `ready`.
- 18 pares categoria/ThingType distintos.
- 50 KIDX distintos.
- Nenhum evento para KIDX 2.
- Nenhum evento para Item ThingType 100.
- Nao contem `thingtype_frame_reference_batch`, `thingtype_frame_reference_snapshot_started` ou `thingtype_frame_reference_snapshot_complete`.

O arquivo `Saidas/pxg_kidx_filter_attempt2_20261225.jsonl` tambem e uma captura de resolver/runtime, nao o snapshot filtrado:
- 2.981 linhas JSON validas.
- 849 `kidx_fallback_lookup_enter`, 849 `kidx_fallback_seek`, 708 `kidx_image_resolver_context_result`, 574 `kidx_image_resolver_result`, 1 `ready`.
- Nenhum evento KIDX 2, nenhum evento ThingType 100 e nenhum lote de frame references.

Portanto, os dois arquivos com nome `kidx_filter` nao sao a saida do scanner de referencias nativas esperada pelo analisador `pxg_analyze_kidx_filtered_thingtype_scan.py`. Nao devem ser usados para declarar que KIDX 2 esta ausente do vetor de ThingTypes.

## Leitura aprofundada da captura 03

A verificacao independente de todos os eventos confirma que a captura 03 exercitou exclusivamente o namespace high-KIDX (SPR):
- Menor KIDX observado: 3.380; maior: 224.007.
- Todos os 50 KIDX distintos sao >= 2.967, limite inferior do namespace high-KIDX.
- Os 50 KIDX distintos possuem 50 offsets de reader distintos.
- Os 144 eventos de fallback foram seguidos por 144 eventos de seek.
- Os 63 eventos kidx_image_resolver_context_result sao todos context_valid=true e image_resolved=true (25 contextos Item e 38 Creature).
- Os 50 KIDX distintos observados no fallback possuem contexto de resolver correspondente.
- Distribuicao de reader index nos 144 fallbacks: index 30 (90), index 5 (20), index 28 (20), index 9 (9), index 27 (3), index 0 (1), index 1 (1).

A captura e valida para demonstrar o caminho de resolucao de referencias SPR em UIItem/ThingType, mas nao toca o namespace low-KIDX/KDAT. O fato de haver contextos de categoria Item nao muda isso: os KIDX usados por esses Items continuam sendo high-KIDX. A ausencia de KIDX 2 e esperada para este conjunto de chamadas e nao fornece evidencia a favor ou contra a resolucao do alvo low-KIDX 2.
## Bloqueio da tentativa runtime focalizada em Item 100

O arquivo pxg_kidx2_item100_runtime_20261225.jsonl contem apenas dois eventos: warning e fatal. O probe nao chegou a instalar os hooks de resolver/consumer, portanto a analise associada NOT_OBSERVED nao e uma observacao de runtime sem chamadas; e uma captura abortada por validacao de assinatura.

Os bytes nos entrypoints indicados diferem das assinaturas esperadas por JMPs relativos E9:
- Resolver RVA 0x29D2F0: JMP para 0x7ff7b80f0c08 (fora do intervalo do modulo).
- Fallback RVA 0x29C9F0: JMP para 0x7ff7b80f0808 (fora do intervalo do modulo).
- Fallback seek RVA 0x46FEE0: JMP para 0x7ff7b80f0a08 (fora do intervalo do modulo).
- UIItem callsite RVAs 0x293158 e 0x29364C: JMPs para 0x7ff7b80f0008 e 0x7ff7b80f0208, respectivamente, em vez dos CALLs esperados.
- O prologo do consumer em 0x28DC40 e o do renderer em 0x292540 ainda correspondem as assinaturas esperadas.

Os destinos calculados ficam abaixo da base do modulo e parecem stubs/trampolines de redirecionamento, mas o JSONL nao contem os bytes nesses destinos. Nao e possivel afirmar quem instalou os JMPs, nem se sao hooks de outra ferramenta, protecao do cliente ou outro mecanismo. Tambem nao se deve simplesmente ignorar a validacao: antes de reativar hooks, precisamos ler os destinos e confirmar que preservam as instrucoes/callsites esperados.

Proximo passo de instrumentacao: adicionar diagnostico read-only que decodifique os JMPs relativos, leia os primeiros bytes dos destinos e valide as instrucoes originais/trampolines. So depois disso decidir se o probe pode anexar-se aos entrypoints redirecionados ou se deve usar os destinos validados. Nao modificar o cliente nem desativar protecoes.

## Limite das evidencias

As duas capturas de snapshot com ThingType 100 sao parciais em nivel global: declaram 89.055 objetos selecionados e 696 lotes esperados, mas registram somente 54 lotes na primeira e 49 na segunda, sem evento `thingtype_frame_reference_snapshot_complete`. Isso nao invalida o registro individual do ThingType 100, cujo vetor de 16 referencias foi lido sem erro e sem truncamento; apenas impede tratar a varredura global como completa.

A relacao estatica confirmada e:

`Item ThingType 100 -> reference_index 1 -> KIDX 2`.

Isso ainda nao resolve o KIDX 2 para um segmento KDAT nem para um registro SPR. O offset 4 continua sendo a anomalia ja documentada: nao se deve reinterpretar o valor como um offset de sprite sem uma cadeia de leitura comprovada em runtime.

## Proximo passo tecnico

Usar a identidade agora confirmada para cruzar o KIDX 2 com a tabela global de KIDX e os intervalos/segmentos KDAT. A proxima evidencia decisiva e a origem do valor usado pelo resolver para KIDX 2 (reader, offset efetivamente selecionado e resultado de leitura), nao apenas a existencia do registro no vetor do ThingType.
