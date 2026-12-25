# Auditoria de cobertura runtime das chaves KIDX com offset relativo 4 — 2026-12-25

## Objetivo

Verificar se alguma captura runtime ja commitada observou uma das 45 entradas cujo DWORD de `things.kidx`, apos XOR `0xBABACA11`, resulta em offset relativo 4. A interpretacao precisa ser separada por namespace: apenas KIDX 2 e low-KIDX; os outros 44 sao high-KIDX e tem mapeamento SPR valido.

## Fontes examinadas

Foram lidos integralmente os seguintes JSONL versionados em `main`:

| Arquivo | Bytes | Linhas JSON | Eventos com qualquer uma das 45 chaves |
|---|---:|---:|---:|
| `Saidas/pxg_uiitem_item100_resolver_capture_20261225.jsonl` | 4.707.329 | 4.562 | 0 |
| `Saidas/pxg_uiitem_runtime_capture_20261225.jsonl` | 4.334.768 | 4.032 | 0 |
| `Saidas/pxg_resolver_only_item383_offsets_20261225.jsonl` | 3.513.837 | 3.327 | 0 |
| `Saidas/pxg_thingtype_login_idle_300s_20261224.jsonl` | 15.625.016 | 7.480 | 0 |
| `Saidas/pxg_thingtype_post_login_90s_20261224.jsonl` | 10.499.341 | 5.031 | 0 |

A verificacao filtrou o campo numerico `kidx` de todos os eventos JSON validos, nao apenas eventos de fallback.

## Resultado

- Nenhuma das cinco capturas contem evento para qualquer uma das 45 chaves.
- Isso inclui KIDX 2 (low) e KIDX 195849 (high, SPR shard 27, primeiro registro), alem dos demais 43 indices high.
- A ausencia de eventos e apenas ausencia de amostragem runtime. Ela nao demonstra falha, skip, cache miss ou retorno vazio para nenhuma dessas chaves.

## Interpretacao estrutural corrigida

A auditoria `pxg_kidx_offset4_shared_sentinel_audit_20261225.md` foi corrigida depois de cruzar os namespaces:
- KIDX 2 e a unica chave low do conjunto. Seu offset 4 cai no campo Adler-32 do cabecalho KDAT e nao ha segmento KDAT correspondente.
- As outras 44 chaves sao high-KIDX. Todas estao em `all_shards_mapping.csv` como `MATCH`, ordinal 0 do shard SPR correspondente, offset de seek `0x4` e offset fisico `0xEB`. Elas sao referencias validas ao primeiro registro de cada shard, nao sentinels invalidos.

## O que os logs atuais permitem dizer

O probe `pxg_capture_thingtypes_getter.py` ja registra KIDX nos callsites do consumidor, contexto ThingType/referencia, lookup de fallback, linha da tabela `KIDX - 1`, reader/offset, seek e resultado do resolver. Nenhum dos cinco arquivos exercitou uma das 45 chaves durante a janela observada.

Para KIDX 2, o caminho nativo mais direto continua Item ThingType 100, cujo vetor tem referencias KIDX 1..16. A captura UIItem nomeada para Item 100 nao continha contexto valido categoria Item / ID 100.

Para a chave high KIDX 195849, o snapshot nativo parcial identifica Item ThingType 4285, reference_index 10, A/B=14/14. O mapa SPR resolve a chave para shard 27, ordinal 0, 32x32. Isso fornece um segundo alvo concreto para testar o hook UIItem, mas nao substitui a investigacao de KIDX 2.

## Proximo experimento

1. Reutilizar o probe existente, sem criar outro hook redundante.
2. Priorizar uma captura que exercite Item ThingType 100 para observar KIDX 2. Como segundo alvo, tentar Item ThingType 4285/KIDX 195849.
3. Nao assumir que ThingType ID e ID de item do servidor sao intercambiaveis; validar a identidade no contexto UIItem capturado.
4. Preservar eventos `uiitem_thingtype_renderer_callsite`, `kidx_image_resolver_context_result`, `kidx_fallback_lookup_enter`, `kidx_fallback_seek` e `kidx_fallback_lookup_without_seek`.
5. Para qualquer hit, correlacionar categoria/ID, reference_index, KIDX, reader index/offset, ponteiro de reader, retorno do fallback e metadados do buffer.

Nao modificar ponteiros KIDX, nao converter offset 4 em 8 e nao fabricar SPR/DAT. Nenhum arquivo de producao foi alterado por esta auditoria.
