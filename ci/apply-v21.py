#!/usr/bin/env python3
"""Genesys V21 — Correcao: ZT AutoShader 2 nao executava (shader GLSL invalido)
+ seletores de parametro passam a ser tocaveis.

Causa raiz (provada com glslangValidator 16.7.0, compilador real):
o fragment shader de zt-autoshader-2 declarava `float smooth=...` —
`smooth` e palavra reservada do GLSL ES 3.00 (qualificador de
interpolacao). O shader nao compilava em NENHUM WebGL2; o render-core
capturava o erro, marcava gpuFailures e pulava o efeito em silencio
(o `status()` e so console.warn — ninguem le `bridgeWarnings` — por
isso o usuario nunca viu "Shader incompativel"). O preview desenhava
a imagem original: efeito aplicado, toggle ligado, params corretos,
zero mudanca — mesmo com Ambient 0 / Normal Strength 200.

A varredura completa dos 1249 frags de ui/gpu-data.js com o mesmo
compilador achou 10 shaders invalidos; 4 sao da entrega V14-V20 e
sao corrigidos aqui (os outros 6 sao pre-existentes, da base — ver
GENESYS_V21.md §6, nao mexidos para nao expandir o escopo):
  - zt-autoshader-2 (V20): `smooth` palavra reservada (2 ocorrencias).
  - ae-fractal-noise (V15): `int + float` sem cast, 2 linhas
    (`cycleRevolutions` e `randomSeed` sao `uniform int`).
  - mblooks (V20): `uniform float mix;` redefine o built-in `mix()`
    (o uniform e lido em `mix/100.0`); renomeado para `mixAmt` no frag
    + `uniformId:"mixAmt"` no param (o id do param continua `mix`,
    para nao quebrar projetos/presets salvos nem o importador .ffx).
  - mblooks-telecine-net (V20): `pow(2.0, vec3)` sem overload
    (pow exige os dois operandos do mesmo tipo).

Correcoes de UI/diagnostico (mesma entrega, sem mudar escopo):
  - ui/genesys-native-api.js: fxParam() passa a aceitar tag
    `selector` (inteiro dentro de [0, nº de opcoes)); antes rejeitava
    com "Parametro nao editavel nesta versao". Seletores continuam
    sem keyframes (fxKey inalterado, como documentado desde a V12).
  - NativeWorkspace.kt: o painel de parametros ganha um ramo
    `tag=="selector"` com SheetDropdown (componente ja existente,
    usado na criacao de projeto): mostra a opcao atual e abre o menu;
    ao escolher, chama live+commit com o indice. Antes os seletores
    caiam no ramo so-leitura (texto) — era impossivel trocar View /
    Light Model no AutoShader. Sem losango de keyframe (seletor nao
    e animavel no motor).
  - ui/genesys-render-core.js: alem do status() invisivel, a falha
    de shader agora tambem chama toast() (guardado por typeof), uma
    vez por efeito — para uma falha de shader nunca mais ficar
    invisivel no aparelho.

Nao toca em ui/index.html, em ui/genesys-bridge.js, em
ui/genesys-workspace.js nem em .github/workflows/android.yml (o
workflow muda separadamente, no android.yml da V21).
Uso: python3 ci/apply-v21.py source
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


def main():
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('source')

    # ---- guardas: arvore tem que ser pos-V20 e ainda nao ter a V21 ----
    gpu_path = root / 'ui' / 'gpu-data.js'
    api_path = root / 'ui' / 'genesys-native-api.js'
    rc_path = root / 'ui' / 'genesys-render-core.js'
    kt_path = (root / 'android' / 'app' / 'src' / 'main' / 'kotlin' /
               'app' / 'genesys' / 'migration' / 'NativeWorkspace.kt')
    gpu = read(gpu_path)
    api = read(api_path)
    rc = read(rc_path)
    kt = read(kt_path)
    assert 'zt-autoshader-2' in gpu, 'guarda: arvore nao e pos-V20'
    assert 'float smooth=clamp(normalCleanup' in gpu, 'guarda: V21 ja aplicada (smooth)'
    assert "'selector'" not in api.split('function fxParam')[1].split('function fxKey')[0], \
        'guarda: V21 ja aplicada (selector em fxParam)'
    assert 'SheetDropdown(curLabel' not in kt, 'guarda: V21 ja aplicada (Kotlin)'
    assert 'ae-expressions.js' in read(root / 'ui' / 'engine-host.html'), \
        'guarda: arvore nao e pos-V20 (falta ae-expressions.js no host)'

    # ---- ui/gpu-data.js: 4 shaders invalidos da entrega V14-V20 ----
    # zt-autoshader-2 (V20): `smooth` e palavra reservada do GLSL ES 3.00.
    gpu = rep(gpu, 'float smooth=clamp(normalCleanup/10.0,0.0,1.0);',
              'float smth=clamp(normalCleanup/10.0,0.0,1.0);', 'zt smooth decl')
    gpu = rep(gpu, 'h=mix(hC,hAvg,smooth);',
              'h=mix(hC,hAvg,smth);', 'zt smooth uso')
    # ae-fractal-noise (V15): uniform int + float sem cast.
    gpu = rep(gpu, 'int rev = int(cycleRevolutions + 0.5);',
              'int rev = int(float(cycleRevolutions) + 0.5);', 'fractal rev')
    gpu = rep(gpu, 'uint c = uint(int(randomSeed + 0.5)) + uint(q) * uint(QUARTO);',
              'uint c = uint(int(float(randomSeed) + 0.5)) + uint(q) * uint(QUARTO);',
              'fractal seed')
    # mblooks (V20): `mix` redefine o built-in mix(); uniform renomeado.
    gpu = rep(gpu, 'uniform float mix;', 'uniform float mixAmt;', 'mblooks mix decl')
    gpu = rep(gpu, 'mix/100.0', 'mixAmt/100.0', 'mblooks mix uso')
    gpu = rep(gpu, '{"id":"mix","tag":"slider"',
              '{"id":"mix","uniformId":"mixAmt","tag":"slider"', 'mblooks mix uniformId')
    # mblooks-telecine-net (V20): pow(float, vec3) nao tem overload.
    gpu = rep(gpu, 'pow(2.0,vec3(red,green,blue)/25.0)',
              'pow(vec3(2.0),vec3(red,green,blue)/25.0)', 'telecine pow')
    write(gpu_path, gpu)

    # ---- ui/genesys-native-api.js: fxParam() aceita selector ----
    api = rep(api,
              "Só slider/spinner/switch são editáveis nesta versão "
              "(ponto/cor/seletor/xyz/hue-disc/textura são só leitura); "
              "switch exige boolean, número exige número finito dentro de "
              "[min,max] (via number(), min/max como strings em gpu-data.js) "
              "e int exige inteiro.",
              "Só slider/spinner/switch/selector são editáveis nesta versão "
              "(ponto/cor/xyz/hue-disc/textura são só leitura); switch exige "
              "boolean, selector exige inteiro dentro de [0, nº de opções), "
              "número exige número finito dentro de [min,max] (via number(), "
              "min/max como strings em gpu-data.js) e int exige inteiro.",
              'fxParam comentario')
    api = rep(api,
              "if(!['slider','spinner','switch'].includes(p.tag))throw Error('Parâmetro não editável nesta versão');"
              "if(!x.params)x.params={};"
              "if(p.tag==='switch'){if(typeof value!=='boolean')throw Error('Valor inválido');}"
              "else{number(value,p.min===undefined?-Infinity:Number(p.min),p.max===undefined?Infinity:Number(p.max));"
              "if(p.type==='int'&&!Number.isInteger(value))throw Error('Valor inválido');}return x;}",
              "if(!['slider','spinner','switch','selector'].includes(p.tag))throw Error('Parâmetro não editável nesta versão');"
              "if(!x.params)x.params={};"
              "if(p.tag==='switch'){if(typeof value!=='boolean')throw Error('Valor inválido');}"
              "else if(p.tag==='selector'){if(!Number.isInteger(value)||value<0||value>=(p.options||'').split('|').length)throw Error('Valor inválido');}"
              "else{number(value,p.min===undefined?-Infinity:Number(p.min),p.max===undefined?Infinity:Number(p.max));"
              "if(p.type==='int'&&!Number.isInteger(value))throw Error('Valor inválido');}return x;}",
              'fxParam selector')
    write(api_path, api)

    # ---- ui/genesys-render-core.js: falha de shader tambem avisa na tela ----
    rc = rep(rc,
              "}catch(e){if(window.genesysExporting)throw e;gpuFailures.set(x.id,String(e));"
              "status('Shader incompatível neste dispositivo: '+d.name)}",
              "}catch(e){if(window.genesysExporting)throw e;gpuFailures.set(x.id,String(e));"
              "status('Shader incompatível neste dispositivo: '+d.name);"
              "if(typeof toast==='function')toast('Shader incompatível neste dispositivo: '+d.name)}",
              'render-core toast')
    write(rc_path, rc)

    # ---- NativeWorkspace.kt: seletor tocavel no painel de parametros ----
    kt_old = (
        "                    }else{\n"
        "                        Row(Modifier.fillMaxWidth().padding(vertical=4.dp),verticalAlignment=Alignment.CenterVertically){Text(label,Modifier.weight(1f),color=Am.OnDark,fontSize=12.sp);Text(fxParamText(p,params),color=Am.Caption,fontSize=12.sp)}\n"
        "                    }"
    )
    kt_new = (
        "                    }else if(tag==\"selector\"){\n"
        "                        val opts=p.optString(\"options\").split(\"|\").filter{it.isNotEmpty()}\n"
        "                        val curIdx=params?.optInt(pid,-1)?:-1\n"
        "                        val curLabel=opts.getOrNull(curIdx)?:opts.getOrNull(p.optInt(\"def\",0))?:opts.firstOrNull()?:\"—\"\n"
        "                        Row(Modifier.fillMaxWidth().padding(vertical=4.dp),verticalAlignment=Alignment.CenterVertically){\n"
        "                            Text(label,Modifier.weight(1f),color=Am.OnDark,fontSize=12.sp)\n"
        "                            Box(Modifier.weight(1f)){SheetDropdown(curLabel,opts,onPick={picked->val idx=opts.indexOf(picked);if(idx>=0){live(pid,idx.toDouble());commit(pid,idx.toDouble())}})}\n"
        "                        }\n"
        "                    }else{\n"
        "                        Row(Modifier.fillMaxWidth().padding(vertical=4.dp),verticalAlignment=Alignment.CenterVertically){Text(label,Modifier.weight(1f),color=Am.OnDark,fontSize=12.sp);Text(fxParamText(p,params),color=Am.Caption,fontSize=12.sp)}\n"
        "                    }"
    )
    kt = rep(kt, kt_old, kt_new, 'kt selector')
    write(kt_path, kt)

    print('V21 OK: gpu-data.js (8 replaces), genesys-native-api.js (2), '
          'genesys-render-core.js (1), NativeWorkspace.kt (1)')


if __name__ == '__main__':
    main()
