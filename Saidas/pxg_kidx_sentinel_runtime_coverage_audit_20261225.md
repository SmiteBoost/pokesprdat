# Auditoria de cobertura runtime das entradas KIDX sentinel — 2026-12-25

## Objetivo

Verificar se alguma captura runtime ja commitada observou uma das 45 chaves cujo DWORD KIDX decodifica para offset KDAT 4. O objetivo e separar ausencia de observacao de comportamento runtime negativo.

## Fontes examinadas

Foram lidos integralmente os seguintes JSONL versionados em `main`:

| Arquivo | Bytes | Linhas JSON | Resultado para as 45 chaves |
|---|---:|---:|---|
| `Saidas/pxg_uiitem_item100_resolver_capture_20261225.jsonl` | 4.707.329 | 4.562 | 0 eventos |
| `Saidas/pxg_uiitem_runtime_capture_20261225.jsonl` | 4.334.768 | 4.032 | 0 eventos |
| `Saidas/pxg_resolver_only_item383_offsets_20261225.jsonl` | 3.513.837 | 3.327 | 0 eventos |
| `Saidas/pxg_thingtype_login_idle_300s_20261224.jsonl` | 15.625.016 | 7.480 | 0 eventos |
| `Saidas/pxg_thingtype_post_login_90s_20261224.jsonl` | 10.499.341 | 5.031 | 0 eventos |

A lista de comparacao foi exatamente a lista de 45 indices registrada em `pxg_kidx_offset4_shared_sentinel_audit_20261225.md`. A verificacao filtrou o campo numerico `kidx` de todos os eventos JSON validos, nao apenas eventos de fallback.

## Resultado

- Nenhuma das cinco capturas contem evento com qualquer um dos 45 KIDX sentinel.
- Em particular, as duas capturas UIItem nao observaram KIDX 2, 11515, 58042, 174036, 205999 ou 286150.
- As capturas resolver-only e de login tambem nao ampliam a cobertura para essas chaves.
- Portanto, os logs runtime existentes nao permitem afirmar se o resolver aceita, ignora, substitui, falha ou retorna buffer vazio para uma entrada sentinel.

## Diagnostico de cobertura

O probe atual `pxg_capture_thingtypes_getter.py` ja registra o argumento KIDX nos callsites de consumo, o contexto ThingType/referencia, o lookup de fallback, a linha da tabela `KIDX - 1`, reader/offset, seek e resultado do resolver. A ausencia das chaves nos logs e consistente com a captura nao ter exercitado ThingTypes que contenham essas referencias durante a janela observada; nao e evidencia de que o hook nao saiba capturar o caso.

O caso Item ThingType 100 continua sendo o caminho mais direto para KIDX 2, pois o snapshot nativo registra referencias 1..16. Porem, a captura UIItem nomeada para Item 100 nao continha contexto valido de categoria Item / ID 100. O nome do arquivo nao representa uma captura efetiva do alvo.

## Proximo experimento

1. Reutilizar o probe existente, sem criar outro hook redundante.
2. Executar uma captura nova com nome unico e observar uma superficie real do cliente que desenhe o ThingType que contem a chave sentinel. Para KIDX 2, isso requer confirmar a identidade nativa do Item ThingType 100 no contexto renderizado; nao assumir que o ID de item do jogo/servidor tambem seja 100.
3. Preservar eventos `uiitem_thingtype_renderer_callsite`, `kidx_image_resolver_context_result`, `kidx_fallback_lookup_enter`, `kidx_fallback_seek` e `kidx_fallback_lookup_without_seek`.
4. Para qualquer hit, correlacionar `thingtype_category`, `thingtype_id`, `reference_index`, KIDX, `reader_index`, `reader_offset`, ponteiro de reader, retorno do fallback e metadados do buffer de imagem.
5. Se a UI nao solicitar nenhum dos alvos, investigar o caminho de carregamento/registro nativo que cria os ThingTypes e recursos, em vez de interpretar ausencia de renderizacao como ausencia de objeto.

Nao modificar ponteiros KIDX, nao converter offset 4 em 8 e nao fabricar SPR/DAT. Nenhum arquivo de producao foi alterado por esta auditoria.
