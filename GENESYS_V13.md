# Genesys V13 — Polimento de sensação (Fase 1)

**Data:** 07/12/2026. **Base:** repo `mateusrprj-prog/Genesys`, branch main, HEAD `0f9d910`
(V12 completa). Cadeia: `ci/apply-v6.py → v7 → v8 (corrigido) → v9 (corrigido) → v10 →
v11 → v12 (revisado) → apply-v13.py` (novo). ZIP base `genesys-build.zip`, hash travado
`009f326aa9981f67b0ae595a4e5b7eb8dc294610` — **não alterado**.

**Escopo:** somente a Fase 1 do plano `Genesys_V13_Polish.md` (§4.1, itens X1–X12) +
o renome trivial do §7.5 ("Meus efeitos" → "Aplicados nesta camada"). Aprovado pelo
WIZE em 07/12/2026 ~19:07. **V13 original subida em 07/12/2026 ~19:30**
(`ci/apply-v13.py` + este doc, commit `90e10e6`; `android.yml` pelo navegador,
commit `834b87f`) — **mas o build falhou** (run 47935236261, ver "Correção do build"
abaixo). **Correção nº 1 subida em 07/12/2026 ~20:09** (commit `a87c897`) — o build
falhou de novo (run 47941466271, ver "Correção do build nº 2" abaixo), com 1 erro
novo. **A correção nº 2 NÃO foi subida** — aguardando aprovação do WIZE para subir
`ci/apply-v13.py` corrigido + este doc atualizado (mesmo caminho, novo commit);
`android.yml` **não muda** (o workflow já está certo).

## Correção do build (07/12/2026)

**O que aconteceu:** o build da V13 falhou na run 47935236261 (head `834b87f`),
passo 23 "Compile app and instrumentation tests", task `:app:compileDebugKotlin` —
**10 erros, todos em `NativeWorkspace.kt`**. Os overlays V6–V13 aplicaram sem erro;
o problema era só código Kotlin gerado pela V13 que não compila. A contagem de
chaves/parênteses da V13 original estava balanceada (1075/1075) — **balanceado não
é o mesmo que correto**: uma chave no lugar errado ainda soma zero.

**As 4 correções (só `apply-v13.py` + este doc; escopo X1–X12 inalterado):**
1. **Miniatura do card de projeto (216:843)** — `val thumb by produceState` é
   propriedade delegada e o Kotlin não faz smart cast dela: `if(thumb!=null)Image(thumb,…)`
   virou `val t=thumb;if(t!=null)Image(t,…)` (X6).
2. **Popover do preview (255:17, + cascata 256:21/257:21)** — o `AnimatedVisibility`
   estava dentro do `Box` do preview, que está dentro de um `Row`: o compilador
   resolve para `RowScope.AnimatedVisibility` e falha ("cannot be called in this
   context with an implicit receiver"). Extraído para o `@Composable`
   `PreviewMenuPopover(visible, onDismiss, content)` — sem `RowScope` no escopo,
   resolve para o `AnimatedVisibility` comum. Fade de 200 ms e layout idênticos; o
   scrim (fundo que fecha ao tocar) mudou para dentro do wrapper (X2/X7).
3. **Clique do `Tile` (383:88)** — `.clickable(interactionSource=src,enabled=…,
   onClick=…)` não casa com nenhum overload: o que recebe `interactionSource`
   exige `indication` (sem default). Virou `indication=null` — o feedback de pressão
   já é o scale animado, então não há ripple perdido (X1).
4. **Régua de parâmetros (555:704–874)** — o one-liner tinha um `}` a mais e faltava
   o `)` que fecha `detectHorizontalDragGestures`, deixando o `detectTapGestures`
   do duplo toque fora do bloco `pointerInput` (fora de contexto suspend). A régua
   foi **reescrita em várias linhas**, com o aninhamento visível. Comportamento
   idêntico: inércia ao soltar, tick háptico, duplo toque = padrão (X8).

**Efeito no arquivo gerado:** `NativeWorkspace.kt` ganha **+35 linhas** em relação à
V13 original (régua 1→30 linhas; wrapper `PreviewMenuPopover` +7; call site do
popover −1). `genesys-native-api.js` não muda. Guardas do script intactos (2ª
execução falha; pré-V12 falha). **Verificação por execução** (cadeia completa,
`prepare_assets.py`, `node --check`, guardas, marcadores) **fica com o pai** — o
coordenador da correção foi bloqueado pelo check de risco de execução, como na V12,
e verificou só por leitura rigorosa (âncoras conferidas linha a linha contra o
arquivo pós-V12; balanço de chaves/parênteses traçado na régua reescrita e no
wrapper; sintaxe Python do script conferida com `compile()`). A compilação Kotlin
de verdade só acontece no GitHub Actions após o upload.

## Correção do build nº 2 (07/12/2026)

**O que aconteceu:** o build da correção nº 1 falhou na run 47941466271 (nº 32, head
`a87c897`), mesmo passo 23, mesma task `:app:compileDebugKotlin` — mas com **apenas
1 erro, novo**: nenhum dos 10 erros anteriores reapareceu, então a correção nº 1
funcionou. O erro é `NativeWorkspace.kt:973:148 Unresolved reference 'toPx'`.

**Causa-raiz:** o lift do clipe da timeline (X2 — ao pegar o clipe ele cresce 1.02×
e ganha sombra) chama `8.dp.toPx()` num argumento de `Modifier` (`.graphicsLayer(…
shadowElevation=if(lifting)8.dp.toPx() else 0f)`), fora de qualquer escopo Density —
`Dp.toPx()` exige receptor Density, daí "Unresolved reference". É código da V13
original, que estava **escondido atrás dos erros de sintaxe da linha 555** na run
nº 31: com a sintaxe quebrada, o compilador nem chegava a analisar esse trecho. A
correção nº 1 não tocou essa linha (o diff cadeia × work/ antigo mostrou só as 4
regiões corrigidas). (O caminho do log diz `java/com/genesys/app/`, mas esse arquivo
não existe — há um só `NativeWorkspace.kt`, em
`android/app/src/main/kotlin/app/genesys/migration/`.)

**A correção (só `apply-v13.py` + este doc; escopo e comportamento inalterados):**
`shadowElevation=if(lifting)8.dp.toPx() else 0f` virou
`shadowElevation=if(lifting)with(LocalDensity.current){8.dp.toPx()} else 0f` — a
forma inline, com uma única mudança dentro do `rep` que já existia. O `with(…)` é
o mesmo padrão já usado no arquivo (linhas 549, 687–689, 947), e o
`import androidx.compose.ui.platform.LocalDensity` já estava lá (linha 39). A
alternativa (içar `val liftShadow=…` perto do estado `lifting`) exigiria um segundo
`rep` e um novo estado para um valor usado uma única vez — mais âncoras, mais
risco, nenhum benefício. O lift continua igual: scale 1.02 + sombra de 8.dp ao
pegar o clipe, 0f ao soltar.

**Auditoria de todos os `toPx` do arquivo gerado:** conferido cada ocorrência por
leitura — todas as demais estão em escopo Density válido: `drawBehind`/`Canvas`
(DrawScope: 216, 248, 603–606, 623, 669, 673–678, 714–740, 835, 837, 864, 899, 957,
976, 984) ou `with(LocalDensity.current)` / `with(density)` (549, 687–689, 947;
`density` é `LocalDensity.current`, linha 921). O compilador confirma: com a
sintaxe corrigida, ele analisou o arquivo inteiro e reportou só esse 1 erro
("1 error and 3 warnings" — os warnings são Node.js 20 depreciado, falta de
relatório de teste e setup-java v4 depreciado).

**Efeito no arquivo gerado:** nenhuma mudança de linha — a correção é na mesma
linha 973, só mais comprida. `NativeWorkspace.kt` continua com **1041 linhas**
(o "→1042" da correção nº 1 estava errado: a verificação por execução da correção
nº 1 confirmou 1006+35=1041). `genesys-native-api.js` não muda. Guardas do script
intactos. **Verificação por execução feita pelo coordenador** (cadeia completa a
partir de base fresca, `prepare_assets.py`, `node --check`, guardas, marcadores,
segunda cadeia reproduzindo o work/ byte a byte — ver TEST_LOG): passou em tudo.
A compilação Kotlin de verdade só acontece no GitHub Actions após o upload.

## O que mudou por item

### X1 — Feedback em tudo
- `Bar` e `Tile` reescritos: escala ao pressionar (`pressScale`, `animateFloatAsState`),
  tick háptico no toque, nome por toque longo (`v13HoldName`: Toast + háptica de
  `LongPress`) nos ícones sem rótulo, alpha 0.35 (Bar) / 0.4 (Tile, cartões de efeito)
  quando desabilitado.
- Undo/redo do transporte agora usam `canUndo`/`canRedo` reais do motor (snapshot) e
  ficam com alpha 0.35 quando indisponíveis.
- Aba ativa (Transformação) em negrito + cor de destaque (as abas do Adicionar já eram).
- `keepScreenOn` durante o play (a tela não apaga no meio da reprodução).

### X2 — Animações
- `AnimatedVisibility` (slide + fade, ~300 ms) na entrada do navegador de efeitos e dos
  painéis inferiores; fade no menu do preview; `Crossfade` na busca da Home.
- Clipe "levanta" (escala 1.02 + sombra) enquanto é arrastado.
- Limite conhecido: a animação de **saída** do navegador não toca — o `if(fxBrowser)`
  remove o ramo de uma vez. Entrada anima; saída some na hora.

### X3 — Textos sem corte
- Cartões de Destaques maiores (150 dp de largura, imagem 168 dp) e nome completo em
  até 2 linhas com reticências; miniaturas de efeito 64→72 dp.
- Contagem do catálogo unificada em **1212 suportados** em todas as telas ("catalogados"
  removido; "1508" e selos "NOVA" não existiam no código pós-V12 — nada a remover).
- Nomes de clipe, rótulos de proporção ("9:16" não quebra mais), última linha do painel
  de parâmetros (padding inferior 10→18 dp) e botão "Importar link ou…" com reticências.

### X4 — Timeline básica
- Régua de 42 dp com rótulos de tempo (`MM:SS` a cada 5 passos) e ticks de 3 alturas;
  gutter acompanhando (14→42 dp); playhead com a altura nova.
- Clipe oculto com alpha 0.55 (antes parecia igual ao visível).
- Estado vazio: "Toque em + para adicionar sua primeira camada".
- Botão + no estilo do original: área de toque 73 dp, disco 47 dp com borda de 1.8 dp
  na cor de destaque, sombra 4 dp, ícone na cor de destaque + `HoldName`.

### X5 — Estados vazios guiados
- Timeline (X4), efeitos aplicados ("Nenhum efeito. Toque em + para adicionar."),
  Home (título 24 sp em negrito + explicação + botão "Criar meu primeiro projeto" com
  seta de 56 dp), busca sem resultado ("Nenhum resultado para 'X'" + "Limpar busca"),
  navegador de efeitos ("Nada encontrado para 'X'").

### X6 — Home rápida
- Busca vira lupa de 24 dp com `Crossfade` para o campo, que abre com autofocus.
- Miniatura com fundo xadrez + ícone de placeholder visível (28 dp) enquanto carrega;
  decodificação em `Dispatchers.Default` com cache de 64 entradas (`v13ThumbCache`).
- "0KB" escondido; projetos agrupados por data com cabeçalhos em pt-BR
  ("7 de dezembro de 2026").

### X7 — Preview e play
- "Tela cheia" agora é de verdade: abre um `Dialog` em tela cheia com o frame atual e
  botão X (antes só trocava o zoom `previewFit` 1f↔0.75f — um zoom falso).
- Abrir o navegador de efeitos pausa o play e restaura ao fechar, se estava tocando.
- Selo "✓ aplicado" otimista: aparece na hora ao adicionar (`fxJustAdded`), sem
  esperar o refresh do motor.
- O trilho do preview continua com rótulos de texto (tirar os rótulos e deixar só
  ícones é trabalho da Fase 2/S4 — fora do escopo).

### X8 — Régua de parâmetros
- Unidade no chip e no valor (heurística Kotlin: "°" para ângulos — rotação, graus;
  campo `unit` real no esquema do motor é pendência, ver abaixo).
- Inteiros sem decimais (`fxFmtParam`); duplo toque na régua volta ao valor padrão
  (`def` do motor, novo campo em `effects.params`; sem `def`, volta ao mínimo).
- Tick háptico por marca da régua; inércia ao soltar o arraste (desaceleração em
  coroutine, depois commit); aviso duplicado de keyframes removido do ramo só-leitura
  (o aviso da linha da régua continua).

### X9 — Exportação
- Cada opção de FPS mostra o número: "Baixo (N fps)", "Reduzido (N fps)",
  "Cheio (N fps)".
- Progresso real com %: o diálogo mostra `LinearProgressIndicator` determinado
  (polling de `export.progress` a cada 300 ms, lendo a largura de `#expProg` no DOM)
  enquanto `export.run` está em andamento.
- Tela de sucesso com nome, tamanho, duração e formato. Erro em `AlertDialog`
  ("Falha na exportação") em vez de texto no rodapé.
- **Limite:** os botões Abrir/Compartilhar não foram implementados — `saveOutput`
  retorna só `'saved'` e não guarda URI do arquivo. A tela de sucesso tem só OK.

### X10 — Criação de projeto
- Resoluções: 2160p/1440p/1080p/720p/**540p**/360p/**270p**/**180p** (480p saiu da UI;
  o validador JS continua aceitando 480p para projetos antigos).
- FPS: **12/15/18/20**/24/25/30/48/50/60/90/120.
- Padrão novo: **2160p / 120 fps** (lembrar a última escolha é pendência — não há
  onde persistir a preferência nesta camada).
- Cores locais do diálogo migradas para o tema `Am` (`SheetBg`→`Am.SheetBg`,
  `SheetField`→`Am.Field`, `Coral`→`Am.Accent`, `OnCoral`→`Am.OnAccent`).

### X11 — Carregamento
- Skeleton de 3 cartões na Home enquanto `!ready` (nunca mais mostra "Nenhum projeto
  ainda" antes de terminar de carregar); skeleton do preview ("Carregando preview…")
  até o primeiro frame; spinner nas listas de parâmetros.
- Erro do motor com botão "Tentar novamente" (recarrega a lista de efeitos);
  "sem parâmetros" agora é distinto de "falha ao carregar" (`fxParamError` + retry).

### X12 — Barra superior
- Nome do projeto editável inline: tocar o título abre o campo; Done confirma via
  `projects.rename` + refresh.
- Título do painel quando aberto ("Ferramentas da camada", "Mover e transformar",
  "Efeitos", "Opacidade", "Pincel livre", "Tempo e organização", "Adicionar");
  formato "Projeto — Camada" quando há camada selecionada.
- Exportar virou pílula laranja (28 dp, `Am.Accent`); undo/redo com `canUndo`/`canRedo`
  + alpha 0.35; indicador "Salvo HH:MM" atualizado a cada refresh; botão X no
  cabeçalho do painel.

### Extra (§7.5)
- "Meus efeitos" → **"Aplicados nesta camada"** em todas as telas (3 strings de código
  + 2 comentários). As 3 artes do WIZE continuam (`ui/fxuser/`, ciclo `(p%3)+1`).

## Arquivos tocados
- `android/app/src/main/kotlin/app/genesys/migration/NativeWorkspace.kt` (+79 linhas na V13 original: 928→1007; **+35 na correção nº 1 do build: →1041** (confirmado por execução; o "1042" do doc estava errado); **correção nº 2: +0 linhas** — só a linha 973 ficou mais comprida)
- `ui/genesys-native-api.js` (+1 linha: 93→94)
  - snapshot com `canUndo`/`canRedo`; `validateSettings` aceita 180/270/540p;
    `effects.params` devolve `def`; `exportNative` devolve `{format, name, size, duration}`;
    novo RPC `'export.progress'`.
- `genesys-render-core.js` — **intocado** (a V13 não precisa de mudança no render-core).
- `ui/index.html` — **intocado** (exigência do `prepare_assets.py`).
- `ui/engine-host.html` — **intocado**.
- `android.yml` — só as 3 mudanças V13: path `ci/apply-v13.py`, passo V13 após o V12,
  artefato `Genesys-V13-source`. Hash travado e passos V6–V12 intactos.
- Nenhum asset novo; nada de `fxcat/` (as 36 imagens da V11 continuam fora).

## Limitações e pendências
1. **Preview continua sendo foto via bridge (~10 fps)** — preview ao vivo é Fase 3,
   fora de escopo. O polimento é ao redor das fotos, não no canvas.
2. **Abrir/Compartilhar após exportar** — precisa que o motor guarde a URI do arquivo
   exportado (`saveOutput` hoje não retém nada). Pendência de motor, não de UI.
3. **Exportar em 1440p/2160p** — o select `#expRes` do DOM só tem 720p/1080p; subir a
   resolução exigiria opção nova no DOM do `engine-host.html`. Lista de exportação
   continua 720/1080.
4. **Campo `unit` no esquema de parâmetros do motor** — `gpu-data.js` não tem `unit`;
   a unidade "°" é heurística Kotlin. Um campo real no motor deixaria X8 completo.
5. **Lembrar última escolha de criação** (resolução/FPS) — sem store de preferências
   nesta camada; padrão fixo 2160p/120fps por enquanto.
6. **§6 do plano (rechecar no vídeo do WIZE)** — o vídeo de uso normal dele **ainda
   não chegou**; os itens §6 seguem pendentes e nenhum sintoma foi inventado.
7. **Perspectiva em mídia é afim de 3 cantos** (limitação herdada da V9): o 4º canto
   desvia levemente sob inclinação forte.
8. **Animação de saída do navegador** não toca (X2); **trilho do preview com rótulos**
   (X7) e **navegação falsa na Home** (H1/H2) são Fase 2 — fora de escopo, como
   aprovado.

## Upload da correção nº 2 (quando o WIZE aprovar)
1. Subir `ci/apply-v13.py` **corrigido (nº 2)** + `GENESYS_V13.md` atualizado pelo conector
   (mesmo caminho `ci/apply-v13.py`, novo commit substituindo o arquivo — o
   workflow já aponta para ele, então o push dispara o build sozinho).
2. `android.yml` **não muda** — o workflow já tem o passo V13 e o artefato
   `Genesys-V13-source`.
3. Acompanhar o build até o APK no artefato `Genesys-Android-emulator-validated`.

## Upload original e correção nº 1 (já feitos, para registro)
1. `ci/apply-v13.py` + `GENESYS_V13.md` subiram pelo conector (commit `90e10e6`).
2. `.github/workflows/android.yml` atualizado pelo navegador (commit `834b87f`) — só
   as 3 mudanças V13.
3. O commit do workflow disparou o build (run 31), que **falhou** na compilação
   Kotlin — ver "Correção do build" acima.
4. Correção nº 1 subiu pelo conector (commit `a87c897`, `ci/apply-v13.py` +
   `GENESYS_V13.md`); o push disparou o build (run 32), que **falhou de novo** com
   1 erro novo — ver "Correção do build nº 2" acima.
