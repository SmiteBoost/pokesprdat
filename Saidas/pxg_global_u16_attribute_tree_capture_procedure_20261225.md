# Captura da arvore U16 global carregada por loadDat/loadDatExtra

Data: 2026-12-25

## Objetivo

Capturar, em runtime, a quantidade e os pares U16 consumidos pela rotina nativa `0x2851B0`, chamada pelos caminhos `loadDat` e `loadDatExtra`. O objetivo e verificar se a arvore em `manager+0x208` contem pares (attribute id, skip size) e determinar a semantica do segundo U16.

O probe e read-only: nao altera memoria do processo, arquivos DAT/SPR ou a arvore nativa.

## Preferido: capturar desde a inicializacao

Execute no PowerShell a partir da raiz do repositorio:

```powershell
py .\pxg_capture_global_u16_attribute_tree.py --spawn-path "C:\Users\iago_\AppData\Local\Programs\PokeXGames\pxgme.exe" --duration 180 --max-captures 20 --output "Saidas\pxg_global_u16_tree_capture_20261225.jsonl"
```

O modo `--spawn-path` inicia `pxgme.exe` suspenso, instala os hooks, e so entao retoma o processo. Isso evita perder a chamada inicial de `loadDat`. Se o executavel depender de argumentos/launcher e nao iniciar diretamente, use o modo attach abaixo.

## Alternativa: anexar ao processo ja aberto

```powershell
py .\pxg_capture_global_u16_attribute_tree.py --process pxgme.exe --duration 180 --max-captures 20 --output "Saidas\pxg_global_u16_tree_attach_20261225.jsonl"
```

No modo attach, a captura so ocorre quando `loadDat` ou `loadDatExtra` for chamado novamente durante a janela. Se nada for recarregado, o log nao tera eventos `global_u16_tree_capture`.

## O que o probe valida

- Assinaturas do binario em `0x2851B0`, `0x470070` e nos dois callsites dos loaders. Se o build nao corresponder, o probe encerra sem instalar hooks.
- Identifica se a chamada veio de `loadDat` ou `loadDatExtra` pelo return address.
- Intercepta as leituras U16 feitas por `0x470070` dentro de `0x2851B0`.
- Registra cursor antes/depois, valor retornado, valor bruto do buffer quando legivel, quantidade declarada e pares ordenados.
- Registra a contagem da arvore em `manager+0x228` depois do retorno.
- `read_sequence_complete=true` significa que o numero de leituras observadas corresponde a `1 + 2 * declared_entry_count`, sem divergencia entre valor lido e buffer direto quando este estava acessivel. Ainda nao prova a semantica dos campos.

## Interpretacao

Para cada evento `global_u16_tree_capture`, o primeiro U16 e a quantidade N; os U16 seguintes sao interpretados provisoriamente como N pares `key_u16/value_u16`. Nao assumir ainda que `key_u16` seja ID de atributo ou que `value_u16` seja skip size ate comparar com enums e com os leitores da arvore.

## Resultado esperado

O arquivo JSONL deve conter um evento `ready` e um ou mais eventos `global_u16_tree_capture`. Envie o JSONL completo, mesmo que contenha apenas captura parcial ou evento `fatal`; esses resultados tambem ajudam a diagnosticar o hook. Se o arquivo for grande, compacte-o em ZIP antes de anexar.

Self-test local: `py pxg_capture_global_u16_attribute_tree.py --self-test`.
