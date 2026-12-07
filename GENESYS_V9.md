# Genesys V9 — play liso, olho fora do clipe, painel do preview no botão de tela cheia e Z/rotação 3D com perspectiva (fiel ao AbsentMotion)

A Home e o painel de criação permanecem da V5/V6. O ZIP base V6 permanece
intacto — não foi renomeado nem reenviado; o workflow aplica ci/apply-v6.py,
ci/apply-v7.py, ci/apply-v8.py e, logo depois, ci/apply-v9.py antes de
compilar, e publica o código consolidado como artifact Genesys-V9-source
(o artifact Genesys-V8-source continua sendo publicado). Não renomeie nem
reenvie o ZIP base. O hash travado do ZIP base em android.yml não mudou.
A nova versão continua 0.16.0-native-preview (28) — a V9 é UI + motor 2D
com projeção 3D, não muda versão.

1) Play liso. Causa raiz: o loop de play chamava `refresh()` a cada 240ms,
e cada `refresh()` pedia `editor.state` + `preview.frame` (PNG base64 do
canvas via bridge, com decode de Bitmap) + recomposição total — ~4fps,
playhead aos saltos, preview piscando. Agora o playhead anda por um relógio
local no Compose (`playClock`, ticker de 16ms, ~60fps) que só a timeline lê
— a recomposição fica restrita à timeline — e o bitmap do preview é buscado
por `preview.live` (fotografia leve do canvas, sem `editor.state`) a ~10fps;
a cada ~2s e ao fim do play há uma ressincronização com `refresh()`, e se
o motor deu loop no fim da duração o relógio reancora no tempo real do
motor. O transform ao vivo da V8 (`transformLive` + throttle 60ms) e o undo
não foram tocados.

2) Olho fora do clipe. Cada trilha ganhou uma coluna fixa à esquerda
(gutter, 72dp) com a pílula olho+ponto; os clipes, a régua de ticks e o
playhead começam depois do gutter — o mapeamento x(tempo) não mudou, porque
a largura das trilhas continua sendo calculada da largura da área das
trilhas. Gutter e trilhas compartilham o mesmo `ScrollState` vertical
(rolar um rola o outro); o gutter não tem scroll horizontal. O olho
continua alternando a visibilidade ao toque. Não há cadeado: o motor não
tem campo de bloqueio (`locked` não existe no JS), então nada foi inventado.
Playhead com bolha, clipes listrados, botão + laranja (filho direto do Box
da área da timeline, como corrigido na V8) e zoom por pinça foram mantidos.

3) Painel do preview dentro do botão de tela cheia. O trilho flutuante ao
lado do preview foi removido; o botão de 4 cantos do transporte agora abre
um painel/popover dentro do Box do preview, com Grade, Câmera, bloco de
zoom +/%/−, Atualizar e "Tela cheia" (a ação antiga do botão — alternar
`previewFit` — foi preservada dentro do painel). O selo de lupa + % no canto
superior esquerdo do preview continua como exibição e tocar nele também abre
o painel. O painel fecha ao tocar fora (scrim), no botão de novo ou com
voltar. Não foram criados Um quarto/Proxy/Desfoque/Pré-renderizar — sem
equivalente no motor.

4) Z e rotação 3D com perspectiva (motor). O `drawLayer` fazia só
`translate; rotate(RZ); scale` — RX/RY/Z eram ignorados no desenho. Agora
ele projeta os pontos da camada por rotação 3D (ordem RX, depois RY, depois
RZ — matriz Rz·Ry·Rx) + profundidade Z com ponto de fuga, e aplica a
transformação como afim projetada via `setTransform`: para formas, os pontos
projetados; para mídia, a afim de 3 cantos (o 4º canto é aproximado sob
perspectiva forte — limitação, ver abaixo). Calibração: focal `f = largura
do canvas`; `Zpx = l.z * W * 0.05` (z>0 perto/maior, z<0 longe/menor, mesmo
sentido da câmera do motor); fator `f/(f-Z)` com clamp [0.05, 8]. Com
rx=ry=z=0 a afim é idêntica à transformação 2D de antes. Sobre a ordem de
rotação: a investigação do motor recomendou a ordem inversa (Rz, depois Ry,
depois Rx — matriz Rx·Ry·Rz, convenção three.js/`G3.image`), mas ela foi
checada contra o frame `01_35s` do original (RX 62.2° / RY 64.8° / RZ 9.0° =
elipse larga e baixa) e descartada: aplicada a um quadrado 200×200, a ordem
inversa produz 99×241 (alto e estreito), enquanto a ordem implementada
produz 228×131 (largo e baixo, como o original). A matemática do
`genesys-3d-core.js` não foi reaproveitada: os helpers são privados ao
closure e o `persp()` dele usa near/far e FOV fixos em unidades de cena —
a mesma matemática (matrizes de rotação + divisão por perspectiva) foi
implementada inline no `drawLayer`. O `_bb` ganhou os 4 cantos projetados
(`pts`); as alças de seleção e o hit-test usam os cantos projetados
(ponto-em-quadrilátero) quando presentes, e o caminho de efeitos GPU
(`genesys-bridge.js`) reescala o `pts` junto com o `_bb`. O app carrega
`ui/engine-host.html`, não `ui/index.html` — os dois arquivos têm o mesmo
`drawLayer` e os dois foram corrigidos, para o motor não divergir. A aba
Rotação do painel Transformar virou três controles X/Y/Z (um por eixo, em
graus, arraste horizontal de 0.5°/px, ao vivo via `transformLive` como a
V8, commit no fim do gesto com undo, revert no cancelamento) e o dial
circular saiu por completo. O arraste de Z na aba Posição continua e agora
reflete perspectiva no preview ao vivo.

Tudo da V6/V7/V8 foi preservado: transporte com 7 botões e play no centro,
`transformLive`, selo de lupa, trilhas coloridas por tipo, Texto na barra
lateral do Adicionar, pincel, painel "Tempo e organização", biblioteca de
efeitos, exportação. Teste local: base fresca do repo (hash do ZIP
confirmado 009f326aa9981f67b0ae595a4e5b7eb8dc294610) → apply-v6 → apply-v7 →
apply-v8 (versão corrigida) → apply-v9, exit 0 nos quatro; `node --check`
nos JS tocados (script extraído dos dois HTMLs + `genesys-bridge.js`,
`genesys-workspace.js`, `genesys-native-api.js`); chaves 681/681 e
parênteses 2011/2011 no Kotlin, profundidade final 0; guardas: 2ª execução
falha ("V9 já aplicada") e execução sobre pré-V8 falha ("não é pós-V8");
marcadores V9 presentes e ausências confirmadas (sem trilho flutuante, sem
`RotationDial`, sem pílula sobre o clipe). Teste de unidade da projeção em
Node (`proj3-test.js`): identidade, rz=90° gira 90° no plano, rx=90° colapsa
em linha horizontal, ry=90° colapsa em linha vertical, z=+3 maior que z=0
maior que z=-3, rx=62.2°/ry=64.8°/rz=9° (valores do vídeo original) achata
a camada em 3D, escala continua funcionando, z=-353.84 deixa a camada bem
pequena/longe — todos passaram. Atribuição Apache-2.0 ao AbsentMotion
preservada (licenses/AbsentMotion/ e Sobre).

Limitações: a verificação aqui foi só cadeia de patches, `node --check`,
balanceamento, guardas, greps e o teste de projeção — sem JDK neste
ambiente, não houve compilação Kotlin nem teste Android. Validação Android
depende dos testes do workflow. O preview durante o play continua sendo
fotografia via bridge (~10fps) — o playhead é liso, mas o conteúdo do
preview não é o canvas ao vivo do WebView; expor o canvas ao vivo exigiria
alinhar o canvas com a caixa do preview no Compose, grande demais para um
overlay, e fica como pendência. A perspectiva em mídia é uma afim de 3
cantos — sob inclinação muito forte o 4º canto desvia levemente do
paralelogramo projetado exato. O comportamento do play liso, do gutter, do
popover e da rotação 3D só dá para confirmar no aparelho. Ainda faltam,
como pendências de motor: camada de Luz, Legendas e as opções de qualidade
do painel lateral do original (Um quarto, Proxy, Desfoque completo,
Pré-renderizar).

Correção durante o teste (07/12/2026): a primeira versão do patch deixava
uma chave `}` a mais no fecho da timeline (681/682) — o fecho novo tinha
4 closes depois do botão + quando o correto são 3 (Box externo, Column,
função). Corrigido no `apply-v9.py` antes de qualquer subida; cadeia
V6→V7→V8→V9 retestada da base fresca depois da correção, exit 0 nos quatro,
chaves/parênteses balanceados.

Correção (07/12/2026): o primeiro build da V9 (run 47820126977, head 4bd5403) FALHOU no passo "Compile app and instrumentation tests", task `:app:prepareUi`: `scripts/prepare_assets.py:8` — `AssertionError: HTML original changed`. Causa: a V9 editava `ui/index.html` junto com `ui/engine-host.html`, mas o `prepare_assets.py` exige que `ui/index.html` seja byte-idêntico a `original/Ultra-Motion.html` (trecho antes de `<script src="effects-data.js">`) e o build falha se ele mudar. Correção: o `apply-v9.py` agora corrige SÓ o `ui/engine-host.html` — que é o que o app carrega (`MainActivity.java:20`, `HOME=.../assets/engine-host.html`) — e não toca mais no `index.html`. Reproduzido localmente antes da correção (falha idêntica) e confirmado depois: cadeia V6→V7→V8→V9 exit 0 nos quatro e `prepare_assets.py` passa ("Original HTML/CSS preserved"), com o trecho guardado do `index.html` idêntico ao original e o `proj3` só no `engine-host.html`.
