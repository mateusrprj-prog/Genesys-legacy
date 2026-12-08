# Genesys V14 — "Efeitos do After Effects: cor e luz"

**Data:** 07/12/2026
**Base:** repo `mateusrprj-prog/Genesys`, branch `main`, HEAD `e06f8ad9d24df6c4d75a11cabbf47ced715a4b20` (V13 + correção nº 2, build passou). ZIP base `genesys-build.zip`, hash git travado `009f326aa9981f67b0ae595a4e5b7eb8dc294610`.
**Status:** overlay construído e verificado **por execução pelo coordenador** (cadeia 1 + cadeia 2, ver `work/TEST_LOG.md` §9): clone fresco → V6→…→V14, `node --check` OK, `prepare_assets.py` passa, guardas OK, marcadores presentes, work/ reproduzido byte-idêntico pela cadeia 2. **Correção feita na verificação:** o `work/engine-host-pos-v14.html` do implementador estava sem as mudanças da V9 (simulação partiu da base V6) e foi regenerado a partir da saída da cadeia (749→750 linhas, não 726→727 como dizia a tabela antiga). **NADA SUBIU AO GITHUB.**

## Escopo (tudo — nada parcial)

9 efeitos novos no motor + tabela de mapeamento AE → Genesys:

| # | Efeito (id Genesys) | Match name do AE | Tipo |
|---|---|---|---|
| 1 | `ae-curves` — Curvas (AE) | `ADBE CurvesCustom` | GLSL 1 passe + editor de curva no Kotlin |
| 2 | `ae-glow` — Brilho (AE) | `ADBE Glo2` | GLSL 3 passes (limiar, blur H, blur V + composite) |
| 3 | `ae-lumetri` — Lumetri Color | `ADBE Lumetri` | GLSL 1 passe (pipeline de cor inteiro) |
| 4 | `sapphire-gradient-multi` — S_GradientMulti | `S_GradientMulti` | GLSL 1 passe (gerador) |
| 5 | `sapphire-blur-mo-curves` — S_BlurMoCurves | `S_BlurMoCurves` | GLSL 2 passes (blur + curvas) |
| 6 | `bcc-glint` — BCC Glint | `BCC Glint` | GLSL 2 passes (limiar + raios) |
| 7 | `ae-black-white` — Preto e branco (AE) | `ADBE Black & White` | GLSL 1 passe |
| 8 | `ae-photo-filter` — Filtro de foto (AE) | `ADBE Photo Filter` | GLSL 1 passe |
| 9 | `ae-apply-color-lut` — Apply Color LUT | `ADBE Apply Color LUT` | GLSL 1 passe + leitura de `.cube` no render-core |
| — | `ui/ae-data.js` — tabela de mapeamento | (101 entradas) | DADO para o importador `.ffx` da V16 |

Todos entram em `gpu-data.js` (implementação) + `effects-data.js` (catálogo `novaCatalog`) e têm parâmetros editáveis na régua da V12, com keyframes (slider/spinner/switch, como os efeitos existentes). Os 3 efeitos sem miniatura gerada (`ae-curves`, `ae-black-white`, `ae-photo-filter`) entram no catálogo com `thumb:false`; os outros 6 já existiam no catálogo.

## Fidelidade por efeito (honesta — o que bate, o que é aproximado e por quê)

### 1. ae-curves — Curves do AE (`ADBE CurvesCustom`)
- **O que bate:** curva por canal (RGB + R + G + B) como LUT 1D aplicada no shader, com interpolação linear por trechos entre 2 pontos móveis e extremos fixos em (0,0) e (1,1); o canal mestre RGB é aplicado antes dos canais individuais, como no AE.
- **Aproximado:** o AE permite N pontos por canal; o Genesys usa 2 pontos móveis por canal. Uma curva do AE com mais pontos é amostrada em x=0,25 e x=0,75 na importação (ver `ae-data.js`) — curvas com "S" duplo ou platôs perdem detalhe.
- **UI:** `AeCurvesEditor` no `NativeWorkspace.kt` — abas RGB/R/G/B, gráfico quadrado com grade, diagonal, curva desenhada e 2 pontos dourados arrastáveis (mesmo padrão de arraste do `FxCurveEditor` da V12: `awaitPointerEventScope` + `drag`), presets (Identidade, Curva S, Inverter, Clarear, Escurecer) e aviso quando o canal tem keyframes. O arraste escreve x e y juntos via RPC em lote (`effects.setParamsLive`, sem undo) e confirma ao soltar com 1 undo (`effects.setParams`). Os pontos também existem como sliders nos grupos "Curva RGB" / "Curva vermelha" / "Curva verde" / "Curva azul" — o gráfico é só a forma visual de editá-los.
- **Limitação conhecida:** o editor não edita keyframes da curva (só o valor base); keyframes dos 16 sliders continuam disponíveis pela régua, como nos outros efeitos.

### 2. ae-glow — Glow do AE (`ADBE Glo2`)
- **Referência:** `ae-glow.xml` do Nova (extraído do APK do Nova Editor 0.1125.0) — a conta do AE foi reescrita no formato do motor Genesys, não copiada como XML.
- **O que bate:** rampa de limiar t−16..t+16 (escala 0–255; o `.ffx` guarda 0–255 e o conversor divide por 2,55 — o slider do Genesys é 0–100 e o shader multiplica por 2,55); intensidade multiplica a cor (e o alfa só no modo Canal alfa); pré-multiplicação com clamp (`min(cor, alfa)`); composite Add (`min(orig+glow,1)`, alfa = união), Normal (`o+g*(1−o.a)`) e Screen (`o+g−o*g`); Composite Original Atrás (padrão) / Por cima / Nenhum; Dimensions H+V / H / V; Based On alfa/cor.
- **Aproximado:** o blur do Nova é um Deriche de 2ª ordem (σ = Raio/2,5); o Genesys usa o gaussiano 5-tap separável do `gaussian-blur` (mesmos OFFSETS/WEIGHTS) — o raio equivalente é aproximado, não bit-idêntico. A rampa de limiar usa a luminância (modo cor); o XML do Nova usa a cor 0 no modo alfa — aqui o modo alfa usa a cor da camada pesada pela rampa do alfa (desvio documentado: o AE "Original Colors" dá ao glow a cor da camada, e o modo alfa sem cor produziria glow cinza — a escolha preserva a cor).
- **Não implementado (pendência herdada do Nova):** Glow Colors "A & B Colors" e "Arbitrary Map", Color Looping, operações além de Nenhuma/Normal/Somar/Tela, qualidade Draft. O parâmetro "Glow Colors" existe no mapa da `ae-data.js` como `to:null` com a nota.
- **Padrões iguais aos do Nova/AE:** limiar 60, raio 10, intensidade 1, Based On = Canais de cor, Composite = Atrás, Operação = Somar, Dimensions = H+V.

### 3. ae-lumetri — Lumetri Color (`ADBE Lumetri`)
- **Forma escolhida:** UM efeito com um único shader GLSL contendo o pipeline de cor inteiro (Basic Correction + Vibrance + Vignette), em vez de um "pacote" de efeitos — é mais limpo (1 passe, sem ping-pong entre efeitos) e é como o Lumetri se apresenta no AE (um efeito só).
- **O que bate:** Exposure (×2^e), Contrast (pivô 0,5), Highlights/Shadows/Whites/Blacks por máscara de luminância, Temperature/Tint, Saturation, Vibrance (peso 1−saturação: satura o apagado, poupa o forte) e Vignette (ponto médio, arredondamento, difusão).
- **Aproximado:** os ganhos 0,75 em Highlights/Shadows e os ganhos de Temperature/Tint (r +12%/g +2%/b −10% por unidade de temperatura; matiz ±4%/∓8%) são calibrações — o Lumetri usa LUTs internas da Adobe, sem fórmula pública. A vinheta usa distância euclidiana com correção de aspecto; o arredondamento é uma aproximação (o Lumetri usa superelipse).
- **Não implementado:** seções Creative, HSL Secondary, Color Wheels e Curves do Lumetri (registrado na `ae-data.js` e aqui). O efeito `ae-curves` cobre a parte de curvas separadamente.

### 4. sapphire-gradient-multi — S_GradientMulti
- **O que bate:** 6 paradas de cor com posição, gradiente linear (ângulo) ou radial (centro), opacidade; mistura por segmentos com `smoothstep` entre paradas consecutivas (estende o padrão do `ae-4-color-gradient`).
- **Aproximado:** o Sapphire tem mais controles (ex.: "Combine", repetição, interpolação por spline); aqui só linear/radial com interpolação suave. É um gerador: substitui a camada pelo gradiente (alfa = opacidade), não compõe por cima.
- **Limitação:** o mapa de parâmetros no `.ffx` está pendente de amostra real (`params:null` na `ae-data.js`).

### 5. sapphire-blur-mo-curves — S_BlurMoCurves
- **O que bate:** blur gaussiano 2 passes (mesmo 5-tap do `gaussian-blur`) seguido da LUT de curvas por canal — a mesma matemática `aeCurve()` do `ae-curves`, sem o canal mestre RGB.
- **Aproximado:** o Sapphire aplica as curvas com mais pontos e tem controles de "Mix" por canal; aqui são 2 pontos por canal + mistura única com o original.
- **Limitação:** mapa de parâmetros no `.ffx` pendente de amostra (`params:null`).

### 6. bcc-glint — BCC Glint
- **O que bate:** limiar com rampa suave (limiar..limiar+0,08), até 8 raios com ângulo configurável, queda quadrática ao longo do raio, cor e intensidade do brilho somadas ao original.
- **Aproximado:** o BCC tem raios com comprimento por direção, espessura e difração; aqui o comprimento é único por raio e a amostragem é fixa (10 passos por lado). O passe de limiar roda em meia resolução (`scale: 0.5` no buffer) para segurar o custo — com 8 raios são ~160 taps por pixel no passe final; em camadas 4K o custo é alto (o motor marca o efeito como incompatível no preview se o shader falhar, e a exportação aborta — comportamento padrão do motor).
- **Limitação:** mapa de parâmetros no `.ffx` pendente de amostra (`params:null`).

### 7. ae-black-white — Preto e branco (AE)
- **O que bate:** 6 sliders por faixa de cor (vermelhos, amarelos, verdes, ciano, azuis, magenta) com os padrões do Photoshop/AE (40/60/40/60/20/80) e interpolação por setor de matiz; tinta opcional com cor e quantidade.
- **Detalhe importante:** pixel acromático fica neutro (fator 100) com transição suave para chroma < 0,05 — sem isso um cinza viraria 40% (o valor de "reds"). É assim que o Photoshop/AE se comporta (os sliders pesam matizes; cinza não tem matiz).
- **Extra do Genesys:** a tinta não existe no Black & White do AE (é do Photoshop).

### 8. ae-photo-filter — Filtro de foto (AE)
- **O que bate:** cor do filtro (padrão laranja quente [1, 0,62, 0,1]), densidade 0–100 e "Preservar luminosidade" (o filtro é normalizado pela sua luminância e a luminância do pixel é restaurada depois — método do Photoshop/AE).
- **Limitação:** o preset de filtro do AE ("Warming Filter (85)" etc.) não é um parâmetro separado no Genesys — ele escolhe a cor; a `ae-data.js` registra a conversão nome→cor como trabalho do importador.

### 9. ae-apply-color-lut — Apply Color LUT + leitura de `.cube`
- **Achado (verificado por leitura do shader):** o `nv-nodevideo-effect-lut` **NÃO lê `.cube`**. O shader dele espera uma imagem Hald CLUT 32 e o parâmetro `lut` tem `source:"content"` — ou seja, ele amostra a saída do efeito anterior como se fosse uma LUT. Nenhuma LUT de verdade é fornecida. Por isso a leitura foi **implementada**, não só mapeada.
- **Implementação:** `gpuCubeParse(text)` (render-core) lê o texto `.cube` — comentários, `LUT_3D_SIZE` (2..64), `DOMAIN_MIN`/`DOMAIN_MAX`, rejeita `LUT_1D_SIZE` — e normaliza para 32³ com reamostragem trilinear; `gpuCubeTexture(text)` constrói a Hald CLUT 32 (1024×32) e faz upload via `gpuTexture`, com cache por hash (djb2 + tamanho, máx. 4 LUTs). Sem texto, usa a LUT identidade (efeito vira pass-through). O shader amostra com a mesma matemática do NV LUT (x = (r·31+0,5)/1024 + fatia/32, interpolação trilinear entre as fatias de azul) — conferida contra o shader do NV.
- **UI:** no painel de parâmetros do Apply Color LUT aparece "Importar .cube" (seletor de arquivo do Android, `OpenDocument`), com validação (máx. 1,5 MB; tem que conter `LUT_3D_SIZE`) e estado "LUT carregada". O texto do `.cube` vai para o motor via `effects.setParam` (parâmetro `cubeData`, validado no `fxParam`: string 10..2.000.000 caracteres contendo `LUT_3D_SIZE`). O parâmetro não aparece como linha no painel (textura não entra no schema de `effects.params`).
- **Limitações honestas:** o texto do `.cube` é salvo dentro do JSON do projeto / localStorage (risco de quota com LUTs grandes — por isso o teto de 1,5 MB na UI); LUTs 64³ são rejeitadas pela UI (o parser aceitaria, mas o texto passa de 5 MB e o `evaluateJavascript` tem limite); o `.cube` não é salvo como arquivo separado — reimportar o projeto em outro aparelho exige o arquivo de novo se o JSON for limpo. Uma LUT 33³ (a mais comum nos packs) é reamostrada para 32³ sem perda visível (testado: erro < 1e-6 na identidade).

### Tabela de mapeamento (`ui/ae-data.js`) — semente do importador `.ffx` da V16
- **Onde:** arquivo novo `ui/ae-data.js`, carregado em `engine-host.html` **antes** de `genesys-native-api.js` (a tabela é DADO, não lógica de render; `prepare_assets.py` copia `ui/` inteiro, então o arquivo viaja no bundle automaticamente).
- **Cobertura:** 101 entradas — os 9 da V14 + 91 EXISTE da tabela de cobertura + `ADBE Transform Group` → `{layer:true}` (mapeia para a transformação da camada, não para um efeito).
- **Convenções (documentadas no cabeçalho do arquivo):** `params` = {nome do parâmetro no AE: {to, scale?, offset?, options?, kind?, note?}}; valor = clamp(ae·scale + offset); `options` mapeia **por nome da opção**, nunca por índice do AE; `to:null` = parâmetro conhecido sem equivalente (o importador avisa e ignora); `kind:"file"` = referência a arquivo; `kind:"layer"` = referência a camada; `to` pode ser uma lista (valor do AE é um array na mesma ordem — ex.: as 4 alças de faixa do Hue/Saturation); `params:null` = id mapeado, mapa de parâmetros pendente de amostras `.ffx` reais (25 entradas); `curves` = canal → [ids dos sliders] (só `ae-curves`).
- **Validação feita:** todos os `to` existem como parâmetro do efeito no `gpu-data.js`; todos os índices de `options` estão dentro das opções do seletor; todos os ids existem no `gpu-data.js` e no catálogo (ver `TEST_LOG.md`).
- **Honestidade sobre as escalas:** as escalas marcadas "a confirmar contra amostra .ffx na V16" (ex.: `Maximum Blur` do Compound Blur, intensidades do Light Sweep, escalas BCC/Sapphire, `Border` do Roughen Edges) são estimativas calibradas pelos padrões — a tabela registra a incerteza em `note` em vez de fingir certeza. Os nomes de parâmetro do AE são os nomes de exibição padrão do After Effects; a V16 valida cada um contra arquivos `.ffx` reais.

## Arquivos tocados (o overlay NÃO toca em `ui/index.html` nem em `.github/workflows/android.yml`)

| Arquivo | Mudança |
|---|---|
| `ui/gpu-data.js` | +9 `gpuDefinitions` (1212 → 1221), anexadas após `toji-timequant`; as 1212 anteriores byte-idênticas e na mesma ordem |
| `ui/effects-data.js` | +3 entradas no catálogo (1873 → 1876): `ae-curves`, `ae-black-white`, `ae-photo-filter` (`thumb:false`, `source:"After Effects"`); as 1873 anteriores byte-idênticas |
| `ui/ae-data.js` | **NOVO** — tabela `aeEffectMap` (101 entradas) |
| `ui/engine-host.html` | +1 linha: `<script src="ae-data.js"></script>` antes de `genesys-native-api.js` |
| `ui/genesys-render-core.js` | +`gpuCubeParse`/`gpuCubeTexture`/`gpuCubeCache` (85 linhas) + binding `source:"cube"` (1 linha) |
| `ui/genesys-native-api.js` | `fxParam` aceita `cubeData` + RPCs `effects.setParamsLive` / `effects.setParams` (93 → 96 linhas) |
| `.../migration/NativeWorkspace.kt` | +`aeCurveAt` + `AeCurvesEditor` + `liveFxParams` + importador `.cube` + fiação do `FxParamPanel` (1041 → 1159 linhas) |

## RPCs novas (motor)

- `effects.setParamsLive({id, index, params:{...}})` — valida todos os parâmetros antes de aplicar; sem undo; renderiza. Para o arraste do gráfico de curva (x e y juntos, sem a condição de corrida do `liveFxParam` — duas chamadas `live()` síncronas no mesmo quadro perdiam a primeira).
- `effects.setParams({id, index, params:{...}})` — igual, mas com **um** `pushUndo` (preset ou soltar do arraste).

## Como subir no futuro (após aprovação do WIZE)

1. Subir `ci/apply-v14.py` + `GENESYS_V14.md` (o `ci/apply-v14.py` é cópia byte-idêntica do `apply-v14.py` do patch).
2. Atualizar `.github/workflows/android.yml` pelo navegador com as 3 mudanças do `android.yml` deste patch (path `ci/apply-v14.py`, passo "Apply Genesys V14 AE color overlay" após o V13, artefato `Genesys-V14-source`).
3. O push dispara o build; acompanhar até o APK (compilação Kotlin + testes de instrumentação no GitHub Actions — sem JDK local, não há compilação Kotlin aqui).

## Pendências (não escondidas)

1. **Verificação por execução da cadeia 1+2** — FEITA pelo coordenador (ver `work/TEST_LOG.md` §9): cadeia 1 + cadeia 2 por execução, work/ reproduzido byte-idêntico. A V14 está verificada por execução; o que falta é a compilação Kotlin (GitHub Actions, após aprovação do WIZE no final de todas as versões) e o teste no Poco.
2. **Compilação Kotlin** — só no GitHub Actions após aprovação (sem JDK aqui). O Kotlin foi verificado por balanço 0/0/0 (ignorando literais de string) e por revisão das APIs usadas (todas já importadas/usadas no arquivo pós-V13).
3. **Teste no Poco** — os 9 efeitos + editor de curva + importador `.cube` precisam de teste real no aparelho (preview, régua, curva, importar um `.cube` 33³).
4. **GLSL sem compilação local** — não há `glslangValidator` nem WebGL headless aqui; os shaders foram validados estaticamente (uniform↔param, chaves/parênteses, sem `texture2D`/`gl_FragColor`, sem nome reservado). A compilação real acontece no primeiro `gpuProgram()` no aparelho; se um shader falhar, o motor marca o efeito como incompatível no preview (e aborta a exportação) — comportamento padrão, sem travar o app.
5. **Mapas de parâmetros `params:null`** (25 entradas da `ae-data.js`) — precisam de amostras `.ffx` reais na V16.
