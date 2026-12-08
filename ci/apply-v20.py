#!/usr/bin/env python3
"""Genesys V20 — "Os difíceis" (overlay sobre V19).

Aplica sobre a arvore pos-V19 (HEAD e06f8ad9 + V14/V15/V16/V17/V18/V19 locais):
  - ui/ae-expressions.js (NOVO): avaliador de expressoes do After Effects
    (sandbox cooperativo, mesmo modelo do motor de scripts V18) — time,
    frame, value, thisLayer/thisComp/thisProperty, comp(name), wiggle,
    loopOut/loopIn, linear/ease/easeIn/easeOut, clamp, seedRandom/random,
    posterizeTime, timeToFrames/framesToTime; proxies de camada/comp/
    propriedade/efeito (inclui Controles de Expressao via effect(...));
    aritmetica de vetores componente a componente (reescritor __add etc.).
  - ui/gpu-data.js: 49 defs novas — Twixtor, Twixtor Pro, Timewarp
    (retiming por mistura/interpolacao, special, com historico de quadros),
    ZT AutoShader 2 (29 params), 6 Controles de Expressao (Slider, Angle,
    Checkbox, Color, Point, Layer) e as 39 ferramentas do Magic Bullet
    Looks (38 + mestre mblooks, pipeline encadeado + LUT).
  - ui/effects-data.js: timewarp, zt-autoshader-2 e ae-layer-control no
    catálogo (1891 entradas).
  - ui/genesys-render-core.js: wrapper do gpuValue (avalia expressoes de
    param), teRetime/teMotionField/teMotionWarp (retiming + block matching
    com desempate para (0,0) e SAD media), dispatch twixtor/timewarp e
    gancho de transform no hostFxTransform (applyTransform).
  - ui/ae-data.js: 11 entradas — Twixtor, Twixtor Pro, ADBE Timewarp,
    MBL Looks, ZinkToolsAutoShader2 e os 6 Controles de Expressao (152).
  - ui/ae-import.js / ui/ae-aep.js: expressoes importadas do .ffx/.aep
    passam a ser guardadas para avaliacao (antes: aviso "ignorada").
  - ui/ae-script.js: textos do exprSet/cabecalho atualizados (avaliada
    pelo motor V20).
  - ui/genesys-native-api.js: RPCs ae.evalExpression, ae.listExpressions
    e ae.setExpression (validacao por compilacao; codigo vazio apaga).
  - ui/engine-host.html: carrega ae-expressions.js antes de
    genesys-native-api.js.
  - android/.../migration/NativeWorkspace.kt: dialogo "Expressoes do AE"
    (lista so-leitura via ae.listExpressions, valor avaliado/erro).

Fidelidade e limitacoes honestas: ver GENESYS_V20.md. Em especial:
optical flow completo (Twixtor real) nao e alcancavel no motor WebGL —
o modo Movimento e block matching simples; o Magic Bullet Looks e
reimplementacao por ferramenta (ver tabela de status no GENESYS_V20.md);
o avaliador tem desvios documentados (wiggle deterministico, sem lacos).

Nao toca em ui/index.html, em ui/genesys-bridge.js, em
ui/genesys-workspace.js nem em .github/workflows/android.yml (o workflow
muda separadamente, no android.yml da V20).
Uso: python3 ci/apply-v20.py source
"""
import sys
from pathlib import Path


def rep(s, a, b, label=''):
    """Substitui a por b em s; a tem que ocorrer EXATAMENTE 1 vez."""
    assert s.count(a) == 1, (label, a[:120], s.count(a))
    return s.replace(a, b, 1)


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def write(p, txt):
    with open(p, 'w', encoding='utf-8') as f:
        f.write(txt)


GPU_DEFS_V20 = r"""{"id":"twixtor","name":"Twixtor","category":"Tempo","desc":"Twixtor: retiming por mistura/interpolacao de quadros com velocidade em % (com quadros-chave). O optical flow completo do Twixtor real nao cabe no motor WebGL do Genesys: Modos: Quadros inteiros (sem interpolacao), Mistura (dissolve os quadros vizinhos, como o Frame Mix do AE) e Movimento (estima vetores por blocos e deforma os quadros, aproximacao simples, sem oclusao — o optical flow completo do Twixtor real nao cabe no motor WebGL do Genesys). Quadros futuros nao existem no historico — acelerar alem de 100% mostra o quadro atual. Ver GENESYS_V20.md §2.","params":[{"id":"speed","tag":"slider","type":"float","value":100,"label":"Velocidade (%)","min":"1","max":"800","step":"1"},{"id":"mode","tag":"selector","type":"int","value":1,"label":"Interpolação","options":"Quadros inteiros|Mistura|Movimento"}],"independent":true,"special":"twixtor"},
{"id":"twixtor-pro","name":"Twixtor Pro","category":"Tempo","desc":"Twixtor Pro: mesmo motor de retiming do Twixtor, com sensibilidade de movimento. Modos: Quadros inteiros, Mistura e Movimento. Separacao de objetos (foreground/background) e exibicao de vetores do Pro nao estao implementados. Ver GENESYS_V20.md §2.","params":[{"id":"speed","tag":"slider","type":"float","value":100,"label":"Velocidade (%)","min":"1","max":"800","step":"1"},{"id":"mode","tag":"selector","type":"int","value":1,"label":"Interpolação","options":"Quadros inteiros|Mistura|Movimento"},{"id":"motionSensitivity","tag":"slider","type":"float","value":50,"label":"Sensibilidade de movimento","min":"0","max":"100","step":"1"}],"independent":true,"special":"twixtor"},
{"id":"timewarp","name":"Timewarp","category":"Tempo","desc":"Timewarp do After Effects: retiming com velocidade por quadros-chave. Metodos: Quadros inteiros (sem interpolacao), Mistura de quadros (dissolve) e Movimento (vetores por blocos, aproximacao simples). Mesmas limitacoes do Twixtor: sem quadros futuros no historico e janela de 3 s / 30 quadros. Ver GENESYS_V20.md §2.","params":[{"id":"speed","tag":"slider","type":"float","value":100,"label":"Velocidade (%)","min":"1","max":"800","step":"1"},{"id":"method","tag":"selector","type":"int","value":1,"label":"Método","options":"Quadros inteiros|Mistura de quadros|Movimento"}],"independent":true,"special":"timewarp"},
{"id":"ae-slider-control","name":"Slider Control","category":"Expressão","desc":"Controle de Expressao do After Effects: um numero (0-100) para expressoes lerem via effect(\"Slider Control\")(\"Slider\"). Nao altera a imagem — e um controle, como no AE.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"slider","tag":"slider","type":"float","value":50,"label":"Slider","min":"0","max":"100","step":"0.1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float slider;\nvoid main(){fragColor=texture(inputImg,acScreenNorm);}\n"},
{"id":"ae-angle-control","name":"Angle Control","category":"Expressão","desc":"Controle de Expressao do After Effects: um angulo (0-360) para expressoes lerem via effect(\"Angle Control\")(\"Angle\"). Nao altera a imagem.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"angle","tag":"slider","type":"float","value":0,"label":"Ângulo","min":"0","max":"360","step":"0.1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float angle;\nvoid main(){fragColor=texture(inputImg,acScreenNorm);}\n"},
{"id":"ae-checkbox-control","name":"Checkbox Control","category":"Expressão","desc":"Controle de Expressao do After Effects: um liga/desliga para expressoes lerem via effect(\"Checkbox Control\")(\"Checkbox\"). Nao altera a imagem.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"checked","tag":"switch","type":"bool","value":false,"label":"Checkbox"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform bool checked;\nvoid main(){fragColor=texture(inputImg,acScreenNorm);}\n"},
{"id":"ae-color-control","name":"Color Control","category":"Expressão","desc":"Controle de Expressao do After Effects: uma cor para expressoes lerem via effect(\"Color Control\")(\"Color\"). Nao altera a imagem. A cor e editavel por importacao/.ffx/.aep e por script; a regua da UI ainda nao edita cores (V13/Fase 2).","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"color","tag":"color","type":"vec4","value":[1,1,1,1],"label":"Cor"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform vec4 color;\nvoid main(){fragColor=texture(inputImg,acScreenNorm);}\n"},
{"id":"ae-point-control","name":"Point Control","category":"Expressão","desc":"Controle de Expressao do After Effects: um ponto (x, y) para expressoes lerem via effect(\"Point Control\")(\"Point\"). Nao altera a imagem. O ponto e editavel por importacao/.ffx/.aep e por script; a regua da UI ainda nao edita pontos (V13/Fase 2).","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"point","tag":"point","type":"vec2","value":[0.5,0.5],"label":"Ponto"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform vec2 point;\nvoid main(){fragColor=texture(inputImg,acScreenNorm);}\n"},
{"category":"Estilizar","desc":"ZT AutoShader 2 (ZinkTools, build 7): gera normal map a partir da arte (ou importa um), com AO e profundidade automaticos e cel shading Realista ou Anime. Reimplementacao a partir dos parametros extraidos da DLL — a matematica interna do plugin nao e publica; a geracao usa luminancia + Sobel (aproximacao documentada). O mapa gerado NAO e embutido no projeto (chunk HDZTLM nao implementado). Ver GENESYS_V20.md §6.","frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform sampler2D normalMap;\nuniform sampler2D aoMap;\nuniform sampler2D depthMap;\nuniform vec2 acTexelSize;\nuniform int normalSource;\nuniform float normalStrength;\nuniform bool flipX;\nuniform bool flipY;\nuniform float normalCleanup;\nuniform bool embeddedLocal;\nuniform int aoSource;\nuniform int depthSource;\nuniform float depthHeight;\nuniform bool invertDepth;\nuniform float mapSmoothness;\nuniform float planeSmooth;\nuniform float softness;\nuniform float ambient;\nuniform float shadowStrength;\nuniform float shadowFloor;\nuniform vec4 shadowColor;\nuniform float depthShadow;\nuniform bool depthShadows;\nuniform int lightModel;\nuniform int celShapes;\nuniform int tones;\nuniform int quality;\nuniform int generationQuality;\nuniform int view;\nfloat ztLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nfloat ztHeight(vec2 uv){\n  if(depthSource==1){return ztLum(texture(depthMap,uv).rgb);}\n  return ztLum(texture(inputImg,uv).rgb);\n}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  float stepScale=(generationQuality==0?2.0:(generationQuality==2?0.5:1.0))*(quality==0?1.5:1.0);\n  vec2 st=acTexelSize*stepScale;\n  float hC=ztHeight(acScreenNorm);\n  float hL=ztHeight(acScreenNorm-vec2(st.x,0.0));\n  float hR=ztHeight(acScreenNorm+vec2(st.x,0.0));\n  float hU=ztHeight(acScreenNorm-vec2(0.0,st.y));\n  float hD=ztHeight(acScreenNorm+vec2(0.0,st.y));\n  float smooth=clamp(normalCleanup/10.0,0.0,1.0);\n  float hAvg=(hC+hL+hR+hU+hD)/5.0;\n  float h=mix(hC,hAvg,smooth);\n  float ms=clamp(mapSmoothness/100.0,0.0,1.0);\n  float ps=clamp(planeSmooth/10.0,0.0,1.0);\n  h=mix(h,hAvg,ms*0.7+ps*0.3);\n  float gx=(hR-hL);\n  float gy=(hD-hU);\n  float hs=depthHeight/50.0;\n  vec3 n=normalize(vec3(-gx*hs*(flipX?-1.0:1.0),gy*hs*(flipY?-1.0:1.0),1.0));\n  if(normalSource==1){\n    vec3 imp=texture(normalMap,acScreenNorm).rgb*2.0-1.0;\n    imp.xy*=(flipX?-1.0:1.0);\n    imp.y*=(flipY?-1.0:1.0);\n    n=normalize(mix(vec3(0.0,0.0,1.0),imp,clamp(normalStrength/100.0,0.0,2.0)));\n  } else {\n    n=normalize(vec3(n.xy*clamp(normalStrength/100.0,0.0,2.0),n.z));\n  }\n  float depth=invertDepth?1.0-h:h;\n  float lap=abs(hL+hR+hU+hD-4.0*hC);\n  float aoGen=clamp(1.0-lap*6.0,0.0,1.0);\n  float ao=aoSource==1?ztLum(texture(aoMap,acScreenNorm).rgb):aoGen;\n  vec3 L=normalize(vec3(-0.5,0.7,0.6));\n  float ndl=clamp(dot(n,L),0.0,1.0);\n  float dshadow=depthShadows?clamp(1.0-gx*2.0,0.0,1.0):1.0;\n  dshadow=mix(1.0,dshadow,depthShadow/100.0);\n  float amb=ambient/100.0;\n  float light=amb+(1.0-amb)*ndl*dshadow*ao;\n  float cel=ndl;\n  if(lightModel==1){\n    float e=(celShapes==0?0.08:0.0)+softness/100.0*0.1;\n    if(tones==0){cel=ndl<0.45-e?0.25:(ndl<0.8+e?0.65:1.0);}\n    else{cel=ndl<0.3-e?0.15:(ndl<0.6?0.5:(ndl<0.85+e?0.8:1.0));}\n    light=amb+(1.0-amb)*cel*dshadow*ao;\n  }\n  light=mix(light,1.0,shadowFloor/100.0);\n  vec3 litCol=mix(vec3(light),shadowColor.rgb,shadowStrength/100.0*(1.0-light));\n  vec3 shaded=c.rgb*litCol;\n  vec3 rawN=n*0.5+0.5;\n  vec3 outc=shaded;\n  if(view==1)outc=rawN;\n  else if(view==2)outc=vec3(ndl);\n  else if(view==3)outc=vec3(ao);\n  else if(view==4)outc=vec3(depth);\n  else if(view==5)outc=vec3(ndl);\n  else if(view==6)outc=vec3(dshadow);\n  else if(view==7)outc=vec3(cel);\n  else if(view==8)outc=vec3(light);\n  else if(view==9)outc=vec3(aoGen);\n  else if(view==10)outc=vec3(depth);\n  fragColor=vec4(clamp(outc,0.0,1.0),c.a);\n}\n","id":"zt-autoshader-2","name":"ZT AutoShader 2","params":[{"id":"inputImg","source":"content","tag":"texture","type":"sampler2D","value":0},{"group":"Normal","id":"normalSource","label":"Normal Source","options":"Auto - Imported or Local|Imported Only|Generated Local","tag":"selector","type":"int","value":0},{"group":"Normal","id":"normalMap","source":"layer","tag":"texture","type":"sampler2D","value":0},{"group":"Normal","id":"normalStrength","label":"Normal Strength","max":"200","min":"0","step":"1","tag":"slider","type":"float","value":100},{"group":"Normal","id":"flipX","label":"Flip Normal X","tag":"switch","type":"bool","value":false},{"group":"Normal","id":"flipY","label":"Flip Normal Y","tag":"switch","type":"bool","value":false},{"group":"Normal","id":"normalCleanup","label":"Normal Cleanup px","max":"10","min":"0","step":"0.5","tag":"slider","type":"float","value":0},{"group":"Normal","id":"embeddedLocal","label":"Embedded Local Normal","tag":"switch","type":"bool","value":false},{"group":"AO","id":"aoSource","label":"AO Source","options":"Auto - Map or Generate|Map Only|Generate","tag":"selector","type":"int","value":0},{"group":"AO","id":"aoMap","source":"layer","tag":"texture","type":"sampler2D","value":0},{"group":"Profundidade","id":"depthSource","label":"Depth Source","options":"Auto - Map or Generate|Map Only|Generate","tag":"selector","type":"int","value":0},{"group":"Profundidade","id":"depthMap","source":"layer","tag":"texture","type":"sampler2D","value":0},{"group":"Profundidade","id":"depthHeight","label":"Depth Height","max":"100","min":"0","step":"1","tag":"slider","type":"float","value":50},{"group":"Profundidade","id":"invertDepth","label":"Invert Depth","tag":"switch","type":"bool","value":false},{"group":"Profundidade","id":"mapSmoothness","label":"Map Smoothness %","max":"100","min":"0","step":"1","tag":"slider","type":"float","value":0},{"group":"Profundidade","id":"planeSmooth","label":"Plane Smooth px","max":"10","min":"0","step":"0.5","tag":"slider","type":"float","value":0},{"group":"Cel","id":"softness","label":"Softness","max":"100","min":"0","step":"1","tag":"slider","type":"float","value":0},{"group":"AO / Sombra","id":"ambient","label":"Ambient %","max":"100","min":"0","step":"1","tag":"slider","type":"float","value":30},{"group":"AO / Sombra","id":"shadowStrength","label":"Shadow Strength %","max":"100","min":"0","step":"1","tag":"slider","type":"float","value":0},{"group":"AO / Sombra","id":"shadowFloor","label":"Shadow Floor %","max":"100","min":"0","step":"1","tag":"slider","type":"float","value":0},{"group":"AO / Sombra","id":"shadowColor","label":"Shadow Color","tag":"color","type":"vec4","value":[0,0,0,1]},{"group":"AO / Sombra","id":"depthShadow","label":"Depth Shadow %","max":"100","min":"0","step":"1","tag":"slider","type":"float","value":50},{"group":"AO / Sombra","id":"depthShadows","label":"Depth Shadows","tag":"switch","type":"bool","value":true},{"group":"Cel","id":"lightModel","label":"Light Model","options":"Realistic|Anime Cel","tag":"selector","type":"int","value":0},{"group":"Cel","id":"celShapes","label":"Cel Shapes","options":"Suave|Definido","tag":"selector","type":"int","value":0},{"group":"Cel","id":"tones","label":"Tons","options":"2 tones|3 tones","tag":"selector","type":"int","value":0},{"group":"Qualidade","id":"quality","label":"Quality","options":"Fast|Fine","tag":"selector","type":"int","value":1},{"group":"Qualidade","id":"generationQuality","label":"Generation Quality","options":"256 - Fast|512 - Balanced|1024 - Fine","tag":"selector","type":"int","value":1},{"group":"Visualização","id":"view","label":"Visualização","options":"Shaded Artwork|Raw Normal|Decoded Normal|AO Contribution|Depth|N dot L|Depth Shadow|Cel Mask|Lighting|Generated AO|Generated Depth","tag":"selector","type":"int","value":0}]},
{"id":"mblooks-2-strip-process","name":"2-Strip Process","category":"Magic Bullet Looks","desc":"2-Strip Process do Magic Bullet Looks: o visual do Technicolor de duas cores (anos 1920-30) — saturacao reduzida, sombras esverdeadas, realces quentes, alto contraste. Reimplementado (o Looks nao publica a receita exata; as curvas de split-tone sao uma aproximacao do visual).","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"amount","tag":"slider","type":"float","value":100,"label":"Quantidade","min":"0","max":"100","step":"1"},{"id":"contrast","tag":"slider","type":"float","value":20,"label":"Contraste","min":"-100","max":"100","step":"1"},{"id":"saturation","tag":"slider","type":"float","value":-40,"label":"Saturação","min":"-100","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float amount;\nuniform float contrast;\nuniform float saturation;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=c.rgb;\n  float l=mbLum(v);\n  v=mix(vec3(l),v,1.0+saturation/100.0);\n  float k=1.0+contrast/100.0;\n  v=clamp((v-0.5)*k+0.5,0.0,1.0);\n  vec3 sh=vec3(0.05,0.12,0.10);\n  vec3 hi=vec3(1.0,0.85,0.60);\n  v=mix(v,v*0.85+sh*smoothstep(0.5,0.0,l)*0.6,smoothstep(0.5,0.0,l));\n  v=mix(v,v*0.9+hi*smoothstep(0.5,1.0,l)*0.5,smoothstep(0.5,1.0,l));\n  v=mix(c.rgb,v,amount/100.0);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-4-way-color","name":"4-Way Color","category":"Magic Bullet Looks","desc":"4-Way Color do Magic Bullet Looks: tinge sombras, meios-tons e realces com cores independentes, mais saturacao mestre. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"shadowTint","tag":"color","type":"vec4","value":[0.1,0.2,0.35,1],"label":"Cor das sombras","group":"Sombras"},{"id":"shadowAmt","tag":"slider","type":"float","value":30,"label":"Intensidade sombras","min":"0","max":"100","step":"1","group":"Sombras"},{"id":"midTint","tag":"color","type":"vec4","value":[0.5,0.5,0.5,1],"label":"Cor dos meios-tons","group":"Meios-tons"},{"id":"midAmt","tag":"slider","type":"float","value":20,"label":"Intensidade meios-tons","min":"0","max":"100","step":"1","group":"Meios-tons"},{"id":"highTint","tag":"color","type":"vec4","value":[1,0.9,0.7,1],"label":"Cor dos realces","group":"Realces"},{"id":"highAmt","tag":"slider","type":"float","value":25,"label":"Intensidade realces","min":"0","max":"100","step":"1","group":"Realces"},{"id":"masterSat","tag":"slider","type":"float","value":0,"label":"Saturação mestre","min":"-100","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform vec4 shadowTint;\nuniform float shadowAmt;\nuniform vec4 midTint;\nuniform float midAmt;\nuniform vec4 highTint;\nuniform float highAmt;\nuniform float masterSat;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=c.rgb;\n  float l=mbLum(v);\n  float wm=smoothstep(0.0,0.35,l)*(1.0-smoothstep(0.35,0.7,l));\n  float wh=smoothstep(0.65,1.0,l);\n  float ws=1.0-smoothstep(0.0,0.35,l);\n  v=mix(v,v*0.7+shadowTint.rgb*0.6,ws*shadowAmt/100.0);\n  v=mix(v,v*0.8+midTint.rgb*0.5,wm*midAmt/100.0);\n  v=mix(v,v*0.85+highTint.rgb*0.5,wh*highAmt/100.0);\n  v=mix(vec3(mbLum(v)),v,1.0+masterSat/100.0);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-auto-shoulder","name":"Auto Shoulder","category":"Magic Bullet Looks","desc":"Auto Shoulder do Magic Bullet Looks: compressao suave dos realces (o ombro da curva de filme), evitando que as luzes estourem. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"shoulder","tag":"slider","type":"float","value":50,"label":"Ombro","min":"0","max":"100","step":"1"},{"id":"threshold","tag":"slider","type":"float","value":0.65,"label":"Limiar","min":"0","max":"0.95","step":"0.01"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float shoulder;\nuniform float threshold;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=c.rgb;\n  float m=max(max(v.r,v.g),v.b);\n  float t=smoothstep(threshold,1.0,m)*shoulder/100.0;\n  vec3 comp=v/(1.0+m*shoulder/100.0*1.5);\n  v=mix(v,comp,t*0.9);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-black-white","name":"Black and White","category":"Magic Bullet Looks","desc":"Black and White do Magic Bullet Looks: mistura de canais (vermelho, amarelo, verde, ciano, azul, magenta) com tingimento opcional, como um filtro de filme P&B. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"reds","tag":"slider","type":"float","value":100,"label":"Vermelhos","min":"-100","max":"100","step":"1","group":"Canais"},{"id":"yellows","tag":"slider","type":"float","value":100,"label":"Amarelos","min":"-100","max":"100","step":"1","group":"Canais"},{"id":"greens","tag":"slider","type":"float","value":100,"label":"Verdes","min":"-100","max":"100","step":"1","group":"Canais"},{"id":"cyans","tag":"slider","type":"float","value":100,"label":"Cianos","min":"-100","max":"100","step":"1","group":"Canais"},{"id":"blues","tag":"slider","type":"float","value":100,"label":"Azuis","min":"-100","max":"100","step":"1","group":"Canais"},{"id":"magentas","tag":"slider","type":"float","value":100,"label":"Magentas","min":"-100","max":"100","step":"1","group":"Canais"},{"id":"tintColor","tag":"color","type":"vec4","value":[0.9,0.85,0.7,1],"label":"Cor do tingimento","group":"Tingimento"},{"id":"tintAmount","tag":"slider","type":"float","value":0,"label":"Intensidade do tingimento","min":"0","max":"100","step":"1","group":"Tingimento"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float reds;\nuniform float yellows;\nuniform float greens;\nuniform float cyans;\nuniform float blues;\nuniform float magentas;\nuniform vec4 tintColor;\nuniform float tintAmount;\nfloat mbHue(vec3 c){\n  float mx=max(max(c.r,c.g),c.b);\n  float mn=min(min(c.r,c.g),c.b);\n  float d=mx-mn;\n  if(d<0.0001)return 0.0;\n  float h=0.0;\n  if(mx==c.r)h=mod((c.g-c.b)/d,6.0);\n  else if(mx==c.g)h=(c.b-c.r)/d+2.0;\n  else h=(c.r-c.g)/d+4.0;\n  return h*60.0;\n}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  float h=mbHue(c.rgb);\n  float dh=abs(h-0.0);dh=min(dh,360.0-dh);\n  float wR=1.0-smoothstep(0.0,60.0,dh);\n  dh=abs(h-60.0);dh=min(dh,360.0-dh);\n  float wY=1.0-smoothstep(0.0,60.0,dh);\n  dh=abs(h-120.0);dh=min(dh,360.0-dh);\n  float wG=1.0-smoothstep(0.0,60.0,dh);\n  dh=abs(h-180.0);dh=min(dh,360.0-dh);\n  float wC=1.0-smoothstep(0.0,60.0,dh);\n  dh=abs(h-240.0);dh=min(dh,360.0-dh);\n  float wB=1.0-smoothstep(0.0,60.0,dh);\n  dh=abs(h-300.0);dh=min(dh,360.0-dh);\n  float wM=1.0-smoothstep(0.0,60.0,dh);\n  float tot=wR+wY+wG+wC+wB+wM;\n  float w=tot>0.001?(wR*reds+wY*yellows+wG*greens+wC*cyans+wB*blues+wM*magentas)/tot/100.0:1.0;\n  float g=clamp(dot(c.rgb,vec3(0.2126,0.7152,0.0722))*w,0.0,1.0);\n  vec3 v=mix(vec3(g),tintColor.rgb*g,tintAmount/100.0);\n  fragColor=vec4(v,c.a);\n}\n"},
{"id":"mblooks-channel-mixer","name":"Channel Mixer","category":"Magic Bullet Looks","desc":"Channel Mixer do Magic Bullet Looks: matriz 3x3 de mistura de canais, com modo monocromatico. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"rr","tag":"slider","type":"float","value":100,"label":"Vermelho → Vermelho","min":"-200","max":"200","step":"1","group":"Saída vermelha"},{"id":"rg","tag":"slider","type":"float","value":0,"label":"Verde → Vermelho","min":"-200","max":"200","step":"1","group":"Saída vermelha"},{"id":"rb","tag":"slider","type":"float","value":0,"label":"Azul → Vermelho","min":"-200","max":"200","step":"1","group":"Saída vermelha"},{"id":"gr","tag":"slider","type":"float","value":0,"label":"Vermelho → Verde","min":"-200","max":"200","step":"1","group":"Saída verde"},{"id":"gg","tag":"slider","type":"float","value":100,"label":"Verde → Verde","min":"-200","max":"200","step":"1","group":"Saída verde"},{"id":"gb","tag":"slider","type":"float","value":0,"label":"Azul → Verde","min":"-200","max":"200","step":"1","group":"Saída verde"},{"id":"br","tag":"slider","type":"float","value":0,"label":"Vermelho → Azul","min":"-200","max":"200","step":"1","group":"Saída azul"},{"id":"bg","tag":"slider","type":"float","value":0,"label":"Verde → Azul","min":"-200","max":"200","step":"1","group":"Saída azul"},{"id":"bb","tag":"slider","type":"float","value":100,"label":"Azul → Azul","min":"-200","max":"200","step":"1","group":"Saída azul"},{"id":"monochrome","tag":"switch","type":"bool","value":false,"label":"Monocromático"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float rr;\nuniform float rg;\nuniform float rb;\nuniform float gr;\nuniform float gg;\nuniform float gb;\nuniform float br;\nuniform float bg;\nuniform float bb;\nuniform bool monochrome;\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  mat3 m=mat3(rr,gr,br,rg,gg,bg,rb,gb,bb)/100.0;\n  vec3 v=m*c.rgb;\n  if(monochrome){float l=dot(v,vec3(0.2126,0.7152,0.0722));v=vec3(l);}\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-chromatic-aberration","name":"Chromatic Aberration","category":"Magic Bullet Looks","desc":"Chromatic Aberration do Magic Bullet Looks: deslocamento radial dos canais vermelho e azul em relacao ao verde, simulando a aberracao de uma lente real. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"amount","tag":"slider","type":"float","value":20,"label":"Quantidade","min":"0","max":"100","step":"1"},{"id":"center","tag":"point","type":"vec2","value":[0.5,0.5],"label":"Centro"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float amount;\nuniform vec2 center;\nvoid main(){\n  vec2 off=(acScreenNorm-center)*amount*0.02;\n  float r=texture(inputImg,clamp(acScreenNorm-off,0.0,1.0)).r;\n  float g=texture(inputImg,acScreenNorm).g;\n  float b=texture(inputImg,clamp(acScreenNorm+off,0.0,1.0)).b;\n  fragColor=vec4(r,g,b,texture(inputImg,acScreenNorm).a);\n}\n"},
{"id":"mblooks-color-blend","name":"Color Blend","category":"Magic Bullet Looks","desc":"Color Blend do Magic Bullet Looks: mistura uma cor solida sobre a imagem com modo de mesclagem. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"color","tag":"color","type":"vec4","value":[1,0.6,0.2,1],"label":"Cor"},{"id":"opacity","tag":"slider","type":"float","value":30,"label":"Opacidade","min":"0","max":"100","step":"1"},{"id":"mode","tag":"selector","type":"int","value":0,"label":"Modo","options":"Normal|Multiplicar|Tela|Sobrepor|Adicionar|Luz suave"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform vec4 color;\nuniform float opacity;\nuniform int mode;\nvec3 mbBlend(vec3 b,vec3 s,int m){\n  if(m==1)return b*s;\n  if(m==2)return 1.0-(1.0-b)*(1.0-s);\n  if(m==3)return mix(2.0*b*s,1.0-2.0*(1.0-b)*(1.0-s),step(0.5,b));\n  if(m==4)return b+s;\n  if(m==5)return mix(b*(2.0*s),1.0-2.0*(1.0-b)*(1.0-s),step(0.5,s));\n  return s;\n}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=mbBlend(c.rgb,color.rgb,mode);\n  fragColor=vec4(mix(c.rgb,v,opacity/100.0),c.a);\n}\n"},
{"id":"mblooks-colorista","name":"Colorista","category":"Magic Bullet Looks","desc":"Colorista do Magic Bullet Looks: correcao de cor em 3 vias (lift/gamma/gain por canal) com saturacao e contraste. Reimplementado (a interface de rodas do Colorista original vira deslizantes por canal).","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"liftR","tag":"slider","type":"float","value":0,"label":"Lift vermelho","min":"-1","max":"1","step":"0.01","group":"Lift"},{"id":"liftG","tag":"slider","type":"float","value":0,"label":"Lift verde","min":"-1","max":"1","step":"0.01","group":"Lift"},{"id":"liftB","tag":"slider","type":"float","value":0,"label":"Lift azul","min":"-1","max":"1","step":"0.01","group":"Lift"},{"id":"gammaR","tag":"slider","type":"float","value":1,"label":"Gamma vermelho","min":"0.1","max":"3","step":"0.01","group":"Gamma"},{"id":"gammaG","tag":"slider","type":"float","value":1,"label":"Gamma verde","min":"0.1","max":"3","step":"0.01","group":"Gamma"},{"id":"gammaB","tag":"slider","type":"float","value":1,"label":"Gamma azul","min":"0.1","max":"3","step":"0.01","group":"Gamma"},{"id":"gainR","tag":"slider","type":"float","value":1,"label":"Gain vermelho","min":"0","max":"2","step":"0.01","group":"Gain"},{"id":"gainG","tag":"slider","type":"float","value":1,"label":"Gain verde","min":"0","max":"2","step":"0.01","group":"Gain"},{"id":"gainB","tag":"slider","type":"float","value":1,"label":"Gain azul","min":"0","max":"2","step":"0.01","group":"Gain"},{"id":"saturation","tag":"slider","type":"float","value":0,"label":"Saturação","min":"-100","max":"100","step":"1"},{"id":"contrast","tag":"slider","type":"float","value":0,"label":"Contraste","min":"-100","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float liftR;\nuniform float liftG;\nuniform float liftB;\nuniform float gammaR;\nuniform float gammaG;\nuniform float gammaB;\nuniform float gainR;\nuniform float gainG;\nuniform float gainB;\nuniform float saturation;\nuniform float contrast;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=c.rgb;\n  v=v+vec3(liftR,liftG,liftB)*(1.0-v);\n  v=pow(max(v,0.0),1.0/vec3(gammaR,gammaG,gammaB));\n  v*=vec3(gainR,gainG,gainB);\n  float l=mbLum(v);\n  v=mix(vec3(l),v,1.0+saturation/100.0);\n  float k=1.0+contrast/100.0;\n  v=clamp((v-0.5)*k+0.5,0.0,1.0);\n  fragColor=vec4(v,c.a);\n}\n"},
{"id":"mblooks-contrast","name":"Contrast","category":"Magic Bullet Looks","desc":"Contrast do Magic Bullet Looks: contraste com pivo (curva S suave). Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"amount","tag":"slider","type":"float","value":20,"label":"Contraste","min":"-100","max":"100","step":"1"},{"id":"pivot","tag":"slider","type":"float","value":0.5,"label":"Pivô","min":"0","max":"1","step":"0.01"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float amount;\nuniform float pivot;\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=c.rgb;\n  float k=1.0+amount/100.0;\n  vec3 lin=clamp((v-pivot)*k+pivot,0.0,1.0);\n  float s=amount/100.0;\n  vec3 sc=clamp(mix(v,v*v*(3.0-2.0*v),s),0.0,1.0);\n  v=mix(lin,sc,0.5);\n  fragColor=vec4(v,c.a);\n}\n"},
{"id":"mblooks-curves","name":"Curves","category":"Magic Bullet Looks","desc":"Curves do Magic Bullet Looks: curva de 2 pontos por canal (RGB, vermelho, verde, azul), como as curvas do AE. Reimplementado (interpolacao suave por trechos; a curva do original e cubica, a nossa e smoothstep por trechos).","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"rgbP1x","tag":"slider","type":"float","value":0.25,"label":"RGB P1 x","min":"0","max":"1","step":"0.01","group":"Curva RGB"},{"id":"rgbP1y","tag":"slider","type":"float","value":0.25,"label":"RGB P1 y","min":"0","max":"1","step":"0.01","group":"Curva RGB"},{"id":"rgbP2x","tag":"slider","type":"float","value":0.75,"label":"RGB P2 x","min":"0","max":"1","step":"0.01","group":"Curva RGB"},{"id":"rgbP2y","tag":"slider","type":"float","value":0.75,"label":"RGB P2 y","min":"0","max":"1","step":"0.01","group":"Curva RGB"},{"id":"rP1x","tag":"slider","type":"float","value":0.25,"label":"Vermelho P1 x","min":"0","max":"1","step":"0.01","group":"Curva vermelha"},{"id":"rP1y","tag":"slider","type":"float","value":0.25,"label":"Vermelho P1 y","min":"0","max":"1","step":"0.01","group":"Curva vermelha"},{"id":"rP2x","tag":"slider","type":"float","value":0.75,"label":"Vermelho P2 x","min":"0","max":"1","step":"0.01","group":"Curva vermelha"},{"id":"rP2y","tag":"slider","type":"float","value":0.75,"label":"Vermelho P2 y","min":"0","max":"1","step":"0.01","group":"Curva vermelha"},{"id":"gP1x","tag":"slider","type":"float","value":0.25,"label":"Verde P1 x","min":"0","max":"1","step":"0.01","group":"Curva verde"},{"id":"gP1y","tag":"slider","type":"float","value":0.25,"label":"Verde P1 y","min":"0","max":"1","step":"0.01","group":"Curva verde"},{"id":"gP2x","tag":"slider","type":"float","value":0.75,"label":"Verde P2 x","min":"0","max":"1","step":"0.01","group":"Curva verde"},{"id":"gP2y","tag":"slider","type":"float","value":0.75,"label":"Verde P2 y","min":"0","max":"1","step":"0.01","group":"Curva verde"},{"id":"bP1x","tag":"slider","type":"float","value":0.25,"label":"Azul P1 x","min":"0","max":"1","step":"0.01","group":"Curva azul"},{"id":"bP1y","tag":"slider","type":"float","value":0.25,"label":"Azul P1 y","min":"0","max":"1","step":"0.01","group":"Curva azul"},{"id":"bP2x","tag":"slider","type":"float","value":0.75,"label":"Azul P2 x","min":"0","max":"1","step":"0.01","group":"Curva azul"},{"id":"bP2y","tag":"slider","type":"float","value":0.75,"label":"Azul P2 y","min":"0","max":"1","step":"0.01","group":"Curva azul"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float rgbP1x;\nuniform float rgbP1y;\nuniform float rgbP2x;\nuniform float rgbP2y;\nuniform float rP1x;\nuniform float rP1y;\nuniform float rP2x;\nuniform float rP2y;\nuniform float gP1x;\nuniform float gP1y;\nuniform float gP2x;\nuniform float gP2y;\nuniform float bP1x;\nuniform float bP1y;\nuniform float bP2x;\nuniform float bP2y;\nfloat mbCv(float x,vec2 p1,vec2 p2){\n  if(x<p1.x)return p1.x>0.001?mix(0.0,p1.y,smoothstep(0.0,p1.x,x)):p1.y;\n  if(x<p2.x)return mix(p1.y,p2.y,smoothstep(p1.x,p2.x,x));\n  return p2.x<0.999?mix(p2.y,1.0,smoothstep(p2.x,1.0,x)):1.0;\n}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=vec3(mbCv(c.r,vec2(rP1x,rP1y),vec2(rP2x,rP2y)),mbCv(c.g,vec2(gP1x,gP1y),vec2(gP2x,gP2y)),mbCv(c.b,vec2(bP1x,bP1y),vec2(bP2x,bP2y)));\n  v=vec3(mbCv(v.r,vec2(rgbP1x,rgbP1y),vec2(rgbP2x,rgbP2y)),mbCv(v.g,vec2(rgbP1x,rgbP1y),vec2(rgbP2x,rgbP2y)),mbCv(v.b,vec2(rgbP1x,rgbP1y),vec2(rgbP2x,rgbP2y)));\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-diffusion","name":"Diffusion","category":"Magic Bullet Looks","desc":"Diffusion do Magic Bullet Looks: brilho suave nas altas luzes (halacao) com desfoque em dois passes. Reimplementado (desfoque 5-tap separavel; o original usa um kernel maior).","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"blur","tag":"texture","type":"sampler2D","value":0,"source":"buffer"},{"id":"threshold","tag":"slider","type":"float","value":0.6,"label":"Limiar","min":"0","max":"1","step":"0.01"},{"id":"amount","tag":"slider","type":"float","value":40,"label":"Quantidade","min":"0","max":"100","step":"1"},{"id":"iterations","tag":"slider","type":"float","value":3,"label":"Raio (passadas)","min":"1","max":"6","step":"1"}],"passes":2,"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform sampler2D blur;\nuniform vec2 acTexelSize;\nuniform int acPass;\nuniform float threshold;\nuniform float amount;\nuniform float iterations;\nvoid main(){\n  float rad=iterations;\n  if(acPass==0){\n    vec4 c=texture(inputImg,acScreenNorm);\n    vec3 acc=c.rgb*0.227027027;\n    vec2 off1=vec2(acTexelSize.x*1.3846153846*rad,0.0);\n    vec2 off2=vec2(acTexelSize.x*3.2307692308*rad,0.0);\n    acc+=(texture(inputImg,acScreenNorm+off1).rgb+texture(inputImg,acScreenNorm-off1).rgb)*0.316216216;\n    acc+=(texture(inputImg,acScreenNorm+off2).rgb+texture(inputImg,acScreenNorm-off2).rgb)*0.0702702703;\n    fragColor=vec4(acc,c.a);\n    return;\n  }\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 acc=texture(blur,acScreenNorm).rgb*0.227027027;\n  vec2 off1=vec2(0.0,acTexelSize.y*1.3846153846*rad);\n  vec2 off2=vec2(0.0,acTexelSize.y*3.2307692308*rad);\n  acc+=(texture(blur,acScreenNorm+off1).rgb+texture(blur,acScreenNorm-off1).rgb)*0.316216216;\n  acc+=(texture(blur,acScreenNorm+off2).rgb+texture(blur,acScreenNorm-off2).rgb)*0.0702702703;\n  float l=dot(c.rgb,vec3(0.2126,0.7152,0.0722));\n  float k=smoothstep(threshold,1.0,l)*amount/100.0;\n  vec3 glow=acc*k;\n  fragColor=vec4(clamp(1.0-(1.0-c.rgb)*(1.0-glow),0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-duotone","name":"Duotone","category":"Magic Bullet Looks","desc":"Duotone do Magic Bullet Looks: imagem em dois tons (cor das sombras e cor dos realces). Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"shadowColor","tag":"color","type":"vec4","value":[0.1,0.1,0.25,1],"label":"Cor das sombras"},{"id":"highlightColor","tag":"color","type":"vec4","value":[1,0.95,0.8,1],"label":"Cor dos realces"},{"id":"blend","tag":"slider","type":"float","value":100,"label":"Mistura","min":"0","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform vec4 shadowColor;\nuniform vec4 highlightColor;\nuniform float blend;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  float l=mbLum(c.rgb);\n  vec3 duo=mix(shadowColor.rgb,highlightColor.rgb,l);\n  fragColor=vec4(mix(c.rgb,duo,blend/100.0),c.a);\n}\n"},
{"id":"mblooks-edge-softness","name":"Edge Softness","category":"Magic Bullet Looks","desc":"Edge Softness do Magic Bullet Looks: suaviza e escurece levemente as bordas do quadro (vinheta de nitidez). Aproximacao: a ferramenta original desfoca as bordas; aqui reduzimos contraste e saturacao perto da borda sem desfoque (o desfoque mascarado por regiao nao cabe num shader de um passe).","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"amount","tag":"slider","type":"float","value":40,"label":"Quantidade","min":"0","max":"100","step":"1"},{"id":"feather","tag":"slider","type":"float","value":50,"label":"Suavidade","min":"0","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float amount;\nuniform float feather;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec2 d=abs(acScreenNorm-0.5)*2.0;\n  float e=max(d.x,d.y);\n  float f=0.75+feather/100.0*0.25;\n  float m=smoothstep(f,1.0,e)*amount/100.0;\n  vec3 v=c.rgb;\n  float l=mbLum(v);\n  v=mix(v,vec3(l),m*0.6);\n  v*=1.0-m*0.25;\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"}
,
{"id":"mblooks-exposure","name":"Exposure","category":"Magic Bullet Looks","desc":"Exposure do Magic Bullet Looks: exposicao em stops, com offset e gamma. Reimplementado (mesma matematica do efeito Exposure do motor).","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"exposure","tag":"slider","type":"float","value":0,"label":"Exposição (stops)","min":"-4","max":"4","step":"0.01"},{"id":"offset","tag":"slider","type":"float","value":0,"label":"Offset","min":"-0.2","max":"0.2","step":"0.001"},{"id":"gamma","tag":"slider","type":"float","value":1,"label":"Gamma","min":"0.1","max":"10","step":"0.01"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float exposure;\nuniform float offset;\nuniform float gamma;\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=c.rgb*pow(2.0,exposure)+offset;\n  v=pow(max(v,0.0),vec3(1.0/gamma));\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-film-negative","name":"Film Negative","category":"Magic Bullet Looks","desc":"Film Negative do Magic Bullet Looks: inverte a imagem como um negativo de filme e remove a mascara laranja. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"density","tag":"slider","type":"float","value":100,"label":"Densidade","min":"0","max":"100","step":"1"},{"id":"temperature","tag":"slider","type":"float","value":0,"label":"Temperatura","min":"-100","max":"100","step":"1"},{"id":"tint","tag":"slider","type":"float","value":0,"label":"Matiz verde/magenta","min":"-100","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float density;\nuniform float temperature;\nuniform float tint;\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 neg=vec3(1.0)-c.rgb;\n  neg*=vec3(1.15,1.0,0.85);\n  float t=temperature/100.0;\n  neg*=vec3(1.0+t*0.15,1.0,1.0-t*0.15);\n  float g=tint/100.0;\n  neg*=vec3(1.0-g*0.1,1.0+g*0.1,1.0-g*0.1);\n  vec3 v=mix(c.rgb,neg,density/100.0);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-film-print","name":"Film Print","category":"Magic Bullet Looks","desc":"Film Print do Magic Bullet Looks: o visual de uma copia impressa em filme (contraste em S, calor e saturacao). Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"contrast","tag":"slider","type":"float","value":25,"label":"Contraste","min":"-100","max":"100","step":"1"},{"id":"warmth","tag":"slider","type":"float","value":20,"label":"Calor","min":"-100","max":"100","step":"1"},{"id":"saturation","tag":"slider","type":"float","value":10,"label":"Saturação","min":"-100","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float contrast;\nuniform float warmth;\nuniform float saturation;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=c.rgb;\n  float k=contrast/100.0;\n  v=clamp(mix(v,v*v*(3.0-2.0*v),k),0.0,1.0);\n  float w=warmth/100.0;\n  v*=vec3(1.0+w*0.12,1.0,1.0-w*0.12);\n  float l=mbLum(v);\n  v=mix(vec3(l),v,1.0+saturation/100.0);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-grad-exposure","name":"Graduated Exposure","category":"Magic Bullet Looks","desc":"Graduated Exposure do Magic Bullet Looks: exposicao graduada (filtro ND graduado) com angulo, posicao e suavidade. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"exposure","tag":"slider","type":"float","value":-1,"label":"Exposição (stops)","min":"-4","max":"4","step":"0.01"},{"id":"angle","tag":"slider","type":"float","value":0,"label":"Ângulo","min":"0","max":"360","step":"1"},{"id":"position","tag":"slider","type":"float","value":0.5,"label":"Posição","min":"0","max":"1","step":"0.01"},{"id":"feather","tag":"slider","type":"float","value":0.5,"label":"Suavidade","min":"0","max":"1","step":"0.01"},{"id":"invert","tag":"switch","type":"bool","value":false,"label":"Inverter"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float exposure;\nuniform float angle;\nuniform float position;\nuniform float feather;\nuniform bool invert;\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  float a=radians(angle);\n  vec2 dir=vec2(cos(a),sin(a));\n  float d=dot(acScreenNorm-0.5,dir)+0.5;\n  float m=smoothstep(position-feather*0.5,position+feather*0.5,d);\n  if(invert)m=1.0-m;\n  vec3 v=c.rgb*pow(2.0,exposure*m);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-gradient","name":"Gradient","category":"Magic Bullet Looks","desc":"Gradient do Magic Bullet Looks: sobrepoe um gradiente linear de duas cores com modo de mesclagem. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"startColor","tag":"color","type":"vec4","value":[0.1,0.2,0.5,1],"label":"Cor inicial"},{"id":"endColor","tag":"color","type":"vec4","value":[1,0.7,0.3,1],"label":"Cor final"},{"id":"angle","tag":"slider","type":"float","value":90,"label":"Ângulo","min":"0","max":"360","step":"1"},{"id":"mode","tag":"selector","type":"int","value":2,"label":"Modo","options":"Normal|Multiplicar|Tela|Sobrepor|Adicionar|Luz suave"},{"id":"opacity","tag":"slider","type":"float","value":30,"label":"Opacidade","min":"0","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform vec4 startColor;\nuniform vec4 endColor;\nuniform float angle;\nuniform int mode;\nuniform float opacity;\nvec3 mbBlend(vec3 b,vec3 s,int m){\n  if(m==1)return b*s;\n  if(m==2)return 1.0-(1.0-b)*(1.0-s);\n  if(m==3)return mix(2.0*b*s,1.0-2.0*(1.0-b)*(1.0-s),step(0.5,b));\n  if(m==4)return b+s;\n  if(m==5)return mix(b*(2.0*s),1.0-2.0*(1.0-b)*(1.0-s),step(0.5,s));\n  return s;\n}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  float a=radians(angle);\n  vec2 dir=vec2(cos(a),sin(a));\n  float t=clamp(dot(acScreenNorm-0.5,dir)+0.5,0.0,1.0);\n  vec3 g=mix(startColor.rgb,endColor.rgb,t);\n  vec3 v=mbBlend(c.rgb,g,mode);\n  fragColor=vec4(mix(c.rgb,v,opacity/100.0),c.a);\n}\n"},
{"id":"mblooks-haze-flare","name":"Haze and Flare","category":"Magic Bullet Looks","desc":"Haze and Flare do Magic Bullet Looks: nevoa (haze) que levanta as sombras + brilho de lente (flare) nas altas luzes. Reimplementado em dois passes (o desfoque do flare usa 5-tap separavel).","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"blur","tag":"texture","type":"sampler2D","value":0,"source":"buffer"},{"id":"hazeAmount","tag":"slider","type":"float","value":20,"label":"Névoa","min":"0","max":"100","step":"1"},{"id":"hazeColor","tag":"color","type":"vec4","value":[0.85,0.9,1,1],"label":"Cor da névoa"},{"id":"flareThreshold","tag":"slider","type":"float","value":0.7,"label":"Limiar do brilho","min":"0","max":"1","step":"0.01"},{"id":"flareAmount","tag":"slider","type":"float","value":40,"label":"Brilho","min":"0","max":"100","step":"1"},{"id":"iterations","tag":"slider","type":"float","value":3,"label":"Raio (passadas)","min":"1","max":"6","step":"1"}],"passes":2,"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform sampler2D blur;\nuniform vec2 acTexelSize;\nuniform int acPass;\nuniform vec4 hazeColor;\nuniform float hazeAmount;\nuniform float flareThreshold;\nuniform float flareAmount;\nuniform float iterations;\nvoid main(){\n  float rad=iterations;\n  if(acPass==0){\n    vec4 c=texture(inputImg,acScreenNorm);\n    vec3 acc=c.rgb*0.227027027;\n    vec2 off1=vec2(acTexelSize.x*1.3846153846*rad,0.0);\n    vec2 off2=vec2(acTexelSize.x*3.2307692308*rad,0.0);\n    acc+=(texture(inputImg,acScreenNorm+off1).rgb+texture(inputImg,acScreenNorm-off1).rgb)*0.316216216;\n    acc+=(texture(inputImg,acScreenNorm+off2).rgb+texture(inputImg,acScreenNorm-off2).rgb)*0.0702702703;\n    fragColor=vec4(acc,c.a);\n    return;\n  }\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 acc=texture(blur,acScreenNorm).rgb*0.227027027;\n  vec2 off1=vec2(0.0,acTexelSize.y*1.3846153846*rad);\n  vec2 off2=vec2(0.0,acTexelSize.y*3.2307692308*rad);\n  acc+=(texture(blur,acScreenNorm+off1).rgb+texture(blur,acScreenNorm-off1).rgb)*0.316216216;\n  acc+=(texture(blur,acScreenNorm+off2).rgb+texture(blur,acScreenNorm-off2).rgb)*0.0702702703;\n  float l=dot(c.rgb,vec3(0.2126,0.7152,0.0722));\n  float k=smoothstep(flareThreshold,1.0,l)*flareAmount/100.0;\n  vec3 v=1.0-(1.0-c.rgb)*(1.0-acc*k);\n  v=mix(v,hazeColor.rgb,hazeAmount/100.0*(1.0-l));\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-hsl-colors","name":"HSL Colors","category":"Magic Bullet Looks","desc":"HSL Colors do Magic Bullet Looks: ajuste de matiz, saturacao e luminosidade por faixa de cor (mestre + 6 cores), como o HSL do Lightroom. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"masterH","tag":"slider","type":"float","value":0,"label":"Matiz mestre","min":"-180","max":"180","step":"1","group":"Mestre"},{"id":"masterS","tag":"slider","type":"float","value":0,"label":"Saturação mestre","min":"-100","max":"100","step":"1","group":"Mestre"},{"id":"masterL","tag":"slider","type":"float","value":0,"label":"Luminosidade mestre","min":"-100","max":"100","step":"1","group":"Mestre"},{"id":"redH","tag":"slider","type":"float","value":0,"label":"Matiz vermelho","min":"-180","max":"180","step":"1","group":"Vermelho"},{"id":"redS","tag":"slider","type":"float","value":0,"label":"Saturação vermelho","min":"-100","max":"100","step":"1","group":"Vermelho"},{"id":"redL","tag":"slider","type":"float","value":0,"label":"Luminosidade vermelho","min":"-100","max":"100","step":"1","group":"Vermelho"},{"id":"yellowH","tag":"slider","type":"float","value":0,"label":"Matiz amarelo","min":"-180","max":"180","step":"1","group":"Amarelo"},{"id":"yellowS","tag":"slider","type":"float","value":0,"label":"Saturação amarelo","min":"-100","max":"100","step":"1","group":"Amarelo"},{"id":"yellowL","tag":"slider","type":"float","value":0,"label":"Luminosidade amarelo","min":"-100","max":"100","step":"1","group":"Amarelo"},{"id":"greenH","tag":"slider","type":"float","value":0,"label":"Matiz verde","min":"-180","max":"180","step":"1","group":"Verde"},{"id":"greenS","tag":"slider","type":"float","value":0,"label":"Saturação verde","min":"-100","max":"100","step":"1","group":"Verde"},{"id":"greenL","tag":"slider","type":"float","value":0,"label":"Luminosidade verde","min":"-100","max":"100","step":"1","group":"Verde"},{"id":"cyanH","tag":"slider","type":"float","value":0,"label":"Matiz ciano","min":"-180","max":"180","step":"1","group":"Ciano"},{"id":"cyanS","tag":"slider","type":"float","value":0,"label":"Saturação ciano","min":"-100","max":"100","step":"1","group":"Ciano"},{"id":"cyanL","tag":"slider","type":"float","value":0,"label":"Luminosidade ciano","min":"-100","max":"100","step":"1","group":"Ciano"},{"id":"blueH","tag":"slider","type":"float","value":0,"label":"Matiz azul","min":"-180","max":"180","step":"1","group":"Azul"},{"id":"blueS","tag":"slider","type":"float","value":0,"label":"Saturação azul","min":"-100","max":"100","step":"1","group":"Azul"},{"id":"blueL","tag":"slider","type":"float","value":0,"label":"Luminosidade azul","min":"-100","max":"100","step":"1","group":"Azul"},{"id":"magentaH","tag":"slider","type":"float","value":0,"label":"Matiz magenta","min":"-180","max":"180","step":"1","group":"Magenta"},{"id":"magentaS","tag":"slider","type":"float","value":0,"label":"Saturação magenta","min":"-100","max":"100","step":"1","group":"Magenta"},{"id":"magentaL","tag":"slider","type":"float","value":0,"label":"Luminosidade magenta","min":"-100","max":"100","step":"1","group":"Magenta"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float masterH;\nuniform float masterS;\nuniform float masterL;\nuniform float redH;\nuniform float redS;\nuniform float redL;\nuniform float yellowH;\nuniform float yellowS;\nuniform float yellowL;\nuniform float greenH;\nuniform float greenS;\nuniform float greenL;\nuniform float cyanH;\nuniform float cyanS;\nuniform float cyanL;\nuniform float blueH;\nuniform float blueS;\nuniform float blueL;\nuniform float magentaH;\nuniform float magentaS;\nuniform float magentaL;\nvec3 mbRgb2hsl(vec3 c){\n  float mx=max(max(c.r,c.g),c.b);\n  float mn=min(min(c.r,c.g),c.b);\n  float l=(mx+mn)/2.0;\n  float d=mx-mn;\n  if(d<0.0001)return vec3(0.0,0.0,l);\n  float s=l<0.5?d/(mx+mn):d/(2.0-mx-mn);\n  float h=0.0;\n  if(mx==c.r)h=mod((c.g-c.b)/d,6.0);\n  else if(mx==c.g)h=(c.b-c.r)/d+2.0;\n  else h=(c.r-c.g)/d+4.0;\n  return vec3(h*60.0,s,l);\n}\nvec3 mbHsl2rgb(vec3 hsl){\n  float h=mod(hsl.x,360.0)/60.0;\n  float s=clamp(hsl.y,0.0,1.0);\n  float l=clamp(hsl.z,0.0,1.0);\n  float c=(1.0-abs(2.0*l-1.0))*s;\n  float x=c*(1.0-abs(mod(h,2.0)-1.0));\n  float m=l-c/2.0;\n  vec3 v=vec3(0.0);\n  if(h<1.0)v=vec3(c,x,0.0);\n  else if(h<2.0)v=vec3(x,c,0.0);\n  else if(h<3.0)v=vec3(0.0,c,x);\n  else if(h<4.0)v=vec3(0.0,x,c);\n  else if(h<5.0)v=vec3(x,0.0,c);\n  else v=vec3(c,0.0,x);\n  return v+m;\n}\nfloat mbSector(float h,float c){\n  float d=abs(h-c);\n  d=min(d,360.0-d);\n  return 1.0-smoothstep(0.0,60.0,d);\n}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 hsl=mbRgb2hsl(c.rgb);\n  float h=hsl.x;\n  float dh=(mbSector(h,0.0)*redH+mbSector(h,60.0)*yellowH+mbSector(h,120.0)*greenH+mbSector(h,180.0)*cyanH+mbSector(h,240.0)*blueH+mbSector(h,300.0)*magentaH)+masterH;\n  float ds=(mbSector(h,0.0)*redS+mbSector(h,60.0)*yellowS+mbSector(h,120.0)*greenS+mbSector(h,180.0)*cyanS+mbSector(h,240.0)*blueS+mbSector(h,300.0)*magentaS)+masterS;\n  float dl=(mbSector(h,0.0)*redL+mbSector(h,60.0)*yellowL+mbSector(h,120.0)*greenL+mbSector(h,180.0)*cyanL+mbSector(h,240.0)*blueL+mbSector(h,300.0)*magentaL)+masterL;\n  hsl.x=mod(hsl.x+dh,360.0);\n  hsl.y=clamp(hsl.y+ds/100.0,0.0,1.0);\n  hsl.z=clamp(hsl.z+dl/100.0,0.0,1.0);\n  fragColor=vec4(mbHsl2rgb(hsl),c.a);\n}\n"},
{"id":"mblooks-hue-saturation","name":"Hue and Saturation","category":"Magic Bullet Looks","desc":"Hue and Saturation do Magic Bullet Looks: matiz, saturacao e luminosidade mestres. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"hue","tag":"slider","type":"float","value":0,"label":"Matiz","min":"-180","max":"180","step":"1"},{"id":"saturation","tag":"slider","type":"float","value":0,"label":"Saturação","min":"-100","max":"100","step":"1"},{"id":"lightness","tag":"slider","type":"float","value":0,"label":"Luminosidade","min":"-100","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float hue;\nuniform float saturation;\nuniform float lightness;\nvec3 mbRgb2hsl(vec3 c){\n  float mx=max(max(c.r,c.g),c.b);\n  float mn=min(min(c.r,c.g),c.b);\n  float l=(mx+mn)/2.0;\n  float d=mx-mn;\n  if(d<0.0001)return vec3(0.0,0.0,l);\n  float s=l<0.5?d/(mx+mn):d/(2.0-mx-mn);\n  float h=0.0;\n  if(mx==c.r)h=mod((c.g-c.b)/d,6.0);\n  else if(mx==c.g)h=(c.b-c.r)/d+2.0;\n  else h=(c.r-c.g)/d+4.0;\n  return vec3(h*60.0,s,l);\n}\nvec3 mbHsl2rgb(vec3 hsl){\n  float h=mod(hsl.x,360.0)/60.0;\n  float s=clamp(hsl.y,0.0,1.0);\n  float l=clamp(hsl.z,0.0,1.0);\n  float c=(1.0-abs(2.0*l-1.0))*s;\n  float x=c*(1.0-abs(mod(h,2.0)-1.0));\n  float m=l-c/2.0;\n  vec3 v=vec3(0.0);\n  if(h<1.0)v=vec3(c,x,0.0);\n  else if(h<2.0)v=vec3(x,c,0.0);\n  else if(h<3.0)v=vec3(0.0,c,x);\n  else if(h<4.0)v=vec3(0.0,x,c);\n  else if(h<5.0)v=vec3(x,0.0,c);\n  else v=vec3(c,0.0,x);\n  return v+m;\n}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 hsl=mbRgb2hsl(c.rgb);\n  hsl.x=mod(hsl.x+hue,360.0);\n  hsl.y=clamp(hsl.y+saturation/100.0,0.0,1.0);\n  hsl.z=clamp(hsl.z+lightness/100.0,0.0,1.0);\n  fragColor=vec4(mbHsl2rgb(hsl),c.a);\n}\n"},
{"id":"mblooks-lens-distortion","name":"Lens Distortion","category":"Magic Bullet Looks","desc":"Lens Distortion do Magic Bullet Looks: distorcao de barril/pinca da lente. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"amount","tag":"slider","type":"float","value":0,"label":"Quantidade","min":"-100","max":"100","step":"1"},{"id":"center","tag":"point","type":"vec2","value":[0.5,0.5],"label":"Centro"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float amount;\nuniform vec2 center;\nvoid main(){\n  vec2 uv=acScreenNorm-center;\n  float r2=dot(uv,uv);\n  vec2 src=center+uv*(1.0+amount/100.0*r2);\n  if(src.x<0.0||src.x>1.0||src.y<0.0||src.y>1.0){fragColor=vec4(0.0,0.0,0.0,1.0);return;}\n  fragColor=texture(inputImg,src);\n}\n"},
{"id":"mblooks-lens-vignette","name":"Lens Vignette","category":"Magic Bullet Looks","desc":"Lens Vignette do Magic Bullet Looks: vinheta optica com controle de arredondamento. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"amount","tag":"slider","type":"float","value":30,"label":"Quantidade","min":"0","max":"100","step":"1"},{"id":"feather","tag":"slider","type":"float","value":50,"label":"Suavidade","min":"0","max":"100","step":"1"},{"id":"roundness","tag":"slider","type":"float","value":50,"label":"Arredondamento","min":"0","max":"100","step":"1"},{"id":"center","tag":"point","type":"vec2","value":[0.5,0.5],"label":"Centro"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float amount;\nuniform float feather;\nuniform float roundness;\nuniform vec2 center;\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec2 d=(acScreenNorm-center)*2.0;\n  float k=mix(1.0,0.5,roundness/100.0);\n  float r=length(vec2(d.x,d.y*k));\n  float f=0.55+feather/100.0*0.45;\n  float m=smoothstep(f,1.0,r)*amount/100.0;\n  fragColor=vec4(c.rgb*(1.0-m*0.7),c.a);\n}\n"},
{"id":"mblooks-lift-gamma-gain","name":"Lift Gamma Gain","category":"Magic Bullet Looks","desc":"Lift Gamma Gain do Magic Bullet Looks: as tres rodas de correcao de cor (lift, gamma, gain) + saturacao. Reimplementado (cores editaveis por importacao/script; a regua da UI nao edita cores ainda).","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"lift","tag":"color","type":"vec4","value":[0,0,0,1],"label":"Lift","group":"Rodas"},{"id":"gamma","tag":"color","type":"vec4","value":[1,1,1,1],"label":"Gamma","group":"Rodas"},{"id":"gain","tag":"color","type":"vec4","value":[1,1,1,1],"label":"Gain","group":"Rodas"},{"id":"saturation","tag":"slider","type":"float","value":0,"label":"Saturação","min":"-100","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform vec4 lift;\nuniform vec4 gamma;\nuniform vec4 gain;\nuniform float saturation;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=c.rgb;\n  v=v+lift.rgb*(1.0-v);\n  v=pow(max(v,0.0),1.0/max(gamma.rgb,0.05));\n  v*=gain.rgb;\n  float l=mbLum(v);\n  v=mix(vec3(l),v,1.0+saturation/100.0);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-lightflex","name":"Lightflex","category":"Magic Bullet Looks","desc":"Lightflex do Magic Bullet Looks: veu de luz (fog) que levanta as sombras para uma cor. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"amount","tag":"slider","type":"float","value":20,"label":"Quantidade","min":"0","max":"100","step":"1"},{"id":"color","tag":"color","type":"vec4","value":[0.9,0.9,0.85,1],"label":"Cor"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float amount;\nuniform vec4 color;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  float l=mbLum(c.rgb);\n  float m=(1.0-l)*amount/100.0;\n  fragColor=vec4(mix(c.rgb,color.rgb,m),c.a);\n}\n"},
{"id":"mblooks-lut","name":"LUT","category":"Magic Bullet Looks","desc":"LUT do Magic Bullet Looks: aplica uma tabela de cores .cube (Hald CLUT). Mapeado para o mesmo mecanismo da Apply Color LUT do motor (gpuCubeTexture/gpuCubeParse).","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"cubeData","tag":"texture","type":"sampler2D","value":0,"source":"cube"},{"id":"blend","tag":"slider","type":"float","value":100,"label":"Intensidade","min":"0","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform sampler2D cubeData;\nuniform float blend;\nvec3 mbLut(vec3 c){\n  float lutSize=32.0;\n  float x=c.r*(lutSize-1.0);\n  float y=c.g*(lutSize-1.0);\n  float z=c.b*(lutSize-1.0);\n  float cell=floor(z);\n  float cellNext=min(cell+1.0,lutSize-1.0);\n  float frac=z-cell;\n  float off=0.5/1024.0;\n  float texX0=(cell*32.0+x)/1024.0+off;\n  float texX1=(cellNext*32.0+x)/1024.0+off;\n  float texY=1.0-(y+0.5)/32.0;\n  vec3 a=texture(cubeData,vec2(texX0,texY)).rgb;\n  vec3 b=texture(cubeData,vec2(texX1,texY)).rgb;\n  return mix(a,b,frac);\n}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=mbLut(c.rgb);\n  fragColor=vec4(mix(c.rgb,v,blend/100.0),c.a);\n}\n"}
,
{"id":"mblooks-mojo-ii","name":"Mojo II","category":"Magic Bullet Looks","desc":"Mojo II do Magic Bullet Looks: o look de cinema com sombras azul-petroleo, realces quentes e contraste em S. Reimplementado (a receita exata do preset nao e publica; o visual e uma aproximacao do Mojo II).","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"amount","tag":"slider","type":"float","value":100,"label":"Quantidade","min":"0","max":"100","step":"1"},{"id":"contrast","tag":"slider","type":"float","value":20,"label":"Contraste","min":"-100","max":"100","step":"1"},{"id":"saturation","tag":"slider","type":"float","value":10,"label":"Saturação","min":"-100","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float amount;\nuniform float contrast;\nuniform float saturation;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=c.rgb;\n  float l=mbLum(v);\n  float k=contrast/100.0;\n  v=clamp(mix(v,v*v*(3.0-2.0*v),k),0.0,1.0);\n  v=mix(v,v*0.85+vec3(0.05,0.35,0.4)*smoothstep(0.5,0.0,l)*0.5,smoothstep(0.5,0.0,l));\n  v=mix(v,v*0.9+vec3(1.0,0.85,0.6)*smoothstep(0.5,1.0,l)*0.5,smoothstep(0.5,1.0,l));\n  v=mix(vec3(mbLum(v)),v,1.0+saturation/100.0);\n  v=mix(c.rgb,v,amount/100.0);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-neg-bleach-bypass","name":"Negative Bleach Bypass","category":"Magic Bullet Looks","desc":"Negative Bleach Bypass do Magic Bullet Looks: o visual de bypass de branqueamento do negativo — contraste alto, saturacao baixa, tons prateados frios. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"amount","tag":"slider","type":"float","value":80,"label":"Quantidade","min":"0","max":"100","step":"1"},{"id":"contrast","tag":"slider","type":"float","value":30,"label":"Contraste","min":"-100","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float amount;\nuniform float contrast;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=c.rgb;\n  float l=mbLum(v);\n  v=mix(vec3(l),v,0.55);\n  float k=1.0+contrast/100.0;\n  v=clamp((v-0.5)*k+0.5,0.0,1.0);\n  v*=vec3(0.95,1.0,1.08);\n  v=mix(c.rgb,v,amount/100.0);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-optical-diffusion","name":"Optical Diffusion","category":"Magic Bullet Looks","desc":"Optical Diffusion do Magic Bullet Looks: difusao optica (halacao) mais forte que a Diffusion, com calor no brilho. Reimplementado em dois passes (5-tap separavel).","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"blur","tag":"texture","type":"sampler2D","value":0,"source":"buffer"},{"id":"threshold","tag":"slider","type":"float","value":0.5,"label":"Limiar","min":"0","max":"1","step":"0.01"},{"id":"amount","tag":"slider","type":"float","value":60,"label":"Quantidade","min":"0","max":"100","step":"1"},{"id":"warmth","tag":"slider","type":"float","value":20,"label":"Calor do brilho","min":"-100","max":"100","step":"1"},{"id":"iterations","tag":"slider","type":"float","value":3,"label":"Raio (passadas)","min":"1","max":"6","step":"1"}],"passes":2,"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform sampler2D blur;\nuniform vec2 acTexelSize;\nuniform int acPass;\nuniform float threshold;\nuniform float amount;\nuniform float warmth;\nuniform float iterations;\nvoid main(){\n  float rad=iterations;\n  if(acPass==0){\n    vec4 c=texture(inputImg,acScreenNorm);\n    vec3 acc=c.rgb*0.227027027;\n    vec2 off1=vec2(acTexelSize.x*1.3846153846*rad,0.0);\n    vec2 off2=vec2(acTexelSize.x*3.2307692308*rad,0.0);\n    acc+=(texture(inputImg,acScreenNorm+off1).rgb+texture(inputImg,acScreenNorm-off1).rgb)*0.316216216;\n    acc+=(texture(inputImg,acScreenNorm+off2).rgb+texture(inputImg,acScreenNorm-off2).rgb)*0.0702702703;\n    fragColor=vec4(acc,c.a);\n    return;\n  }\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 acc=texture(blur,acScreenNorm).rgb*0.227027027;\n  vec2 off1=vec2(0.0,acTexelSize.y*1.3846153846*rad);\n  vec2 off2=vec2(0.0,acTexelSize.y*3.2307692308*rad);\n  acc+=(texture(blur,acScreenNorm+off1).rgb+texture(blur,acScreenNorm-off1).rgb)*0.316216216;\n  acc+=(texture(blur,acScreenNorm+off2).rgb+texture(blur,acScreenNorm-off2).rgb)*0.0702702703;\n  float l=dot(c.rgb,vec3(0.2126,0.7152,0.0722));\n  float k=smoothstep(threshold,1.0,l)*amount/100.0;\n  vec3 glow=acc*k;\n  float w=warmth/100.0;\n  glow*=vec3(1.0+w*0.2,1.0,1.0-w*0.2);\n  fragColor=vec4(clamp(1.0-(1.0-c.rgb)*(1.0-glow),0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-pop","name":"Pop","category":"Magic Bullet Looks","desc":"Pop do Magic Bullet Looks: micro-contraste (nitidez de detalhe) + saturacao. Reimplementado (passa-alta 3x3 num unico passe).","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"amount","tag":"slider","type":"float","value":40,"label":"Quantidade","min":"0","max":"100","step":"1"},{"id":"saturation","tag":"slider","type":"float","value":15,"label":"Saturação","min":"-100","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform vec2 acTexelSize;\nuniform float amount;\nuniform float saturation;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 sum=vec3(0.0);\n  sum+=texture(inputImg,acScreenNorm+vec2(-acTexelSize.x,-acTexelSize.y)).rgb;\n  sum+=texture(inputImg,acScreenNorm+vec2(0.0,-acTexelSize.y)).rgb;\n  sum+=texture(inputImg,acScreenNorm+vec2(acTexelSize.x,-acTexelSize.y)).rgb;\n  sum+=texture(inputImg,acScreenNorm+vec2(-acTexelSize.x,0.0)).rgb;\n  sum+=texture(inputImg,acScreenNorm+vec2(acTexelSize.x,0.0)).rgb;\n  sum+=texture(inputImg,acScreenNorm+vec2(-acTexelSize.x,acTexelSize.y)).rgb;\n  sum+=texture(inputImg,acScreenNorm+vec2(0.0,acTexelSize.y)).rgb;\n  sum+=texture(inputImg,acScreenNorm+vec2(acTexelSize.x,acTexelSize.y)).rgb;\n  vec3 blurAvg=sum/8.0;\n  vec3 hp=c.rgb-blurAvg;\n  vec3 v=clamp(c.rgb+hp*amount/100.0*2.0,0.0,1.0);\n  float l=mbLum(v);\n  v=mix(vec3(l),v,1.0+saturation/100.0);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-print-bleach-bypass","name":"Print Bleach Bypass","category":"Magic Bullet Looks","desc":"Print Bleach Bypass do Magic Bullet Looks: bypass de branqueamento da copia — contraste alto, saturacao baixa, tons quentes. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"amount","tag":"slider","type":"float","value":80,"label":"Quantidade","min":"0","max":"100","step":"1"},{"id":"contrast","tag":"slider","type":"float","value":30,"label":"Contraste","min":"-100","max":"100","step":"1"},{"id":"warmth","tag":"slider","type":"float","value":20,"label":"Calor","min":"-100","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float amount;\nuniform float contrast;\nuniform float warmth;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=c.rgb;\n  float l=mbLum(v);\n  v=mix(vec3(l),v,0.55);\n  float k=1.0+contrast/100.0;\n  v=clamp((v-0.5)*k+0.5,0.0,1.0);\n  float w=warmth/100.0;\n  v*=vec3(1.0+w*0.12,1.0,1.0-w*0.12);\n  v=mix(c.rgb,v,amount/100.0);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-ranged-saturation","name":"Ranged Saturation","category":"Magic Bullet Looks","desc":"Ranged Saturation do Magic Bullet Looks: saturacao por faixa de luminosidade (sombras, meios-tons, realces). Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"shadowSat","tag":"slider","type":"float","value":0,"label":"Saturação das sombras","min":"-100","max":"100","step":"1"},{"id":"midSat","tag":"slider","type":"float","value":20,"label":"Saturação dos meios-tons","min":"-100","max":"100","step":"1"},{"id":"highSat","tag":"slider","type":"float","value":-20,"label":"Saturação dos realces","min":"-100","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float shadowSat;\nuniform float midSat;\nuniform float highSat;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  float l=mbLum(c.rgb);\n  float wm=smoothstep(0.0,0.35,l)*(1.0-smoothstep(0.35,0.7,l));\n  float wh=smoothstep(0.65,1.0,l);\n  float ws=1.0-smoothstep(0.0,0.35,l);\n  float s=1.0+(ws*shadowSat+wm*midSat+wh*highSat)/100.0;\n  vec3 v=mix(vec3(l),c.rgb,s);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-s-curve","name":"S-Curve","category":"Magic Bullet Looks","desc":"S-Curve do Magic Bullet Looks: curva S de contraste com pivo. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"strength","tag":"slider","type":"float","value":30,"label":"Intensidade","min":"0","max":"100","step":"1"},{"id":"pivot","tag":"slider","type":"float","value":0.5,"label":"Pivô","min":"0","max":"1","step":"0.01"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float strength;\nuniform float pivot;\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=c.rgb;\n  float p=clamp(pivot,0.01,0.99);\n  float s=strength/100.0;\n  vec3 d=v-p;\n  vec3 warp=d*(1.0+s*(1.0-abs(d)*2.0));\n  vec3 sc=clamp(p+warp,0.0,1.0);\n  fragColor=vec4(sc,c.a);\n}\n"},
{"id":"mblooks-saturation","name":"Saturation","category":"Magic Bullet Looks","desc":"Saturation do Magic Bullet Looks: saturacao mestre. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"saturation","tag":"slider","type":"float","value":20,"label":"Saturação","min":"-100","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float saturation;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  float l=mbLum(c.rgb);\n  vec3 v=mix(vec3(l),c.rgb,1.0+saturation/100.0);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-spot-exposure","name":"Spot Exposure","category":"Magic Bullet Looks","desc":"Spot Exposure do Magic Bullet Looks: exposicao localizada em um ponto (radial), com raio e suavidade. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"exposure","tag":"slider","type":"float","value":1,"label":"Exposição (stops)","min":"-4","max":"4","step":"0.01"},{"id":"center","tag":"point","type":"vec2","value":[0.5,0.5],"label":"Centro"},{"id":"radius","tag":"slider","type":"float","value":0.3,"label":"Raio","min":"0.01","max":"1","step":"0.01"},{"id":"feather","tag":"slider","type":"float","value":0.5,"label":"Suavidade","min":"0","max":"1","step":"0.01"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float exposure;\nuniform vec2 center;\nuniform float radius;\nuniform float feather;\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  float d=length((acScreenNorm-center)*vec2(1.0,1.0));\n  float m=1.0-smoothstep(radius*(1.0-feather),radius,d);\n  vec3 v=c.rgb*pow(2.0,exposure*m);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-telecine-net","name":"Telecine Net","category":"Magic Bullet Looks","desc":"Telecine Net do Magic Bullet Looks: luzes de impressora de telecine (deslocamento de exposicao por canal) + saturacao. Reimplementado (os valores sao pontos de luz de impressora, -50 a +50).","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"red","tag":"slider","type":"float","value":0,"label":"Luz vermelha","min":"-50","max":"50","step":"1","group":"Luzes"},{"id":"green","tag":"slider","type":"float","value":0,"label":"Luz verde","min":"-50","max":"50","step":"1","group":"Luzes"},{"id":"blue","tag":"slider","type":"float","value":0,"label":"Luz azul","min":"-50","max":"50","step":"1","group":"Luzes"},{"id":"saturation","tag":"slider","type":"float","value":0,"label":"Saturação","min":"-100","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float red;\nuniform float green;\nuniform float blue;\nuniform float saturation;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=c.rgb*pow(2.0,vec3(red,green,blue)/25.0);\n  float l=mbLum(v);\n  v=mix(vec3(l),v,1.0+saturation/100.0);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks-vignette","name":"Vignette","category":"Magic Bullet Looks","desc":"Vignette do Magic Bullet Looks: vinheta simples (escurece as bordas). Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"amount","tag":"slider","type":"float","value":30,"label":"Quantidade","min":"0","max":"100","step":"1"},{"id":"feather","tag":"slider","type":"float","value":50,"label":"Suavidade","min":"0","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float amount;\nuniform float feather;\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec2 d=(acScreenNorm-0.5)*2.0;\n  float r=length(d);\n  float f=0.55+feather/100.0*0.45;\n  float m=smoothstep(f,1.0,r)*amount/100.0;\n  fragColor=vec4(c.rgb*(1.0-m*0.7),c.a);\n}\n"},
{"id":"mblooks-warm-cool","name":"Warm/Cool","category":"Magic Bullet Looks","desc":"Warm/Cool do Magic Bullet Looks: temperatura de cor (quente/frio). Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"warmCool","tag":"slider","type":"float","value":0,"label":"Quente / Frio","min":"-100","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform float warmCool;\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  float w=warmCool/100.0;\n  vec3 v=c.rgb*vec3(1.0+w*0.15,1.0,1.0-w*0.15);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"},
{"id":"mblooks","name":"Magic Bullet Looks","category":"Magic Bullet Looks","desc":"Magic Bullet Looks (mestre): pipeline unico que encadeia exposicao, contraste (curva S), lift/gamma/gain, saturacao, temperatura, curva RGB de 2 pontos, vinheta e glow leve — o essencial de um look em um so efeito. Para o pipeline completo com as 39 ferramentas, aplique as ferramentas individuais na ordem. Reimplementado.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"exposure","tag":"slider","type":"float","value":0,"label":"Exposição (stops)","min":"-4","max":"4","step":"0.01","group":"Exposição"},{"id":"contrast","tag":"slider","type":"float","value":20,"label":"Contraste","min":"-100","max":"100","step":"1","group":"Contraste"},{"id":"saturation","tag":"slider","type":"float","value":10,"label":"Saturação","min":"-100","max":"100","step":"1","group":"Cor"},{"id":"temperature","tag":"slider","type":"float","value":0,"label":"Temperatura","min":"-100","max":"100","step":"1","group":"Cor"},{"id":"lift","tag":"color","type":"vec4","value":[0,0,0,1],"label":"Lift","group":"Lift / Gamma / Gain"},{"id":"gamma","tag":"color","type":"vec4","value":[1,1,1,1],"label":"Gamma","group":"Lift / Gamma / Gain"},{"id":"gain","tag":"color","type":"vec4","value":[1,1,1,1],"label":"Gain","group":"Lift / Gamma / Gain"},{"id":"rgbP1x","tag":"slider","type":"float","value":0.25,"label":"Curva P1 x","min":"0","max":"1","step":"0.01","group":"Curva"},{"id":"rgbP1y","tag":"slider","type":"float","value":0.25,"label":"Curva P1 y","min":"0","max":"1","step":"0.01","group":"Curva"},{"id":"rgbP2x","tag":"slider","type":"float","value":0.75,"label":"Curva P2 x","min":"0","max":"1","step":"0.01","group":"Curva"},{"id":"rgbP2y","tag":"slider","type":"float","value":0.75,"label":"Curva P2 y","min":"0","max":"1","step":"0.01","group":"Curva"},{"id":"vignette","tag":"slider","type":"float","value":20,"label":"Vinheta","min":"0","max":"100","step":"1","group":"Vinheta"},{"id":"vignetteFeather","tag":"slider","type":"float","value":50,"label":"Suavidade da vinheta","min":"0","max":"100","step":"1","group":"Vinheta"},{"id":"glow","tag":"slider","type":"float","value":0,"label":"Brilho (glow)","min":"0","max":"100","step":"1","group":"Glow"},{"id":"mix","tag":"slider","type":"float","value":100,"label":"Mistura","min":"0","max":"100","step":"1"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform vec2 acTexelSize;\nuniform float exposure;\nuniform float contrast;\nuniform float saturation;\nuniform float temperature;\nuniform vec4 lift;\nuniform vec4 gamma;\nuniform vec4 gain;\nuniform float rgbP1x;\nuniform float rgbP1y;\nuniform float rgbP2x;\nuniform float rgbP2y;\nuniform float vignette;\nuniform float vignetteFeather;\nuniform float glow;\nuniform float mix;\nfloat mbLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}\nfloat mbCv(float x,vec2 p1,vec2 p2){\n  if(x<p1.x)return p1.x>0.001?mix(0.0,p1.y,smoothstep(0.0,p1.x,x)):p1.y;\n  if(x<p2.x)return mix(p1.y,p2.y,smoothstep(p1.x,p2.x,x));\n  return p2.x<0.999?mix(p2.y,1.0,smoothstep(p2.x,1.0,x)):1.0;\n}\nvoid main(){\n  vec4 c=texture(inputImg,acScreenNorm);\n  vec3 v=c.rgb;\n  v*=pow(2.0,exposure);\n  float k=contrast/100.0;\n  v=clamp(mix(v,v*v*(3.0-2.0*v),k),0.0,1.0);\n  v=v+lift.rgb*(1.0-v);\n  v=pow(max(v,0.0),1.0/max(gamma.rgb,0.05));\n  v*=gain.rgb;\n  float t=temperature/100.0;\n  v*=vec3(1.0+t*0.15,1.0,1.0-t*0.15);\n  float l=mbLum(v);\n  v=mix(vec3(l),v,1.0+saturation/100.0);\n  v=vec3(mbCv(v.r,vec2(rgbP1x,rgbP1y),vec2(rgbP2x,rgbP2y)),mbCv(v.g,vec2(rgbP1x,rgbP1y),vec2(rgbP2x,rgbP2y)),mbCv(v.b,vec2(rgbP1x,rgbP1y),vec2(rgbP2x,rgbP2y)));\n  vec2 d=(acScreenNorm-0.5)*2.0;\n  float r=length(d);\n  float f=0.55+vignetteFeather/100.0*0.45;\n  v*=1.0-smoothstep(f,1.0,r)*vignette/100.0*0.7;\n  if(glow>0.001){\n    vec3 sum=vec3(0.0);\n    sum+=texture(inputImg,acScreenNorm+vec2(-acTexelSize.x,-acTexelSize.y)).rgb;\n    sum+=texture(inputImg,acScreenNorm+vec2(0.0,-acTexelSize.y)).rgb;\n    sum+=texture(inputImg,acScreenNorm+vec2(acTexelSize.x,-acTexelSize.y)).rgb;\n    sum+=texture(inputImg,acScreenNorm+vec2(-acTexelSize.x,0.0)).rgb;\n    sum+=texture(inputImg,acScreenNorm+vec2(acTexelSize.x,0.0)).rgb;\n    sum+=texture(inputImg,acScreenNorm+vec2(-acTexelSize.x,acTexelSize.y)).rgb;\n    sum+=texture(inputImg,acScreenNorm+vec2(0.0,acTexelSize.y)).rgb;\n    sum+=texture(inputImg,acScreenNorm+vec2(acTexelSize.x,acTexelSize.y)).rgb;\n    vec3 blurAvg=sum/8.0;\n    float ll=mbLum(v);\n    v=1.0-(1.0-v)*(1.0-blurAvg*smoothstep(0.6,1.0,ll)*glow/100.0*0.6);\n  }\n  v=mix(c.rgb,v,mix/100.0);\n  fragColor=vec4(clamp(v,0.0,1.0),c.a);\n}\n"}
,
{"id":"ae-layer-control","name":"Layer Control","category":"Expressão","desc":"Controle de Expressao do After Effects: uma referencia a uma camada para expressoes lerem via effect(\"Layer Control\")(\"Layer\"). A camada e escolhida como textura da camada (mesmo mecanismo de Displacement Map); a expressao recebe o proxy da camada referenciada (ou null se nenhuma estiver ligada). Nao altera a imagem.","params":[{"id":"inputImg","tag":"texture","type":"sampler2D","value":0,"source":"content"},{"id":"layer","tag":"texture","type":"sampler2D","value":0,"source":"layer"}],"frag":"#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform sampler2D layer;\nvoid main(){fragColor=texture(inputImg,acScreenNorm);}\n"}
"""
CATALOG_V20 = r"""{"id":"timewarp","name":"Timewarp","en":"Timewarp","category":"Tempo","source":"After Effects","kind":"cpu","desc":"Timewarp do After Effects: retiming com velocidade por quadros-chave e interpolação de quadros (Quadros inteiros, Mistura de quadros ou Movimento).","thumb":false,"independent":true,"special":"timewarp"},
{"id":"zt-autoshader-2","name":"ZT AutoShader 2","en":"ZT AutoShader 2","category":"Estilizar","source":"ZinkTools","kind":"gpu","desc":"ZT AutoShader 2: normal map, AO e profundidade automáticos com cel shading (Realista ou Anime).","thumb":false,"multi":false},
{"id":"ae-layer-control","name":"Layer Control","en":"Layer Control","category":"Expressão","source":"After Effects","kind":"gpu","desc":"Layer Control do After Effects: referência a uma camada para expressões lerem via effect(\"Layer Control\")(\"Layer\").","thumb":false,"multi":false}
"""
RENDER_CORE_GPUVALUE = r"""
// ---- V20: expressoes do AE em parametros de efeito (gpuValue) ----
// O wrapper delega ao gpuValue original e, quando o efeito tem uma
// expressao guardada nesse parametro (importada do .ffx/.aep ou por
// script), avalia-a via AeExpressions.valueFor. O valor estatico
// (com quadros-chave) e o `value` da expressao. Se o avaliador falhar,
// o valor estatico e usado (e o erro fica no log de expressoes).
const gpuValueOriginal=gpuValue;
gpuValue=function(x,p,f=frame){
  let v=gpuValueOriginal(x,p,f);
  try{
    if(typeof AeExpressions!=='undefined'&&AeExpressions&&x&&x.aeExpressions&&x.aeExpressions[p.id]!==undefined){
      v=AeExpressions.valueFor(x,p,v,f);
    }
  }catch(e){}
  return v;
};
"""
RENDER_CORE_RETIME = r"""
// ---- V20: retiming (Twixtor / Timewarp) ----
// O tempo-fonte s(t) e a integral de speed/100 dt, acumulada no estado
// do historico do efeito (a velocidade vem de gpuValue, com keyframes).
// A 50%, a fonte avanca metade do tempo (s = t*0.5); a 200%, a fonte
// avanca o dobro — e pede quadros futuros, que nao existem no historico.
// Limitacoes honestas (ver GENESYS_V20.md §2): o historico so guarda
// quadros PASSADOS (30 quadros / 3 s); acelerar alem de 100% pede um
// quadro futuro que nao existe — mostra-se o quadro atual; desacelerar
// alem da janela segura o quadro mais antigo. Sem optical flow real:
// o modo Movimento estima vetores por blocos (16 px, raio 4-12) num
// quadro reduzido a <=384 px e deforma por warp bilinear.
function teSample2(data,w,h,x,y,out,o){
  if(!Number.isFinite(x)||!Number.isFinite(y)||x<0||y<0||x>w-1||y>h-1){out[o]=out[o+1]=out[o+2]=out[o+3]=0;return}
  let i=Math.floor(x),j=Math.floor(y),u=x-i,v=y-j;
  let a=(j*w+i)*4,b=(j*w+Math.min(w-1,i+1))*4,c=(Math.min(h-1,j+1)*w+i)*4,e=(Math.min(h-1,j+1)*w+Math.min(w-1,i+1))*4;
  let aa=seMix(seMix(data[a+3],data[b+3],u),seMix(data[c+3],data[e+3],u),v);
  out[o+3]=aa;
  if(aa<.001){out[o]=out[o+1]=out[o+2]=0;return}
  for(let k=0;k<3;k++)out[o+k]=seMix(seMix(data[a+k]*data[a+3],data[b+k]*data[b+3],u),seMix(data[c+k]*data[c+3],data[e+k]*data[e+3],u),v)/aa;
}
function teMotionField(a,b,bw,bh,block,radius){
  let gw=Math.max(1,Math.ceil(bw/block)),gh=Math.max(1,Math.ceil(bh/block));
  let field=new Float32Array(gw*gh*2);
  for(let gy=0;gy<gh;gy++)for(let gx=0;gx<gw;gx++){
    let cx=Math.min(bw-1,(gx+0.5)*block),cy=Math.min(bh-1,(gy+0.5)*block);
    let best=Infinity,bx=0,by=0;
    // Candidatos com (0,0) primeiro: em regioes planas (SAD igual para
    // todos os deslocamentos) o desempate e "sem movimento". Sem isso o
    // primeiro candidato (-radius,-radius) vencia e o warp puxava pixels
    // de fora da imagem (alfa 0 nas bordas).
    let cands=[[0,0]];
    for(let dy=-radius;dy<=radius;dy++)for(let dx=-radius;dx<=radius;dx++){
      if(dx!==0||dy!==0) cands.push([dx,dy]);
    }
    for(let cd of cands){
      let dx=cd[0],dy=cd[1];
      let sad=0,n=0;
      for(let oy=-1;oy<=1;oy++)for(let ox=-1;ox<=1;ox++){
        let ax=Math.round(cx+ox),ay=Math.round(cy+oy);
        let bx2=Math.round(cx+dx+ox),by2=Math.round(cy+dy+oy);
        if(ax<0||ay<0||ax>=bw||ay>=bh||bx2<0||by2<0||bx2>=bw||by2>=bh)continue;
        let i1=(ay*bw+ax)*4,i2=(by2*bw+bx2)*4;
        sad+=Math.abs(a[i1]-b[i2])+Math.abs(a[i1+1]-b[i2+1])+Math.abs(a[i1+2]-b[i2+2]);
        n++;
      }
      if(n){
        // SAD media (por amostra valida): sem normalizar, candidatos
        // com menos amostras validas (bordas) venciam com SAD menor.
        let m=sad/n;
        if(m<best){best=m;bx=dx;by=dy}
      }
    }
    let o=(gy*gw+gx)*2;field[o]=bx;field[o+1]=by;
  }
  return {field,gw,gh,block};
}
function teMotionWarp(aCanvas,bCanvas,radius,alpha){
  let scale=Math.min(1,384/Math.max(aCanvas.width,aCanvas.height));
  let sw=Math.max(1,Math.round(aCanvas.width*scale)),sh=Math.max(1,Math.round(aCanvas.height*scale));
  let ac=seCanvas(sw,sh),bc=seCanvas(sw,sh);
  ac.getContext('2d').drawImage(aCanvas,0,0,sw,sh);
  bc.getContext('2d').drawImage(bCanvas,0,0,sw,sh);
  let ad=ac.getContext('2d').getImageData(0,0,sw,sh).data;
  let bd=bc.getContext('2d').getImageData(0,0,sw,sh).data;
  let fi=teMotionField(ad,bd,sw,sh,16,radius);
  let out=seCanvas(sw,sh),octx=out.getContext('2d');
  let img=octx.createImageData(sw,sh),od=img.data;
  let pa=new Float32Array(4),pb=new Float32Array(4);
  for(let y=0;y<sh;y++)for(let x=0;x<sw;x++){
    let gx=Math.min(fi.gw-1,Math.floor(x/fi.block)),gy=Math.min(fi.gh-1,Math.floor(y/fi.block));
    let o=(gy*fi.gw+gx)*2,dx=fi.field[o],dy=fi.field[o+1];
    teSample2(ad,sw,sh,x-alpha*dx,y-alpha*dy,pa,0);
    teSample2(bd,sw,sh,x+(1-alpha)*dx,y+(1-alpha)*dy,pb,0);
    let oi=(y*sw+x)*4;
    for(let k=0;k<4;k++)od[oi+k]=Math.round(pa[k]*(1-alpha)+pb[k]*alpha);
  }
  octx.putImageData(img,0,0);
  return out;
}
function teRetime(src,q,p,t,x,layer,method){
  let fps=window.projectFPS||30;
  let state=teGet(x,src,t);
  teStore(state,src,t,Math.floor(t*fps+.0001));
  let speed=Math.max(1,Math.min(800,Number(p.speed)||100));
  if(!state.retime)state.retime={s:t,last:t};
  let rt=state.retime,dt=t-rt.last;
  if(dt<0)dt=0;
  if(dt>0.25)rt.s=t;
  rt.s+=dt*speed/100;
  rt.last=t;
  let s=rt.s;
  if(s>=t-1e-6){q.drawImage(src,0,0);return}
  let best=null,next=null;
  for(let f of state.frames){
    if(f.t<=s+.015&&(!best||f.t>best.t))best=f;
    if(f.t>s&&(!next||f.t<next.t))next=f;
  }
  if(!best){q.drawImage(state.frames[0].canvas,0,0);return}
  if(method===0){q.drawImage(best.canvas,0,0);return}
  if(!next){q.drawImage(best.canvas,0,0);return}
  let alpha=seClamp((s-best.t)/Math.max(1e-6,next.t-best.t),0,1);
  if(method===1){
    q.drawImage(best.canvas,0,0);
    q.globalAlpha=alpha;
    q.drawImage(next.canvas,0,0);
    q.globalAlpha=1;
    return;
  }
  let radius=6+Math.round(seClamp(Number(p.motionSensitivity??50),0,100)/100*6);
  let warped=teMotionWarp(best.canvas,next.canvas,radius,alpha);
  q.drawImage(warped,0,0,src.width,src.height);
}
"""
RENDER_CORE_HOSTFX = r"""
// V20: expressoes de transform do AE (apos os hosts; o render passa a
// copia baseOf sem aeExpressions, entao nao ha dupla avaliacao —
// applyTransform le o valor estatico via apRawValue e aplica a
// expressao uma unica vez).
 try{if(typeof AeExpressions!=='undefined'&&AeExpressions&&l&&l.aeExpressions)AeExpressions.applyTransform(a,l,f)}catch(e){}
"""
AE_DATA_V20 = r"""  "Twixtor": {id:"twixtor", params:{Speed:{to:"speed"}, "Frame Interpolation":{to:"mode", options:{Nearest:0, "Frame Mix":1, "Motion Compensated":2}}, "Motion Sensitivity":{to:null, note:"o Twixtor base nao tem esse parametro (so o Pro)"}}, note:"Optical flow completo nao implementado — Quadros inteiros nao interpola; Mistura dissolve; Movimento estima vetores por blocos em <=384 px. Sem quadros futuros (historico de 30 quadros / 3 s). Ver GENESYS_V20.md §2."},
  "Twixtor Pro": {id:"twixtor-pro", params:{Speed:{to:"speed"}, "Frame Interpolation":{to:"mode", options:{Nearest:0, "Frame Mix":1, "Motion Compensated":2}}, "Motion Sensitivity":{to:"motionSensitivity"}}, note:"Sem separacao de objetos (foreground/background) nem exibicao de vetores do Pro. Ver GENESYS_V20.md §2."},
  "ADBE Timewarp": {id:"timewarp", params:{Speed:{to:"speed"}, Method:{to:"method", options:{"Whole Frames":0, "Frame Mix":1, "Pixel Motion":2}}}, note:"Sem quadros futuros (historico de 30 quadros / 3 s). Ver GENESYS_V20.md §2."},
  "MBL Looks": {id:"mblooks", params:null, note:"O .ffx do Looks guarda um blob de settings do plugin, nao decodificado pelo importador — o efeito entra com os padroes. As 39 ferramentas do Looks sao efeitos proprios (mblooks-*) e podem ser aplicadas em ordem na pilha. Ver GENESYS_V20.md §3."},
  "ZinkToolsAutoShader2": {id:"zt-autoshader-2", params:{"Normal Source":{to:"normalSource", options:{"Auto - Imported or Local":0, "Imported Only":1, "Generated Local":2}}, "Normal Map (optional)":{to:"normalMap", kind:"layer"}, "Normal Strength":{to:"normalStrength"}, "Flip Normal X":{to:"flipX"}, "Flip Normal Y":{to:"flipY"}, "Normal Cleanup px":{to:"normalCleanup"}, "Embedded Local Normal":{to:"embeddedLocal", note:"informacional — o mapa gerado nao e embutido no projeto (chunk HDZTLM nao implementado)"}, "AO Source":{to:"aoSource", options:{"Auto - Map or Generate":0, "Map Only":1, Generate:2}}, "AO Map (optional)":{to:"aoMap", kind:"layer"}, "Depth Source":{to:"depthSource", options:{"Auto - Map or Generate":0, "Map Only":1, Generate:2}}, "Depth Map (optional)":{to:"depthMap", kind:"layer"}, "Depth Height":{to:"depthHeight"}, "Invert Depth":{to:"invertDepth"}, "Map Smoothness %":{to:"mapSmoothness"}, "Plane Smooth px":{to:"planeSmooth"}, Softness:{to:"softness"}, "Ambient %":{to:"ambient"}, "Shadow Strength %":{to:"shadowStrength"}, "Shadow Floor %":{to:"shadowFloor"}, "Shadow Color":{to:"shadowColor"}, "Depth Shadow %":{to:"depthShadow"}, "Depth Shadows":{to:"depthShadows"}, "Light Model":{to:"lightModel", options:{Realistic:0, "Anime Cel":1}}, "Cel Shapes":{to:"celShapes", options:{Suave:0, Definido:1}, note:"as opcoes do popup nao estao nas strings da DLL — estimadas"}, Tones:{to:"tones", options:{"2 tones":0, "3 tones":1}}, Quality:{to:"quality", options:{Fast:0, Fine:1}, note:"as opcoes do popup nao estao confirmadas nas strings — estimadas"}, "Generation Quality":{to:"generationQuality", options:{"256 - Fast":0, "512 - Balanced":1, "1024 - Fine":2}}, View:{to:"view", options:{"Shaded Artwork":0, "Raw Normal":1, "Decoded Normal":2, "AO Contribution":3, Depth:4, "N dot L":5, "Depth Shadow":6, "Cel Mask":7, Lighting:8, "Generated AO":9, "Generated Depth":10}}}, note:"Reimplementacao a partir dos parametros extraidos da DLL (build 7). A matematica interna nao e publica: normal por Sobel da luminancia, AO por curvatura local, luz fixa superior-esquerda. Ver GENESYS_V20.md §6."},
  "ADBE Slider Control": {id:"ae-slider-control", params:{Slider:{to:"slider"}}},
  "ADBE Angle Control": {id:"ae-angle-control", params:{Angle:{to:"angle"}}},
  "ADBE Checkbox Control": {id:"ae-checkbox-control", params:{Checkbox:{to:"checked"}}},
  "ADBE Color Control": {id:"ae-color-control", params:{Color:{to:"color"}}},
  "ADBE Point Control": {id:"ae-point-control", params:{Point:{to:"point"}}},
  "ADBE Layer Control": {id:"ae-layer-control", params:{Layer:{to:"layer", kind:"layer"}}},
"""
AE_IMPORT_V20 = r"""        if(prm.expression){
          // V20: a expressão passa a ser avaliada pelo motor (ae-expressions.js).
          // Guardada no efeito; o valor estático importado acima vira o `value`.
          x.aeExpressions=x.aeExpressions||{};
          if(Array.isArray(m.to)){
            // componente de array (ex.: cor RGBA em 4 params): guarda em
            // todos os destinos; valueFor resolve o componente pelo mapa.
            for(let pid of m.to) x.aeExpressions[pid]=prm.expression;
          }else{
            x.aeExpressions[m.to]=prm.expression;
          }
          warnings.push('“'+(prm.name||'')+'” ('+(eff.displayName||eff.matchName)+'): expressão importada — avaliada pelo motor V20 (valor estático como base)');
        }
"""
AE_AEP_V20 = r"""    // Expressões: avaliadas pelo motor V20 (ae-expressions.js).
    // Transform: guarda em l.aeExpressions (o gancho hostFxTransform avalia
    // no render; o valor estático importado vira o `value`). Efeitos: o
    // importador já guardou em x.aeExpressions (ae-import.js).
    let exprs=[];
    let aeTransformName={position:'Position',scale:'Scale',rotation:'Rotation',opacity:'Opacity',anchorPoint:'Anchor Point',rotationX:'X Rotation',rotationY:'Y Rotation',rotationZ:'Z Rotation'};
    for(let [sk,slot] of Object.entries(al.transform||{})){
      if(slot&&slot.expression){
        let name=aeTransformName[sk]||sk;
        exprs.push(name);
        l.aeExpressions=l.aeExpressions||{};l.aeExpressions[name]=slot.expression;
      }
    }
    for(let e of (al.effects||[])) for(let prm of (e.params||[])){
      if(prm.expression) exprs.push((e.displayName||e.matchName)+':'+(prm.name||''));
    }
    for(let x of exprs){
      let w='Camada "'+al.name+'": expressão em "'+x+'" importada — avaliada pelo motor V20 (valor estático como base)';
      rec.warnings.push(w);
      report.expressions.push({layer:al.name,property:x});
    }
"""
API_V20 = r"""
  // V20: expressões do AE (ae-expressions.js).
  function aeRequireExpressions(){if(typeof AeExpressions==='undefined'||!AeExpressions)throw Error('Avaliador de expressões indisponível');return AeExpressions;}
  function aeEvalExpression(a){
    let AE=aeRequireExpressions();
    requireProject();
    if(typeof a.code!=='string'||!a.code.trim())throw Error('Expressão vazia');
    let opts={};
    if(a.frame!==undefined)opts.frame=number(a.frame,0,Math.ceil(projDur()*proj().fps));
    if(a.value!==undefined)opts.value=a.value;
    if(a.property!==undefined)opts.property=String(a.property);
    if(a.effect!==undefined)opts.effect=String(a.effect);
    if(a.layerId!==undefined){opts.layerId=a.layerId;layer(a.layerId);}
    return AE.evaluateExpression(a.code,opts);
  }
  function aeListExpressions(){
    let AE=aeRequireExpressions();
    requireProject();
    return {expressions:AE.listProjectExpressions(proj())};
  }
  function aeSetExpression(a){
    let AE=aeRequireExpressions();
    if(typeof a.code!=='string')throw Error('Expressão inválida');
    // valida por compilação (sem avaliar): erro de sintaxe falha aqui.
    // Código vazio apaga a expressão — não é erro de sintaxe.
    if(a.code.trim()) AE._compileExpr(a.code);
    let l=layer(a.layerId);
    pushUndo();
    if(a.effectId!==undefined&&a.effectId!==null){
      let i=number(a.effectId,0,(l.fxStack||[]).length-1);
      if(!Number.isInteger(i))throw Error('Índice inválido');
      let x=l.fxStack[i];
      if(!a.param||typeof a.param!=='string')throw Error('Parâmetro inválido');
      let d=gpuById.get(x.id);
      if(!(d?.params||[]).some(p=>p.id===a.param))throw Error('Parâmetro inexistente');
      x.aeExpressions=x.aeExpressions||{};
      if(a.code.trim())x.aeExpressions[a.param]=a.code;else delete x.aeExpressions[a.param];
    }else{
      let names=['Position','Scale','Rotation','X Rotation','Y Rotation','Opacity','Anchor Point','Source Text'];
      if(!names.includes(a.property))throw Error('Propriedade inválida');
      l.aeExpressions=l.aeExpressions||{};
      if(a.code.trim())l.aeExpressions[a.property]=a.code;else delete l.aeExpressions[a.property];
    }
    let state=refresh();
    return {ok:true,state};
  }
"""
HOST_V20 = r"""<script src="ae-extensions.js"></script>
<script src="ae-expressions.js"></script>
<script src="genesys-native-api.js"></script>
"""
KT_STATE_V20 = r"""// V20 — estado (diálogo "Expressões do AE")
var aeExpressionsOpen by remember{mutableStateOf(false)};var aeExpressions by remember{mutableStateOf<JSONArray?>(null)};
"""
KT_BUTTON_V20 = r"""                        Button(onClick={run{val r=client.rpc("ae.listExpressions") as JSONObject;aeExpressions=r.optJSONArray("expressions");aeExpressionsOpen=true}},modifier=Modifier.fillMaxWidth().padding(top=8.dp),enabled=!busy,colors=ButtonDefaults.buttonColors(containerColor=Am.Button,contentColor=Am.OnDark)){Text("Expressões do AE",fontSize=12.sp)}
"""
KT_MENU_V20 = r"""TextButton(onClick={dismiss();run{val r=client.rpc("ae.listExpressions") as JSONObject;aeExpressions=r.optJSONArray("expressions");aeExpressionsOpen=true}},enabled=ready&&!busy){Text("Expressões do AE")};
"""
KT_DIALOG_V20 = r"""    if(aeExpressionsOpen){AlertDialog(onDismissRequest={aeExpressionsOpen=false},title={Text("Expressões do AE")},text={Column(Modifier.verticalScroll(rememberScrollState())){
        Text("Expressões importadas do .ffx/.aep ou definidas por script, avaliadas pelo motor V20. O valor mostrado é o avaliado no quadro atual; se a expressão falhar, o erro aparece aqui e o valor estático continua valendo.",fontSize=13.sp)
        val list=aeExpressions?.objects()?:emptyList()
        if(list.isEmpty())Text("Nenhuma expressão no projeto.",fontSize=13.sp) else list.forEach{e->Column{
            Text(e.optString("layer")+" — "+e.optString("property"),fontSize=13.sp,fontWeight=FontWeight.SemiBold)
            Text(e.optString("expression"),fontSize=12.sp)
            val err=e.optString("error")
            if(err.isNotEmpty())Text("Erro: "+err,fontSize=12.sp,color=Am.Accent)
            else if(!e.isNull("value"))Text("Valor: "+e.opt("value").toString(),fontSize=12.sp)
        }}
    }},confirmButton={TextButton(onClick={aeExpressionsOpen=false}){Text("Fechar")}})}
"""
AE_EXPRESSIONS_JS = r"""/* Genesys V20 — avaliador de expressoes do After Effects + Controles de Expressao.
 *
 * MODULO NOVO. O motor ate a V19 guardava expressoes sem avaliar (ver
 * ae-import.js / ae-aep.js / ae-script.js: `expression` so era armazenada,
 * com aviso). Este modulo AVALIA as expressoes em tempo real, no render
 * (via o gancho em gpuValue / hostFxTransform no genesys-render-core.js)
 * e nas leituras por script (via o gancho em AP.value, instalado aqui).
 *
 * O que e avaliado:
 *  - Parametros de efeito com expressao (x.aeExpressions[pid], gravado
 *    pelo importador .ffx/.aep da V16/V17 — agora com valor real) e
 *    propriedades de transformacao (l.aeExpressions['Position'|'Scale'|
 *    'Rotation'|'Opacity'|'Anchor Point'|'X Rotation'|'Y Rotation']).
 *  - Expressoes escritas por script (.expression, API da V18) e pelo RPC
 *    ae.evalExpression / ae.setExpression.
 *
 * Linguagem: as expressoes do AE sao JavaScript (ExtendScript) com um
 * escopo proprio. O avaliador expoe esse escopo: time, frame (extra do
 * Genesys), value, thisLayer, thisComp, thisProperty, comp(name),
 * thisProject, index, Math e as funcoes wiggle, loopOut, loopIn, linear,
 * ease, easeIn, easeOut, clamp, seedRandom, random, posterizeTime,
 * timeToFrames, framesToTime. Referencias a outras propriedades/camadas
 * passam pelos proxies de camada/comp/propriedade (abaixo), que leem o
 * estado REAL do motor (AP, gpuValue, fxStack) — inclusive os Controles
 * de Expressao (Slider/Angle/Checkbox/Color/Point Control, efeitos da
 * V20): effect("Slider Control")("Slider") le o valor do controle.
 *
 * SANDBOX (honesto — mesmo modelo cooperativo da V18, ver GENESYS_V18.md
 * §3): a expressao roda numa funcao gerada por `new Function` cujos
 * parametros SOMBREAM os globais perigosos (window, document,
 * GenesysNativeApi, fetch, localStorage, Function, ...) com `undefined`,
 * em modo estrito. Isso BLOQUEIA o acesso por nome aos internos do
 * motor, a rede e ao armazenamento — mas NAO e uma fronteira de
 * seguranca contra um autor malicioso determinado (truques com
 * `({}).constructor` chegam ao construtor Function, como em qualquer
 * execucao de JS na mesma WebView sem iframe). Instale presets/scripts
 * somente de fontes confiaveis, como no After Effects.
 * Limites extras deste avaliador (porque ele roda POR QUADRO, POR
 * PARAMETRO): sem lacos (while/for/do sao rejeitados com erro claro —
 * use loopOut/loopIn); expressoes com no max. 10.000 caracteres; cache
 * de compilacao (max. 200); erros sao guardados por 2 s (para nao
 * inundar o render) e o valor estatico vale enquanto houver erro.
 * Diferencas documentadas em relacao ao AE (ver GENESYS_V20.md §3):
 *  - wiggle e deterministico (ruido com semente por tempo), nao um passeio
 *    aleatorio como no AE — o visual e equivalente para os usos comuns.
 *  - posterizeTime quantiza o tempo usado por wiggle/random/loopOut, mas
 *    NAO a variavel `time` (limitacao do escopo por parametros).
 *  - loopOut/loopIn usam as chaves do motor (paramKeys/AP.track).
 *  - comp(name) so encontra a comp ativa (o Genesys tem um projeto
 *    aberto por vez); footage/sourceText sao minimos.
 *  - Erros trazem a linha da expressao (melhor esforco, como na V18).
 *
 * Unidades: parametros de efeito usam as unidades do Genesys (as mesmas
 * do painel de efeitos); propriedades de transformacao usam as unidades
 * do AE (Position em pixels da comp, Scale em %, Rotation em graus,
 * Opacity em %) — a conversao para as unidades internas do motor
 * acontece nos ganchos (applyTransform/valueForField), como na API V18.
 * Dependencias opcionais (todas com guarda): AP (animation-core.js),
 * aeEffectMap (ae-data.js), gpuValue/gpuEase (genesys-render-core.js),
 * globais do espaco de trabalho (layers, proj, compSize, frame,
 * window.projectFPS). Sem elas, o modulo ainda avalia expressoes
 * autocontidas (time/value/wiggle/linear/...) em modo degradado.
 * Este arquivo NAO depende de DOM, fetch ou rede. */
(function(){
'use strict';
const EXPR_VERSION='20.0';
const EXPR_MAX_CHARS=10000;
const COMPILE_MAX=200;
const FAIL_TTL_MS=2000;
const MAX_DEPTH=8;

function isNum(v){return typeof v==='number'&&Number.isFinite(v);}
function clampN(v,a,b){return Math.max(a,Math.min(b,v));}
function unsup(what){return new Error('não suportado no Genesys: '+what);}

// ---------------------------------------------------------------- ruido deterministico (wiggle)
function hash1(n){
  let x=Math.imul(n|0,0x9e3779b1)^0x85ebca6b;
  x=Math.imul(x^(x>>>16),0x7feb352d);
  x=Math.imul(x^(x>>>15),0x846ca68b);
  return ((x^(x>>>16))>>>0)/4294967296;
}
function vnoise(x){
  let i=Math.floor(x), u=x-i;
  u=u*u*(3-2*u);
  return (hash1(i)*(1-u)+hash1(i+1)*u)*2-1;
}
function wiggleVal(t, freq, amp, oct, ampMult, seed){
  let total=0, norm=0, a=1;
  for(let o=0;o<oct;o++){
    total+=a*vnoise(t*freq*Math.pow(2,o)+seed+o*17.31);
    norm+=a; a*=ampMult;
  }
  return amp*(total/Math.max(1e-9,norm));
}

// ---------------------------------------------------------------- aritmetica de valores (numero ou array)
function mapVal(v, fn){
  if(Array.isArray(v)) return v.map(x=>fn(x));
  return fn(v);
}
function zipVal(a, b, fn){
  if(Array.isArray(a)&&Array.isArray(b)){
    if(a.length!==b.length) throw Error('Expressão: dimensões incompatíveis ('+a.length+' x '+b.length+')');
    return a.map((x,i)=>fn(x,b[i]));
  }
  if(Array.isArray(a)) return a.map(x=>fn(x,b));
  if(Array.isArray(b)) return b.map(y=>fn(a,y));
  return fn(a,b);
}
function addVal(a,b){return zipVal(a,b,(x,y)=>x+y);}
function subVal(a,b){return zipVal(a,b,(x,y)=>x-y);}
function scaleVal(a,s){return mapVal(a,x=>x*s);}
function lerpVal(a,b,t){return zipVal(a,b,(x,y)=>x+(y-x)*t);}

// ---------------------------------------------------------------- sandbox (mesmo modelo da V18)
const SCOPE_PARAMS=['time','frame','value','thisLayer','thisComp','thisProperty','comp','index','thisProject',
  'wiggle','loopOut','loopIn','linear','ease','easeIn','easeOut','clamp','seedRandom','random',
  'posterizeTime','timeToFrames','framesToTime',
  'Math','Number','String','Boolean','Array','parseFloat','parseInt','isNaN','isFinite','JSON',
  '__add','__sub','__mul','__div','__mod','__neg'];
const SHADOW_PARAMS=['app','$','File','Folder','alert','CSInterface','KeyframeEase','console',
  'window','document','self','top','parent','frames','globalThis','GenesysNativeApi',
  'fetch','XMLHttpRequest','WebSocket','Worker','localStorage','sessionStorage',
  'indexedDB','Function','navigator','location','history','crypto','setTimeout',
  'setInterval','setImmediate','queueMicrotask','requestAnimationFrame',
  'importScripts','Notification','openDatabase','webkitIndexedDB','caches'];
const COMPILE_CACHE=new Map();
const FAIL_CACHE=new Map(); // codigo -> {message, line, until}
const ERROR_LOG=[]; // ultimos erros (para ae.listExpressions); max 50

function recordFailure(code, e){
  let msg=String((e&&e.message)||e);
  let line=(e&&e.aeLine!==undefined)?e.aeLine:null;
  FAIL_CACHE.set(code,{message:msg,line,until:Date.now()+FAIL_TTL_MS});
  ERROR_LOG.unshift({code:String(code).slice(0,120),message:msg,line,at:Date.now()});
  if(ERROR_LOG.length>50) ERROR_LOG.length=50;
}
function failureFor(code){
  let f=FAIL_CACHE.get(code);
  if(!f) return null;
  if(Date.now()>f.until){FAIL_CACHE.delete(code);return null;}
  return f;
}

function stripStringsComments(code){
  let out='', i=0, n=code.length, state='code';
  while(i<n){
    let c=code[i], d=code[i+1];
    if(state==='code'){
      if(c==='/'&&d==='/'){state='line';i+=2;continue;}
      if(c==='/'&&d==='*'){state='block';i+=2;continue;}
      if(c==="'"){state='sq';i++;continue;}
      if(c==='"'){state='dq';i++;continue;}
      if(c==='`'){state='tq';i++;continue;}
      out+=c;i++;
    }else if(state==='line'){
      if(c==='\n'){state='code';out+='\n';}
      i++;
    }else if(state==='block'){
      if(c==='*'&&d==='/'){state='code';i+=2;continue;}
      i++;
    }else if(state==='sq'||state==='dq'){
      let q=state==='sq'?"'":'"';
      if(c==='\\'){i+=2;continue;}
      if(c===q) state='code';
      i++;
    }else if(state==='tq'){
      if(c==='\\'){i+=2;continue;}
      if(c==='`') state='code';
      i++;
    }
  }
  return out;
}
function autoClose(code){
  let stack=[], i=0, n=code.length, state='code';
  while(i<n){
    let c=code[i], d=code[i+1];
    if(state==='code'){
      if(c==='/'&&d==='/'){state='line';i+=2;continue;}
      if(c==='/'&&d==='*'){state='block';i+=2;continue;}
      if(c==="'"){state='sq';i++;continue;}
      if(c==='"'){state='dq';i++;continue;}
      if(c==='`'){state='tq';i++;continue;}
      if(c==='{'||c==='('||c==='['){stack.push(c);i++;continue;}
      if(c==='}'||c===')'||c===']'){
        let open={'}':'{',')':'(',']':'['}[c];
        if(stack.length&&stack[stack.length-1]===open) stack.pop();
        i++;continue;
      }
      i++;
    }else if(state==='line'){
      if(c==='\n') state='code';
      i++;
    }else if(state==='block'){
      if(c==='*'&&d==='/'){state='code';i+=2;continue;}
      i++;
    }else if(state==='sq'||state==='dq'){
      let q=state==='sq'?"'":'"';
      if(c==='\\'){i+=2;continue;}
      if(c===q) state='code';
      if(c==='\n'&&state==='sq') return null;
      i++;
    }else if(state==='tq'){
      if(c==='\\'){i+=2;continue;}
      if(c==='`') state='code';
      i++;
    }
  }
  if(state!=='code') return null;
  let close={'{':'}','(' :')','[':']'};
  return stack.reverse().map(o=>close[o]).join('');
}
function locateSyntaxError(source){
  let lines=String(source||'').split('\n');
  if(lines.length>2000) return null;
  for(let L=1;L<=lines.length;L++){
    let code=lines.slice(0,L).join('\n');
    let closers=autoClose(code);
    if(closers===null) return L;
    try{new Function('(function(){\n'+code+'\n'+closers+'\n})();');}
    catch(e){if(e instanceof SyntaxError) return L;}
  }
  return null;
}
function extractErrorLine(e, lineBase){
  let base=(typeof lineBase==='number')?lineBase:1;
  let stack=String((e&&e.stack)||'');
  let m=stack.match(/<anonymous>:(\d+):(\d+)/g);
  if(!m) return {line:null,column:null};
  for(let part of m){
    let mm=/<anonymous>:(\d+):(\d+)/.exec(part);
    let L=Number(mm[1]);
    if(L>base) return {line:L-base,column:Number(mm[2])};
  }
  return {line:null,column:null};
}
// ---------------------------------------------------------------- reescrita de aritmetica de arrays (vetores do AE)
// No AE, `value + [10, 0]` soma componente a componente (vetor). Em JS
// puro, `+` em arrays concatena strings ("960,54010,0"). Este reescritor
// (melhor esforco) transforma os operadores + - * / % e o menos unario
// em chamadas __add/__sub/__mul/__div/__mod/__neg, que operam
// componente a componente quando um dos lados e array (e como numero ou
// string nos outros casos). E um mini-analisador (tokenizador + Pratt):
// se ele nao conseguir analisar o codigo (sintaxe fora do subconjunto —
// try/switch/class, etc.), o codigo original e usado e a aritmetica de
// vetores nao vale nessa expressao (documentado em GENESYS_V20.md §3).
// Quebras de linha sao preservadas para as linhas de erro continuarem
// certas e para o ASI (return/throw) nao mudar de sentido.
function arrOp(a,b,fn){
  if(Array.isArray(a)&&Array.isArray(b)){
    if(a.length!==b.length) throw Error('Expressão: dimensões incompatíveis ('+a.length+' x '+b.length+')');
    return a.map((x,i)=>fn(x,b[i]));
  }
  if(Array.isArray(a)) return a.map(x=>fn(x,b));
  if(Array.isArray(b)) return b.map(y=>fn(a,y));
  return fn(a,b);
}
function unwrapVal(v){
  // Desembrulha um proxy de propriedade (param/transform) para o seu
  // `value` atual, para a aritmetica de vetores funcionar tambem quando
  // um lado e uma propriedade (ex.: effect("Ponto")("Ponto") * 2).
  // Objetos comuns devolvem a si mesmos em valueOf e passam intactos.
  if(v&&typeof v==='object'&&!Array.isArray(v)&&typeof v.valueOf==='function'){
    try{ let w=v.valueOf(); if(typeof w==='number'||Array.isArray(w)||typeof w==='string') return w; }catch(e){}
  }
  return v;
}
function __add(a,b){return arrOp(unwrapVal(a),unwrapVal(b),(x,y)=>x+y);}
function __sub(a,b){return arrOp(unwrapVal(a),unwrapVal(b),(x,y)=>x-y);}
function __mul(a,b){return arrOp(unwrapVal(a),unwrapVal(b),(x,y)=>x*y);}
function __div(a,b){return arrOp(unwrapVal(a),unwrapVal(b),(x,y)=>x/y);}
function __mod(a,b){return arrOp(unwrapVal(a),unwrapVal(b),(x,y)=>x%y);}
function __neg(a){a=unwrapVal(a);return Array.isArray(a)?a.map(x=>-x):-a;}
function exprTokenize(code){
  let toks=[], i=0, n=code.length, prev=null, nl=false;
  function push(t){ t.nl=nl; nl=false; toks.push(t); if(t.kind!=='nl') prev=t; }
  while(i<n){
    let c=code[i], d=code[i+1];
    if(c===' '||c==='\t'||c==='\r'){ i++; continue; }
    if(c==='\n'){ nl=true; i++; continue; }
    if(c==='/'&&d==='/'){ let j=code.indexOf('\n',i); if(j<0)j=n; i=j; continue; }
    if(c==='/'&&d==='*'){ let j=code.indexOf('*/',i+2); if(j<0) throw Error('Comentário sem fechar'); i=j+2; continue; }
    if(c==="'"||c==='"'){
      let j=i+1;
      while(j<n){ if(code[j]==='\\'){j+=2;continue;} if(code[j]===c)break; if(code[j]==='\n')throw Error('String sem fechar'); j++; }
      if(j>=n) throw Error('String sem fechar');
      push({kind:'str', text:code.slice(i,j+1)}); i=j+1; continue;
    }
    if(c==='`'){
      let j=i+1, depth=0;
      while(j<n){
        if(code[j]==='\\'){j+=2;continue;}
        if(code[j]==='`'&&depth===0)break;
        if(code[j]==='$'&&code[j+1]==='{')depth++;
        else if(code[j]==='}'&&depth>0)depth--;
        j++;
      }
      if(j>=n) throw Error('Template sem fechar');
      push({kind:'str', text:code.slice(i,j+1)}); i=j+1; continue;
    }
    if(/[0-9]/.test(c)||(c==='.'&&/[0-9]/.test(d||''))){
      let m=/^(?:0[xX][0-9a-fA-F]+|0[bB][01]+|0[oO][0-7]+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)/.exec(code.slice(i));
      push({kind:'num', text:m[0]}); i+=m[0].length; continue;
    }
    if(c==='/'&&!(prev&&(prev.kind==='num'||prev.kind==='str'||prev.kind==='id'||prev.text===')'||prev.text===']'||prev.text==='}'||prev.text==='++'||prev.text==='--'))){
      let j=i+1, inClass=false;
      while(j<n){
        if(code[j]==='\\'){j+=2;continue;}
        if(code[j]==='[')inClass=true;
        if(code[j]===']')inClass=false;
        if(code[j]==='/'&&!inClass)break;
        if(code[j]==='\n')break;
        j++;
      }
      if(j>=n||code[j]!=='/') throw Error('Regex sem fechar');
      let k=j+1;
      while(k<n&&/[a-z]/i.test(code[k]))k++;
      push({kind:'regex', text:code.slice(i,k)}); i=k; continue;
    }
    if(/[A-Za-z_$]/.test(c)){
      let m=/^[A-Za-z_$][A-Za-z0-9_$]*/.exec(code.slice(i));
      push({kind:'id', text:m[0]}); i+=m[0].length; continue;
    }
    let ops=['**=','<<=','>>=','>>>=','...','===','!==','>>>','**','<<','>>','<=','>=','==','!=','&&','||','??','?.','=>','+=','-=','*=','/=','%=','&=','|=','^=','++','--','+','-','*','/','%','<','>','=','!','~','&','|','^','?',':','.',',',';','(',')','[',']','{','}'];
    let matched=false;
    for(let op of ops){
      if(code.startsWith(op,i)){
        if(op==='?.'&&/[0-9]/.test(code[i+2]||'')) continue;
        push({kind:'op', text:op}); i+=op.length; matched=true; break;
      }
    }
    if(matched) continue;
    throw Error('Caractere inesperado: '+c);
  }
  push({kind:'eof', text:''});
  return toks;
}
function rewriteExpr(code){
  let toks=exprTokenize(code);
  let pos=0;
  function peek(k){ return toks[Math.min(pos+(k||0),toks.length-1)]; }
  function next(){ return toks[pos++]; }
  function isOp(t){ return peek().kind==='op'&&peek().text===t; }
  function eatOp(t){ if(isOp(t)){ pos++; return true; } return false; }
  function expectOp(t){ if(!eatOp(t)) throw Error('Esperado "'+t+'"'); }
  // Emite tokens: cada token emitido carrega a flag nl (quebra antes dele).
  let out=[];
  function emit(text, nl){ out.push({text, nl:!!nl}); }
  function emitTok(t){ emit(t.text, t.nl); }
  function parseProgram(){
    while(peek().kind!=='eof') parseStatement();
  }
  function parseStatement(){
    let t=peek();
    if(t.kind==='op'&&t.text===';'){ emitTok(next()); return; }
    if(t.kind==='op'&&t.text==='{'){ parseBlock(); return; }
    if(t.kind==='id'&&(t.text==='var'||t.text==='let'||t.text==='const')){
      emitTok(next());
      parseVarList();
      if(isOp(';')) emitTok(next());
      return;
    }
    if(t.kind==='id'&&t.text==='function'){
      emitTok(next());
      if(peek().kind==='id') emitTok(next());
      parseParams();
      parseBlock();
      return;
    }
    if(t.kind==='id'&&t.text==='return'){
      emitTok(next());
      if(peek().kind!=='eof'&&!(peek().kind==='op'&&peek().text===';')&&!peek().nl){
        parseExpr(0);
      }
      if(isOp(';')) emitTok(next());
      return;
    }
    if(t.kind==='id'&&t.text==='throw'){
      emitTok(next());
      if(!peek().nl) parseExpr(0);
      if(isOp(';')) emitTok(next());
      return;
    }
    if(t.kind==='id'&&t.text==='if'){
      emitTok(next());
      expectOp('('); emit('(', false);
      parseExpr(0);
      expectOp(')'); emit(')', false);
      parseStatement();
      if(peek().kind==='id'&&peek().text==='else'){ emitTok(next()); parseStatement(); }
      return;
    }
    if(t.kind==='id'&&(t.text==='for'||t.text==='while'||t.text==='do'||t.text==='switch'||t.text==='try'||t.text==='class'||t.text==='break'||t.text==='continue')){
      throw Error('Instrução "'+t.text+'" fora do subconjunto do reescritor');
    }
    parseExpr(0);
    if(isOp(';')) emitTok(next());
  }
  function parseBlock(){
    expectOp('{'); emit('{', false);
    while(!(peek().kind==='op'&&peek().text==='}')&&peek().kind!=='eof') parseStatement();
    expectOp('}'); emit('}', false);
  }
  function parseVarList(){
    for(;;){
      if(peek().kind!=='id') throw Error('Esperado nome de variável');
      emitTok(next());
      if(eatOp('=')){ emit('=', false); parseExpr(0); }
      if(!eatOp(',')) break;
      emit(',', false);
    }
  }
  function parseParams(){
    expectOp('('); emit('(', false);
    let depth=1;
    while(depth>0){
      let t=next();
      if(t.kind==='eof') throw Error('Parâmetros sem fechar');
      if(t.kind==='op'&&t.text==='(') depth++;
      if(t.kind==='op'&&t.text===')') depth--;
      if(depth>0) emitTok(t);
    }
    emit(')', false);
  }
  const BINPREC={'||':1,'&&':2,'??':2,'|':3,'^':4,'&':5,'==':6,'!=':6,'===':6,'!==':6,'<':7,'>':7,'<=':7,'>=':7,'instanceof':7,'in':7,'<<':8,'>>':8,'>>>':8,'+':9,'-':9,'*':10,'/':10,'%':10,'**':11};
  const ARITH={'+':'__add','-':'__sub','*':'__mul','/':'__div','%':'__mod'};
  const COMPOUND={'+=':'__add','-=':'__sub','*=':'__mul','/=':'__div','%=':'__mod'};
  function parseExpr(minPrec){
    // `start` marca onde comeca a expressao atual em `out`: depois de
    // cada operacao, a expressao passa a comecar ali (para a proxima
    // reescrita pegar o operando inteiro, inclusive ternarios).
    let start=out.length;
    parseUnary();
    for(;;){
      let t=peek();
      if(t.kind==='op'&&t.text==='?'){
        next(); emit('?', false);
        parseExpr(0);
        expectOp(':'); emit(':', false);
        parseExpr(0);
        continue;
      }
      if(t.kind==='op'&&(t.text==='='||COMPOUND[t.text]||t.text==='**='||t.text==='&='||t.text==='|='||t.text==='^='||t.text==='<<='||t.text==='>>='||t.text==='>>>=')){
        let op=next().text;
        if(COMPOUND[op]){
          // x += e  ->  x = __add(x, e)  (o lado esquerdo e reemitido)
          let lhs=out.splice(start);
          let exprStart=out.length;
          for(let tok of lhs) emit(tok.text, tok.nl);
          emit('=', false);
          emit(COMPOUND[op]+'(', false);
          for(let tok of lhs) emit(tok.text, tok.nl);
          emit(',', false);
          parseExpr(0);
          emit(')', false);
          start=exprStart;
        }else{
          emit(op, false);
          parseExpr(0);
        }
        continue;
      }
      let prec=(t.kind==='op'&&BINPREC[t.text]!==undefined)?BINPREC[t.text]:
               (t.kind==='id'&&(t.text==='instanceof'||t.text==='in'))?7:-1;
      if(prec<minPrec||prec<0) break;
      let op=next().text;
      let isRight=(op==='**');
      if(ARITH[op]){
        let lhs=out.splice(start);
        let callStart=out.length;
        emit(ARITH[op]+'(', false);
        for(let tok of lhs) emit(tok.text, tok.nl);
        emit(',', false);
        parseExpr(isRight?prec:prec+1);
        emit(')', false);
        start=callStart;
      }else{
        emit(op, false);
        parseExpr(isRight?prec:prec+1);
      }
    }
  }
  function parseUnary(){
    let t=peek();
    if(t.kind==='op'&&(t.text==='!'||t.text==='~'||t.text==='+')){
      emitTok(next());
      parseUnary();
      return;
    }
    if(t.kind==='op'&&t.text==='-'){
      next();
      emit('__neg(', false);
      parseUnary();
      emit(')', false);
      return;
    }
    if(t.kind==='id'&&(t.text==='typeof'||t.text==='void'||t.text==='delete')){
      emitTok(next());
      parseUnary();
      return;
    }
    if(t.kind==='op'&&(t.text==='++'||t.text==='--')){
      emitTok(next());
      parseUnary();
      return;
    }
    parsePostfix();
    // ++/-- pos-fixo (só se não houver quebra de linha antes)
    while(peek().kind==='op'&&(peek().text==='++'||peek().text==='--')&&!peek().nl){
      emitTok(next());
    }
  }
  function parsePostfix(){
    parsePrimary();
    for(;;){
      let t=peek();
      if(t.kind==='op'&&t.text==='.'){ emitTok(next()); if(peek().kind==='id') emitTok(next()); else throw Error('Esperado nome após "."'); continue; }
      if(t.kind==='op'&&t.text==='?.'){
        emitTok(next());
        if(isOp('(')){ emitTok(next()); parseArgs(); expectOp(')'); emit(')', false); continue; }
        if(isOp('[')){ emitTok(next()); parseExpr(0); expectOp(']'); emit(']', false); continue; }
        if(peek().kind==='id'){ emitTok(next()); continue; }
        throw Error('Esperado membro após "?"');
      }
      if(t.kind==='op'&&t.text==='('){ emitTok(next()); parseArgs(); expectOp(')'); emit(')', false); continue; }
      if(t.kind==='op'&&t.text==='['){ emitTok(next()); parseExpr(0); expectOp(']'); emit(']', false); continue; }
      break;
    }
  }
  function parseArgs(){
    if(isOp(')')) return;
    for(;;){
      if(isOp('...')) emitTok(next());
      parseExpr(0);
      if(!eatOp(',')) break;
      emit(',', false);
    }
  }
  function parsePrimary(){
    let t=peek();
    if(t.kind==='num'||t.kind==='str'||t.kind==='regex'){ emitTok(next()); return; }
    if(t.kind==='id'){
      // arrow de um parametro: x => ...
      if(peek(1).kind==='op'&&peek(1).text==='=>'){
        emitTok(next()); emitTok(next());
        if(isOp('{')) parseBlock(); else parseExpr(0);
        return;
      }
      // new X(...)
      if(t.text==='new'){
        emitTok(next());
        parsePrimary();
        return;
      }
      emitTok(next());
      return;
    }
    if(t.kind==='op'&&t.text==='('){
      // arrow com params: (a, b) => ...
      let save=pos, saveOut=out.length;
      try{
        next();
        let depth=1, ok=true;
        while(depth>0){
          let tk=next();
          if(tk.kind==='eof'){ ok=false; break; }
          if(tk.kind==='op'&&tk.text==='(') depth++;
          if(tk.kind==='op'&&tk.text===')') depth--;
        }
        if(ok&&isOp('=>')){
          // reemite os params como foram (sem reescrita dentro deles)
          let inner=toks.slice(save+1,pos-1);
          emit('(', false);
          for(let tk of inner) emit(tk.text, tk.nl);
          emit(')', false);
          emitTok(next()); // =>
          if(isOp('{')) parseBlock(); else parseExpr(0);
          return;
        }
      }catch(e){ /* cai para o grupo abaixo */ }
      pos=save; out.length=saveOut;
      emit('(', false); next();
      parseExpr(0);
      expectOp(')'); emit(')', false);
      return;
    }
    if(t.kind==='op'&&t.text==='['){
      emit('[', false); next();
      if(!isOp(']')){
        for(;;){
          if(isOp('...')) emitTok(next());
          parseExpr(0);
          if(!eatOp(',')) break;
          emit(',', false);
        }
      }
      expectOp(']'); emit(']', false);
      return;
    }
    if(t.kind==='op'&&t.text==='{'){
      emit('{', false); next();
      if(!isOp('}')){
        for(;;){
          if(isOp('...')){ emitTok(next()); parseExpr(0); }
          else{
            // chave: id, string, numero ou [expr]
            if(isOp('[')){ emit('[', false); parseExpr(0); expectOp(']'); emit(']', false); }
            else emitTok(next());
            if(eatOp(':')){ emit(':', false); parseExpr(0); }
            else if(isOp('(')){
              // método abreviado {f(){...}}
              emit('(', false); parseArgs(); expectOp(')'); emit(')', false);
              parseBlock();
            }
          }
          if(!eatOp(',')) break;
          emit(',', false);
        }
      }
      expectOp('}'); emit('}', false);
      return;
    }
    throw Error('Expressão inesperada: '+(t.text||t.kind));
  }
  parseProgram();
  // Reconstrói: quebra de linha original antes do token, espaco simples
  // entre os demais (o JS aceita espaco entre quaisquer tokens).
  let s='', first=true;
  for(let o of out){
    if(!first){
      if(o.nl) s+='\n';
      else s+=' ';
    }
    s+=o.text;
    first=false;
  }
  return s;
}
function compileExpr(code){
  let hit=COMPILE_CACHE.get(code);
  if(hit) return hit;
  let stripped=stripStringsComments(code);
  if(/\b(while|for|do)\b/.test(stripped))
    throw Error('Expressão: laços (while/for/do) não são suportados — use loopOut/loopIn');
  // Reescrita de aritmetica de vetores (melhor esforco): se falhar, o
  // codigo original e usado.
  let rewritten=code;
  try{ rewritten=rewriteExpr(code); }catch(e){ rewritten=code; }
  let fn;
  try{
    fn=new Function(...SCOPE_PARAMS, ...SHADOW_PARAMS,
      '"use strict";\nreturn ('+rewritten+'\n);');
  }catch(e){
    if(e instanceof SyntaxError){
      // Forma com varias instrucoes (ex.: "seedRandom(7); random()"):
      // a ultima instrucao e o valor da expressao, como no AE.
      fn=compileStatements(rewritten);
      if(!fn){
        // Codigo valido como instrucoes mas sem valor final (ex.: `if`
        // sem chaves como ultima instrucao): erro claro em vez de
        // "Unexpected token".
        let asStmts=true;
        try{
          new Function(...SCOPE_PARAMS, ...SHADOW_PARAMS, '"use strict";\n'+code+'\n');
        }catch(e2){ asStmts=false; }
        if(asStmts)
          throw new SyntaxError('Expressão: a última instrução precisa ser um valor — use o operador ?: no lugar de if/else sem chaves, ou termine a expressão com um valor');
        let line=locateSyntaxError(code);
        let err=new SyntaxError(e.message+(line?' (linha '+line+')':''));
        err.aeLine=line; err.aeColumn=null;
        throw err;
      }
    }else throw e;
  }
  let rec={fn};
  if(COMPILE_CACHE.size>=COMPILE_MAX){
    let k0=COMPILE_CACHE.keys().next().value;
    COMPILE_CACHE.delete(k0);
  }
  COMPILE_CACHE.set(code,rec);
  return rec;
}
// Divide o codigo em instrucoes de nivel superior (respeitando strings,
// comentarios e parens) e compila "resto; return (ultima);". Devolve null
// se nao houver varias instrucoes ou se a forma tambem nao compilar.
function compileStatements(code){
  let stripped=stripStringsComments(code);
  let parts=[], depth=0, start=0;
  for(let i=0;i<stripped.length;i++){
    let ch=stripped[i];
    if(ch==='('||ch==='['||ch==='{') depth++;
    else if(ch===')'||ch===']'||ch==='}') depth--;
    else if(ch===';'&&depth===0){ parts.push(code.slice(start,i)); start=i+1; }
  }
  parts.push(code.slice(start));
  let segs=parts.map(s=>s.trim()).filter(s=>s.length>0);
  if(segs.length<1) return null;
  let last=segs[segs.length-1], rest=segs.slice(0,-1).join(';\n');
  try{
    return new Function(...SCOPE_PARAMS, ...SHADOW_PARAMS,
      '"use strict";\n'+rest+';\nreturn ('+last+'\n);');
  }catch(e){
    return null;
  }
}

// ---------------------------------------------------------------- contexto (globais do espaco de trabalho, com guardas)
function currentFrame(){
  try{ if(typeof frame==='number'&&Number.isFinite(frame)) return Math.round(frame); }catch(e){}
  return 0;
}
function activeProject(){
  try{ if(typeof proj==='function'){ let p=proj(); if(p) return p; } }catch(e){}
  return null;
}
function allLayers(){
  try{ if(Array.isArray(layers)) return layers; }catch(e){}
  let p=activeProject();
  return (p&&Array.isArray(p.layers))?p.layers:[];
}
function compSizeOf(p){
  try{
    if(p&&typeof compSize==='function'){
      let s=compSize(p.ratio,p.res);
      if(Array.isArray(s)&&s.length===2) return [Number(s[0])||1,Number(s[1])||1];
    }
  }catch(e){}
  return [1,1];
}
function projectFps(p){
  if(p&&Number.isFinite(Number(p.fps))) return clampN(Math.round(Number(p.fps)),1,120);
  try{ if(typeof window!=='undefined'&&Number.isFinite(Number(window.projectFPS))) return clampN(Math.round(Number(window.projectFPS)),1,120); }catch(e){}
  return 30;
}
function buildRenderCtx(layer, frame){
  let p=activeProject();
  let fps=projectFps(p);
  let wh=compSizeOf(p);
  return {frame:Math.round(frame===undefined?currentFrame():frame), fps,
          time:Math.round(frame===undefined?currentFrame():frame)/fps,
          project:p, layer:layer||null, compW:wh[0], compH:wh[1],
          depth:0, seen:new Set(), posterizeFps:0, randomSeed:0,
          value:undefined, propertyName:'', propKeys:null, propValueAt:null, propIndex:null};
}
function qtime(ctx){
  if(ctx.posterizeFps>0) return Math.floor(ctx.time*ctx.posterizeFps)/ctx.posterizeFps;
  return ctx.time;
}

// ---------------------------------------------------------------- leitura de valores (sem expressao — a base)
function easeKey(u, e){
  if(!e||e==='linear') return u;
  if(e==='hold') return u>=1?1:0;
  if(e==='step') return Math.floor(u*4)/4;
  if(e==='elastic') return u<=0?0:u>=1?1:Math.pow(2,-10*u)*Math.sin((u*10-.75)*(2*Math.PI/3))+1;
  if(e==='bounce'){
    let n1=7.5625,d1=2.75;
    if(u<1/d1)return n1*u*u; if(u<2/d1)return n1*(u-=1.5/d1)*u+.75;
    if(u<2.5/d1)return n1*(u-=2.25/d1)*u+.9375; return n1*(u-=2.625/d1)*u+.984375;
  }
  if(typeof e==='string'&&e.indexOf('cubicBezier ')===0){
    try{
      if(typeof gpuEase==='function') return gpuEase(u,e);
    }catch(err){}
    let c=e.split(' ').slice(1).map(Number);
    if(c.length===4&&c.every(Number.isFinite)){
      // aproximacao: resolve a curva pelo x (5 iteracoes, como no harness V18)
      let x=u;
      for(let i=0;i<5;i++) x=3*(1-x)*(1-x)*x*c[0]+3*(1-x)*x*x*c[2]+x*x*x;
      return x;
    }
  }
  return u;
}
function paramValueAt(x, def, f){
  // Valor estatico/chaves de um parametro de efeito no quadro f (unidades
  // do Genesys). Usa o gpuValue ORIGINAL (sem o wrapper de expressoes da
  // V20): o wrapper avaliaria a expressao do proprio parametro e quem le
  // (proxy, loopOut, evaluateExpression) aplicaria a expressao DE NOVO
  // sobre o valor ja avaliado. Sem gpuValueOriginal (modo degradado),
  // usa o gpuValue global; senao, interpola localmente (linear/hold/step).
  try{
    if(typeof gpuValueOriginal==='function') return gpuValueOriginal(x,def,f);
    if(typeof gpuValue==='function') return gpuValue(x,def,f);
  }catch(e){}
  let v=(x.params&&x.params[def.id]!==undefined)?x.params[def.id]:def.value;
  let ks=(x.paramKeys&&x.paramKeys[def.id])||[];
  if(!ks.length) return v;
  if(f<=ks[0].f) return ks[0].v;
  if(f>=ks[ks.length-1].f) return ks[ks.length-1].v;
  let i=ks.findIndex(k=>k.f>=f), a=ks[i-1], b=ks[i], t=(f-a.f)/(b.f-a.f);
  if(def.type==='bool'||def.tag==='selector') return a.v;
  let u=easeKey(t,a.e);
  let mix=(p,q)=>def.type==='int'?Math.round(p+(q-p)*u):p+(q-p)*u;
  return Array.isArray(a.v)?a.v.map((vv,j)=>mix(vv,b.v[j])):mix(a.v,b.v);
}
function paramKeysOf(x, pid){
  let ks=(x.paramKeys&&x.paramKeys[pid])||[];
  return ks.map(k=>({f:k.f, v:k.v})).sort((a,b)=>a.f-b.f);
}

// Conversao campo AP <-> unidades do AE (mesma tabela da API V18).
const FIELD_AE={
  x:{name:'Position',i:0}, y:{name:'Position',i:1}, z:{name:'Position',i:2},
  s:{name:'Scale',i:0}, sx:{name:'Scale',i:0}, sy:{name:'Scale',i:1},
  rz:{name:'Rotation',i:0}, rx:{name:'X Rotation',i:0}, ry:{name:'Y Rotation',i:0},
  opacity:{name:'Opacity',i:0}, ax:{name:'Anchor Point',i:0}, ay:{name:'Anchor Point',i:1}
};
const PROP_FIELDS={
  'Position':['x','y','z'], 'Scale':['s'], 'Rotation':['rz'],
  'X Rotation':['rx'], 'Y Rotation':['ry'], 'Opacity':['opacity'],
  'Anchor Point':['ax','ay']
};
function fieldToAe(field, v, ctx){
  if(field==='x'||field==='ax') return v*(ctx.compW||1);
  if(field==='y'||field==='ay') return v*(ctx.compH||1);
  if(field==='z') return v*(ctx.compW||1)/20;
  if(field==='s'||field==='sx'||field==='sy') return v*100;
  if(field==='opacity') return v*100;
  return v;
}
function aeToField(field, v, ctx){
  if(field==='x'||field==='ax') return v/(ctx.compW||1);
  if(field==='y'||field==='ay') return v/(ctx.compH||1);
  if(field==='z') return v*20/(ctx.compW||1);
  if(field==='s'||field==='sx'||field==='sy') return v/100;
  if(field==='opacity') return v/100;
  return v;
}
// Le o valor ESTATICO de um campo do AP, contornando o gancho de
// expressoes em AP.value (sem isso, transformValueAt devolveria o valor
// ja avaliado e applyTransform aplicaria a expressao duas vezes).
function mappedLayer(l){
  // Mesma correspondencia de baseOf() + own() (genesys-bridge.js e
  // genesys-workspace.js): o AP le os campos canonicos (s, rz em graus,
  // opacity), mas a camada guarda scale, rot (radianos) e alpha. Sem
  // este mapeamento, Opacity leria sempre o padrao 100% e Scale/Rotation
  // leriam campos inexistentes.
  let m=Object.assign({}, l||{});
  if(l.scale!==undefined) m.s=l.scale;
  if(l.rot!==undefined) m.rz=l.rot*180/Math.PI;
  if(l.alpha!==undefined) m.opacity=l.alpha;
  if(m.z===undefined) m.z=l.z||0;
  if(m.rx===undefined) m.rx=l.rx||0;
  if(m.ry===undefined) m.ry=l.ry||0;
  if(m.sx===undefined) m.sx=(l.sx===undefined)?1:l.sx;
  if(m.sy===undefined) m.sy=(l.sy===undefined)?1:l.sy;
  if(m.sz===undefined) m.sz=(l.sz===undefined)?1:l.sz;
  if(m.ax===undefined) m.ax=l.ax||0;
  if(m.ay===undefined) m.ay=l.ay||0;
  if(m.az===undefined) m.az=l.az||0;
  if(!m.keys) m.keys=l.keys||[];
  return m;
}
function apRawValue(l, k, f){
  let m=mappedLayer(l);
  try{
    if(typeof AP!=='undefined'&&AP){
      if(typeof AP.value==='function'&&AP.value.__aeExprOriginal) return AP.value.__aeExprOriginal(m,k,f);
      if(typeof AP.value==='function') return AP.value(m,k,f);
    }
  }catch(e){}
  return (m&&m[k]!==undefined)?m[k]:0;
}
function transformValueAt(layer, name, f, ctx){
  let fields=PROP_FIELDS[name];
  if(!fields) throw Error('Propriedade de transform desconhecida: "'+name+'"');
  let vals=fields.map(fd=>{
    let eng;
    try{
      eng=apRawValue(layer,fd,f);
    }catch(e){ eng=(layer[fd]!==undefined)?layer[fd]:0; }
    return fieldToAe(fd,eng,ctx);
  });
  // Position com Z so quando ha Z; Scale devolve [x,y]; resto escalar.
  if(name==='Position'){
    let hasZ=false;
    try{ hasZ=(typeof AP!=='undefined'&&AP&&AP.track(layer,'z').length>0)||(layer.z||0)!==0; }catch(e){}
    return hasZ?vals:[vals[0],vals[1]];
  }
  if(name==='Scale'){
    let sx=vals[0];
    let sy=vals[0];
    try{
      if(typeof AP!=='undefined'&&AP){
        let ey=apRawValue(layer,'sy',f);
        sy=fieldToAe('sy',ey,ctx);
        if(!AP.track(layer,'sy').length&&!AP.track(layer,'sx').length) sy=sx;
      }
    }catch(e){}
    return [sx,sy];
  }
  return vals[0];
}
function transformKeys(layer, name){
  let fields=PROP_FIELDS[name];
  if(!fields) return [];
  let frames=new Set();
  try{
    if(typeof AP!=='undefined'&&AP){
      for(let fd of fields) for(let k of AP.track(layer,fd)) frames.add(k.frame);
    }
  }catch(e){}
  let fs=[...frames].sort((a,b)=>a-b);
  // valor por chave: usa o ctx do chamador via closure em buildPropCtx
  return fs.map(f=>({f, v:null}));
}

// ---------------------------------------------------------------- proxies (camada / comp / propriedade / efeito)
function findFxEntry(layer, name){
  if(!layer||!Array.isArray(layer.fxStack)) return null;
  let n=String(name||'').trim();
  if(!n) return null;
  let map=(typeof aeEffectMap!=='undefined')?aeEffectMap:{};
  let entry=map[n];
  let id=entry?entry.id:null;
  let x=null;
  if(id) x=layer.fxStack.find(e=>e.id===id);
  if(!x) x=layer.fxStack.find(e=>e.id===n);
  if(!x){
    try{
      if(typeof gpuById!=='undefined'&&gpuById){
        let byName=layer.fxStack.find(e=>{let d=gpuById.get(e.id);return d&&String(d.name||'').toLowerCase()===n.toLowerCase();});
        if(byName) x=byName;
      }
    }catch(e){}
  }
  if(!x) return null;
  let def=null;
  try{ if(typeof gpuById!=='undefined'&&gpuById) def=gpuById.get(x.id)||null; }catch(e){}
  return {x, def, matchName:Object.keys(map).find(k=>map[k].id===x.id)||x.id};
}
function fxParamConv(entry, def){
  // Conversao AE -> Genesys do mapa ae-data.js (para devolver o valor da
  // expressao em unidades do AE, como a API V18). Sem mapa: identidade.
  if(!entry||!entry.params) return {scale:1, offset:0, options:null};
  let m=null;
  for(let k of Object.keys(entry.params)){
    let cand=entry.params[k];
    if(cand&&cand.to===def.id){ m=cand; break; }
    if(cand&&Array.isArray(cand.to)&&cand.to.indexOf(def.id)>=0){ m=cand; break; }
  }
  if(!m) return {scale:1, offset:0, options:null};
  return {scale:(m.scale===undefined?1:m.scale), offset:(m.offset||0), options:m.options||null};
}
function toAeFx(eng, conv){
  if(!isNum(eng)) return eng;
  return (eng-(conv.offset||0))/(conv.scale||1);
}
function addValueSemantics(proxy){
  // No AE, usar uma propriedade em aritmetica usa o seu `value`
  // (ex.: effect("Slider")("Slider") * 2, ou ("Cor")[0]). Em JS isso
  // exige valueOf (coercao numerica) e getters de indice, pois o valor
  // pode mudar por quadro (chaves/expressoes). `name` continua sendo o
  // nome da propriedade (semantica do AE); a camada de um Layer Control
  // esta em `.value`.
  Object.defineProperty(proxy,'valueOf',{value:function(){ return proxy.value; },configurable:true});
  Object.defineProperty(proxy,'toString',{value:function(){ let v=proxy.value; return (v===null||v===undefined)?String(v):(Array.isArray(v)?v.join(','):String(v)); },configurable:true});
  for(let i=0;i<4;i++){
    Object.defineProperty(proxy,String(i),{get:(function(j){return function(){ let v=proxy.value; return Array.isArray(v)?v[j]:undefined; };})(i),configurable:true,enumerable:true});
  }
  Object.defineProperty(proxy,'length',{get:function(){ let v=proxy.value; return Array.isArray(v)?v.length:0; },configurable:true});
  return proxy;
}
function makeParamProxy(layer, found, def, ctx){
  let x=found.x;
  let conv=fxParamConv(found.matchName?(typeof aeEffectMap!=='undefined'?aeEffectMap[found.matchName]:null):null, def);
  function valueAt(f){
    return toAeFx(paramValueAt(x,def,f), conv);
  }
  function keys(){
    return paramKeysOf(x,def.id).map(k=>({f:k.f, v:toAeFx(k.v,conv)}));
  }
  let proxy={
    get name(){return def.label||def.name||def.id;},
    get matchName(){return def.id;},
    get value(){
      // Layer Control: devolve o proxy da camada referenciada (ou null).
      if(def.tag==='texture'&&def.id==='layer'){
        let ref=x.textureLayers?x.textureLayers.layer:null;
        if(typeof ref==='string'&&ctx.project){
          ref=(ctx.project.layers||[]).find(l=>String(l.id)===ref)||null;
        }
        if(ref&&typeof ref==='object'&&ref.name!==undefined){
          let child=Object.assign({},ctx,{depth:ctx.depth+1, seen:new Set(ctx.seen)});
          return makeLayerProxy(ref,child);
        }
        return null;
      }
      // Se o parametro tem expressao propria, avalia (com guarda de ciclo).
      let code=x.aeExpressions&&x.aeExpressions[def.id];
      if(typeof code==='string'&&code.trim()){
        let key=(layer.id||'?')+':fx:'+def.id;
        if(ctx.seen.has(key)) throw Error('Expressão: referência circular em "'+(def.label||def.id)+'"');
        if(ctx.depth>=MAX_DEPTH) throw Error('Expressão: referências aninhadas demais (máx. '+MAX_DEPTH+')');
        let child=Object.assign({},ctx,{depth:ctx.depth+1, value:paramValueAt(x,def,ctx.frame),
          propertyName:def.id, propKeys:paramKeysOf(x,def.id),
          propValueAt:function(fr){return paramValueAt(x,def,fr);},
          propIndex:null});
        child.seen=new Set(ctx.seen); child.seen.add(key);
        // O resultado da expressao esta em unidades Genesys (como `value`);
        // o proxy devolve unidades do AE (conversao do mapa) e, quando o
        // parametro e um componente de array, so o componente dele.
        let v=evaluate(code, child);
        if(Array.isArray(v)){
          let j=listIndexFor(x,def.id);
          if(j>=0) return toAeFx(v[j], conv);
          return v.map(n=>toAeFx(n, conv));
        }
        return toAeFx(v, conv);
      }
      return valueAt(ctx.frame);
    },
    valueAtTime:function(t){return valueAt(Math.round(Number(t||0)*ctx.fps));},
    get numKeys(){return keys().length;},
    get isTimeVarying(){return keys().length>0;},
    keyTime:function(i){
      let ks=keys();
      if(!Number.isInteger(i)||i<1||i>ks.length) throw Error('Quadro-chave inexistente ('+(def.label||def.id)+', índice '+i+')');
      return ks[i-1].f/ctx.fps;
    },
    keyValue:function(i){
      let ks=keys();
      if(!Number.isInteger(i)||i<1||i>ks.length) throw Error('Quadro-chave inexistente ('+(def.label||def.id)+', índice '+i+')');
      return ks[i-1].v;
    },
    nearestKeyIndex:function(t){
      let ks=keys();
      if(!ks.length) throw Error('O parâmetro "'+(def.label||def.id)+'" não tem quadros-chave');
      let f=Math.round(Number(t||0)*ctx.fps), best=0, bd=Infinity;
      for(let i=0;i<ks.length;i++){let d=Math.abs(ks[i].f-f);if(d<bd){bd=d;best=i;}}
      return best+1;
    }
  };
  return addValueSemantics(proxy);
}
function makeEffectProxy(layer, found, ctx){
  let x=found.x, def=found.def;
  function eff(paramName){
    if(!def||!Array.isArray(def.params)) throw Error('Efeito sem parâmetros conhecidos: "'+(found.matchName||x.id)+'"');
    let n=String(paramName||'').trim();
    if(/^\d+$/.test(n)){
      let idx=Number(n);
      let list=def.params.filter(q=>q.tag!=='texture');
      if(idx<1||idx>list.length) throw Error('Parâmetro inexistente (índice '+idx+')');
      return makeParamProxy(layer, found, list[idx-1], ctx);
    }
    let d=def.params.find(q=>String(q.id||'').toLowerCase()===n.toLowerCase())
      ||def.params.find(q=>String(q.label||q.name||'').trim().toLowerCase()===n.toLowerCase());
    if(d) return makeParamProxy(layer, found, d, ctx);
    // nome do parametro no AE (via ae-data.js)
    let map=(typeof aeEffectMap!=='undefined')?aeEffectMap:{};
    let entry=map[found.matchName];
    if(entry&&entry.params){
      for(let k of Object.keys(entry.params)){
        if(k.trim().toLowerCase()===n.toLowerCase()){
          let m=entry.params[k];
          if(!m||!m.to) throw unsup('parâmetro "'+paramName+'" do efeito "'+found.matchName+'" (sem equivalente no Genesys)');
          if(Array.isArray(m.to)) throw unsup('parâmetro "'+paramName+'" do efeito "'+found.matchName+'" (valor em lista — use o painel de efeitos)');
          let dd=def.params.find(q=>q.id===m.to);
          if(!dd) throw Error('Parâmetro inexistente no efeito "'+(def.name||x.id)+'": "'+paramName+'"');
          return makeParamProxy(layer, found, dd, ctx);
        }
      }
    }
    throw Error('Parâmetro inexistente no efeito "'+(def.name||x.id)+'": "'+paramName+'"');
  }
  // `name` de funcao e so-leitura em strict mode: define via property.
  Object.defineProperty(eff,'name',{value:def?(def.name||x.id):x.id,configurable:true});
  eff.matchName=found.matchName||x.id;
  Object.defineProperty(eff,'enabled',{get:function(){return x.enabled!==false;}});
  Object.defineProperty(eff,'numProperties',{get:function(){return def?(def.params||[]).filter(q=>q.tag!=='texture').length:0;}});
  return eff;
}
function makeTransformProxy(layer, ctx){
  function propFor(name){
    let fields=PROP_FIELDS[name];
    if(!fields) throw Error('Propriedade de Transform desconhecida: "'+name+'"');
    function valueAt(f){return transformValueAt(layer,name,f,ctx);}
    function keys(){
      let fs=[];
      try{
        if(typeof AP!=='undefined'&&AP){
          let s=new Set();
          for(let fd of fields) for(let k of AP.track(layer,fd)) s.add(k.frame);
          fs=[...s].sort((a,b)=>a-b);
        }
      }catch(e){}
      return fs.map(f=>({f, v:valueAt(f)}));
    }
    return addValueSemantics({
      get name(){return name;},
      get value(){
        let code=layer.aeExpressions&&layer.aeExpressions[name];
        if(typeof code==='string'&&code.trim()){
          let key=(layer.id||'?')+':tr:'+name;
          if(ctx.seen.has(key)) throw Error('Expressão: referência circular em "'+name+'"');
          if(ctx.depth>=MAX_DEPTH) throw Error('Expressão: referências aninhadas demais (máx. '+MAX_DEPTH+')');
          let child=Object.assign({},ctx,{depth:ctx.depth+1, value:valueAt(ctx.frame),
            propertyName:name, propKeys:keys(),
            propValueAt:function(fr){return valueAt(fr);}, propIndex:null});
          child.seen=new Set(ctx.seen); child.seen.add(key);
          return evaluate(code, child);
        }
        return valueAt(ctx.frame);
      },
      valueAtTime:function(t){return valueAt(Math.round(Number(t||0)*ctx.fps));},
      get numKeys(){return keys().length;},
      get isTimeVarying(){return keys().length>0;},
      keyTime:function(i){
        let ks=keys();
        if(!Number.isInteger(i)||i<1||i>ks.length) throw Error('Quadro-chave inexistente ('+name+', índice '+i+')');
        return ks[i-1].f/ctx.fps;
      },
      keyValue:function(i){
        let ks=keys();
        if(!Number.isInteger(i)||i<1||i>ks.length) throw Error('Quadro-chave inexistente ('+name+', índice '+i+')');
        return ks[i-1].v;
      },
      nearestKeyIndex:function(t){
        let ks=keys();
        if(!ks.length) throw Error('A propriedade "'+name+'" não tem quadros-chave');
        let f=Math.round(Number(t||0)*ctx.fps), best=0, bd=Infinity;
        for(let i=0;i<ks.length;i++){let d=Math.abs(ks[i].f-f);if(d<bd){bd=d;best=i;}}
        return best+1;
      }
    });
  }
  return {
    get position(){return propFor('Position');},
    get scale(){return propFor('Scale');},
    get rotation(){return propFor('Rotation');},
    get rotationZ(){return propFor('Rotation');},
    get rotationX(){return propFor('X Rotation');},
    get rotationY(){return propFor('Y Rotation');},
    get opacity(){return propFor('Opacity');},
    get anchorPoint(){return propFor('Anchor Point');},
    property:function(name){
      let n=String(name||'').toLowerCase();
      if(n==='position'||n==='adbe position') return propFor('Position');
      if(n==='scale'||n==='adbe scale') return propFor('Scale');
      if(n==='rotation'||n==='adbe rotation'||n==='z rotation'||n==='adbe rotation z') return propFor('Rotation');
      if(n==='x rotation'||n==='adbe rotation x') return propFor('X Rotation');
      if(n==='y rotation'||n==='adbe rotation y') return propFor('Y Rotation');
      if(n==='opacity'||n==='adbe opacity') return propFor('Opacity');
      if(n==='anchor point'||n==='adbe anchor point') return propFor('Anchor Point');
      throw Error('Propriedade de Transform desconhecida: "'+name+'"');
    }
  };
}
function makeLayerProxy(layer, ctx){
  if(!layer) return null;
  let tr=null;
  let proxy={
    get name(){return layer.name;},
    get index(){
      let ls=(ctx.project&&ctx.project.layers)||allLayers();
      return ls.indexOf(layer)+1;
    },
    get type(){return layer.type;},
    get transform(){
      if(!tr) tr=makeTransformProxy(layer,ctx);
      return tr;
    },
    effect:function(name){
      let found=findFxEntry(layer,name);
      if(!found) throw Error('Efeito "'+name+'" não está aplicado na camada "'+(layer.name||'?')+'"');
      return makeEffectProxy(layer,found,ctx);
    },
    get Effects(){
      return {
        property:function(name){
          let found=findFxEntry(layer,name);
          if(!found) throw Error('Efeito "'+name+'" não está aplicado na camada "'+(layer.name||'?')+'"');
          return makeEffectProxy(layer,found,ctx);
        },
        get numProperties(){return (layer.fxStack||[]).length;}
      };
    },
    property:function(name){
      let n=String(name||'').trim().toLowerCase();
      if(n==='transform'||n==='adbe transform group') return proxy.transform;
      if(n==='effects'||n==='adbe effect parade') return proxy.Effects;
      if(n==='position'||n==='adbe position') return proxy.transform.position;
      if(n==='scale'||n==='adbe scale') return proxy.transform.scale;
      if(n==='rotation'||n==='adbe rotation'||n==='z rotation'||n==='adbe rotation z') return proxy.transform.rotation;
      if(n==='x rotation'||n==='adbe rotation x') return proxy.transform.rotationX;
      if(n==='y rotation'||n==='adbe rotation y') return proxy.transform.rotationY;
      if(n==='opacity'||n==='adbe opacity') return proxy.transform.opacity;
      if(n==='anchor point'||n==='adbe anchor point') return proxy.transform.anchorPoint;
      if(n==='source text'||n==='adbe text document'){
        if(layer.type!=='text') throw unsup('sourceText em camada que não é texto');
        return makeTextProxy(layer,ctx);
      }
      return proxy.effect(name);
    },
    get sourceText(){
      if(layer.type!=='text') throw unsup('sourceText em camada que não é texto');
      return makeTextProxy(layer,ctx);
    }
  };
  return proxy;
}
function makeTextProxy(layer, ctx){
  return {
    get text(){return layer.text||'';},
    get fontSize(){return layer.size||32;},
    get value(){return {text:layer.text||'',fontSize:layer.size||32};},
    valueAtTime:function(){return {text:layer.text||'',fontSize:layer.size||32};},
    get numKeys(){return 0;}
  };
}
function makeCompProxy(project, ctx){
  if(!project) return null;
  return {
    get name(){return project.name;},
    get numLayers(){return (project.layers||[]).length;},
    get frameRate(){return projectFps(project);},
    get width(){return ctx.compW||1;},
    get height(){return ctx.compH||1;},
    layer:function(i){
      let ls=project.layers||[];
      if(typeof i==='string'){
        let l=ls.find(x=>x.name===i);
        if(!l) throw Error('Camada inexistente: "'+i+'"');
        return makeLayerProxy(l,ctx);
      }
      if(!Number.isInteger(i)||i<1||i>ls.length) throw Error('Índice fora da faixa (1..'+ls.length+'): '+i);
      return makeLayerProxy(ls[i-1],ctx);
    }
  };
}
function makeThisPropertyProxy(ctx){
  function valueAt(t){
    if(typeof ctx.propValueAt==='function') return ctx.propValueAt(Math.round(Number(t||0)*ctx.fps));
    return ctx.value;
  }
  function keys(){
    return Array.isArray(ctx.propKeys)?ctx.propKeys.slice().sort((a,b)=>a.f-b.f):[];
  }
  return {
    get name(){return ctx.propertyName||'';},
    get value(){return ctx.value;},
    valueAtTime:function(t){return valueAt(t);},
    get numKeys(){return keys().length;},
    get isTimeVarying(){return keys().length>0;},
    keyTime:function(i){
      let ks=keys();
      if(!Number.isInteger(i)||i<1||i>ks.length) throw Error('Quadro-chave inexistente ('+(ctx.propertyName||'')+', índice '+i+')');
      return ks[i-1].f/ctx.fps;
    },
    keyValue:function(i){
      let ks=keys();
      if(!Number.isInteger(i)||i<1||i>ks.length) throw Error('Quadro-chave inexistente ('+(ctx.propertyName||'')+', índice '+i+')');
      return ks[i-1].v;
    },
    nearestKeyIndex:function(t){
      let ks=keys();
      if(!ks.length) throw Error('A propriedade "'+(ctx.propertyName||'')+'" não tem quadros-chave');
      let f=Math.round(Number(t||0)*ctx.fps), best=0, bd=Infinity;
      for(let i=0;i<ks.length;i++){let d=Math.abs(ks[i].f-f);if(d<bd){bd=d;best=i;}}
      return best+1;
    },
    get index(){return (ctx.propIndex===undefined||ctx.propIndex===null)?0:ctx.propIndex;}
  };
}

// ---------------------------------------------------------------- funcoes embutidas do AE
function loopKeys(ctx, numKeys, fromStart){
  let ks=Array.isArray(ctx.propKeys)?ctx.propKeys.slice().sort((a,b)=>a.f-b.f):[];
  if(numKeys>0){
    ks=fromStart?ks.slice(0,numKeys):ks.slice(-numKeys);
  }
  return ks;
}
function loopValue(ctx, type, numKeys, dir){
  // dir: 'out' (depois da ultima chave) ou 'in' (antes da primeira).
  let ks=loopKeys(ctx,numKeys,dir==='in');
  if(ks.length<2||typeof ctx.propValueAt!=='function') return ctx.propValueAt?ctx.propValueAt(ctx.frame):ctx.value;
  let f0=ks[0].f, f1=ks[ks.length-1].f, dur=f1-f0;
  if(dur<=0) return ctx.propValueAt(ctx.frame);
  let f=ctx.frame;
  let t=(type||'cycle').toLowerCase();
  if(t!=='cycle'&&t!=='pingpong'&&t!=='offset'&&t!=='continue')
    throw Error('loopOut/loopIn: tipo desconhecido "'+type+'" (use "cycle", "pingpong", "offset" ou "continue")');
  if(dir==='out'){
    if(f<=f1) return ctx.propValueAt(f);
    if(t==='cycle'){
      let ff=f0+((f-f0)%dur);
      return ctx.propValueAt(ff);
    }
    if(t==='pingpong'){
      let cyc=Math.floor((f-f0)/dur), off=(f-f0)%dur;
      return ctx.propValueAt(cyc%2===0?f0+off:f1-off);
    }
    if(t==='offset'){
      let n=Math.floor((f-f0)/dur);
      let base=ctx.propValueAt(f0+((f-f0)%dur));
      return addVal(base, scaleVal(subVal(ctx.propValueAt(f1),ctx.propValueAt(f0)), n));
    }
    // continue: extrapola com a velocidade da ultima chave
    let v1=ctx.propValueAt(f1), v0=ctx.propValueAt(ks[ks.length-2].f);
    let vel=scaleVal(subVal(v1,v0), 1/(f1-ks[ks.length-2].f));
    return addVal(v1, scaleVal(vel, f-f1));
  }
  if(f>=f0) return ctx.propValueAt(f);
  if(t==='cycle'){
    let ff=f1-((f1-f)%dur);
    return ctx.propValueAt(ff);
  }
  if(t==='pingpong'){
    let cyc=Math.floor((f1-f)/dur), off=(f1-f)%dur;
    return ctx.propValueAt(cyc%2===0?f1-off:f0+off);
  }
  if(t==='offset'){
    let n=Math.floor((f1-f)/dur);
    let base=ctx.propValueAt(f1-((f1-f)%dur));
    return addVal(base, scaleVal(subVal(ctx.propValueAt(f0),ctx.propValueAt(f1)), n));
  }
  let v0=ctx.propValueAt(f0), v1=ctx.propValueAt(ks[1].f);
  let vel=scaleVal(subVal(v1,v0), 1/(ks[1].f-f0));
  return addVal(v0, scaleVal(vel, f-f0));
}
function buildScope(ctx){
  let thisLayer=ctx.layer?makeLayerProxy(ctx.layer,ctx):null;
  let thisComp=ctx.project?makeCompProxy(ctx.project,ctx):null;
  let thisProperty=makeThisPropertyProxy(ctx);
  function wiggle(freq, amp, octaves, ampMult, t){
    if(!isNum(freq)||!isNum(amp)) throw Error('wiggle precisa de (frequência, amplitude) numéricos');
    let tt=(t===undefined)?qtime(ctx):Number(t);
    let oct=(octaves===undefined)?1:Math.max(1,Math.min(8,Math.round(octaves)));
    let am=(ampMult===undefined)?0.5:ampMult;
    if(Array.isArray(ctx.value)){
      return ctx.value.map((_,c)=>wiggleVal(tt,freq,amp,oct,am,c*31.7));
    }
    return wiggleVal(tt,freq,amp,oct,am,0);
  }
  function loopOut(type, numKeys){return loopValue(ctx,type,numKeys,'out');}
  function loopIn(type, numKeys){return loopValue(ctx,type,numKeys,'in');}
  function linear(t, tMin, tMax, v1, v2){
    t=Number(t); tMin=Number(tMin); tMax=Number(tMax);
    if(![t,tMin,tMax].every(isNum)||tMax===tMin) throw Error('linear precisa de (t, tMin, tMax, v1, v2) com tMax ≠ tMin');
    if(t<=tMin) return v1;
    if(t>=tMax) return v2;
    return lerpVal(v1,v2,(t-tMin)/(tMax-tMin));
  }
  function easeFn(t, tMin, tMax, v1, v2, kind){
    t=Number(t); tMin=Number(tMin); tMax=Number(tMax);
    if(![t,tMin,tMax].every(isNum)||tMax===tMin) throw Error('ease precisa de (t, tMin, tMax, v1, v2) com tMax ≠ tMin');
    let u=clampN((t-tMin)/(tMax-tMin),0,1);
    let s=kind==='in'?u*u:kind==='out'?1-(1-u)*(1-u):u*u*(3-2*u);
    return lerpVal(v1,v2,s);
  }
  function clampFn(v, min, max){
    if(!isNum(min)||!isNum(max)) throw Error('clamp precisa de (valor, mínimo, máximo) numéricos');
    return mapVal(v,x=>clampN(x,min,max));
  }
  function seedRandom(seed, timeless){
    ctx.randomSeed=Math.round(Number(seed)||0);
    ctx.randomTimeless=!!timeless;
    return ctx.randomSeed;
  }
  function randomFn(){
    let n=ctx.randomSeed*1000+(ctx.randomTimeless?0:ctx.frame);
    return hash1(n);
  }
  function posterizeTime(fps){
    if(!isNum(fps)||fps<=0) throw Error('posterizeTime precisa de um FPS positivo');
    ctx.posterizeFps=fps;
    return ctx.time;
  }
  function compFn(name){
    if(!ctx.project) throw Error('comp("'+name+'") — nenhum projeto aberto');
    if(String(ctx.project.name||'')===String(name)) return thisComp;
    throw Error('comp("'+name+'") não encontrada (o Genesys avalia na comp ativa)');
  }
  let scope={
    time:ctx.time, frame:ctx.frame, value:ctx.value,
    thisLayer, thisComp, thisProperty,
    comp:compFn, index:(ctx.propIndex===undefined||ctx.propIndex===null)?0:ctx.propIndex,
    thisProject:ctx.project?{name:ctx.project.name||'',numItems:1}:null,
    wiggle, loopOut, loopIn, linear,
    ease:function(t,a,b,v1,v2){return easeFn(t,a,b,v1,v2,'');},
    easeIn:function(t,a,b,v1,v2){return easeFn(t,a,b,v1,v2,'in');},
    easeOut:function(t,a,b,v1,v2){return easeFn(t,a,b,v1,v2,'out');},
    clamp:clampFn, seedRandom, random:randomFn, posterizeTime,
    timeToFrames:function(t,fps){return Math.round(Number(t||0)*(fps||ctx.fps));},
    framesToTime:function(f,fps){return Number(f||0)/(fps||ctx.fps);},
    __add, __sub, __mul, __div, __mod, __neg,
    Math, Number, String, Boolean, Array, parseFloat, parseInt, isNaN, isFinite, JSON
  };
  return scope;
}
function evaluate(code, ctx){
  if(typeof code!=='string'||!code.trim()) throw Error('Expressão vazia');
  if(code.length>EXPR_MAX_CHARS) throw Error('Expressão muito grande (máx. '+EXPR_MAX_CHARS+' caracteres)');
  let c=compileExpr(code);
  let scope=buildScope(ctx);
  let args=SCOPE_PARAMS.map(n=>scope[n]);
  while(args.length<SCOPE_PARAMS.length+SHADOW_PARAMS.length) args.push(undefined);
  try{
    return c.fn.apply(null, args);
  }catch(e){
    // A linha da pilha vem deslocada (o V8 soma a linha onde o `new
    // Function` foi criado): so vale se cair dentro do codigo do usuario.
    let pos=extractErrorLine(e,1);
    let nLines=String(code).split('\n').length;
    let line=(pos.line&&pos.line>=1&&pos.line<=nLines)?pos.line:null;
    let err=new Error(String((e&&e.message)||e)+(line?' (linha '+line+')':''));
    err.aeLine=line; err.aeColumn=line?pos.column:null;
    throw err;
  }
}

// ---------------------------------------------------------------- ganchos do render
const LAYER_FOR_FX=new WeakMap();
function layerForFx(x){
  if(!x) return null;
  let hit=LAYER_FOR_FX.get(x);
  if(hit) return hit;
  for(let l of allLayers()){
    if(Array.isArray(l.fxStack)&&l.fxStack.indexOf(x)>=0){
      LAYER_FOR_FX.set(x,l);
      return l;
    }
  }
  return null;
}
function listIndexFor(x, pid){
  let map=(typeof aeEffectMap!=='undefined')?aeEffectMap:{};
  for(let k of Object.keys(map)){
    let e=map[k];
    if(e&&e.id===x.id&&e.params){
      for(let pk of Object.keys(e.params)){
        let m=e.params[pk];
        if(m&&Array.isArray(m.to)){
          let j=m.to.indexOf(pid);
          if(j>=0) return j;
        }
      }
    }
  }
  return -1;
}
function coerceParam(v, def, fallback){
  // Um proxy de propriedade devolve o seu `value` atual (numero, array
  // ou null) quando usado como valor final da expressao.
  if(v&&typeof v==='object'&&!Array.isArray(v)&&typeof v.valueOf==='function'){
    try{ let w=v.valueOf(); if(w!==v) v=w; }catch(e){}
  }
  if(def.tag==='switch'||def.type==='bool') return !!v;
  if(def.type==='int'){
    let n=Math.round(Number(v));
    if(!Number.isFinite(n)) return fallback;
    if(def.min!==undefined) n=Math.max(Number(def.min),n);
    if(def.max!==undefined) n=Math.min(Number(def.max),n);
    return n;
  }
  if(def.tag==='selector'){
    let opts=[];
    if(typeof def.options==='string') opts=def.options.split('|');
    else if(Array.isArray(def.options)) opts=def.options;
    else if(typeof def.values==='string') opts=def.values.split('|');
    if(typeof v==='string'){
      let idx=opts.findIndex(o=>String(o).trim().toLowerCase()===v.trim().toLowerCase());
      if(idx>=0) return idx;
      return fallback;
    }
    let n=Math.round(Number(v));
    if(!Number.isFinite(n)||n<0||n>=opts.length) return fallback;
    return n;
  }
  if(Array.isArray(def.value)||def.tag==='point'||def.tag==='color'||def.tag==='xyz'){
    if(!Array.isArray(v)) return fallback;
    let base=Array.isArray(def.value)?def.value:[];
    if(base.length&&v.length!==base.length) return fallback;
    let out=v.map(n=>Number(n));
    if(out.some(n=>!Number.isFinite(n))) return fallback;
    return out;
  }
  let n=Number(v);
  if(!Number.isFinite(n)) return fallback;
  if(def.min!==undefined) n=Math.max(Number(def.min),n);
  if(def.max!==undefined) n=Math.min(Number(def.max),n);
  return n;
}
function valueFor(x, p, fallback, frame){
  if(!x||!x.aeExpressions) return fallback;
  let code=x.aeExpressions[p.id];
  if(typeof code!=='string'||!code.trim()) return fallback;
  let f=frame===undefined?currentFrame():Math.round(frame);
  let cached=failureFor(code);
  if(cached) return fallback;
  let layer=layerForFx(x);
  let ctx=buildRenderCtx(layer,f);
  ctx.value=fallback; ctx.propertyName=p.id;
  ctx.propKeys=paramKeysOf(x,p.id);
  ctx.propValueAt=function(fr){return paramValueAt(x,p,fr);};
  try{
    let v=evaluate(code,ctx);
    if(Array.isArray(v)){
      let j=listIndexFor(x,p.id);
      if(j>=0) v=v[j];
    }
    return coerceParam(v,p,fallback);
  }catch(e){
    recordFailure(code,e);
    return fallback;
  }
}
function applyTransformResult(a, name, v, ctx){
  if(name==='Position'){
    if(!Array.isArray(v)||(v.length!==2&&v.length!==3)) throw Error('Position precisa devolver [x, y] ou [x, y, z] em pixels');
    a.x=clampN(Number(v[0])/(ctx.compW||1),-100,100);
    a.y=clampN(Number(v[1])/(ctx.compH||1),-100,100);
    if(v.length===3) a.z=clampN(Number(v[2])*20/(ctx.compW||1),-10,10);
    return;
  }
  if(name==='Scale'){
    if(!Array.isArray(v)||v.length!==2) throw Error('Scale precisa devolver [x, y] em %');
    a.s=clampN(Number(v[0])/100,0.001,100);
    return;
  }
  if(name==='Rotation'){ a.rz=clampN(Number(v),-36000,36000); return; }
  if(name==='X Rotation'){ a.rx=clampN(Number(v),-360,360); return; }
  if(name==='Y Rotation'){ a.ry=clampN(Number(v),-360,360); return; }
  if(name==='Opacity'){ a.opacity=clampN(Number(v)/100,0,1); return; }
  if(name==='Anchor Point'){
    if(!Array.isArray(v)||v.length!==2) throw Error('Anchor Point precisa devolver [x, y] em pixels');
    a.ax=clampN(Number(v[0])/(ctx.compW||1),-100,100);
    a.ay=clampN(Number(v[1])/(ctx.compH||1),-100,100);
    return;
  }
  throw Error('Propriedade de transform desconhecida: "'+name+'"');
}
function applyTransform(a, layer, frame){
  if(!layer||!layer.aeExpressions||!a) return a;
  let ctx=buildRenderCtx(layer,frame);
  for(let name of Object.keys(layer.aeExpressions)){
    let code=layer.aeExpressions[name];
    if(typeof code!=='string'||!code.trim()) continue;
    if(failureFor(code)) continue;
    try{
      let cur=transformValueAt(layer,name,ctx.frame,ctx);
      let c2=Object.assign({},ctx,{value:cur, propertyName:name,
        propKeys:(function(){
          let fs=[];
          try{
            if(typeof AP!=='undefined'&&AP){
              let s=new Set();
              for(let fd of (PROP_FIELDS[name]||[])) for(let k of AP.track(layer,fd)) s.add(k.frame);
              fs=[...s].sort((x,y)=>x-y);
            }
          }catch(e){}
          return fs.map(f=>({f, v:transformValueAt(layer,name,f,ctx)}));
        })(),
        propValueAt:function(fr){return transformValueAt(layer,name,fr,ctx);}
      });
      let v=evaluate(code,c2);
      applyTransformResult(a,name,v,ctx);
    }catch(e){
      recordFailure(code,e);
    }
  }
  return a;
}
function valueForField(l, k, fallback, frame){
  if(!l||!l.aeExpressions) return fallback;
  let m=FIELD_AE[k];
  if(!m) return fallback;
  let code=l.aeExpressions[m.name];
  if(typeof code!=='string'||!code.trim()) return fallback;
  let f=frame===undefined?currentFrame():Math.round(frame);
  if(failureFor(code)) return fallback;
  let ctx=buildRenderCtx(l,f);
  try{
    let cur=transformValueAt(l,m.name,f,ctx);
    let c2=Object.assign({},ctx,{value:cur, propertyName:m.name,
      propKeys:(function(){
        let fs=[];
        try{
          if(typeof AP!=='undefined'&&AP){
            let s=new Set();
            for(let fd of (PROP_FIELDS[m.name]||[])) for(let kk of AP.track(l,fd)) s.add(kk.frame);
            fs=[...s].sort((x,y)=>x-y);
          }
        }catch(e){}
        return fs.map(fr=>({f:fr, v:transformValueAt(l,m.name,fr,ctx)}));
      })(),
      propValueAt:function(fr){return transformValueAt(l,m.name,fr,ctx);}
    });
    let v=evaluate(code,c2);
    let comp=v;
    if(Array.isArray(v)){
      if(v.length<=m.i) return fallback;
      comp=v[m.i];
    }
    return aeToField(k,comp,ctx);
  }catch(e){
    recordFailure(code,e);
    return fallback;
  }
}
// Gancho em AP.value (leituras por script e AP.raw): so atua quando a
// camada tem aeExpressions; senao, repassa intacto. O render (sampleLayer)
// chama AP.raw com a copia baseOf (sem aeExpressions) — la quem avalia e
// o gancho hostFxTransform; nao ha dupla avaliacao.
function installAPWrapper(){
  try{
    if(typeof AP==='undefined'||!AP||typeof AP.value!=='function') return false;
    if(AP.value.__aeExprWrapped) return true;
    let orig=AP.value;
    let wrapped=function(l,k,f){
      let v=orig(l,k,f);
      try{
        if(l&&l.aeExpressions) return valueForField(l,k,v,f);
      }catch(e){}
      return v;
    };
    wrapped.__aeExprWrapped=true;
    wrapped.__aeExprOriginal=orig;
    AP.value=wrapped;
    return true;
  }catch(e){ return false; }
}
try{ installAPWrapper(); }catch(e){}

// ---------------------------------------------------------------- listagem / RPC de avaliacao
function listProjectExpressions(project){
  let p=project||activeProject();
  if(!p||!Array.isArray(p.layers)) return [];
  let f=currentFrame();
  let out=[];
  for(let l of p.layers){
    if(l.aeExpressions){
      for(let name of Object.keys(l.aeExpressions)){
        let code=l.aeExpressions[name];
        if(typeof code!=='string'||!code.trim()) continue;
        let rec={layer:l.name||'', layerId:l.id||'', property:name, expression:code, value:null, error:null};
        try{
          let a={x:0,y:0,z:0,s:1,sx:1,sy:1,rx:0,ry:0,rz:0,opacity:1,ax:0,ay:0};
          let rc=buildRenderCtx(l,f);
          try{
            if(typeof AP!=='undefined'&&AP){
              let raw=AP.raw({x:l.x,y:l.y,s:l.scale,rz:(l.rot||0)*180/Math.PI,opacity:l.alpha,keys:l.keys||[]},f);
              Object.assign(a,raw);
            }
          }catch(e){}
          applyTransform(a,l,f);
          // valor pos-expressao, de volta para unidades do AE:
          if(name==='Position'){
            let hasZ=false;
            try{ hasZ=(typeof AP!=='undefined'&&AP&&AP.track(l,'z').length>0)||(l.z||0)!==0; }catch(e){}
            rec.value=hasZ?[a.x*rc.compW,a.y*rc.compH,a.z*rc.compW/20]:[a.x*rc.compW,a.y*rc.compH];
          }else if(name==='Scale'){ rec.value=[a.s*100,a.s*100]; }
          else if(name==='Rotation'){ rec.value=a.rz; }
          else if(name==='X Rotation'){ rec.value=a.rx; }
          else if(name==='Y Rotation'){ rec.value=a.ry; }
          else if(name==='Opacity'){ rec.value=a.opacity*100; }
          else if(name==='Anchor Point'){ rec.value=[a.ax*rc.compW,a.ay*rc.compH]; }
          else rec.value=transformValueAt(l,name,f,rc);
        }catch(e){ rec.error=String((e&&e.message)||e); }
        let fail=failureFor(code);
        if(fail&&!rec.error) rec.error=fail.message;
        out.push(rec);
      }
    }
    for(let x of (l.fxStack||[])){
      if(!x.aeExpressions) continue;
      let def=null;
      try{ if(typeof gpuById!=='undefined'&&gpuById) def=gpuById.get(x.id)||null; }catch(e){}
      for(let pid of Object.keys(x.aeExpressions)){
        let code=x.aeExpressions[pid];
        if(typeof code!=='string'||!code.trim()) continue;
        let rec={layer:l.name||'', layerId:l.id||'', property:(def?(def.name||x.id):x.id)+':'+pid,
                 expression:code, value:null, error:null};
        try{
          if(def){
            let fb=paramValueAt(x,def,f);
            rec.value=valueFor(x,def,fb,f);
          }
        }catch(e){ rec.error=String((e&&e.message)||e); }
        let fail=failureFor(code);
        if(fail&&!rec.error) rec.error=fail.message;
        out.push(rec);
      }
    }
  }
  return out;
}
function evaluateExpression(code, opts){
  opts=opts||{};
  let p=activeProject();
  let frame=(opts.frame===undefined)?currentFrame():Math.round(Number(opts.frame)||0);
  let fps=p?projectFps(p):30;
  let ctx=buildRenderCtx(null,frame);
  ctx.fps=fps; ctx.time=frame/fps;
  ctx.value=(opts.value===undefined)?0:opts.value;
  ctx.propertyName=opts.property||'';
  if(opts.layerId&&p){
    let layer=(p.layers||[]).find(l=>String(l.id)===String(opts.layerId));
    if(!layer) throw Error('Camada inexistente: "'+opts.layerId+'"');
    ctx.layer=layer; ctx.project=p;
    let wh=compSizeOf(p); ctx.compW=wh[0]; ctx.compH=wh[1];
    if(opts.property){
      if(PROP_FIELDS[opts.property]){
        ctx.value=transformValueAt(layer,opts.property,frame,ctx);
        ctx.propKeys=[];
        ctx.propValueAt=function(fr){return transformValueAt(layer,opts.property,fr,ctx);};
      }else{
        let found=findFxEntry(layer,opts.effect||'');
        if(found&&found.def){
          let def=found.def.params.find(q=>q.id===opts.property);
          if(def){
            ctx.value=paramValueAt(found.x,def,frame);
            ctx.propKeys=paramKeysOf(found.x,def.id);
            ctx.propValueAt=function(fr){return paramValueAt(found.x,def,fr);};
          }
        }
      }
    }
  }
  let v=evaluate(code,ctx);
  return {value:(v===undefined?null:v)};
}

window.AeExpressions={
  evaluate, evaluateExpression, valueFor, applyTransform, valueForField,
  listProjectExpressions, installAPWrapper,
  EXPR_VERSION,
  // expostos para teste (harness Node):
  _compileExpr:compileExpr, _locateSyntaxError:locateSyntaxError,
  _rewriteExpr:rewriteExpr, _compileStatements:compileStatements,
  _stripStringsComments:stripStringsComments, _paramValueAt:paramValueAt,
  _buildRenderCtx:buildRenderCtx, _transformValueAt:transformValueAt,
  _apRawValue:apRawValue, _errors:ERROR_LOG, _failCache:FAIL_CACHE
};
if(typeof module!=='undefined') module.exports=window.AeExpressions;
})();
"""

def main():
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('source')
    ui = root / 'ui'
    kt_path = root / 'android/app/src/main/kotlin/app/genesys/migration/NativeWorkspace.kt'
    # ---- guardas ----
    host = read(ui / 'engine-host.html')
    assert 'ae-extensions.js' in host, 'guarda: arvore nao e pos-V19 (falta ae-extensions.js no host)'
    api = read(ui / 'genesys-native-api.js')
    assert 'ae.listExtensions' in api, 'guarda: arvore nao e pos-V19 (falta ae.listExtensions na API)'
    assert 'ae-expressions.js' not in host, 'guarda: V20 ja aplicada (ae-expressions.js ja no host)'
    gpu = read(ui / 'gpu-data.js')
    assert 'zt-autoshader-2' not in gpu, 'guarda: V20 ja aplicada (zt-autoshader-2 ja em gpu-data.js)'

    out = {}

    # ---- gpu-data.js: 49 defs novas ----
    gpu_defs = GPU_DEFS_V20.strip()
    tail = 'float(A)) / 255.0;\\n}\\n\\n    \\n"}];'
    gpu2 = rep(gpu, tail, 'float(A)) / 255.0;\\n}\\n\\n    \\n"},\n' + gpu_defs + '];', 'gpu-data tail')
    out['ui/gpu-data.js'] = gpu2

    # ---- effects-data.js: timewarp + zt-autoshader-2 + ae-layer-control ----
    cat = read(ui / 'effects-data.js')
    cat_new = CATALOG_V20.strip()
    cat_tail = '"special":"timedisp"}];'
    cat2 = rep(cat, cat_tail, '"special":"timedisp"},\n' + cat_new + '];', 'catalog tail')
    out['ui/effects-data.js'] = cat2

    # ---- genesys-render-core.js: wrapper gpuValue + retime + dispatch + hostFx ----
    rc = read(ui / 'genesys-render-core.js')
    gpuvalue = RENDER_CORE_GPUVALUE.strip()
    gv_line = "function gpuValue(x,p,f=frame){let v=x.params?.[p.id]??p.value, ks=x.paramKeys?.[p.id];if(!ks?.length)return v;if(f<=ks[0].f)return ks[0].v;if(f>=ks.at(-1).f)return ks.at(-1).v;let i=ks.findIndex(k=>k.f>=f),a=ks[i-1],b=ks[i],t=(f-a.f)/(b.f-a.f);if(p.type==='bool'||p.tag==='selector')return a.v;let u=gpuEase(t,a.e);let mix=(a,b)=>p.type==='int'?Math.round(a+(b-a)*u):a+(b-a)*u;return Array.isArray(a.v)?a.v.map((v,i)=>mix(v,b.v[i])):mix(a.v,b.v)}"
    rc = rep(rc, gv_line, gv_line + '\n' + gpuvalue, 'gpuValue')
    retime = RENDER_CORE_RETIME.strip()
    rc = rep(rc, 'const tePriorRun=seRun;', retime + '\nconst tePriorRun=seRun;', 'tePriorRun')
    rc = rep(rc,
              "if(d.special==='forcemotionblur'){teForceMotionBlur(src,out.getContext('2d'),p,tt,x,layer);return true}",
              "if(d.special==='forcemotionblur'){teForceMotionBlur(src,out.getContext('2d'),p,tt,x,layer);return true}"
              "if(d.special==='twixtor'){teRetime(src,out.getContext('2d'),p,tt,x,layer,Math.round(p.mode??1));return true}"
              "if(d.special==='timewarp'){teRetime(src,out.getContext('2d'),p,tt,x,layer,Math.round(p.method??1));return true}",
              'dispatch retime')
    hostfx = RENDER_CORE_HOSTFX.strip()
    rc = rep(rc, '}a.opacity=clamp(a.opacity,0,1);return a}',
              hostfx + '\n}a.opacity=clamp(a.opacity,0,1);return a}', 'hostFxTransform')
    out['ui/genesys-render-core.js'] = rc

    # ---- ae-data.js: 11 entradas novas ----
    ae_data = read(ui / 'ae-data.js')
    ae_new = AE_DATA_V20.strip()
    ae_data2 = rep(ae_data, '}\n\n};', '},\n' + ae_new + '\n};', 'ae-data tail')
    out['ui/ae-data.js'] = ae_data2

    # ---- ae-import.js: expressao passa a avaliar ----
    ai = read(ui / 'ae-import.js')
    ai_old = """        if(prm.expression){
          warnings.push('“'+(prm.name||'')+'” ('+(eff.displayName||eff.matchName)+'): expressão ignorada — o avaliador de expressões é V20; valor estático importado');
        }"""
    ai = rep(ai, ai_old, AE_IMPORT_V20.rstrip('\n'), 'ae-import expression')
    out['ui/ae-import.js'] = ai

    # ---- ae-aep.js: expressoes de transform/efeitos ----
    aep = read(ui / 'ae-aep.js')
    aep_old = """    // Expressoes: valores estaticos importados, com aviso (avaliador e V20)
    let exprs=[];
    for(let [sk,slot] of Object.entries(al.transform||{})){
      if(slot&&slot.expression) exprs.push(sk);
    }
    for(let e of (al.effects||[])) for(let prm of (e.params||[])){
      if(prm.expression) exprs.push((e.displayName||e.matchName)+':'+(prm.name||''));
    }
    for(let x of exprs){
      let w='Camada "'+al.name+'": expressão em "'+x+'" ignorada — o avaliador de expressões é V20; valor estático importado';
      rec.warnings.push(w);
      report.expressions.push({layer:al.name,property:x});
    }"""
    aep = rep(aep, aep_old, AE_AEP_V20.rstrip('\n'), 'ae-aep expressions')
    out['ui/ae-aep.js'] = aep

    # ---- ae-script.js: textos do avaliador ----
    asc = read(ui / 'ae-script.js')
    asc = rep(asc, ' *    (GUARDADA sem avaliar — o avaliador e V20), name, matchName.',
              ' *    (avaliada pelo motor V20 — ae-expressions.js), name, matchName.', 'ae-script header')
    asc = rep(asc,
              "warn('Expressão em \"'+key+'\" guardada sem avaliar — o avaliador de expressões é V20; o valor estático continua valendo');",
              "warn('Expressão em \"'+key+'\" guardada — avaliada pelo motor V20 (ae-expressions.js); o valor estático continua como base');",
              'ae-script exprSet')
    out['ui/ae-script.js'] = asc

    # ---- genesys-native-api.js: RPCs ae.evalExpression / ae.listExpressions / ae.setExpression ----
    api_helpers = API_V20.rstrip('\n')
    api2 = rep(api, '  const operations={', api_helpers + '\n  const operations={', 'api helpers')
    api2 = rep(api2, "    'ae.evalPanelScript':a=>aeEvalPanelScript(a),\n",
               "    'ae.evalPanelScript':a=>aeEvalPanelScript(a),\n"
               "    'ae.evalExpression':a=>aeEvalExpression(a),\n"
               "    'ae.listExpressions':()=>aeListExpressions(),\n"
               "    'ae.setExpression':a=>aeSetExpression(a),\n",
               'api RPCs')
    out['ui/genesys-native-api.js'] = api2

    # ---- engine-host.html: ae-expressions.js antes de genesys-native-api.js ----
    host2 = rep(host, '<script src="ae-extensions.js"></script>\n<script src="genesys-native-api.js"></script>',
                HOST_V20.rstrip('\n'), 'host scripts')
    out['ui/engine-host.html'] = host2

    # ---- ae-expressions.js (novo) ----
    out['ui/ae-expressions.js'] = AE_EXPRESSIONS_JS

    # ---- NativeWorkspace.kt: dialogo Expressoes do AE ----
    kt = read(kt_path)
    kt = rep(kt, 'var aeExtensionsOpen by remember{mutableStateOf(false)};var aeExtensions by remember{mutableStateOf<JSONArray?>(null)};',
              'var aeExtensionsOpen by remember{mutableStateOf(false)};var aeExtensions by remember{mutableStateOf<JSONArray?>(null)};' + KT_STATE_V20.strip(), 'kt state')
    kt_btn = 'Button(onClick={run{val r=client.rpc("ae.listExtensions") as JSONObject;aeExtensions=r.optJSONArray("extensions");aeExtensionsOpen=true}},modifier=Modifier.fillMaxWidth().padding(top=8.dp),enabled=!busy,colors=ButtonDefaults.buttonColors(containerColor=Am.Button,contentColor=Am.OnDark)){Text("Extensões do AE",fontSize=12.sp)}'
    kt = rep(kt, kt_btn, kt_btn + '\n' + KT_BUTTON_V20.rstrip('\n'), 'kt button')
    kt_menu = 'TextButton(onClick={dismiss();run{val r=client.rpc("ae.listExtensions") as JSONObject;aeExtensions=r.optJSONArray("extensions");aeExtensionsOpen=true}},enabled=ready&&!busy){Text("Extensões do AE")}'
    kt = rep(kt, kt_menu, kt_menu + ';' + KT_MENU_V20.rstrip('\n'), 'kt menu')
    kt = rep(kt, 'TextButton(onClick={aeExtensionsOpen=false}){Text("Fechar")}})}\n    if(cepPanelOpen){',
              'TextButton(onClick={aeExtensionsOpen=false}){Text("Fechar")}})}\n' + KT_DIALOG_V20.rstrip('\n') + '\n    if(cepPanelOpen){', 'kt dialog')
    out['android/app/src/main/kotlin/app/genesys/migration/NativeWorkspace.kt'] = kt

    for name, txt in out.items():
        write(root / name, txt)
        print('wrote', name, len(txt), 'bytes')
    print('APPLY-OK')


if __name__ == '__main__':
    main()
