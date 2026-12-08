#!/usr/bin/env python3
"""Genesys V14 — "Efeitos do After Effects: cor e luz" (overlay sobre V13).

Aplica sobre a arvore pos-V13 (HEAD e06f8ad9):
  - ui/gpu-data.js: 9 novas gpuDefinitions (ae-curves, ae-glow, ae-lumetri,
    sapphire-gradient-multi, sapphire-blur-mo-curves, bcc-glint,
    ae-black-white, ae-photo-filter, ae-apply-color-lut)
  - ui/effects-data.js: 3 novas entradas no catalogo novaCatalog
    (ae-curves, ae-black-white, ae-photo-filter; as outras 6 ja existem)
  - ui/ae-data.js (NOVO): tabela de mapeamento matchName do AE -> id Genesys
    (semente para o importador .ffx da V16; dado, nao logica de render)
  - ui/engine-host.html: carrega ae-data.js antes de genesys-native-api.js
  - ui/genesys-render-core.js: leitura de .cube (gpuCubeParse/gpuCubeTexture)
    + binding de textura source:"cube"
  - ui/genesys-native-api.js: validacao de textura .cube no fxParam +
    RPCs em lote effects.setParamsLive / effects.setParams
  - source/.../NativeWorkspace.kt: AeCurvesEditor (grafico de curva com
    pontos arrastaveis + presets), liveFxParams em lote, importador .cube
    no painel de parametros do Apply Color LUT

Nao toca em ui/index.html nem em .github/workflows/android.yml.
Uso: python3 ci/apply-v14.py source
"""
import json
import os
import sys

# ---------------------------------------------------------------- GLSL (V14)
# Regras do motor Genesys: "#version 300 es", precision highp, texture() (nao
# texture2D), "out vec4 fragColor" (nao gl_FragColor), lacos com limites
# constantes, sem nomear variavel como funcao nativa (mix/step/length...).

CURVES_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform sampler2D inputImg;
uniform float rgbP1x;
uniform float rgbP1y;
uniform float rgbP2x;
uniform float rgbP2y;
uniform float rP1x;
uniform float rP1y;
uniform float rP2x;
uniform float rP2y;
uniform float gP1x;
uniform float gP1y;
uniform float gP2x;
uniform float gP2y;
uniform float bP1x;
uniform float bP1y;
uniform float bP2x;
uniform float bP2y;
float aeCurve(float x,float x1,float y1,float x2,float y2){
    float ax=min(x1,x2);
    float ay=(x1<=x2)?y1:y2;
    float bx=max(x1,x2);
    float by=(x1<=x2)?y2:y1;
    ax=clamp(ax,0.0,1.0);
    bx=clamp(bx,0.0,1.0);
    if(bx-ax<0.0001)return clamp(x,0.0,1.0);
    if(x<=ax)return mix(0.0,ay,clamp(x/max(ax,0.0001),0.0,1.0));
    if(x>=bx)return mix(by,1.0,clamp((x-bx)/max(1.0-bx,0.0001),0.0,1.0));
    return mix(ay,by,(x-ax)/(bx-ax));
}
void main(){
    vec4 c=texture(inputImg,acScreenNorm);
    vec3 col=c.rgb;
    col.r=aeCurve(col.r,rgbP1x,rgbP1y,rgbP2x,rgbP2y);
    col.g=aeCurve(col.g,rgbP1x,rgbP1y,rgbP2x,rgbP2y);
    col.b=aeCurve(col.b,rgbP1x,rgbP1y,rgbP2x,rgbP2y);
    col.r=aeCurve(col.r,rP1x,rP1y,rP2x,rP2y);
    col.g=aeCurve(col.g,gP1x,gP1y,gP2x,gP2y);
    col.b=aeCurve(col.b,bP1x,bP1y,bP2x,bP2y);
    fragColor=vec4(clamp(col,0.0,1.0),c.a);
}
"""

# Glow do AE (ADBE Glo2). Referencia: ae-glow.xml do Nova (extraido do APK do
# Nova Editor 0.1125.0; a conta do AE foi reescrita no formato do Genesys).
# Desvios documentados em GENESYS_V14.md: blur gaussiano 5-tap no lugar do
# Deriche de 2a ordem do Nova; rampa de limiar pela luminancia (cor) e pelo
# alfa (modo alfa) — o XML usa cor 0 no modo alfa; cores A & B / mapa
# arbitrario e Color Looping nao implementados (pendencia herdada do Nova).
GLOW_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acTexelSize;
uniform float acEscalaDePixel;
uniform int acPass;
uniform sampler2D inputImg;
uniform sampler2D glowbuf;
uniform float threshold;
uniform float radius;
uniform float intensity;
uniform int basedOn;
uniform int composite;
uniform int operation;
uniform int dimensions;
const int SAMPLE_COUNT=5;
const float OFFSETS[5]=float[5](-3.2307692308,-1.3846153846,0.0,1.3846153846,3.2307692308);
const float WEIGHTS[5]=float[5](0.0702702703,0.3162162162,0.2270270270,0.3162162162,0.0702702703);
vec4 blur5(sampler2D s,vec2 dir){
    vec2 stepUv=dir*acTexelSize*(radius*acEscalaDePixel/4.0);
    vec4 sum=vec4(0.0);
    for(int i=0;i<SAMPLE_COUNT;i++){
        sum+=texture(s,acScreenNorm+stepUv*OFFSETS[i])*WEIGHTS[i];
    }
    return sum;
}
void main(){
    if(acPass==0){
        vec4 o=texture(inputImg,acScreenNorm);
        float t=threshold*2.55;
        float r;
        if(basedOn==0){
            r=clamp((o.a*255.0-(t-16.0))/32.0,0.0,1.0);
        }else{
            float lum=dot(o.rgb,vec3(0.2126,0.7152,0.0722));
            r=clamp((lum*255.0-(t-16.0))/32.0,0.0,1.0);
        }
        fragColor=vec4(o.rgb*r*o.a,o.a*r);
        return;
    }
    if(acPass==1){
        if(dimensions==2||radius<=0.0){
            fragColor=texture(glowbuf,acScreenNorm);
        }else{
            fragColor=blur5(glowbuf,vec2(1.0,0.0));
        }
        return;
    }
    vec4 g;
    if(dimensions==1||radius<=0.0){
        g=texture(glowbuf,acScreenNorm);
    }else{
        g=blur5(glowbuf,vec2(0.0,1.0));
    }
    vec4 o=texture(inputImg,acScreenNorm);
    g.rgb*=intensity;
    if(basedOn==0)g.a=min(g.a*intensity,1.0);
    g=clamp(g,0.0,1.0);
    g.rgb=min(g.rgb,vec3(g.a));
    vec4 r;
    if(operation==0){
        r=g;
    }else if(operation==1){
        r=o+g*(1.0-o.a);
    }else if(operation==2){
        float uniao=o.a+g.a-o.a*g.a;
        r=vec4(min(o.rgb+g.rgb,vec3(1.0)),uniao);
    }else{
        r=o+g-o*g;
    }
    if(composite==0)r=o+r*(1.0-o.a);
    else if(composite==1)r=r+o*(1.0-r.a);
    r=clamp(r,0.0,1.0);
    r.rgb=min(r.rgb,vec3(r.a));
    fragColor=r;
}
"""

# Lumetri Color (ADBE Lumetri): painel de cor completo num unico shader.
# Pipeline: exposicao -> contraste -> highlights/shadows/whites/blacks (mascara
# por luminancia) -> temperatura/matiz -> saturacao -> vibrance -> vinheta.
# Os ganhos 0,75 em highlights/shadows e os ganhos de temperatura/matiz sao
# aproximacoes calibradas (o Lumetri usa LUTs internas da Adobe).
LUMETRI_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform float acAspect;
uniform sampler2D inputImg;
uniform float exposure;
uniform float contrast;
uniform float highlights;
uniform float shadows;
uniform float whites;
uniform float blacks;
uniform float temperature;
uniform float tint;
uniform float saturation;
uniform float vibrance;
uniform float vignetteAmount;
uniform float vignetteMidpoint;
uniform float vignetteRoundness;
uniform float vignetteFeather;
void main(){
    vec4 c=texture(inputImg,acScreenNorm);
    vec3 col=c.rgb;
    col*=pow(2.0,exposure);
    col=(col-0.5)*(1.0+contrast/100.0)+0.5;
    float lum=dot(clamp(col,0.0,1.0),vec3(0.2126,0.7152,0.0722));
    float hl=smoothstep(0.5,1.0,lum);
    float sh=1.0-smoothstep(0.0,0.5,lum);
    float wh=smoothstep(0.6,1.0,lum);
    float bl=1.0-smoothstep(0.0,0.4,lum);
    col*=1.0+(highlights/100.0)*hl*0.75;
    col*=1.0+(shadows/100.0)*sh*0.75;
    col*=1.0+(whites/100.0)*wh;
    col*=1.0+(blacks/100.0)*bl;
    col=max(col,0.0);
    float t=temperature/100.0;
    col.r*=1.0+0.12*t;
    col.g*=1.0+0.02*t;
    col.b*=1.0-0.10*t;
    float tn=tint/100.0;
    col.r*=1.0+0.04*tn;
    col.g*=1.0-0.08*tn;
    col.b*=1.0+0.04*tn;
    lum=dot(clamp(col,0.0,1.0),vec3(0.2126,0.7152,0.0722));
    col=mix(vec3(lum),col,saturation/100.0);
    float mx=max(col.r,max(col.g,col.b));
    float mn=min(col.r,min(col.g,col.b));
    float sat=(mx>1e-4)?(mx-mn)/mx:0.0;
    col=mix(vec3(lum),col,1.0+clamp(vibrance/100.0,-1.0,1.0)*(1.0-sat));
    vec2 q=(acScreenNorm-0.5)*vec2(acAspect,1.0);
    float rr=length(q);
    float mid=0.2+0.6*(vignetteMidpoint/100.0);
    float feather=0.05+0.5*(vignetteFeather/100.0);
    float rf=1.0-(vignetteRoundness/100.0)*0.5;
    float vig=smoothstep(mid,mid+feather,rr*rf);
    col*=1.0-(vignetteAmount/100.0)*vig;
    fragColor=vec4(clamp(col,0.0,1.0),c.a);
}
"""

# S_GradientMulti: gradiente multi-ponto (estende o ae-4-color-gradient).
# 6 paradas; linear (angulo) ou radial (centro); saida gerada (nao compoe).
GRADIENT_MULTI_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform float acAspect;
uniform sampler2D inputImg;
uniform vec4 color1;
uniform vec4 color2;
uniform vec4 color3;
uniform vec4 color4;
uniform vec4 color5;
uniform vec4 color6;
uniform float pos1;
uniform float pos2;
uniform float pos3;
uniform float pos4;
uniform float pos5;
uniform float pos6;
uniform int gradientType;
uniform float angle;
uniform vec2 center;
uniform float opacity;
float seg(float a,float b,float x){
    float lo=min(a,b);
    float hi=max(a,b);
    return smoothstep(lo,hi+0.0001,x);
}
void main(){
    float gpos;
    if(gradientType==0){
        vec2 dir=vec2(cos(radians(angle)),sin(radians(angle)));
        gpos=clamp(dot(acScreenNorm-0.5,dir)+0.5,0.0,1.0);
    }else{
        gpos=clamp(length((acScreenNorm-center)*vec2(acAspect,1.0))*1.41421356,0.0,1.0);
    }
    vec3 g=color1.rgb;
    g=mix(g,color2.rgb,seg(pos1,pos2,gpos));
    g=mix(g,color3.rgb,seg(pos2,pos3,gpos));
    g=mix(g,color4.rgb,seg(pos3,pos4,gpos));
    g=mix(g,color5.rgb,seg(pos4,pos5,gpos));
    g=mix(g,color6.rgb,seg(pos5,pos6,gpos));
    fragColor=vec4(clamp(g,0.0,1.0),opacity/100.0);
}
"""

# S_BlurMoCurves: blur gaussiano 2 passes + LUT de curvas por canal (mesma
# matematica do ae-curves, sem o canal mestre RGB).
BLUR_MO_CURVES_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acTexelSize;
uniform float acEscalaDePixel;
uniform int acPass;
uniform sampler2D inputImg;
uniform sampler2D hblur;
uniform float blur;
uniform float rP1x;
uniform float rP1y;
uniform float rP2x;
uniform float rP2y;
uniform float gP1x;
uniform float gP1y;
uniform float gP2x;
uniform float gP2y;
uniform float bP1x;
uniform float bP1y;
uniform float bP2x;
uniform float bP2y;
uniform float mixAmount;
const int SAMPLE_COUNT=5;
const float OFFSETS[5]=float[5](-3.2307692308,-1.3846153846,0.0,1.3846153846,3.2307692308);
const float WEIGHTS[5]=float[5](0.0702702703,0.3162162162,0.2270270270,0.3162162162,0.0702702703);
float aeCurve(float x,float x1,float y1,float x2,float y2){
    float ax=min(x1,x2);
    float ay=(x1<=x2)?y1:y2;
    float bx=max(x1,x2);
    float by=(x1<=x2)?y2:y1;
    ax=clamp(ax,0.0,1.0);
    bx=clamp(bx,0.0,1.0);
    if(bx-ax<0.0001)return clamp(x,0.0,1.0);
    if(x<=ax)return mix(0.0,ay,clamp(x/max(ax,0.0001),0.0,1.0));
    if(x>=bx)return mix(by,1.0,clamp((x-bx)/max(1.0-bx,0.0001),0.0,1.0));
    return mix(ay,by,(x-ax)/(bx-ax));
}
vec4 blur5(sampler2D s,vec2 dir){
    vec2 stepUv=dir*acTexelSize*(blur*acEscalaDePixel/4.0);
    vec4 sum=vec4(0.0);
    for(int i=0;i<SAMPLE_COUNT;i++){
        sum+=texture(s,acScreenNorm+stepUv*OFFSETS[i])*WEIGHTS[i];
    }
    return sum;
}
void main(){
    if(acPass==0){
        if(blur<=0.0){ fragColor=texture(inputImg,acScreenNorm); return; }
        fragColor=blur5(inputImg,vec2(1.0,0.0));
        return;
    }
    vec4 c;
    if(blur<=0.0){ c=texture(hblur,acScreenNorm); }
    else { c=blur5(hblur,vec2(0.0,1.0)); }
    vec3 col=c.rgb;
    col.r=aeCurve(col.r,rP1x,rP1y,rP2x,rP2y);
    col.g=aeCurve(col.g,gP1x,gP1y,gP2x,gP2y);
    col.b=aeCurve(col.b,bP1x,bP1y,bP2x,bP2y);
    vec4 o=texture(inputImg,acScreenNorm);
    fragColor=vec4(mix(o.rgb,clamp(col,0.0,1.0),mixAmount/100.0),o.a);
}
"""

# BCC Glint: brilho em estrela nos highlights. Passe 0 isola os highlights
# (rampa do limiar); passe 1 amostra ate 8 raios x 10 passos x 2 lados
# (~80-160 taps tipicos; buffer em meia resolucao para segurar o custo).
GLINT_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acTexelSize;
uniform float acEscalaDePixel;
uniform int acPass;
uniform sampler2D inputImg;
uniform sampler2D glintbuf;
uniform float threshold;
uniform float intensity;
uniform float rayLength;
uniform int rayCount;
uniform float angle;
uniform vec4 glintColor;
void main(){
    if(acPass==0){
        vec4 o=texture(inputImg,acScreenNorm);
        float lum=dot(o.rgb,vec3(0.2126,0.7152,0.0722));
        float m=smoothstep(threshold,threshold+0.08,lum);
        fragColor=vec4(o.rgb*m,o.a*m);
        return;
    }
    vec4 o=texture(inputImg,acScreenNorm);
    if(rayLength<=0.0||intensity<=0.0){ fragColor=o; return; }
    vec3 acc=vec3(0.0);
    float len=rayLength*acEscalaDePixel;
    int n=max(rayCount,1);
    for(int d=0;d<8;d++){
        if(d>=n)break;
        float a=radians(angle)+float(d)*3.14159265/float(n);
        vec2 dir=vec2(cos(a),sin(a));
        vec3 s=vec3(0.0);
        float w=0.0;
        for(int i=1;i<=10;i++){
            float f=float(i)/10.0;
            float fall=(1.0-f)*(1.0-f);
            vec2 off=dir*acTexelSize*len*f;
            s+=texture(glintbuf,acScreenNorm+off).rgb*fall;
            s+=texture(glintbuf,acScreenNorm-off).rgb*fall;
            w+=2.0*fall;
        }
        acc+=s/max(w,0.0001);
    }
    vec3 glow=acc*glintColor.rgb*intensity;
    fragColor=vec4(clamp(o.rgb+glow,0.0,1.0),o.a);
}
"""

# Preto e branco (AE): fator por setor de matiz interpolado dos 6 sliders
# (convencao Photoshop/AE). Pixel acromatico fica neutro (fator 100) com
# transicao suave para chroma < 0,05 — sem isso um cinza viraria 40% (reds).
BLACK_WHITE_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform sampler2D inputImg;
uniform float reds;
uniform float yellows;
uniform float greens;
uniform float cyans;
uniform float blues;
uniform float magentas;
uniform vec4 tintColor;
uniform float tintAmount;
float bwFactor(float h){
    if(h<1.0)return mix(reds,yellows,h);
    if(h<2.0)return mix(yellows,greens,h-1.0);
    if(h<3.0)return mix(greens,cyans,h-2.0);
    if(h<4.0)return mix(cyans,blues,h-3.0);
    if(h<5.0)return mix(blues,magentas,h-4.0);
    return mix(magentas,reds,h-5.0);
}
void main(){
    vec4 c=texture(inputImg,acScreenNorm);
    vec3 col=c.rgb;
    float mx=max(col.r,max(col.g,col.b));
    float mn=min(col.r,min(col.g,col.b));
    float chroma=mx-mn;
    float hue=0.0;
    if(chroma>0.0001){
        if(mx==col.r)hue=mod((col.g-col.b)/chroma,6.0);
        else if(mx==col.g)hue=(col.b-col.r)/chroma+2.0;
        else hue=(col.r-col.g)/chroma+4.0;
    }
    float lum=dot(col,vec3(0.299,0.587,0.114));
    float f=mix(100.0,bwFactor(hue),smoothstep(0.0,0.05,chroma));
    float gray=clamp(lum*f/100.0,0.0,1.0);
    vec3 outc=mix(vec3(gray),tintColor.rgb*gray,tintAmount/100.0);
    fragColor=vec4(clamp(outc,0.0,1.0),c.a);
}
"""

# Filtro de foto (AE): tinge pela cor do filtro; preservar luminosidade usa a
# luminancia do filtro como referencia (metodo do Photoshop/AE).
PHOTO_FILTER_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform sampler2D inputImg;
uniform vec4 filterColor;
uniform float density;
uniform bool preserveLuminosity;
void main(){
    vec4 c=texture(inputImg,acScreenNorm);
    vec3 col=c.rgb;
    float flum=dot(filterColor.rgb,vec3(0.2126,0.7152,0.0722));
    vec3 filtered=col*(filterColor.rgb/max(flum,0.0001));
    if(preserveLuminosity){
        float lum=dot(col,vec3(0.2126,0.7152,0.0722));
        float fl=dot(filtered,vec3(0.2126,0.7152,0.0722));
        if(fl>0.0001)filtered*=lum/fl;
    }
    vec3 outc=mix(col,filtered,density/100.0);
    fragColor=vec4(clamp(outc,0.0,1.0),c.a);
}
"""

# Apply Color LUT (AE): amostra a Hald CLUT 32 (1024x32) construida a partir
# do texto .cube pelo gpuCubeTexture (render-core). Mesma matematica do
# nv-nodevideo-effect-lut (r*31+0,5)/1024 + tile/32, com interpolacao
# trilinear entre as fatias de azul.
LUT_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform sampler2D inputImg;
uniform sampler2D cubeData;
uniform float blend;
void main(){
    vec4 c=texture(inputImg,acScreenNorm);
    vec3 col=c.rgb;
    float bIdx=col.b*31.0;
    float bFrac=fract(bIdx);
    float bFloor=bIdx-bFrac;
    vec2 uv0=vec2((col.r*31.0+0.5)/1024.0+bFloor/32.0,(col.g*31.0+0.5)/32.0);
    vec2 uv1=vec2((col.r*31.0+0.5)/1024.0+min(bFloor+1.0,31.0)/32.0,(col.g*31.0+0.5)/32.0);
    vec3 l0=texture(cubeData,uv0).rgb;
    vec3 l1=texture(cubeData,uv1).rgb;
    vec3 lutCol=mix(l0,l1,bFrac);
    vec3 outc=mix(col,lutCol,blend/100.0);
    fragColor=vec4(clamp(outc,0.0,1.0),c.a);
}
"""


def _p(pid, tag, typ, value, label, mn, mx, step, group=None, options=None, source=None, scale=None):
    """Um parametro no formato do gpu-data.js (min/max/step sao strings)."""
    d = {"id": pid, "tag": tag, "type": typ, "value": value, "label": label,
         "min": str(mn), "max": str(mx), "step": str(step)}
    if group is not None:
        d["group"] = group
    if options is not None:
        d["options"] = options
    if source is not None:
        d["source"] = source
    if scale is not None:
        d["scale"] = scale
    return d


def _curve_params(prefix, group):
    """2 pontos moveis por canal (x,y) — mesma convenção do ae-curves."""
    return [
        _p(prefix + "P1x", "slider", "float", 0.25, prefix.upper() + " P1 X", "0", "1", "0.01", group),
        _p(prefix + "P1y", "slider", "float", 0.25, prefix.upper() + " P1 Y", "0", "1", "0.01", group),
        _p(prefix + "P2x", "slider", "float", 0.75, prefix.upper() + " P2 X", "0", "1", "0.01", group),
        _p(prefix + "P2y", "slider", "float", 0.75, prefix.upper() + " P2 Y", "0", "1", "0.01", group),
    ]


def _tex(pid, source="content"):
    return {"id": pid, "tag": "texture", "type": "sampler2D", "value": 0, "source": source}


# ------------------------------------------------------------------ defs V14
V14_DEFS = [
    {
        "id": "ae-curves",
        "name": "Curvas (AE)",
        "category": "Cor",
        "desc": "Curvas do After Effects: curva por canal (RGB, vermelho, verde e azul) como LUT 1D. Edite no grafico do painel de parametros ou nos sliders.",
        "params": [_tex("inputImg")] + _curve_params("rgb", "Curva RGB")
                    + _curve_params("r", "Curva vermelha") + _curve_params("g", "Curva verde")
                    + _curve_params("b", "Curva azul"),
        "frag": CURVES_FRAG,
    },
    {
        "id": "ae-glow",
        "name": "Brilho (AE)",
        "category": "Estilizar",
        "desc": "Glow do After Effects: brilho nos claros com limiar, raio, intensidade, base em alfa ou cor, composicao e operacao (somar/tela).",
        "params": [
            _tex("inputImg"),
            {"id": "glowbuf", "tag": "texture", "type": "sampler2D", "value": 0, "source": "buffer"},
            _p("threshold", "slider", "float", 60, "Limiar", "0", "100", "1"),
            _p("radius", "slider", "float", 10, "Raio", "0", "1000", "1"),
            _p("intensity", "slider", "float", 1, "Intensidade", "0", "4", "0.01"),
            _p("basedOn", "selector", "int", 1, "Baseado em", "0", "1", "1", None,
               "Canal alfa|Canais de cor"),
            _p("composite", "selector", "int", 1, "Composição", "0", "2", "1", None,
               "Por cima|Atrás|Nenhum"),
            _p("operation", "selector", "int", 2, "Operação", "0", "3", "1", None,
               "Nenhuma|Normal|Somar|Tela"),
            _p("dimensions", "selector", "int", 0, "Dimensões", "0", "2", "1", None,
               "Horizontal e vertical|Horizontal|Vertical"),
        ],
        "passes": [{"target": "glowbuf", "skipIfZero": None},
                   {"target": "glowbuf", "skipIfZero": None},
                   {"target": None, "skipIfZero": None}],
        "frag": GLOW_FRAG,
    },
    {
        "id": "ae-lumetri",
        "name": "Lumetri Color",
        "category": "Cor",
        "desc": "Lumetri Color do After Effects: correção básica, vibrance e vinheta num único shader.",
        "params": [
            _tex("inputImg"),
            _p("exposure", "slider", "float", 0, "Exposição", "-5", "5", "0.01", "Correção básica"),
            _p("contrast", "slider", "float", 0, "Contraste", "-100", "100", "1", "Correção básica"),
            _p("highlights", "slider", "float", 0, "Realces", "-100", "100", "1", "Correção básica"),
            _p("shadows", "slider", "float", 0, "Sombras", "-100", "100", "1", "Correção básica"),
            _p("whites", "slider", "float", 0, "Brancos", "-100", "100", "1", "Correção básica"),
            _p("blacks", "slider", "float", 0, "Pretos", "-100", "100", "1", "Correção básica"),
            _p("temperature", "slider", "float", 0, "Temperatura", "-100", "100", "1", "Correção básica"),
            _p("tint", "slider", "float", 0, "Matiz", "-100", "100", "1", "Correção básica"),
            _p("saturation", "slider", "float", 100, "Saturação", "0", "200", "1", "Correção básica"),
            _p("vibrance", "slider", "float", 0, "Vibrance", "-100", "100", "1", "Vibrance"),
            _p("vignetteAmount", "slider", "float", 0, "Quantidade", "-100", "100", "1", "Vinheta"),
            _p("vignetteMidpoint", "slider", "float", 50, "Ponto médio", "0", "100", "1", "Vinheta"),
            _p("vignetteRoundness", "slider", "float", 0, "Arredondamento", "-100", "100", "1", "Vinheta"),
            _p("vignetteFeather", "slider", "float", 50, "Difusão", "0", "100", "1", "Vinheta"),
        ],
        "frag": LUMETRI_FRAG,
    },
    {
        "id": "sapphire-gradient-multi",
        "name": "S_GradientMulti",
        "category": "Gerar",
        "desc": "Gradiente multi-ponto do Sapphire: 6 paradas de cor com posição, linear (ângulo) ou radial (centro). Gera o gradiente na camada.",
        "params": [
            _tex("inputImg"),
            _p("color1", "color", "vec4", [1, 1, 1, 1], "Cor 1", "0", "1", "0.01", "Paradas"),
            _p("pos1", "slider", "float", 0, "Posição 1", "0", "1", "0.01", "Paradas"),
            _p("color2", "color", "vec4", [1, 0, 0, 1], "Cor 2", "0", "1", "0.01", "Paradas"),
            _p("pos2", "slider", "float", 0.2, "Posição 2", "0", "1", "0.01", "Paradas"),
            _p("color3", "color", "vec4", [1, 1, 0, 1], "Cor 3", "0", "1", "0.01", "Paradas"),
            _p("pos3", "slider", "float", 0.4, "Posição 3", "0", "1", "0.01", "Paradas"),
            _p("color4", "color", "vec4", [0, 1, 0, 1], "Cor 4", "0", "1", "0.01", "Paradas"),
            _p("pos4", "slider", "float", 0.6, "Posição 4", "0", "1", "0.01", "Paradas"),
            _p("color5", "color", "vec4", [0, 0, 1, 1], "Cor 5", "0", "1", "0.01", "Paradas"),
            _p("pos5", "slider", "float", 0.8, "Posição 5", "0", "1", "0.01", "Paradas"),
            _p("color6", "color", "vec4", [0, 0, 0, 1], "Cor 6", "0", "1", "0.01", "Paradas"),
            _p("pos6", "slider", "float", 1, "Posição 6", "0", "1", "0.01", "Paradas"),
            _p("gradientType", "selector", "int", 0, "Tipo", "0", "1", "1", None, "Linear|Radial"),
            _p("angle", "slider", "float", 0, "Ângulo", "0", "360", "1"),
            _p("center", "point", "vec2", [0.5, 0.5], "Centro", "0", "1", "0.01"),
            _p("opacity", "slider", "float", 100, "Opacidade", "0", "100", "1"),
        ],
        "frag": GRADIENT_MULTI_FRAG,
    },
    {
        "id": "sapphire-blur-mo-curves",
        "name": "S_BlurMoCurves",
        "category": "Desfoque",
        "desc": "Blur com curvas por canal do Sapphire: desfoque gaussiano seguido de curva (LUT 1D) em vermelho, verde e azul.",
        "params": [
            _tex("inputImg"),
            {"id": "hblur", "tag": "texture", "type": "sampler2D", "value": 0, "source": "buffer"},
            _p("blur", "slider", "float", 8, "Desfoque", "0", "64", "0.1"),
            _p("mixAmount", "slider", "float", 100, "Mistura", "0", "100", "1"),
        ] + _curve_params("r", "Curva vermelha") + _curve_params("g", "Curva verde")
          + _curve_params("b", "Curva azul"),
        "passes": [{"target": "hblur", "skipIfZero": None},
                   {"target": None, "skipIfZero": None}],
        "frag": BLUR_MO_CURVES_FRAG,
    },
    {
        "id": "bcc-glint",
        "name": "BCC Glint",
        "category": "Estilizar",
        "desc": "Glint do Boris FX: brilho em estrela nos highlights — limiar, intensidade, comprimento e número de raios, ângulo e cor.",
        "params": [
            _tex("inputImg"),
            {"id": "glintbuf", "tag": "texture", "type": "sampler2D", "value": 0,
             "source": "buffer", "scale": 0.5},
            _p("threshold", "slider", "float", 0.6, "Limiar", "0", "1", "0.01"),
            _p("intensity", "slider", "float", 1, "Intensidade", "0", "4", "0.01"),
            _p("rayLength", "slider", "float", 60, "Comprimento do raio", "0", "200", "1"),
            _p("rayCount", "spinner", "int", 4, "Número de raios", "2", "8", "1"),
            _p("angle", "slider", "float", 0, "Ângulo", "0", "360", "1"),
            _p("glintColor", "color", "vec4", [1, 1, 1, 1], "Cor do brilho", "0", "1", "0.01"),
        ],
        "passes": [{"target": "glintbuf", "skipIfZero": None},
                   {"target": None, "skipIfZero": None}],
        "frag": GLINT_FRAG,
    },
    {
        "id": "ae-black-white",
        "name": "Preto e branco (AE)",
        "category": "Cor",
        "desc": "Preto e branco do After Effects: brilho por faixa de cor (vermelhos, amarelos, verdes, ciano, azuis, magenta) com tinta opcional.",
        "params": [
            _tex("inputImg"),
            _p("reds", "slider", "float", 40, "Vermelhos", "-200", "300", "1"),
            _p("yellows", "slider", "float", 60, "Amarelos", "-200", "300", "1"),
            _p("greens", "slider", "float", 40, "Verdes", "-200", "300", "1"),
            _p("cyans", "slider", "float", 60, "Ciano", "-200", "300", "1"),
            _p("blues", "slider", "float", 20, "Azuis", "-200", "300", "1"),
            _p("magentas", "slider", "float", 80, "Magenta", "-200", "300", "1"),
            _p("tintColor", "color", "vec4", [1, 1, 1, 1], "Cor da tinta", "0", "1", "0.01"),
            _p("tintAmount", "slider", "float", 0, "Quantidade da tinta", "0", "100", "1"),
        ],
        "frag": BLACK_WHITE_FRAG,
    },
    {
        "id": "ae-photo-filter",
        "name": "Filtro de foto (AE)",
        "category": "Cor",
        "desc": "Filtro de foto do After Effects: tinge a imagem com a cor do filtro, com densidade e preservação da luminosidade.",
        "params": [
            _tex("inputImg"),
            _p("filterColor", "color", "vec4", [1, 0.62, 0.1, 1], "Cor do filtro", "0", "1", "0.01"),
            _p("density", "slider", "float", 25, "Densidade", "0", "100", "1"),
            _p("preserveLuminosity", "switch", "bool", True, "Preservar luminosidade", "0", "1", "1"),
        ],
        "frag": PHOTO_FILTER_FRAG,
    },
    {
        "id": "ae-apply-color-lut",
        "name": "Apply Color LUT",
        "category": "Cor",
        "desc": "Apply Color LUT do After Effects: aplica um arquivo .cube (LUT 3D) importado pelo painel de parâmetros.",
        "params": [
            _tex("inputImg"),
            {"id": "cubeData", "tag": "texture", "type": "sampler2D", "value": 0, "source": "cube"},
            _p("blend", "slider", "float", 100, "Mistura", "0", "100", "1"),
        ],
        "frag": LUT_FRAG,
    },
]

# Novas entradas no catalogo novaCatalog (effects-data.js). As outras 6 da
# V14 ja existem no catalogo (ae-glow, ae-lumetri, sapphire-gradient-multi,
# sapphire-blur-mo-curves, bcc-glint, ae-apply-color-lut). thumb:false = sem
# miniatura gerada (os 3 nao tem fxthumb).
V14_CATALOG = [
    {"id": "ae-curves", "name": "Curvas (AE)", "en": "Curves (AE)", "category": "Cor",
     "source": "After Effects", "kind": "",
     "desc": "Curvas do After Effects: curva por canal (RGB, vermelho, verde e azul).",
     "thumb": False, "multi": False},
    {"id": "ae-black-white", "name": "Preto e branco (AE)", "en": "Black & White (AE)",
     "category": "Cor", "source": "After Effects", "kind": "",
     "desc": "Preto e branco do After Effects: brilho por faixa de cor com tinta opcional.",
     "thumb": False, "multi": False},
    {"id": "ae-photo-filter", "name": "Filtro de foto (AE)", "en": "Photo Filter (AE)",
     "category": "Cor", "source": "After Effects", "kind": "",
     "desc": "Filtro de foto do After Effects: tinge a imagem com densidade e preservação da luminosidade.",
     "thumb": False, "multi": False},
]

# ------------------------------------------------------- tabela AE (V14)
# Tabela de mapeamento matchName do After Effects -> id Genesys + parametros.
# E' DADO, nao logica de render — a V16 (importador .ffx) reusa esta tabela
# sem duplicar. Convenções (documentadas tambem no cabecalho do .js):
#   params: { "Nome do parametro no AE": {to, scale?, offset?, options?, kind?, note?} }
#     to: id do parametro Genesys; scale/offset: valor = clamp(ae*scale+offset)
#     options: {"Nome da opcao no AE": indice no Genesys} — SEMPRE por nome,
#       nunca por indice do AE (a ordem pode diferir); opcao ausente = ignorar
#       com aviso. to:null = parametro conhecido sem equivalente (ignorar com
#       aviso). kind:"file" = referencia a arquivo (.cube); kind:"layer" =
#       referencia a outra camada (o importador resolve ou avisa).
#     to pode ser uma LISTA de ids quando o valor do AE e' um array na mesma
#     ordem (ex.: as 4 alças de faixa do Hue/Saturation).
#   params:null = id mapeado, mapa de parametros pendente de amostras .ffx.
#   curves: canal -> [ids dos sliders] (só ae-curves).
#   layer:true = nao e' efeito: mapeia para a transformacao da camada.
AE_DATA_JS = r'''// Genesys V14 — tabela de mapeamento matchName do After Effects -> id Genesys.
// Semente para o importador .ffx da V16. E' DADO, nao logica de render.
// Convenções:
//   params: { "Nome do parametro no AE": {to, scale?, offset?, options?, kind?, note?} }
//     to: id do parametro Genesys; valor = clamp(ae*scale + offset) (scale=1, offset=0)
//     options: {"Nome da opcao no AE": indice no Genesys} — SEMPRE por nome, nunca
//       por indice do AE; opcao ausente do mapa = ignorar com aviso.
//     to:null = parametro conhecido sem equivalente no Genesys (ignorar com aviso).
//     kind:"file" = referencia a arquivo (.cube); kind:"layer" = referencia a camada.
//     to pode ser uma LISTA de ids quando o valor do AE e' um array na mesma ordem.
//   params:null = id mapeado, mapa de parametros pendente de amostras .ffx reais.
//   curves: canal -> [ids dos sliders] (so ae-curves).
//   layer:true = nao e' efeito: mapeia para a transformacao da camada.
// Os nomes de parametro do AE sao os nomes de exibicao padrao do After Effects;
// a V16 valida cada nome contra arquivos .ffx reais antes de confiar no mapa.
const aeEffectMap = {
  "ADBE CurvesCustom": {id:"ae-curves", params:null, curves:{RGB:["rgbP1x","rgbP1y","rgbP2x","rgbP2y"], Red:["rP1x","rP1y","rP2x","rP2y"], Green:["gP1x","gP1y","gP2x","gP2y"], Blue:["bP1x","bP1y","bP2x","bP2y"]}, note:"A curva do AE tem N pontos por canal; o Genesys usa 2 pontos moveis por canal — o importador amostra a curva do AE em x=0,25 e x=0,75 (extremos fixos em (0,0) e (1,1))."},
  "ADBE Glo2": {id:"ae-glow", params:{"Glow Threshold":{to:"threshold", scale:0.39215686}, "Glow Radius":{to:"radius"}, "Glow Intensity":{to:"intensity"}, "Glow Colors":{to:null, note:"A & B Colors e Arbitrary Map nao implementados (mesma pendencia do Nova)"}, "Color Looping":{to:null, note:"nao implementado"}, "Color A":{to:null, note:"sem equivalente (ver Glow Colors)"}, "Color B":{to:null, note:"sem equivalente (ver Glow Colors)"}, "Glow Based On":{to:"basedOn", options:{"Alpha Channel":0, "Color Channels":1}}, "Composite Original":{to:"composite", options:{"On Top":0, "Behind":1, "None":2}}, "Glow Operation":{to:"operation", options:{"None":0, "Normal":1, "Add":2, "Screen":3}}, "Glow Dimensions":{to:"dimensions", options:{"Horizontal and Vertical":0, "Horizontal":1, "Vertical":2}}}},
  "ADBE Lumetri": {id:"ae-lumetri", params:{Exposure:{to:"exposure"}, Contrast:{to:"contrast"}, Highlights:{to:"highlights"}, Shadows:{to:"shadows"}, Whites:{to:"whites"}, Blacks:{to:"blacks"}, Temperature:{to:"temperature"}, Tint:{to:"tint"}, Saturation:{to:"saturation"}, Vibrance:{to:"vibrance"}, Amount:{to:"vignetteAmount"}, Midpoint:{to:"vignetteMidpoint"}, Roundness:{to:"vignetteRoundness"}, Feather:{to:"vignetteFeather"}}, note:"So Basic Correction + Vibrance + Vignette. Secoes Creative, HSL Secondary, Color Wheels e Curves do Lumetri nao implementadas nesta versao. Os nomes Amount/Midpoint/Roundness/Feather sao os do grupo Vinheta — confirmar contra amostra .ffx na V16."},
  "S_GradientMulti": {id:"sapphire-gradient-multi", params:null, note:"Nomes dos parametros do S_GradientMulti no .ffx pendentes de amostra (o efeito usa 6 paradas de cor + posicao, tipo linear/radial, angulo, centro e opacidade)."},
  "S_BlurMoCurves": {id:"sapphire-blur-mo-curves", params:null, note:"Estrutura das curvas do S_BlurMoCurves no .ffx pendente de amostra."},
  "BCC Glint": {id:"bcc-glint", params:null, note:"Nomes dos parametros do BCC Glint no .ffx pendentes de amostra."},
  "ADBE Black & White": {id:"ae-black-white", params:{Reds:{to:"reds"}, Yellows:{to:"yellows"}, Greens:{to:"greens"}, Cyans:{to:"cyans"}, Blues:{to:"blues"}, Magentas:{to:"magentas"}}, note:"A tinta (tintColor/tintAmount) e' extra do Genesys — o Black & White do AE nao tem tinta."},
  "ADBE Photo Filter": {id:"ae-photo-filter", params:{Filter:{to:null, note:"o preset de filtro do AE (Warming 85 etc.) escolhe a cor — o importador pode converter o nome do preset para a cor do filtro"}, Color:{to:"filterColor"}, Density:{to:"density"}, "Preserve Luminosity":{to:"preserveLuminosity"}}},
  "ADBE Apply Color LUT": {id:"ae-apply-color-lut", params:{LUT:{to:"cubeData", kind:"file", note:"o .ffx guarda o caminho do .cube — o importador precisa do arquivo"}}},
  "ADBE Pro Levels2": {id:"ae-levels", params:{Channel:{to:"channel", options:{RGB:0, Red:1, Green:2, Blue:3, Alpha:4}}, "Input Black":{to:"inputBlack", scale:0.0039215686}, "Input White":{to:"inputWhite", scale:0.0039215686}, Gamma:{to:"gamma"}, "Output Black":{to:"outputBlack", scale:0.0039215686}, "Output White":{to:"outputWhite", scale:0.0039215686}}},
  "ADBE HUE SATURATION": {id:"ae-hue-saturation", params:{"Master Hue":{to:"masterHue"}, "Master Saturation":{to:"masterSaturation"}, "Master Lightness":{to:"masterLightness"}, Colorize:{to:"colorize"}, "Colorize Hue":{to:"colorizeHue"}, "Colorize Saturation":{to:"colorizeSaturation"}, "Colorize Lightness":{to:"colorizeLightness"}, "Reds Hue":{to:"redsHue"}, "Reds Saturation":{to:"redsSaturation"}, "Reds Lightness":{to:"redsLightness"}, "Reds Range":{to:["redsRange0","redsRange1","redsRange2","redsRange3"]}, "Yellows Hue":{to:"yellowsHue"}, "Yellows Saturation":{to:"yellowsSaturation"}, "Yellows Lightness":{to:"yellowsLightness"}, "Yellows Range":{to:["yellowsRange0","yellowsRange1","yellowsRange2","yellowsRange3"]}, "Greens Hue":{to:"greensHue"}, "Greens Saturation":{to:"greensSaturation"}, "Greens Lightness":{to:"greensLightness"}, "Greens Range":{to:["greensRange0","greensRange1","greensRange2","greensRange3"]}, "Cyans Hue":{to:"cyansHue"}, "Cyans Saturation":{to:"cyansSaturation"}, "Cyans Lightness":{to:"cyansLightness"}, "Cyans Range":{to:["cyansRange0","cyansRange1","cyansRange2","cyansRange3"]}, "Blues Hue":{to:"bluesHue"}, "Blues Saturation":{to:"bluesSaturation"}, "Blues Lightness":{to:"bluesLightness"}, "Blues Range":{to:["bluesRange0","bluesRange1","bluesRange2","bluesRange3"]}, "Magentas Hue":{to:"magentasHue"}, "Magentas Saturation":{to:"magentasSaturation"}, "Magentas Lightness":{to:"magentasLightness"}, "Magentas Range":{to:["magentasRange0","magentasRange1","magentasRange2","magentasRange3"]}}, note:"As faixas padrao do Genesys sao iguais as do AE (ex.: vermelhos 315/345/15/45) — presets sem faixa alterada importam exatos."},
  "ADBE Brightness & Contrast 2": {id:"brightness-contrast", params:{Brightness:{to:"brightness", scale:0.01}, Contrast:{to:"contrast", scale:0.01}}, note:"AE Contrast -100..0 clampa no minimo 0 do Genesys (o shader usa contraste+1 como multiplicador; neutro 0 nos dois)."},
  "ADBE Exposure2": {id:"exposure", params:{Exposure:{to:"stops"}, Offset:{to:"offset"}, "Gamma Correction":{to:"gama"}}, note:"Espaco de cor (espaco) e rolloff nao tem equivalente no AE — ficam no padrao."},
  "ADBE Vibrance": {id:"vibrance", params:{Vibrance:{to:"vibranceF", scale:0.01}, Saturation:{to:"saturationF", scale:0.01}}, note:"Neutro 0 nos dois lados (o padrao 0,4 do Genesys e' um 'look', nao o neutro). skinProtect nao existe no AE — fica no padrao 0,5."},
  "ADBE Tint": {id:"ae-tint", params:{"Map Black To":{to:"mapBlackTo"}, "Map White To":{to:"mapWhiteTo"}, "Amount to Tint":{to:"amountToTint"}}},
  "ADBE Tritone": {id:"ae-tritone", params:{Highlights:{to:"highlights"}, Midtones:{to:"midtones"}, Shadows:{to:"shadows"}, "Blend With Original":{to:"blendWithOriginal"}}},
  "ADBE Invert": {id:"ae-invert", params:{Channel:{to:"channel", options:{RGB:0, Red:1, Green:2, Blue:3, Hue:5, Lightness:6, Saturation:7, Y:9, I:10, Q:11, Alpha:12}}, "Blend With Original":{to:"blendWithOriginal"}}, note:"Y do AE -> Luminance (9) e' aproximacao; I/Q -> In Phase/Quadrature Chrominance (10/11). R-Y e B-Y nao tem equivalente (o Genesys tem HLS/YIQ no lugar)."},
  "ADBE Fill": {id:"ae-fill", params:{"Fill Color":{to:"color"}, Invert:{to:"invert"}, Opacity:{to:"opacity", scale:0.01}, "Horizontal Feather":{to:null, note:"o Genesys nao tem feather no Fill"}, "Vertical Feather":{to:null, note:"o Genesys nao tem feather no Fill"}}},
  "ADBE Channel Mixer": {id:"channel-mixer", params:{"Red-Red":{to:"rr", scale:0.01}, "Red-Green":{to:"rg", scale:0.01}, "Red-Blue":{to:"rb", scale:0.01}, "Red-Const":{to:null, note:"o Genesys nao tem offset constante por canal"}, "Green-Red":{to:"gr", scale:0.01}, "Green-Green":{to:"gg", scale:0.01}, "Green-Blue":{to:"gb", scale:0.01}, "Green-Const":{to:null, note:"o Genesys nao tem offset constante por canal"}, "Blue-Red":{to:"br", scale:0.01}, "Blue-Green":{to:"bg", scale:0.01}, "Blue-Blue":{to:"bb", scale:0.01}, "Blue-Const":{to:null, note:"o Genesys nao tem offset constante por canal"}, Monochrome:{to:"monochrome"}}, note:"preserveLuma nao existe no AE — fica no padrao (true)."},
  "ADBE Colorama": {id:"toji-colorama", params:null, note:"O Colorama do AE tem controles proprios (ciclo de cor, saida, modificar) — o toji-colorama e' ruido fractal colorido, modelo diferente."},
  "ADBE Change Color": {id:"replace-color", params:{"Color to Change":{to:"from"}, "Change To":{to:"to"}, "Matching Tolerance":{to:"tolerance", scale:0.0039215686}, "Matching Softness":{to:"softness", scale:0.0039215686}, Change:{to:null, note:"o Genesys troca a cor inteira — as transformacoes HSL do AE nao tem equivalente"}, "Hue Transform":{to:null, note:"sem equivalente"}, "Lightness Transform":{to:null, note:"sem equivalente"}, "Saturation Transform":{to:null, note:"sem equivalente"}, "Match Colors":{to:null, note:"o Genesys sempre casa por RGB"}}},
  "ADBE Leave Color": {id:"blurr-leave-color", params:{"Amount to Decolor":{to:"desat", scale:0.01}, "Color to Leave":{to:"target"}, Tolerance:{to:"tolerance", scale:0.0019607843}, "Edge Softness":{to:"softness", scale:0.0019607843}, "Match Colors":{to:null, note:"o Genesys sempre casa por RGB"}}},
  "ADBE Gaussian Blur 2": {id:"gaussian-blur", params:{Blurriness:{to:"radius", scale:0.064}, "Blur Dimensions":{to:null, note:"o Genesys sempre desfoca H+V"}, "Repeat Edge Pixels":{to:null, note:"o Genesys nao tem repetir borda"}}},
  "ADBE Box Blur2": {id:"toji-skexnxxboxblurplus", params:null, note:"Modelo de parametros do Box Blur+ difere do Fast Box Blur do AE (strength/fill vs raio/iteracoes)."},
  "ADBE Directional Blur": {id:"ae-directional-blur", params:{Direction:{to:"direction"}, "Blur Length":{to:"blurLength"}}},
  "ADBE Radial Blur": {id:"ae-radial-blur", params:{Type:{to:"tipo", options:{"Straight Zoom":1, Twirl:0, Zoom:1}}, Amount:{to:"amount"}, Center:{to:"center"}}, note:"Straight Zoom e Zoom caem no mesmo tipo do Genesys (Zoom)."},
  "ADBE Camera Lens Blur": {id:"toji-Acaneralensblur", params:null, note:"Modelo de parametros do lens blur Toji difere do Camera Lens Blur do AE."},
  "ADBE Compound Blur": {id:"compound-blur", params:{"Blur Layer":{to:null, kind:"layer", note:"o importador mapeia a camada de referencia ou avisa que foi descartada"}, "Maximum Blur":{to:"maxBlur", scale:0.16}, "Stretch Map to Fit":{to:null, note:"o Genesys nao tem esticar mapa"}, "Invert Blur":{to:"invertBlur"}}, note:"Escala de Maximum Blur supondo 0-1000 no AE — confirmar contra amostra .ffx na V16."},
  "CC Vector Blur": {id:"cc-vector-blur", params:{Type:{to:"tipo", options:{Natural:0, "Constant Length":1, Perpendicular:2, "Direction Center":3, "Direction Fading":4}}, Amount:{to:"amount"}, "Angle Offset":{to:"angleOffset"}, Ridge:{to:"ridge"}, "Map Property":{to:"mapProperty", options:{Red:0, Green:1, Blue:2, Alpha:3, Luminance:4, Lightness:5, Hue:6, Saturation:7}}, "Map Softness":{to:"mapSoftness"}}},
  "BCC Pyramid Blur": {id:"bcc-pyramid-blur", params:{"Horizontal Blur":{to:"horizontalBlur"}, "Vertical Blur":{to:"verticalBlur"}, "Mix with Original":{to:"mixWithOriginal", scale:0.01}, "Blur Quality":{to:null, note:"o Genesys nao tem qualidade de blur"}, "Blur Alpha":{to:null, note:"o Genesys sempre desfoca o alfa"}, "Mirror Edge":{to:null, note:"o Genesys nao tem espelhar borda"}}, note:"Nomes Horizontal/Vertical Blur a confirmar contra amostra .ffx na V16."},
  "BCC Lens Blur": {id:"bcc-lens-blur", params:null, note:"Modelo de parametros do BCC Lens Blur (iris, bokeh) difere da reimplementacao do Genesys."},
  "ADBE Drop Shadow": {id:"drop-shadow", params:{"Shadow Color":{to:"shadowColor"}, Opacity:{to:"opacity", scale:0.01}, Direction:{to:"angle"}, Distance:{to:"reach"}, Softness:{to:"softness"}, "Shadow Only":{to:"shadowOnly"}}},
  "ADBE Turbulent Displace": {id:"am-turbulent-displace", params:{Amount:{to:"intensity", scale:0.0025}, Size:{to:"scale", scale:0.1}, Complexity:{to:"octaves"}, Evolution:{to:"evolution"}, Offset:{to:"position"}, Displacement:{to:null, note:"Twist/Bulge/etc. nao tem equivalente no Genesys"}, Pinning:{to:null, note:"o Genesys nao tem fixar bordas"}, "Resize Layer":{to:null, note:"o Genesys nao redimensiona a camada"}, Antialiasing:{to:null, note:"o Genesys nao tem antialiasing no displace"}}, note:"Parcial — Amount (100->0,25) e Size (10->1) sao escalas calibradas pelo padrao; confirmar com amostra .ffx na V16."},
  "CC Light Sweep": {id:"light-sweep", params:{Center:{to:"center"}, Direction:{to:"direction"}, "Sweep Intensity":{to:"sweepIntensity", scale:0.05}, "Edge Intensity":{to:"edgeIntensity", scale:0.05}, "Edge Thickness":{to:"edgeThickness", scale:0.15}, Width:{to:"width", scale:0.01}, "Sweep Time":{to:null, note:"o Genesys nao tem tempo de varredura — anime o centro por keyframes"}}, note:"Parcial — escalas de intensidade/espessura/largura aproximadas; confirmar com amostra na V16."},
  "CC Particle World": {id:"cc-particle-world", params:null, note:"Implementacao 2D propria com modelo de parametros diferente do CC Particle World do AE (rate/life/velocity/gravity/birth-death size e cor)."},
  "ADBE Mosaic": {id:"capcut-mosaic", params:null, note:"O capcut-mosaic tem so o tamanho do mosaico — o Mosaic do AE tem blocos horizontais/verticais e nitidez."},
  "ADBE Sharpen": {id:"sharpen", params:{"Sharpen Amount":{to:"amount", scale:0.05}}, note:"O Sharpen do AE nao tem raio (matriz 3x3 fixa) — o raio do Genesys fica no padrao."},
  "ADBE Unsharp Mask": {id:"am-unsharp-mask", params:{Amount:{to:"amount", scale:0.004}, Radius:{to:null, note:"o Genesys nao tem raio no unsharp mask"}, Threshold:{to:"threshold", scale:0.0039215686}}, note:"strength do Genesys nao tem equivalente no AE — fica no padrao."},
  "ADBE Find Edges": {id:"edge-detect", params:{Invert:{to:null, note:"o Genesys nao tem inverter — use ae-invert depois"}, "Blend With Original":{to:null, note:"o Genesys nao tem mistura com o original"}}, note:"Nenhum parametro transfere — espessura/ganho/cores sao proprios do Genesys."},
  "ADBE Cartoon": {id:"toji-cartoon", params:null, note:"Modelo de parametros do cartoon Toji difere do Cartoon do AE."},
  "ADBE Roughen Edges": {id:"roughen-edges", params:{Border:{to:"border", scale:0.12}, "Edge Sharpness":{to:"sharpness", scale:0.125}, Complexity:{to:"octaves"}, Evolution:{to:"evolution", scale:0.02}, Scale:{to:"scale", scale:0.006}, "Edge Type":{to:null, note:"Roughen/Rusty/etc. nao tem equivalente"}, "Fractal Influence":{to:null, note:"o Genesys nao tem influencia fractal"}, "Stretch Width or Height":{to:null, note:"o Genesys nao tem esticar"}, "Offset (Turbulence)":{to:null, note:"o Genesys nao tem offset de turbulencia"}, Opacity:{to:null, note:"o Genesys nao tem opacidade no roughen"}}, note:"Escalas aproximadas (os padroes nao batem: AE Border 50 -> Genesys 6) — confirmar com amostra na V16."},
  "ADBE Noise2": {id:"noise", params:{"Amount of Noise":{to:"amount", scale:0.01}, "Noise Type":{to:"noiseType", options:{Uniform:0, Squared:1}}, Clipping:{to:"clipping"}}, note:"Squared do AE -> Gaussiano (1) e' aproximacao — o Genesys nao tem Squared."},
  "ADBE Posterize": {id:"am-posterize", params:{Level:{to:"stepCount"}}, note:"offset do Genesys nao existe no AE — fica no padrao."},
  "ADBE Threshold": {id:"threshold", params:{Level:{to:"level", scale:0.0039215686}}, note:"softness e cores escura/clara sao extras do Genesys."},
  "ADBE Solarize": {id:"solarize", params:{Threshold:{to:"level"}}, note:"softness e canais sao extras do Genesys."},
  "CC Composite": {id:"cc-composite", params:{"Composite Original":{to:"compositeOriginal", options:{Copy:0, Behind:1, "In front":2, Darken:3, Multiply:4, "Linear Burn":5, "Color Burn":6, "Classic Color Burn":7, Add:8, Lighten:9, Screen:10, "Linear Dodge":11, "Color Dodge":12, "Classic Color Dodge":13, Overlay:14, "Soft Light":15, "Hard Light":16, "Linear Light":17, "Vivid Light":18, "Pin Light":19, "Hard Mix":20, Difference:21, "Classic Difference":22, Exclusion:23, Hue:24, Saturation:25, Color:26, Luminosity:27, "Stencil Alpha":28, "Stencil Luma":29, "Silhouette Alpha":30, "Silhouette Luma":31, "Add Alpha":32, "Luminescent Premul":33}}, Opacity:{to:"opacity", scale:0.01}, "RGB Only":{to:"rgbOnly"}}},
  "CC Toner": {id:"cc-toner", params:{Tones:{to:"tones", options:{Duotone:0, Tritone:1, Pentone:2, Solid:3}}, Highlights:{to:"highlights"}, Midtones:{to:"midtones"}, Shadows:{to:"shadows"}, "Blend With Original":{to:"blendOriginal", scale:0.01}}, note:"brights/darktones do Genesys nao existem no AE — ficam no padrao."},
  "CC Jaws": {id:"cc-jaws", params:{Completion:{to:"completion"}, Center:{to:"center"}, Direction:{to:"direction"}, Height:{to:"height"}, Width:{to:"width"}, Shape:{to:"shape", options:{Teeth:0, "Robot Jaw":1, Blocks:2, Waves:3}}}, note:"Nomes das opcoes de Shape a confirmar contra amostra .ffx na V16."},
  "BCC Fast Film Glow": {id:"bcc-fast-film-glow", params:{Threshold:{to:"threshold", scale:0.01}, Radius:{to:"radius", scale:0.6}, Intensity:{to:"intensity"}, Warmth:{to:"warmth", scale:0.01}}, note:"Escalas BCC a confirmar contra amostra .ffx na V16."},
  "BCC Ultra Glow": {id:"bcc-ultra-glow", params:{Threshold:{to:"threshold", scale:0.01}, Radius:{to:"radius", scale:0.8}, Spread:{to:"spread", scale:0.1}, Intensity:{to:"intensity"}, "Color A":{to:"colorA"}, "Color B":{to:"colorB"}}, note:"Escalas BCC a confirmar contra amostra .ffx na V16."},
  "S_Glow": {id:"sapphire-glow", params:{Brightness:{to:"brightness"}, Color:{to:"color"}, Threshold:{to:"threshold"}, "Threshold Add Color":{to:"thresholdAddColor"}, "Glow Width":{to:"glowWidth"}, "Width X":{to:"widthX"}, "Width Y":{to:"widthY"}, "Width Red":{to:"widthRed"}, "Width Green":{to:"widthGreen"}, "Width Blue":{to:"widthBlue"}, Subpixel:{to:"subpixel"}, Show:{to:"show", options:{Result:0, Threshold:1}}, Combine:{to:"combine", options:{Mult:0, Add:1, Screen:2, Difference:3, Overlay:4}}, "Edge Mode":{to:"edgeMode", options:{Transparent:0, Reflect:1}}, "Affect Alpha":{to:"affectAlpha"}, "Glow From Alpha":{to:"glowFromAlpha"}, "Glow Under Source":{to:"glowUnderSource"}, "Source Opacity":{to:"sourceOpacity"}}, note:"Escalas Sapphire (Brightness, Glow Width) a confirmar contra amostra .ffx na V16."},
  "ADBE Wave Warp": {id:"ae-wave-warp", params:{"Wave Type":{to:"waveType", options:{Sine:0, Square:1, Triangle:2, Sawtooth:3, Circle:4, Semicircle:5, Uncircle:6, Noise:7, "Smooth Noise":8}}, "Wave Height":{to:"waveHeight"}, "Wave Width":{to:"waveWidth"}, Direction:{to:"direction"}, "Wave Speed":{to:"waveSpeed"}, Pinning:{to:"pinning", options:{None:0, "All Edges":1, Center:2, "Left Edge":3, "Top Edge":4, "Right Edge":5, "Bottom Edge":6, "Horizontal Edges":7, "Vertical Edges":8}}, Phase:{to:"phase"}, Antialiasing:{to:"antialiasing", options:{Low:0, Medium:1, High:2}}}},
  "ADBE Displacement Map": {id:"ae-displacement-map", params:{"Displacement Map Layer":{to:null, kind:"layer", note:"o importador mapeia a camada de referencia ou avisa que foi descartada"}, "Use For Horizontal Displacement":{to:"useForHorizontal", options:{Luminance:4, Red:0, Green:1, Blue:2, Alpha:3, Hue:5, Lightness:6, Saturation:7}}, "Max Horizontal Displacement":{to:"maxHorizontal"}, "Use For Vertical Displacement":{to:"useForVertical", options:{Luminance:4, Red:0, Green:1, Blue:2, Alpha:3, Hue:5, Lightness:6, Saturation:7}}, "Max Vertical Displacement":{to:"maxVertical"}, "Displacement Map Behavior":{to:"mapBehavior", options:{"Center Map":0, "Stretch Map to Fit":1, "Tile Map":2}}, "Wrap Pixels Around":{to:"wrapPixels"}, "Expand Output":{to:"expandOutput"}}},
  "ADBE Twirl": {id:"ae-twirl", params:{Angle:{to:"angle"}, "Twirl Radius":{to:"twirlRadius"}, "Twirl Center":{to:"twirlCenter"}}},
  "ADBE Optics Compensation": {id:"ae-optics-compensation", params:{"Field Of View":{to:"fov"}, "Reverse Lens Distortion":{to:"reverse"}, "FOV Orientation":{to:"fovOrientation", options:{Horizontal:0, Vertical:1, Diagonal:2}}, "View Center":{to:"viewCenter"}, "Optimal Pixels":{to:null, note:"o Genesys nao tem pixels otimos"}}},
  "ADBE Mirror": {id:"mirror", params:{"Reflection Center":{to:"center"}, "Reflection Angle":{to:"rotation"}}, note:"mode/slices do Genesys (quadrantes/caleidoscopio) nao existem no Mirror do AE — ficam no padrao."},
  "ADBE Polar Coordinates": {id:"polar-coordinates", params:{Interpolation:{to:"amount", scale:0.01}, "Type of Conversion":{to:"direction", options:{"Rect to Polar":0, "Polar to Rect":1}}}, note:"center/spin/zoom sao extras do Genesys."},
  "ADBE Ripple": {id:"ripple", params:{Radius:{to:"radius", scale:0.002}, Center:{to:"center"}, "Wave Speed":{to:"speed"}, "Wave Width":{to:null, note:"o Genesys usa frequencia (ondas por unidade) — a conversao depende da resolucao da camada"}, "Wave Height":{to:"amplitude", scale:0.1}}, note:"Escalas de Radius/Wave Height aproximadas — confirmar com amostra na V16."},
  "ADBE Spherize": {id:"bulge", params:{Radius:{to:"radius"}, "Center of Sphere":{to:"center"}}, note:"O Spherize do AE nao tem forca separada — o strength do Genesys fica no padrao."},
  "ADBE Bulge": {id:"bulge", params:{"Horizontal Radius":{to:"radius", scale:0.01}, "Vertical Radius":{to:null, note:"o Genesys usa raio unico (usa o horizontal)"}, "Bulge Height":{to:"strength", scale:0.02}, "Bulge Center":{to:"center"}, "Taper Radius":{to:null, note:"o Genesys nao tem afunilar"}, Antialiasing:{to:null, note:"o Genesys nao tem antialiasing no bulge"}}},
  "ADBE Magnify": {id:"magnify", params:{Center:{to:"center"}, Size:{to:"radius", scale:0.008}, Magnification:{to:"amount", scale:0.06}, Feather:{to:"feather", scale:0.009}, Shape:{to:null, note:"o Genesys nao tem forma quadrada"}, Opacity:{to:null, note:"o Genesys nao tem opacidade no magnify"}, "Resize Layer":{to:null, note:"o Genesys nao redimensiona a camada"}, Scaling:{to:null, note:"o Genesys nao tem modo de escala"}, "Blending Mode":{to:null, note:"o Genesys nao tem blend no magnify"}, Link:{to:null, note:"o Genesys nao tem vincular tamanho/ampliacao"}}, note:"Escalas de Size/Magnification/Feather aproximadas — confirmar com amostra na V16."},
  "ADBE Offset": {id:"offset", params:{"Shift Center To":{to:"shiftCenterTo"}, "Blend With Original":{to:"blendWithOriginal"}}},
  "ADBE Motion Tile": {id:"motion-tile", params:{"Output Width":{to:"outputWidth"}, "Output Height":{to:"outputHeight"}, "Tile Center":{to:"tileCenter"}, "Tile Width":{to:"tileWidth"}, "Tile Height":{to:"tileHeight"}, "Mirror Edges":{to:"mirrorEdges"}, Phase:{to:"phase"}}, note:"horizontalPhase e' extra do Genesys."},
  "ADBE Corner Pin": {id:"corner-pin", params:{"Upper Left":{to:"topLeft"}, "Upper Right":{to:"topRight"}, "Lower Left":{to:"bottomLeft"}, "Lower Right":{to:"bottomRight"}}, note:"showOutside e' extra do Genesys."},
  "ADBE 4ColorGradient": {id:"ae-4-color-gradient", params:{"Point 1":{to:"point1"}, "Color 1":{to:"color1"}, "Point 2":{to:"point2"}, "Color 2":{to:"color2"}, "Point 3":{to:"point3"}, "Color 3":{to:"color3"}, "Point 4":{to:"point4"}, "Color 4":{to:"color4"}, "Blending Mode":{to:"blendingMode", options:{Normal:1, Add:2, Multiply:3, Screen:4, Overlay:5, "Soft Light":6, "Hard Light":7, "Color Dodge":8, "Color Burn":9, Darken:10, Lighten:11, Difference:12, Exclusion:13, Hue:14, Saturation:15, Color:16, Luminosity:17}}, Jitter:{to:"jitter"}, Opacity:{to:"opacity"}}, note:"blend (5-2000) e' extra do Genesys."},
  "ADBE Ramp": {id:"gradient-ramp", params:{"Start of Ramp":{to:"startPoint"}, "Start Color":{to:"startColor"}, "End of Ramp":{to:"endPoint"}, "End Color":{to:"endColor"}, "Ramp Shape":{to:"shape", options:{"Linear Ramp":0, "Radial Ramp":1}}, "Ramp Scatter":{to:"scatter"}, "Blend With Original":{to:null, note:"o Genesys nao tem mistura com o original no ramp"}}},
  "ADBE Checkerboard": {id:"checkerboard", params:{Anchor:{to:"origin"}, Width:{to:null, note:"largura em px — o Genesys usa n. de celulas (converter pela largura da camada na V16)"}, Height:{to:null, note:"altura em px — o Genesys usa n. de celulas"}, "Color 1":{to:"colorA"}, "Color 2":{to:"colorB"}, Feather:{to:"softness", scale:0.005}, Opacity:{to:null, note:"o Genesys nao tem opacidade no checkerboard"}}, note:"Size From do AE nao tem equivalente — o Genesys sempre usa celulas quadradas."},
  "ADBE Grid": {id:"grid", params:{Anchor:{to:"origin"}, Border:{to:"thickness", scale:0.02}, Color:{to:"lineColor"}, "Invert Grid":{to:null, note:"o Genesys nao tem inverter grade"}, Opacity:{to:null, note:"o Genesys nao tem opacidade na grade"}, "Blending Mode":{to:null, note:"o Genesys nao tem blend na grade"}, Corner:{to:null, note:"o Genesys usa n. de celulas"}, Width:{to:null, note:"largura em px — o Genesys usa n. de celulas"}, Height:{to:null, note:"altura em px — o Genesys usa n. de celulas"}, Feather:{to:null, note:"o Genesys nao tem feather na grade"}}, note:"Escala de Border aproximada — confirmar com amostra na V16."},
  "ADBE Radio Waves": {id:"radio-waves", params:{"Producer Point":{to:"centerAt"}}, note:"O Genesys e' uma reimplementacao simplificada (contagem, velocidade, espessura, cor do anel) — os demais parametros do AE (Polygon, Sides, Frequency, Expansion, Stroke...) nao tem equivalente."},
  "ADBE Laser": {id:"energy-beam", params:{"Starting Point":{to:"fromAt"}, "Ending Point":{to:"toAt"}, "Starting Thickness":{to:"thickness", scale:0.04}, "Ending Thickness":{to:null, note:"o Genesys usa espessura unica"}, "Inside Color":{to:"beamColor"}, "Outside Color":{to:null, note:"o Genesys usa uma cor so"}, Time:{to:null, note:"o Genesys nao tem tempo de feixe"}, Length:{to:null, note:"o Genesys nao tem comprimento de feixe"}, "Time Random":{to:null, note:"sem equivalente"}, "Length Random":{to:null, note:"sem equivalente"}}, note:"Escala de Starting Thickness aproximada — confirmar com amostra na V16."},
  "ADBE Lightning": {id:"lightning", params:null, note:"Modelo de parametros do lightning do Genesys (from/to/thickness/chaos/detail) difere do Lightning do AE (pontos, segmentos, ramificacoes)."},
  "ADBE Audio Spectrum": {id:"ae-audio-spectrum", params:null, note:"Implementacao propria de espectro de audio — parametros diferentes do AE."},
  "ADBE Audio Waveform": {id:"ae-audio-waveform", params:null, note:"Implementacao propria de forma de onda de audio — parametros diferentes do AE."},
  "Particular": {id:"tc-particular", params:null, note:"Modelo de parametros da reimplementacao 2D difere do Trapcode Particular."},
  "Shine": {id:"tc-shine", params:null, note:"Modelo de parametros da reimplementacao 2D difere do Trapcode Shine."},
  "Form": {id:"tc-form", params:null, note:"Modelo de parametros da reimplementacao 2D difere do Trapcode Form."},
  "3D Stroke": {id:"tc-3d-stroke", params:null, note:"Modelo de parametros da reimplementacao 2D difere do Trapcode 3D Stroke."},
  "Starglow": {id:"tc-starglow", params:null, note:"Modelo de parametros da reimplementacao 2D difere do Trapcode Starglow."},
  "Mir": {id:"tc-mir", params:null, note:"Modelo de parametros da reimplementacao 2D difere do Trapcode Mir."},
  "Lux": {id:"tc-lux", params:null, note:"Modelo de parametros da reimplementacao 2D difere do Trapcode Lux."},
  "Tao": {id:"tc-tao", params:null, note:"Modelo de parametros da reimplementacao 2D difere do Trapcode Tao."},
  "Horizon": {id:"tc-horizon", params:null, note:"Modelo de parametros da reimplementacao 2D difere do Trapcode Horizon."},
  "Echospace": {id:"tc-echospace", params:null, note:"Modelo de parametros da reimplementacao 2D difere do Trapcode Echospace."},
  "ADBE Linear Wipe": {id:"ae-linear-wipe", params:{"Transition Completion":{to:"completion"}, "Wipe Angle":{to:"wipeAngle"}, Feather:{to:"feather"}}},
  "ADBE Radial Wipe": {id:"radial-wipe", params:{"Transition Completion":{to:"completion"}, "Start Angle":{to:"startAngle"}, "Wipe Center":{to:"center"}, Wipe:{to:"direction", options:{Clockwise:0, Counterclockwise:1}}, Feather:{to:"feather", scale:0.005}}},
  "ADBE Card Wipe": {id:"ae-card-wipe", params:{"Transition Completion":{to:"progress", scale:0.01}, Rows:{to:"rows"}, Columns:{to:"columns"}, "Flip Axis":{to:"axis", options:{X:0, Y:1}}, "Flip Direction":{to:null, note:"o Genesys nao tem direcao de virada"}, "Flip Order":{to:"order", options:{Random:3}}, "Camera Position":{to:null, note:"o Genesys nao tem camera no card wipe"}, "Camera Rotation":{to:null, note:"o Genesys nao tem camera no card wipe"}, "Camera Zoom":{to:null, note:"o Genesys nao tem camera no card wipe"}, "Light Type":{to:null, note:"o Genesys nao tem luz no card wipe"}, "Light Position":{to:null, note:"o Genesys nao tem luz no card wipe"}, "Light Intensity":{to:null, note:"o Genesys nao tem luz no card wipe"}, "Light Color":{to:null, note:"o Genesys nao tem luz no card wipe"}, "Back Layer":{to:null, kind:"layer", note:"o Genesys nao tem camada de verso"}}, note:"Flip Axis X->0 / Y->1 e' aproximacao — verificar orientacao com amostra. As opcoes de Flip Order do AE (alem de Random) nao foram mapeadas."},
  "ADBE Block Dissolve": {id:"am-block-dissolve", params:{"Transition Completion":{to:"amount", scale:0.01}, "Block Width":{to:"size"}, "Block Height":{to:null, note:"o Genesys usa tamanho unico"}, Softness:{to:"fade", scale:0.005}}},
  "ADBE Venetian Blinds": {id:"blurr-venetian-blinds", params:{"Transition Completion":{to:"progress", scale:0.01}, Direction:{to:null, note:"o Genesys usa eixo (sem opcoes listadas) — converter angulo para eixo na V16"}, Width:{to:null, note:"largura em px — o Genesys usa n. de persianas"}, Feather:{to:"feather", scale:0.005}}},
  "ADBE Luma Key": {id:"luma-key", params:{"Key Type":{to:"mode", options:{"Key Out Brighter":0, "Key Out Darker":1}}, Threshold:{to:"cut", scale:0.0039215686}, Tolerance:{to:"band", scale:0.0039215686}, "Edge Thin":{to:"choke", scale:0.005}, "Edge Feather":{to:"softness", scale:0.01}}, note:"Key Out Brighter (remove claros) -> 'O escuro' (0); Key Out Darker -> 'O claro' (1)."},
  "ADBE Chroma Key": {id:"chroma-key", params:{"Key Color":{to:"keyColor"}, "Color Tolerance":{to:"tolerance", scale:0.0039215686}, "Edge Thin":{to:null, note:"o Genesys nao tem afinar borda no chroma key"}, "Edge Feather":{to:"softness", scale:0.005}}, note:"spill/showMatte sao extras do Genesys."},
  "ADBE Matte Choker": {id:"choker", params:null, note:"O Matte Choker do AE tem 2 estagios (Choke 1/2, Geometric Softness 1/2, Gray Level Softness 1/2) — o Genesys tem 1 estagio; mapear exige amostra .ffx."},
  "ADBE Set Matte": {id:"set-matte", params:{"Take Matte From Layer":{to:null, kind:"layer", note:"o importador mapeia a camada de referencia ou avisa que foi descartada"}, "Use For Matte":{to:"matteChannel", options:{Alpha:0, Luminance:1}}, "Invert Matte":{to:"invertMatte"}, "If Layer Sizes Differ":{to:null, note:"o Genesys nao tem ajustar tamanho do matte"}, "Composite Matte with Original":{to:"combineWithOriginal"}, "Premultiply Matte with Original":{to:"premultiplyMatte"}}},
  "ADBE Extract": {id:"extract", params:{"Black Point":{to:"blackPoint", scale:0.0039215686}, "White Point":{to:"whitePoint", scale:0.0039215686}, "Black Softness":{to:"blackSoftness", scale:0.0019607843}, "White Softness":{to:"whiteSoftness", scale:0.0019607843}, Channel:{to:null, note:"o Genesys sempre extrai por luminancia"}, Invert:{to:"invert"}}, note:"showMask e' extra do Genesys."},
  "ADBE Spill Suppressor": {id:"spill-suppress", params:{"Color to Suppress":{to:null, note:"o Genesys usa uma cor livre (spillColor) — o importador converte o nome da cor do AE (Green/Blue/Red/...) para RGB"}, Suppression:{to:"amount", scale:0.01}}},
  "ADBE Color Key": {id:"color-key", params:{"Key Color":{to:"keyColor"}, "Color Tolerance":{to:"colorTolerance"}, "Edge Thin":{to:"edgeThin", scale:0.05}, "Edge Feather":{to:"edgeFeather", scale:0.5}}, note:"showMatte e' extra do Genesys."},
  "ADBE Echo": {id:"echo", params:{"Echo Time":{to:"gap", scale:-1}, "Number of Echoes":{to:"count"}, "Starting Intensity":{to:null, note:"o Genesys nao tem intensidade inicial"}, Decay:{to:"decay"}, "Echo Operator":{to:null, note:"o Genesys nao tem operador de eco (sempre soma)"}}, note:"Echo Time do AE e' negativo (ecos no passado) — scale -1 inverte o sinal; o minimo 0,05 do Genesys clampa ecos muito curtos."},
  "ADBE Posterize Time": {id:"posterize-time", params:{"Frame Rate":{to:"fps"}}, note:"offset e' extra do Genesys."},
  "ADBE Transform Group": {layer:true, note:"Nao e' um efeito — Position, Scale, Rotation, Opacity e Anchor Point do AE mapeiam para a transformacao da camada do Genesys (posicao, escala, rotacao X/Y/Z, opacidade), com keyframes."},
  "CC Page Turn": {id:"page-turn", params:{"Fold Radius":{to:"curlCurve", scale:0.003}, "Fold Position":{to:null, note:"o Genesys usa canto + progresso — a posicao do vinco nao tem equivalente"}, "Fold Direction":{to:null, note:"o Genesys nao tem direcao de dobra"}, "Light Direction":{to:null, note:"o Genesys nao tem luz no page turn"}, "Back Page":{to:null, kind:"layer", note:"o Genesys nao tem pagina de tras"}, Render:{to:null, note:"o Genesys sempre renderiza frente e verso"}, "Back Opacity":{to:null, note:"o Genesys nao tem opacidade do verso"}}, note:"O page-turn do Genesys e' uma versao simplificada — quase nada do CC Page Turn transfere alem do raio da dobra."},
  "CC Glass Wipe": {id:"cc-glass-wipe", params:{"Transition Completion":{to:"completion"}, Softness:{to:"softness"}, Displacement:{to:"displacement"}}},
  "CC Sphere": {id:"sphere", params:{Radius:{to:"radius", scale:0.01}, "Center of Sphere":{to:"center"}}, note:"Luz/sombra/fov do Genesys nao tem equivalente direto no CC Sphere — ficam no padrao."}
};
'''

# ------------------------------------------------------- render-core (V14)
# Leitura de .cube: o texto do .cube vira uma Hald CLUT 32 (1024x32) e e'
# amostrada pelo shader do ae-apply-color-lut. O nv-nodevideo-effect-lut NAO
# le .cube (o shader dele espera uma imagem Hald e o parametro `lut` tem
# source:"content", ou seja, nunca recebe uma LUT de verdade) — por isso a
# leitura foi implementada aqui, nao so' mapeada.
RC_CUBE_CODE = r'''// V14: leitura de .cube (Apply Color LUT): o texto do .cube vira uma Hald CLUT 32 (1024x32).
const gpuCubeCache=new Map();
function gpuCubeParse(text){
  if(typeof text!=='string'||!text.includes('LUT_3D_SIZE'))throw Error('Arquivo .cube inválido');
  let size=0,dMin=[0,0,0],dMax=[1,1,1],data=[];
  for(let line of text.split(/\r?\n/)){
    line=line.trim();
    if(!line||line.startsWith('#'))continue;
    let m=line.match(/^LUT_3D_SIZE\s+(\d+)/);
    if(m){size=+m[1];continue}
    m=line.match(/^DOMAIN_MIN\s+(\S+)\s+(\S+)\s+(\S+)/);
    if(m){dMin=m.slice(1).map(Number);continue}
    m=line.match(/^DOMAIN_MAX\s+(\S+)\s+(\S+)\s+(\S+)/);
    if(m){dMax=m.slice(1).map(Number);continue}
    if(/^LUT_1D_SIZE/.test(line))throw Error('LUT 1D (.cube) não suportada — use LUT_3D_SIZE');
    let v=line.split(/\s+/).slice(0,3).map(Number);
    if(v.length===3&&v.every(Number.isFinite))data.push(v[0],v[1],v[2]);
  }
  if(!size||size<2||size>64)throw Error('LUT_3D_SIZE inválido');
  if(data.length<size*size*size*3)throw Error('Arquivo .cube incompleto');
  // Normaliza para 32^3 (reamostra trilinear quando o tamanho difere) e aplica DOMAIN.
  let out=new Float32Array(32*32*32*3);
  function src(r,g,b){let i=((b*size+g)*size+r)*3;return [data[i],data[i+1],data[i+2]]}
  function sample(fr,fg,fb){
    let r=fr*(size-1),g=fg*(size-1),b=fb*(size-1);
    let r0=Math.floor(r),g0=Math.floor(g),b0=Math.floor(b);
    let r1=Math.min(size-1,r0+1),g1=Math.min(size-1,g0+1),b1=Math.min(size-1,b0+1);
    let tr=r-r0,tg=g-g0,tb=b-b0,o2=[0,0,0];
    for(let db=0;db<2;db++)for(let dg=0;dg<2;dg++)for(let dr=0;dr<2;dr++){
      let c=src(dr?r1:r0,dg?g1:g0,db?b1:b0);
      let w=(dr?tr:1-tr)*(dg?tg:1-tg)*(db?tb:1-tb);
      o2[0]+=c[0]*w;o2[1]+=c[1]*w;o2[2]+=c[2]*w;
    }
    return o2;
  }
  for(let b=0;b<32;b++)for(let g=0;g<32;g++)for(let r=0;r<32;r++){
    let c=sample(r/31,g/31,b/31),i=((b*32+g)*32+r)*3;
    for(let k=0;k<3;k++){
      let lo=dMin[k],hi=dMax[k];
      out[i+k]=hi>lo?(c[k]-lo)/(hi-lo):c[k];
    }
  }
  return out;
}
function gpuCubeTexture(text){
  let g=gpuContext;
  if(!text){
    // Sem LUT: identidade (o efeito vira pass-through).
    let key='identity';
    if(gpuCubeCache.has(key))return gpuCubeCache.get(key);
    let cv=document.createElement('canvas');cv.width=1024;cv.height=32;
    let q=cv.getContext('2d'),img=q.createImageData(1024,32);
    for(let b=0;b<32;b++)for(let gg=0;gg<32;gg++)for(let r=0;r<32;r++){
      let i=((gg*1024)+(b*32+r))*4;
      img.data[i]=Math.round(r/31*255);img.data[i+1]=Math.round(gg/31*255);img.data[i+2]=Math.round(b/31*255);img.data[i+3]=255;
    }
    q.putImageData(img,0,0);
    let t=gpuTexture(1024,32,false,false,false);
    g.activeTexture(g.TEXTURE0);g.bindTexture(g.TEXTURE_2D,t.t);
    g.pixelStorei(g.UNPACK_FLIP_Y_WEBGL,false);g.pixelStorei(g.UNPACK_PREMULTIPLY_ALPHA_WEBGL,false);
    g.texImage2D(g.TEXTURE_2D,0,g.RGBA,g.RGBA,g.UNSIGNED_BYTE,cv);
    gpuCubeCache.set(key,t.t);return t.t;
  }
  let hash=0;for(let i=0;i<text.length;i++)hash=(Math.imul(hash,31)+text.charCodeAt(i))|0;
  let key=text.length+':'+(hash>>>0).toString(16);
  if(gpuCubeCache.has(key))return gpuCubeCache.get(key);
  let lut=gpuCubeParse(text);
  let cv=document.createElement('canvas');cv.width=1024;cv.height=32;
  let q=cv.getContext('2d'),img=q.createImageData(1024,32);
  for(let b=0;b<32;b++)for(let gg=0;gg<32;gg++)for(let r=0;r<32;r++){
    let s=((b*32+gg)*32+r)*3,d=((gg*1024)+(b*32+r))*4;
    img.data[d]=Math.round(Math.max(0,Math.min(1,lut[s]))*255);
    img.data[d+1]=Math.round(Math.max(0,Math.min(1,lut[s+1]))*255);
    img.data[d+2]=Math.round(Math.max(0,Math.min(1,lut[s+2]))*255);
    img.data[d+3]=255;
  }
  q.putImageData(img,0,0);
  let t=gpuTexture(1024,32,false,false,false);
  g.activeTexture(g.TEXTURE0);g.bindTexture(g.TEXTURE_2D,t.t);
  g.pixelStorei(g.UNPACK_FLIP_Y_WEBGL,false);g.pixelStorei(g.UNPACK_PREMULTIPLY_ALPHA_WEBGL,false);
  g.texImage2D(g.TEXTURE_2D,0,g.RGBA,g.RGBA,g.UNSIGNED_BYTE,cv);
  if(gpuCubeCache.size>=4){let k0=gpuCubeCache.keys().next().value;let old=gpuCubeCache.get(k0);if(old)g.deleteTexture(old);gpuCubeCache.delete(k0)}
  gpuCubeCache.set(key,t.t);return t.t;
}
'''

# ------------------------------------------------------- native-api (V14)
# fxParam passa a aceitar o texto .cube no parametro cubeData (source:"cube").
# O resto continua como na V12 (slider/spinner/switch editaveis; ponto/cor/
# seletor/xyz/hue-disc/outras texturas so' leitura).
API_FXPARAM_OLD = r'''  // V12: valida um parâmetro de efeito aplicado e devolve o item do fxStack. Só slider/spinner/switch são editáveis nesta versão (ponto/cor/seletor/xyz/hue-disc/textura são só leitura); switch exige boolean, número exige número finito dentro de [min,max] (via number(), min/max como strings em gpu-data.js) e int exige inteiro.
  function fxParam(l,i,param,value){let x=l.fxStack[i],d=gpuById.get(x.id),p=(d?.params||[]).find(q=>q.id===param&&q.tag!=='texture');if(!p||!['slider','spinner','switch'].includes(p.tag))throw Error('Parâmetro não editável nesta versão');if(!x.params)x.params={};if(p.tag==='switch'){if(typeof value!=='boolean')throw Error('Valor inválido');}else{number(value,p.min===undefined?-Infinity:Number(p.min),p.max===undefined?Infinity:Number(p.max));if(p.type==='int'&&!Number.isInteger(value))throw Error('Valor inválido');}return x;}'''
API_FXPARAM_NEW = r'''  // V12: valida um parâmetro de efeito aplicado e devolve o item do fxStack. Só slider/spinner/switch são editáveis nesta versão (ponto/cor/seletor/xyz/hue-disc/textura são só leitura); switch exige boolean, número exige número finito dentro de [min,max] (via number(), min/max como strings em gpu-data.js) e int exige inteiro.
  // V14: exceção — o parâmetro cubeData (source:"cube", Apply Color LUT) aceita o texto de um .cube (string validada aqui; a conversão para Hald CLUT 32 acontece no render-core via gpuCubeTexture).
  function fxParam(l,i,param,value){let x=l.fxStack[i],d=gpuById.get(x.id),p=(d?.params||[]).find(q=>q.id===param);if(!p)throw Error('Parâmetro inexistente');if(p.tag==='texture'){if(!(p.source==='cube'&&param==='cubeData'))throw Error('Parâmetro não editável nesta versão');if(typeof value!=='string'||value.length<10||value.length>2000000||!value.includes('LUT_3D_SIZE'))throw Error('Arquivo .cube inválido');if(!x.params)x.params={};return x;}if(!['slider','spinner','switch'].includes(p.tag))throw Error('Parâmetro não editável nesta versão');if(!x.params)x.params={};if(p.tag==='switch'){if(typeof value!=='boolean')throw Error('Valor inválido');}else{number(value,p.min===undefined?-Infinity:Number(p.min),p.max===undefined?Infinity:Number(p.max));if(p.type==='int'&&!Number.isInteger(value))throw Error('Valor inválido');}return x;}'''

# RPCs em lote (V14): validam TODOS os parametros antes de aplicar (nada fica
# pela metade); setParamsLive nao cria undo (arraste do grafico de curva),
# setParams cria UM undo (preset ou soltar do arraste). Resolve a condicao de
# corrida do liveFxParam (duas chamadas live() sincronas no mesmo quadro
# perdiam a primeira) quando o editor de curva escreve x e y juntos.
API_BATCH_OPS = r'''    'effects.setParamsLive':a=>{let l=layer(a.id),i=number(a.index,0,(l.fxStack||[]).length-1);if(!Number.isInteger(i))throw Error('Índice inválido');let x=l.fxStack[i];for(let [k,v] of Object.entries(a.params||{}))fxParam(l,i,k,v);if(!x.params)x.params={};Object.assign(x.params,a.params);render();return {ok:true};},
    'effects.setParams':a=>{let l=layer(a.id),i=number(a.index,0,(l.fxStack||[]).length-1);if(!Number.isInteger(i))throw Error('Índice inválido');let x=l.fxStack[i];for(let [k,v] of Object.entries(a.params||{}))fxParam(l,i,k,v);pushUndo();if(!x.params)x.params={};Object.assign(x.params,a.params);return refresh();},
'''

# ------------------------------------------------------- Kotlin (V14)
# V14 (cor e luz): editor de curva de cor para o ae-curves. Reaproveita o
# padrao de arraste do FxEaseGraph (awaitPointerEventScope + drag). Os pontos
# tambem existem como sliders no painel (grupos "Curva RGB" etc.) — o grafico
# e' so' a forma visual de edita-los.
KT_AE_CURVE_AT = r'''// V14 (cor e luz): avaliacao da curva linear por trechos — mesma matematica do aeCurve() do shader do ae-curves (extremos fixos em (0,0) e (1,1), 2 pontos moveis).
private fun aeCurveAt(x:Double,x1:Double,y1:Double,x2:Double,y2:Double):Double{
    val ax=minOf(x1,x2);val ay=if(x1<=x2)y1 else y2
    val bx=maxOf(x1,x2);val by=if(x1<=x2)y2 else y1
    val axc=ax.coerceIn(0.0,1.0);val bxc=bx.coerceIn(0.0,1.0)
    if(bxc-axc<0.0001)return x.coerceIn(0.0,1.0)
    if(x<=axc)return ay*(x/maxOf(axc,0.0001)).coerceIn(0.0,1.0)
    if(x>=bxc)return by+(1.0-by)*((x-bxc)/maxOf(1.0-bxc,0.0001)).coerceIn(0.0,1.0)
    return ay+(by-ay)*(x-axc)/(bxc-axc)
}
'''

KT_AE_CURVES_EDITOR = r'''/** Editor de curva de cor (V14): grafico com os 2 pontos moveis do canal
 * (RGB/R/G/B), arrastar edita ao vivo (liveBatch) e confirma ao soltar
 * (1 undo via commitBatch). Os pontos tambem existem como sliders no painel
 * (grupos "Curva RGB" etc.) — o grafico e' so' a forma visual de edita-los. */
@Composable private fun AeCurvesEditor(params:JSONObject?,keys:JSONObject?,busy:Boolean,liveBatch:(Map<String,Double>)->Unit,commitBatch:(Map<String,Double>)->Unit){
    var channel by remember{mutableStateOf(0)}
    val names=listOf("RGB","R","G","B")
    val prefix=listOf("rgb","r","g","b")[channel]
    fun cur(i:Int,axis:String):Double= params?.optDouble(prefix+"P"+i+axis,if(i==1)0.25 else 0.75)?:(if(i==1)0.25 else 0.75)
    var draft by remember(channel,params){mutableStateOf(listOf(listOf(cur(1,"x"),cur(1,"y")),listOf(cur(2,"x"),cur(2,"y"))))}
    fun hasKeys(pid:String):Boolean{val t=keys?.optJSONArray(pid)?:return false;return t.length()>0}
    val animated=hasKeys(prefix+"P1x")||hasKeys(prefix+"P1y")||hasKeys(prefix+"P2x")||hasKeys(prefix+"P2y")
    Column(Modifier.fillMaxWidth().padding(vertical=6.dp)){
        Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(4.dp)){
            names.forEachIndexed{i,n->
                val on=i==channel
                TextButton(onClick={channel=i},enabled=!busy,colors=ButtonDefaults.textButtonColors(contentColor=if(on)Am.Accent else Am.Caption),modifier=Modifier.weight(1f)){Text(n,fontWeight=if(on)FontWeight.Bold else FontWeight.Normal)}
            }
        }
        val pad=with(LocalDensity.current){12.dp.toPx()}
        val hitR=with(LocalDensity.current){30.dp.toPx()}
        Box(Modifier.fillMaxWidth().height(220.dp).background(Am.Well,RoundedCornerShape(6.dp)).pointerInput(channel,busy,pad){
            if(busy)return@pointerInput
            awaitPointerEventScope{
                while(true){
                    val down=awaitFirstDown()
                    val w=size.width.toFloat();val h=size.height.toFloat()
                    fun px(p:List<Double>)=Offset(pad+p[0].toFloat()*(w-2*pad),h-(pad+p[1].toFloat()*(h-2*pad)))
                    val p1=px(draft[0]);val p2=px(draft[1])
                    val target=when{ (down.position-p1).getDistance()<hitR->0; (down.position-p2).getDistance()<hitR->1; else->-1 }
                    if(target<0)continue
                    var curD=draft
                    drag(down.id,onDrag={change->
                        change.consume()
                        val u=((change.position.x-pad)/(w-2*pad)).coerceIn(0f,1f).toDouble()
                        val v=((h-change.position.y-pad)/(h-2*pad)).coerceIn(0f,1f).toDouble()
                        val nx=if(target==0)u.coerceIn(0.0,curD[1][0]) else u.coerceIn(curD[0][0],1.0)
                        curD=if(target==0)listOf(listOf(nx,v),curD[1]) else listOf(curD[0],listOf(nx,v))
                        draft=curD
                        liveBatch(mapOf(prefix+"P"+(target+1)+"x" to nx,prefix+"P"+(target+1)+"y" to v))
                    })
                    commitBatch(mapOf(prefix+"P"+(target+1)+"x" to curD[target][0],prefix+"P"+(target+1)+"y" to curD[target][1]))
                }
            }
        }){
            Canvas(Modifier.fillMaxSize()){
                val w=size.width;val h=size.height
                for(i in 1..3){
                    val gx=pad+i*(w-2*pad)/4f
                    val gy=pad+i*(h-2*pad)/4f
                    drawLine(Am.Line,Offset(gx,pad),Offset(gx,h-pad),1f)
                    drawLine(Am.Line,Offset(pad,gy),Offset(w-pad,gy),1f)
                }
                drawLine(Am.Line,Offset(pad,h-pad),Offset(w-pad,pad),1f)
                val path=Path()
                for(i in 0..40){
                    val x=i/40.0
                    val y=aeCurveAt(x,draft[0][0],draft[0][1],draft[1][0],draft[1][1])
                    val o=Offset(pad+x.toFloat()*(w-2*pad),h-(pad+y.toFloat()*(h-2*pad)))
                    if(i==0)path.moveTo(o.x,o.y) else path.lineTo(o.x,o.y)
                }
                drawPath(path,Am.Accent,style=Stroke(2.5f))
                val ep=2.5f
                drawCircle(Am.Accent,ep,Offset(pad,h-pad))
                drawCircle(Am.Accent,ep,Offset(w-pad,pad))
                for(p in draft){
                    val o=Offset(pad+p[0].toFloat()*(w-2*pad),h-(pad+p[1].toFloat()*(h-2*pad)))
                    drawCircle(Color(0xFFFFC107),9f,o)
                    drawCircle(Color.Black,9f,o,style=Stroke(2f))
                }
            }
        }
        Row(Modifier.fillMaxWidth().padding(top=6.dp),horizontalArrangement=Arrangement.spacedBy(4.dp)){
            val presets=listOf("Identidade" to listOf(listOf(0.25,0.25),listOf(0.75,0.75)),"Curva S" to listOf(listOf(0.25,0.15),listOf(0.75,0.85)),"Inverter" to listOf(listOf(0.25,0.75),listOf(0.75,0.25)),"Clarear" to listOf(listOf(0.25,0.45),listOf(0.75,0.9)),"Escurecer" to listOf(listOf(0.25,0.1),listOf(0.75,0.55)))
            presets.forEach{(label,pts)->
                TextButton(onClick={draft=pts;commitBatch(mapOf(prefix+"P1x" to pts[0][0],prefix+"P1y" to pts[0][1],prefix+"P2x" to pts[1][0],prefix+"P2y" to pts[1][1]))},enabled=!busy,modifier=Modifier.weight(1f)){Text(label,fontSize=11.sp)}
            }
        }
        if(animated)Text("Animado por keyframes — o gráfico edita o valor base.",color=Am.Caption,fontSize=11.sp,modifier=Modifier.padding(top=4.dp))
    }
}
'''

# liveFxParams (V14): espelho do liveFxParam, mas em lote — um unico RPC
# effects.setParamsLive com varios parametros (x e y do ponto juntos), sem a
# condicao de corrida de duas chamadas live() sincronas no mesmo quadro.
KT_LIVE_BATCH = r'''
    var liveFxBatchBusy by remember{mutableStateOf(false)}
    var liveFxBatchAt by remember{mutableStateOf(0L)}
    var liveFxBatchPending by remember{mutableStateOf<JSONObject?>(null)}
    fun liveFxParams(a:JSONObject){ liveFxBatchPending=a; if(liveFxBatchBusy) return; liveFxBatchBusy=true; scope.launch{ var p=liveFxBatchPending; while(p!=null){ val cur=p; liveFxBatchPending=null; try{ client.rpc("effects.setParamsLive",cur); val now=System.currentTimeMillis(); if(now-liveFxBatchAt>=50){liveFxBatchAt=now;frame(live=true,maxSide=240)} }catch(e:Exception){}; p=liveFxBatchPending }; liveFxBatchBusy=false; val q=liveFxBatchPending; if(q!=null){liveFxBatchPending=null;liveFxParams(q)} } }'''

# Importador .cube no painel de parametros do Apply Color LUT (V14). O texto
# do .cube vai para o motor via effects.setParam (param cubeData); o painel
# nao mostra linha de parametro para ele (textura nao aparece no schema).
KT_CUBE_UI = r'''
        if(effectId=="ae-apply-color-lut"){
            val cubeLoaded=(params?.optString("cubeData")?.length?:0)>0
            var cubeErr by remember(effectId){mutableStateOf("")}
            var cubeName by remember(effectId){mutableStateOf("")}
            val cubeScope=rememberCoroutineScope()
            val cubeCtx=LocalContext.current
            val cubePicker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){uri:Uri?->
                if(uri!=null){cubeScope.launch{try{
                    val text=withContext(Dispatchers.IO){cubeCtx.contentResolver.openInputStream(uri)?.bufferedReader()?.use{it.readText()}?:error("Não foi possível ler o arquivo")}
                    if(text.length>1500000){cubeErr="Arquivo .cube muito grande (máx. 1,5 MB — use um .cube 32³ ou 33³)";return@launch}
                    if(!text.contains("LUT_3D_SIZE")){cubeErr="Arquivo inválido — não é um .cube (falta LUT_3D_SIZE)";return@launch}
                    cubeErr="";cubeName=uri.lastPathSegment?:"LUT";onCube(text)
                }catch(e:Exception){if(e !is CancellationException)cubeErr=e.message?:"Falha ao ler o arquivo"}}}
            }
            Column(Modifier.fillMaxWidth().padding(vertical=6.dp)){
                Text(if(cubeLoaded)"LUT carregada"+(if(cubeName.isNotBlank())" — "+cubeName else "") else "Nenhuma LUT carregada — importe um arquivo .cube",color=if(cubeLoaded)Am.OnDark else Am.Caption,fontSize=12.sp)
                Button(onClick={cubePicker.launch(arrayOf("*/*"))},enabled=!busy,modifier=Modifier.fillMaxWidth().padding(top=6.dp),colors=ButtonDefaults.buttonColors(containerColor=Am.Accent,contentColor=Am.OnAccent)){Text("Importar .cube",fontWeight=FontWeight.Bold)}
                if(cubeErr.isNotBlank())Text(cubeErr,color=Am.Warning,fontSize=12.sp)
            }
        }'''

# ------------------------------------------------------------------ aplicacao
from pathlib import Path


def rep(s, a, b):
    """Substitui a por b em s; a tem que ocorrer EXATAMENTE 1 vez."""
    assert s.count(a) == 1, (a[:120], s.count(a))
    return s.replace(a, b, 1)


def main():
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("source")
    kt_p = root / "android/app/src/main/kotlin/app/genesys/migration/NativeWorkspace.kt"
    api_p = root / "ui/genesys-native-api.js"
    rc_p = root / "ui/genesys-render-core.js"
    gpu_p = root / "ui/gpu-data.js"
    cat_p = root / "ui/effects-data.js"
    host_p = root / "ui/engine-host.html"
    ae_p = root / "ui/ae-data.js"

    s = kt_p.read_text(encoding="utf-8")
    a = api_p.read_text(encoding="utf-8")
    r = rc_p.read_text(encoding="utf-8")
    g = gpu_p.read_text(encoding="utf-8")
    c = cat_p.read_text(encoding="utf-8")
    h = host_p.read_text(encoding="utf-8")

    # ---- guardas: falhar se a V14 ja foi aplicada ----
    assert "AeCurvesEditor" not in s and "V14 (cor e luz)" not in s and "cubePicker" not in s, \
        "V14 já aplicada em NativeWorkspace.kt"
    assert "effects.setParams" not in a and "cubeData" not in a, \
        "V14 já aplicada em genesys-native-api.js"
    assert "gpuCubeTexture" not in r, "V14 já aplicada em genesys-render-core.js"
    assert '"ae-curves"' not in g, "V14 já aplicada em gpu-data.js"
    assert '"ae-curves"' not in c, "V14 já aplicada em effects-data.js"
    assert "ae-data.js" not in h, "V14 já aplicada em engine-host.html"
    # ---- guardas: falhar se a arvore nao e' pos-V13 ----
    assert "with(LocalDensity.current){8.dp.toPx()}" in s and "PreviewMenuPopover" in s, \
        "NativeWorkspace.kt não é pós-V13 (faltam marcadores V13)"
    assert "'effects.params'" in a and "canUndo" in a, \
        "genesys-native-api.js não é pós-V13"
    assert "gpuEase" in r and "gpuBounce" in r, \
        "genesys-render-core.js não é pós-V12 (faltam gpuEase/gpuBounce)"
    assert '"toji-timequant"' in g, "gpu-data.js não é a base esperada"
    assert '"wave-warp"' in c, "effects-data.js não é a base esperada"
    assert '<script src="genesys-native-api.js"></script>' in h, \
        "engine-host.html não é a base esperada"

    # ---- gpu-data.js: 9 novas definicoes (antes do fechamento do array) ----
    new_defs = ",".join(json.dumps(d, ensure_ascii=False, separators=(",", ":"))
                        for d in V14_DEFS)
    g = rep(g, '"host":"quantize"}];', '"host":"quantize"},' + new_defs + '];')
    # ---- effects-data.js: 3 novas entradas no catalogo ----
    new_cat = ",".join(json.dumps(d, ensure_ascii=False, separators=(",", ":"))
                       for d in V14_CATALOG)
    c = rep(c, '"multi":false}];', '"multi":false},' + new_cat + '];')
    # ---- engine-host.html: carrega ae-data.js antes de genesys-native-api.js ----
    h = rep(h, '<script src="genesys-native-api.js"></script>',
            '<script src="ae-data.js"></script>\n<script src="genesys-native-api.js"></script>')
    # ---- render-core: leitura de .cube + binding source:"cube" ----
    r = rep(r, "function gpuRun(input,stack,out,time=0,layer=null){",
            RC_CUBE_CODE + "\nfunction gpuRun(input,stack,out,time=0,layer=null){")
    r = rep(r, "let tex=buffers.has(q.id)?buffers.get(q.id)[0].t:assets.has(q.id)?assets.get(q.id):q.source==='original'?gpuTargets.ts[0]:prev;",
            "let tex=q.source==='cube'?gpuCubeTexture(x.params?.[q.id]):buffers.has(q.id)?buffers.get(q.id)[0].t:assets.has(q.id)?assets.get(q.id):q.source==='original'?gpuTargets.ts[0]:prev;")
    # ---- native-api: fxParam aceita .cube + RPCs em lote ----
    a = rep(a, API_FXPARAM_OLD, API_FXPARAM_NEW)
    a = rep(a, "    'effects.resetParams':a=>{", API_BATCH_OPS + "    'effects.resetParams':a=>{")
    # ---- Kotlin: AeCurvesEditor + liveFxParams + .cube + fiacao do painel ----
    s = rep(s, "@Composable private fun FxParamPanel(",
            KT_AE_CURVE_AT + "\n" + KT_AE_CURVES_EDITOR + "\n@Composable private fun FxParamPanel(")
    s = rep(s, "if(q!=null){liveFxPending=null;liveFxParam(q)} } }",
            "if(q!=null){liveFxPending=null;liveFxParam(q)} } }" + KT_LIVE_BATCH)
    s = rep(s, ",loadError:String,onRetry:()->Unit){",
            ",loadError:String,onRetry:()->Unit,liveBatch:(Map<String,Double>)->Unit,commitBatch:(Map<String,Double>)->Unit,onCube:(String)->Unit){")
    s = rep(s, '        Row(verticalAlignment=Alignment.CenterVertically){Text(name,Modifier.weight(1f),color=Am.OnDark,fontSize=13.sp,fontWeight=FontWeight.Bold);TextButton(enabled=!busy,onClick=onReset){Text("Redefinir",fontSize=12.sp)};Bar(ChromeIcons.Close,"Fechar",!busy){onClose()}}',
            '        Row(verticalAlignment=Alignment.CenterVertically){Text(name,Modifier.weight(1f),color=Am.OnDark,fontSize=13.sp,fontWeight=FontWeight.Bold);TextButton(enabled=!busy,onClick=onReset){Text("Redefinir",fontSize=12.sp)};Bar(ChromeIcons.Close,"Fechar",!busy){onClose()}}' + KT_CUBE_UI)
    s = rep(s, "            val drawn=mutableSetOf<String>()",
            '            if(effectId=="ae-curves")AeCurvesEditor(params,keys,busy,liveBatch,commitBatch)\n            val drawn=mutableSetOf<String>()')
    s = rep(s, ",fxParamError,{if(fxParamIndex>=0)loadFxSchema(fxParamIndex)})}",
            ',fxParamError,{if(fxParamIndex>=0)loadFxSchema(fxParamIndex)},{m->liveFxParams(args("id" to id,"index" to fxParamIndex,"params" to JSONObject().apply{m.forEach{(k,v)->put(k,v)}}))},{m->command("effects.setParams",args("id" to id,"index" to fxParamIndex,"params" to JSONObject().apply{m.forEach{(k,v)->put(k,v)}}))},{text->command("effects.setParam",args("id" to id,"index" to fxParamIndex,"param" to "cubeData","value" to text))})}')

    kt_p.write_text(s, encoding="utf-8")
    api_p.write_text(a, encoding="utf-8")
    rc_p.write_text(r, encoding="utf-8")
    gpu_p.write_text(g, encoding="utf-8")
    cat_p.write_text(c, encoding="utf-8")
    host_p.write_text(h, encoding="utf-8")
    ae_p.write_text(AE_DATA_JS, encoding="utf-8")
    print("Genesys V14 overlay applied")


if __name__ == "__main__":
    main()
