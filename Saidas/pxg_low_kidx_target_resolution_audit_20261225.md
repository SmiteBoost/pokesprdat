# Auditoria de resolucao low-KIDX e grafo de objetos — 2026-12-25

## Fontes e reproducao

- GitHub Actions run: `51823403324`, commit de execucao `cc5bcfed3d05cee2b291d89a012f1752de98496c`, conclusao `success`.
- Artifact `pxg-thingtype-low-kidx-object-graph`, ID `17863666242`.
- Artifact `pxg-thingtype-group-kidx-namespace`, ID `17863142235`.
- Gerador versionado: `pxg_analyze_parser_group_kidx_graph.py`.
- Os artifacts sao snapshots produzidos pelo workflow. O HEAD da branch no momento desta auditoria e `876963f0db82a4dc84b32c5dec68b1370c7b3860`; nao se presume que o commit do artifact e o HEAD atual.

## Resultado quantitativo

O export tem 9.167 referencias de grupo:
- 2.713 low-KIDX, namespace `low_kdat_object`;
- 6.454 high-KIDX, namespace `high_spr_parent`.

Para as 2.713 referencias low-KIDX:
- 1.568 objetos-alvo distintos, indices de 0 a 2965;
- 2.712 referencias resolvidas para um indice de objeto;
- exatamente 1 referencia-alvo nao resolvida;
- 1.091 referencias tem objeto-fonte associado por containment estrito de segmento;
- 1.622 nao tem objeto-fonte mapeado sob a regra estrita usada pelo grafo;
- as 1.091 referencias mapeadas formam 847 arestas distintas;
- 832 componentes fortemente conexas e zero componentes ciclicas; nao foram observados self-edges.

A unica referencia-alvo nao resolvida e:
- ThingType Item 100, sequence 1, parser interval [308,459);
- group 0, group offset absoluto 322;
- reference_index 1, KIDX 2, A=0, B=0;
- namespace low KDAT object;
- target index 2;
- motivo: `target_object_unresolved`.

As outras 1.622 linhas classificadas como nao resolvidas no CSV detalhado nao significam 1.622 alvos low-KIDX desconhecidos. Elas tem alvos resolvidos, mas o objeto-fonte do ThingType nao foi atribuido por containment estrito. Separar estado do alvo de estado da origem evita inflar o numero de objetos KIDX desconhecidos.

## Reconfirmacao do Item 100

O grupo do Item 100 tem 16 referencias low-KIDX consecutivas, KIDX 1 a 16, com A=B=0. KIDX 1 e KIDX 3..16 resolvem para indices de objeto correspondentes; KIDX 2 e a unica falha de resolucao de alvo em todo o conjunto low-KIDX. Os grupos dos Items 101, 103, 104, 106, 107 e 108 tambem tem referencias low-KIDX e todos os seus alvos resolvem.

Isso confirma que KIDX 2 e uma anomalia isolada na tabela de alvos usada pelo exportador, nao uma falha geral para o intervalo inicial de KIDX. Nao demonstra como o binario resolve o ponteiro em runtime, nem se o indice 2 e um objeto valido com uma entrada de ponteiro malformada.

## Mistura dos namespaces

Entre 3.080 grupos que possuem referencias:
- 1.218 sao low-only;
- 1.840 sao high-only;
- 22 sao mixed.

A e B variam amplamente no namespace high-Spr-parent. No namespace low-KDAT-object, A e B tambem variam: A=0,B=0 ocorre 1.104 vezes, mas ha combinacoes com valores maiores. Portanto, nao assumir que A e B sao sempre zero nem que seu significado e coordenada/camada sem evidencia adicional.

## Topologia do grafo: limite de interpretacao

O grafo e construido apenas com referencias low-KIDX cujo objeto-fonte foi atribuido por containment estrito e cujo alvo foi resolvido. Ausencia de ciclos neste subgrafo nao prova ausencia de ciclos no universo completo: 1.622 referencias nao tem origem mapeada e ficam fora das arestas. Tambem nao prova que a referencia represente composicao visual, heranca ou concatenacao de sprites.

Nao achatar arestas low-KIDX em referencias SPR nem criar ThingTypes DAT com base apenas neste grafo. O parser, os segmentos e o renderer podem usar semanticas diferentes.

## Conclusao e proximo passo

A pendencia de maior valor permanece KIDX 2. A tabela de resolucao identifica o alvo como indice 2, mas o ponteiro bruto ja auditado decodifica para offset 4, dentro do cabecalho KDAT. O grafo atual nao explica essa discrepancia.

Proximo passo: rastrear o caminho de lookup runtime para a chave 2 e comparar com chaves vizinhas 1 e 3, capturando o indice de cache, o resultado de cache, o fallback, o offset efetivamente passado ao seek e o objeto leitor. Manter ThingType ID, KDAT record ordinal, KIDX object index e server Item ID como namespaces distintos.

Nenhum arquivo de producao SPR/DAT foi alterado.
