# Auditoria da rotina 0x2851B0: parser da arvore U16 do gerenciador DAT

Data: 2026-12-25

## Resultado corrigido

A rotina nativa x64 em RVA `0x2851B0` e chamada pelos caminhos `loadDat` e `loadDatExtra` com o objeto gerenciador de dados como primeiro argumento. Ela reinicializa uma arvore ordenada em `manager+0x208` e consome pares U16 de um fluxo de leitura. Isso a torna um **forte candidato ao parser/writer da tabela global de atributos ou skip sizes**.

A conclusao anterior deste arquivo, que classificava a arvore como pertencente a um ThingType individual, estava incorreta. A revisao dos corpos dos loaders mostra que seus receivers sao o gerenciador: `loadDat` percorre os arrays de categorias do proprio receiver depois da chamada; `loadDatExtra` salva o RCX original como contexto do gerenciador e continua usando seus campos/arrays depois da chamada.

Ainda nao esta provado que cada par U16 seja exatamente (attribute id, skip size). A estrutura e o caminho de carregamento sao fortes, mas a semantica precisa ser validada com os bytes reais do fluxo e com a tabela de atributos conhecida.

## Evidencias estaticas

### Corpo da rotina 0x2851B0

- Entrada: RCX e preservado em R12 (gerenciador); RDX e preservado em R14 (contexto/reader).
- A rotina libera a arvore anterior por `[R12+0x210]`, inicializa o header em `R12+0x208`, define sentinel em `+0x218/+0x220` e zera a contagem em `+0x228`.
- O primeiro valor lido vem de `[R14]` via helper `0x470070`; o retorno AX e usado como quantidade de entradas.
- Em cada iteracao, `0x470070` e chamado duas vezes: primeiro U16 em BX, depois U16 em R15D.
- O no tem tamanho `0x28`; a chave U16 e gravada em `node+0x20` e o segundo U16 em `node+0x22`.
- A insercao usa `0xEE1500` com o header da arvore em R9 e incrementa `manager+0x228`.

### Callsite em loadDat

- RVA `0x28ABA1`, dentro de `loadDat` (funcao iniciada em `0x28A7B0`).
- Imediatamente antes da chamada: `RDX=R15`, `RCX=R13`.
- No inicio de `loadDat`, R13 recebe o RCX original e permanece como receiver do loader.
- O loader inicializa campos do receiver em `+0x1EC`, `+0x1F4`, `+0x1F8`, `+0x208..+0x228`, e depois da chamada percorre os arrays do gerenciador em `+0x60`, `+0xC0` e `+0x140`. Isso e contexto de manager, nao de um ThingType individual.
- O caminho tambem abre/parseia o recurso DAT; o fluxo de leitura e passado para `0x2851B0`.

### Callsite em loadDatExtra

- RVA `0x287754`, dentro de `loadDatExtra` (funcao iniciada em `0x287470`).
- No inicio, o RCX original e salvo em `[RSP+0x410]`; esse mesmo valor e passado de volta como RCX em `0x28774C`.
- O loader consulta e modifica campos do receiver em `+0x180`, `+0x1B0), `+0x60` e continua a usar seus arrays/campos depois da chamada.
- Imediatamente antes da chamada: `RDX=[RSP+0xB8]`, `RCX=[RSP+0x410]`.
- Portanto, este segundo callsite tambem aponta para o gerenciador de dados, no caminho extra.

## Ligacao com o parser de atributos ThingType

O mesmo artifact contem o corpo de `0x28ECD0`, o parser de atributos de ThingType:

- Em `0x28EDA0..0x28EDA8`, o parser le um U16 do fluxo por `0x470070`; esse valor e o ID do atributo em BP.
- IDs ate `0xB8` (184) seguem uma jump table de handlers fixos.
- Para IDs acima de `0xB8`, o parser carrega o gerenciador global e pesquisa a chave BP na arvore `manager+0x208/+0x210`.
- Quando encontra a chave, o fluxo em `0x29114F` le o U16 de `node+0x22` e em `0x291164` chama `0x46FF70` com RCX=reader e RDX=esse valor.
- Assim, a arvore construida por `0x2851B0` e efetivamente consultada pelo parser para atributos acima do limite dos handlers fixos; o valor armazenado e passado a uma rotina de leitura do stream. Isso e evidencia direta de uma tabela global de tratamento/skip para atributos estendidos.
- `0x46FF70` confirma a semantica: recebe RCX=reader e RDX=quantidade de bytes; no caminho de buffer, le o cursor em `[reader+0x48]`, calcula cursor+RDX e transfere para `0x46FEE0` para avancar o reader. No caminho alternativo, chama `0x7DE8E4` e retorna ao mesmo fluxo de atualizacao. Portanto `node+0x22` e o skip size em bytes.

## Interpretacao e grau de confianca

- **Confirmado estaticamente:** a rotina reconstrui uma arvore U16 chave/valor no objeto receiver usado por `loadDat` e `loadDatExtra`.
- **Semantica confirmada estaticamente:** a arvore global mapeia attribute ID U16 para skip size U16 em bytes. O parser consulta a arvore para IDs acima de 0xB8 e passa o valor de `node+0x22` para `0x46FF70`, que avanca o reader por esse numero de bytes.
- **Ainda nao confirmado:** qual campo do par representa attribute id e qual representa skip size; se os valores sao usados para pular payload de atributos; e se a tabela e compartilhada entre DAT principal e extra-DAT.
- Nao classificar mais `0x2851B0` como arvore por ThingType individual. Essa classificacao foi supersedida por esta correcao.
- Nao usar valores inventados nem alterar o writer/arquivos de producao ate validar a tabela.

## Proximos passos

1. Disassemblar `0x46FF70` e confirmar precisamente como o segundo argumento altera o cursor do reader.
2. Capturar ou recuperar o fluxo/bytes consumidos por `0x2851B0` durante `loadDat` e `loadDatExtra`; registrar quantidade, pares U16 e origem.
3. Encontrar os leitores dessa arvore (header `manager+0x208`, sentinel `+0x210), e confirmar se o valor `node+0x22` e usado como comprimento/skip.
4. So entao exportar a tabela global validada e conectar ao DAT writer.

## Reproducao e limites

- Workflow: [PXG native PE loader xrefs 51722120335](https://github.com/SmiteBoost/pokesprdat/actions/runs/51722120335)
- Artifact loader/tree: `17823514371` (`pxg-native-pe-loader-xrefs`, workflow `51722120335`).
- Artifact de xrefs skip-map: `17865004254` (`pxg-native-pe-loader-xrefs`, workflow `51829011237`), que inclui o corpo de `0x46FF70`.
- Disassembly: `pxg_gthings_tree_helpers_20261225/gthings_tree_helpers.md` e `pxg_native_attribute_skip_map_xrefs_20261224/native_attribute_skip_map_xrefs.md`
- Funcoes relevantes: `0x2851B0`, `0x28A7B0`, `0x287470`.
- Validacao estatica baseada no disassembly x64; nao substitui captura runtime nem prova a semantica final dos pares U16.
- Nenhum arquivo de producao SPR/DAT foi alterado.
