# Genesys V12 — navegador de efeitos em tela cheia + parâmetros do efeito aplicado + fotos do usuário (só efeitos)

A Home e o painel de criação permanecem da V5/V6. O ZIP base V6 permanece
intacto — não foi renomeado nem reenviado; o workflow aplica ci/apply-v6.py,
ci/apply-v7.py, ci/apply-v8.py, ci/apply-v9.py, ci/apply-v10.py,
ci/apply-v11.py e, logo depois, ci/apply-v12.py antes de compilar, e publica
o código consolidado como artifact Genesys-V12-source (os artifacts
Genesys-V8-source, Genesys-V9-source, Genesys-V10-source e Genesys-V11-source
continuam sendo publicados). Não renomeie nem reenvie o ZIP base. O hash
travado do ZIP base em android.yml não mudou. A versão continua
0.16.0-native-preview (28) — a V12 é UI da área de efeitos + ponte JS, como
a V11 não mudou versão.

## REVISÃO da V12 — painel de parâmetros (07/12/2026, mesmo overlay, não vira V13)

Feedback do WIZE sobre a V12 (~12:47): (1) as barras horizontais de parâmetro não
parecem o original — trocar pelo estilo régua; (2) falta o editor de curva de
keyframe dentro do efeito (um shake precisa de curvas). A revisão muda SÓ o
painel de parâmetros (`FxParamPanel`); o navegador em tela cheia e as fotos
`fxuser/` não mudam. Escopo confirmado por diff: além de `NativeWorkspace.kt` e
`ui/genesys-native-api.js`, a revisão toca `ui/genesys-render-core.js` (o item 2
exigiu mexer no motor — ver abaixo). `index.html` e `engine-host.html`
continuam byte-idênticos à base.

**Item 1 — linhas estilo régua.** Cada linha de parâmetro agora é o estilo do
original: chip escuro à esquerda com nome + unidade (verde quando selecionado),
régua no meio (ticks com 1 tick = step do schema, agulha verde fixa no centro) e
valor formatado à direita. O arraste é RELATIVO (jog): o valor muda pelo
deslocamento e as marcas rolam por baixo da agulha fixa. **Divergência de gesto
confirmada no código:** a instrução era arraste VERTICAL, mas o AbsentMotion
(`EffectRuler.kt`) usa arraste **HORIZONTAL** — `onScroll` usa `dx`, `onFling`
usa `vx`, e o gesto vertical é explicitamente rejeitado para o painel rolar.
Segui o código: arrastar para a ESQUERDA aumenta, para a DIREITA diminui
(`detectHorizontalDragGestures`; o vertical rola o painel). O arraste usa o
`setParamLive`/`setParam` já existentes (ao vivo sem undo, 1 undo ao soltar —
mesmo padrão "pendente mais recente" da V12, bitmap 240 px, throttle ~50 ms).
Os params agora se agrupam em SEÇÕES RECOLHÍVEIS pelo `group` do schema
(cabeçalho com nome + seta + contagem); `effects.params` ganhou o campo
`group` (o catálogo Genesys tem 202 grupos — ex.: "Avançado", "Mask", "Luz";
**não existe "Amplitude"** no catálogo Genesys, é grupo do Nova). As seções
começam ABERTAS (divergência deliberada do original, que começa fechado — os
params precisam estar visíveis de imediato). Mantidos: cobertura
slider+spinner+switch (~80%), só-leitura (ponto/cor/seletor/xyz/hue-disc),
"Redefinir", aviso de keyframes, switches.

**Item 2 — editor de curva de keyframe.** O motor JÁ interpolava `paramKeys`
linearmente no `gpuValue` (antes da 1ª chave → 1º valor; depois da última →
último; entre chaves → linear) e o `snapshot()` já devolvia `paramKeys`, mas
NÃO havia easing nem RPCs para criar/editar chaves. Suporte mínimo
implementado: `gpuEase`/`gpuBounce` em `genesys-render-core.js` (linear, hold,
elastic, bounce, step, `cubicBezier` via `GAdvanced.ease`) e 4 RPCs novos em
`genesys-native-api.js` — `effects.addParamKey` (cria no frame atual com o
valor efetivo, ou atualiza se já há chave ali; 1 undo + save),
`effects.setParamKeyLive` (assign + render, sem undo/save),
`effects.setParamKey` (valida tudo antes do pushUndo; 1 undo + save) e
`effects.removeParamKey` (1 undo + save). **O easing fica na chave de INÍCIO
do segmento** (convenção do `AP.setCurve` do motor Genesys), não na chave final
como no AbsentMotion. `layers.timing` já deslocava `paramKeys` ao cortar a
camada; `resetParams` continua sem tocar `paramKeys`. Na UI: losango duplo
(`FxDiamond`, como o `keyframeMark` do original) no canto do chip — tocar
adiciona chave no frame atual, ou abre o editor se já há chave ali; o editor
(`FxCurveEditor`) abre DENTRO do painel do efeito, com régua de tempo amarela
(com os losangos das chaves e o playhead verde), gráfico da curva Bezier verde
com alças amarelas arrastáveis, grade de 10 presets de easing (Linear, Suave,
Acelerar, Desacelerar, Exponencial, Ultrapassar, Elástico, Quicar, Degraus,
Retenção) + seletor "< NOME >" com setas. Durante o play o parâmetro anima
seguindo a curva, porque o render usa o `frame` global. Switches também têm
losango (chave booleana, valor em degrau; o editor mostra só segmento +
exclusão, sem gráfico); params só-leitura não têm losango.

**Ficou fora da revisão:** modo fino (long-press 0.1x) e duplo toque para reset
da régua do original; digitar valor no teclado; alças paramétricas dos presets
de forma fixa (elástico/bounce/step não têm alças arrastáveis — só a família
Bezier; o frame 090 do vídeo mostra alça no elástico, ficou como refinamento
futuro); arrastar o ponto da chave no gráfico para mudar o valor (a régua
edita o valor); auto-keyframe ao arrastar a régua (a régua edita a CHAVE
quando há chave no frame atual, senão edita o valor base, com o aviso V12).
Limitação: a perspectiva em mídia é afim de 3 cantos (da V9) — não muda aqui.
Teste local da revisão: cadeia fresca exit 0 nos sete, `prepare_assets.py`
passa, `node --check` nos 2 JS, teste funcional Node 70/70
(`work/test-js-v12rev.js` — reteste V12 + 39 casos novos de keyframe/curva/
easing), Kotlin 928 linhas, chaves 981/981, profundidade final 0, guardas OK
(ver `work/TEST_LOG.md`).

**Desvio do plano (1):** o briefing de preparação
(`~/workspace/genesys-v12-prep/V12_BRIEF.md`) propunha substituir os BYTES
dos 36 `ui/fxcat/*.webp` mantendo os mesmos nomes, e um estado `fxFull`
com tela de parâmetros em tela cheia. O plano (`Genesys_V12_UI.md`) é a
fonte da verdade e diz o contrário — apagar os 36 `fxcat/`, criar
`ui/fxuser/` com as 3 fotos do usuário, navegador em tela cheia com o
estado `fxBrowser` e parâmetros NO painel de aplicados (preview visível).
Segui o plano; o briefing foi usado só como pesquisa.

**Desvio do plano (2):** o plano pede que o teste de ids curados exija
`thumb: true` para todo id de `fxFeatured`/`fxTry`/`fxCollectionIds`.
Um id não cumpre isso: `posterize-time` (Para experimentar, mantido da
V11 — "ids já certos" na tabela 3.4 do plano) existe no `supportedFx`
mas tem `thumb: false` no catálogo. Ele foi mantido porque o cartão de
"Para experimentar" (`FxHeroCard`) não usa a thumb do catálogo — usa a
foto `fxuser/user-1-port.webp` — e na vista de lista o cartão cai no
fallback da foto da categoria. O teste de ids da cadeia verifica
`supportedFx` para todos os 21 ids curados (todos passam) e `thumb`
para 20 deles, com essa única exceção registrada aqui. Se um dia o
`posterize-time` ganhar thumb no catálogo, nada muda no código.

**Desvio do plano (3):** o validador de parâmetros do JS rejeita por
TAG, não só por tipo: só `slider`/`spinner`/`switch` são editáveis.
Um `selector` de tipo `int` (ex. `shape` do `liquid-glass`) seria aceito
por uma validação só por tipo, mas seletor é só-leitura na V12 — por
isso o `fxParam` lança `'Parâmetro não editável nesta versão'` para
qualquer tag fora das três. O comportamento observável é o do plano.

**Adição pequena ao plano:** o `BackHandler` do navegador também trata
a busca visível (`fxShowSearch`) como estado de navegação: voltar com a
lupa aberta (mesmo sem texto) volta primeiro para a home do navegador,
como já acontece com categoria/coleção/busca/fonte.

1) Navegador de efeitos em TELA CHEIA. Causa raiz da reclamação (1):
o navegador vivia dentro do painel inferior do editor (`heightIn(max=
270.dp)`), com preview, transporte, timeline e botão + laranja ao redor.
Agora é uma página própria: novo estado `fxBrowser` (+ `fxSource`,
`fxShowSearch`) ao lado de `effectCategory`; no `Workspace()`, o corpo
do editor (topo + preview + transporte + timeline + painel inferior)
virou o `else` de `if(fxBrowser){FxBrowser(...)}else{...}`, por inserção
de chaves, sem reindentar as ~150 linhas existentes — timeline,
transporte, preview e `Transform()` não são tocados. O `FxBrowser`
(novo composable privado) espelha o original/Nova: X à esquerda, título
"Navegador de efeito" + `"${catalog.size} efeitos"` (1212, nunca número
fixo) ao centro, estrela (abre "Meus efeitos") e lupa (mostra/esconde a
busca) à direita; chips de fonte com contagem calculada do catálogo
("Todos 1212", Toji 326, Node Video 195, CapCut 158, Nova 154, Ultra
Motion 130, Gold Motion 77, Alight Motion 64, After Effects 30,
Sapphire 25, Blurrr 23, Boris FX 15, Trapcode 10, Universe 5 — sem
"Red Giant"); seções na mesma ordem da V11 — Destaques (fileira
horizontal, `FxHeroCard`), Coleções criativas (`FxCollectionCard`),
Para experimentar (fileira horizontal) e Categorias (grade 2 colunas,
`FxCatCard` com nome DESCRITIVO + contagem). A vista de lista
(categoria/coleção/Meus efeitos/busca/fonte) mantém a linha "‹ Navegador
de efeito", o `SheetDropdown` (categorias reais), o filtro "Somente
disponíveis", o contador, a grade 3 colunas com `take(90)` e o aviso de
refinar — e ganha o título da categoria com o nome descritivo +
contagem, o título da fonte quando um chip está ativo e o filtro por
fonte (`it.optString("source")==fxSource`, ortogonal ao dropdown).
Adicionar um efeito no navegador FICA no navegador (como o original) e
o cartão ganha o selo "✓ aplicado" (`FxEffectCard` com o novo parâmetro
`applied`). Fechar (X ou voltar do sistema) volta ao painel `"effects"`
com a navegação resetada; voltar do sistema dentro de
categoria/coleção/busca/fonte/Meus efeitos volta primeiro para a home
do navegador e só depois fecha a tela cheia. O painel `"effects"` deixa
de conter o navegador inline e passa a ser só "Efeitos aplicados" +
parâmetros + um botão largo "+ Navegador de efeito" (cores Genesys,
`Am.Accent`) logo abaixo da lista. "Efeitos aplicados" vazio agora diz
"Nenhum efeito aplicado nesta camada ainda — toque em \"+ Navegador de
efeito\" para adicionar."

2) Parâmetros do efeito aplicado. Veredito confirmado no código: o
motor JÁ suportava params — cada item do `fxStack` tem `{id, enabled,
params, paramKeys}`, o render consome `x.params` ao vivo, o
`snapshot()` já devolve os valores e `save()`/`pushUndo()` já cobrem
persistência e undo. Faltava só a ponte, criada em
`ui/genesys-native-api.js` (inserida após o `'effects.remove'`, antes
do `'preview.frame'` — o mesmo arquivo que a V8/V10 mexeram):
`'effects.catalog'` ganha UM campo, `source: d.source` (destrava os
chips de fonte); `'effects.params'` `{id,index}` devolve o SCHEMA
(`id`, `label` PT, `tag`, `type`, `min`/`max`/`step` com `Number()` —
em `gpu-data.js` eles às vezes são strings — `options`/`values`),
filtrando `tag==='texture'` (sem def GPU devolve `[]`, sem erro);
`'effects.setParamLive'` (assign + `render()` só, sem undo/save —
cópia do `'layers.transformLive'` da V8); `'effects.setParam'`
(`pushUndo()` + assign + `refresh()`); `'effects.resetParams'`
(`params = gpuDefaults(id)`, `paramKeys` NÃO tocado). Validador único
`fxParam`: camada e índice como `effects.toggle` faz; só
slider/spinner/switch editáveis; `bool` exige boolean; número exige
número finito dentro de `[min,max]` (helper `number()` que já existia)
e `int` exige inteiro; resto lança `'Parâmetro não editável nesta
versão'`. No Compose: tocar o NOME do efeito aplicado abre/fecha o
painel daquele efeito (`FxParamPanel`, com cache de schemas por
`effectId` — `fxSchemas`); sliders/spinners usam o padrão V10
"pendente mais recente" (`liveFxParam`: valor em todo evento do dedo,
bitmap ao vivo 240 px com throttle de ~50 ms, sem `busy`; commit no fim
do gesto com `command("effects.setParam")` — UM undo por gesto);
`int` é arredondado antes do ao vivo e do commit; switches confirmam
direto por `command()`; ponto/cor/seletor/xyz/hue-disc aparecem como
linha informativa (ponto `"(0.50, 0.50)"`, cor `"#RRGGBB"` do vec4
0..1, seletor = nome da opção — `options` é string separada por `|`
no `gpu-data.js` — resto = `toString()`); se `paramKeys[param]` não
estiver vazio, o aviso "Animado por keyframes — o valor base não muda
os quadros com chave" aparece na linha. Nenhum parâmetro editável →
"Sem parâmetros ajustáveis" (só 1 definição no catálogo: `toji-test3`).
Cobertura medida: slider 3943 + spinner 2210 + switch 478 = 6631 de
8256 parâmetros não-textura (~80%) editáveis na V12. NÃO existe
parâmetro genérico de intensidade (cada efeito tem os seus); keyframes
de parâmetros — ver a REVISÃO acima (item 2), que implementou `paramKeys`
com easing + editor de curva; o controle genérico que existe é
a Opacidade da camada + o Switch liga/desliga.

3) Troca das fotos: as 36 `fxcat/` da V11 SAEM, as 3 do usuário ENTRAM.
O `apply-v12.py` apaga os 36 arquivos `ui/fxcat/*.webp` (com guarda
`len==36`) e remove TODAS as referências `fxcat/` do Kotlin
(`fxCatAsset`, as 23 entradas de categoria, `fxFeatured`/`fxTry`, a
construção dinâmica `"fxcat/coll-"+cid+".webp"`, o cartão "Meus
efeitos"). No lugar, 6 arquivos novos em `ui/fxuser/` (~93 KB no
total), embutidos em base64 no patch como a V11 fazia: `user-1-*`
(homem de terno/livro vermelho/dragão), `user-2-*` (chibi princesa
roxo/azul), `user-3-*` (emblema line art) em land 384×216 e port
288×384. Nenhuma imagem nova foi gerada. Distribuição como o Nova
repete as fotos (ciclo `(p%3)+1`): grade de 21 cartões (Meus efeitos
+ 20 categorias) em landscape; Destaques e Para experimentar em
portrait; coleções Action → foto 1-land, Dark → foto 2-land; fallback
de efeito sem thumb usa a foto da categoria dele. A foto 3 (fundo
branco) fica em 7 cartões da grade e SEMPRE INVERTIDA via `ColorMatrix`
no `FxAssetImage` (branco→preto, traço preto→branco — matriz com
offsets 255, só para `fxuser/user-3-*`); fallback registrado no código
é o scrim preto 55% se no Poco a inversão ficar ruim. As miniaturas
reais `ui/fxthumb/` NÃO mudam. Cada cartão de categoria mostra a foto
+ o NOME DESCRITIVO do que a especialidade faz (`fxCatDisplay` — só o
texto exibido; a chave interna continua a categoria real): "Cor e luz",
"Desenho e borda", "Distorção/Deformação", "Opacidade/Visibilidade",
"Matte/Máscara/Chave"; as outras 15 mostram o próprio nome. São 20
categorias reais (não 23) — Expressão, Magic Bullet Looks e Tempo têm
ZERO efeitos suportados e não têm cartão nem imagem.

4) Defeitos da V11 corrigidos junto. 2 dos 6 Destaques nunca
renderizavam (`deep-glow`, `blob-tracker-v2` fora do `supportedFx`) →
trocados por `vibrance` e `glow`; Action MMV `deep-glow` →
`lens-flare`; Dark MMV (`add-grain`, `look-dark-cc`, `look-dark-cc-2`
mortos) → `threshold`, `solarize`, `noise` (todos Nova, com thumb,
escuros/granulados). `FxCollectionCard` passa a receber a contagem
calculada dos ids que existem no `catalog`
(`ids.count{...}`), não `ids.size` — a contagem nunca mais mente se um
id morrer. Regra registrada no código: todo id curado (`fxFeatured`,
`fxTry`, `fxCollectionIds`) TEM que existir no `supportedFx` — o teste
da cadeia verifica isso (foi o teste que a V11 não tinha).

Tudo da V6/V7/V8/V9/V10/V11 foi preservado: transporte com 7 botões e
play no centro, `transformLive`, selo de lupa, trilhas coloridas por
tipo, Texto na barra lateral do Adicionar, playhead com relógio local
e bolha de tempo, gutter com olho fora do clipe, painel do preview no
botão de tela cheia, rotação 3D com perspectiva (`proj3` só no
`engine-host.html`), `livePending`/`bubbleX` da V10, `FxAssetImage` e
os demais `Fx*` da V11. Teste local: base fresca do repo (hash do ZIP
confirmado 009f326aa9981f67b0ae595a4e5b7eb8dc294610) → apply-v6 →
apply-v7 → apply-v8 (corrigido) → apply-v9 (corrigido) → apply-v10 →
apply-v11 → apply-v12, exit 0 nos sete; `prepare_assets.py` passa
("Original HTML/CSS preserved", `index.html` idêntico ao original);
`node --check` em `ui/genesys-native-api.js` OK; teste funcional Node
dos RPCs novos (31 verificações: schema, ao vivo sem undo/sem save,
commit com 1 undo + save, reset, validação de limites/tipo/tag,
efeito sem def GPU → `[]`); chaves 820/820 e parênteses 2511/2511 no
Kotlin (eram 724/724 e 2180/2180 no pós-V11, mesmo contador — strings
e comentários removidos antes de contar), profundidade final 0, 583 →
676 linhas; guardas: 2ª execução falha ("V12 já aplicada") e execução
sobre pré-V11 falha ("não é pós-V11"); marcadores V12 presentes
(`fxBrowser`, `FxBrowser`, `FxParamPanel`, `fxUserAsset`,
`fxCatDisplay`, `effects.setParam`, `effects.params`, `fxuser/`) e
`fxcat/` com ZERO ocorrências no Kotlin e no JS; catálogo conferido
por script Node (`effects-data.js` + `gpu-data.js`): suportados 1212,
20 categorias, contagens da tabela 3.3 e por fonte conferidas, 21 ids
curados todos no `supportedFx` (só `posterize-time` sem thumb — ver o
desvio 2 acima); escopo confirmado por diff pós-V11 → pós-V12: só
`NativeWorkspace.kt` e `ui/genesys-native-api.js` mudam, somem os 36
arquivos de `ui/fxcat/` e surgem os 6 de `ui/fxuser/` — `index.html` e
`engine-host.html` idênticos; as 6 `fxuser/` estão no source final,
byte-idênticas às fontes, e todas referenciadas (3 land pelo ciclo da
grade/coleções/fallback, 3 port pelos Destaques/Para experimentar);
a inversão só se aplica a `user-3-*`. Atribuição Apache-2.0 ao
AbsentMotion preservada (licenses/AbsentMotion/ e Sobre).

Limitações: a verificação aqui foi só cadeia de patches, `node
--check`, teste funcional dos RPCs em Node, balanceamento, guardas,
greps e diff de escopo — sem JDK neste ambiente, não houve compilação
Kotlin nem teste Android. Validação Android depende dos testes do
workflow. O comportamento no aparelho (rolagem da página cheia,
carregamento das 90 miniaturas, memória com o cache de 120 bitmaps,
fluidez do slider ao vivo, a inversão da foto 3) só dá para confirmar
no Poco. Ainda faltam, como pendências: parâmetros de ponto/cor/
seletor/xyz/hue-disc continuam só-leitura na V12 (precisam de
controles próprios — V13); keyframes de parâmetros agora existem na
revisão (ver acima), mas ainda faltam os refinamentos listados lá
(modo fino, duplo toque reset, keypad, alças de elástico/bounce/step,
arrastar chave no gráfico, auto-keyframe);
o navegador em tela cheia NÃO pausa o play (o loop do `playClock`
continua rodando com ele aberto); a grade continua limitada a 90 itens
(`take(90)`); "Meus efeitos" continua sendo "efeitos já aplicados na
camada", não favoritos salvos como no Nova; as 155 miniaturas
`fxthumb/` de efeitos não suportados continuam no APK (~1 MB); o crop
land da foto 3 corta o olho ao meio — se o WIZE notar, trocar os
cartões `user-3-land` por `user-1-land` é só mudar a tabela do ciclo.
