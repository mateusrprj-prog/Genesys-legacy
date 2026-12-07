# Genesys V8 — transporte, trilho do preview, timeline e rotação ao vivo (fiel ao AbsentMotion)

A Home e o painel de criação permanecem da V5/V6. O ZIP base V6 permanece
intacto — não foi renomeado nem reenviado; o workflow aplica ci/apply-v6.py,
ci/apply-v7.py e, logo depois, ci/apply-v8.py antes de compilar, e publica o
código consolidado como artifact Genesys-V8-source. Não renomeie nem reenvie
o ZIP base. O hash travado do ZIP base em android.yml não mudou.

Editor: o transporte agora tem 7 botões com o play exatamente no centro
(desfazer, refazer, anterior, play, próximo, Duplicar camada, Tela cheia) e
o `+` saiu do transporte para o botão laranja da timeline; o trilho do
preview virou um contêiner com rótulos (Grade, Câmera, Atualizar) e um bloco
de zoom −/%/+ em passos de 50/75/100%, com um selo de lupa + porcentagem no
canto superior esquerdo do preview; a timeline foi reescrita como a do
original — sem linha superior, sem coluna "Camadas", sem régua com rótulos
(faixa fina de ticks sem texto, mantendo o seek), playhead de altura total
com bolha de tempo "00:00:00", clipes listrados por tipo, pílula olho+ponto
por trilha, botão + laranja 56dp no canto inferior direito e zoom por pinça
— e o estado vazio da V7 ("Nenhuma camada ainda") foi removido: com zero
camadas a timeline mostra só ticks, playhead e o botão +; o Texto saiu da
linha larga da aba Forma para a barra lateral do painel Adicionar (Caneta,
Texto, Fechar); e a rotação — assim como Posição, Escala, Inclinação e
Opacidade — agora atualiza o preview ao vivo durante o arraste, por um
método novo e barato no motor (`layers.transformLive`, sem undo e sem
refresh completo; o commit no fim do gesto continua existindo, com undo).
Só `NativeWorkspace.kt` e `genesys-native-api.js` mudaram; os comandos de
motor são os mesmos de antes. A nova versão continua 0.16.0-native-preview
(28) — a V8 é só UI + um método de preview ao vivo, não muda versão.

O atraso do preview afetava todos os gestos de transformação, não só a rotação: girar, aumentar/diminuir o tamanho (escala), mover (posição), inclinar e opacidade só atualizavam ao soltar o dedo. A V8 corrige todos — cada gesto agora envia o valor ao motor durante o arraste (`layers.transformLive`), e o commit no fim do gesto continua existindo, com undo.

Tudo da V6 foi preservado: pincel com cor e espessura, previewFit,
EditorTimelineV6 como ponto de partida, painel "Tempo e organização",
biblioteca de efeitos em grade, exportação em tela cheia. Tudo da V7 foi
preservado exceto o explicitamente mandado mudar aqui (o estado vazio da
timeline e a linha larga do Texto). Teste local: apply-v8.py rodado sobre a
cópia do arquivo pós-V7 da fonte (que já contém os overlays V6+V7), exit 0;
o script falha se rodado sobre o arquivo pré-V7 e falha se rodado duas
vezes. A cadeia completa V6→V7→V8 a partir da base fresca fica para a etapa
de subida, quando o workflow a executa. Atribuição Apache-2.0 ao
AbsentMotion preservada (licenses/AbsentMotion/ e Sobre).

Limitações: a verificação aqui foi só por diff, greps e checagem de
chaves/parênteses balanceados, mais `node --check` no JS tocado — sem JDK
neste ambiente, não houve compilação Kotlin nem teste Android. Validação
Android depende dos testes do workflow. O comportamento da pinça (zoom da
timeline) e do preview ao vivo durante o arraste só dá para confirmar no
aparelho: se a pinça conflitar com a rolagem ou o arraste de clipes, o
retorno é um detector que só reage com 2 dedos (como o do original). Ainda
faltam, como pendências de motor: camada de Luz, Legendas e as opções de
qualidade do painel lateral do original (Um quarto, Proxy, Desfoque
completo, Pré-renderizar).

Correção (07/12/2026): o primeiro build da V8 falhou em
`:app:compileDebugKotlin` com um único erro — `Modifier.align` na linha do
botão + da timeline não podia ser chamado dentro da Column rolável das
trilhas. O botão foi movido para ser filho direto do Box da área da
timeline (mesma posição visual, canto inferior direito), onde o `align`
vale. Cadeia V6→V7→V8 retestada localmente a partir da base fresca depois
da correção, exit 0 nos três, chaves/parênteses balanceados.
