# Genesys V17 — Importador .aep + genesys-export.jsx

**Base:** pós-V16. Cadeia: V6→V13 (scripts `ci/` do repo) + V14, V15, V16 (scripts LOCAIS) + V17 (este script).
Repo: `mateusrprj-prog/Genesys`, branch main, HEAD `e06f8ad9d24df6c4d75a11cabbf47ced715a4b20`, ZIP base `genesys-build.zip`, hash travado `009f326aa9981f67b0ae595a4e5b7eb8dc294610`.
**Nada sobe ao GitHub nesta versão.** O overlay NÃO toca em `.github/workflows/android.yml` — o `android.yml` deste diretório é a proposta para o workflow, com as 3 mudanças V17 sobre o do patch V16.

## 0. Status da verificação — leia primeiro

A verificação por execução da **cadeia completa (clone fresco V6→V17)** foi **CONCLUÍDA pelo coordenador em 08/12/2026 ~02:30 -03**, sob autorização explícita do WIZE ("Pode rodar a verificação", 23:25, 07/12/2026): cadeia 3 (`/tmp/v18-chain3`, clone fresco, HEAD `e06f8ad9`, hash `009f326a` OK) — V6→V17 exit 0 ×12, `node --check` OK, `prepare_assets` exit 0, diff cadeia × `work/` **9/9 byte-idêntico** (ver `work/TEST_LOG.md` §8). As cadeias 1 e 2 da mesma verificação confirmaram o estado final pós-V18 8/8 byte-idêntico. **V17 VERIFICADA POR EXECUÇÃO.**

O que **foi verificado por execução** pelo implementador (ver `work/TEST_LOG.md`):

- O `apply-v17.py` aplicado sobre a **árvore pós-V16 verificada** (`work/` do patch V16 — cadeia 1+2 verificada por execução pelo coordenador, 8/8 byte-idêntico) — exit 0, saída `ae-aep.js` byte-idêntica ao arquivo testado em Node.
- Testes Node do parser e do construtor: **85 OK / 0 falhou** (parser .aep + JSON) e **99 OK / 0 falhou** (construção do projeto com o motor real) e **40 OK / 0 falhou** (RPCs ponta a ponta contra o `genesys-native-api.js` gerado pelo smoke, incluindo o **ZT AutoShader2.aex REAL** como regressão V16).
- `node --check` OK em `ae-aep.js`, `genesys-native-api.js` pós-V17 e no `genesys-export.jsx` (como JS); balanço Kotlin 0/0/0; guardas, marcadores V6–V16 preservados e ausências 0, todos verificados por leitura sobre a saída.
- O que ficou pendente: cadeia fresca, validação contra **.aep reais** do WIZE (só existem os sintéticos) e contra o **After Effects real** rodando o `genesys-export.jsx` (o script foi escrito a partir da documentação do ExtendScript e o FORMATO do JSON foi validado; o .jsx em si nunca rodou num AE), e o build no GitHub Actions (só após aprovação do WIZE no final de todas as versões).

## §0.1. Correção do build (08/12/2026) — erros da V17 no relink de .aep

**O build das V14–V20 falhou por causa desta versão.** A correção nº 1
(2 caracteres na V18) funcionou — os erros das linhas 954/667 sumiram —
mas a run nº 35 (head `04e56d0e`, 08/12/2026 ~08:20 -03) falhou de novo
no mesmo passo, task `:app:compileDebugKotlin` FAILED, com **9 erros
novos, todos no `NativeWorkspace.kt` gerado, linhas 285–307 (numeração
pós-V20), todos no código de relink/unzip de .aep desta versão.**

**Defeito 1 — funções chamadas antes de serem declaradas.** O fragmento
`KT_V17_PICKERS` declarava os pickers (`aepPicker`, `aepRelinkPicker`)
ANTES das 4 funções auxiliares que eles chamam (`dropRelinked`,
`uploadRelinkBytes`, `relinkZipMedia`, `unzipAep`). Em Kotlin, uma
função local só é visível **a partir do ponto da declaração** — chamar
antes dá `Unresolved reference`, mesmo a função existindo no arquivo.
Isso explica 8 dos 9 erros: `unzipAep` (285:64), `relinkZipMedia`
(293:38), `uploadRelinkBytes` (307:17), e as cascatas `Cannot infer
type` (285:36, 285:63 — o tipo de `unzipped` não pode ser inferido sem
o `unzipAep`), `Function invocation 'first()' expected` (285:99) e
`Unresolved reference 'second'` (285:123 — sem o tipo
`Pair<ByteArray, List<File>>`, `.first`/`.second` não resolvem), e
`Suspension functions can only be called within coroutine body`
(307:72 — sem resolver `uploadRelinkBytes`, o lambda final não é
reconhecido como `suspend`).

**Defeito 2 — `continue` dentro de lambda (linha 303, numeração
pós-V20).** No `aepRelinkPicker`, o `?:continue` estava DENTRO do
lambda do `withContext(Dispatchers.IO){...}` — e `continue` não pode
cruzar a fronteira de uma função/lambda: `'break' or 'continue'
crosses a function or class boundary` (303:180). **Correção:** o
`?:continue` saiu do lambda — `val name=withContext(...){...}?:continue`
— mantendo a mesma semântica (nome nulo → pula para o próximo URI).

**O que mudou:** só `apply-v17.py` (+ cópia byte-idêntica em
`ci/apply-v17.py`): as 4 funções auxiliares foram movidas para o
início do fragmento `KT_V17_PICKERS`, antes dos pickers, e o
`?:continue` foi reposicionado. Nenhuma função foi reescrita, nenhum
comportamento mudou, nenhum outro overlay foi alterado;
`ui/index.html` intocado; `fxcat/` não reintroduzido. Os snapshots
`work/` do Kotlin da V17, V18, V19 e V20 foram regenerados (só o
bloco movido — 76 linhas de diff) porque derivam da saída da V17.

**Lição registrada:** na verificação da correção nº 1, os 4540
`unresolved reference` do kotlinc isolado foram descartados em massa
como "artefato de classpath". Errado em parte: `unzipAep`,
`relinkZipMedia` e `uploadRelinkBytes` são funções DO PROJETO que
faltavam (neste caso, que estavam fora de ordem) — e o kotlinc isolado
as acusava corretamente. Desta vez cada `unresolved reference`
restante foi classificado um a um (ver `work/TEST_LOG.md` §9): só
restam símbolos do SDK Android/Compose/coroutines, membros sobre
receptores de tipo desconhecido (cascata desses) e símbolos do projeto
definidos em OUTROS arquivos do módulo (`Am`, `GenesysEngineClient`,
ícones) — todos resolvem no build Gradle. **Os 9 erros acima estão
todos com 0 ocorrências no kotlinc 2.0.21 sobre o arquivo corrigido.**

**Verificação (detalhes em `work/TEST_LOG.md` §9):** duas cadeias
frescas (clone, HEAD `04e56d0e`, hash `009f326a`) V6→V20 com a V17
corrigida — exit 0 nos 15 overlays; `node --check` OK nos 10 JS;
`prepare_assets` exit 0; `index.html` byte-idêntico; guardas OK (2ª
execução falha; árvore pré-V16 falha); `work/` reproduzido
byte-idêntico nas duas cadeias (JS 8/8 + 7/7 + 8/8 + 10/10; Kotlin
só o bloco movido); balanço Kotlin 0/0/0; kotlinc **2.0.21** com os 9
erros resolvidos e restantes justificados. Nada subiu ao GitHub
nesta correção; o upload é trabalho do chat principal.

## 1. O que a V17 faz

### 1.1 Importador .aep (parser RIFX local)
- `ui/ae-aep.js` (`window.AeAep`, NOVO — o `ae-import.js` da V16 fica **byte-idêntico**): parser RIFX big-endian (aceita RIFF little-endian) do **subconjunto "AEP-SYN-1"** (documentado no cabeçalho do arquivo e no §3 abaixo): `head`, `LIST comp` (`cnam`, `cdim`, `lyrs`, `flst`), `layr` (`lnam`, `ltyp`, `inpt`/`oupt`, `srce`, `scol`, `stxt`/`sfnt`/`sfsz`, `trns`, `efct`, `blnd`, `prnt`, `mask`), `fitm` (`ffnm`, `ffph`, `ffkd`, `fdur`). Valores e keyframes usam a **mesma codificação do .ffx da V16** (`valu`/`keys` via `AeImport.parseValu`/`parseKeys`).
- Mapeamento comp → projeto Genesys: ratio pela proporção mais próxima (`16:9`, `9:16`, `4:5`, `1:1`, `4:3`); res = maior resolução suportada ≤ menor dimensão (`180`–`2160`); fps arredondado (1–120); nome = nome da comp. **Uma comp por importação** — as demais comps do arquivo são listadas no relatório como não importadas (o RPC aceita `compName`/`compIndex` para escolher).
- Mapeamento camada do AE → camada Genesys (a ordem é **invertida** na importação: a camada de cima do AE vira a última do Genesys, que pinta por cima):

  | Tipo no AE | Vira no Genesys | Observação |
  |---|---|---|
  | footage / vídeo | camada de mídia (placeholder até o relink) | `mediaKind` pela extensão; `aepSource` guarda o nome original |
  | áudio | camada de áudio (placeholder) | idem |
  | sólido | forma (Retângulo) com a cor do sólido | |
  | texto | texto (texto, tamanho, fonte mapeada) | tamanho = `fontSize × 540 / larguraDaComp`; fonte → `system-ui`/`serif`/`monospace` |
  | nulo (2D/3D) | nulo | X/Y Rotation e Z importados (RX/RY/Z da camada) |
  | câmera | Câmera 3D | Ponto de Interesse e Zoom sem equivalente (aviso) |
  | adjustment | nulo "Ajuste: X" + efeitos na camada ABAIXO | com aviso; sem camada abaixo, os efeitos são descartados (aviso) |
  | precomp | grupo | **não expandida** (aviso) — importe a comp aninhada separadamente |
  | luz | nulo | sem equivalente (aviso) |

- Transformação: Position/Scale/Rotation/Opacity/Anchor Point **reusam o `applyTransform` da V16** (mesma conversão: posição em fração 0–1 da comp, escala em multiplicador, rotação em graus, opacidade 0–1, âncora guardada sem efeito visual, escala não-uniforme avisada). X Rotation/Y Rotation/Z da posição usam `AP.set`/`AP.setCurve` com a mesma conversão de tangentes Bezier da V16 (`bezierFromTangents`; `hold` quando a tangente é zero). Keyframes em quadros do projeto (`frame = round(t × fps)`).
- Efeitos: **reusam o `importParsed` da V16** por camada (mesma regra: via `ae-data.js`, sem entrada = não suportado, aplica os demais, registra pedido, nunca falha silenciosamente; keyframes → `paramKeys` com easing; expressões → valor estático COM AVISO).
- Parenting: `apParent` resolvido por nome após todas as camadas existirem, com `AP.canParent` (ciclo/tipo inválido → aviso).
- Máscaras: o Genesys **não tem máscaras** — os vértices são lidos e a camada entra sem máscara, com aviso (nome e nº de vértices no relatório).
- Blending mode: sem equivalente por camada — entra como Normal, com aviso.
- **Expressões:** valores estáticos importados COM AVISO (o avaliador é V20) — nunca se inventa valor.

### 1.2 Relink de mídia
- O `.aep` referencia o footage pelo caminho original (que não existe no celular). O importador casa **por nome de arquivo** (case-insensitive, como o ReligadorDeMídia do Nova): a mídia não encontrada vira placeholder **com aviso** — nunca falha a importação inteira.
- Dois caminhos:
  - **`.zip` com o .aep + a mídia dentro:** o Kotlin descompacta no cache do app (limites: 500 entradas, 200 MB total), importa o `.aep` e relinka automaticamente cada mídia cujo nome case com um placeholder (upload em blocos, até 50 MB por arquivo).
  - **Manual:** diálogo "Relinkar mídia" lista os arquivos faltando (`camada — arquivo`); o botão "Escolher arquivos de mídia" abre o seletor múltiplo (OpenMultipleDocuments) e cada arquivo que casa por nome é enviado em blocos; os que não casam são contados e avisados.
- Upload em blocos: `file.begin` com kind novo **`relink`** (+ `layerId`) → `file.append` (blocos base64 de 192 KB, como o picker de mídia) → `file.finish`. O JS (`aeRelink`) usa `GM.importBlob` (que cria uma camada temporária), transfere `mediaId`/`mediaKind`/`sourceDuration`/`img` para o placeholder e **remove a temporária** (o `mediaId` é o mesmo). O relink de arquivo pequeno também existe como RPC único (`ae.relinkMedia`, base64, máx. ~4 MB) — usado pelos testes e por mídia inline no `ae.importAep` (`media: [{name, data, mime}]`).

### 1.3 genesys-export.jsx (ponte do AE de desktop)
- `genesys-export.jsx` (no diretório do patch, **não vai para o app**): script ExtendScript (ES3 — sem `const`/`let`, sem `JSON` nativo, com serializador próprio) que roda no After Effects de desktop via File > Scripts > Run Script File e exporta o projeto aberto como JSON no formato `genesys-aep-json` v1: comps, camadas (tipo, nome, in/out em quadros, transform + keyframes, efeitos com matchName + params + keyframes, blending, pai, máscaras), footage (nome + caminho original). O JSON é a alternativa ao parser binário quando o .aep for complexo demais.
- Conversão de easing: `outTx = influênciaOut/100 × (tPróx − t)`, `outTy = velocidadeOut × outTx` (idem para `inTx`/`inTy`) — a mesma convenção do `.ffx` da V16; o importador usa o 1º componente da tangente para o easing.
- O script é defensivo: cada camada/propriedade/efeito que falha vai para o array `warnings` do JSON e a exportação continua. Blending mode sai como `Normal`/`Add`/`Multiply`/`Screen`/`Overlay` ou `Outro(<código>)` (tabela parcial do guia de scripting — o importador trata qualquer outro valor como "sem equivalente", com aviso).
- **Não testado contra um After Effects real** — só o FORMATO do JSON foi validado (JSON sintético em Node, §4). O teste no Poco com um `.aep` real + o `.jsx` rodado no AE de desktop fica para o WIZE.

### 1.4 Novos RPCs (`genesys-native-api.js`)
| RPC | Entrada | Saída |
|---|---|---|
| `ae.importAep` | `{data: base64, fileName, compIndex?, compName?, media?: [{name, data, mime}]}` | `{report, state}` — relatório `{kind:'aep', fileName, title, summary, projectId, projectName, ratio, res, fps, durationSeconds, comp, otherComps, layers:[{name, type, genesysType, genesysId, start, duration, status, mediaFile, mediaStatus, transform, applied, unsupported, ignored, warnings}], relink:[{layerId, layerName, fileName, kind, status}], effectsApplied, effectsUnsupported, warnings, expressions, unknownChunks, unknownChunkCount, footage}` + estado do motor após `refresh()` |
| `ae.importAepJson` | idem (`data` = base64 do JSON UTF-8) | idem, com `kind:'aep-json'` |
| `ae.relinkMedia` | `{layerId, data: base64, fileName, mime?}` | `{relinked:{layerId, mediaId, mediaKind, fileName, sourceDuration}, state}` |
| `file.begin` kind `relink` | `{kind:'relink', layerId, name, mime}` + `file.append`/`file.finish` | `file.finish` → `{relinked, state}` |

## 2. Arquivos tocados
| Arquivo | Mudança |
|---|---|
| `ui/ae-aep.js` (NOVO, 624 linhas) | `window.AeAep`: parser .aep (AEP-SYN-1) + parser JSON + construtor de projeto + relink |
| `ui/engine-host.html` | +1 linha: `<script src="ae-aep.js"></script>` entre `ae-import.js` e `genesys-native-api.js` |
| `ui/genesys-native-api.js` | +49 linhas: `file.begin` kind `relink` + ramo relink no `importFile` + helpers `aeAepHost`/`aeRelink`/`aeImportAep` + 3 RPCs `ae.*` |
| `android/.../migration/NativeWorkspace.kt` | +111 linhas: estados `aepRelink`/`aepRelinkOpen`/`aepZipMedia`, `aepPicker` (.aep/.zip/.json), `aepRelinkPicker` (múltiplo), `pickAep`, `uploadRelinkBytes`, `relinkZipMedia`, `unzipAep`, `dropRelinked`, entradas no menu, diálogo de relink, `aeAepReportText` + desvio em `aeReportText` |
| `genesys-export.jsx` (NOVO, no patch) | script do AE de desktop — não entra no app |
| `ui/ae-import.js`, `ui/ae-data.js`, `ui/gpu-data.js`, `ui/effects-data.js`, `ui/genesys-render-core.js`, `ui/index.html` | **não tocados** (byte-idênticos ao pós-V16; `index.html` nunca é escrito pelo script) |

## 3. Cobertura do parser (honesto)
- **.aep binário (AEP-SYN-1):** validado contra **dois .aep sintéticos** construídos em Node (§4). O vocabulário real do `.aep` (chunks de item/camada do AE fora do subconjunto) **não foi validado contra amostras reais** — chunks desconhecidos são registrados no relatório (fourcc + tamanho + profundidade, máx. 40 listados + contagem total) para diagnóstico, e a importação continua. **Um .aep real pode trazer chunks que este parser não reconhece** — nesse caso o relatório mostra "Nenhuma composição encontrada" (se faltarem os chunks de comp) ou comps/camadas parciais, com a lista de desconhecidos para a próxima versão. **A validação contra .aep reais do WIZE fica para o teste no Poco.**
- **JSON do genesys-export.jsx:** validado contra um JSON sintético no formato exato do script (mesmo conteúdo do .aep sintético 1 — os modelos parseados são semanticamente iguais). O `.jsx` em si **nunca rodou num After Effects real** (não há AE aqui): nomes de propriedade, `matchName` e o comportamento de `keyOutTemporalEase`/`keyInTemporalEase` seguem a documentação pública do ExtendScript.
- **O que o parser NÃO cobre (ainda):** pré-comps aninhadas (não expandidas), máscaras (lidas, sem suporte), expressões (V20), modos de mesclagem por camada, luzes do AE, Ponto de Interesse/Zoom da câmera, footage com `time remapping`, marcadores, áudio com keyframes de volume, comps com mais de 1 item de footage com o mesmo nome (o relink casa pelo nome — o primeiro placeholder com aquele nome recebe a mídia; os demais ficam pendentes).

## 4. Testes (resumo — detalhe em `work/TEST_LOG.md`)
- Parser: **85 OK, 0 falhou** — `.aep` sintético 1 (1 comp 1080×1920 @30fps, 3 camadas: footage com Position de 2 chaves + Gaussian Blur com 2 chaves, texto com máscara de 4 vértices, nulo parenteado com efeito de 2 chaves; chunk desconhecido `zzzz`), `.aep` sintético 2 (7 camadas: adjustment, sólido, áudio, câmera com X Rotation, precomp, luz, footage com blending Add + expressão; 2ª comp), JSON sintético (mesmo conteúdo do binário — modelos equivalentes), erros (magic inválido, sem comps, JSON inválido, formato errado), helpers (`ratioFor`/`resFor`/`guessMediaKind`/`hexFromRgba`/`fontFor`).
- Construção do projeto: **99 OK, 0 falhou** — projeto criado (ratio/res/fps certos), ordem invertida das camadas, transform com chaves (frames 0/30, curva `cubicBezier` no eixo Y e `hold` no X), gaussian-blur radius 3,2 com 2 chaves, texto (size 32, fonte mapeada), nulo parenteado (`apParent`), adjustment com Levels aplicado no sólido ABAIXO (channel Red→1, gamma 1,2), câmera com chaves em `rx` (frames 0/48 @24fps), 1 `pushUndo`, relatório (relink, avisos de máscara/blending/expressão, `zzzz`, outras comps), seleção de comp por nome.
- Ponta a ponta (RPCs): **40 OK, 0 falhou** — `ae.importAep` (binário e com mídia inline), `ae.importAepJson`, `ae.relinkMedia` (RPC único), `file.begin`/`append`/`finish` kind `relink` (em blocos), regressão V16 (`ae.importFfx` e `ae.readAex` com o **ZT AutoShader2.aex REAL**: "0 de 1 efeito(s) já rodam no Genesys"), erros (`.aep` inválido, JSON inválido, relink em camada inexistente, `file.begin` relink sem `layerId`).
- Defeitos encontrados e corrigidos durante os testes: (a) chunks `fname`/`fpath`/`fkind` tinham 5 letras — fourcc tem 4 (`ffnm`/`ffph`/`ffkd`); (b) o `valu` de string do builder sintético estava sem o u32 de comprimento que o `parseValu` da V16 espera; (c) o `kind` do relink é adivinhado pela extensão do NOME do arquivo, não pelo conteúdo.

## 5. Limitações conhecidas
- Cadeia fresca (clone) pendente — ver §0.
- Validação contra `.aep` reais e contra o AE de desktop rodando o `genesys-export.jsx` pendente — teste no Poco.
- Sem store de presets; sem avaliador de expressões; sem máscaras; sem blending por camada; sem pré-comp aninhada; relink casa por nome de arquivo (nomes duplicados ficam pendentes).
- `.aep` **nunca é executado** — só lido (RIFX/JSON). Efeitos do AE continuam sendo reimplementados um a um (roadmap autorizado 07/12/2026).
