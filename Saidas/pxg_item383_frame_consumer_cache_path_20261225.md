# Item 383: native frame consumer caller and KIDX cache path (2026-12-25)

## Inputs and reproducibility

Source artifact: GitHub Actions artifact `pxg-native-pe-loader-xrefs`, artifact ID `17826424858`, workflow run `51730234624`, head commit `a7d6ea2b82b133a26901aabadc907b0b9049c985`.

The workflow completed successfully. The artifact contains the PE64 and PE32 reports. The PE64 report has 9 direct CALL sites to frame consumer RVA `0x28DC40`; the PE32 caller file is empty (4 bytes, JSON empty list). The scanner's direct-caller routine explicitly returns an empty list for non-64-bit images, so this is not evidence that the 32-bit executable has no callers.

## Direct callers of 0x28DC40

| Call site | Containing function | Count |
|---|---:|---:|
| `0x0CC3EC` | `0x0CBCE0` | 1 |
| `0x25CC21`, `0x25CF28` | `0x25C9A0` | 2 |
| `0x25ED86`, `0x25EF1C`, `0x25F376`, `0x25F41B`, `0x25F4B0`, `0x25F545` | `0x25E900` | 6 |

The three containing functions are distinct caller contexts. The 8 calls in `0x25C9A0` and `0x25E900` form repeated frame/image requests with varying arguments; this is consistent with rendering/composition work, but without symbols or a runtime trace their exact C++ class and UI meaning remain unidentified.

## Consumer-to-resolver call contract

The consumer function report for `0x28DC40` shows two direct calls to resolver/cache function `0x29D2F0`, at `0x28DD61` and `0x28DFB5`.

At the first call site, the setup is:

- `RCX = &local_output` (temporary output object at `[rsp+0x60]`).
- `RDX = qword ptr [RIP + 0xEEAC2C]` (global cache/manager pointer passed to the resolver).
- `R8D = dword ptr [r15]` (the first U32 of the selected frame-reference record; KIDX in the observed frame tuple layout).
- `[rsp+0x20] = dword ptr [r14+0x20]` (ThingType ID field).
- `[rsp+0x28] = ECX` (category/index value prepared by the consumer).
- `R9 = qword ptr [r14+0xA0]` (additional per-ThingType pointer; semantic identity not yet established).

At the second call site, the setup is:

- `RCX = &local_output` (temporary output object at `[rsp+0x80]`).
- `RDX = qword ptr [RIP + 0xEEA9D2]` (another global pointer operand; likely same manager role, but equivalence must be checked from relocated addresses/runtime state).
- `R8D = dword ptr [r13]` (KIDX from a frame record selected through the frame vector at `[r14+0xB0]`).
- `[rsp+0x20] = dword ptr [r14+0x20]` (ThingType ID).
- `[rsp+0x28] = zero-extended byte ptr [r14+0x1C]` (the object's category byte).
- `R9 = qword ptr [r14+0xA0]` (same additional pointer field).

These call sites establish that the native consumer passes the frame record's KIDX, ThingType ID, category, and an additional object pointer into `0x29D2F0`. This is static call-setup evidence; it is not a runtime observation for Item 383. The first call's category value is sourced from a prepared register, so its exact value path should be traced before assuming it is identical to the second call's direct category-byte load.

## KIDX cache lookup behavior at 0x29D2F0

The resolver function is 1,458 bytes (`0x29D2F0–0x29D8B2`). Its disassembly shows:

1. It receives an output pointer in `RCX`, a cache-manager-like object in `RDX`, and a 32-bit lookup key in `R8D`.
2. It reads two additional stack arguments at `[rsp+0x2E0]` and `[rsp+0x2E8]`, and uses the latter as an index to a fixed-stride (56-byte) manager entry.
3. It selects a bucket using unsigned division of the 32-bit key by the entry's bucket count, then follows a linked collision chain and compares each node's U32 key at node offset `+8`.
4. On a hit, it retrieves the cached object and selects an element from its stored vector using the key-derived index path.
5. On a miss/invalid entry, it calls `0x29C9F0` with the manager entry, key, and additional arguments. The fallback/build path is therefore distinct from the direct cache-hit path.
6. The output object is set to null on an early disabled/invalid path; otherwise it is populated from the cached or built object.

The hash-table interpretation is strongly supported by the bucket modulo, bucket-head array, linked-node traversal, and key comparison. The exact semantic meaning of the two extra stack arguments and whether the key is always a KIDX (rather than another 32-bit selector in every caller) still needs a focused argument-flow audit.

## Consequence for the Item 383 investigation

The live Item 383 snapshot already proved its 18 ordered frame records:
- even indexes: KIDX 171 through 179, A=0, B=0;
- odd indexes: KIDX 200950, A=0, B=1.

The new static path identifies a plausible complete route:
`Item ThingType frame record -> 0x28DC40 -> 0x29D2F0 cache lookup -> 0x29C9F0 fallback/build on miss`.

This is a major narrowing of the next runtime experiment, but it does **not** prove any of the ten Item 383 KIDX values were resolved. The previous live capture had no resolver event for those values.

## Next steps

1. Trace the argument source for `[rsp+0x2E0]` and `[rsp+0x2E8]` at both consumer call sites and label the manager's category/type indexing only when proven.
2. Disassemble and audit `0x29C9F0` around its inputs, especially how it consumes the KIDX and the additional ThingType pointer.
3. Identify the normal game action that routes an Item-category ThingType through one of the three caller functions (`0x0CBCE0`, `0x25C9A0`, `0x25E900`). Do not assume these are all UI item paths.
4. Add/retain runtime correlation for `0x28DC40` and `0x29D2F0`; acceptance remains observation of the ten exact Item 383 KIDX values in category 0 / ThingType 383 context.
5. Do not manually invoke either native function until the complete argument and object-lifetime contract is known.

No production DAT/SPR output or crosswalk was modified by this analysis.


## Additional fallback-path evidence: native stream reader primitives

The `0x29C9F0` fallback's called helpers were also inspected:

- `0x470070` reads a U16 from the reader. In buffered mode it reads at cursor `+0x48`, advances by 2, and uses buffer size `+0x50` / data pointer `+0x58`; otherwise it delegates to the underlying stream reader.
- `0x470130` has the same behavior for a U32 and advances by 4.
- `0x46FCA0` is a counted byte-read/copy routine over the same reader state; it updates the cursor and handles the unbuffered stream path.
- The fallback calls `0x470070` twice, XORs each U16 with `0xFACE`, then calls `0x470130` and XORs the U32 with `0xBABACA11`. The transformed U32 is range-checked against `0xFFFFFF` and compared with a global cached/index value before the path proceeds.
- `0x8093B0` is a small wrapper around `0x809240`; its higher-level decoding/compression semantics have not yet been established, so it is not labeled as a decompressor here.

This confirms that the cache-miss fallback can consult a native stream reader and consume an encoded header/metadata sequence, rather than being only an in-memory hash lookup. A separate branch is taken when the reader pointer is null and consults vector/table data through the manager entry. The precise relationship between the KIDX argument, encoded U32, and physical SPR record offset is still unresolved; no offset formula should be assumed from this disassembly alone.


## Fallback record layout: decoded dimensions and payload length (static inference)

The control/data flow inside `0x29C9F0` gives a more specific interpretation of the stream path:

1. Two U16 values are read through `0x470070`; each is XORed with `0xFACE`. They are retained in `r15d` and `esi`, multiplied, and later multiplied by 4 to produce the expected output byte count. This is consistent with width and height, although the exact field order should be confirmed against a runtime record.
2. A U32 is read through `0x470130` and XORed with `0xBABACA11`. The decoded value is checked against `0xFFFFFF` and compared with global cached/index state.
3. The decoded U32 is passed as the byte count to `0x46FCA0` with a single iteration, which reads that many bytes from the native reader into the selected destination buffer.
4. The code computes `U16_A * U16_B * 4` and passes that expected output size, the compressed/input buffer, and destination object to `0x8093B0`. Success is tested before the resulting object is returned to the cache lookup caller.

This is strong evidence for a per-image stream record containing two obfuscated 16-bit dimensions, an obfuscated 32-bit encoded-payload length, and a payload consumed by a decoder/helper. The labels width/height and encoded payload length are still static interpretations, not yet matched against an observed record. The decoder's exact codec and the KIDX-to-record/offset mapping remain unknown. In particular, the decoded U32 is used as a read length in this path; it must not be mistaken for a physical SPR offset.


## Runtime instrumentation correction: per-callsite frame register (2026-12-25)

A review of the consumer disassembly against the Frida callsite hook found a register-selection bug in `pxg_capture_thingtypes_getter.py`:

- At resolver callsite `0x28DD61`, the selected frame record pointer is in `R15` (`mov r15, [r8 + rax*4]` before the call).
- At resolver callsite `0x28DFB5`, the selected frame record pointer is in `R13` (`lea r13, [rax + rdx*4]`; the KIDX is loaded from `[r13]`).
- The old hook passed `R15` for both callsites to `inspectResolverContext`. That could make context attribution invalid or associate the wrong frame record for calls through the second path.

The hook now selects `R15` for `0x28DD61` and `R13` for `0x28DFB5`, and records the selected register name as `frame_register`. Changes: `0524115412d6463e0d8ad3f7cd2a9e5f61e397ff` and explicit Frida register selection refinement `6276b452fc109499f995e1e38aabd996babf31bd`.

This is a correction to the runtime context instrumentation, not evidence that Item 383 has now resolved. The broad capture still contains zero target KIDX values. CI for the corrected capture script is running: Python syntax/self-tests `51733263067`; native PE checks `51733263109`. Re-capture after both report success, then re-run the Item 383 offset analyzer. No production DAT/SPR output changed.


## Parent caller tracing added (2026-12-25)

Because the corrected runtime capture still exercised 226 Item ThingTypes but not Item 383, the next static step is to move one level above the three known direct callers of `0x28DC40`:

- `0x0CBCE0`
- `0x25C9A0`
- `0x25E900`

The native PE scanner now exports disassembly for each parent function and enumerates its direct callers into separate JSON reports. This is intended to reveal the higher-level render/composition path and help identify an ordinary client action that can naturally request Item 383. Scanner change: `ef333ad88c843e0349caef7b90cae2431f8d1f00`.

The native PE workflow is path-triggered by this scanner file; verify the new workflow run and inspect its artifacts before drawing conclusions. This is static caller tracing only. No claim is made yet about the exact C++ class/UI role of any caller, and no production DAT/SPR data changed.


## Parent-caller scan artifact packaging correction (2026-12-25)

The native PE scan run 51734488932 completed successfully and produced artifact 17829170993 (15,239,428 bytes). Inspection showed that the uploaded ZIP did not contain the three newly generated parent-function disassemblies or their caller lists. This was not a scanner failure: .github/workflows/pxg-native-pe-xrefs.yml uses an explicit upload-artifact allowlist, and the new filenames had not been added to it.

The workflow allowlist has now been amended to include:
- thingtype_frame_consumer_parent_*.json
- thingtype_frame_consumer_parent_callers_*.json

Workflow change commit: f2f1043e1291a227561695da0d367aca2dcfc748. The previous artifact therefore cannot answer the parent-caller question; re-run the native PE workflow and inspect the replacement artifact before drawing conclusions. No new Item 383 mapping or production DAT/SPR evidence was obtained from this scan. No production data changed.


## Parent-caller scan result (2026-12-25)

The corrected native PE workflow completed successfully: [run 51735697934](https://github.com/SmiteBoost/pokesprdat/actions/runs/51735697934), artifact `17829009200` (15,345,249 bytes), head `f2f1043e1291a227561695da0d367aca2dcfc748`. The ZIP now contains all three parent-function disassemblies and all three caller-list reports; the earlier omission was fixed.

### Direct callers one level above the consumer callers

- Parent `0x0CBCE0`: zero direct callers found in the PE64 scan. This is only a direct-call result; indirect/vtable dispatch and callers outside scanner coverage remain possible.
- Parent `0x25C9A0`: three call sites, all from the same function `0x25E900` (`0x25ED3F`, `0x25EE9C`, `0x25EF9F`). Thus the repeated consumer calls in `0x25C9A0` are nested under one higher-level routine, rather than three separate UI entry points.
- Parent `0x25E900`: four call sites from two unique functions:
  - `0x25FB50–0x25FD74`, calling at `0x25FC8D` and `0x25FCF3`;
  - `0x25FD80–0x261065`, calling at `0x26082E` and `0x260FAF`.

The second caller (`0x25FD80`) is substantially larger (4,837 bytes) and contains two calls to `0x25E900`, plus a call to `0x25FB50` at `0x2601CE`. This gives a concrete nested chain to inspect next: `0x25FD80 -> 0x25FB50 / 0x25E900 -> 0x25C9A0 -> 0x28DC40 -> 0x29D2F0`. This is a static call graph, not proof of the UI meaning or that Item 383 is passed through it.

The PE32 parent-caller JSON reports are empty because the scanner's direct-caller pass does not currently analyze 32-bit images. Do not interpret them as evidence of no PE32 callers.

### Interpretation and next step

The strongest lead is now the `0x25FD80` / `0x25FB50` composition chain. Inspect the arguments and object fields flowing into `0x25E900`, `0x25C9A0`, and their callers; then trace direct/indirect callers above `0x25FD80` and `0x25FB50`. Prioritize identifying the object category/type selectors and any item/container/equipment data structures, but do not assign those semantics from offsets alone. The separate `0x0CBCE0` path remains unexplained and may be reached indirectly.

No runtime Item 383 resolver event was produced by this static scan. No production DAT/SPR output or crosswalk was changed.


## Second-level caller scan expansion (2026-12-25)

The first parent-caller scan identified two unique callers of `0x25E900`: `0x25FB50` and `0x25FD80`. The scanner target list has now been expanded to export their full disassemblies and direct callers as well (scanner commit `65cb3182626a5071dbfc0933b2db1d9baa47cd22`). The new workflow runs are [51737049486](https://github.com/SmiteBoost/pokesprdat/actions/runs/51737049486) and [51737049428](https://github.com/SmiteBoost/pokesprdat/actions/runs/51737049428); inspect the successful run's artifact before using the new reports.

This expansion follows the evidence-backed chain rather than guessing UI labels: `0x25FD80` calls `0x25FB50` and calls `0x25E900` twice; `0x25FB50` calls `0x25E900` twice; `0x25E900` calls `0x25C9A0` three times; `0x25C9A0` calls the frame consumer twice. The direct callers of `0x25FD80` and `0x25FB50` are the next unknown layer.

No Item 383 runtime resolution is claimed. No production DAT/SPR output or crosswalk changed.


## Second-level caller results and indirect-dispatch follow-up (2026-12-25)

The expanded scan completed successfully in run `51737049486`, artifact `17829921249` (15,380,241 bytes), scanner head `65cb3182626a5071dbfc0933b2db1d9baa47cd22`.

- `0x25FB50` has exactly one direct caller in the PE64 scan: `0x25FD80`, callsite `0x2601CE`.
- `0x25FD80` has zero direct callers in the PE64 scan.
- The `0x25FB50` body is 548 bytes and calls `0x25E900` twice (callsites `0x25FC8D`, `0x25FCF3`). It checks object flags at `[rdx+0xA58]`, reads pointer/range fields at `+0x870/+0x878`, and accesses additional arrays at `+0x858/+0x888/+0x890`. These offsets are raw observations only; no class/member semantics are assigned.
- The `0x25FD80` body is 4,837 bytes and calls `0x25FB50` once and `0x25E900` twice. It also calls many unrelated helpers and checks several object flags/fields. Its zero direct callers, paired with its being called from the known composition chain, makes indirect dispatch/callback registration a plausible next hypothesis, not a proven explanation.

### Next probe

Scanner commit `8e0d56740e5cbd955dec891a4f444c39354ade84` adds an exact static-data scan for absolute function pointers to the five frame-chain routines (`0x0CBCE0`, `0x25C9A0`, `0x25E900`, `0x25FB50`, `0x25FD80`). Workflow allowlist commit `8db3aabef43dc93c7e44390fb6b0fa4c81b570eb` ensures the resulting JSON is uploaded. The scan is intended to detect vtable entries or callback tables; absence of a pointer slot would not rule out dynamically constructed/relocated/encoded pointers or indirect calls through another thunk.

Do not infer that these routines are inventory/UI code yet. No Item 383 resolver event was observed, and no production DAT/SPR or crosswalk changed.


## New lead: 0x25FD80 is present in a global function-pointer run

Cross-checking the already-uploaded CRT initializer candidate audit revealed a stronger lead than the direct-call scan alone:

- The PE64 .rdata section contains a contiguous 57-entry absolute function-pointer run at RVA 0x1219A20..0x1219BE8 (8-byte stride).
- Entry at slot RVA 0x1219A40 points exactly to function 0x25FD80.
- The candidate-run audit records a code reference from function RVA 0x261080 to the beginning of this table at 0x1219A20 (lea rax, [rip + 0xfb8999]).
- 0x25FD80 ends at 0x261065; 0x261080 is the immediately following runtime function. This proximity and the 57-entry pointer run make a startup/global-initialization dispatch table a plausible interpretation.

Important limitation: the audit labels these as heuristic candidate runs and explicitly requires inspection of startup call paths. The data is in .rdata, not proven .CRT, and the one LEA does not by itself prove that 0x261080 invokes every entry. Therefore 0x25FD80 must not yet be labelled a C++ global constructor or a UI callback. It does explain why the direct-call scanner found no ordinary caller: it may be invoked indirectly from a table walker.

Next investigation: disassemble 0x261080, trace its caller/startup context, determine whether it iterates and invokes the 57 entries, and compare the neighboring entries' roles. If confirmed, trace the initialization side effects of 0x25FD80 and the object passed to 0x25FB50 to decide whether this is a global renderer/animation setup path rather than a user-triggered item-render path.


The scanner's explicit target list was extended to include function 0x261080 in commit 4760b3f49ffe49d07502b5193fc269dc871bde96, so the next PE64 artifact will include its disassembly and direct callers. The report/status record the candidate table evidence; the pointer-slot scan itself remains pending CI artifact validation.


## Correção da hipótese: a sequência de 57 ponteiros é uma vtable (2026-12-25)

O artefato PE64 do workflow [51738559860](https://github.com/SmiteBoost/pokesprdat/actions/runs/51738559860), artifact `17830552467`, permitiu inspecionar `0x261080` e a busca de slots de ponteiros.

A hipótese anterior de que a sequência em `.rdata` seria um dispatcher/array de inicializadores não se sustenta. A evidência agora aponta fortemente para uma **vtable de objeto**:

- `0x261080` recebe o objeto em `RCX` e preserva o endereço em `RBX`.
- A instrução `lea rax, [rip + 0xfb8999]` calcula exatamente o endereço `0x1219A20`.
- Em seguida, o código grava esse endereço no primeiro campo do objeto: `mov qword ptr [rbx], rax`. Esse é o padrão de instalação de um ponteiro de vtable (vptr), não de iteração de uma tabela de callbacks.
- O slot `0x1219A40`, isto é, deslocamento `+0x20) da tabela, contém o endereço absoluto da função `0x25FD80`.
- O mesmo corpo de `0x261080` possui caminho de limpeza que carrega um objeto e chama `qword ptr [rax + 8]`, compatível com dispatch virtual de método de destruição/limpeza. Isso reforça a interpretação de classe C++, embora o nome/tipo da classe continue desconhecido.
- A enumeração de chamadores diretos de `0x261080` não encontrou entradas no PE64. Isso não invalida o padrão de construtor; pode ser chamado indiretamente ou por outro mecanismo. A varredura PE32 continua fora da cobertura do scanner.

A busca de slots também encontrou um ponteiro para `0x0CBCE0` em outro endereço `.rdata` (`0x12182F0`); não há evidência de que esse slot pertença à mesma vtable.

### Consequência para Item 383

`0x25FD80` deve ser tratado como um método virtual da classe cuja vtable começa em `0x1219A20`, e não como um inicializador global chamado por um walker de 57 entradas. O caminho estático continua sendo `0x25FD80 -> 0x25FB50 / 0x25E900 -> 0x25C9A0 -> 0x28DC40 -> 0x29D2F0`, mas agora a pergunta central é: **quem instancia/possui esse objeto e qual chamada virtual seleciona o slot +0x20?**

Próximo passo: localizar referências à vtable `0x1219A20` além do construtor `0x261080`, procurar chamadas indiretas com deslocamento `+0x20` (ou dispatch por índice equivalente), e rastrear quem cria/recebe o objeto. Não atribuir ainda significado de inventário, equipamento ou UI aos campos.

O workflow PE64 terminou com sucesso. O workflow de empacotamento iniciado por `8db3aab` também publicou artifact `17831025623`; seu job estava concluindo no momento da inspeção. O workflow Python `51738393036` passou. Nenhum arquivo DAT/SPR, crosswalk ou artefato de produção foi alterado.


## Próxima varredura: xrefs da vtable e chamadas virtuais no slot +0x20

Para transformar a identificação da vtable em um caminho de chamada verificável, o scanner foi ampliado para:
- enumerar referências de código ao endereço exato da vtable `0x1219A20`;
- enumerar instruções `call [reg + 0x20]` no PE64, candidatas a chamadas virtuais pelo slot onde está `0x25FD80`.

Commits:
- `0445046cd5f75b85fa3c81ffbaff43ce839aece2` — implementação dos dois relatórios.
- `fab84fba0427bf1de2bbe0d34455eaa2d0d7ad6e` — inclusão dos relatórios no artefato do workflow.

Validação/execução ainda pendente no momento deste registro: native PE run `51739751212`, Python syntax run `51739751222` e novo native PE run `51739759735` (gerado pela alteração do allowlist). Os três ainda estavam em execução, na etapa de checkout, e não havia artefato novo disponível. Não declarar os relatórios como validados até inspecionar os resultados.

Limitação: qualquer `call [reg + 0x20]` é apenas candidato; o registrador base precisa ser provado como ponteiro para instância dessa classe. A referência à vtable também pode ser apenas construção/atribuição do vptr, não o chamador do método. Nenhum dado de Item 383 ou saída DAT/SPR foi alterado por essa varredura.


## Resultado da varredura de dispatch e correção do alvo do construtor (2026-12-25)

O native PE workflow `51739759735` passou e publicou artifact `17830669842`. O scanner encontrou:

- Uma única referência de código à vtable `0x1219A20`: `lea rax, [rip + 0xfb8999]` na instrução `0x261080`.
- A função que contém essa instrução começa em `0x261070` e termina em `0x2613F9`; logo, `0x261080` não é um endereço de entrada de função.
- A sequência tem 300 instruções PE64 do formato `call qword ptr [reg + 0x20]`. Esse total é apenas uma busca sintática ampla: não demonstra que essas chamadas usam a vtable desta classe, pois muitos objetos/interface têm slot no mesmo deslocamento.
- A chamada em `0x260987`, dentro de `0x25FD80`, é uma chamada virtual sobre um objeto contido/referenciado pelo método (o código carrega `rdx = [rcx]` antes da chamada); não deve ser confundida com a chamada de `0x25FD80` pela sua própria vtable.

### Correlação do layout do objeto

A disassembly do construtor `0x261070` preserva o argumento `this` em `RBX`, calcula a vtable `0x1219A20` em `0x261080` e grava o ponteiro em `[RBX]`. O restante do construtor inicializa, entre outros, os campos/intervalos `+0x858` a `+0x8A8`, `+0x870/+0x878` e a flag em `+0xA58`.

A função `0x25FD80` chama `0x25FB50` em `0x2601CE` com `RDX = RBX`; portanto, o helper recebe o mesmo ponteiro-base usado pelo método. `0x25FB50` testa `[RDX+0xA58]` e lê membros/estruturas em `+0x858), `+0x870/+0x878`, `+0x888/+0x890`. A sobreposição dos campos inicializados pelo construtor e consumidos por esse caminho é evidência forte de que `0x25FD80` e `0x25FB50` fazem parte do mesmo layout de objeto. Ainda não revela o nome semântico da classe nem se ela é responsável por inventário/UI.

### Correção importante no scanner de chamadores

A enumeração anterior procurou chamadas diretas para `0x261080`, mas esse RVA fica 0x10 bytes depois do início da função. O resultado vazio anterior para chamadores do construtor era, portanto, inválido. O alvo correto é a entrada `0x261070`; a lista explícita de funções foi corrigida para esse endereço.

O scanner também foi ampliado para recuperar o Itanium `type_info` no endereço `vtable[-1]`, enumerar as 57 entradas do bloco e guardar o contexto de instruções dos 300 candidatos `call [reg+0x20]`. Isso deve revelar o nome C++ da classe, os slots/métodos e os chamadores reais do construtor.

Commits:
- `2de79be3ca9bf2a3038dbd92d63adcd1d51bc995` — RTTI Itanium, 57 slots, contexto de chamadas e alvo correto `0x261070`.
- Validação pendente nos workflows gerados pelo commit; não usar o novo relatório antes de verificar a conclusão e o artefato.

Nota de precisão: a chamada `call [rax+8]` dentro da rotina de limpeza de `0x261070` usa um ponteiro recuperado de um membro/ref-counted object, não é prova de que o destrutor virtual da própria classe esteja nesse slot. A prova da vtable desta classe é a atribuição de `0x1219A20` ao primeiro campo do objeto e a entrada de método no slot `+0x20`.

Nenhum dado de Item 383 foi resolvido nesta varredura e nenhum DAT/SPR/crosswalk de produção foi alterado.


### Confirmação do mesmo ponteiro `this` no helper 0x25FB50

A disassembly inicial de `0x25FD80` confirma que `RCX` é preservado como `this` em `RBX` (instrução `mov rbx, rcx` em `0x25FDD8`). No callsite `0x2601CE`, imediatamente antes de chamar `0x25FB50`, o código executa `mov rdx, rbx`. Como `0x25FB50` usa `RDX` como base para ler `+0xA58`, `+0x870/+0x878), `+0x858), `+0x888/+0x890), isso confirma o encadeamento:

`constructor 0x261070 initializes this -> vtable slot +0x20 dispatches 0x25FD80(this) -> 0x25FD80 passes the same this to helper 0x25FB50`.

Essa correlação de ABI/registradores é mais forte do que a mera semelhança de offsets. Ainda não identifica o tipo pelo nome, nem prova em qual tela/ação o objeto é usado. A leitura RTTI e o scan dos chamadores da entrada correta do construtor continuam pendentes no próximo artifact.


## Scanner de referências ao construtor

Como o endereço de entrada `0x261070` pode ser chamado indiretamente ou referenciado em uma tabela de inicialização, a próxima versão também enumerará referências de instruções no código ao endereço exato do construtor, além dos CALLs diretos e dos slots de ponteiros estáticos.

- Scanner: `50f839b51ff324e1bc74e97bebae79e7eea27c18`.
- Allowlist do artifact: `b6405f533e2773e403f9d31155b081daa0a9d28a`.
- A saída será `thingtype_frame_consumer_constructor_code_refs.json`.
- A varredura classifica CALL, JMP, referência de endereço e referências RIP-relative. Um resultado de referência não significa execução; cada ocorrência precisa ser avaliada no seu contexto.

Os workflows para o scanner/allowlist ainda precisam terminar. A instrumentação continua somente estática e não altera DAT/SPR de produção.


## Teste de RTTI: causa da falha sintética e correção (2026-12-25)

Os workflows nativos que incluíram o novo teste (runs `51741488915`, `51741552343` e `51741767316/51741776652`) falharam no mesmo ponto: `test_itanium_vtable_reader()` encontrou o nome da fixture diferente do esperado. Os demais self-tests executados antes desse ponto passaram. O erro era da fixture, não de uma leitura do executável: a string de teste havia sido construída com os caracteres literais `\\` e `0` em vez de um byte NUL final.

Correção commitada em `9955b42b42cf147cae5c51a66d09784c9dc78f0d`: a fixture agora produz o terminador sem escape textual, usando `b"..."+bytes((0,))`. O código da leitura continua procurando o byte NUL real e validando que o type_info contém ponteiros plausíveis para uma vtable de type_info e para a string de nome.

Workflows de validação disparados pelo commit `9955b42b42cf147cae5c51a66d09784c9dc78f0d`: native PE `51741930533` e Python `51741930453`; ainda estavam em execução, sem resultado final/artifact no momento deste registro. Até um deles passar e o novo PE artifact ser inspecionado, o RTTI da classe de `0x25FD80` permanece desconhecido.

Nenhuma saída DAT/SPR foi alterada.


## Próxima camada do construtor: funções base e inicializadores de membros

A partir do corpo de `0x261070`, foram isoladas três chamadas iniciais para funções auxiliares que podem revelar a hierarquia e o layout dos subobjetos:

- `0x127E00`: primeira chamada do construtor, antes da instalação da vtable própria; é candidata a construtor de base, sem essa semântica ainda comprovada.
- `0x2D22D0`: chamada após zerar o bloco de containers em `+0x858..+0x8A8).
- `0x450EE0`: chamada em dois pontos durante a inicialização de membros na região `+0x9E0..+0xA88).

O scanner agora produz disassembly e caller lists para os três alvos, para verificar se são construtores de base/membros compartilhados ou helpers de limpeza/atribuição reutilizados por outras classes. Implementação `5435280b6878658de993bf45d7d6e815ea6c9399`; allowlist do artifact `9205a14d3af08bacc6e3ee1d659e235dff5f8007`.

Não chamar essas funções de construtores de classes específicas até conferir seus prólogos, membros e callsites. Os outputs ainda dependem da execução do workflow nativo.


## Item 383 exact parser-group match, with native SPR parent resolved (2026-12-25)

A new independent audit is now checked in:
- Saidas/pxg_item383_parser_kdat_group_match_20261225.md
- Reproduction tool: pxg_audit_item383_parser_group_exact_match.py
- Tool commit: 54303453a8686624af51f7c607fe217f500f4db2
- Audit report commit: 3b3f04c22230458c44e453cac6a1209e4a17d427
- Stronger self-test commit: a3159a61c1b0dfb184a0af9138b359b837d74aa9

The 18 native Item 383 frame tuples match parser sequence 284 / group 0 exactly, in order. The parser interval is [11199,11370); its matching group is [11217,11370), 153 bytes. After the previously validated native-to-DAT field permutation, all dimensions match: 1x1 canvas, 2 layers, pattern 3x3x1, one phase.

The strict physical object-segment crosswalk can still correctly report partial overlap / NO_EXACT_MATCH: source object 18's segment is only [11267,11287) (20 bytes) within the full 153-byte parser group. It must not be accepted as ownership of the entire group.

The low KIDX values 171..179 all resolve to KDAT object segments. The high KIDX 200950 maps, via the corrected 45-shard KIDX map and physical-reference export, to native outer SPR parent 200921. Ten independent physical export rows for KIDX 200950 all agree on this parent; it is shard 27, ordinal 5100, 7x32, compressed size 516 bytes, KIDX delta 287 into the compressed payload. Parent 200921 is not a final Redemption sprite ID.

The workflow integration was initially committed with a missing shell line-continuation after pxg_analyze_item383_kidx_offsets.py; run 51743558452 failed at the compile command with a command-not-found error, so no audit step ran. Fixed in workflow commit c78f302a37bf3692b5747caeefc7ee75447a5aab. The follow-up audit workflow was then superseded by stronger tuple/parser identity tests in a3159a61c1b0dfb184a0af9138b359b837d74aa9; verify the newest Actions run and inspect the pxg-item383-parser-kdat-group-audit artifact before marking the automation PASS.

## UIOutfit RTTI: the frame-consumer chain is a named UI class (2026-12-25)

Native PE workflow 51742372830, artifact 17831288955, resolved the class name from Itanium RTTI:
- Vtable RVA 0x1219A20; type_info RVA 0x117C9F0.
- RTTI name 8UIOutfit; demangled class name UIOutfit.
- The vtable contains 57 code pointers. Slot index 4 / byte offset +0x20 points to 0x25FD80.
- Constructor entry is 0x261070; it installs vtable 0x1219A20 into [this].
- Constructor 0x261070 calls 0x127E00, 0x2D22D0, and 0x450EE0 as base/member initialization candidates. Helper 0x127E00 also installs a vptr and has 15 direct callers, including the UIOutfit constructor.
- The method preserves this in RBX and passes the same pointer to 0x25FB50; that helper accesses fields initialized by the constructor.

This identifies the recovered rendering/composition chain as UIOutfit, not a generic item renderer. Earlier resolver observations were Creature-category ThingTypes, consistent with an outfit path. It does not prove UIOutfit can never request an Item, but we must stop treating it as the likely Item 383 path without a category-0 runtime trace.

The previous generic scan reported 300 syntactic call [reg+0x20] sites, 174 with a broad vptr/RCX heuristic. These are not 174 UIOutfit calls; the same slot offset occurs in unrelated classes. The exact UIOutfit vtable evidence is its 57-slot method table, not the heuristic count.

Detailed RTTI report: Saidas/pxg_uioutfit_frame_consumer_rtti_20261225.md, commit d100f73a7967824432c01ca4d3ac8b154a7e308e.

### Revised Item 383 strategy

1. Keep UIOutfit's Creature/outfit consumer path documented separately.
2. Locate the distinct native path that renders category Item ThingTypes, then correlate it with 0x28DC40 -> 0x29D2F0.
3. Continue resolving low KDAT objects 171..179 and determine the role of high KIDX 200950 / selector B=1.
4. Keep NewServerId and final Redemption SPR ID mapping separate; neither follows from the UIOutfit RTTI nor the parser-group match.

No production DAT/SPR or production crosswalk was modified.


## Próxima análise do decoder nativo de pixels (2026-12-25)

O caminho de cache miss em 0x29C9F0 chama 0x8093B0 com os bytes comprimidos e o tamanho esperado de saída (dimensões × 4). 0x8093B0 é um wrapper de 0x809240; o codec e a semântica da saída ainda não foram identificados.

Adicionei desassembly explícita e enumeração de chamadores para 0x809240 e 0x8093B0 ao scanner PE:
- Scanner commit: 317a75a49216f4fc1ca039931b7849fbd7757b66.
- Artifact allowlist commit: 485ec449f468b8f40af4821246ec55d5f87c1c4c.
- Novos relatórios esperados: thingtype_native_sprite_decoder_0809240.json e thingtype_native_sprite_decoder_08093b0.json, com caller lists correspondentes.

O objetivo é descobrir se a função é um codec conhecido ou wrapper de biblioteca e se existem outros chamadores com contratos semelhantes. Ainda não decodifica imagens nem altera os artefatos SPR.


## RTTI do construtor compartilhado chamado por UIOutfit

A função 0x127E00, chamada pelo construtor UIOutfit 0x261070, grava uma segunda vtable em [this]. O endereço RIP-relative da instrução em 0x127E36 resolve para RVA 0x1219C30. Adicionei leitura do type_info Itanium dessa vtable, com enumeração inicial de 57 slots, para identificar o nome da classe-base compartilhada.

- Scanner commit: 7f8d4e94a5b0978bf208e2bf0215bbefe07b1c6c.
- Artifact allowlist commit: 8d1a6f28f99432e45ec8123444dc48252660fb1f.
- Arquivo esperado: uioutfit_base_vtable_methods.json.

O cálculo do destino RIP-relative foi conferido a partir do endereço da instrução e do seu tamanho. A classe-base ainda não está identificada; a interpretação depende da validação de RTTI no próximo artifact.


## Native pixel decompressor identified as zlib 1.3.1 (2026-12-25)

Native PE run `51745546840`, artifact `17833129622`, resolves the codec used by the KIDX cache-miss path:

- `0x802830` is the zlib `inflateInit_`-compatible initializer: checks version string prefix `1`, stream struct size `0x58`, initializes state and allocates the inflate state block.
- `0x8029F0` is the 9,516-byte `inflate` state machine, called with flush argument 0 (`Z_NO_FLUSH`); its handled return values include `Z_OK`, `Z_STREAM_END`, `Z_NEED_DICT` and `Z_BUF_ERROR`.
- `0x804F20` is the matching `inflateEnd` cleanup.
- The version string at RVA `0x10E4000` is `1.3.1`; adjacent strings include `need dictionary` and `stream end`.
- Wrapper `0x8093B0` adapts a scalar input length into the pointer expected by `0x809240`; the latter constructs the 0x58-byte zlib stream and invokes the three zlib entry points.

In the KIDX fallback `0x29C9F0`, callsite `0x29CBF1` passes destination buffer in RCX, output-capacity pointer in RDX, compressed input pointer in R8, and input byte count in R9D. The capacity is explicitly `width * height * 4`. Thus the post-inflate pixel buffer is 32-bit per pixel, but channel order and alpha convention remain unknown.

Wrapper `0x8093B0` has five caller functions in PE64: `0x29C9F0`, `0x2E3210`, `0x30C810`, `0x42A310` and `0x477040`. The extra callers provide independent decode-contract cross-checks.

Dedicated report: `Saidas/pxg_native_sprite_inflate_zlib_20261225.md`, commit `52637d9e9649f23245a42f59b4e053801230bd80`. Scanner implementation commit `c6b80a97aeec2a9ad96035fe06755e8a8c38dfbe`, artifact allowlist commit `65e591f743a642e5db9f37ed7a2bcbadbe25f03d`.

Next: identify channel order/alpha behavior and the native A/B compositor; do not translate the resulting native parent IDs directly into final Redemption sprite IDs.


## Próxima camada: vtables derivadas de UIWidget e handlers do blitter

Depois de confirmar `UIWidget` como base de `UIOutfit`, o scanner foi ampliado para identificar as vtables que os 15 chamadores diretos de `0x127E00` instalam imediatamente após o construtor-base. O objetivo é recuperar RTTI para a hierarquia UI sem assumir que cada classe derivada é um renderer de outfit.

- Scanner commit `8d5075b3c89f560358d6e9fb5ab0fbdb2a7465c3`.
- Allowlist do artifact `b5f1690a1d57c7a59befcf05fc0aa4241afbc211`.
- Relatório de escopo `Saidas/pxg_uiwidget_derived_vtable_inventory_20261225.md`, commit `936eae29c0778e5549064f55f313a6db94a860e1`.
- Workflows `51803956617` (Python) e `51803956717`/`51803968416` (PE nativo) ainda pendentes na última consulta.

Em paralelo, os seis destinos do jump table de blit-mode em `0x23E870` foram adicionados ao scanner para disassembly independente. A tabela tem seis modos com handlers em `0x23F2C9`, `0x23EAA0`, `0x23F110`, `0x23ED70`, `0x23EF00` e `0x23EB40`. Os handlers devem revelar as operações de cópia/combinação usadas depois da descompressão; ainda não atribuir channel order nem significado A/B até ler o código.

- Scanner de blitter commit `1090a8b6260432ac9cd7ec345eba4a7e32cf8b7e`.
- Allowlist do artifact commit `781d459c36ef86e8aabd75fc507bd5a0bf452378`.
- Workflows `51804063690`, `51804063654` e `51804076453` em andamento/queued na última consulta.

Esta fase mira o próximo gargalo: converter o buffer zlib de quatro bytes por pixel em frames finais, com a ordem de canais e o blitter correto. Nada de DAT/SPR de produção foi alterado.


## Investigação do consumidor alternativo 0x0CBCE0

O scanner de ponteiros encontrou uma única entrada `.rdata` para `0x0CBCE0`: slot RVA `0x12182F0` (file offset `0x121?`, ver JSON exportado), em uma tabela de ponteiros estáticos. O corpo da função usa uma chamada `0x28DC40` em `0x0CC3EC`, mas o contexto é diferente do caminho UIOutfit. Ela também constrói o nome literal `emit` em um objeto local antes de chamar helpers de dispatch/evento. Isso sugere um método de interface/evento, não é ainda prova de um renderer de Item.

A disassembly completa preservada no artifact anterior inclui:
- `0x0CC3EC` — chamada a `0x28DC40` com valores de objeto lidos em offsets `+0x65`, `+0x66`, `+0x67` e `+0x2C`.
- `0x0CBF?` — preparação de um campo literal `emit` (`0x74696D65`) em um contêiner local.
- A função não tem chamadores diretos PE64 enumerados; a referência localizada é um ponteiro estático em `.rdata`.

Para identificar sua classe, o scanner foi ampliado para começar pelo slot exato `0x12182F0`, procurar para trás o começo da vtable Itanium, validar o `type_info` e enumerar as entradas de método que incluem `0x0CBCE0`. Saída esperada: `alternate_item_frame_consumer_vtables.json`. Essa relação ainda está pendente de artifact; o nome 'alternate Item renderer' é apenas rótulo de investigação, não uma conclusão.

- Scanner de RTTI por slot: commit `164da3d41414dd330f64a5a69bf7be488654ba57`.
- Artifact allowlist: commit `202c972b75af0f503c064f5d479659d67fc0574f`.
- Base do relatório: artifact antigo `17833015789`; o novo artifact deverá confirmar ou rejeitar a hipótese de método de UI/evento.


## Correção do filtro de nomes RTTI no scanner de vtable alternativa

O primeiro filtro da função `locate_vtable_from_function_slot()` aceitava nomes Itanium começando com `N`, `St`, `K` ou `Z`, mas não nomes simples como `8UIOutfit` (length-prefix digit + class name). Isso poderia descartar exatamente o formato RTTI usado pelas classes UI já confirmadas.

Corrigido: agora aceita nomes iniciados por dígitos ou os prefixos de nomes nested/qualificados. O teste sintético foi alterado para um tipo simples `7Fixture`.

- Commit da correção: `67a655d208e1ca88618835dfcad00d8e8f26e929`.
- Python workflow: `51804709829`.
- PE workflow: `51804709909`.

Até o novo PE artifact ser inspecionado, não há nome de classe confirmado para o método `0x0CBCE0`.

## Contexto de argumentos do caminho 0x0CBCE0

Na chamada `0x0CC3EC -> 0x28DC40`, a preparação de argumentos difere da cadeia UIOutfit:

- Em `0x0CC3A7`, o código chama `qword ptr [rax + 0xC0]`; o retorno é copiado para `RDX` em `0x0CC3AD`.
- `R8D` recebe `dword ptr [object + 0x2C]`.
- `[rsp+0x20]` recebe `byte ptr [object + 0x66]`.
- `[rsp+0x28]` recebe `byte ptr [object + 0x67]`.
- `R9D` recebe `byte ptr [object + 0x65]`.
- `RCX` aponta para o output local.

Os campos `+0x65..+0x67` estão próximos, mas ainda não sabemos se representam category/ThingType ID/pattern ou outro descritor. Não atribuir rótulos de argumento até identificar a classe proprietária e o contrato do virtual slot `+0xC0`.

A localização da vtable foi ampliada para procurar até 96 slots antes do ponteiro encontrado (e até 128 métodos contíguos), pois o alvo pode estar em uma posição mais alta que os slots das classes já identificadas. A correção de nome Itanium simples (prefixo numérico) foi feita antes desse aumento. Commits: `67a655d208e1ca88618835dfcad00d8e8f26e929` e `07dd9c4339b2da84d61bb5c597534382279b3c14`.

Isso mantém `0x0CBCE0` como consumidor alternativo ainda sem classe confirmada; não há prova de que seja especificamente o renderer Item 383.


## Falha do self-test RTTI e correção da fixture PE64

As execuções `51804589712` e `51804601883` falharam antes da análise nativa, no novo teste sintético `test_locate_vtable_from_function_slot()`. O objeto `FixtureImage` do teste não definia `is_64`, atributo exigido pelo scanner. O erro não veio da leitura do executável.

Corrigido no commit `cfc8a9cfc4ee3e69d9ebe9eb1300dd5fda9968b5`: fixture agora define `is_64=True`. Nova validação Python e PE será usada antes de confiar na saída `alternate_item_frame_consumer_vtables.json`.

Não usar os resultados dos runs falhos para inferir ausência de vtable ou nome RTTI.


## Contrato de argumentos do cache miss KIDX: separação do descriptor U16

A chamada de `0x29D2F0` para `0x29C9F0` em `0x29D676` confirma que o U16 comparado com `4` em `0x29CB79` não é o argumento Category:

- `0x29D640` lê `word ptr [rcx+8]` no nó da busca e guarda esse U16.
- `0x29D64F` coloca `r11d` no argumento stack `[rsp+0x28]`, separado do descriptor.
- `0x29D65F` coloca o U16 de `[node+8]` em `[rsp+0x38]` (oitavo argumento).
- `0x29C9F0` carrega esse oitavo argumento em `R14D` e executa `cmp r14w,4` em `0x29CB79`.

Portanto, a condição `r14w==4` é um branch sobre descriptor/mode do nó de lookup, não evidência de `ThingCategory::Invalid`. Relatório dedicado: `Saidas/pxg_kidx_cache_miss_argument_contract_20261225.md`, commit `ee519d0fbe28c696629446d75494aa38e7ba1004`. Ainda falta atribuir um nome semântico a `[node+8]` e observar runtime da category separadamente.


## Six native blitter modes resolved from the 0x23E870 dispatcher

Workflow `51804076453`, artifact `17855558861`, shows that the six relative jump-table targets are basic blocks inside one 2,766-byte function `0x23E870..0x23F33E`, not six separate callable handlers. The function saves incoming `R9D` into `R15D` at `0x23E8E3`; it bounds that selector to 0..5 at `0x23EA7D`, then dispatches through a six-entry relative table based at `0xFDAAA0`.

Recovered behaviors:
- Mode 0 (`0x23F2C9`): copies the source 32-bit pixel to destination unconditionally; separately counts source pixels whose fourth byte passes the alpha threshold.
- Mode 1 (`0x23EAA0`): copies only when source byte `+3` is exactly `0xFF`; non-opaque pixels leave destination untouched.
- Modes 2 (`0x23F110`) and 3 (`0x23ED70`): blend the three lower byte channels using `Csrc*Asrc + Cdst*(1-Asrc)`. Mode 2 builds output alpha as `Asrc² + Adst*(1-Asrc)`; mode 3 uses `Asrc + Adst*(1-Asrc)`.
- Mode 4 (`0x23EF00`): computes combined alpha `Adst + Asrc - Adst*Asrc`, then normalises the weighted channel result by that output alpha before packing.
- Mode 5 (`0x23EB40`): uses four scalar modulation values and a floating-point transform with min/max clamps before repacking the pixel. The semantic name of that transform remains unassigned.

The fourth byte of the 32-bit pixel is unambiguously the alpha-like component; the three lower component order is not yet known to be RGBA or BGRA. Shared data references used by the float paths are at `0xFDB260` (8-bit normalisation), `0xFDB270` (unit scalar), `0xFDB19C` (output scaling) and `0xFDB264` (alpha threshold); exact literal values should be read from the raw PE before publishing numeric constants.

Dedicated report: `Saidas/pxg_native_blitter_modes_20261225.md`, commit `92fbadeda39250af1571ad9a339aed5d74b8e7c6`. This corrects an important assumption in the diagnostic `pxg_build_native_kdat_frame_sprites.py`: copy-if-alpha-nonzero is not a universal native blit rule. The native 4th argument mode must be captured per reference group/callsite before reproducing final frames.

Item 383 still lacks a runtime-correlated mode value. No production DAT/SPR has been changed.


## UIItem identificado na hierarquia, com enumeração completa em andamento

A lista RTTI das classes derivadas de UIWidget inclui `UIItem`: vtable RVA `0x1218420`, primeiro método virtual `0xBA5280`, construtor derivado `0x26F7C0`. Isso é um candidato de interface para investigar a cadeia de Item, mas o nome `UIItem` sozinho não prova que ele consome ThingType category Item ou que chama o renderer `0x28DC40`.

Scanner atualizado para enumerar até 96 métodos por cada uma das 14 vtables derivadas e correlacionar os métodos com chamadores diretos de `0x28DC40`, `0x29D2F0`, `0x29C9F0`, `0x0CBCE0` e `0x8093B0`. Resultado adicional esperado: `uiwidget_derived_method_resolver_calls.json`.

Também passou a exportar a disassembly completa e os chamadores diretos de cada construtor derivado de UIWidget, inclusive UIItem (`0x26F7C0`), em `uiwidget_derived_constructor_*.json` e `uiwidget_derived_constructor_inventory.json`.

- Full vtable/resolver-call scanner commit `8aeac5ee6ba3f342930b63a9b81c330e3d151a9c`.
- Artifact allowlist `31a3917409408bb4ce62519e955d40a4622d1736`.
- Constructor disassembly scanner commit `0e37a8f51fd1242f8eca7e70c3729174c9baca26`.
- Constructor artifact allowlist `7715ef662e5c07265158fb3c2332f881cfb9602b`.
- Workflows `51805755937`, `51805766999`, `51806143844`, `51806160113` ainda em execução/queued no momento do registro.

Até inspecionar os slots e os callsites, UIItem continua uma hipótese a testar, não o renderer Item 383 confirmado.


## Correção de tipo no cruzamento dos métodos UIWidget

O primeiro run com a enumeração ampliada `51805755937` terminou sem artifact porque o matcher tentou converter a string hexadecimal `"0xBA4CC0"` com `int(value)` (base decimal). O erro ocorreu ao cruzar endereços de método com as funções chamadoras de `0x28DC40` etc.; não é falha de leitura do PE.

Corrigido no commit `c1c7cdbdcd80c3daa8f2a015e180b22e1ca15595`: o matcher agora usa base 0 para strings `0x...` e continua aceitando inteiros. A nova execução nativa/Python desse commit deve validar o cruzamento antes de interpretar os resultados.


## UIItem xref crosswalk expanded to parser, KIDX resolver and pixel blitter

The UIWidget derived-method audit now cross-checks direct callers of eight native endpoints, not just the resolver: parser `0x28ECD0`, frame consumer `0x28DC40`, cache resolver `0x29D2F0`, fallback `0x29C9F0`, pixel blitter `0x23E870`, alternate consumer `0x0CBCE0`, and decompressor wrapper/core `0x809240` / `0x8093B0`.

This should distinguish a UIItem vtable method that merely wraps UI data from one that directly enters the ThingType parser/cache/blit pipeline. Scanner commit `26f8a1482819c39375c3208724d03b716af1ac07`; validate its native workflow before treating an empty or non-empty match as evidence.


## UIItem call graph extended through one helper layer

The UIItem-specific report now also enumerates direct CALL targets from each virtual method and intersects those callees with functions that directly call the parser, frame consumer, KIDX lookup/fallback, native pixel blitter and zlib decoder. This provides a one-helper-level path when the virtual method delegates drawing to a utility instead of calling `0x28DC40` itself.

New output: `uiitem_method_call_graph.json` (per slot: method function, direct callees, direct endpoint matches and one-hop resolver paths).
- Scanner commit `92eec3b94912abb12b36a6e8e2c582c7aaf068c1`.
- Artifact allowlist commit `3978cdafdd182c73a6f219ad3f349ce9f8d59598`.
- These runs need to pass the Python self-tests and finish the PE scan before the graph can be interpreted.


## RTTI do consumidor alternativo resolvida: UIHtml

O artifact nativo PE workflow `51804870708`, ID `17857071544`, resolveu a hipótese do método `0x0CBCE0`:

- Classe: `UIHtml`.
- Vtable RVA: `0x1218080`.
- O método `0x0CBCE0` ocupa o slot virtual 78, offset `+0x270`.
- A vtable possui 84 ponteiros de método contíguos em código executável.
- O endereço do ponteiro que havia sido encontrado estaticamente é exatamente `0x12182F0 = 0x1218080 + 78*8`.
- O RTTI simple name é `6UIHtml` (nome C++ desmangled `UIHtml`).

Isso confirma que o consumidor alternativo que chama `0x28DC40` com o literal `emit` pertence à classe `UIHtml`. Portanto, também é um caminho de UI/evento e não deve ser tratado como renderer de Item 383. É a segunda exclusão importante de uma falsa pista: `UIOutfit` e `UIHtml` chamam o consumer comum, mas isso não prova que ambos lidem com ThingType Item.

Slots próximos na vtable: 72 `0x0C3F80`, 73 `0x0C4010`, 74 `0x0C5EB0), 75 `0x0C3ED0`, 76 `0x0C40B0`, 77 `0x0C3F00`, 78 `0x0CBCE0`, 79 `0x0C8F90`, 80 `0x0C5250`, 81–83 são thunks para funções compartilhadas.

Artifact PE workflow `51804870708` / artifact `17857071544`; relatório RTTI saiu em `alternate_item_frame_consumer_vtables.json`. A busca ampliada, corrigida para nomes simples Itanium e para fixture PE64, validou o alvo. Isso não encerra a busca do renderer de Item; agora devemos concentrar a análise na classe `UIItem` e nos métodos que chegam ao parser/cache/blitter.


## Resultado direto da enumeração completa de UIItem

O artifact PE64 de run `51806528068` / artifact `17857092273` foi inspecionado:

- RTTI/UIItem vtable em RVA `0x1218420`.
- Foram solicitados 96 slots e recuperados 57 ponteiros consecutivos para funções executáveis; o próximo valor não satisfaz esse critério.
- Os 57 métodos foram comparados com funções que chamam diretamente parser `0x28ECD0`, frame consumer `0x28DC40`, KIDX resolver `0x29D2F0`, fallback `0x29C9F0`, blitter `0x23E870`, decoder `0x809240) e wrapper `0x8093B0`.
- Resultado: **zero métodos UIItem** aparecem como chamadores diretos desses endpoints.
- No conjunto das classes derivadas de UIWidget, o único match direto ao conjunto investigado continua sendo UIHtml slot78 / `0x0CBCE0` → `0x28DC40`.
- Construtor UIItem `0x26F7C0` tem zero chamadores CALL diretos PE64 enumerados; isso não exclui factory/dispatch indireto.

Isso elimina a hipótese mais simples de UIItem chamar diretamente o renderer/cache. Ainda pode delegar para um helper intermediário ou usar outro endpoint não incluído; por isso a próxima saída `uiitem_method_call_graph.json` procura caminhos de um helper. Workflow/artefato direto: `51806528068` / `17857092273`. Não classificar UIItem como renderer de ThingType ainda.


## UIWidget-derived constructor registration/factory pointer scan

Because UIItem (`0x26F7C0`) has no direct CALL callers, the scanner now enumerates absolute function-pointer slots in non-executable PE sections for all 14 UIWidget-derived constructors and searches executable code for references to those slots. This can reveal static constructor registries or factory tables that do not use direct CALL instructions.

New output: `uiwidget_derived_constructor_pointer_xrefs.json`.
- Scanner commit: `ad1d8f97d8646397162097d31782d95e8ceb3a8b`.
- Artifact allowlist commit: `db615179eb2b5c107db7d7e00f4e8eda9953eef3`.
- A negative result only rules out exact absolute pointers in file-backed non-executable sections; dynamic and encoded registries remain possible.


## UIWidget hierarchy RTTI and UIItem endpoint audit

The completed UIWidget-derived vtable scan resolves 14 distinct derived classes from 15 PE64 direct calls to base constructor `0x127E00`. Their full RTTI inventory is in `Saidas/pxg_uiwidget_derived_vtable_inventory_20261225.md` (report commit `87fc5b9a5ecc5b9e3ec590fa48e70ec69cc138ff`).

Relevant scope findings:
- `UIOutfit` vtable `0x1219A20`, slot +0x20 → `0x25FD80`; this is the previously identified outfit/composition path.
- `UIHtml` vtable `0x1218080`, slot 78 → `0x0CBCE0`, the only derived UIWidget method with a direct call to `0x28DC40` in the endpoint audit. Its caller prepares the literal `emit` and category/ThingType arguments; this remains a UI/event path, not proof of ordinary Item rendering.
- `UIItem` vtable `0x1218420` has 57 executable method pointers. None of its 57 methods directly calls the investigated parser/cache/fallback/blitter/zlib endpoints.

### UIItem one-helper search

Native PE workflow `51806699723`, artifact `17858050773`, generated `uiitem_method_call_graph.json` for all 57 UIItem methods. Each method's direct callees were intersected with all functions that directly call the known endpoints. Results: zero direct endpoint methods and zero one-helper endpoint paths. This rules out only the call patterns covered by this bounded static graph; it does not rule out deeper helper chains, indirect virtual calls, callback/factory dispatch, or endpoints outside the probe list.

### Two-helper search added

To avoid stopping at the one-helper boundary, the scanner now traverses one additional direct-CALL edge from each UIItem method's direct callees and checks whether the second-level helper calls a known endpoint. Output fields are `two_hop_resolver_paths` in `uiitem_method_call_graph.json` plus `uiitem_method_call_graph_summary.json`. The matching logic has a synthetic path self-test.

- Scanner commit: `c024adb8b5251e1fcd4ea46ac32951cb5ee9cffd`.
- Artifact allowlist commit: `4e4d11ae6fdfce529108eb62381a649f4ee6ecc5`.
- Python workflow `51809055799` and native PE workflows `51809055752`, `51809066772` must pass/finish before the two-hop result is accepted.

Do not infer that a UIItem method is the Item 383 renderer based only on its RTTI name. A positive path still needs argument/object evidence showing category Item / ThingType 383, and a negative two-hop scan would still not exclude indirect dispatch or deeper delegation. No production DAT/SPR was modified.


## UIItem bounded multi-hop and indirect dispatch investigation

The completed one-helper graph found no UIItem method to direct helper to known parser/cache/blitter/decompressor caller path. I added a second bounded search to follow direct CALL edges up to four levels (maximum 160 visited functions per UIItem method, cached direct-call disassembly) and record endpoint paths. In parallel, the scanner now exports every indirect CALL/JMP instruction inside the 57 UIItem methods with up to 16 preceding and 6 following instructions, including a conservative vptr/this heuristic.

New output: uiitem_virtual_call_sites.json.
- Multi-hop search scanner commits: a0fed32171f8db9fd579d91afad988940afbcf1b and image-parameter fix 02c12254736221df33e6a2c4b5c96f82c577ddda.
- Indirect-call scanner commit: 037e8d267c4c2a56e7758d17bd0d548ec234ef37.
- Artifact allowlist commit: 8e886f288d5b37d50fc9d9e27bc493d850f3f75d.
- Python/native workflows spawned by these commits must pass before using the new graph.

Scope: the multi-hop pass only follows direct relative/absolute CALLs mapped to PE runtime functions. It does not resolve virtual calls, function pointers loaded from objects, jump-table dispatch or dynamically registered callbacks. Those are captured separately by the indirect-call report and constructor pointer-slot scan.


## New UIItem -> ThingType frame-rendering path found (2026-12-25)

A PE64 two-hop call-graph artifact found a second rendering path distinct from UIOutfit. This path starts at the RTTI-identified `UIItem` vtable (RVA `0x1218420`), slot 4:

    UIItem vtable slot 4 / method 0x26F220
      -> callsite 0x26F40A -> helper 0x294F90
      -> callsite 0x294FE2 -> helper 0x292540
      -> KIDX resolver 0x29D2F0
      -> native blitter 0x23E870

The second helper `0x292540` is 6,883 bytes and reads the native ThingType object layout from its `RBX` base:

- `+0x1C`: category byte (read with `movzx ecx, byte ptr [rbx+0x1c]` at `0x29300A`).
- `+0x20`: category-local ThingType ID (read before resolver call at `0x29314A`).
- `+0x70..+0x80`: the layer/pattern/phase dimensions used for frame indexing.
- `+0xB0/+0xB8`: start/end of the ThingType frame-reference vector.
- `+0xA0`: additional resolver context passed in `R9`.

At resolver callsite `0x293158`, the code loads the selected frame's KIDX from `[rbp]` into `R8D`, passes the ThingType ID on the stack at `[rsp+0x20]`, and passes the category value at `[rsp+0x28]`. A second resolver call exists at `0x29364C` for another composition branch. The same helper calls blitter `0x23E870` at `0x2931FC`, and alternate blitter mode `0x23E5A0` at `0x2936A3`.

This is materially stronger than the earlier zero direct/one-hop result for UIItem. It identifies a UIItem-derived method that reaches a function operating on the exact native ThingType category/ID/frame-vector layout, then resolves KIDX entries and blits them. It is therefore a strong candidate for the ordinary item-widget rendering path, unlike `UIOutfit` which is the outfit-specific path.

### What remains unproven

- We have not yet inspected the full disassembly/argument setup at `0x26F40A` and `0x294FE2`; the next artifact will export those three function bodies (`0x26F220`, `0x294F90`, `0x292540`) and their caller lists. Until then, do not claim that the same `this` pointer flows through both helper calls.
- The static field offsets prove that `0x292540` receives/uses a ThingType-layout object, but they do not reveal the runtime category or ID for a particular invocation.
- No runtime trace yet shows category 0 / Item ID 383 arriving at `0x29D2F0` or `0x23E870`. The route is likely relevant to Item383 but is not yet proven to render Item383 specifically.

### Evidence and commits

- Source artifact: native PE run `51809055752`, artifact `17857424166` (`pxg-native-pe-loader-xrefs`), file `uiitem_method_call_graph.json`.
- UIItem slot4 method: `0x26F220`; direct callsite `0x26F40A` to `0x294F90`.
- First helper callsite: `0x294FE2` to `0x292540`.
- Second helper calls resolver at `0x293158` and `0x29364C`; blitters at `0x2931FC` (`0x23E870`) and `0x2936A3` (`0x23E5A0`).
- Scanner export for the complete three-function path: commit `169db0eaa2888453593f74819e5cbb43d0baf019`; artifact allowlist commit `6c1565e98f1d7cba9964dbbd7288f348d2dd38a7`. Pending native PE workflow generated by this scanner revision.

Keep the UIOutfit path documented separately. No production DAT/SPR was modified.


## Runtime capture for the UIItem ThingType renderer

The Frida capture tool `pxg_capture_thingtypes_getter.py` now instruments the two resolver callsites inside UIItem's native ThingType rendering helper:

- `0x293158`: selected frame record in `RBP`.
- `0x29364C`: selected frame record in `RDI`.
- ThingType object pointer: `RBX` at both callsites.
- Resolver arguments: KIDX in `R8D`, category-local ThingType ID at `[RSP+0x20]`, category at `[RSP+0x28]`.

At each callsite the probe reads the ThingType identity fields (`+0x1C`, `+0x20`), the native 12-byte frame record (KIDX/A/B), and the vector range (`+0xB0/+0xB8`). It validates the selected record's offset is aligned to 12 bytes, is inside the vector, the record KIDX matches `R8D`, and the resolver stack ID/category match the object's own fields. Only contexts passing these checks are counted as valid UIItem resolver observations.

Signature checks are applied to the renderer entry and both call instructions. If these UIItem-specific signatures differ, the probe emits a warning and skips only these new hooks; the existing legacy resolver hooks remain installed. This avoids losing prior capture coverage when the binary differs.

Source commits:
- Initial UIItem resolver context hooks: `c18debe3271185a14d71733eeb625d3b6661f771`.
- Graceful fallback on UIItem signature mismatch: `5ef696ddb0ebcc055ab0e722deb99e0ab2324216`.
- Permit success without getThingTypes events when valid UIItem contexts were captured: `f8927b6870748be85efca993fd0087a9671065d6`.
- Count only validated UIItem contexts and remove duplicate self-test: `8117308b99c8cf7c18717db2e7cd2048d33da017`.

CI status at the time of this report update: Python self-test for the initial hook commit `51811554845` passed. Follow-up Python validation for the getter-independent capture/fallback changes and the latest event-count refinement is still pending (`51811911265`, `51811933251`, `51811911272`, `51812059360`). The next PE artifact must also confirm the exported callsite instruction bytes before runtime capture is attempted.

Once CI passes, run with `--capture-kidx-resolver` while an ordinary item is visible in the UIItem widget/list. The capture can identify whether that widget actually sends category 0 / Item ID 383 to the resolver. No runtime observation for Item383 has been recorded yet.


### CI progress after adding UIItem resolver callsite hooks

Python workflow `51812059360` on scanner/capture commit `8117308b99c8cf7c18717db2e7cd2048d33da017` completed successfully. The Frida capture self-test and generated-agent JavaScript syntax validation both completed with success. The workflow was still executing later unrelated audit/upload steps when checked.

The first UIItem call-graph artifact workflows `51811169749` and `51811185894` failed inside the newer indirect-call inventory at `collect_uiitem_indirect_dispatch_candidates`: its regex for extracting `[register + offset]` had an unbalanced bracket escape. This did not fail the earlier static two-hop proof; it prevented the expanded indirect-call report and the newly added function-body artifact from being published.

Corrected in scanner commit `9778e081de5fa440bba260af63b3d168314997da`: indirect base-register extraction now uses an explicit `qword ptr [` / `dword ptr [` prefix plus a bounded register token, with synthetic cases for RAX/R12/RDI/R8 and direct-call negatives. Python/native workflows for this fix: `51812514520` and `51812514529`, pending.

The UIItem runtime hooks now count only resolver events whose ThingType fields and selected KIDX/A/B record all pass validation. The command may succeed without a `getThingTypes` getter event when a valid UIItem renderer resolver context is observed. Runtime Item383 context itself is still unobserved.
