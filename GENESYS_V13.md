# Genesys V13 — Polimento de sensação (Fase 1)

**Data:** 07/12/2026. **Base:** repo `mateusrprj-prog/Genesys`, branch main, HEAD `0f9d910`
(V12 completa). Cadeia: `ci/apply-v6.py → v7 → v8 (corrigido) → v9 (corrigido) → v10 →
v11 → v12 (revisado) → apply-v13.py` (novo). ZIP base `genesys-build.zip`, hash travado
`009f326aa9981f67b0ae595a4e5b7eb8dc294610` — **não alterado**.

**Escopo:** somente a Fase 1 do plano `Genesys_V13_Polish.md` (§4.1, itens X1–X12) +
o renome trivial do §7.5 ("Meus efeitos" → "Aplicados nesta camada"). Aprovado pelo
WIZE em 07/12/2026 ~19:07. **Nada subido ao GitHub** — aguardando aprovação para subir
`ci/apply-v13.py` + este doc pelo conector e `android.yml` pelo navegador.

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
- `android/app/src/main/kotlin/app/genesys/migration/NativeWorkspace.kt` (+79 linhas: 928→1007)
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

## Upload (quando o WIZE aprovar)
1. Subir `ci/apply-v13.py` + `GENESYS_V13.md` pelo conector (commit na main).
2. Atualizar `.github/workflows/android.yml` pelo navegador — só as 3 mudanças V13.
3. O commit do workflow dispara o build; acompanhar até o APK no artefato
   `Genesys-Android-emulator-validated`.
