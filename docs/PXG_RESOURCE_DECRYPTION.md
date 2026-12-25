# Descriptografar recursos do cliente PXG

## Para que serve

O processador recebe a pasta original do cliente PokeXGames e prepara uma copia descriptografada dos recursos usados pelo fluxo de engenharia reversa do repositorio.

Ele trabalha com os formatos PXG ja investigados no projeto:

- `things.kdat` e `things.kidx`: transformacao PXG Salsa20/8 por nome de recurso, seguida de validacao do envelope de tamanho e Adler-32.
- `thingsN.spr`: o prefixo inicial de 4 bytes e preservado como campo opaco; os registros sao percorridos pelos tamanhos ate EOF. Cada registro tem cabecalho `<HHI` em little-endian: `width = stored_width XOR 0xFACE`, `height = stored_height XOR 0xFACE` e `compressed_size = stored_size XOR 0xBABACA11`. O payload e transformado com Salsa20/8 usando a chave/nonce recuperada da captura nativa; a saida deve passar por ZLIB e produzir exatamente `width * height * 4` bytes RGBA.

O transformador Salsa20/8 usa um acelerador C opcional (`pxg_salsa20_8_fast.py`). Na primeira execucao, ele tenta compilar o helper nativo e guarda a biblioteca no diretorio temporario do sistema. No Windows, procura o Visual Studio C++ Build Tools por `vswhere`; em Linux/macOS, procura `cc`, `gcc` ou `clang`. Se nao houver compilador ou a compilacao falhar, usa automaticamente a implementacao Python original, sem mudar o resultado. A variavel `PXG_DISABLE_NATIVE_SALSA=1` força o fallback Python.

O programa nao altera os arquivos originais. A saida e criada em uma pasta nova. Se um arquivo ja estiver descriptografado e passar na validacao, ele e preservado; caso contrario, a transformacao e aplicada e validada.

## Como abrir no Windows

1. Atualize/baixe o repositorio `SmiteBoost/pokesprdat`.
2. Instale Python 3.10 ou superior. O Tkinter deve estar habilitado na instalacao.
3. Dê dois cliques em `ABRIR_PXG_DESCRIPTOGRAFAR.bat`.
4. Clique em **Selecionar pasta...** e escolha a raiz do cliente PXG ou diretamente a pasta `assets/things`.
5. Confirme a pasta de saida e clique em **DESCRIPTOGRAFAR KDAT / KIDX / SPR**.

O programa encontra a pasta que contem, no mesmo diretorio, `things.kdat`, `things.kidx` e pelo menos um arquivo `thingsN.spr`. Se encontrar mais de uma pasta candidata, pede para selecionar a pasta correta em vez de escolher silenciosamente.

## Linha de comando

Na raiz do repositorio:

```powershell
py pxg_decrypt_client_folder.py "C:\\Games\\PokeXGames"
```

Para definir uma pasta de saida especifica:

```powershell
py pxg_decrypt_client_folder.py "C:\\Games\\PokeXGames" --output "Saidas\\pxg_resource_decrypt_runs\\cliente_teste"
```

Sem `--output`, o programa cria uma pasta com timestamp em `Saidas/pxg_resource_decrypt_runs/`.

## Estrutura de saida

Cada execucao e autocontida e tem o layout que os scripts do repositorio esperam quando recebem a raiz da execucao com `--root`:

```text
<execucao>/
  pxg_decryption_manifest.json
  Saidas/
    pxg_kdat_decrypted/
      things.kdat
      things.kidx
    pxg_sprite_decrypted/
      things0_decrypted.spr
      things0_report.csv
      things1_decrypted.spr
      things1_report.csv
      ...
```

O manifesto registra hashes SHA-256, tamanhos, layout SPR identificado, contagem de registros e validacoes de cada arquivo. Os SPRs permanecem divididos em shards; cada relatorio CSV contem os offsets e as dimensoes de cada registro.

O parser preserva os quatro bytes iniciais do shard como prefixo opaco e percorre os registros a partir do offset `0x4` ate EOF. Nao presume que o prefixo seja um contador; a quantidade de registros e obtida pela cadeia de cabecalhos/tamanhos. Os campos de cada cabecalho sao decodificados com as mascaras XOR documentadas acima, e cada payload e validado por Salsa20/8, ZLIB e tamanho RGBA exato.

## Usar com os analisadores existentes

A pasta `<execucao>` pode ser usada como raiz para ferramentas que aceitam `--root`, por exemplo:

```powershell
py pxg_audit_spr_reports.py --root "Saidas\\pxg_resource_decrypt_runs\\cliente_teste"
```

Para analisadores de KDAT que aceitam `--kdat`, passe o caminho descriptografado explicitamente:

```powershell
py pxg_analyze_thingtype_parser_capture.py --kdat "Saidas\\pxg_resource_decrypt_runs\\cliente_teste\\Saidas\\pxg_kdat_decrypted\\things.kdat"
```

## Limite importante: KDAT nao e o DAT final do Tibia

`things.kdat` e `things.kidx` descriptografados ainda sao recursos PXG. Eles nao sao automaticamente convertidos em um `things.dat` padrao do Tibia/Redemption. Da mesma forma, `thingsN_decrypted.spr` sao shards PXG descriptografados, nao o `things.spr` final combinado do Redemption 10.98.

Depois da descriptografia, continuam necessarias as etapas ja existentes no repositorio: reconstruir ThingTypes/atributos, resolver KIDX e referencias de frames, construir o mapa contiguo de IDs SPR, e usar os builders/writers Redemption. O par final so deve ser declarado pronto depois de passar pelas validacoes e abrir no cliente-alvo.

## Seguranca e integridade

- Os arquivos originais nunca sao modificados.
- A pasta de saida existente e nao vazia nunca e sobrescrita.
- A execucao e gravada primeiro numa pasta temporaria e publicada como um conjunto apenas depois de todas as validacoes passarem.
- O programa limita dimensoes, tamanhos de payload e tamanho descomprimido por registro.
- Os arquivos de saida ficam em `Saidas/pxg_resource_decrypt_runs/`, ignorados pelo Git para evitar commits acidentais de milhares de arquivos ou gigabytes de dados locais.
- Nenhuma chave/algoritmo PKMD AES-GCM ou OTP de outro cliente e aplicado ao PXG. O fluxo usa exclusivamente as rotinas PXG do `pxg_salsa20_8.py`.

## Evidencia e escopo da validacao

A transformacao generica, a chave derivada do nome, o envelope tamanho/Adler-32 e a transformacao Salsa20/8 por sprite estao documentados em `pxg_salsa20_8.py` e nas auditorias de captura nativa ja presentes em `Saidas/`. Esta primeira integracao tem testes automatizados com arquivos sinteticos e validacao integral de cada registro no momento da execucao.

O CI do repositorio executa a ferramenta sobre os recursos originais versionados e compara os KDAT/KIDX e os 45 SPR resultantes byte a byte com as saidas de referencia ja preservadas. Uma instalacao local diferente ainda deve ser testada separadamente; qualquer registro invalido interrompe a execucao, sem publicar uma saida parcial.

## Real-data validation

GitHub Actions run [#51847010857](https://github.com/SmiteBoost/pokesprdat/actions/runs/51847010857) completed successfully against the committed PXG client resources:
- 2 generic resources: `things.kdat` and `things.kidx`.
- 45 SPR shards.
- 294,858 sprite records transformed and validated.
- All 47 outputs matched the repository's previously saved decrypted references byte-for-byte.

The run's manifest and per-shard reports are available as the [CI artifact](https://github.com/SmiteBoost/pokesprdat/actions/runs/51847010857/artifacts/17872622034).

This confirms the decryptor reproduces the existing PXG-native outputs. It does not convert the KDAT stream into a standard Tibia `things.dat` or merge the PXG SPR shards into the final Redemption `things.spr`; the project's native ThingType/KIDX reconstruction and builders still perform that next stage.
