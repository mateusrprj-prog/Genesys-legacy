# Genesys V21 — Correção: ZT AutoShader 2 não executava + seletores tocáveis

**VERIFICADA POR EXECUÇÃO (subagente, 08/12/2026 ~09:15–09:45 -03):** overlay
aplicado sobre árvore pós-V20 montada localmente (método do implementador
das V14–V20); `test-v21.js` **PASS 50 / FAIL 0**; os 4 shaders corrigidos
compilam no glslangValidator 16.7.0; varredura completa dos 1249 frags:
**1243 OK, 6 falhas restantes — todas pré-existentes, da base** (ver §6).
Detalhes em `work/TEST_LOG.md` §1–§8. **A cadeia fresca V6→V21 a partir
de clone do repo NÃO foi rodada nesta sessão** (o clone falhou num
check de risco de execução e o conteúdo não foi processado — ver
`work/TEST_LOG.md` §0); é trabalho do pai/coordenador antes do upload.
Nada aqui sobe nada sozinho ao GitHub.

## §0. O defeito (correção)

O WIZE testou a V20 no Poco X7 Pro (08/12/2026 ~09:03): aplicou o
**ZT AutoShader 2** numa camada de imagem e o preview **não mudou em
nada** — efeito listado como aplicado, toggle ligado, 29 params com os
defaults corretos, e mesmo arrastando Ambient % até 0 e Normal Strength
até 200, zero mudança. O preview atualizava ao vivo para transformações
(escala), então o pipeline de preview funciona; só a saída deste efeito
não chegava.

**Causa raiz, provada com compilador real:** o fragment shader do efeito
declarava `float smooth=clamp(normalCleanup/10.0,0.0,1.0);` — **`smooth`
é palavra reservada do GLSL ES 3.00** (qualificador de interpolação).
O shader não compila em **nenhum** WebGL2. O render-core captura o
erro, marca `gpuFailures` e pula o efeito em silêncio — e o `status()`
que avisa é só `console.warn` (ninguém lê `bridgeWarnings`), por isso
o usuário nunca viu "Shader incompatível". A "validação estática" da
V20 (TEST_LOG §7: "sem palavra reservada GLSL como identificador") não
pegou — a lista de palavras reservadas usada lá não incluía `smooth`.

A varredura completa com o glslangValidator achou **10 shaders
inválidos** no catálogo; 4 são da entrega V14–V20 e são corrigidos
nesta versão (§1–§4). Os outros 6 são da base, anteriores à V14, e
**não** são mexidos aqui (§6).

## §1. ZT AutoShader 2 — `smooth` → `smth` (V20)

Em `ui/gpu-data.js`, na def `zt-autoshader-2`:

- `float smooth=clamp(normalCleanup/10.0,0.0,1.0);` →
  `float smth=clamp(normalCleanup/10.0,0.0,1.0);`
- `h=mix(hC,hAvg,smooth);` → `h=mix(hC,hAvg,smth);`

Só o identificador muda; a matemática é idêntica. Com os defaults, o
efeito deveria escurecer ~30% as áreas planas (`light ≈ 0,70`) — depois
desta correção, é isso que o preview deve mostrar.

## §2. Fractal Noise — `int + float` sem cast (V15)

Em `ui/gpu-data.js`, na def `ae-fractal-noise` (`cycleRevolutions` e
`randomSeed` são `uniform int`; somar `0.5` sem cast é erro no GLSL):

- `int rev = int(cycleRevolutions + 0.5);` →
  `int rev = int(float(cycleRevolutions) + 0.5);`
- `uint c = uint(int(randomSeed + 0.5)) + uint(q) * uint(QUARTO);` →
  `uint c = uint(int(float(randomSeed) + 0.5)) + uint(q) * uint(QUARTO);`

O Fractal Noise (17 tipos, portado do XML do Nova na V15) também nunca
executou no aparelho — mesmo defeito silencioso, mesma correção.

## §3. Magic Bullet Looks — `mix` e `pow` (V20)

Em `ui/gpu-data.js`:

- Def `mblooks`: `uniform float mix;` **redefine o built-in `mix()`**.
  Renomeado para `mixAmt` no frag (declaração + uso `mix/100.0` →
  `mixAmt/100.0`; as chamadas `mix(...)` do built-in não mudam) e o
  param ganhou `"uniformId":"mixAmt"` — **o id do param continua
  `mix`**, para não quebrar projetos/presets salvos nem o importador
  `.ffx` (o `uniformId` existe exatamente para isso).
- Def `mblooks-telecine-net`: `pow(2.0,vec3(red,green,blue)/25.0)` não
  tem overload (`pow` exige os dois operandos do mesmo tipo) →
  `pow(vec3(2.0),vec3(red,green,blue)/25.0)`.

## §4. Seletores de parâmetro passam a ser tocáveis (V12 → V21)

Limitação conhecida da V12, confirmada no AutoShader pelo WIZE
(08/12/2026 09:08): os parâmetros de seletor apareciam só como texto —
era impossível trocar View ("Shaded Artwork" → "Raw Normal") ou Light
Model ("Realistic" → "Anime Cel"). Dois lados da mesma correção:

- `ui/genesys-native-api.js`: `fxParam()` passa a aceitar tag
  `selector` — inteiro dentro de `[0, nº de opções)`; fora disso,
  `"Valor inválido"`. Antes, qualquer seletor caía em "Parâmetro não
  editável nesta versão". Seletores continuam **sem keyframes**
  (`fxKey` inalterado, como documentado desde a V12).
- `NativeWorkspace.kt`: o painel de parâmetros ganha o ramo
  `tag=="selector"` com `SheetDropdown` (componente já existente,
  usado na criação de projeto): mostra a opção atual e abre o menu;
  ao escolher, chama `live` + `commit` com o índice. Os demais tipos
  (ponto/cor/xyz/hue-disc) continuam no ramo só-leitura. Sem losango
  de keyframe no seletor (não é animável no motor).

## §5. Falha de shader agora avisa na tela

Em `ui/genesys-render-core.js`, no `catch` do `gpuRun` (o mesmo que
escondeu este defeito): além do `status()` invisível, agora também
`toast('Shader incompatível neste dispositivo: '+d.name)` — guardado
por `typeof toast==='function'`, uma vez por efeito (o `gpuFailures`
impede repetição). Uma falha de shader nunca mais fica invisível no
aparelho.

## §6. O que NÃO foi corrigido (pré-existente, da base)

A varredura pós-V21 ainda falha em 6 shaders — todos da base, antes
da V14, e **fora do escopo desta correção** (não mexidos para não
expandir o escopo; ficam para uma versão futura, se o pai decidir):

| efeito | erro (glslangValidator) |
|---|---|
| `gm-anamorphic` | `uniform float length;` — `length` é built-in |
| `gm-star_glow` | `uniform float length;` — `length` é built-in |
| `toji-3drop_shadow` | `distance` redefinido |
| `toji-deepglow2` | `distance` redefinido |
| `toji-glass` | `refract` redefinido |
| `toji-glass2` | `refract` redefinido |

São o mesmo padrão (helper/uniform com nome de built-in) e a correção
é o mesmo renome — mas tocam efeitos que o WIZE nunca testou e que não
fazem parte da entrega V14–V20.

## §7. Limitações honestas

- **Não há kotlinc/java nesta VM** — a mudança Kotlin (8 linhas, reusa
  `SheetDropdown` e os callbacks `live`/`commit` já existentes no
  painel) foi verificada por âncora única + chaves/parênteses
  balanceados (`test-v21.js` §3). O portão real de compilação Kotlin é
  o build do GitHub Actions.
- A cadeia fresca V6→V21 a partir de clone do repo não foi rodada
  nesta sessão (ver §0 e `work/TEST_LOG.md` §0) — o overlay foi
  verificado pelo método local (smoke pós-V20). Rodar a cadeia antes
  do upload.
- O teste no Poco ainda é necessário: confirmar que o AutoShader agora
  escurece/sombreia a imagem, que View troca o modo (ex.: Raw Normal
  mostra o mapa colorido) e que nenhum toast de shader aparece para os
  efeitos corrigidos.
- `prepare_assets` passa (index.html intocado); `fxcat/` continua 0;
  "Meus efeitos" continua 0.
