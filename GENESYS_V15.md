# Genesys V15 — "Efeitos do After Effects: desfoque, distorção, geração e transições"

Overlay sobre a árvore pós-V14 (repo `mateusrprj-prog/Genesys`, HEAD
`e06f8ad9d24df6c4d75a11cabbf47ced715a4b20` + V14 local, ainda não subida).
**NADA SUBIU AO GITHUB.** `apply-v15.py` (1.854 linhas) + `ci/apply-v15.py`
(cópia byte-idêntica) + `android.yml` (3 mudanças V15 sobre o do patch V14)
+ `work/` (arquivos gerados pela cadeia 1 + `TEST_LOG.md`).

## Resumo

- **gpu-data.js: 19 defs novos (1221 → 1240)** — 16 GLSL + 3 especiais em JS.
- **effects-data.js: 12 entradas novas no catálogo (1876 → 1888)** — os outros
  7 ids da V15 já existiam no catálogo (`kind:""`, sem impl.); a V15 não muda
  essas entradas, como a V14 não mudou as dela.
- **ae-data.js: 40 entradas novas (101 → 141)** — os 18 efeitos novos + as 22
  melhorias PRÓXIMO do item 14.
- **Item 14: 14 defs existentes editados** (só os 14 — verificado por diff:
  nenhum outro def mudou; `ae-radial-blur` e `directional-blur` ficaram
  byte-idênticos, só ganharam o mapeamento).
- **render-core: 4 patches** — 3 especiais de tempo + `shape` no shatter +
  `streak` nos flares + `quality` no mesh/liquify.
- **Não tocado:** `ui/index.html`, `genesys-native-api.js`,
  `NativeWorkspace.kt`, `.github/workflows/android.yml` (o do repo).

## Os 19 efeitos novos — fidelidade honesta

### Portes mecânicos do XML do Nova (matemática do AE, não aproximação)

Os 4 XMLs foram extraídos do APK do Nova (`unzip -p`, arquivos **não**
copiados para dentro do Genesys) e portados mecanicamente para o formato do
motor Genesys (`#version 300 es`, `texture()`, `fragColor`, buffers do motor).
O cabeçalho do XML do Nova documenta que a conta bate 0 px com o oráculo do
AE em software (descompilado com Ghidra + numpy). **Ressalva honesta:** o
contexto do motor Genesys é diferente (buffers de 8 bits, `acEntradaDePe`=1,
`acEscalaDePixel`=1, grade 64×65 em vez da grade do plugin) — a fidelidade
por tipo só se confirma no aparelho. Nada aqui promete 0 px sem teste no
Poco.

- **ae-fractal-noise (ADBE Fractal Noise) — 17 tipos.** Grade 64×65, double
  emulado em `uvec2` (soma/produto/arredondamento exatos), B-spline de
  evolução, 17 tipos (Basic, Turbulent Smooth/Basic/Sharp, Dynamic,
  Dynamic Progressive, Dynamic Twist, Max, Smeary, Swirly, Rocky, Cloudy,
  Terrain, Subscale, Small Bumps, Strings, Threads), Noise Type (Block,
  Linear, Soft Linear, Spline), Transform, Sub Settings, Evolution com ciclo.
  25 params, 2 passes (grade → final). O `fractal-noise` (Nova, 1 tipo)
  continua existindo — é outro efeito.
- **cc-plastic (CC Plastic).** Altura a partir do alfa (ou R/G/B/luma/
  lightness) + luz distante/pontual + sombra + poeira. 22 params, 4 passes
  (kernel 512×2 → heightH → heightV → final). Colisão de nome resolvida no
  port (`poeira` → `dustAmount`: o shader já tem uma variável local `dust`).
- **cc-glass (CC Glass).** Refração por bump map (a textura `layer` é o mapa
  de relevo; o importador resolve a camada de referência ou avisa). 20 params,
  4 passes (heightBuf → heightH → heightSmooth → final, os dois do meio com
  `skipIfZero:"softness"`). O `liquid-glass` existente **fica como está** —
  são efeitos diferentes.
- **cc-burn-film (CC Burn Film).** Queima de filme: bordas + 64 manchas.
  6 params, 3 passes (spots 64×8 → columns 1024×544 → final).

### GLSL próprio (aproximação honesta, documentada por efeito)

- **bilateral-blur (Bilateral Blur).** 2 passes separáveis H/V, 9 taps, peso
  espacial × peso de cor (`sigmaColor`). Preserva bordas de verdade; o
  `radius` é o alcance em px (0–100). **Aproximado:** o AE usa raio em px com
  amostragem adaptativa; aqui o kernel é fixo em 9 taps.
- **smart-blur (Smart Blur).** 1 passe 5×5: só desfoca onde o contraste local
  < `threshold`. **Aproximado:** o AE tem modo Edge Only e raio maior; aqui o
  raio é o alcance dos taps (0–50).
- **cc-ball-action (CC Ball Action).** Grade de esferas sombreadas com
  Scatter, Rotation (9 eixos), Twist (13 propriedades), Grid Spacing, Ball
  Size e Instability. **Aproximado:** o Nova roda na CPU com area sampling +
  buffer de profundidade (estágio `ballaction`, sem shader) — inviável portar
  fiel. Aqui a amostra é pontual, sem depth buffer; esferas atrás não
  escondem as da frente. O comportamento com os valores padrão é o da grade
  parada.
- **cell-pattern (Cell Pattern).** Voronoi F1/F2 com 6 padrões (Bubbles,
  Crystallize, Pillow, Mixed Crystals, Kaleidoscope, Tubular) + Invert/
  Contrast/Brightness/Size/Offset/Evolution/Random Seed. **Aproximado:** o AE
  tem mais padrões (Worms, Cracks etc.) — os 6 cobrem os mais usados; os
  demais caem no mais próximo ou são ignorados com aviso no importador.
- **write-on (Write-on).** **UM** segmento startPoint→endPoint revelado por
  `progress` (keyframeável), com tamanho/dureza/cor/opacidade do pincel e
  3 estilos de pintura (On Original / On Transparent / Reveal Original).
  **Diferença real:** o AE acumula um caminho keyframeado arbitrário; aqui
  múltiplos segmentos = várias instâncias do efeito. O importador converte
  caminho reto em segmento + keyframes de Progress e avisa nos demais casos.
- **iris-wipe (Iris Wipe).** Abertura poligonal de N lados (3–32), completion,
  center, feather. **Fiel** dentro do modelo (o AE usa o mesmo polígono
  regular; o feather aqui é em unidades de raio, não em px).
- **gradient-wipe (Gradient Wipe).** Mapa de gradiente via textura `layer`,
  completion, softness, invert, placement (Stretch/Tile/Center). **Fiel**
  dentro do modelo; o importador resolve a camada de mapa ou avisa.
- **keylight (Keylight).** Distância euclidiana até a Screen Colour com
  Screen Gain/Balance + Clip Black/White (smoothstep) + pré-desfoque 3×3 +
  despill + vista Final/Screen Matte. **Aproximado:** o Keylight real usa
  matemática própria de screen matte (não euclidiana) — os números **não**
  são bit-idênticos aos do Keylight. Clip Rollback, Grow/Shrink, Softness e
  Despot não existem aqui.
- **vegas (Vegas).** Traços animados ao longo de círculo ou linha (segments,
  dash length, width, color, opacity, speed, rotation). **Diferença real:**
  o AE segue um caminho de máscara; o Genesys não tem máscaras — o caminho é
  círculo ou linha.
- **paint-bucket (Paint Bucket).** Preenchimento por tolerância a partir de um
  ponto-semente, por jump flooding (`steps` 1–12; cada passo dobra o alcance;
  steps=10 cobre ~1023 px). A máscara lê sempre a camada **original**
  (`source:"original"`), não o composto da iteração anterior. **Limitação:**
  vaza por frestas de 1 px nos saltos grossos (o flood pula por cima delas).
- **median (Median).** Mediana 3×3 por canal (sorting network, 36 comparações
  por canal); `radius` = espaçamento dos taps (1–5), que aproxima janelas
  maiores. **Aproximado:** o AE faz mediana de janela N×N de verdade; aqui a
  janela é sempre 3×3 com taps afastados.
- **texturize (Texturize).** Camada-textura (`source:"layer"`), placement
  (Stretch/Tile/Center), 5 modos de mescla (Normal/Multiply/Screen/Overlay/
  Soft Light), mix. **Fiel** dentro do modelo; o importador resolve a camada
  de textura ou avisa. Texture Contrast não existe aqui.

### Especiais em JS (render-core, reuso de `teGet`/`teStore`)

O motor **não tem fonte `history` em GLSL** — por isso os 3 são especiais em
JS (canvas 2D), não shaders. Histórico: até 30 frames / 3 s / 24 MB por
instância de efeito.

- **cc-wide-time (CC Wide Time).** Backward Steps implementado: média dos
  últimos N quadros com `lighter` (teto 25 imagens, como o Nova). **Forward
  Steps NÃO é implementável** — o motor só tem quadros passados, sem quadros
  futuros. O parâmetro existe (e é importado), mas não tem efeito; está
  documentado na ae-data e aqui. Native Motion Blur não tem efeito em vídeo
  (os instantes dentro do quadro repetem a mesma imagem — mesma ressalva do
  próprio XML do Nova).
- **time-displacement (ADBE Time Displacement).** O tempo de cada pixel segue
  a luminância da camada, em até 12 faixas de tempo (downscale ≤384 px, como
  mesh/liquify; cache de frames downscalados por `WeakMap`). **Diferenças:**
  o AE usa **outra camada** como mapa — aqui o mapa é a própria luminância da
  camada (camada externa não suportada); só o passado (deslocamento para o
  futuro não existe no histórico).
- **cc-force-motion-blur (CC Force Motion Blur).** Média de quadros na janela
  do obturador (`shutterAngle`/360 quadros, centrada). **Limitação:** com
  shutter ≤360° em vídeo a janela cobre só o quadro atual — **sem efeito
  visível** (mesma limitação documentada no próprio XML do Nova). Só quadros
  passados entram na média.

## Item 14 — melhorias PRÓXIMO (por efeito)

Regra: com os valores padrão dos novos parâmetros, o resultado é idêntico ao
de antes (modo 0 / mix 0 / quality Low / streak 1 / etc.) — nada que já
funcionava muda de cara.

| Efeito do AE | Equivalente Genesys | O que melhorou | O que continua aproximado |
|---|---|---|---|
| CC Radial Blur | ae-radial-blur | só mapeamento (Type/Amount/Center) | o shader é uma máquina de estados complexa — não tocado; Quality sem equivalente |
| CC Radial Fast Blur | nv-um-radial-zoom-blur | `zoom` (Standard/Brightest/Darkest) + fix de divisão por zero com samples=1 (clamp N≥2) | escala de Amount aproximada (o plugin usa (Amount/100)^0,1) |
| CC Force Motion Blur | cc-force-motion-blur (novo) | efeito novo (especial) | ver acima (shutter ≤360° = no-op em vídeo) |
| Add Grain | film-grain | `softness` (mistura o ruído por célula com hash de meia resolução) | escala de Intensity assume 0–100 — confirmar contra amostra .ffx |
| CC Smear | nv-blurrr-smear | `mode` (Direção/Pontos), `fromPoint`, `toPoint`, `radius` | modo 0 preserva o comportamento atual |
| CC Lens | lens-distortion | `center`, `convergence` (100 = atual), `size` (1.0 = sem máscara) | convergence vira ganho extra da distorção (não é o modelo do plugin) |
| CC Light Burst | tc-shine | `intensity`, `burst` (Straight/Fade/Center), `haloAlpha` (true = atual), `setColor`, `burstColor` | escalas de Intensity/Ray Length assumem 0–100 — confirmar |
| BCC Directional Blur | directional-blur | só mapeamento (Blur Amount→reach, Angle→angle) | Thin sem equivalente (blur 1D sem espessura) |
| BCC Prism | uni-chromatic-displacement | `mixWithOriginal` | resto sem equivalente (amostras, linha start→end, profundidade, cores de prisma) |
| BCC Ripple | ripple | `phase`, `waveWidth` (0 = usa frequency), `insideRadius` | só onda senoidal; sem twirl/caos/luz |
| BCC 3D Image Shatter | ae-shatter | `shape` (Triangles/Rectangles) | Grid Spacing/Scatter/Explosion/Luz sem equivalente; escalas de Speed/Gravity assumem 0–1000 — confirmar |
| Universe Chromatic Aberration | uni-chromatic-displacement | `mixWithOriginal` | nomes/escalas a confirmar contra amostra .ffx |
| CC Cylinder | nv-nodevideo-raytracing-cylinder | nada (raytracer de 337 linhas — não tocado) | mapa de parâmetros depende de amostra .ffx (`params:null`) |
| CC Kaleida | mirror | nada | nomes de parâmetro dependem de amostra .ffx (`params:null`) |
| Optical Flares | ae-optical-flares | `streak` (0–2, default 1) | sem Render Mode / Glow Amount separados |
| Remove Grain | um-denoise-sharpen | `passes` (spinner 1–4, via `iterations`) | cada passe reaplica denoise+sharpen — o sharpen se acumula |
| BCC Light Leaks | light-leak | `mixAmount` | tipos de leak e texturas do BCC sem equivalente |
| BCC Cross Glitch | glitch | só mapeamento (Intensity→amount, Interval→rate) | o BCC real tem 4 geradores + texturas (assets do Nova, grande demais) |
| Universe VHS | capcut-vhs | `tracking` (salto vertical ocasional) | nomes/escala a confirmar contra amostra .ffx |
| Mesh Warp | ae-mesh-warp | `quality` (Low = warp em ≤384 px, High = ≤768 px) | rows/columns do AE = reescrever o warp — fora de escopo; `params:null` |
| Liquify | ae-liquify | `quality` (mesmo caminho do Mesh Warp) | pincel sobre malha do AE ≠ Push/Spin/Inflate num ponto; `params:null` |
| Shatter (ADBE) | ae-shatter | `shape` (mesmo do BCC 3D Image Shatter) | as 10 formas do AE caem em triângulos por enquanto |

Detalhe de implementação do item 14: os defs foram editados com
`_replace_def` (localiza o span do def por brace-matching com consciência de
string JSON, transforma o objeto parseado, re-serializa **só aquele span**) —
o arquivo inteiro não foi re-serializado, para não mudar a formatação de
floats dos outros 1221 defs. Verificação por diff: só os 14 defs mudaram.

## ae-data.js (40 entradas novas, 101 → 141)

Match names novos: `ADBE Fractal Noise`, `ADBE Bilateral Blur`,
`ADBE Smart Blur`, `CC Plastic`, `CC Glass`, `CC Ball Action`,
`CC Burn Film`, `CC Wide Time`, `ADBE Cell Pattern`, `ADBE Write-on`,
`ADBE Iris Wipe`, `ADBE Gradient Wipe`, `Keylight`, `ADBE Vegas`,
`ADBE Paint Bucket`, `ADBE Median`, `ADBE Texturize`,
`ADBE Time Displacement`, `CC Radial Blur`, `CC Radial Fast Blur`,
`CC Force Motion Blur`, `ADBE Add Grain`, `CC Smear`, `CC Lens`,
`CC Light Burst`, `BCC Directional Blur`, `BCC Prism`, `BCC Ripple`,
`BCC 3D Image Shatter`, `uni.Chromatic Aberration`, `CC Cylinder`,
`CC Kaleida`, `Optical Flares`, `ADBE Remove Grain`, `BCC+Light Leaks`,
`BCC Cross Glitch`, `uni.VHS`, `ADBE Mesh Warp`, `ADBE Liquify`,
`ADBE Shatter`. Mesmas convenções da V14 (`options` por **nome** da opção,
nunca por índice; `to:null` = sem equivalente; `params:null` = pendente de
amostra `.ffx` real — CC Cylinder, CC Kaleida, Mesh Warp, Liquify). As 3
entradas NV de Time Displacement citadas na tabela de cobertura são comandos
internos de render (tex_array etc.), **não** o efeito do AE — verificado.

## Arquivos tocados

- `ui/gpu-data.js` (+19 defs; 14 defs editados)
- `ui/effects-data.js` (+12 entradas)
- `ui/ae-data.js` (+40 entradas)
- `ui/genesys-render-core.js` (4 patches)
- **Não tocados:** `ui/index.html`, `ui/genesys-native-api.js`,
  `android/.../NativeWorkspace.kt`, `ui/engine-host.html`,
  `.github/workflows/android.yml` (o do repo; o do patch tem as 3 mudanças V15)

## Pendências / riscos (não escondidos)

- **Compilação GLSL só acontece no aparelho** (sem glslangValidator/WebGL
  headless aqui). Os 19 efeitos novos + os 9 frags editados passaram na
  validação estática (uniform↔param, chaves/parênteses balanceados com
  comentários removidos, sem `texture2D(`/`gl_FragColor`, sem nome reservado,
  targets de passe = buffers declarados, `skipIfZero` = param). Se algum
  shader falhar no Poco, o motor marca `gpuFailures` e o efeito é pulado com
  aviso — não quebra o app.
- **Compilação Kotlin só no GitHub Actions** após aprovação do WIZE (sem JDK
  aqui). A V15 não toca Kotlin (arquivo byte-idêntico ao pós-V14; balanço
  0/0/0 conferido com o stripper da V14).
- `cc-wide-time` Forward Steps e `time-displacement` com mapa externo e
  deslocamento para o futuro são limitações arquiteturais do motor (sem
  quadros futuros) — documentadas, não escondidas.
- `ae-fractal-noise`: a conta do Nova bate 0 px com o oráculo do AE em
  software (segundo o cabeçalho do XML), mas o port para o motor Genesys muda
  o contexto — a fidelidade por tipo precisa ser confirmada no aparelho.
- A V14 ainda não subiu ao GitHub; o `android.yml` do patch V15 depende do
  `android.yml` do patch V14 como base.
- **Correção de contagem:** o plano inicial dizia 12 entradas novas no
  catálogo (1876 → 1888) mas listava 13 ids — o 13º (`cc-force-motion-blur`)
  **já existia** no catálogo pré-V15 (`kind:""`). O total correto é 1888, com
  7 ids pré-existentes (não 6).
