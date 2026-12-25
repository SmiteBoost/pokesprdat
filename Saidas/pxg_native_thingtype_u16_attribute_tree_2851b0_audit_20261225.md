# Auditoria da rotina 0x2851B0: arvore de atributos por ThingType

Data: 2026-12-25

## Resultado

A rotina nativa x64 em RVA `0x2851B0` nao deve ser tratada como prova de populacao da tabela global de skip sizes do DAT. O disassembly do workflow `51722120335` mostra que ela constroi uma arvore ordenada no objeto recebido em RCX, no offset `+0x208), e que os dois callsites identificados pertencem aos caminhos `loadDat` e `loadDatExtra`.

## Evidencias estaticas

### Corpo da rotina

- Entrada: RCX e preservado em R12; RDX e preservado em R14.
- A rotina limpa a arvore anterior usando o ponteiro em `[RCX+0x210]`, inicializa a arvore em `RCX+0x208`, define o sentinel em `+0x218/+0x220` e zera a contagem em `+0x228`.
- O primeiro valor lido vem de `[R14]` via helper `0x470070`; o retorno AX e usado como quantidade de entradas.
- Em cada iteracao, o helper `0x470070` e chamado duas vezes: o primeiro U16 e guardado em BX (chave), o segundo em R15D (valor).
- O no alocado tem tamanho `0x28`; a chave U16 e gravada em `node+0x20`, e o valor U16 em `node+0x22`.
- A insercao usa `0xEE1500` com o header da arvore recebido em R9, e incrementa a contagem em `object+0x228`.

### Callsite em loadDat

- RVA `0x28ABA1`, dentro de `loadDat` (funcao iniciada em `0x28A7B0`).
- Imediatamente antes da chamada: `RDX=R15`, `RCX=R13`.
- No inicio de `loadDat`, R13 recebe o RCX original e e usado ao longo da rotina como o objeto cujo estado esta sendo carregado.
- Logo depois da chamada, o codigo continua lendo/preenchendo campos desse mesmo objeto em R13.

### Callsite em loadDatExtra

- RVA `0x287754`, dentro de `loadDatExtra` (funcao iniciada em `0x287470`).
- Imediatamente antes da chamada: `RDX=[RSP+0xB8]`, `RCX=[RSP+0x410]`.
- O valor de RCX e o objeto temporario/ThingType que o caminho extra acabou de preparar; o codigo continua usando esse objeto apos a chamada.

## Interpretacao

A combinacao dos dois callsites com o corpo da funcao sustenta que `0x2851B0` parseia pares U16 chave/valor e os armazena numa arvore anexada ao objeto carregado. O fato de a estrutura usar header em `+0x208`, count em `+0x228`, nos de `0x28` bytes e chave/valor U16 nao basta para identifica-la como a tabela global de skip sizes.

A hipotese de que a funcao seja o writer global fica **rejeitada para estes callsites**. Nao foi provado que os pares U16 sejam skip sizes; eles podem representar atributos/flags serializados por ThingType. A semantica exata das chaves e valores continua pendente.

## Proximos passos

1. Manter `0x2851B0` classificada como parser de arvore U16 por objeto, nao como writer global.
2. Continuar a busca pela arvore global observando quem passa o header global real a `0xEE1500` ou quem grava `g_things+0x208/+0x210`.
3. Inspecionar os chamadores de `0x21EC30` e `0x21ECF0` com contexto suficiente para resolver RCX e os campos inicializados nos nos; nao assumir que layouts semelhantes implicam a mesma tabela.
4. Nao derivar skip sizes nem modificar DAT/SPR de producao a partir desta rotina.

## Reproducao e limites

- Workflow: [PXG native PE loader xrefs 51722120335](https://github.com/SmiteBoost/pokesprdat/actions/runs/51722120335)
- Artifact: `17823514371` (`pxg-native-pe-loader-xrefs`)
- Disassembly: `pxg_gthings_tree_helpers_20261225/gthings_tree_helpers.md`
- Funcoes relevantes: `0x2851B0`, `0x28A7B0`, `0x287470`.
- A validacao e estatica, baseada no disassembly x64 do binario analisado. Nao substitui captura runtime nem atribui semantica final aos pares U16.
- Nenhum arquivo de producao SPR/DAT foi alterado.
