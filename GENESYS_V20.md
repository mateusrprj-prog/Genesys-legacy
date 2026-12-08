# Genesys V20 — "Os difíceis"

**VERIFICADA POR EXECUÇÃO (coordenador, 08/12/2026 ~03:20 -03):** cadeia fresca V6→V20 com clone fresco, duas cadeias, **12/12 byte-idêntico** ao `work/`; `test-v20.js` re-rodado contra a árvore da cadeia 1: **PASS 438 / FAIL 0**. Detalhes em `work/TEST_LOG.md` §8. Upload pré-aprovado pelo WIZE (23:39–23:40, 07/12/2026).

Última versão do roadmap de suporte a plugins do After Effects: Twixtor,
Magic Bullet Looks completo (39 ferramentas), avaliador de expressões +
Expression Controls, Timewarp e ZT AutoShader 2. Overlay sobre a V19
(HEAD e06f8ad9 + V14–V19 locais). Nada aqui sobe nada sozinho ao GitHub;
o upload é feito pelo pai/coordenador após a verificação por cadeia fresca
(ver `work/TEST_LOG.md` §0).

## 1. Twixtor e Timewarp — retiming por mistura/interpolação

Os dois são efeitos `special` que usam o histórico de quadros do
render-core (`teHistory`: até 30 quadros / últimos 3 s, teto global de
24 MB; o histórico reseta se o tempo voltar ou saltar mais de 0,25 s).

- **Tempo-fonte:** `s(t) = ∫ speed/100 dt`, acumulado por quadro
  (`speed` em %, com keyframes, 1–800). A 50% a fonte avança metade do
  tempo (câmera lenta); a 200%, o dobro (e pede quadros futuros).
- **Métodos:** 0 = Quadros inteiros (o quadro mais próximo, sem
  mistura); 1 = Mistura (cross-dissolve entre os dois quadros que
  cercam o tempo-fonte); 2 = Movimento (block matching + warp bilinear,
  blocos de 16 px, raio 6 + sensibilidade de movimento).
- **Twixtor** (`twixtor`): `speed` + `mode` (Quadros inteiros | Mistura |
  Movimento, padrão Mistura). **Twixtor Pro** (`twixtor-pro`): igual +
  `motionSensitivity` (0–100, aumenta o raio de busca de 6 para 12).
  **Timewarp** (`timewarp`): `speed` + `method` (Quadros inteiros |
  Mistura de quadros | Movimento).

### Fidelidade — seja honesto

- **O que bate:** câmera lenta/acelerada com velocidade por keyframes;
  mistura de quadros suave; quadros inteiros exatos; o modo Movimento
  encontra deslocamentos reais (testado: quadrado deslocado +2 px em x
  → campo (2, 0)) e interpola com warp bilinear.
- **O que NÃO é o Twixtor real (e por quê):** optical flow completo
  não é alcançável no motor WebGL do Genesys. O Twixtor de verdade usa
  correspondência por pixel com sub-pixel, vetores densos, oclusão e
  separação de objetos em movimento; aqui o campo é por blocos de 16 px
  (1 vetor por bloco), sem tratamento de oclusão e sem separação de
  objetos — em cenas com movimento complexo ou bordas, o warp pode
  "puxar" pixels errados (fantasma). O raio de busca é curto (≤12 px
  por quadro a 30 fps ≈ movimento lento/médio; movimento rápido escapa
  da busca e vira mistura).
- **Limites do histórico:** quadros futuros não existem (o render é
  causal) — acelerar além do presente mostra o quadro atual; além dos
  3 s de histórico, segura o quadro mais antigo. Desacelerar muito
  (ex.: 10%) por mais de 3 s fica no quadro mais antigo até o histórico
  "alcançar" — o comportamento é documentado e testado (§6 do
  TEST_LOG).
- **Detalhe de implementação:** no campo de movimento, o desempate é
  "sem movimento" (o candidato (0,0) é testado primeiro) e a comparação
  usa SAD **média** por amostra válida — sem isso, regiões planas
  (quadros de cor sólida) escolhiam o deslocamento extremo (-raio,
  -raio) e o warp puxava pixels de fora da imagem (alfa 0 nas bordas).
  Os dois bugs foram encontrados e corrigidos por execução durante a
  V20 (ver TEST_LOG §6).

## 2. Magic Bullet Looks completo — 39 ferramentas

Todas como `gpuDefinitions` individuais em `gpu-data.js` (GLSL
`#version 300 es`, um passe por pixel, exceto onde indicado), com
params editáveis na régua da V12 e keyframes via `paramKeys`. A entrada
`ae-data.js` é `"MBL Looks"` → `mblooks` (o blob de parâmetros do
Looks não é decodificado — o mestre entra com os padrões; os params
estão no shader).

O "0/39" do levantamento de cobertura contava o mestre como uma das
39: são **38 ferramentas + o mestre**. Status por ferramenta:

| # | Ferramenta | Status | Como funciona |
|---|-----------|--------|---------------|
| 1 | 2-Strip Process | aproximada | Visual Technicolor 2 cores (split-tone verde/quente + contraste). A receita exata do Looks não é pública; as curvas de split-tone são uma aproximação do visual. |
| 2 | 4-Way Color | reimplementada | Tinge sombras/meios-tons/realces com cores independentes + saturação mestre. |
| 3 | Auto Shoulder | reimplementada | Compressão suave dos realces (ombro da curva de filme). |
| 4 | Black and White | reimplementada | Mistura de canais (R/Y/G/C/B/M) + tingimento. |
| 5 | Channel Mixer | reimplementada | Matriz 3×3 de mistura de canais + monocromático. |
| 6 | Chromatic Aberration | reimplementada | Deslocamento radial de R e B em relação a G. |
| 7 | Color Blend | reimplementada | Cor sólida sobre a imagem com modo de mesclagem. |
| 8 | Colorista | reimplementada | 3 vias (lift/gamma/gain por canal) + saturação e contraste. |
| 9 | Contrast | reimplementada | Contraste com pivô (curva S suave). |
| 10 | Curves | reimplementada | Curva de 2 pontos por canal (RGB/R/G/B), como as curvas do AE. |
| 11 | Diffusion | reimplementada | Halação nas altas luzes; desfoque 5-tap separável, `iterations` (1–6) multiplica o raio. Não é difusão óptica física — é o brilho suave do Looks. |
| 12 | Duotone | reimplementada | Dois tons (cor das sombras e dos realces). |
| 13 | Edge Softness | aproximada | Suaviza/escurece as bordas (vinheta de nitidez). Aproximação: o efeito real combina desfoque de borda com queda de nitidez; aqui é vinheta + suavização leve. |
| 14 | Exposure | reimplementada | Exposição em stops + offset + gamma (mesma matemática do efeito Exposure do AE). |
| 15 | Film Negative | reimplementada | Inverte como negativo de filme e remove a máscara laranja. |
| 16 | Film Print | reimplementada | Cópia impressa em filme (contraste em S, calor, saturação). |
| 17 | Graduated Exposure | reimplementada | Filtro ND graduado (ângulo, posição, suavidade, inversão). |
| 18 | Gradient | reimplementada | Gradiente linear de duas cores com modo de mesclagem. |
| 19 | Haze and Flare | reimplementada | Névoa que levanta as sombras + flare nas altas luzes; `iterations` multiplica o raio do desfoque. |
| 20 | HSL Colors | reimplementada | Matiz/saturação/luminosidade por faixa (mestre + 6 cores). |
| 21 | Hue and Saturation | reimplementada | Matiz/saturação/luminosidade mestres. |
| 22 | Lens Distortion | reimplementada | Distorção de barril/pinça. |
| 23 | Lens Vignette | reimplementada | Vinheta óptica com arredondamento. |
| 24 | Lift Gamma Gain | reimplementada | As três rodas (lift/gamma/gain) + saturação. |
| 25 | Lightflex | reimplementada | Véu de luz que levanta as sombras para uma cor. |
| 26 | LUT | mapeada | Aplica `.cube` (Hald CLUT) — mesmo mecanismo do Apply Color LUT da V14, não um shader novo. |
| 27 | Mojo II | aproximada | Look de cinema (sombras azul-petróleo, realces quentes, S). A receita do Mojo é proprietária; o visual é aproximado com grade + split-tone. |
| 28 | Negative Bleach Bypass | reimplementada | Bypass do negativo (contraste alto, saturação baixa). |
| 29 | Optical Diffusion | reimplementada | Halação mais forte que a Diffusion, com calor; desfoque 5-tap separável com `iterations` no raio (não é difusão óptica física). |
| 30 | Pop | reimplementada | Micro-contraste (passa-alta 3×3) + saturação. |
| 31 | Print Bleach Bypass | reimplementada | Bypass da cópia (contraste alto, saturação baixa, tons quentes). |
| 32 | Ranged Saturation | reimplementada | Saturação por faixa de luminosidade (sombras/meios/realces). |
| 33 | S-Curve | reimplementada | Curva S de contraste com pivô. |
| 34 | Saturation | reimplementada | Saturação mestre. |
| 35 | Spot Exposure | reimplementada | Exposição localizada radial (centro, raio, suavidade). |
| 36 | Telecine Net | reimplementada | Luzes de impressora de telecine (exposição por canal) + saturação. |
| 37 | Vignette | reimplementada | Vinheta simples. |
| 38 | Warm/Cool | reimplementada | Temperatura de cor (quente/frio). |
| 39 | Magic Bullet Looks (mestre) | reimplementada | Pipeline único que encadeia exposição, contraste (curva S), lift/gamma/gain, saturação, temperatura, curvas RGB de 2 pontos, vinheta e glow leve 3×3, com `mix` final. Não é a cadeia completa de 38 ferramentas — é o pipeline essencial do Looks num shader só. |

**O que não é:** o Looks de verdade é um pipeline de 38 ferramentas
encadeáveis em qualquer ordem, com presets `.look` e ferramentas que
dependem de análise de imagem (ex.: Auto Shoulder real mede o
histograma). Aqui cada ferramenta é um efeito separado (o usuário
encadeia aplicando vários efeitos na camada, como no AE) e o mestre é
um subconjunto fixo. Presets `.look` não são importados (não há
amostra do formato no projeto).

## 3. Avaliador de expressões — `ui/ae-expressions.js` (novo)

O motor tinha **zero** suporte a expressões. Agora tem um avaliador
seguro, no mesmo modelo de sandbox do motor de scripts V18: a
expressão é compilada com `new Function` dentro de `"use strict"`,
com os globais perigosos sombreados com `undefined` (`window`,
`document`, `fetch`, `Function`, `localStorage`, `eval` e outros) e
com uma lista fechada de nomes no escopo. Nada da expressão alcança o
app, a rede ou o sistema de arquivos — é cooperativo, como o da V18
(ver GENESYS_V18.md §3): um `while`/`for`/`do` é rejeitado por cheque
estático, antes de compilar.

### O que funciona

- **Escopo:** `time`, `frame` (extra Genesys), `value`, `thisLayer`,
  `thisComp`, `thisProperty`, `comp(name)`, `index`, `thisProject`,
  `Math`, `Number`, `String`, `Boolean`, `Array`, `parseFloat`,
  `parseInt`, `isNaN`, `isFinite`, `JSON`.
- **Funções:** `wiggle(freq, amp[, octaves, ampMult, t])`,
  `loopOut(type[, numKeys])` / `loopIn(...)` (`cycle` padrão,
  `pingpong`, `offset`, `continue`), `linear`, `ease`, `easeIn`,
  `easeOut`, `clamp`, `seedRandom`, `random`, `posterizeTime`,
  `timeToFrames`, `framesToTime`.
- **Proxies (leem o estado real):** `thisLayer.transform.opacity`,
  `.position`, `.scale`, `.rotation`, `.rotationX/Y`, `.anchorPoint`
  (com `value`, `valueAtTime`, `keyTime/keyValue/numKeys/...`);
  `thisLayer.effect("Nome")("Param")` (qualquer efeito da camada, com
  conversão AE↔Genesys do mapa `ae-data.js`); `thisComp.layer("nome")`
  e `thisComp.frameRate`; `effect("Layer Control")("Layer").value` é a
  camada referenciada (ou `null`); `thisProperty.value` é o valor
  estático (sem ciclo). Usar uma propriedade em aritmética usa o seu
  `value` (ex.: `effect("Slider")("Slider") * 2`), e `("Cor")[0]` lê o
  componente — como no AE.
- **Várias instruções:** `seedRandom(7); random()`,
  `var x = value*2; x + 1`, ponto-e-vírgula final. A última instrução
  é o valor; `if/else` sem chaves como última instrução dá erro claro
  (usar `?:`).
- **Erros:** erro de sintaxe com linha (busca progressiva, como a
  V18); erro de execução com linha quando dá para mapear; log de erros
  (máx. 50) e cache de falhas com TTL de 2 s (não reavalia o que acabou
  de falhar a cada quadro). Erro numa expressão não quebra o render:
  o valor estático continua valendo.
- **Ganchos:** o `gpuValue` do render-core delega ao avaliador quando
  o parâmetro tem expressão (o valor estático/com chaves vira o
  `value`); o `hostFxTransform` avalia expressões de Transform uma
  única vez (sem dupla avaliação — o valor lido contorna o gancho do
  `AP.value`); leituras por script (`AeScript`) usam o mesmo caminho.
- **Resultado limitado ao min/max do parâmetro** (como a UI faz): uma
  expressão que devolve 104 num slider de 0–100 vale 100. É
  conservador e igual ao comportamento da régua; documentado aqui para
  não surpreender.

### Desvios honestos do AE

- **Aritmética de vetores:** em JS puro, `value + [10, 0]` concatena
  strings (`"960,54010,0"`). A V20 inclui um reescritor (mini
  tokenizador + parser Pratt, melhor esforço) que transforma `+ - * / %`
  e o menos unário em `__add/__sub/...`, componente a componente quando
  um dos lados é array (e como número/string nos outros casos). Se o
  reescritor não conseguir analisar o código (sintaxe fora do
  subconjunto — `try`/`switch`/`class`, etc.), o código original é
  usado e a aritmética de vetores não vale nessa expressão.
- **`wiggle` é determinístico:** ruído com semente por tempo (valor
  fixo por quadro), não um passeio aleatório — o mesmo quadro sempre dá
  o mesmo valor. Visualmente é equivalente; scripts que dependem do
  caráter aleatório quadro a quadro do AE podem diferir.
- **`posterizeTime`** quantiza o tempo usado por `wiggle`/`random`/
  `loopOut`, mas NÃO a variável `time` (no AE, `time` também é
  quantizada dentro da expressão — aqui não).
- **`loopOut`/`loopIn`** usam as chaves do motor (com easing por
  chave); `continue` extrapola com a velocidade do último segmento.
- **`comp(name)`** só encontra a comp ativa; `footage`/`sourceText`
  são mínimos (o texto da camada pode ser lido, mas expressões de
  Source Text não são aplicadas no render — ver §8).
- **Sem laços:** `while`/`for`/`do` são rejeitados (usar
  `loopOut`/`loopIn`). Máx. 10.000 caracteres por expressão, cache de
  compilação de 200 entradas, profundidade de referências de 8, com
  guarda de referência circular (A→B→A lança erro claro em vez de
  travar).
- **Unidades:** parâmetros de efeito em unidades Genesys; Transform
  em unidades AE (px / % / graus), com conversão nos ganchos (mesma
  tabela da V18). `thisLayer.transform.opacity` devolve 0–100 (%), não
  0–1.
- **Leitura de campos da camada:** o AP lê os campos canônicos (`s`,
  `rz` em graus, `opacity`), mas a camada guarda `scale`, `rot`
  (radianos) e `alpha` — o avaliador aplica o mesmo mapeamento do
  `baseOf()`/`own()` do motor. Sem ele, Opacity leria sempre 100% e
  Scale/Rotation leriam campos inexistentes (bug encontrado por
  execução na V20).

## 4. Expression Controls — 6 efeitos

`ae-slider-control` (Slider 0–100), `ae-angle-control` (Angle 0–360),
`ae-checkbox-control` (Checkbox), `ae-color-control` (Color),
`ae-point-control` (Point) e `ae-layer-control` (Layer, novo na V20).
São efeitos pass-through (não alteram a imagem): existem para as
expressões lerem via `effect("...")("...")`. Entradas `ae-data.js`:
`ADBE Slider Control`, `ADBE Angle Control`, `ADBE Checkbox Control`,
`ADBE Color Control`, `ADBE Point Control`, `ADBE Layer Control`.

Limitação honesta: cor e ponto **não são editáveis na régua da V12**
(a UI só edita slider/spinner/switch) — mas são graváveis por
importação `.ffx`/`.aep` e por script, e legíveis por expressões. É a
mesma limitação da V12 para params cor/ponto, não algo novo da V20.

## 5. ZT AutoShader 2 — `zt-autoshader-2`

Reimplementação a partir dos parâmetros extraídos da DLL real
(`ZTAutoShader2_ANALYSIS.md` + strings da DLL relidas na V20). A DLL
é nativa Windows x86-64 — o Nova não a executa no celular e o Genesys
também não: o `.aex` serve como especificação (lido via PiPL) e o
efeito é recriado em GLSL. Depois da V20, `ae.readAex` com o `.aex`
real reporta **"1 de 1 efeito(s) já rodam"** (antes: "0 de 1").

**Parâmetros (29, 28 + `inputImg`):** Normal Source (Auto - Imported
or Local | Imported Only | Generated Local), Normal Map, Normal
Strength (0–200), Flip X/Y, Normal Cleanup, Embedded Local Normal,
AO Source (Auto - Map or Generate | Map Only | Generate), AO Map,
Depth Source (Auto - Map or Generate | Map Only | Generate), Depth
Map, Depth Height, Invert Depth, Map Smoothness %, Plane Smooth px,
Softness, Ambient % (padrão 30), Shadow Strength % (padrão 0 —
neutro; o padrão real é desconhecido), Shadow Floor %, Shadow Color,
Depth Shadow % (padrão 50), Depth Shadows, Light Model (Realistic |
Anime Cel), Cel Shapes, Tons (2 tones | 3 tones), Quality, Generation
Quality (256 - Fast | 512 - Balanced | 1024 - Fine), Visualização
(11 modos: Shaded Artwork, Raw Normal, Decoded Normal, AO
Contribution, Depth, N dot L, Depth Shadow, Cel Mask, Lighting,
Generated AO, Generated Depth).

**Como é gerado (aproximações, documentadas):**

- **Normal:** altura = luminância da camada (ou do Depth Map quando
  `depthSource` é Map Only); normal por Sobel dessa altura. O plugin
  real gera o normal map por um método próprio (não publicado) — o
  Sobel da luminância é a aproximação padrão e funciona bem em arte
  com contraste, mal em áreas planas (sem relevo, sem normal).
- **AO:** por curvatura local (laplaciano da altura) quando gerado; usa
  o AO Map importado quando `aoSource` é Map Only.
- **Cel shading:** `N·L` quantizado em 2 ou 3 tons (Anime Cel) ou
  contínuo (Realistic). Luz fixa superior-esquerda — o relatório da
  DLL não lista parâmetros de luz, então não há controle de direção.
- **Qualidade:** Generation Quality muda o passo de amostragem (256 =
  2× mais grosso, 1024 = 2× mais fino); Quality Fast = 1,5× mais
  grosso. São aproximações de desempenho, não da qualidade real do
  plugin.
- **Opções estimadas (incerteza honesta):** os rótulos de Cel Shapes
  ("Suave|Definido") e de Quality ("Fast|Fine") não estavam explícitos
  nas strings da DLL — foram estimados a partir dos nomes; se o ZT
  real tiver outros rótulos, os valores numéricos continuam certos
  (0/1), só o texto pode diferir.
- **Embedded Local Normal é informacional:** o chunk `HDZTLM` (normal
  map embutido no projeto do AE) não é lido nem embutido — o
  Genesys não grava chunks no projeto. O parâmetro existe para o
  preset abrir sem erro; não muda a imagem.
- **Padrões desconhecidos:** Shadow Strength (0, neutro), Depth Shadow
  (50) e Ambient (30) são padrões escolhidos por nós — o relatório da
  DLL não registra os padrões reais do plugin.

## 6. Importação .ffx/.aep e RPCs

- **`.ffx` (V16):** um parâmetro com `expression` agora é guardado em
  `x.aeExpressions[pid]` (todos os destinos, para componentes de
  array) e **avaliado** pelo motor; o valor estático importado vira o
  `value`. O aviso mudou de "expressão ignorada" para "expressão
  importada — avaliada pelo motor V20".
- **`.aep` (V17):** expressões de Transform são guardadas em
  `l.aeExpressions` com os nomes do AE (Position/Scale/Rotation/
  Opacity/Anchor Point/X Rotation/Y Rotation/Z Rotation — as chaves
  internas do importador são camelCase e o mapa é aplicado antes de
  guardar); expressões de efeito já chegavam pelo importador.
- **`ae-script.js` (V18):** o aviso do `exprSet` e o comentário do
  cabeçalho foram atualizados (antes: "guardada sem avaliar"). O
  `exprSet` continua sem validar por compilação (semântica preguiçosa
  do AE — o erro aparece na avaliação); a validação é feita pelo RPC
  `ae.setExpression`.
- **RPCs novos (`genesys-native-api.js`):**
  `ae.evalExpression {code, frame?, value?, property?, effect?,
  layerId?}` → `{value}`; `ae.listExpressions` → `{expressions: [...]}`
  (camada, propriedade, expressão, valor avaliado ou erro);
  `ae.setExpression {layerId, effectId?, param?, property?, code}`
  — valida por compilação, código vazio **apaga** a expressão,
  `pushUndo` + `refresh`.
- **Kotlin (`NativeWorkspace.kt`):** diálogo mínimo "Expressões do
  AE" no padrão da V19 (botão + item de menu + lista só-leitura via
  `ae.listExpressions`, com o valor avaliado ou o erro em destaque).
  Não há edição de expressões na UI nativa nesta versão — a edição é
  por importação e por script.

## 7. Arquivos

- `apply-v20.py` (+ cópia byte-idêntica em `ci/apply-v20.py`) —
  gerado por `work/gen-apply-v20.py` a partir do
  `work/apply-local.py` testado; aplica in place sobre árvore pós-V19.
- `android.yml` — só as 3 mudanças V20 sobre o da V19 (path
  `ci/apply-v20.py`, passo após V19, artefato `Genesys-V20-source`).
- `work/ae-expressions.js` (novo, ~71 KB), `work/test-v20.js`
  (440 asserções), `work/TEST_LOG.md`, `work/fragments/` (14
  fragmentos), `work/gen-apply-v20.py`, `work/apply-local.py`.
- Contagens pós-V20: defs GPU 1289 (1240 + 49), catálogo 1891
  (1888 + 3), `ae-data.js` 152 entradas (141 + 11).

## 8. Limitações honestas e o que ficou para depois

- **Optical flow completo** (Twixtor real): fora do alcance do motor
  WebGL — ver §1. Separação de objetos, exibição de vetores e
  oclusão ficam para depois (provavelmente nunca no motor atual).
- **Blob de parâmetros do Looks** (`.look` / presets do MBL): não
  decodificado — o mestre entra com os padrões. Presets `.look` não
  são importados.
- **Source Text por expressão:** a expressão é guardada, mas o texto
  renderizado não é reavaliado por quadro (o render de texto não passa
  pelo avaliador).
- **Cor/ponto na régua:** não editáveis na UI (limitação da V12).
- **Exportar 1440/2160p** continua sem funcionar (nota da V13) — a
  criação de projeto ainda oferece 2160p/120fps como padrão, mas a
  exportação nesses tamanhos não funciona.
- **Preview ao vivo** continua sendo foto a ~10 fps (Fase 3 da V13).
- **Expressões em propriedades de forma/máscara/câmera:** fora do
  escopo — só Transform e params de efeito são avaliados.
- **Motor de scripts QuickJS (V18) + expressões:** o avaliador de
  expressões é JS puro no WebView, separado do motor de scripts; não
  há `eval` cruzado entre eles.
