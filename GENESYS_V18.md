# Genesys V18 — Motor de scripts + API do After Effects

## §0. Estado da verificação (leia primeiro)

**A verificação por execução da cadeia com CLONE FRESCO foi
CONCLUÍDA pelo coordenador em 08/12/2026 ~02:30 -03**, sob
autorização explícita do WIZE ("Pode rodar a verificação", 23:25,
07/12/2026): cadeias 1 e 2 (clone fresco, HEAD `e06f8ad9`, hash
`009f326a` OK) — V6→V18 exit 0, `node --check` OK nos 8 JS,
`prepare_assets` exit 0, `index.html` byte-idêntico, guardas OK,
diff cadeia × `work/` **8/8 byte-idêntico**; testes Node re-rodados
contra a árvore da cadeia 1: `test-script.js` **180 OK, 0 FALHOU**,
`test-e2e.js` **48 OK, 0 FALHOU**. Detalhes em
`work/TEST_LOG.md` §0. **V18 VERIFICADA POR EXECUÇÃO.**

O que FOI verificado por execução (nesta máquina, sobre arquivos próprios
e sobre a árvore pós-V17 verificada):

- Motor de scripts + API (`test-script.js`): **180 OK, 0 FALHOU** — API
  completa contra o motor real (AP, ae-data, gpu-data, AeImport) em
  harness Node `vm`, com host mock em memória.
- RPCs ponta a ponta (`test-e2e.js`): **48 OK, 0 FALHOU** — os 6 RPCs
  `ae.*` contra o `genesys-native-api.js` **gerado pelo smoke**, mais
  regressões V17 (`ae.importAep`) e V16 (`ae.importFfx`, `ae.readAex`
  com o .aex REAL do ZT AutoShader 2).
- Smoke do `apply-v18.py` sobre árvore pós-V17 mínima (montada de
  `~/workspace/genesys-v17-patch/work/`): **exit 0**; `ui/ae-script.js`
  **byte-idêntico** ao arquivo testado; `node --check` OK em
  `ae-script.js` e `genesys-native-api.js`; 2ª execução **falha**
  (guarda V18); aplicação sobre árvore pós-V16 **falha** (guarda de
  marcadores V17); marcadores V6–V17 preservados; `fxcat` ausente;
  balanço Kotlin **0/0/0** antes e depois.
- `node --check` OK em `ae-script.js` (fonte) e `ci/apply-v18.py` ==
  `apply-v18.py` (byte-idêntico, `cmp`).

Detalhes em `work/TEST_LOG.md`.

## §0.1. Correção do build (08/12/2026) — DOIS erros de sintaxe Kotlin da V18

**O build das V14–V20 falhou por causa desta versão.** Run nº 34
(head `5311f3b4`, 08/12/2026 ~07:40 -03): task
`:app:compileDebugKotlin` FAILED. A causa-raiz são **dois** erros de
sintaxe no `NativeWorkspace.kt` gerado, **ambos introduzidos pela
V18** (a V13 passou verde na run nº 33; V19 e V20 não tocaram nesses
trechos — confirmado por diff dos snapshots pós-V17→V20). O resumo do
log lido pelo navegador citou só o erro da linha 954; o segundo erro
(linha 667) foi achado ao compilar o arquivo com o kotlinc **2.0.21**
— a mesma versão do build (`build.gradle`: `org.jetbrains.kotlin.android
version '2.0.21'`).

**Defeito 1 — linha 954 (numeração pós-V20): falta `;` em
`aeScriptReportText`.** O `else` da função terminava assim:

```kotlin
...b.append(": "+e.optString("message"));}b.append("\n")}
```

O `if(e!=null){...}` no meio da linha fecha com `}` e a próxima
instrução (`b.append("\n")`) vem **na mesma linha sem `;`** — em
Kotlin duas instruções na mesma linha precisam de `;` como separador.
Sem ele, o parser trata o `if` como expressão e quebra: `'if' must
have both main and 'else' branches when used as an expression`
(954:100), `Unresolved reference 'b'` (954:217) e `Syntax error:
Expecting an element` (954:218). **Correção:** um `;` inserido —
`..."));} ;b.append("\n")}`.

**Defeito 2 — linha 667 (numeração pós-V20): `;;` na junção V17/V18.**
O fragmento `KT_V18_MENU` começava com `;` e era inserido logo após
o botão "Relinkar mídia" da V17, cujo texto já terminava com `;` —
o resultado era `...faltando)")}` + `;;` + `TextButton("Scripts do
AE")`. Em Kotlin `;;` é erro de sintaxe: `Unexpected tokens (use
';' to separate expressions on the same line)` (667:1081; o erro em
667:1221 é cascata do mesmo `;;`). **Correção:** o `;` inicial do
`KT_V18_MENU` foi removido — o `;` da âncora V17 já é o separador.

**O que mudou:** só `apply-v18.py` (+ cópia byte-idêntica em
`ci/apply-v18.py`) — exatamente 2 caracteres: 1 `;` removido no
`KT_V18_MENU`, 1 `;` adicionado no `KT_V18_REPORTTEXT`. Nenhum outro
overlay foi alterado; nenhum escopo mudou; `ui/index.html` intocado;
`fxcat/` não reintroduzido. Os snapshots `work/` do Kotlin da V18,
V19 e V20 foram regenerados (2 linhas cada) porque derivam da saída
da V18 — os `apply-v19.py`/`apply-v20.py` não foram tocados.

**Verificação (detalhes em `work/TEST_LOG.md` §6):** duas cadeias
frescas (clone, HEAD `5311f3b4`, hash `009f326a`) V6→V20 com o V18
corrigido — exit 0 nos 15 overlays; `node --check` OK nos 10 JS;
`prepare_assets` exit 0; `index.html` byte-idêntico; guardas OK (2ª
execução falha; árvore pré-V17 falha); `work/` reproduzido
byte-idêntico nas duas cadeias; balanço Kotlin 0/0/0; e o arquivo
gerado foi compilado com o kotlinc **2.0.21** (versão do build):
**zero erros de sintaxe** — os únicos erros restantes são
`unresolved reference` de classes Android/Compose, que só existem
com o classpath do Gradle (o build real as tem). Nada subiu ao
GitHub nesta correção; o upload é trabalho do chat principal.

## §1. Escopo

1. **API do AE em JS (`ui/ae-script.js`, novo, 1570 linhas):** o
   subconjunto central da API ExtendScript do After Effects operando
   sobre o estado REAL do motor Genesys (projetos, comps, camadas,
   `fxStack`, `paramKeys`). Tabela completa no §2.
2. **Executor de scripts:** arquivos `.jsx` (texto) rodam no motor JS
   do WebView com o objeto `app` injetado + shims do ExtendScript.
   `.jsxbin` (bytecode, magic `@JSXBIN@`) **NÃO executa** — rejeitado
   com: "o Genesys não executa .jsxbin compilado — use o .jsx fonte".
3. **Ponte `evalScript` estilo CEP:** `CSInterface.evalScript` (a mesma
   interface que uma extensão CEP usaria no desktop) chama o executor —
   base do painel CEP da V19. Ver §4.
4. **UI Kotlin ("Scripts do AE"):** seletor de arquivo `.jsx`
   (OpenDocument, padrão V14/V16/V17), botão "Scripts do AE" no painel
   de efeitos + entrada no menu, lista de scripts instalados
   (persistida em localStorage, como os Pedidos da V16), executar,
   remover, editar, ver saída/erros (console com `$.writeln` + erros
   com linha), editor simples de script (nome + código + Executar/
   Salvar). 6 RPCs novos no padrão dos existentes. Ver §5.
5. **Testes:** scripts `.jsx` sintéticos contra o motor real (harness
   Node) + RPCs ponta a ponta. Validação com scripts reais do WIZE
   (ex.: AutoSway, Motion Bro) fica para o teste no Poco — documentado
   como pendência no §8.

Decisão de arquitetura: o motor do Genesys **JÁ é JS numa WebView** —
a API foi implementada EM JS no mesmo ambiente. Não foi embutido
QuickJS (o WebView já tem motor JS). Scripts `.jsx` são JavaScript
(ExtendScript ES3) e rodam com shims para o específico do ExtendScript.

## §2. Tabela da API (por objeto/método)

Legenda: ✅ implementado · ⚠️ parcial (comportamento documentado) ·
❌ não suportado (erro claro, nunca silencioso nem valor inventado).

### app

| Membro | Estado | Notas |
|---|---|---|
| `app.version` | ✅ | `'18.0'` (versão do Genesys) |
| `app.name` / `app.buildName` | ✅ | `'Genesys'` |
| `app.isoLanguage` | ✅ | `'pt-BR'` |
| `app.project` | ✅ | projeto ativo (ver abaixo) |
| `app.activeItem` | ✅ | comp ativa (ou null) |
| `app.newProject()` | ✅ | cria e abre projeto vazio |
| `app.beginUndoGroup(name)` / `app.endUndoGroup()` | ✅ | aninha; 1 `pushUndo` por execução de script; desbalanceado → aviso |
| `app.open()` / `app.quit()` / `app.executeCommand()` | ❌ | "não suportado no Genesys" |

### app.project (Project)

| Membro | Estado | Notas |
|---|---|---|
| `items` (coleção 1-based) | ✅ | `item(index)`, `items[1]`, `length`, `addComp` |
| `activeItem` | ✅ | comp ativa |
| `numItems` | ✅ | |
| `item(index)` | ✅ | fora da faixa → erro claro |
| `addComp(name, w, h, pixelAspect, duration, frameRate)` | ✅ | proporções 9:16/16:9/1:1/4:3/4:5; fps 1..120 (padrão 30); cria e abre |
| `importFile({file})` | ⚠️ | **só** com `File` virtual entregue ao script; demais casos → erro claro. A mídia é decodificada ao fim da execução (GM.importBlob é assíncrono e o script é síncrono); a camada fica placeholder até lá; falha vira aviso |
| `save()` | ✅ | autosave do projeto (persist) |
| `close()` | ❌ | "não suportado no Genesys" |
| `file` | ✅ | `null` (o Genesys não tem arquivo .aep no disco) |
| `bitsPerChannel` | ✅ | `8` |

### CompItem

| Membro | Estado | Notas |
|---|---|---|
| `name` | ✅ | get/set (renomeia o projeto) |
| `width` / `height` | ✅ | somente leitura (derivados de ratio/res) |
| `duration` | ✅ | get/set (via `aeDuration` ou computada) |
| `frameRate` | ✅ | get/set, 1..120 |
| `bgColor` | ✅ | get/set |
| `layers` (coleção 1-based) | ✅ | `layer(index\|nome)`, `layers[1]`, `length` |
| `layer(index)` / `layer(name)` | ✅ | |
| `numLayers` / `activeLayer` | ✅ | |
| `addNull()` | ✅ | como no AE: sem argumento; o nome se atribui depois (`nulo.name = "Controle"`) |
| `addText(text)` | ✅ | texto + fonte + tamanho + cor (ver TextLayer) |
| `addSolid(color, name, w, h, pixelAspect)` | ⚠️ | vira forma Retângulo; largura/altura do sólido **sem equivalente** (a forma usa o tamanho da camada) — aviso |
| `addShape()` | ✅ | forma Retângulo |
| `addCamera(name, centerPoint)` | ✅ | câmera 3D (existe desde a V9); `centerPoint` sem equivalente — aviso |
| `addLight(name)` | ⚠️ | **luz NÃO existe no motor** — criada como nulo de controle, com aviso |
| `add(footageItem)` | ✅ | cria camada de mídia a partir de `importFile`; mídia resolvida ao fim da execução |
| `duplicate()` / `remove()` | ✅ | |
| `openInViewer()` | ❌ | "não suportado no Genesys" |

### Layer

| Membro | Estado | Notas |
|---|---|---|
| `name`, `index` (1-based) | ✅ | |
| `inPoint` / `outPoint` / `startTime` / `duration` | ✅ | mudar `startTime` desloca as chaves |
| `enabled` / `visible` | ✅ | |
| `parent` | ✅ | com `AP.canParent`; ciclo de parentesco rejeitado; pai inexistente → erro |
| `transform.position` / `.scale` / `.rotation` / `.opacity` / `.anchorPoint` / `.rotationX` / `.rotationY` / `.rotationZ` | ✅ | Position em px ↔ fração da comp (Z: px*20/compW, clamp −10..10, incluído dinamicamente quando há track Z ou z≠0); Scale % ↔ multiplicador; Rotation/rotationZ em graus; Opacity % ↔ alpha |
| Escala não-uniforme | ⚠️ | aceita, mas **sem efeito visual**: o motor só tem escala uniforme (`s`); as chaves `sx`/`sy` são guardadas e um aviso é emitido (mesmo comportamento da V16) |
| `Effects` / `effect(name)` | ✅ | ver §2.1 |
| `property(name)` | ✅ | por nome do AE (Position, Opacity, Scale, Rotation, Anchor Point, Rotation X/Y/Z, Source Text, efeitos por matchName) |
| `sourceText` | ✅ | só em camada de texto; demais → erro claro |
| `threeDLayer` | ⚠️ | leitura: true só para câmera; escrita true → erro (o Genesys não distingue camada 2D/3D — rotação X/Y e Z existem em toda camada) |
| `blendingMode` | ⚠️ | leitura `'Normal'`; escrita ≠ Normal → erro (o Genesys sempre mistura como Normal) |
| `locked` / `shy` / `guideLayer` | ⚠️ | leitura `false`; escrita true → erro (não existem no motor) |
| `audioEnabled` | ⚠️ | leitura true só em camada de áudio; escrita incompatível → erro |
| `selected` | ✅ | get/set (seleção do editor) |
| `moveToBeginning` / `moveToEnd` / `moveBefore` / `moveAfter` | ✅ | |
| `duplicate()` / `remove()` | ✅ | |

### Property (transform, efeito, texto)

| Membro | Estado | Notas |
|---|---|---|
| `value` get/set, `setValue` | ✅ | conversão de unidade AE↔Genesys por parâmetro (ver §2.1) |
| `setValueAtTime`, `valueAtTime` | ✅ | tempo em segundos ↔ frame (fps da comp); valor no tempo atual segue a semântica do AE (antes da 1ª chave vale a 1ª) |
| `numKeys`, `keyTime`, `keyValue`, `addKey`, `removeKey`, `nearestKeyIndex` | ✅ | 1-based, como no AE |
| `setTemporalEaseAtKey` | ✅ | `KeyframeEase {speed, influence}` → `'hold'` (influência 0 dos dois lados), `[0,0,1,1]` linear (influência 100) ou cubicBezier (x=influência, y=proporção das velocidades); array para o AP, string para paramKeys (`fxEaseOk` validado) |
| `expression` | ⚠️ | **aceita e GUARDA a string sem avaliar**, com aviso "avaliador de expressões é V20". A API desta versão é a base do avaliador da V20 (FFX_COVERAGE.md §5.4 item 5) |
| `name`, `matchName` | ✅ | |

### TextLayer.sourceText (TextDocument)

| Membro | Estado | Notas |
|---|---|---|
| `text` | ✅ | get/set (até 1000 caracteres, sem `<>`) |
| `fontSize` | ✅ | 4..400 |
| `font` | ⚠️ | mapeada: `mono`→monospace, `serif`→serif, resto→system-ui (o motor não tem seletor de fonte por nome) |
| `fillColor` | ✅ | `[r,g,b]` 0..1 ou hex |

### CameraLayer

| Membro | Estado | Notas |
|---|---|---|
| `transform` (Position, Rotation, etc.) | ✅ | funciona como em qualquer camada |
| `Point of Interest`, `Zoom` | ❌ | "não suportado no Genesys" (a câmera do motor não tem POI/zoom) |

### FootageItem

| Membro | Estado | Notas |
|---|---|---|
| `name`, `width`, `height`, `duration` | ✅ | |
| `file`, `mainSource` | ✅ | referência ao `File` virtual |
| `typeName` | ✅ | `'Footage'` |

### §2.1 Efeitos (`Effects.addProperty(matchName)`)

Mapeamento via `ae-data.js` (141 entradas, V16). Conversão de unidade
AE↔Genesys por parâmetro (`scale`/`offset`/`options` — ex.: Blurriness
50 do AE → radius 3,2 no Genesys, scale 0,064; a leitura devolve a
unidade do AE). Resolução de parâmetro por id do Genesys, rótulo do
catálogo, índice 1-based OU nome do AE via mapa; seletor por nome da
opção do AE via mapa ou por índice; point px→normalizado; color
`[r,g,b,a]` ou hex. Chaves só para slider/spinner/switch (outras tags →
"não suportado").

**Sem entrada no mapa ou indisponível no motor** (ex.: Twixtor):
`registerRequest` (Pedido, como a V16) + erro "não suportado no
Genesys" — nunca silencioso. Dos 147 efeitos do AE mais comuns em
presets .ffx, 92 EXISTEM (62,6%), 30 PRÓXIMOS (20,4%), 25 FALTAM (17%)
— ver `FFX_COVERAGE.md`.

## §3. Sandbox (leia com atenção — honestidade)

O script roda **no mesmo WebView do motor**. O sandbox é **cooperativo,
não uma fronteira de segurança contra autor malicioso determinado**:

- O wrapper é uma `Function` cujos parâmetros **sombream 35 nomes** com
  `undefined`: `window`, `document`, `self`, `top`, `parent`, `frames`,
  `globalThis`, `GenesysNativeApi`, `fetch`, `XMLHttpRequest`,
  `WebSocket`, `Worker`, `localStorage`, `sessionStorage`, `indexedDB`,
  `Function`, `navigator`, `location`, `history`, `crypto`,
  `setTimeout`, `setInterval`, `setImmediate`, `queueMicrotask`,
  `requestAnimationFrame`, `importScripts`, `Notification`,
  `openDatabase`, `webkitIndexedDB`, `caches`. `eval` **não** é
  sombreado de propósito (o wrapper usa o eval real; o eval do script
  resolve nomes pela mesma cadeia sombreada).
- **Modo estrito** (`"use strict"`): `this === undefined` no topo do
  script; `var` não vaza para o global; `return` no topo funciona.
- **Sem acesso** a `GenesysNativeApi` interno, sem `fetch` livre, sem
  ler arquivos do aparelho fora do seletor. `File`/`Folder` leem **só**
  os arquivos virtuais entregues ao script; escrita e diálogos de
  arquivo (`File.openDialog`, `Folder.selectDialog`) são rejeitados
  com "não suportado no Genesys".
- Truques com `({}).constructor` chegam ao construtor `Function`, como
  em qualquer execução de JS na mesma WebView sem iframe — o próprio
  ExtendScript do AE de desktop também não tem sandbox.
- **Regra prática: instale scripts só de fontes confiáveis** (o Nova
  Editor tem a mesma postura: scripts rodam com a API do AE, não com
  acesso ao sistema).

Verificado por teste: `typeof window/document/GenesysNativeApi/fetch`
é `'undefined'` dentro do script; `fetch()` → "is not a function";
`this === undefined` no topo.

## §4. Executor e ponte evalScript (CEP)

### Executor (`AeScript.runScript`)

- `runScript({name, code, files?, host, eval?})` — async, **nunca
  rejeita por erro de script**: devolve `{ok, name, output, warnings,
  alerts, error:{message,line,column}, value}`.
- Pré-processamento: shebang + diretivas `#target`/`#targetengine`
  ignoradas; `#include "arq.jsx"` embutido **só** de arquivos virtuais
  entregues ao script (casamento por nome-base case-insensitive, máx.
  5 níveis).
- Limites: script ≤ 512 KB; ≤ 50 scripts instalados; ≤ 10 arquivos
  virtuais por execução; ≤ ~4 MB por arquivo virtual.
- Erros com linha: erros de execução trazem a linha exata via stack
  (`<anonymous>:L:C`, linha do fonte = L−1); erros de sintaxe são
  localizados por compilação progressiva de prefixos com fechamento
  automático de chaves (melhor esforço — expressões partidas em várias
  linhas podem apontar a 1ª linha da expressão; desiste e devolve
  null se terminar dentro de string/comentário ou >2000 linhas).
- Undo: `touch()` dá `pushUndo` **uma vez por execução** (grupos
  `beginUndoGroup` aninham sem empilhar).
- Identidade estável de wrappers **dentro** da execução (WeakMaps no
  ctx): a mesma camada/comp devolve o mesmo wrapper (`layer.parent ===
  layer` funciona). O cache **não** é reutilizado entre execuções —
  um wrapper de uma execução anterior usaria o ctx descartado (avisos,
  mídia pendente e undo iriam para o lugar errado). Esse foi um bug
  real encontrado e corrigido durante os testes (ver TEST_LOG).
- `$.writeln`/`$.write`/`$.error` → saída do script; `alert` → diálogo
  (registrado em `alerts` + saída `[alerta] ...`); `console.log/info/
  warn/error` → saída do script.
- `CSInterface.evalScript(script, callback)` aninhado: roda o código
  no mesmo executor/ctx (saída, avisos, mídia pendente e undo
  compartilhados com o script externo) e devolve string JSON
  `{ok, value, error, output}` ao callback.

### Modo expressão (`eval: true` — o que `ae.evalScript` usa)

Como no CEP de desktop, `evalScript("app.project.numItems")` devolve
o valor da expressão (`1`), não `null`:

- O executor tenta primeiro compilar o código como expressão
  (`return (fonte)` dentro do mesmo IIFE estrito/sombreado). Se não
  compilar como expressão (ex.: multi-statement), cai para o modo
  statement — o valor passa a ser o do `return` no topo do script (que
  funciona no modo statement), ou `null`.
- Linhas de erro no modo expressão: linha do fonte = L−2 (o fonte
  começa na linha 3 do wrapper).

### CSInterface (base do painel CEP da V19)

- `new CSInterface()` / `CSInterface.evalScript` (estático): mesma
  interface que uma extensão CEP usaria no desktop.
- `getExtensionID()` = `'com.genesys.ae-scripts'`.
- `getHostEnvironment()` = `{appName:'Genesys', appVersion:'18.0',
  appUILocale:'pt-BR', appId:'com.genesys'}`.
- O painel CEP da V19 vai chamar `CSInterface.evalScript` (via
  `ae.evalScript`) para falar com o editor.

## §5. RPCs novos (genesys-native-api.js)

| RPC | Entrada | Saída |
|---|---|---|
| `ae.runScript` | `{name, code, files?}` | `{result, state}` |
| `ae.evalScript` | `{code}` | `{result, state}` (modo expressão) |
| `ae.listScripts` | — | `{scripts:[{name, size, updatedAt}]}` |
| `ae.getScript` | `{name}` | `{name, code}` (erro se inexistente) |
| `ae.installScript` | `{name, code}` | `{scripts}` (valida nome `.jsx`, tamanho, jsxbin, sintaxe sem executar) |
| `ae.removeScript` | `{name}` | `{scripts}` |

`ae-script.js` é carregado em `engine-host.html` entre `ae-aep.js` e
`genesys-native-api.js`. O host da API (`aeScriptHost`) é a cola com o
motor: projetos, `addLayer`, `compSize`, `pushUndo`, `save`, `AP`,
`gpuById`/`supportedFx`/`canRun`/`gpuDefaults`/`gpuValue`/`fxEaseOk`,
`registerRequest` e `importMedia` (GM.importBlob + remoção da camada
temporária — mesmo padrão do relink da V17).

## §6. UI Kotlin ("Scripts do AE")

- **Botão "Scripts do AE"** no painel de efeitos (abaixo de "Pedidos de
  efeitos do After Effects") + **entrada no menu** ("Scripts do AE").
- **Diálogo "Scripts do AE":** lista de instalados (Editar / Executar /
  Remover por item), botão "Instalar .jsx…" (seletor OpenDocument,
  máx. 2 MB no picker; o motor aceita até 512 KB), editor simples
  (campo Nome (.jsx) + campo Código do script, botões Executar e
  Salvar) e área de saída (saída do `$.writeln`, avisos, alertas e
  erros com linha — formatados por `aeScriptReportText`).
- Executar um script instalado busca o código por `ae.getScript` e
  roda `ae.runScript`; o estado é atualizado (`refresh()`).

## §7. Arquivos tocados

| Arquivo | Mudança |
|---|---|
| `ui/ae-script.js` | **NOVO** — motor + API (byte-idêntico ao testado) |
| `ui/engine-host.html` | carrega `ae-script.js` depois de `ae-aep.js` |
| `ui/genesys-native-api.js` | `aeScriptHost` + `aeRunScript` + 6 RPCs `ae.*` |
| `android/.../migration/NativeWorkspace.kt` | estados `aeScript*`, picker `.jsx`, botão, menu, diálogo, `aeScriptReportText` |
| `ci/apply-v18.py` | overlay (este patch; cópia byte-idêntica em `ci/` do patch) |

Não tocados: `ui/index.html`, `ui/gpu-data.js`, `ui/effects-data.js`,
`ui/ae-data.js`, `ui/genesys-render-core.js`, `ui/ae-import.js`,
`ui/ae-aep.js`, `.github/workflows/android.yml` (o patch inclui um
`android.yml` com as 3 mudanças V18 sobre o do patch V17: path
`ci/apply-v18.py`, passo V18 após o V17 com `node --check` de
`ae-script.js` + `genesys-native-api.js`, artefato
`Genesys-V18-source`).

## §8. Limitações honestas e pendências

- **Preview continua foto ~10fps** (Fase 3 da V13, fora desta versão).
- **Expressões não são avaliadas** — `expression` é guardada com
  aviso; o avaliador é a V20 (esta API é a base dele).
- **Luz não existe** no motor — `addLight` cria nulo com aviso.
- **Escala não-uniforme sem efeito visual** — chaves `sx`/`sy`
  guardadas + aviso (motor só tem escala uniforme).
- **Sólido sem largura/altura** — vira forma Retângulo (aviso).
- **Câmera sem POI/Zoom** — erro claro.
- **Blending modes, lock/shy/guide, `app.open/quit`** — erro claro.
- **`.jsxbin` não executa** — use o `.jsx` fonte.
- **Efeitos sem equivalente** (ex.: Twixtor, Fractal Noise, Curves,
  Magic Bullet Looks, Lumetri) — pedido registrado + erro claro; ver
  `FFX_COVERAGE.md` (83% dos 147 efeitos mais comuns importam de
  alguma forma).
- **Sandbox cooperativo** (§3) — não é fronteira contra autor
  malicioso determinado; instale scripts só de fontes confiáveis.
- **Validação com scripts reais do WIZE** (AutoSway, Motion Bro, etc.)
  fica para o teste no Poco — os testes aqui usam scripts `.jsx`
  sintéticos.
- **Verificação por execução da cadeia fresca PENDENTE** (§0) —
  aguardando autorização do WIZE.
- **Exportar 1440/2160p não funciona** apesar de a criação ter padrão
  2160p/120fps (limitação pré-existente, da V13).
- Abrir/Compartilhar após exportar não implementado (o motor não
  retém a URI — limitação pré-existente, da V13).

## §9. Próximos passos

- V19 = painel CEP (usa `CSInterface.evalScript` + `ae.evalScript`
  desta versão).
- V20 = avaliador de expressões (usa esta API como base).
- Teste no Poco com scripts reais do WIZE (AutoSway, Motion Bro).
- Rodar a cadeia fresca (V6→V18) após autorização do WIZE.
