# Atribuicao da string Stones ao intervalo parser do Item ThingType 107

Data: 2026-12-25

## Objetivo

Esclarecer a origem da string `Stones` encontrada no registro fisico KDAT ordinal 2 e evitar que ela seja associada incorretamente ao low-KIDX object index 2.

## Evidencia binaria

Arquivo analisado: `Saidas/pxg_kdat_decrypted/things.kdat`

- SHA/blob do arquivo no GitHub: `772c930607e18394032e98eec0dec4694e7e2de4`.
- O arquivo decodificado tem 5.702.099 bytes.
- O registro fisico KDAT ordinal 2 ocupa `[235, 1131)`, tamanho 896 bytes.
- O crosswalk do parser atribui a sequencia 8, categoria Item, ThingType ID 107 ao intervalo `[919, 1012)`, tamanho 93 bytes.
- Busca literal nos bytes originais encontra `Stones` exatamente no offset absoluto 931, dentro do intervalo do Item 107.
- Os sete bytes imediatamente anteriores sao `11 00 90 00 1a 00 06 00`; os dois bytes imediatamente anteriores ao texto sao `06 00`, seguidos pelos bytes ASCII `53 74 6f 6e 65 73` e terminador `00`.
- O intervalo completo do Item 107, convertido para ASCII com bytes nao imprimiveis como ponto, e:
  `.......:...................Stones.........................................................@..`

## Conclusao

A string `Stones` nao e apenas uma string solta atribuida ao registro fisico KDAT ordinal 2: ela esta localizada dentro do intervalo de parser do Item ThingType 107. Isso fornece uma atribuicao de proveniencia mais precisa para esse texto.

Isso **nao** identifica o low-KIDX object index 2 como `Stones`. O indice do registro fisico KDAT e o indice do objeto KIDX sao namespaces distintos. O ponteiro KIDX 2 continua com offset decodificado 4, sem segmento fisico resolvido; esta auditoria nao altera essa conclusao.

## Reproducao

1. Ler `Saidas/pxg_parser_capture_attempt2_kdat_thingtype_crosswalk_20261223.csv`.
2. Filtrar `thingtype_category=Item` e `thingtype_id=107`: sequencia 8, offsets 919–1012.
3. Procurar os bytes ASCII `Stones` no arquivo binario `Saidas/pxg_kdat_decrypted/things.kdat`.
4. Confirmar o offset absoluto 946 e que `919 <= 931 < 1012`.

Nenhum arquivo de producao SPR/DAT foi alterado.
