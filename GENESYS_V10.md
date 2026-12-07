# Genesys V10 — gesto de transformação liso, playhead igual ao original e voltar ao início após o fim

A Home e o painel de criação permanecem da V5/V6. O ZIP base V6 permanece
intacto — não foi renomeado nem reenviado; o workflow aplica ci/apply-v6.py,
ci/apply-v7.py, ci/apply-v8.py, ci/apply-v9.py e, logo depois,
ci/apply-v10.py antes de compilar, e publica o código consolidado como
artifact Genesys-V10-source (os artifacts Genesys-V8-source e
Genesys-V9-source continuam sendo publicados). Não renomeie nem reenvie o
ZIP base. O hash travado do ZIP base em android.yml não mudou. A nova versão
continua 0.16.0-native-preview (28) — a V10 é UI + 1 parâmetro no
`preview.live`, não muda versão.

1) Gesto de transformação liso. Causa raiz: o `liveTransform` da V8 tinha
duas travas que descartavam valor — `if(liveBusy) return` e
`if(now-liveAt<60) return` — então durante um arraste rápido a maioria dos
eventos do dedo era descartada e o valor aplicado ao motor só andava a
~16fps com até 60ms + round-trip de atraso; e cada frame ao vivo fazia dois
RPCs sequenciais (`layers.transformLive` + `frame(live=true)` →
`preview.live` em 480px → base64 → decode), com o bitmap como gargalo.
Agora valor e bitmap estão separados: o `transformLive` é enviado em todo
evento do dedo, sem o throttle de 60ms, no padrão "pendente mais recente" —
se um RPC estiver em voo, só o valor mais novo fica guardado (`livePending`)
e é enviado quando o voo termina; o último valor nunca é descartado, só os
intermediários já superados. O bitmap ao vivo é pedido pequeno
(`preview.live` ganhou o parâmetro opcional `maxSide`, padrão 480, e o
caminho do gesto pede ~240px) e com throttle próprio de ~50ms; no fim do
gesto o commit continua pedindo o frame em tamanho normal (480) como hoje.
O commit com undo no `onDragEnd` e a reversão no `onDragCancel` não
mudaram, e o loop do `playClock` da V9 (frame a cada 6º tick, ~10fps)
continua exatamente igual — só o caminho do gesto muda de tamanho/throttle.

2) Playhead igual ao original. Causa raiz: o playhead era filho da `Column`
das trilhas, disposto no fluxo abaixo dos clipes — a linha salmão só
aparecia como um toquinho embaixo do último clipe e a bolha ficava embaixo
das trilhas (ou cortada na borda esquerda em t=0, pelo offset de -31dp).
Agora o playhead é um overlay dentro do `Box(Modifier.width(trackWidth))`,
irmão da `Column` de ticks+trilhas e desenhado depois dela (por cima dos
clipes e da régua, como o `drawPlayhead` do original): linha branca
(`Am.OnDark`, 2dp) de altura total, do topo da faixa de ticks até embaixo, e
bolha separada no topo, com o x travado para ficar sempre visível
(`bubbleX = (trackWidth*x(scrub) - 32.dp).coerceIn(0.dp, trackWidth -
64.dp)`, o mesmo `maxOf(minLeft, ...)` do original), mostrando
`tc(scrub,fps)` — ela acompanha o ponteiro no scrub E durante o play, pois
`scrub` já segue `shownTime`/`playClock`. Bolha e linha não interceptam
toque (sem `pointerInput`/`clickable`): o tap/drag de seek na faixa de
ticks continua funcionando por baixo. Desvio do plano: a altura da linha
usa `14.dp+42.dp*layers.size` (a altura exata do conteúdo) em vez de
`fillMaxHeight` — a `Column` rolável mede os filhos com altura ilimitada e
`fillMaxHeight` receberia restrição infinita; o resultado visual é o mesmo
(do topo da régua até embaixo). Mantidos: `playClock` a ~60fps, `scrub`,
seek por tap/drag, arraste de clipe, losangos de keyframe, gutter de 72dp,
botão + laranja, zoom por pinça, estado vazio.

3) Voltar ao início após o fim. Causa raiz: o motor para sozinho no fim
(`tick`: `if(t>=D){if(loop)t=0;else{t=D;stop()}}`) e `play()` só liga
`playing=true` a partir do `t` atual, sem reiniciar — apertar play de novo
não fazia nada. Agora o botão play, se não estiver tocando E
`time >= duration - 1.0/fps` (no fim, com tolerância de 1 frame), faz
`seek(0)` e depois `play` numa única ação sequencial (`run{...}` + `refresh()`,
o mesmo padrão do helper `run`/`command`); no meio da timeline o
comportamento não muda e, tocando, pausa como hoje. O botão "anterior": no
fim vai para `seek(0)`; senão mantém `seek(time - 1/fps)` (frame anterior,
com o clamp a 0 que já existe). Com loop ligado nada muda: o `tick` volta
sozinho para 0 e o botão play nem chega ao caso "no fim e parado". Só
Kotlin, sem tocar no motor.

Tudo da V6/V7/V8/V9 foi preservado: transporte com 7 botões, `transformLive`
+ commit com undo, gutter de 72dp com olho+ponto, popover do preview no
botão de tela cheia, `proj3` só no `engine-host.html`, trilhas coloridas por
tipo, Texto na barra lateral do Adicionar, `previewFit`, `preview.live` a
~10fps durante o play. Teste local: base fresca do repo (hash do ZIP
confirmado 009f326aa9981f67b0ae595a4e5b7eb8dc294610) → apply-v6 → apply-v7 →
apply-v8 (versão corrigida) → apply-v9 (versão corrigida, commit 0934718) →
apply-v10, exit 0 nos cinco; `scripts/prepare_assets.py` passa depois da
cadeia ("Original HTML/CSS preserved"); `node --check` em
`genesys-native-api.js` OK; chaves 685/685, parênteses 2030/2030 e
colchetes 2/2 no Kotlin, profundidade final 0; Kotlin 506 → 510 linhas;
guardas: 2ª execução falha ("V10 já aplicada") e execução sobre pré-V9
falha ("não é pós-V9"); marcadores V10 presentes (`livePending`,
`frame(live=true,maxSide=240)`, `maxSide:Int=480`, `bubbleX`,
`coerceIn(0.dp,trackWidth-64.dp)`, linha branca `Am.OnDark`, `seek(0)` +
`play` no fim, "anterior" para 0 no fim) e ausências confirmadas (sem linha
salmão `Am.Accent`, sem offset -31dp, sem throttle de 60ms); `engine-host.html`
e `index.html` byte-idênticos antes e depois da V10 (hashes conferidos),
`proj3` só no `engine-host.html` (2 ocorrências) e ausente no `index.html`
(0), trecho guardado do `index.html` idêntico ao original. O diff do
`genesys-native-api.js` pós-V9 → pós-V10 é exatamente 1 linha
(`preview.live`); o diff do Kotlin são só as 4 mudanças dos 3 itens.

Limitações: a verificação aqui foi só cadeia de patches, `node --check`,
balanceamento, guardas, greps e `prepare_assets.py` — sem JDK neste
ambiente, não houve compilação Kotlin nem teste Android. Validação Android
depende dos testes do workflow. O preview durante o play e durante o gesto
continua sendo fotografia via bridge (~10fps no play, ~20fps no gesto) — o
playhead é liso e o valor acompanha o dedo, mas o conteúdo do preview não é
o canvas ao vivo do WebView; expor o canvas ao vivo exigiria alinhar o
canvas com a caixa do preview no Compose, grande demais para um overlay, e
fica como pendência. O comportamento do gesto liso, do playhead e do voltar
ao início só dá para confirmar no aparelho. Ainda faltam, como pendências
de motor: camada de Luz, Legendas e as opções de qualidade do painel
lateral do original (Um quarto, Proxy, Desfoque completo, Pré-renderizar).

Correção durante o teste (07/12/2026): a primeira versão do patch tinha o
guarda do JS como `"a.maxSide" not in a`, que falhava sempre porque
`preview.frame` já usa `a.maxSide` — o guarda passou a ser o marcador
específico `"'preview.live':a=>"`. Corrigido no `apply-v10.py` antes de
qualquer subida; cadeia V6→V7→V8→V9→V10 retestada da base fresca depois da
correção, exit 0 nos cinco.
