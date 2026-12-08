# Genesys V19 — Painel de extensões CEP (Motion Bro como alvo)

## §0. Estado da verificação (leia primeiro)

**A verificação por execução da cadeia com CLONE FRESCO foi
CONCLUÍDA pelo coordenador em 08/12/2026 ~02:40 -03**, sob
autorização explícita do WIZE ("Pode rodar a verificação", 23:25,
07/12/2026): cadeias 1 e 2 (clone fresco, HEAD `e06f8ad9`, hash
`009f326a` OK) — V6→V19 exit 0, `node --check` OK nos 9 JS,
`prepare_assets` exit 0, `index.html` byte-idêntico, guardas OK,
diff cadeia × `work/` **9/9 byte-idêntico**; testes Node re-rodados
contra a árvore da cadeia 1: `test-extensions.js` **122 OK, 0
FALHOU**, `test-panel-e2e.js` **55 OK, 0 FALHOU**. Detalhes em
`work/TEST_LOG.md` §0. **V19 VERIFICADA POR EXECUÇÃO.**

Novidade registrada em `MEMORY.md` durante esta construção: **o WIZE
autorizou em 07/12/2026 23:25 ("Pode rodar a verificação")**, e a
autorização vale também para as cadeias da V19 e V20. Ou seja: esta
versão **não** ficou pendente por falta de autorização — ficou pendente
porque rodar a cadeia fresca é tarefa do **coordenador** (que vai
rodá-la agora com a autorização em mãos). O que foi verificado por
execução nesta máquina está no §0.1; o resto é verificação por
leitura/simulação rigorosa.

### §0.1 O que FOI verificado por execução (nesta máquina)

- Instalador/manifesto/painel/bootstrap/eval/pacotes
  (`test-extensions.js`, AeScript mockado): **122 OK, 0 FALHOU**.
- RPCs ponta a ponta + o painel sintético RODANDO
  (`test-panel-e2e.js`, motor real + `genesys-native-api.js` **gerado
  pelo smoke**): **55 OK, 0 FALHOU** — incluindo o `panel.js` da
  extensão sintética chamando `CSInterface.evalScript` e recebendo
  `numItems=1` e `mbHello()` do ScriptPath no DOM.
- Smoke do `apply-v19.py` sobre árvore pós-V18 mínima (montada de
  `~/workspace/genesys-v18-patch/work/`): **exit 0**;
  `ui/ae-extensions.js` **byte-idêntico** ao arquivo testado;
  `node --check` OK em `ae-extensions.js` e
  `genesys-native-api.js`; 2ª execução **falha** (guarda V19);
  aplicação sobre árvore pós-V17 **falha** (guarda de marcadores V18);
  marcadores V6–V18 preservados; `fxcat` ausente; balanço Kotlin
  **0/0/0** antes e depois.
- `node --check` OK em `ae-extensions.js` (fonte) e
  `ci/apply-v19.py` == `apply-v19.py` (byte-idêntico, `cmp`).
- `android.yml` do patch: YAML válido, com exatamente as 3 mudanças
  V19 sobre o do patch V18.

Detalhes em `work/TEST_LOG.md`.

## §1. Escopo

1. **Instalador de extensões CEP:** aceita `.zxp` (que é um zip) e
   `.zip` com extensão. O Kotlin descompacta (ZipInputStream, mesmo
   padrão do `unzipAep` da V17), cada arquivo sobe por
   `ae.stageExtensionFile` e a instalação finaliza em
   `ae.installExtension`, que valida a presença de `CSXS/manifest.xml`
   e lê o manifesto (id, nome, versão, painéis com `MainPath` +
   tamanho inicial). Rejeita com mensagem clara: manifesto ausente,
   zip inválido, painel sem `MainPath`, `MainPath` fora do pacote.
   Extensões são carregadas como **dados**, nunca como app (como no
   Nova). Lista de instaladas persistida em localStorage, como os
   Scripts da V18 e os Pedidos da V16, com instalar/remover.
2. **Painel da extensão:** o HTML do painel abre num **WebView
   PRÓPRIO** (separado do WebView do motor), dentro de um diálogo
   flutuante do Compose com o tamanho inicial do manifesto e
   **redimensionável pelo canto** (como o Nova faz com o Motion Bro).
   O `CSInterface` injetado no painel tem a mesma interface do desktop
   (`evalScript` → motor da V18; `getExtensionID`; `getSystemPath` —
   só os caminhos virtuais da extensão; `closeExtension` /
   `requestOpenExtension`; `getHostEnvironment`; `getScaleFactor`) +
   extras Genesys (`getInstalledPacks`, `applyPackPreset`,
   `getPackFile`). O `evalScript` do painel executa no motor da V18 e
   devolve o resultado (modo expressão da V18) para o painel.
3. **Motion Bro como alvo:** o suporte foi implementado para ele
   funcionar — painel abre, `evalScript` roda (com o `.jsx` de
   `ScriptPath` da extensão prefixado, então as funções dele ficam
   disponíveis, como no desktop), pacotes instalados como dados
   aparecem e os presets aplicam via importadores V16/V17. **Não foi
   testado com o Motion Bro real** (não temos a extensão aqui) — ver
   §8.
4. **11 RPCs novos** no padrão dos existentes (§5) + UI Kotlin
   (instalar extensão, lista, abrir painel, fechar, instalar pacote).
5. **Testes:** extensão CEP sintética mínima (manifesto + painel que
   chama `CSInterface.evalScript("app.project.numItems")` e mostra o
   resultado) testada ponta a ponta em harness Node.

## §2. Formato da extensão (o que o instalador aceita)

- Arquivo `.zxp` ou `.zip` (máx. 20 MB no seletor, máx. 500 entradas,
  máx. 4 MB por arquivo; caminhos com `..` são rejeitados).
- `CSXS/manifest.xml` na raiz do zip **ou um nível abaixo** (quando
  tudo vem dentro de uma pasta — o prefixo é descartado).
- Manifesto CEP (`ExtensionManifest`): `ExtensionBundleId` (vira o id
  da extensão), `ExtensionBundleName`, `ExtensionBundleVersion` e
  `DispatchInfoList/Extension/DispatchInfo` por painel, com
  `Resources/MainPath` (obrigatório — o HTML do painel),
  `Resources/ScriptPath` (opcional — o `.jsx` da extensão),
  `UI/Menu` (vira o título do painel) e `UI/Geometry/Size/Width` e
  `Height` (tamanho inicial; padrão 640×480).
- Limites do armazenamento (localStorage, como os Scripts da V18):
  máx. 20 extensões, ~5 MB de arquivos por extensão; pacotes: máx. 10
  por extensão, ~10 MB de presets por pacote.
- Reinstalar uma extensão com o mesmo id **substitui** os arquivos e
  **mantém** os pacotes instalados.

## §3. Sandbox (leia com atenção — honestidade)

O painel é conteúdo de terceiros. Ele roda **num WebView separado do
WebView do motor**, com estas fronteiras:

- **Sem acesso ao motor:** o WebView do painel não tem
  `GenesysNativeApi`, não tem `addJavascriptInterface` do app (só a
  ponte `GenesysPanelBridge`, abaixo) e não carrega nenhum arquivo do
  motor.
- **Sem rede:** `shouldOverrideUrlLoading` bloqueia toda navegação e
  `shouldInterceptRequest` devolve resposta vazia para todo
  sub-recurso; `allowFileAccess=false`,
  `allowFileAccessFromFileURLs=false`,
  `allowUniversalAccessFromFileURLs=false`,
  `mixedContentMode=MIXED_CONTENT_NEVER_ALLOW`. Scripts e CSS
  **externos** (`http/https`) são removidos no inline e viram
  comentário; o painel que precisa de rede não funciona (documentado
  como limitação).
- **Ponte estreita:** a única saída do painel é o objeto
  `GenesysPanelBridge`, com 6 métodos — `evalScript(code, cbId)`,
  `listPacks(cbId)`, `applyPackPreset(pack, file, cbId)`,
  `getPackFile(pack, file, cbId)`, `closeExtension()`,
  `requestOpenExtension(id)` — todos **sempre com o id da extensão
  aberta** (o painel não escolhe outra extensão; o Kotlin impõe o id).
  Não há RPC genérico do motor exposto ao painel.
- **evalScript sandboxed pela V18:** o código do painel roda no
  executor da V18 (modo expressão, com o `.jsx` de `ScriptPath`
  prefixado) — mesmo sandbox cooperativo da V18 (sombreamento de
  globais + modo estrito; **não é fronteira contra autor malicioso
  determinado** — ver GENESYS_V18.md §3). Vale a mesma regra prática:
  instale extensões só de fontes confiáveis.
- **Origem própria por extensão:** o painel é carregado com
  `loadDataWithBaseURL("https://genesys-extension/<id>/", ...)` — cada
  extensão tem sua origem (o `localStorage` do painel é isolado por
  extensão) e `getSystemPath` devolve só caminhos virtuais
  (`genesys-extension://<id>/`, `genesys-extension://<id>/data/`).
- **Inline:** scripts e CSS **locais** da extensão são embutidos no
  HTML na abertura; imagens locais pequenas (≤ ~200 KB) viram data
  URI; o resto perde o `src` (fica o `alt`). O painel que busca
  arquivos locais via `fetch()` não funciona — os dados entram pelo
  `CSInterface` (pacotes) ou embutidos no HTML.

## §4. ScriptPath (.jsx da extensão) — como funciona e o limite

No desktop, o CEP carrega o `.jsx` de `ScriptPath` na engine e as
funções ficam disponíveis para todo `evalScript` do painel. O Genesys
não tem sessões de engine (cada `runScript` da V18 cria um contexto
novo), então a V19 **prefixa o conteúdo do `.jsx` a cada `evalScript`
do painel** (em `AeExtensions.evalPanelScript`):

- Se o código do painel é uma **expressão**, o combinado é
  `startup + "\nreturn (" + codigo + "\n);"` em modo statement — o
  valor da expressão volta em `value`, como no `evalScript` da V18.
- Se não é expressão, o combinado é `startup + "\n" + codigo` em modo
  expressão da V18 (multi-statement com `return` no topo continua
  funcionando).
- A detecção de expressão é só por sintaxe (`new Function`, sem
  executar).

Consequências honestas:

- O `.jsx` de `ScriptPath` precisa ser **só definições** (funções,
  constantes): efeitos colaterais no projeto se repetiriam a cada
  `evalScript`, e um `return` no topo dele abortaria o código do
  painel.
- **`.jsxbin` não executa** (limitação da V18): `ScriptPath` `.jsxbin`
  é ignorado — o painel abre mesmo assim e `openExtensionPanel`
  devolve `startupNote` avisando. É por isso que os scripts `.jsxbin`
  do Motion Bro **não rodam** (ver §8).

## §5. RPCs novos (genesys-native-api.js)

| RPC | Entrada | Saída |
|---|---|---|
| `ae.stageExtensionFile` | `{uploadId, path, data(base64)}` | `{files:n}` (staging em memória) |
| `ae.installExtension` | `{uploadId, name}` | `{extensions}` (valida manifesto) |
| `ae.abortExtensionUpload` | `{uploadId}` | `{ok:true}` |
| `ae.listExtensions` | — | `{extensions:[{id,name,version,panels:[{id,title,width,height}],packs,installedAt}]}` |
| `ae.removeExtension` | `{id}` | `{extensions}` |
| `ae.openExtensionPanel` | `{extId, panelId}` | `{id,name,panelId,title,width,height,html,startupNote,notes}` (html embutido) |
| `ae.evalPanelScript` | `{extId, code}` | `{result,state}` (modo expressão, com ScriptPath) |
| `ae.installExtensionPack` | `{uploadId, extId, name}` | `{packs}` |
| `ae.listExtensionPacks` | `{extId}` | `{packs:[{name,installedAt,files:[{path,kind}]}]}` |
| `ae.getExtensionPackFile` | `{extId, pack, file}` | `{path,kind,data(base64)}` |
| `ae.applyPackPreset` | `{extId, pack, file}` | `{report,state}` (`.ffx` na camada selecionada via V16; `.aep` como projeto via V17) |

`ae-extensions.js` é carregado em `engine-host.html` entre
`ae-script.js` e `genesys-native-api.js`. `ae.applyPackPreset` sem
camada selecionada falha com "Selecione uma camada antes de aplicar o
preset".

## §6. UI Kotlin ("Extensões do AE")

- **Botão "Extensões do AE"** no painel de efeitos (abaixo de
  "Scripts do AE") + **entrada no menu** ("Extensões do AE").
- **Diálogo "Extensões do AE":** lista de instaladas (nome + versão,
  painéis com "Abrir", "Instalar pacote…" e "Remover" por extensão,
  contagem de pacotes), botão "Instalar extensão (.zxp/.zip)…".
- **Painel flutuante:** `Dialog` sem largura padrão da plataforma,
  com barra de título (nome do painel + "Fechar"), o WebView do painel
  (`AndroidView`, destruído ao fechar) e **alça de redimensionar no
  canto inferior direito** (arrastar muda largura/altura, com limites
  280–1000 × 200–800 dp; o tamanho inicial vem do manifesto). O botão
  voltar do aparelho fecha o painel (`BackHandler`).
- A ponte `CepPanelBridge` (classe privada em `NativeWorkspace.kt`)
  recebe `evalScript`/`listPacks`/`applyPackPreset`/`getPackFile` do
  painel, chama os RPCs pela `scope` (Main) e devolve o resultado por
  `evaluateJavascript("window.__genesysCepCallback(id, json)")`.
  `closeExtension`/`requestOpenExtension` voltam para a UI pelo
  `Handler` principal.

## §7. Arquivos tocados

| Arquivo | Mudança |
|---|---|
| `ui/ae-extensions.js` | **NOVO** — instalador, manifesto, painel, bootstrap, pacotes (540 linhas, byte-idêntico ao testado) |
| `ui/engine-host.html` | carrega `ae-extensions.js` depois de `ae-script.js` (+1 linha) |
| `ui/genesys-native-api.js` | cola (`aeEvalPanelScript`, `aeApplyPackPreset`) + 11 RPCs `ae.*` (+45 linhas, 0 removidas) |
| `android/.../migration/NativeWorkspace.kt` | `CepPanelBridge`, estados, pickers (.zxp/.zip e pacote), botão, menu, diálogo, painel flutuante redimensionável (+234/−3 linhas — as 3 são as linhas modificadas, sem perda) |
| `ci/apply-v19.py` | overlay (este patch; cópia byte-idêntica em `ci/` do patch) |

Não tocados: `ui/index.html`, `ui/gpu-data.js`, `ui/effects-data.js`,
`ui/ae-data.js`, `ui/genesys-render-core.js`, `ui/ae-import.js`,
`ui/ae-aep.js`, `ui/ae-script.js`, `.github/workflows/android.yml` (o
patch inclui um `android.yml` com as 3 mudanças V19 sobre o do patch
V18: path `ci/apply-v19.py`, passo V19 após o V18 com `node --check`
de `ae-extensions.js` + `genesys-native-api.js`, artefato
`Genesys-V19-source`).

## §8. Limitações honestas e pendências

- **Motion Bro real não testado:** o suporte foi construído e testado
  com a extensão sintética; o Motion Bro de verdade não estava
  disponível aqui. No Poco, instalar o `.zxp` dele e abrir o painel é
  o teste que falta. O que já se sabe que vai limitar:
  - **`.jsxbin` não executa** (limitação da V18): os scripts do
    Motion Bro são `.jsxbin` em grande parte — esses falham com
    mensagem clara; os `.jsx` rodam. O painel abre e os pacotes de
    presets continuam instaláveis/aplicáveis.
  - **ScriptPath precisa ser só definições** (§4): se o `.jsx` do
    Motion Bro tiver efeitos colaterais no projeto, eles se repetem a
    cada `evalScript`.
  - **Sem rede no painel** (§3): se o painel do Motion Bro busca
    arquivos locais via `fetch()` ou chama URLs externas, isso não
    funciona nesta versão.
- **Preview continua foto ~10fps** (Fase 3 da V13, fora desta versão).
- **Expressões não são avaliadas** — `expression` é guardada com
  aviso; o avaliador é a V20 (a API da V18 é a base dele).
- **Luz não existe** no motor — `addLight` cria nulo com aviso.
- **Escala não-uniforme sem efeito visual** — chaves `sx`/`sy`
  guardadas + aviso (motor só tem escala uniforme).
- **Sólido sem largura/altura** — vira forma Retângulo (aviso).
- **Câmera sem POI/Zoom** — erro claro.
- **Blending modes, lock/shy/guide, `app.open/quit`** — erro claro.
- **Efeitos sem equivalente** (ex.: Twixtor, Fractal Noise, Curves,
  Magic Bullet Looks, Lumetri) — pedido registrado + erro claro; ver
  `FFX_COVERAGE.md` (83% dos 147 efeitos mais comuns importam de
  alguma forma).
- **Sandbox cooperativo** (§3) — não é fronteira contra autor
  malicioso determinado; instale extensões só de fontes confiáveis.
- **Verificação por execução da cadeia fresca PENDENTE** (§0) — com
  autorização do WIZE já concedida (23:25); a cargo do coordenador.
- **Exportar 1440/2160p não funciona** apesar de a criação ter padrão
  2160p/120fps (limitação pré-existente, da V13).
- Abrir/Compartilhar após exportar não implementado (o motor não
  retém a URI — limitação pré-existente, da V13).

## §9. Próximos passos

- V20 = avaliador de expressões + difíceis (Twixtor, Looks completo,
  ZT AutoShader 2 — ver roadmap no `NOVA_PLUGIN_MECHANISM.md` §6).
- Teste no Poco com o Motion Bro real (instalar o `.zxp`, abrir o
  painel, instalar um pacote, aplicar um preset).
- Rodar a cadeia fresca (V6→V19) após a autorização do WIZE — já
  concedida; a cargo do coordenador.
