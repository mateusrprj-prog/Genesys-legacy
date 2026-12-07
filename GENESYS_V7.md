# Genesys V7 — interior do editor redesenhado (fiel ao AbsentMotion)

A Home e o painel de criação permanecem da V5/V6. O ZIP base V6 permanece
intacto — não foi renomeado nem reenviado; o workflow aplica ci/apply-v6.py
e, logo depois, ci/apply-v7.py antes de compilar, e publica o código
consolidado como artifact Genesys-V7-source. Não renomeie nem reenvie o ZIP
base. O hash travado do ZIP base em android.yml não mudou.

Editor: o painel Adicionar virou grade de Tiles com ícones (Câmera, Objeto
nulo, Grupo, na ordem do original — sem Luz, porque o motor não tem camada
de luz); o trilho do preview usa ícones vetoriais com rótulo em vez de
glifos soltos (`#`, `75%`, `↻`); a timeline vazia virou um bloco desenhado
com ícone, título e instrução; as trilhas agora têm cor por tipo (câmera
rosa `#C32F5B`, texto amarelo, áudio roxo, resto verde) e um ponto colorido
antes do nome da camada; cabeçalhos e rótulos consistentes (título do
painel = aba ativa, rótulos em Bold quando ativos, contador "Sem camadas"
quando vazia). Só `NativeWorkspace.kt` mudou; os comandos de motor são os
mesmos de antes. A nova versão continua 0.16.0-native-preview (28) — a V7
é só UI, não muda versão.

Tudo da V6 foi preservado: pincel com cor e espessura, zoom da timeline,
previewFit, EditorTimelineV6, painel "Tempo e organização", biblioteca de
efeitos em grade, exportação em tela cheia. Teste local: fonte V6 fresca →
apply-v6.py → apply-v7.py gera um NativeWorkspace.kt idêntico ao da V7
(verificado por diff, exit 0 nos dois scripts). Atribuição Apache-2.0 ao
AbsentMotion preservada (licenses/AbsentMotion/ e Sobre).

Limitações: a verificação aqui foi só por diff e checagem de chaves/
parênteses balanceados — sem JDK neste ambiente, não houve compilação
Kotlin nem teste Android. Validação Android depende dos testes do
workflow. Ainda faltam, para a V7.1: ícone de Grupo portado do AbsentMotion,
biblioteca de efeitos com miniaturas, reorganização da grade Ferramentas na
ordem do original e timeline completa (zoom por gesto, bookmarks).
