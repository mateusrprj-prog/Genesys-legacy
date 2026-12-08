# Genesys V16 — Leitor .aex via PiPL + Importador .ffx

**Base:** pós-V15. Cadeia: V6→V13 (scripts `ci/` do repo) + V14 (`apply-v14.py`, local) + V15 (`apply-v15.py`, local) + V16 (este script).
Repo: `mateusrprj-prog/Genesys`, branch main, HEAD `e06f8ad9d24df6c4d75a11cabbf47ced715a4b20`, ZIP base `genesys-build.zip`, hash travado `009f326aa9981f67b0ae595a4e5b7eb8dc294610`.
**Nada sobe ao GitHub nesta versão.** O overlay NÃO toca em `.github/workflows/android.yml` — o `android.yml` deste diretório é a proposta para o workflow, com as 3 mudanças V16 sobre o do patch V15.

## 0. Status da verificação — leia primeiro

A verificação por execução da **cadeia completa (clone fresco V6→V16)** foi **FEITA PELO COORDENADOR** (ver `work/TEST_LOG.md` §8): cadeia 1 + cadeia 2, 8/8 byte-idêntico, `prepare_assets.py` passa, guardas OK, PiPL testado contra o ZTAutoShader2.aex real ("0 de 1 efeito(s) já rodam no Genesys", pedido registrado). O que **foi verificado por execução** pelo implementador (ver `work/TEST_LOG.md`):

- O `apply-v16.py` aplicado sobre a **árvore pós-V15 verificada** (`work/` do patch V15, cuja cadeia 1+2 foi verificada por execução e reproduziu 7/7 byte-idêntico) — exit 0, saídas byte-idênticas aos arquivos testados em Node.
- Testes Node do parser e do importador: **52 OK / 0 falhou** (parser PiPL/RIFX) e **38 OK / 0 falhou** (ponta a ponta com o motor real pós-V15) — incluindo o **ZT AutoShader 2.aex REAL** e um **.ffx sintético** construído em Node.
- `node --check` OK em `ae-import.js` e `genesys-native-api.js` pós-V16; balanço Kotlin 0/0/0; guardas, marcadores V6–V15 preservados e ausências 0, todos verificados por leitura sobre a saída.
- O que ficou pendente: validação contra `.ffx` reais do WIZE (só existe o sintético) e o build no GitHub Actions (só após aprovação do WIZE no final de todas as versões). O `work/` deste patch foi confirmado pelo coordenador como saída de cadeia fresca (cadeia 1 + cadeia 2, 8/8 byte-idêntico — ver `work/TEST_LOG.md` §8).

## 1. O que a V16 faz

### 1.1 Leitor .aex via PiPL (não executa a DLL)
- `ui/ae-import.js` (`window.AeImport`): parser PE — cabeçalho DOS `MZ` → offset PE → seções → diretório de recursos `.rsrc` → recurso PiPL (por nome `PIPL`, case-insensitive, ou id `16000`; vários recursos PiPL por arquivo são suportados). O PiPL é uma lista de propriedades `8BIM` com tipo OSType, id e comprimento; o parser lê strings Pascal (`name`, `catg`, `eMNA`) e C string (`8664`, entry point) e extrai: nome, categoria, match name, entry point, versão (`eVER`), `ePVR`/`eSVR`.
- Cada efeito encontrado é mapeado via `ae-data.js` (141 entradas, **não reescrita** nesta versão): efeito com entrada = "já roda"; sem entrada = "não implementado" e **registra um pedido** (ver 1.3).
- Relatório na UI: "X de Y efeito(s) já rodam no Genesys" + lista dos que faltam.
- Entrada: seletor de arquivo do Android, reaproveitando o padrão `OpenDocument` da importação de `.cube` (V14) em `NativeWorkspace.kt` (`aePicker`). Os bytes vão como **base64** num único RPC e são decodificados para `ArrayBuffer` no JS. **Limite prático: 4 MB no Kotlin, ~4,5 MB no JS** (base64 máx. 6.000.000 chars). O `.aex` do ZT tem 158 KB; presets `.ffx` típicos têm menos de 1 MB — folga ampla.

### 1.2 Importador .ffx (RIFX)
- Parser RIFX em `ui/ae-import.js`, big-endian (aceita também `RIFF` little-endian): chunks com fourcc + tamanho. `fnam` = match name do efeito; `pdnm` = nome do parâmetro (um `pdnm` extra com `|` separa itens de popup); `tdsn` = nome de exibição; valores e keyframes em streams tipados — tags `f4`/`f8`/`i4`/`bool`/`colr`/`vec2`/`str` no chunk `valu`, ou chunks de stream por tipo (`f4`, `f8`, `i4`, `i2`, `u4`, `bool`); keyframes no chunk `keys` (tempo como dividendo/divisor, valores f8, tangentes de saída/entrada f4); chunk `expr` = expressão.
- Pipeline, nesta ordem: (a) lê o RIFX e extrai efeitos com parâmetros (estáticos e/ou keyframes com tangentes) e expressões; (b) mapeia por match name via `ae-data.js` — sem entrada = não suportado (aplica os demais e lista os que faltam; nunca falha silenciosamente); (c) mapeia parâmetros por efeito com conversão de unidade — 0–255 → escala do parâmetro Genesys (× param.max/255 quando o parâmetro é 0–255 no AE e tem outro máximo aqui; ex.: blur 50 → 3,2), ângulos em graus, pixels → normalizado 0–1 pelo tamanho da comp, cores RGBA 0–1 direto, **popups por nome da opção, nunca por índice** (índice só via nomes de itens do `.ffx`), checkbox → switch, ponto → vec2; (d) keyframes: tangentes Bezier do `.ffx` → `cubicBezier` do motor (easing na chave de início; x em 0–1, y em −2–3), tangente zero dos dois lados → `hold`, sem keyframe → estático; (e) Transform (Position/Scale/Rotation/Opacity/Anchor Point) → transformação da camada do Genesys; (f) referências a outras camadas (Displacement Map, Set Matte) → **mapeadas para a própria camada COM AVISO** no relatório; (g) relatório de importação na UI: efeitos aplicados, parâmetros ignorados (sem equivalente) e efeitos não suportados.
- **Expressões:** os valores estáticos são importados e o relatório avisa que a expressão foi ignorada (avaliador de expressões é V20) — nunca se inventa valor.
- **Formato sintético "FFX-SYN-1":** é o subconjunto garantido por este parser. Arquivos `.ffx` reais podem usar tipos de chunk adicionais — chunks desconhecidos são **registrados no relatório** (nunca fatais) para diagnóstico. **A validação contra presets .ffx reais do WIZE fica para o teste no Poco.**

### 1.3 Pedidos de efeitos
- Todo efeito sem implementação (de `.aex` ou de `.ffx`) é registrado como pedido em `localStorage` (`genesys_ae_requests`, máx. 200, dedup por matchName com contador). Visível na tela **"Pedidos de efeitos"** (botão no painel de efeitos e no menu), com nome, match name e nº de pedidos.

### 1.4 Aplicação
- O `.ffx` importado aplica os efeitos na **camada selecionada** (pilha ordenada, com enable/disable), usando os RPCs existentes (`effects.add`, `effects.setParam`, `effects.addParamKey`/`setParamKey`) ou escrita direta no `fxStack` quando a conversão já validou tag e clamp — com **um único `pushUndo` para a importação inteira**. O motor **não tem store de "Predefinições"** (o botão Presets responde "em breve") — então o preset é aplicado na camada e a limitação fica registrada aqui e no relatório.
- **Não há efeito de âncora (ax/ay) nem de escala não-uniforme (sx/sy) no motor atual:** os valores são preservados na camada e o relatório avisa. Posição é fração 0–1 da comp, escala é multiplicador (1 = 100%), rotação é graus, opacidade 0–1.

### 1.5 Novos RPCs (`genesys-native-api.js`)
| RPC | Entrada | Saída |
|---|---|---|
| `ae.readAex` | `{data: base64, fileName}` | relatório `{kind:'aex', effects:[{matchName,name,category,entryPoint,version,status,genesysId,note}], total, running, requestsRegistered, title, summary}` — `running` = nº de efeitos que já rodam (o campo chama-se `running`, não `implemented`); a UI mostra o `summary` ("X de Y efeito(s) já rodam no Genesys"). |
| `ae.importFfx` | `{data: base64, fileName, id: layerId}` | `{report, state}` — relatório `{kind:'ffx', applied, unsupported, ignored, warnings, transform, expressions, unknownChunks}` + estado do motor após `refresh()` |
| `ae.listRequests` | — | lista de pedidos persistidos |

## 2. Arquivos tocados
| Arquivo | Mudança |
|---|---|
| `ui/ae-import.js` (NOVO, 771 linhas) | `window.AeImport`: PE/PiPL, RIFX, conversores, requests |
| `ui/engine-host.html` | +1 linha: `<script src="ae-import.js"></script>` entre `ae-data.js` e `genesys-native-api.js` |
| `ui/genesys-native-api.js` | +13 linhas: helpers `aeBytes`/`aeFileName` + 3 RPCs `ae.*` |
| `android/app/src/main/kotlin/app/genesys/migration/NativeWorkspace.kt` | +55 linhas: estados `aePickKind`/`aeReport`/`aeRequests`/`aeRequestsOpen`, `aePicker`, `pickAe(kind)`, botões "Importar preset .ffx" / "Importar plugin .aex" / "Pedidos de efeitos do After Effects", entradas no menu, diálogos de relatório e de pedidos, `aeReportText()` |
| `ui/ae-data.js`, `ui/gpu-data.js`, `ui/effects-data.js`, `ui/genesys-render-core.js`, `ui/index.html` | **não tocados** (byte-idênticos ao pós-V15; `index.html` nunca é escrito pelo script) |

## 3. Cobertura do parser (honesto)
- **PiPL:** validado contra o arquivo REAL `ZTAutoShader2.aex` (158 KB, DLL Windows x86-64, build 7): identifica `ZT Auto Shader 2` / `ZinkToolsAutoShader2`, categoria `Zink Tools`, entry point `EntryPointFunc`, versão 7 — e reporta **0 rodando + pedido registrado** (o AutoShader 2 é V20, ainda não implementado). `kind` `eFKT` = efeito, confirmado empiricamente; outros kinds são reportados como "não-efeito" com o código cru.
- **RIFX:** validado contra um `.ffx` sintético construído em Node (5 efeitos: Gaussian Blur com 3 keyframes + bool + popup, Levels com popup por nome + expressão, Transform completo, Compound Blur com referência de camada, Twixtor sem suporte, chunk desconhecido `zzzz`). **Não existe amostra .ffx real disponível** — nem no APK do Nova.
- **O que o parser NÃO cobre (ainda):** chunks RIFX fora de `fnam`/`pdnm`/`tdsn`/`valu`/`keys`/`expr` e dos streams tipados (são registrados, não fatais); máscaras, track mattes e referências a composições aninhadas (`.aep` é outra versão); expressões (V20); efeitos com parâmetros de textura/camada que não sejam a própria camada.

## 4. Testes (resumo — detalhe em `work/TEST_LOG.md`)
- Parser: **52 OK, 0 falhou** — PiPL do `.aex` real, RIFX sintético, conversão de keyframes (frames 0/30/60 @30fps, valores 0/3,2/3,2, segmento 1 `cubicBezier`, segmento 2 `hold`), popup por nome (Red→1) e por índice+itens, `to:null` e `kind:layer` ignorados, entradas malformadas com erro limpo.
- Ponta a ponta: **38 OK, 0 falhou** — `readAex` real, `importFfx` completo (3 efeitos aplicados, Twixtor sem suporte, expressão avisada, chunk `zzzz` no relatório, Transform aplicado, 1 `pushUndo`; `fxStack` verificado: gaussian-blur radius 3,2 com 3 chaves, ae-levels channel=1, inputBlack=10/255, gamma=1,2; compound-blur maxBlur=16; camada x=0,5 y=0,5 scale=1,5 rot=π/4 alpha=0,8 ax=0,5 ay=0,5), `listRequests` (2 pedidos), erros (camada inexistente, `.ffx` inválido, `.aex` inválido).
- Correções feitas durante os testes: (a) parâmetro estático com chaves mantém o valor estático do preset como base, não o da primeira chave; (b) `aeReport`/`aeRequestsOpen` em linhas próprias no Kotlin (dois `if` sem separador na mesma linha seriam erro de sintaxe).

## 5. Limitações conhecidas
- Cadeia fresca (clone) pendente — ver §0.
- Validação contra `.ffx` reais do WIZE pendente — teste no Poco.
- Sem store de presets; sem avaliador de expressões; sem âncora/escala não-uniforme visual no motor atual; referências a outras camadas viram a própria camada (com aviso).
- `.aex` **nunca é executado** — só lido (PiPL). Efeitos do AE continuam sendo reimplementados um a um (roadmap autorizado 07/12/2026).
