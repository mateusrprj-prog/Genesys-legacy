# Genesys V11 — área de efeitos bonita e estilosa como no Nova (só efeitos)

A Home e o painel de criação permanecem da V5/V6. O ZIP base V6 permanece
intacto — não foi renomeado nem reenviado; o workflow aplica ci/apply-v6.py,
ci/apply-v7.py, ci/apply-v8.py, ci/apply-v9.py e, logo depois,
ci/apply-v11.py antes de compilar, e publica o código consolidado como
artifact Genesys-V11-source (os artifacts Genesys-V8-source e
Genesys-V9-source continuam sendo publicados). Não renomeie nem reenvie o
ZIP base. O hash travado do ZIP base em android.yml não mudou. A nova
versão continua 0.16.0-native-preview (28) — a V11 é só UI do painel de
efeitos + imagens, não muda versão.

**Ordem com a V10:** a V11 foi construída sobre o pós-V9 e o passo V11 no
`android.yml` local vai após o passo V9, com um comentário dizendo que,
quando a V10 existir, o passo V11 vai APÓS o passo V10. A cadeia
combinada base → V6→V7→V8→V9→V10→V11 foi testada localmente e aplica
limpa (ver "Testes"). Quem for subir as duas precisa colocar o passo V11
depois do passo V10 no workflow (e o path `ci/apply-v11.py` nos gatilhos).

1) Navegador de efeitos estilo Nova. Causa raiz do "basiquinho": o painel
"Efeitos" era só "Efeitos aplicados" + busca + dropdown de categoria +
grade 3 colunas de Tiles com ícone genérico e nome — nenhuma imagem em
lugar nenhum, embora o catálogo já trouxesse o caminho da miniatura de
cada efeito. Agora, sem busca e sem categoria aberta, o painel mostra o
navegador: **Destaques** (fileira horizontal, 6 cartões com imagem +
nome — toque adiciona o efeito, mesma ação do tile de antes),
**Coleções criativas** (2 cartões grandes com imagem + nome + descrição
+ contagem — toque abre a lista da coleção), **Para experimentar**
(fileira horizontal, 4 cartões com imagem + nome — toque adiciona o
efeito) e **Categorias** (grade 2 colunas com imagem + nome + contagem
calculada do catálogo — toque abre a grade da categoria). O primeiro
cartão da grade é "Meus efeitos" (contagem = efeitos já aplicados na
camada; toque mostra só esses efeitos). Com busca, categoria, coleção ou
"Meus efeitos" abertos, o painel mostra a vista de lista: linha "‹
Navegador de efeito" (volta ao navegador sem sair do painel), o
`SheetDropdown` de categoria mantido, o checkbox "Somente disponíveis"
mantido, o contador mantido, a grade 3 colunas com `take(90)` mantida e
o aviso "Refine a categoria ou busca para ver mais." mantido. "Efeitos
aplicados" (nome + Switch + lixeira) continua no topo, inalterado. O
botão voltar do cabeçalho continua indo para "Ferramentas"; o voltar do
sistema (Android) dentro de uma categoria/coleção/busca volta primeiro
ao navegador, e só depois sai do painel.

2) Miniaturas nos cartões de efeito. Efeito **com** miniatura (890 no
catálogo): o cartão mostra a `fxthumb/<id>.webp` que já existia — nada
foi regenerado. Efeito **sem** miniatura (~983, ex. "Colorista V" e
"Colorize", que no Nova aparecem só com a letra): o cartão mostra a
imagem gerada da categoria dele. O carregamento é assíncrono (IO) com
cache em memória (máx. 120 bitmaps): `inSampleSize=2` nos cartões da
grade e `inSampleSize=1` nos cartões grandes; enquanto carrega, o cartão
mostra o fundo do painel. As imagens são lidas dos assets do APK com
`context.assets.open(...)` — a raiz de assets é `ui/`, copiada pelo
`prepare_assets.py`, então nada de res/drawable, nada de Coil (não há
essa dependência no projeto) e nada de WebView. Nenhum import novo foi
necessário no Kotlin (`BitmapFactory`, `LocalContext` e companhia já
estavam lá).

3) Imagens geradas (36, em `ui/fxcat/`, webp, total 423 KB). Estilo
único: fundo escuro carvão, acento laranja, cara de biblioteca
profissional como a do Nova, sem texto/letras/logos/pessoas (o nome e a
contagem são texto da UI por cima da imagem). Paisagem 384×216
(categorias, coleções, experimentar) e retrato 288×384 (destaques).
**Categorias (23)**: `cat-3d`, `cat-capcut`, `cat-cor`, `cat-desenho`,
`cat-desfoque`, `cat-distorcao`, `cat-estilizar`, `cat-expressao`,
`cat-gerar`, `cat-luz`, `cat-magic-bullet-looks`, `cat-movimento`,
`cat-node-video`, `cat-opacidade`, `cat-outros`, `cat-personalizados`,
`cat-procedural`, `cat-recorte`, `cat-repeticao`, `cat-tempo`,
`cat-texto`, `cat-transformacao`, `cat-transicao` — cada uma sugere o
que a categoria faz (Cor = barras de cor, Desfoque = bokeh, Distorção =
ondulação, 3D = cubo em perspectiva). As categorias são as **reais do
catálogo Genesys** (1873 efeitos; não existe categoria "Áudio" no
Genesys, por isso não há `cat-audio`) e as contagens são calculadas em
tempo de execução, nunca fixas. **Meus efeitos (1)**:
`cat-meus-efeitos`. **Destaques (6)** — ids resolvidos no catálogo
(todos fonte Nova): `feat-deep-glow` (Luz profunda),
`feat-liquid-glass` (Vidro líquido), `feat-energy-beam` (Feixe de
energia), `feat-lightning` (Raio), `feat-blob-tracker` (Rastreador de
blobs), `feat-anamorphic-streak` (Risco anamórfico). **Coleções (2)** —
não existem no catálogo (busca por "MMV" retorna 0); são listas curadas
no patch, com as descrições do Nova: `coll-action-mmv` — Action MMV,
"Contraste forte, traço nítido, luz de energia", 5 efeitos
(`energy-beam`, `laser-grid`, `neon-outline`, `lightning`,
`deep-glow`); `coll-dark-mmv` — Dark MMV, "Cores apagadas e frias,
sombras fundas, grão", 6 efeitos (`add-grain`, `look-dark-cc`,
`look-dark-cc-2`, `vignette`, `film-grain`, `anime-shadow`).
**Para experimentar (4)**: `try-glitch-bands` (Glitch em faixas),
`try-capcut-vhs` (VHS — não existe "VHS 2" exato no catálogo; o cartão
mostra o nome real, "VHS (CapCut)"), `try-audio-spectrum` (Espectro de
áudio), `try-posterize-time` (Posterizar tempo — sem miniatura própria
no catálogo; a imagem gerada preenche o vazio, como no Nova, onde o
cartão aparece escuro). O patch é autocontido: as 36 imagens entram
como base64 dentro do `apply-v11.py` (642.836 bytes no total), que as
escreve em `ui/fxcat/` ao aplicar.

4) Layout (só o painel "effects"). Cartões com imagem + nome (+
contagem nas categorias/coleções), cantos arredondados de 10dp,
espaçamento consistente (8dp entre cartões, 12dp entre seções),
cabeçalhos de seção consistentes com ponto laranja, contagem no canto
inferior direito da imagem sobre sombra. Nada fora do painel "effects"
muda: timeline, transporte, preview, motor de renderização, painel
Adicionar, Transformar, Opacidade e Tempo não são tocados. Nenhum
arquivo fora da área de efeitos mudou (ver "Testes").

Tudo da V6/V7/V8/V9 foi preservado: transporte com 7 botões e play no
centro, `transformLive`, selo de lupa, trilhas coloridas por tipo, Texto
na barra lateral do Adicionar, playhead com relógio local, gutter com
olho fora do clipe, painel do preview no botão de tela cheia, rotação
3D com perspectiva (`proj3` só no `engine-host.html`), biblioteca de
efeitos, exportação. Teste local: base fresca do repo (hash do ZIP
confirmado 009f326aa9981f67b0ae595a4e5b7eb8dc294610) → apply-v6 →
apply-v7 → apply-v8 (corrigido) → apply-v9 (corrigido) → apply-v11,
exit 0 nos cinco; `prepare_assets.py` passa ("Original HTML/CSS
preserved", `index.html` idêntico ao original); nenhum JS foi tocado
(não há `node --check` a fazer); chaves 732/732 e parênteses 2212/2212
no Kotlin (eram 681/681 e 2011/2011 no pós-V9), profundidade final 0;
guardas: 2ª execução falha ("V11 já aplicada") e execução sobre pré-V9
falha ("não é pós-V9"); marcadores V11 presentes (`FxAssetImage`,
`fxCatAsset`, `fxFeatured`, `fxTry`, `fxCollectionInfo`,
`fxCollectionIds`, `FxSectionTitle`, `FxEffectCard`, `FxCatCard`,
`FxHeroCard`, `FxCollectionCard`) e V6–V9 preservados; escopo
confirmado por diff pós-V9 → pós-V11: só `NativeWorkspace.kt` muda e
só surgem os 36 arquivos novos em `ui/fxcat/` — `index.html` e
`engine-host.html` idênticos; as 36 imagens estão no source final e
todas referenciadas pelo código (34 por nome literal e 2 coleções por
construção dinâmica `"fxcat/coll-"+cid+".webp"`). **Cadeia combinada
com a V10 também testada**: base → V6→V7→V8→V9→V10→V11, exit 0 nos
seis; `prepare_assets.py` passa; chaves 736/736, parênteses 2231/2231;
marcadores V10 (`livePending`, `bubbleX`) e V11 presentes; o único
arquivo extra que muda é `ui/genesys-native-api.js`, e a mudança é só
a da V10 (`preview.live` com `maxSide`). Atribuição Apache-2.0 ao
AbsentMotion preservada (licenses/AbsentMotion/ e Sobre).

Limitações: a verificação aqui foi só cadeia de patches, `node --check`
(nada a checar), balanceamento, guardas, greps e diff de escopo — sem
JDK neste ambiente, não houve compilação Kotlin nem teste Android.
Validação Android depende dos testes do workflow. O comportamento no
aparelho (rolagem das fileiras horizontais, carregamento das 90
miniaturas da grade, memória) só dá para confirmar no Poco. Ainda
faltam, como pendências: selos de fonte nos cartões de efeito (AM/Ae/
Red Giant/NOVA) e filtros por fonte (chips do Nova) — os dois precisam
que a resposta do `effects.catalog` inclua `source`, e isso foi evitado
de propósito para não conflitar com a V10 em paralelo; "Meus efeitos"
não é favoritos/salvos como no Nova (não existe esse conceito no
motor): é o filtro "só os efeitos já aplicados na camada"; as imagens
geradas são ilustrativas por categoria/seção, não pré-visualizações
reais do efeito — as pré-visualizações reais são as 890 miniaturas em
`ui/fxthumb/`, que são as mostradas nos cartões de efeito; a grade
continua limitada a 90 itens (`take(90)`).
