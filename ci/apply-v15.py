#!/usr/bin/env python3
"""Genesys V15 — "Efeitos do After Effects: desfoque, distorcao, geracao e transicoes" (overlay sobre V14).

Aplica sobre a arvore pos-V14 (HEAD e06f8ad9 + V14 local):
  - ui/gpu-data.js: 19 novas gpuDefinitions (ae-fractal-noise, bilateral-blur,
    smart-blur, cc-plastic, cc-glass, cc-ball-action, cc-burn-film,
    cc-wide-time, cell-pattern, write-on, iris-wipe, gradient-wipe, keylight,
    vegas, paint-bucket, median, texturize, time-displacement,
    cc-force-motion-blur) + 14 defs existentes editados (item 14: parametros
    do AE que faltavam — radial fast blur, add grain, smear, lens, light
    burst, prism/chromatic, ripple, shatter, optical flares, remove grain,
    light leaks, cross glitch, VHS, mesh warp, liquify)
  - ui/effects-data.js: 13 novas entradas no catalogo novaCatalog (as outras
    6 ja existem)
  - ui/ae-data.js: 40 entradas novas na tabela matchName (101 -> 141)
  - ui/genesys-render-core.js: especiais de tempo (widetime/timedisp/
    forcemotionblur), shape no shatter, streak nos flares, quality no
    mesh/liquify

Nao toca em ui/index.html, em .github/workflows/android.yml, em Kotlin nem
em genesys-native-api.js. Sem compilacao GLSL local (fica para o aparelho).
Uso: python3 ci/apply-v15.py source
"""
import json
import sys
from pathlib import Path


def rep(s, a, b):
    """Substitui a por b em s; a tem que ocorrer EXATAMENTE 1 vez."""
    assert s.count(a) == 1, (a[:120], s.count(a))
    return s.replace(a, b, 1)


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


def _tex(pid, source="content"):
    return {"id": pid, "tag": "texture", "type": "sampler2D", "value": 0, "source": source}

# ------------------------------------------------------------------ GLSL (V15)
# Regras do motor Genesys: "#version 300 es", precision highp, texture() (nao
# texture2D), "out vec4 fragColor" (nao gl_FragColor), lacos com limites
# constantes, sem nomear variavel como funcao nativa (mix/step/length...).

# ---------------------------------------------------------------- GLSL (V15)
# Efeitos proprios da V15 (escritos para o motor Genesys; a referencia de
# matematica e o XML do Nova quando existir, e o comportamento do AE).
# Regras do motor: "#version 300 es", precision highp, texture() (nao
# texture2D), "out vec4 fragColor", lacos com limites constantes, sem nomear
# variavel como funcao nativa (mix/step/length...). Por isso nenhum parametro
# se chama "mix" — usa-se "mixAmount".

# Bilateral Blur (ADBE Bilateral Blur): desfoque que preserva bordas — peso
# espacial gaussiano x peso de alcance (diferenca de cor). 2 passes
# separaveis (H e V), 9 taps por passe. O AE usa vizinhanca 2D; o separavel
# e a aproximacao padrao (mesma familia do gaussian-blur do motor).
BILATERAL_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acTexelSize;
uniform float acEscalaDePixel;
uniform int acPass;
uniform sampler2D inputImg;
uniform sampler2D blurbuf;
uniform float radius;
uniform float sigmaColor;
uniform float mixAmount;
vec4 bilateral(sampler2D s,vec2 dir){
    vec4 c0=texture(s,acScreenNorm);
    vec2 stepUv=dir*acTexelSize*max(radius,0.0)*acEscalaDePixel/4.0;
    vec4 acc=c0;
    float wsum=1.0;
    float sc=max(sigmaColor,0.001);
    for(int i=1;i<=4;i++){
        float fi=float(i);
        float ws=exp(-(fi*fi)/8.0);
        vec2 off=stepUv*fi;
        vec4 c1=texture(s,acScreenNorm+off);
        vec4 c2=texture(s,acScreenNorm-off);
        float d1=length(c1.rgb-c0.rgb);
        float d2=length(c2.rgb-c0.rgb);
        float w1=ws*exp(-(d1*d1)/(2.0*sc*sc));
        float w2=ws*exp(-(d2*d2)/(2.0*sc*sc));
        acc+=c1*w1+c2*w2;
        wsum+=w1+w2;
    }
    return acc/wsum;
}
void main(){
    if(acPass==0){
        if(radius<=0.0){fragColor=texture(inputImg,acScreenNorm);return;}
        fragColor=bilateral(inputImg,vec2(1.0,0.0));
        return;
    }
    vec4 o=texture(inputImg,acScreenNorm);
    vec4 b=radius<=0.0?texture(blurbuf,acScreenNorm):bilateral(blurbuf,vec2(0.0,1.0));
    fragColor=vec4(mix(o.rgb,b.rgb,clamp(mixAmount/100.0,0.0,1.0)),o.a);
}
"""

# Smart Blur (ADBE Smart Blur): desfoca onde o contraste local e baixo e
# preserva as bordas (onde o contraste passa do limiar, nao desfoca).
SMART_BLUR_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acTexelSize;
uniform float acEscalaDePixel;
uniform sampler2D inputImg;
uniform float radius;
uniform float threshold;
uniform float mixAmount;
void main(){
    vec4 o=texture(inputImg,acScreenNorm);
    if(radius<=0.0||mixAmount<=0.0){fragColor=o;return;}
    vec2 st=acTexelSize*max(radius,0.0)*acEscalaDePixel;
    vec3 acc=vec3(0.0);
    float wsum=0.0;
    float lmin=1.0;
    float lmax=0.0;
    for(int j=-2;j<=2;j++){
        for(int i=-2;i<=2;i++){
            vec2 off=vec2(float(i),float(j))*st*0.5;
            vec4 c=texture(inputImg,acScreenNorm+off);
            float l=dot(c.rgb,vec3(0.2126,0.7152,0.0722));
            if(i>=-1&&i<=1&&j>=-1&&j<=1){lmin=min(lmin,l);lmax=max(lmax,l);}
            float w=1.0/(1.0+float(abs(i)+abs(j)));
            acc+=c.rgb*w;
            wsum+=w;
        }
    }
    vec3 blurred=acc/wsum;
    float edge=lmax-lmin;
    float k=1.0-smoothstep(threshold,threshold*1.5+0.001,edge);
    vec3 outc=mix(o.rgb,blurred,k*clamp(mixAmount/100.0,0.0,1.0));
    fragColor=vec4(clamp(outc,0.0,1.0),o.a);
}
"""

# CC Ball Action: grade de esferas 3D. O Nova roda na CPU (stage="ballaction",
# area_sample do AE + buffer de profundidade); aqui e uma aproximacao GLSL:
# cada celula da grade vira uma esfera sombreada (difusa + especular) com a
# cor da camada amostrada no centro da celula, deslocada por Scatter,
# Rotation (inclinacao/rotação do deslocamento de amostra) e Twist (giro do
# deslocamento conforme a Twist Property). Sem area sampling (amostra
# pontual) e sem buffer de profundidade — as esferas nao se sobrepoem
# (o deslocamento fica dentro da celula).
BALL_ACTION_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acResolution;
uniform float acAspect;
uniform sampler2D inputImg;
uniform float scatter;
uniform int rotationAxis;
uniform float rotation;
uniform int twistProperty;
uniform float twistAngle;
uniform float gridSpacing;
uniform float ballSize;
uniform float instabilityState;
float hash21(vec2 p){
    vec3 q=fract(vec3(p.xyx)*vec3(0.1031,0.1030,0.0973));
    q+=dot(q,q.yzx+33.33);
    return fract((q.x+q.y)*q.z);
}
float twistFactor(vec2 cell,vec2 cells,vec3 col){
    if(twistProperty==0)return cell.x/max(cells.x,1.0);
    if(twistProperty==1)return cell.y/max(cells.y,1.0);
    if(twistProperty==2)return abs(cell.x/max(cells.x,1.0)-0.5)*2.0;
    if(twistProperty==3)return abs(cell.y/max(cells.y,1.0)-0.5)*2.0;
    if(twistProperty==4)return length((cell+0.5)/max(cells,vec2(1.0))-0.5)*2.0;
    if(twistProperty==5)return hash21(cell+vec2(7.0,3.0));
    if(twistProperty==6)return col.r;
    if(twistProperty==7)return col.g;
    if(twistProperty==8)return col.b;
    if(twistProperty==9)return dot(col,vec3(0.2126,0.7152,0.0722));
    if(twistProperty==10)return max(abs(cell.x/max(cells.x,1.0)-0.5),abs(cell.y/max(cells.y,1.0)-0.5))*2.0;
    if(twistProperty==11)return (cell.x+cell.y)/max(cells.x+cells.y,1.0);
    return cell.y/max(cells.y,1.0);
}
void main(){
    float cell=max(gridSpacing,1.0);
    vec2 px=acScreenNorm*acResolution;
    vec2 cells=acResolution/cell;
    vec2 ci=floor(px/cell);
    vec2 cc=(ci+0.5)*cell;
    float h1=hash21(ci+vec2(instabilityState*0.37,instabilityState*0.11));
    float h2=hash21(ci+vec2(13.7,instabilityState*0.53));
    vec2 ballC=cc+vec2(h1-0.5,h2-0.5)*scatter*0.2;
    float r=cell*clamp(ballSize,0.0,2000.0)/100.0*0.5;
    vec2 d=px-ballC;
    float dist=length(d);
    float edge=1.0-smoothstep(r-max(1.0,r*0.08),r,dist);
    if(edge<=0.0||r<=0.0){fragColor=vec4(0.0);return;}
    vec3 base=texture(inputImg,clamp(ballC/acResolution,0.0,1.0)).rgb;
    float tf=twistFactor(ci,cells,base);
    float tw=radians(twistAngle)*tf;
    float rot=radians(rotation);
    vec2 off=d*0.0;
    float cs=cos(tw),sn=sin(tw);
    off=vec2(d.x*cs-d.y*sn,d.x*sn+d.y*cs);
    float cr=cos(rot),sr=sin(rot);
    if(rotationAxis==0){off.y*=max(cr,0.05);}
    else if(rotationAxis==1){off.x*=max(cr,0.05);}
    else if(rotationAxis==2){off=vec2(off.x*cr-off.y*sr,off.x*sr+off.y*cr);}
    else if(rotationAxis==3){off.y*=max(cr,0.05);off.x*=max(cr,0.05);}
    else if(rotationAxis==4){off.y*=max(cr,0.05);off=vec2(off.x*cr-off.y*sr,off.x*sr+off.y*cr);}
    else if(rotationAxis==5){off.x*=max(cr,0.05);off=vec2(off.x*cr-off.y*sr,off.x*sr+off.y*cr);}
    else if(rotationAxis==6){off.y*=max(cr,0.05);off.x*=max(cr,0.05);off=vec2(off.x*cr-off.y*sr,off.x*sr+off.y*cr);}
    else if(rotationAxis==7){off=vec2(off.x*cr-off.y*sr,off.x*sr+off.y*cr);off.y*=max(cr,0.05);}
    else if(rotationAxis==8){off=vec2(off.x*cr-off.y*sr,off.x*sr+off.y*cr);off.x*=max(cr,0.05);}
    vec2 samplePx=clamp(ballC+off*0.35,vec2(0.0),acResolution);
    vec3 col=texture(inputImg,samplePx/acResolution).rgb;
    float nz=sqrt(max(r*r-dist*dist,0.0))/max(r,0.0001);
    vec3 n=normalize(vec3(d/max(r,0.0001),nz));
    vec3 L=normalize(vec3(-0.5,-0.5,0.7));
    float dif=0.35+0.65*max(dot(n,L),0.0);
    vec3 V=vec3(0.0,0.0,1.0);
    float spec=pow(max(dot(reflect(-L,n),V),0.0),16.0)*0.6;
    vec3 outc=col*dif+vec3(spec);
    fragColor=vec4(clamp(outc,0.0,1.0),edge);
}
"""

# Cell Pattern (ADBE Cell Pattern): padrao de celulas por Voronoi (F1/F2).
# O AE tem ~10 padroes; aqui 6 (Bubbles, Crystallize, Pillow, Mixed Crystals,
# Kaleidoscope, Tubular) + Invert, Contrast, Brightness, Size, Offset,
# Evolution e Random Seed. Evolution desloca o espaco de ruido (aproximacao:
# o AE usa a Evolution como semente temporal da grade).
CELL_PATTERN_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform float acAspect;
uniform sampler2D inputImg;
uniform int pattern;
uniform bool invert;
uniform float contrast;
uniform float brightness;
uniform float size;
uniform vec2 offset;
uniform float evolution;
uniform float randomSeed;
vec2 hash22(vec2 p){
    vec3 q=fract(vec3(p.xyx)*vec3(0.1031,0.1030,0.0973));
    q+=dot(q,q.yzx+33.33);
    return fract((q.xx+q.yz)*q.zy);
}
void main(){
    vec4 o=texture(inputImg,acScreenNorm);
    vec2 uv=(acScreenNorm-offset)*vec2(acAspect,1.0);
    vec2 p=uv*max(size,1.0)*0.1+vec2(evolution*0.005,evolution*0.003);
    vec2 ip=floor(p);
    vec2 fp=fract(p);
    float f1=8.0;
    float f2=8.0;
    float cellHash=0.0;
    for(int j=-1;j<=1;j++){
        for(int i=-1;i<=1;i++){
            vec2 g=vec2(float(i),float(j));
            vec2 h=hash22(ip+g+vec2(randomSeed*0.13,randomSeed*0.07));
            vec2 r=g+h-fp;
            float d=dot(r,r);
            if(d<f1){f2=f1;f1=d;cellHash=h.x;}
            else if(d<f2){f2=d;}
        }
    }
    f1=sqrt(f1);
    f2=sqrt(f2);
    float v=0.0;
    if(pattern==0)v=clamp((f2-f1)*3.0,0.0,1.0);
    else if(pattern==1)v=cellHash;
    else if(pattern==2)v=1.0-f1;
    else if(pattern==3)v=clamp((f1+cellHash)*0.5,0.0,1.0);
    else if(pattern==4)v=0.5+0.5*cos(f1*6.2831853);
    else v=abs(sin(f1*9.0));
    v=(v-0.5)*(contrast/100.0)+0.5+brightness/100.0;
    if(invert)v=1.0-v;
    fragColor=vec4(vec3(clamp(v,0.0,1.0)),o.a);
}
"""

# Write-on (ADBE Write-on): traco de pincel ao longo de um segmento. O AE
# acumula o caminho keyframeado do Brush Position; o Genesys desenha UM
# segmento (startPoint -> endPoint) revelado por progress (keyframeavel) —
# a ponta e mix(start,end,progress). Multiplos segmentos = varias
# instancias do efeito.
WRITE_ON_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acResolution;
uniform float acAspect;
uniform sampler2D inputImg;
uniform vec2 startPoint;
uniform vec2 endPoint;
uniform float progress;
uniform float brushSize;
uniform float brushHardness;
uniform vec4 brushColor;
uniform float brushOpacity;
uniform int paintStyle;
float distSeg(vec2 p,vec2 a,vec2 b){
    vec2 ab=b-a;
    float t=clamp(dot(p-a,ab)/max(dot(ab,ab),1e-6),0.0,1.0);
    return length(p-(a+ab*t));
}
void main(){
    vec4 o=texture(inputImg,acScreenNorm);
    vec2 px=acScreenNorm*acResolution;
    vec2 a=startPoint*acResolution;
    vec2 b=endPoint*acResolution;
    vec2 tip=mix(a,b,clamp(progress,0.0,1.0));
    float w=max(brushSize,0.5)*0.5;
    float hard=clamp(brushHardness/100.0,0.0,1.0);
    float d=distSeg(px,a,tip);
    float mask=1.0-smoothstep(w*hard,max(w,w*hard+0.5),d);
    float amt=mask*clamp(brushOpacity/100.0,0.0,1.0);
    if(paintStyle==1){
        fragColor=vec4(brushColor.rgb,brushColor.a*amt);
        return;
    }
    if(paintStyle==2){
        fragColor=vec4(o.rgb,o.a*mask);
        return;
    }
    fragColor=vec4(mix(o.rgb,brushColor.rgb,amt),o.a);
}
"""

# Iris Wipe (ADBE Iris Wipe): transicao por iris — abertura poligonal com N
# lados que cresce com Transition Completion; fora da abertura a camada some.
IRIS_WIPE_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform float acAspect;
uniform sampler2D inputImg;
uniform float completion;
uniform int irisPoints;
uniform vec2 center;
uniform float feather;
void main(){
    vec4 o=texture(inputImg,acScreenNorm);
    if(completion>=1.0){fragColor=o;return;}
    if(completion<=0.0){fragColor=vec4(o.rgb,0.0);return;}
    vec2 q=(acScreenNorm-center)*vec2(acAspect,1.0);
    float dist=length(q);
    float ang=atan(q.y,q.x);
    float n=max(float(irisPoints),3.0);
    float seg=6.2831853/n;
    float a=mod(ang,seg)-seg*0.5;
    float rPoly=cos(3.14159265/n)/max(cos(a),0.0001);
    float maxR=length(vec2(acAspect,1.0))*0.75;
    float R=completion*maxR;
    float rr=dist/max(rPoly,0.0001);
    float f=max(feather,0.0)*0.2+0.001;
    float mask=1.0-smoothstep(R-f, R+f, rr);
    fragColor=vec4(o.rgb,o.a*mask);
}
"""

# Gradient Wipe (ADBE Gradient Wipe): transicao pelo gradiente de uma camada
# de mapa (luminancia): o pixel some quando o gradiente passa do limiar.
GRADIENT_WIPE_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform sampler2D inputImg;
uniform sampler2D mapImg;
uniform float completion;
uniform float softness;
uniform int invertGradient;
uniform int placement;
void main(){
    vec4 o=texture(inputImg,acScreenNorm);
    if(completion<=0.0){fragColor=vec4(o.rgb,0.0);return;}
    if(completion>=1.0){fragColor=o;return;}
    vec2 muv=acScreenNorm;
    if(placement==1)muv=fract(acScreenNorm*2.0);
    else if(placement==2)muv=acScreenNorm*0.5+0.25;
    vec4 m=texture(mapImg,clamp(muv,0.0,1.0));
    float g=dot(m.rgb,vec3(0.2126,0.7152,0.0722));
    if(invertGradient==1)g=1.0-g;
    float s=max(softness,0.001);
    float mask=smoothstep(completion-s,completion+s,g);
    fragColor=vec4(o.rgb,o.a*mask);
}
"""

# Keylight: keying profissional (aproximacao). O Keylight real usa a
# matematica de screen matte no espaco de cor com Clip Black/White e
# Screen Gain/Balance; aqui a distancia euclidiana ate a Screen Colour
# (com ganho e balanco) passa pelo clip — o comportamento (cor de fundo some,
# bordas com despill) e o mesmo, os numeros nao sao bit-identicos.
KEYLIGHT_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acTexelSize;
uniform sampler2D inputImg;
uniform vec4 screenColor;
uniform float screenGain;
uniform float screenBalance;
uniform float clipBlack;
uniform float clipWhite;
uniform float preBlur;
uniform float despillBias;
uniform int view;
void main(){
    vec4 o=texture(inputImg,acScreenNorm);
    vec3 c=o.rgb;
    if(preBlur>0.0){
        vec3 b=texture(inputImg,acScreenNorm+vec2(acTexelSize.x,0.0)).rgb
              +texture(inputImg,acScreenNorm-vec2(acTexelSize.x,0.0)).rgb
              +texture(inputImg,acScreenNorm+vec2(0.0,acTexelSize.y)).rgb
              +texture(inputImg,acScreenNorm-vec2(0.0,acTexelSize.y)).rgb;
        b*=0.25;
        c=mix(c,b,clamp(preBlur/10.0,0.0,1.0));
    }
    vec3 delta=c-screenColor.rgb;
    float d=length(delta);
    float t=d*(screenGain/100.0)+(screenBalance-50.0)/100.0*0.5;
    float cb=clipBlack/100.0;
    float cw=max(clipWhite/100.0,cb+0.001);
    float matte=smoothstep(cb,cw,t);
    if(view==1){fragColor=vec4(vec3(matte),1.0);return;}
    float spill=1.0-matte;
    float lum=dot(c,vec3(0.2126,0.7152,0.0722));
    vec3 despilled=mix(c,vec3(lum),clamp(spill,0.0,1.0)*clamp(despillBias/100.0,0.0,1.0));
    fragColor=vec4(clamp(despilled,0.0,1.0),o.a*matte);
}
"""

# Vegas (ADBE Vegas): tracos animados. O AE segue um caminho de mascara; o
# Genesys nao tem mascaras, entao o caminho e um circulo ou uma linha
# (shape) com segmentos (dashes) animados por speed.
VEGAS_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform float acTime;
uniform float acAspect;
uniform vec2 acResolution;
uniform sampler2D inputImg;
uniform int shape;
uniform vec2 center;
uniform float radius;
uniform float rotation;
uniform int segments;
uniform float dashLength;
uniform float width;
uniform vec4 strokeColor;
uniform float opacity;
uniform float speed;
void main(){
    vec4 o=texture(inputImg,acScreenNorm);
    vec2 q=(acScreenNorm-center)*vec2(acAspect,1.0);
    float n=max(float(segments),1.0);
    float on=0.0;
    float hw=max(width,0.5)/max(min(acResolution.x,acResolution.y),1.0);
    if(shape==0){
        float dist=length(q);
        float ang=atan(q.y,q.x)+radians(rotation);
        float ph=fract(ang/6.2831853*n-acTime*speed);
        on=step(ph,clamp(dashLength,0.0,1.0));
        float edge=1.0-smoothstep(hw*0.5,hw,abs(dist-radius));
        on*=edge;
    }else{
        float a=radians(rotation);
        vec2 dir=vec2(cos(a),sin(a));
        vec2 perp=vec2(-dir.y,dir.x);
        float along=dot(q,dir);
        float across=abs(dot(q,perp));
        float ph=fract((along+1.0)*0.5*n-acTime*speed);
        on=step(ph,clamp(dashLength,0.0,1.0));
        float edge=1.0-smoothstep(hw*0.5,hw,across);
        on*=edge;
    }
    float amt=on*clamp(opacity/100.0,0.0,1.0);
    fragColor=vec4(mix(o.rgb,strokeColor.rgb,amt),o.a);
}
"""

# Paint Bucket (ADBE Paint Bucket): preenchimento por tolerancia a partir de
# um ponto-semente. Flood fill exato nao cabe num passe; aqui e jump
# flooding: a cada iteracao (acIteration) a mascara se propaga 2^k px
# (k = iteracao) — com steps=10 cobre ~1023 px. Vaza por frestas de 1 px
# nos saltos grossos (limitacao documentada). O motor roda os passes a cada
# iteracao; inputImg usa source "original" para a mascara sempre ler a
# camada original, nao o composto da iteracao anterior.
PAINT_BUCKET_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acTexelSize;
uniform vec2 acResolution;
uniform int acPass;
uniform int acIteration;
uniform sampler2D inputImg;
uniform sampler2D fillbuf;
uniform vec2 seedPoint;
uniform float tolerance;
uniform vec4 fillColor;
void main(){
    vec4 o=texture(inputImg,acScreenNorm);
    if(acPass==0){
        vec3 seed=texture(inputImg,seedPoint).rgb;
        float similar=step(length(o.rgb-seed),max(tolerance,0.0));
        float m=0.0;
        if(acIteration==0){
            float d=length((acScreenNorm-seedPoint)*acResolution);
            m=similar*step(d,1.5);
        }else{
            float jump=pow(2.0,float(acIteration));
            vec2 j=acTexelSize*jump;
            m=texture(fillbuf,acScreenNorm).r;
            m=max(m,texture(fillbuf,acScreenNorm+vec2(j.x,0.0)).r);
            m=max(m,texture(fillbuf,acScreenNorm-vec2(j.x,0.0)).r);
            m=max(m,texture(fillbuf,acScreenNorm+vec2(0.0,j.y)).r);
            m=max(m,texture(fillbuf,acScreenNorm-vec2(0.0,j.y)).r);
            m*=similar;
        }
        fragColor=vec4(m,m,m,1.0);
        return;
    }
    float mask=texture(fillbuf,acScreenNorm).r;
    float amt=mask*fillColor.a;
    fragColor=vec4(mix(o.rgb,fillColor.rgb,amt),o.a);
}
"""

# Median (ADBE Median): mediana 3x3 com espacamento (radius) — reducao de
# ruido. Mediana por canal (marginal), rede de ordenacao por bolha (36
# comparacoes por canal). Radius 1..5 afasta os taps (aproxima janelas
# maiores sem o custo do 5x5 exato).
MEDIAN_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acTexelSize;
uniform float acEscalaDePixel;
uniform sampler2D inputImg;
uniform float radius;
uniform float mixAmount;
void cs(inout float a,inout float b){float m=min(a,b);b=max(a,b);a=m;}
float median9(float v[9]){
    for(int i=0;i<9;i++){
        for(int j=i+1;j<9;j++){cs(v[i],v[j]);}
    }
    return v[4];
}
void main(){
    vec4 o=texture(inputImg,acScreenNorm);
    if(mixAmount<=0.0){fragColor=o;return;}
    vec2 st=acTexelSize*max(radius,1.0)*acEscalaDePixel;
    float r[9];
    float g[9];
    float b[9];
    int k=0;
    for(int j=-1;j<=1;j++){
        for(int i=-1;i<=1;i++){
            vec4 c=texture(inputImg,acScreenNorm+vec2(float(i),float(j))*st);
            r[k]=c.r;g[k]=c.g;b[k]=c.b;
            k++;
        }
    }
    vec3 med=vec3(median9(r),median9(g),median9(b));
    fragColor=vec4(mix(o.rgb,med,clamp(mixAmount/100.0,0.0,1.0)),o.a);
}
"""

# Texturize (ADBE Texturize): aplica uma camada como textura sobre a camada,
# com posicionamento (Stretch/Tile/Center) e modo de mescla.
TEXTURIZE_FRAG = """#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform sampler2D inputImg;
uniform sampler2D textureImg;
uniform int placement;
uniform int blendMode;
uniform float mixAmount;
void main(){
    vec4 o=texture(inputImg,acScreenNorm);
    vec2 tuv=acScreenNorm;
    if(placement==1)tuv=fract(acScreenNorm*2.0);
    else if(placement==2)tuv=acScreenNorm*0.5+0.25;
    vec4 t=texture(textureImg,clamp(tuv,0.0,1.0));
    vec3 base=o.rgb;
    vec3 tex=t.rgb;
    vec3 blended=tex;
    if(blendMode==1)blended=base*tex;
    else if(blendMode==2)blended=1.0-(1.0-base)*(1.0-tex);
    else if(blendMode==3)blended=mix(2.0*base*tex,1.0-2.0*(1.0-base)*(1.0-tex),step(0.5,base));
    else if(blendMode==4)blended=mix(2.0*base*tex+base*base*(1.0-2.0*tex),sqrt(max(base,0.0))*(2.0*tex-1.0)+2.0*base*(1.0-tex),step(0.5,tex));
    vec3 outc=mix(base,blended,clamp(mixAmount/100.0,0.0,1.0));
    fragColor=vec4(clamp(outc,0.0,1.0),o.a);
}
"""

# ------------------------------------------- defs portados do Nova (XML)
# Port mecanico de assets/effects/ae-fractal-noise.xml, cc-plastic.xml,
# cc-glass.xml e cc-burn-film.xml (extraidos do APK do Nova com unzip -p;
# os arquivos NAO foram copiados para dentro do Genesys).
# Portes mecanicos dos XMLs do Nova — gerado por /tmp/v15/port.py. NAO EDITAR A MAO.



AE_FRACTAL_NOISE_FRAG = '#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform sampler2D grade;\nuniform int fractalType;\nuniform int noiseType;\nuniform bool invert;\nuniform float contrast;\nuniform float brightness;\nuniform int overflow;\nuniform float rotation;\nuniform bool uniformScaling;\nuniform float scale;\nuniform float scaleWidth;\nuniform float scaleHeight;\nuniform vec2 offset;\nuniform bool perspectiveOffset;\nuniform float complexity;\nuniform float subInfluence;\nuniform float subScaling;\nuniform float subRotation;\nuniform vec2 subOffset;\nuniform bool centerSubscale;\nuniform float evolution;\nuniform bool cycleEvolution;\nuniform int cycleRevolutions;\nuniform int randomSeed;\nuniform int acEntradaDePe;\nuniform float acEscalaDePixel;\nuniform int acIteration;\nuniform int acPass;\nuniform vec2 acResolution;\nint z0;   // 0, mas o compilador não sabe: os laços do double emulado não são desenrolados\n\n// ============================================================ o double emulado (o do cc-lens.xml / CC Vector Blur)\n// uvec2(alto, baixo) com os bits de um double IEEE-754. Só números normais e zero.\nconst uvec2 D_UM = uvec2(0x3FF00000u, 0u);\nconst uvec2 D_X0 = uvec2(0x40BEE92Bu, 0x851EB852u);   // 7913,17\nconst uvec2 D_Y0 = uvec2(0x40C2F7DDu, 0x70A3D70Au);   // 9711,73\n\nbool dZero(uvec2 a) { return (a.x & 0x7FFFFFFFu) == 0u && a.y == 0u; }\nuint dSinal(uvec2 a) { return a.x >> 31; }\nint dExpo(uvec2 a) { return int((a.x >> 20) & 0x7FFu) - 1023; }\nuvec2 dMant(uvec2 a) { return uvec2((a.x & 0xFFFFFu) | 0x100000u, a.y); }\nuvec2 dNeg(uvec2 a) { return dZero(a) ? a : uvec2(a.x ^ 0x80000000u, a.y); }\nuvec2 dEscala2(uvec2 a, int k) { return dZero(a) ? a : uvec2(a.x + uint(k << 20), a.y); }\n\nuvec2 soma64(uvec2 a, uvec2 b) { uint lo = a.y + b.y; return uvec2(a.x + b.x + (lo < a.y ? 1u : 0u), lo); }\nuvec2 sub64(uvec2 a, uvec2 b) { return uvec2(a.x - b.x - (a.y < b.y ? 1u : 0u), a.y - b.y); }\nbool menor64(uvec2 a, uvec2 b) { return a.x < b.x || (a.x == b.x && a.y < b.y); }\nuvec2 shl64(uvec2 a, int n) {\n    if (n == 0) return a;\n    if (n >= 64) return uvec2(0u);\n    if (n >= 32) return uvec2(a.y << (n - 32), 0u);\n    return uvec2((a.x << n) | (a.y >> (32 - n)), a.y << n);\n}\nuvec2 shr64(uvec2 a, int n) {\n    if (n == 0) return a;\n    if (n >= 64) return uvec2(0u);\n    if (n >= 32) return uvec2(0u, a.x >> (n - 32));\n    return uvec2(a.x >> n, (a.y >> n) | (a.x << (32 - n)));\n}\nuvec2 dMontar(uint s, int e, uvec2 m) {\n    return uvec2((s << 31) | (uint(e + 1023) << 20) | (m.x & 0xFFFFFu), m.y);\n}\nuvec2 dArredondar(uint s, int e, uvec2 m56) {\n    uint extra = m56.y & 7u;\n    uvec2 m = shr64(m56, 3);\n    if (extra > 4u || (extra == 4u && (m.y & 1u) == 1u)) m = soma64(m, uvec2(0u, 1u));\n    if (m.x >= 0x200000u) { m = shr64(m, 1); e += 1; }\n    return dMontar(s, e, m);\n}\nuvec2 dMul(uvec2 a, uvec2 b) {\n    if (dZero(a) || dZero(b)) return uvec2((dSinal(a) ^ dSinal(b)) << 31, 0u);\n    uvec2 ma = dMant(a), mb = dMant(b);\n    uint A[4];\n    uint B[4];\n    uint P[8];\n    A[0] = ma.y & 0xFFFFu; A[1] = ma.y >> 16; A[2] = ma.x & 0xFFFFu; A[3] = ma.x >> 16;\n    B[0] = mb.y & 0xFFFFu; B[1] = mb.y >> 16; B[2] = mb.x & 0xFFFFu; B[3] = mb.x >> 16;\n    for (int i = 0; i < 8; i++) P[i] = 0u;\n    for (int i = 0; i < 4; i++) {\n        uint c = 0u;\n        for (int j = 0; j < 4; j++) {\n            uint t = A[i] * B[j] + P[i + j] + c;\n            P[i + j] = t & 0xFFFFu;\n            c = t >> 16;\n        }\n        P[i + 4] = c;\n    }\n    uvec2 alto = uvec2((P[7] << 16) | P[6], (P[5] << 16) | P[4]);\n    uvec2 baixo = uvec2((P[3] << 16) | P[2], (P[1] << 16) | P[0]);\n    int e = dExpo(a) + dExpo(b);\n    int sh = 49;\n    if ((alto.x & 0x200u) != 0u) { sh = 50; e += 1; }\n    uvec2 m = shl64(alto, 64 - sh) | shr64(baixo, sh);\n    if (shl64(baixo, 64 - sh) != uvec2(0u)) m.y |= 1u;\n    return dArredondar(dSinal(a) ^ dSinal(b), e, m);\n}\nuvec2 dSoma(uvec2 a, uvec2 b) {\n    if (dZero(a)) return dZero(b) ? uvec2((dSinal(a) & dSinal(b)) << 31, 0u) : b;\n    if (dZero(b)) return a;\n    if (menor64(uvec2(a.x & 0x7FFFFFFFu, a.y), uvec2(b.x & 0x7FFFFFFFu, b.y))) { uvec2 t = a; a = b; b = t; }\n    int e = dExpo(a);\n    int d = e - dExpo(b);\n    uvec2 ma = shl64(dMant(a), 3), mb = shl64(dMant(b), 3);\n    if (d >= 60) {\n        mb = uvec2(0u, 1u);\n    } else if (d > 0) {\n        uvec2 r = shr64(mb, d);\n        if (shl64(r, d) != mb) r.y |= 1u;\n        mb = r;\n    }\n    uvec2 m;\n    if (dSinal(a) == dSinal(b)) {\n        m = soma64(ma, mb);\n        if (m.x >= 0x1000000u) {\n            uint st = m.y & 1u;\n            m = shr64(m, 1);\n            m.y |= st;\n            e += 1;\n        }\n    } else {\n        m = sub64(ma, mb);\n        if (m == uvec2(0u)) return uvec2(0u);\n        while (m.x < 0x800000u) { m = shl64(m, 1); e -= 1; }\n    }\n    return dArredondar(dSinal(a), e, m);\n}\nuvec2 dSub(uvec2 a, uvec2 b) { return dSoma(a, dNeg(b)); }\nuvec2 dDiv(uvec2 a, uvec2 b) {\n    uint s = dSinal(a) ^ dSinal(b);\n    if (dZero(a)) return uvec2(s << 31, 0u);\n    uvec2 ma = dMant(a), mb = dMant(b);\n    int e = dExpo(a) - dExpo(b);\n    if (menor64(ma, mb)) { ma = shl64(ma, 1); e -= 1; }\n    uvec2 q = uvec2(0u), resto = ma;\n    for (int i = 0; i < 55 + z0; i++) {\n        q = shl64(q, 1);\n        if (!menor64(resto, mb)) { resto = sub64(resto, mb); q.y |= 1u; }\n        resto = shl64(resto, 1);\n    }\n    q = shl64(q, 1);\n    if (resto != uvec2(0u)) q.y |= 1u;\n    return dArredondar(s, e, q);\n}\n/** trunc (para o zero), para |a| < 2^31. */\nint dTrunc(uvec2 a) {\n    if (dZero(a)) return 0;\n    int e = dExpo(a);\n    if (e < 0) return 0;\n    if (e > 30) return dSinal(a) == 1u ? -0x7FFFFFFF : 0x7FFFFFFF;\n    int v = int(shr64(dMant(a), 52 - e).y);\n    return dSinal(a) == 1u ? -v : v;\n}\nuvec2 dDeInt(int i) {\n    if (i == 0) return uvec2(0u);\n    uint u = uint(abs(i));\n    int e = 31;\n    while ((u & 0x80000000u) == 0u) { u <<= 1; e--; }\n    return dMontar(i < 0 ? 1u : 0u, e, shl64(uvec2(0u, u), 21));\n}\nuvec2 dDeFloat(float f) {\n    uint b = floatBitsToUint(f);\n    uint E = (b >> 23) & 0xFFu;\n    if (E == 0u) return uvec2(b & 0x80000000u, 0u);\n    uvec2 m = shl64(uvec2(0u, b & 0x7FFFFFu), 29);\n    return uvec2((b & 0x80000000u) | (uint(int(E) - 127 + 1023) << 20) | m.x, m.y);\n}\n\n// ============================================================ os controles, como o setup do plugin (0x180011b70)\nconst float GRAU = 0.017453292519943295;\nint TIPO;        // o número do AE (1, 3, 4, 5, 7, 8, 9, 11..20)\nint RUIDO;       // 1 Block (só sem Best), 2 Linear, 3 Soft Linear, 4 Spline, 666 o Block da qualidade Best\nint OVERFLOW;    // 1..10 (Invert soma 4; 9 e 10 = o Soft Clamp simétrico dos tipos de meio-tom)\nfloat CONTRASTE, BRILHO, SUBINF, R, F, FX, FY, RC, RS, M_D, M_E, M_F, M_10, W0, FRAC;\nint N;\nvec2 OFF;        // o Offset Turbulence, em px da camada\nfloat LARG, ALT; // a camada, em px dela\n\n/** O parâmetro FIXED como o plugin recebe: raw/65536 em float32. */\nfloat fixo(float v) { return float(int(round(v * 65536.0))) / 65536.0; }\n\nvoid preparar(vec2 cheia, float esc) {\n    int tipos[17] = int[17](1, 3, 4, 5, 7, 8, 9, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20);\n    TIPO = tipos[clamp(fractalType, 0, 16)];\n    RUIDO = clamp(noiseType, 0, 3) + 1;\n    LARG = cheia.x / esc;\n    ALT = cheia.y / esc;\n    OFF = offset * vec2(LARG, ALT);\n    CONTRASTE = fixo(contrast) * 2.55;\n    BRILHO = fixo(brightness) * 2.55;\n    float cx = fixo(complexity);\n    OVERFLOW = clamp(overflow, 0, 3) + 1;\n    if (CONTRASTE <= 0.0) { CONTRASTE = 0.0; cx = 1.0; }\n    if (RUIDO == 1) RUIDO = 666;   // a qualidade Best\n    SUBINF = fixo(subInfluence) * 0.01;\n    R = 100.0 / fixo(subScaling);\n    if (invert) { OVERFLOW += 4; BRILHO = -BRILHO; }\n    if (TIPO == 1 || TIPO == 7 || TIPO == 8 || TIPO == 9 || TIPO == 14 || TIPO == 17) {\n        if (OVERFLOW == 2) OVERFLOW = 9;\n        else if (OVERFLOW == 6) OVERFLOW = 10;\n    }\n    float ex = uniformScaling ? fixo(scale) : fixo(scaleWidth);\n    float ey = uniformScaling ? fixo(scale) : fixo(scaleHeight);\n    FY = 1.5 / ey;\n    FX = 1.5 / ex;\n    F = min(FX, FY);\n    float a = fixo(rotation) * GRAU;\n    float c = cos(a), s = sin(a);\n    M_F = s * FX;\n    M_10 = -FY * c;\n    M_D = FX * c;\n    M_E = FY * s;\n    float a2 = fixo(subRotation) * GRAU;\n    RC = cos(a2) * R;\n    RS = sin(a2) * R;\n    if (cx > 4.0) {\n        float fq = F;\n        for (int i = 1; i < 40; i++) {\n            if (int(floor(cx + 2.0)) <= i) break;\n            fq *= R;\n            if (1.2 <= fq) {\n                float c2 = (1.2 - fq / R) / (fq - fq / R) + float(i - 1);\n                cx = max(min(cx, c2), 4.0);\n                break;\n            }\n        }\n    }\n    W0 = F * 0.35;\n    N = int(floor(cx));\n    FRAC = cx - float(N);\n    float norma = 0.0;\n    {\n        float t = 1.0, p = 1.0;\n        for (int k = 0; k < 20; k++) { if (k >= N) break; t += p; p *= SUBINF; }\n        if (FRAC > 0.0) t += FRAC * p;\n        norma = 1.0 / t;\n    }\n    if (TIPO == 1 || TIPO == 7 || TIPO == 8 || TIPO == 9 || TIPO == 17) CONTRASTE *= norma;\n    else if (TIPO == 16) CONTRASTE *= 4.0;\n    else if (TIPO == 20) CONTRASTE = norma * 6.0 * CONTRASTE;\n}\n\n// ============================================================ a grade (passe 0)\nconst uint LCG_A = 0x41C64E6Du;\nconst uint LCG_C = 0x3039u;\nconst int QUARTO = 5898240;          // 90° em 16.16\n\nfloat sorteio(uint s) { return float((s >> 16u) & 0x7FFFu) * (1.0 / 16384.0) - 1.0; }\n\n/** 0x180011890: a B-spline do plugin, na ordem dele (× 0,19). */\nfloat bspline(float p0, float p1, float p2, float p3, float t) {\n    float u = 1.0 - t;\n    float t2 = t * t;\n    float t3 = t2 * t * 3.0;\n    return ((((t3 - t2 * 6.0) + 4.0) * p1 + u * u * u * p0) + ((t2 * 3.0 - t3) + t * 3.0 + 1.0) * p2\n            + t2 * t * p3) * 0.19;\n}\n\nuint sementeDaChave(uint chave, uint periodo) {\n    int k = int(chave);\n    uint m = k >= 0 ? uint(k) % periodo : (periodo - (0u - chave) % periodo) % periodo;\n    return 0x0DAA96F5u - m * 0x145EB7C3u;\n}\n\nfloat valorDaGrade(int n) {\n    float e = fixo(evolution);\n    int ie = int(e * 65536.0 + (e < 0.0 ? -0.5 : 0.5));\n    int q = int(floor(float(ie) / float(QUARTO)));\n    int resto = ie - q * QUARTO;\n    if (resto < 0) { q -= 1; resto += QUARTO; }\n    if (resto >= QUARTO) { q += 1; resto -= QUARTO; }\n    float fr = float(resto) / float(QUARTO);\n    uint periodo = 0x7E900000u;\n    int rev = int(cycleRevolutions + 0.5);\n    if (cycleEvolution && rev > 0) periodo = uint(rev) * 0x1680000u;\n    uint c = uint(int(randomSeed + 0.5)) + uint(q) * uint(QUARTO);\n    uint A = 1u, C = 0u, a = LCG_A, b = LCG_C;\n    uint passos = uint(n + 1);\n    while (passos > 0u) {\n        if ((passos & 1u) != 0u) { A = a * A; C = a * C + b; }\n        b = a * b + b;\n        a = a * a;\n        passos >>= 1u;\n    }\n    float r[6];\n    for (int j = 0; j < 6; j++) r[j] = sorteio(A * sementeDaChave(c + uint(j - 2) * 0x5A0000u, periodo) + C);\n    float t = sorteio(A * 0xBC8CB5u + C) + fr;\n    if (t < 0.0) return bspline(r[0], r[1], r[2], r[3], t + 1.0);\n    if (t > 1.0) return bspline(r[2], r[3], r[4], r[5], t + -1.0);\n    return bspline(r[1], r[2], r[3], r[4], t);\n}\n\n// A grade no buffer: 24 bits por valor (RGB), na faixa ±1,25 (o plugin fica em ±1,14).\nvec4 codifica(float v) {\n    uint q = uint(clamp((v + 1.25) / 2.5, 0.0, 1.0) * 16777215.0 + 0.5);\n    return vec4(float(q >> 16u), float((q >> 8u) & 255u), float(q & 255u), 255.0) / 255.0;\n}\nfloat G(int n) {\n    vec3 c = floor(texelFetch(grade, ivec2(n & 63, n >> 6), 0).rgb * 255.0 + 0.5);\n    return (c.r * 65536.0 + c.g * 256.0 + c.b) / 16777215.0 * 2.5 - 1.25;\n}\n\n/** A constante da oitava em double, reduzida por 2048 (o período da grade), em 11 + 20 bits. */\nvec4 guardar(uint b) {\n    return vec4(float(b & 255u), float((b >> 8) & 255u), float((b >> 16) & 255u), float(b >> 24)) / 255.0;\n}\nuint lerUint(int i) {\n    uvec4 c = uvec4(texelFetch(grade, ivec2(i, 64), 0) * 255.0 + 0.5);\n    return c.x | (c.y << 8) | (c.z << 16) | (c.w << 24);\n}\nuint reduz2048(uvec2 d) {\n    uvec2 t = dEscala2(d, -11);\n    int fl = dTrunc(t);\n    uvec2 m = dSub(d, dEscala2(dDeInt(fl), 11));\n    if (dSinal(m) == 1u && !dZero(m)) m = dSoma(m, uvec2(0x40A00000u, 0u));   // + 2048\n    return uint(max(dTrunc(dEscala2(m, 20)), 0)) & 0x7FFFFFFFu;\n}\n\n/** As constantes das oitavas 1..22 (texel 2k = x, 2k + 1 = y), como o plugin: ox += dx; dx *= r, em double. */\nvec4 constanteDaOitava(int texel) {\n    uvec2 fxD = dDiv(dDeFloat(1.5), dDeFloat(uniformScaling ? fixo(scale) : fixo(scaleWidth)));\n    uvec2 fyD = dDiv(dDeFloat(1.5), dDeFloat(uniformScaling ? fixo(scale) : fixo(scaleHeight)));\n    uvec2 rD = dDiv(dDeFloat(100.0), dDeFloat(fixo(subScaling)));\n    vec2 so = subOffset * vec2(LARG, ALT);\n    uvec2 dx = dDeFloat(-so.x);\n    uvec2 dy = dDeFloat(so.y);\n    if (perspectiveOffset) {\n        uvec2 k = dSub(D_UM, rD);\n        dx = dSub(dx, dMul(dDeFloat(OFF.x - LARG * 0.5), k));\n        dy = dSoma(dMul(dDeFloat(OFF.y - ALT * 0.5), k), dy);\n    }\n    dx = dMul(dx, fxD);\n    dy = dMul(dy, fyD);\n    float a = fixo(rotation) * GRAU;\n    uvec2 c = dDeFloat(cos(a)), s = dDeFloat(sin(a));\n    uvec2 d0 = dx;\n    dx = dSub(dMul(c, d0), dMul(s, dy));\n    dy = dSoma(dMul(c, dy), dMul(s, d0));\n    if (!centerSubscale) { dy = dSoma(dy, D_Y0); dx = dSoma(dx, D_X0); }\n    uvec2 ox = D_X0, oy = D_Y0;\n    int k = texel / 2;\n    for (int i = 0; i < 22 + z0; i++) {\n        if (i >= k) break;\n        ox = dSoma(ox, dx);\n        oy = dSoma(oy, dy);\n        dx = dMul(dx, rD);\n        dy = dMul(dy, rD);\n    }\n    return guardar(reduz2048((texel & 1) == 0 ? ox : oy));\n}\n\nvec2 oitava(int k) {   // k = 1..22\n    uint x = lerUint(2 * (k - 1)), y = lerUint(2 * (k - 1) + 1);\n    return vec2(float(x >> 20) + float(x & 0xFFFFFu) / 1048576.0, float(y >> 20) + float(y & 0xFFFFFu) / 1048576.0);\n}\n\n// ============================================================ os ruídos\nfloat L(int a, int b) {\n    a &= 2047;\n    b &= 2047;\n    return G((((a ^ (b >> 5)) & 63) << 6) + ((b ^ (a >> 5)) & 63));\n}\n\nfloat suave(float f) { return f < 0.0 ? 0.0 : (f > 1.0 ? 1.0 : (3.0 - (f + f)) * (f * f)); }\n\nfloat bloco(float x, float y) { return L(int(floor(x)), int(floor(y))); }\n\n/** 0x1800110c0: o Block da qualidade Best — a borda de scaleWidth w mistura com o vizinho. */\nfloat blocoAA(float w, float x, float y) {\n    float fi = floor(x), fj = floor(y);\n    int i = int(fi), j = int(fj);\n    float fx = x - fi, fy = y - fj;\n    float c = L(i, j);\n    float uw = 1.0 - w;\n    float wx = 0.0, nx = 0.0, wy = 0.0, ny = 0.0;\n    bool algum = false;\n    if (fx < w) { wx = 1.0 - fx / w; nx = L(i - 1, j); algum = true; }\n    else if (fx > uw) { wx = (fx - uw) / w; nx = L(i + 1, j); algum = true; }\n    if (fy < w) { wy = 1.0 - fy / w; ny = L(i, j - 1); algum = true; }\n    else if (fy > uw) { wy = (fy - uw) / w; ny = L(i, j + 1); algum = true; }\n    return algum ? ((nx * wx + c) + ny * wy) / ((wx + 1.0) + wy) : c;\n}\n\nfloat linear(float x, float y) {\n    float fi = floor(x), fj = floor(y);\n    int i = int(fi), j = int(fj);\n    float fx = x - fi, fy = y - fj;\n    return (fx * L(i + 1, j) + (1.0 - fx) * L(i, j)) * (1.0 - fy) + ((1.0 - fx) * L(i, j + 1) + fx * L(i + 1, j + 1)) * fy;\n}\n\nfloat macio(float x, float y) {\n    float fi = floor(x), fj = floor(y);\n    int i = int(fi), j = int(fj);\n    float sx = suave(x - fi), sy = suave(y - fj);\n    return (sx * L(i + 1, j) + (1.0 - sx) * L(i, j)) * (1.0 - sy) + (sx * L(i + 1, j + 1) + (1.0 - sx) * L(i, j + 1)) * sy;\n}\n\n/** Spline (0x1800106c0) e, com `grad`, o gradiente de 0x180010a90 (passo 0,001 × 400): vec3(valor, gx, gy). */\nvec3 spline(float x, float y, bool grad) {\n    float fi = floor(x), fj = floor(y);\n    int i = int(fi), j = int(fj);\n    float fx = x - fi, fy = y - fj;\n    float c0[4];\n    float c1[4];\n    for (int p = 0; p < 4; p++) {\n        float a = L(i - 1, j + p - 1), b = L(i, j + p - 1), c = L(i + 1, j + p - 1), d = L(i + 2, j + p - 1);\n        c0[p] = bspline(a, b, c, d, fx);\n        c1[p] = grad ? bspline(a, b, c, d, fx + 0.001) : 0.0;\n    }\n    float s = bspline(c0[0], c0[1], c0[2], c0[3], fy);\n    if (!grad) return vec3(s, 0.0, 0.0);\n    float gy = (bspline(c0[0], c0[1], c0[2], c0[3], fy + 0.001) - s) * 400.0;\n    float gx = (bspline(c1[0], c1[1], c1[2], c1[3], fy) - s) * 400.0;\n    return vec3(s, gx, gy);\n}\n\n/** O ruído da oitava (w = a scaleWidth da borda do Block da qualidade Best). O Block lê no meio da célula (+0,5). */\nfloat ruidoEm(float x, float y, float w) {\n    if (RUIDO == 666) return blocoAA(w, x + 0.5, y + 0.5);\n    if (RUIDO == 1) return bloco(x + 0.5, y + 0.5);\n    if (RUIDO == 2) return linear(x, y);\n    if (RUIDO == 3) return macio(x, y);\n    return spline(x, y, false).x;\n}\n\n/** 0x180011500: vec3(valor, gx, gy). */\nvec3 gradiente(float x, float y, float w) {\n    if (RUIDO == 666 || RUIDO == 1) {\n        float v0 = ruidoEm(x, y, w);\n        return vec3(v0, (ruidoEm(x + 17.0, y + 93.0, w) - v0) * 0.1, (ruidoEm(x + 3.0, y + 73.0, w) - v0) * 0.1);\n    }\n    if (RUIDO == 2) {\n        float v0 = linear(x, y);\n        return vec3(v0, linear(x + 0.2, y) - v0, linear(x, y + 0.2) - v0);\n    }\n    if (RUIDO == 3) {\n        float fi = floor(x), fj = floor(y);\n        int i = int(fi), j = int(fj);\n        float fx = x - fi, fy = y - fj;\n        float a = L(i, j), b = L(i + 1, j), c = L(i, j + 1), d = L(i + 1, j + 1);\n        float sx = suave(fx), sy = suave(fy);\n        float l0 = a * (1.0 - sx) + b * sx;\n        float l1 = c * (1.0 - sx) + d * sx;\n        float s = l0 * (1.0 - sy) + l1 * sy;\n        float sy2 = suave(fy + 0.001);\n        float gy = (((1.0 - sy2) * l0 + sy2 * l1) - s) * 150.0;\n        float sx2 = suave(fx + 0.001);\n        float gx = (((c * (1.0 - sx2) + d * sx2) * sy + (a * (1.0 - sx2) + b * sx2) * (1.0 - sy)) - s) * 150.0;\n        return vec3(s, gx, gy);\n    }\n    return spline(x, y, true);\n}\n\nfloat degrau(float n) {   // o do Rocky: smoothstep de −0,15 a 0,15\n    float t = (n - -0.15) / 0.3;\n    return n >= -0.15 ? (n <= 0.15 ? (3.0 - (t + t)) * t * t : 1.0) : 0.0;\n}\n\n// ============================================================ as oitavas de cada fractalType\nfloat fractal(vec2 P) {\n    vec2 d = P - OFF;\n    float u = d.y * M_E + d.x * M_D;\n    float v = d.y * M_10 + d.x * M_F;\n    float W1 = W0 * R;   // a scaleWidth da oitava 1\n\n    // o começo de cada fractalType\n    float acc = 0.0, aux = 1.0, amp2 = SUBINF, peso = 1.0, wsub = 1.0;\n    float p = 0.0, q = 0.0, A = 0.0, B = 0.0;\n    if (TIPO == 3 || TIPO == 4 || TIPO == 5 || TIPO == 12 || TIPO == 13) acc = 1.0;\n    if (TIPO == 12) { p = u; q = v; }\n    if (TIPO == 13) {\n        float u2 = u + ruidoEm(u + 91.0, v, W1);\n        float v2 = v + ruidoEm(v + 37.0, u, W1);\n        u = u2;\n        v = v2;\n    }\n    if (TIPO == 14) peso = pow(1.0 - abs(ruidoEm(u, v, W1)), 7.0) * 0.16 + 0.95;\n    if (TIPO == 15 || TIPO == 16) acc = spline(u, v, false).x * 0.5 + 0.5;\n    if (TIPO == 17) { float b = spline(u, v, false).x; wsub = b * 4.0 * b + 1.0; }\n    if (TIPO == 18) { acc = ruidoEm(u + 191.0, v + 137.0, W1) * 0.5 + 0.5; amp2 = SUBINF + SUBINF; }\n    if (TIPO == 19) acc = abs(ruidoEm(u + 191.0, v + 137.0, W1));\n    float isub = floor(wsub), fsub = wsub - isub;\n\n    float amp = 1.0, ampR = 1.0, w = W0;\n    int total = N + (FRAC > 0.0 ? 1 : 0);\n    for (int k = 1; k <= 21; k++) {\n        if (k > total) break;\n        bool fr = k > N;\n        float m = fr ? FRAC : 1.0;\n        w *= R;\n        vec2 o = oitava(k);\n        float x = u + o.x, y = v + o.y;\n        float pu = 0.0, pv = 0.0;\n        if (TIPO == 1) {\n            acc += ruidoEm(x, y, w) * amp * m;\n        } else if (TIPO == 3 || TIPO == 4 || TIPO == 5) {\n            float n = ruidoEm(x, y, w);\n            float f = TIPO == 3 ? n * n : (TIPO == 4 ? suave(abs(n)) : 2.0 - 2.0 / (abs(n) + 1.0));\n            acc *= 1.0 - f * (amp * m);\n        } else if (TIPO == 7 || TIPO == 8 || TIPO == 9) {\n            if (fr) {\n                acc += ruidoEm(x, y, w) * amp * m;\n            } else {\n                vec3 g = gradiente(x, y, TIPO == 7 ? W1 : w);   // o Dynamic simples passa a oitava 1 fixa\n                acc += g.x * amp;\n                if (TIPO == 8) { float A2 = g.y + B; B = g.z - A; A = A2; pu = A; pv = B; }\n                else if (TIPO == 9) { pu = -g.z * 1.5; pv = g.y * 1.5; }\n                else { pu = g.y; pv = g.z; }\n            }\n        } else if (TIPO == 11) {\n            acc = max(acc, abs(ruidoEm(x, y, w)) * (amp * m));\n        } else if (TIPO == 12) {\n            float a2 = ruidoEm(q, -p, w);\n            float b2 = ruidoEm(p, q, w);\n            float n = ruidoEm(u + b2 + o.x, v + a2 + o.y, w);\n            float f = (2.0 - 2.0 / (abs(n) + 1.0)) * (amp * m);\n            acc *= 1.0 - f;\n            p += acc * amp * SUBINF;\n            q += acc * amp * SUBINF;\n        } else if (TIPO == 13 || TIPO == 15 || TIPO == 16) {\n            acc *= 1.0 - abs(ruidoEm(x, y, w)) * (amp * m);\n        } else if (TIPO == 14) {\n            aux += fr ? FRAC * ampR : ampR;\n            acc += (degrau(ruidoEm(x, y, w)) - 0.5) * ampR * m;\n            ampR = ampR * peso * SUBINF;\n        } else if (TIPO == 17) {\n            float b2 = ruidoEm((isub + 1.0) * x, (isub + 1.0) * y, w);\n            float a2 = ruidoEm(isub * x, isub * y, w);\n            acc += (a2 * (1.0 - fsub) + b2 * fsub) * amp * m;\n        } else if (TIPO == 18) {\n            acc += (0.5 - abs(ruidoEm(x, y, w))) * (1.0 - acc) * acc * amp2 * m;\n            amp2 *= SUBINF;\n        } else if (TIPO == 19) {\n            acc += abs(ruidoEm(x, y, w)) * acc * amp2 * m;\n            amp2 *= SUBINF;\n        } else if (TIPO == 20) {\n            vec3 g = gradiente(x, y, w);\n            acc += max(abs(g.z), abs(g.y)) * amp2 * m;\n            amp2 *= SUBINF;\n        }\n        amp *= SUBINF;\n        if (TIPO == 12) { float u2 = u * RC - RS * v; v = RS * u + RC * v; u = u2; }\n        else if (TIPO == 7 || TIPO == 8 || TIPO == 9) { float u2 = (u * RC - RS * v) + pu; v = (RS * u + RC * v) + pv; u = u2; }\n        else { float u2 = u * RC - RS * v; v = v * RC + RS * u; u = u2; }\n    }\n    if (TIPO == 14) acc /= aux;\n\n    if (TIPO == 1 || TIPO == 7 || TIPO == 8 || TIPO == 9 || TIPO == 14 || TIPO == 17) return acc * CONTRASTE + 127.5;\n    if (TIPO == 3 || TIPO == 4 || TIPO == 5 || TIPO == 13 || TIPO == 15) return (1.0 - acc) * CONTRASTE;\n    if (TIPO == 12) return 253.0 - acc * CONTRASTE;\n    if (TIPO == 18 || TIPO == 19) return 255.0 - acc * CONTRASTE;\n    return acc * CONTRASTE;   // Max, Terrain, Threads\n}\n\n/** 0x18000db80: o valor + Brightness -> o byte, pelo Overflow. */\nfloat saida(float v, int modo) {\n    if (modo == 1 || modo == 4) return v > 255.0 ? 255.0 : (v >= 0.0 ? floor(v) : 0.0);\n    if (modo == 2 || modo == 6) {\n        if (v <= 0.0) return modo == 2 ? 0.0 : 255.0;\n        float a = v * (1.0 / 255.0);\n        a = (a - (a * a) / (a + 1.0)) * 255.0;\n        if (modo == 2) return a > 255.0 ? 255.0 : (a >= 0.0 ? floor(a) : 0.0);\n        return a > 255.0 ? 0.0 : (a < 0.0 ? 255.0 : float(~int(floor(a)) & 255));\n    }\n    if (modo == 3 || modo == 7) {\n        int b = int(v);   // trunc\n        int o = ((b >> 8) & 1) != 0 ? (~b & 255) : (b & 255);\n        return float(modo == 3 ? o : (~o & 255));\n    }\n    if (modo == 5 || modo == 8) return v > 255.0 ? 0.0 : (v < 0.0 ? 255.0 : float(~int(v) & 255));\n    float dd = abs(v - 127.5) * (2.0 / 255.0);\n    dd = dd - (dd * dd) / (dd + 1.0);\n    if (v < 127.5) dd = -dd;\n    if (modo == 9) {\n        float a = dd * 127.5 + 127.5;\n        return a > 255.0 ? 255.0 : (a >= 0.0 ? floor(a) : 0.0);\n    }\n    float a = dd * 255.0 * 0.5 + 127.5;\n    return a > 255.0 ? 0.0 : (a >= 0.0 ? float(~int(a) & 255) : 255.0);\n}\n\nvoid main() {\n    z0 = min(acIteration, 0);\n    vec2 cheia = vec2(textureSize(inputImg, 0));\n    float esc = max(acEscalaDePixel, 1e-4);\n    preparar(cheia, esc);\n    if (acPass == 0) {\n        ivec2 o = ivec2(gl_FragCoord.xy);\n        if (o.y < 64) { fragColor = codifica(valorDaGrade(o.y * 64 + o.x)); return; }\n        fragColor = o.x < 44 ? constanteDaOitava(o.x) : vec4(0.0);\n        return;\n    }\n    vec4 original = texture(inputImg, acScreenNorm);\n    if (original.a <= 0.0) { fragColor = vec4(0.0); return; }\n    // O pixel da camada (o AE conta da linha 0 = topo; de pé, a linha 0 é a base), em px da camada.\n    vec2 pb = floor(acScreenNorm * acResolution);\n    if (acEntradaDePe != 0) pb.y = cheia.y - 1.0 - pb.y;\n    float g = saida(fractal(pb / esc) + BRILHO, OVERFLOW) / 255.0;\n    fragColor = vec4(vec3(g), original.a);\n}\n\n    \n'

AE_FRACTAL_NOISE_DEF = {'id': 'ae-fractal-noise', 'name': 'Ruído fractal (AE)', 'category': 'Procedural', 'desc': 'Fractal Noise do After Effects: os 17 tipos (Basic, Turbulent, Dynamic, Max, Smeary, Swirly, Rocky, Cloudy, Terrain...), com Noise Type, Transform, Sub Settings e Evolution.', 'params': [{'id': 'inputImg', 'tag': 'texture', 'type': 'sampler2D', 'value': 0, 'source': 'content'}, {'id': 'grade', 'tag': 'texture', 'type': 'sampler2D', 'value': 0, 'source': 'buffer', 'width': '64', 'height': '65'}, {'id': 'fractalType', 'tag': 'selector', 'type': 'int', 'value': 0, 'label': 'Fractal Type', 'min': '0', 'max': '16', 'step': '1', 'options': 'Basic|Turbulent Smooth|Turbulent Basic|Turbulent Sharp|Dynamic|Dynamic Progressive|Dynamic Twist|Max|Smeary|Swirly|Rocky|Cloudy|Terrain|Subscale|Small Bumps|Strings|Threads'}, {'id': 'noiseType', 'tag': 'selector', 'type': 'int', 'value': 2, 'label': 'Noise Type', 'min': '0', 'max': '3', 'step': '1', 'options': 'Block|Linear|Soft Linear|Spline'}, {'id': 'invert', 'tag': 'switch', 'type': 'bool', 'value': False, 'label': 'Invert', 'min': '0', 'max': '1', 'step': '1'}, {'id': 'contrast', 'tag': 'slider', 'type': 'float', 'value': 100.0, 'label': 'Contrast', 'min': '0.0', 'max': '10000.0', 'step': '0.1'}, {'id': 'brightness', 'tag': 'slider', 'type': 'float', 'value': 0.0, 'label': 'Brightness', 'min': '-10000.0', 'max': '10000.0', 'step': '0.1'}, {'id': 'overflow', 'tag': 'selector', 'type': 'int', 'value': 3, 'label': 'Overflow', 'min': '0', 'max': '3', 'step': '1', 'options': 'Clip|Soft Clamp|Wrap Back|Allow HDR Results'}, {'id': 'rotation', 'tag': 'slider', 'type': 'float', 'value': 0.0, 'label': 'Rotation', 'min': '-32000.0', 'max': '32000.0', 'step': '0.1', 'group': 'Transform'}, {'id': 'uniformScaling', 'tag': 'switch', 'type': 'bool', 'value': True, 'label': 'Uniform Scaling', 'min': '0', 'max': '1', 'step': '1', 'group': 'Transform'}, {'id': 'scale', 'tag': 'slider', 'type': 'float', 'value': 100.0, 'label': 'Scale', 'min': '1.0', 'max': '10000.0', 'step': '0.1', 'group': 'Transform'}, {'id': 'scaleWidth', 'tag': 'slider', 'type': 'float', 'value': 100.0, 'label': 'Scale Width', 'min': '1.0', 'max': '10000.0', 'step': '0.1', 'group': 'Transform'}, {'id': 'scaleHeight', 'tag': 'slider', 'type': 'float', 'value': 100.0, 'label': 'Scale Height', 'min': '1.0', 'max': '10000.0', 'step': '0.1', 'group': 'Transform'}, {'id': 'offset', 'tag': 'point', 'type': 'vec2', 'value': [0.5, 0.5], 'label': 'Offset Turbulence', 'min': '-2.0', 'max': '3.0', 'step': '0.01', 'group': 'Transform'}, {'id': 'perspectiveOffset', 'tag': 'switch', 'type': 'bool', 'value': False, 'label': 'Perspective Offset', 'min': '0', 'max': '1', 'step': '1', 'group': 'Transform'}, {'id': 'complexity', 'tag': 'slider', 'type': 'float', 'value': 6.0, 'label': 'Complexity', 'min': '1.0', 'max': '20.0', 'step': '0.1'}, {'id': 'subInfluence', 'tag': 'slider', 'type': 'float', 'value': 70.0, 'label': 'Sub Influence (%)', 'min': '0.0', 'max': '10000.0', 'step': '0.1', 'group': 'Sub Settings'}, {'id': 'subScaling', 'tag': 'slider', 'type': 'float', 'value': 56.0, 'label': 'Sub Scaling', 'min': '10.0', 'max': '10000.0', 'step': '0.1', 'group': 'Sub Settings'}, {'id': 'subRotation', 'tag': 'slider', 'type': 'float', 'value': 0.0, 'label': 'Sub Rotation', 'min': '-32000.0', 'max': '32000.0', 'step': '0.1', 'group': 'Sub Settings'}, {'id': 'subOffset', 'tag': 'point', 'type': 'vec2', 'value': [0.0, 0.0], 'label': 'Sub Offset', 'min': '-3.0', 'max': '3.0', 'step': '0.01', 'group': 'Sub Settings'}, {'id': 'centerSubscale', 'tag': 'switch', 'type': 'bool', 'value': False, 'label': 'Center Subscale', 'min': '0', 'max': '1', 'step': '1', 'group': 'Sub Settings'}, {'id': 'evolution', 'tag': 'slider', 'type': 'float', 'value': 0.0, 'label': 'Evolution', 'min': '-32000.0', 'max': '32000.0', 'step': '1.0'}, {'id': 'cycleEvolution', 'tag': 'switch', 'type': 'bool', 'value': False, 'label': 'Cycle Evolution', 'min': '0', 'max': '1', 'step': '1', 'group': 'Evolution Options'}, {'id': 'cycleRevolutions', 'tag': 'slider', 'type': 'int', 'value': 1, 'label': 'Cycle (in Revolutions)', 'min': '1.0', 'max': '88.0', 'step': '1.0', 'group': 'Evolution Options'}, {'id': 'randomSeed', 'tag': 'slider', 'type': 'int', 'value': 0, 'label': 'Random Seed', 'min': '0.0', 'max': '100000.0', 'step': '1.0', 'group': 'Evolution Options'}], 'passes': [{'target': 'grade', 'skipIfZero': None}, {'target': None, 'skipIfZero': None}], 'frag': AE_FRACTAL_NOISE_FRAG}

CC_PLASTIC_FRAG = '#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform sampler2D kernel;\nuniform sampler2D heightH;\nuniform sampler2D heightV;\nuniform int property;\nuniform float softness;\nuniform float height;\nuniform float cutMin;\nuniform float cutMax;\nuniform float lightIntensity;\nuniform vec4 lightColor;\nuniform int lightType;\nuniform float lightHeight;\nuniform vec2 lightPosition;\nuniform float lightDirection;\nuniform vec4 ambientLightColor;\nuniform float ambient;\nuniform float diffuse;\nuniform float dustAmount;\nuniform float specular;\nuniform float roughness;\nuniform float metal;\nuniform vec2 acCamada;\nuniform int acEntradaDePe;\nuniform float acEscalaDePixel;\nuniform int acIterationCount;\nuniform int acPass;\n// acPontoNoBuffer(p) do Nova: ponto da camada -> UV do buffer. Todos os usos estao em passes de tamanho cheio, onde UV da camada == UV do buffer, por isso e identidade no Genesys.\nvec2 acPontoNoBuffer(vec2 p){return p;}\n// ============================================================ o float32 do plugin\n// `um` vale 1, mas o compilador não sabe (vem de `acIterationCount`, que é 1 neste efeito). (a·b)·um não se funde\n// com a soma seguinte num fma: cada produto arredonda sozinho, como no plugin.\nfloat um;\nfloat fixa(float x) { return x * um; }\nfloat mul(float a, float b) { return (a * b) * um; }\n\n/** a·b = p + e, exato (Dekker). */\nvec2 produtoExato(float a, float b) {\n    float p = mul(a, b);\n    float t = mul(4097.0, a);\n    float ah = t - fixa(t - a);\n    float al = a - ah;\n    t = mul(4097.0, b);\n    float bh = t - fixa(t - b);\n    float bl = b - bh;\n    float e = fixa(fixa(fixa(mul(ah, bh) - p) + mul(ah, bl)) + mul(al, bh)) + mul(al, bl);\n    return vec2(p, e);\n}\n\nfloat restoDaDivisao(float a, float b, float q) {\n    vec2 p = produtoExato(q, b);\n    return fixa(a - p.x) - p.y;\n}\n\n/** a / b arredondado como no IEEE (a ≥ 0, b > 0): a divisão da GPU pode errar o último bit. */\nfloat divisao(float a, float b) {\n    if (a == 0.0) return 0.0;\n    float q = a / b;\n    float e = restoDaDivisao(a, b, q);\n    for (int i = 0; i < 4; i++) {\n        float q2 = uintBitsToFloat(floatBitsToUint(q) + (e > 0.0 ? 1u : 0xFFFFFFFFu));\n        float e2 = restoDaDivisao(a, b, q2);\n        if (abs(e2) < abs(e)) { q = q2; e = e2; } else break;\n    }\n    return q;\n}\n\n/** O valor do controle em 16.16, como o AE o entrega ao plugin: o float32 · 65536, meio para longe do zero. */\nint fixo(float v) {\n    float m = abs(v) * 65536.0;\n    float i = floor(m);\n    int r = int(i) + (m - i >= 0.5 ? 1 : 0);\n    return v < 0.0 ? -r : r;\n}\n\n/** O 16.16 de volta: (double)i · (1/65536) — em float (24 bits) basta para o que a luz usa. */\nfloat deFixo(int i) { return float(i) * (1.0 / 65536.0); }\n\n// Um uint inteiro nos 4 bytes de um texel RGBA8 (o buffer do motor é de 8 bits).\nvec4 guardar(uint b) {\n    return vec4(float(b & 255u), float((b >> 8) & 255u), float((b >> 16) & 255u), float(b >> 24)) / 255.0;\n}\nuint lerUint(sampler2D t, ivec2 p) {\n    uvec4 c = uvec4(texelFetch(t, p, 0) * 255.0 + 0.5);\n    return c.x | (c.y << 8) | (c.z << 16) | (c.w << 24);\n}\nfloat lerFloat(sampler2D t, ivec2 p) { return uintBitsToFloat(lerUint(t, p)); }\n\n// ============================================================ a camada\nint W, H;                 // a camada do AE (px), dentro do buffer a partir de `inicio`\nivec2 inicio;\nbool dePe;\nfloat escala;             // a escala da resolução (1 na exportação), como o downsample do plugin\n\n/** Um pixel da camada (RGBA 0..255, cor reta) na orientação da IMAGEM (a linha 0 é o topo). */\nivec4 daCamada(int x, int y) {\n    ivec2 b = inicio + ivec2(x, dePe ? H - 1 - y : y);\n    return ivec4(texelFetch(inputImg, b, 0) * 255.0 + 0.5);\n}\n\n/** O texel de um buffer de height que guarda o pixel (x, y) da imagem. */\nivec2 noBuffer(int x, int y) { return inicio + ivec2(x, dePe ? H - 1 - y : y); }\n\n// ============================================================ dois floats (~48 bits), para o double das constantes\nvec2 somaExata(float a, float b) {\n    float s = fixa(a + b);\n    float bb = fixa(s - a);\n    return vec2(s, fixa(fixa(a - fixa(s - bb)) + fixa(b - bb)));\n}\nvec2 somaRapida(float a, float b) {\n    float s = fixa(a + b);\n    return vec2(s, fixa(b - fixa(s - a)));\n}\nvec2 dfSoma(vec2 a, vec2 b) {\n    vec2 s = somaExata(a.x, b.x);\n    vec2 t = somaExata(a.y, b.y);\n    s = somaRapida(s.x, fixa(s.y + t.x));\n    return somaRapida(s.x, fixa(s.y + t.y));\n}\nvec2 dfMul(vec2 a, vec2 b) {\n    vec2 p = produtoExato(a.x, b.x);\n    return somaRapida(p.x, fixa(p.y + fixa(mul(a.x, b.y) + mul(a.y, b.x))));\n}\n// Macros, não `const`: o GLSL ES 3.00 não aceita uintBitsToFloat num inicializador constante (28/11/2026: o\n// compilador de referência e os drivers estritos recusavam o shader inteiro; o efeito sumia).\n#define D_0_01 vec2(uintBitsToFloat(0x3C23D70Au), uintBitsToFloat(0x2F75C28Fu))\n#define D_1E6 vec2(uintBitsToFloat(0x358637BDu), uintBitsToFloat(0x2735ED8Du))\n\n// ============================================================ o relevo (0x180006a20 até o desfoque)\n#define UM_255 uintBitsToFloat(0x3B808081u)   // (float)(1/255), a constante do plugin\n\nfloat cmin, topo;\nbool inverte, vazio;\nfloat raio;               // o raio do desfoque, (float)r\nint lado;                 // m = ⌊r⌋ + 1 vizinhos de cada lado (0 = sem desfoque)\nint prop;\n\n/** (float)(Cut · 1/65536 · 0,01 ± 1e-6): o double do plugin em dois floats (o 16.16 do Cut cabe exato no float). */\nfloat corteEmFloat(float cut, float sinal) {\n    vec2 x = dfMul(vec2(deFixo(fixo(cut)), 0.0), D_0_01);\n    vec2 s = dfSoma(x, sinal * D_1E6);\n    return s.x;\n}\n\nvoid constantes() {\n    float a = corteEmFloat(cutMin, -1.0);\n    float b = corteEmFloat(cutMax, 1.0);\n    vazio = a == b;\n    inverte = b <= a;\n    cmin = inverte ? fixa(1.0 - a) : a;\n    topo = abs(fixa(b - a));\n    prop = clamp(property, 0, 5);\n    int fs = fixo(softness);\n    lado = 0;\n    raio = 0.0;\n    if (fs > 0) {\n        float r = min(deFixo(fs), 500.0);\n        if (escala != 1.0) r = r * escala;\n        raio = min(r, 1000.0);\n        lado = int(raio) + 1;\n    }\n}\n\n/** O canal do Property (0x180005bd0), em inteiros, do pixel reto. */\nint canal(ivec4 p) {\n    if (prop == 0) return p.r;\n    if (prop == 1) return p.g;\n    if (prop == 2) return p.b;\n    if (prop == 3) return p.a;\n    if (prop == 4) return (p.g * 204 + p.r * 117 + p.b * 64) / 385;\n    return (p.b + p.g + p.r) / 3;\n}\n\n/** A height do pixel (x, y), antes do desfoque. */\nfloat alturaDe(int x, int y) {\n    float v = mul(float(canal(daCamada(x, y))), UM_255);\n    return inverte ? fixa(fixa(1.0 - v) - cmin) : fixa(v - cmin);\n}\n\n// ============================================================ o núcleo (0x1800078e0)\nint nNucleo;\nfloat f17, inv17;\n\nfloat pesoCru(int i) {\n    float t = mul(fixa(f17 - float(i)), inv17);\n    if (!(t > 0.0)) return 0.0;\n    if (!(t < 1.0)) return 1.0;\n    return mul(fixa(3.0 - mul(t, 2.0)), mul(t, t));\n}\n\nfloat peso(int k) { return lerFloat(kernel, ivec2(k, 0)); }\nfloat resto(int k) { return lerFloat(kernel, ivec2(k, 1)); }\n\n// ============================================================ o efeito\nvoid main() {\n    um = float(min(acIterationCount, 1));\n    ivec2 buf = textureSize(inputImg, 0);\n    // A camada do AE dentro do buffer (a mídia encaixada; texto, forma e sólido: a composição inteira): o efeito do AE\n    // roda no tamanho DELA. Fora dela não há saída.\n    ivec2 tam = clamp(ivec2(floor(acCamada * vec2(buf) + 0.5)), ivec2(1), buf);\n    inicio = (buf - tam) / 2;\n    W = tam.x; H = tam.y;\n    dePe = acEntradaDePe == 1;\n    escala = acEscalaDePixel > 0.0 ? acEscalaDePixel : 1.0;\n    constantes();\n    ivec2 t = ivec2(gl_FragCoord.xy);\n\n    if (acPass == 0) {\n        // o núcleo: linha 0 = w[k], linha 1 = cum[k] (a soma de w[k..n], de n para baixo, como o plugin)\n        if (lado == 0) { fragColor = vec4(0.0); return; }\n        f17 = fixa(raio + 1.0);\n        nNucleo = int(f17) + 1;\n        inv17 = divisao(1.0, f17);\n        float soma = 0.5;\n        for (int i = 1; i <= nNucleo; i++) soma = fixa(soma + pesoCru(i));\n        float esc = divisao(0.5, soma);\n        int k = t.x;\n        if (k > nNucleo) { fragColor = vec4(0.0); return; }\n        if (t.y == 0) {\n            fragColor = guardar(floatBitsToUint(mul(k == 0 ? 1.0 : pesoCru(k), esc)));\n            return;\n        }\n        float acc = 0.0;\n        // (o limite de baixo vai DENTRO do laço: com `j >= k` no for, o driver da AMD do PC rodou o laço inteiro)\n        for (int j = nNucleo; j >= 1; j--) {\n            if (j >= k) acc = fixa(acc + mul(pesoCru(j), esc));\n        }\n        fragColor = guardar(floatBitsToUint(acc));\n        return;\n    }\n\n    // os passes da imagem: o pixel (x, y) da camada na orientação da imagem\n    ivec2 local = t - inicio;\n    if (local.x < 0 || local.y < 0 || local.x >= W || local.y >= H || vazio) { fragColor = vec4(0.0); return; }\n    int x = local.x, y = dePe ? H - 1 - local.y : local.y;\n\n    if (acPass == 1) {\n        // FUN_180007af0 + 0x180007800: a linha, com a borda repetida pela soma do resto\n        if (lado == 0) { fragColor = guardar(floatBitsToUint(alturaDe(x, y))); return; }\n        float f = mul(alturaDe(x, y), peso(0));\n        for (int k = 1; k <= lado; k++) {\n            int q = x - k;\n            if (q <= 0) { f = fixa(f + mul(resto(k), alturaDe(0, y))); break; }\n            f = fixa(f + mul(peso(k), alturaDe(q, y)));\n        }\n        for (int k = 1; k <= lado; k++) {\n            int q = x + k;\n            if (q >= W - 1) { f = fixa(f + mul(resto(k), alturaDe(W - 1, y))); break; }\n            f = fixa(f + mul(peso(k), alturaDe(q, y)));\n        }\n        fragColor = guardar(floatBitsToUint(f));\n        return;\n    }\n\n    if (acPass == 2) {\n        // FUN_180007ce0: a coluna, do mesmo jeito\n        float c0 = lerFloat(heightH, noBuffer(x, y));\n        if (lado == 0) { fragColor = guardar(floatBitsToUint(c0)); return; }\n        float f = mul(c0, peso(0));\n        for (int k = 1; k <= lado; k++) {\n            int q = y - k;\n            if (q <= 0) { f = fixa(f + mul(resto(k), lerFloat(heightH, noBuffer(x, 0)))); break; }\n            f = fixa(f + mul(peso(k), lerFloat(heightH, noBuffer(x, q))));\n        }\n        for (int k = 1; k <= lado; k++) {\n            int q = y + k;\n            if (q >= H - 1) { f = fixa(f + mul(resto(k), lerFloat(heightH, noBuffer(x, H - 1)))); break; }\n            f = fixa(f + mul(peso(k), lerFloat(heightH, noBuffer(x, q))));\n        }\n        fragColor = guardar(floatBitsToUint(f));\n        return;\n    }\n\n    // ============================================================ o pixel (0x1800056b0)\n    ivec4 p = daCamada(x, y);\n    float h = lerFloat(heightV, noBuffer(x, y));\n    float hl = lerFloat(heightV, noBuffer(max(x - 1, 0), y));\n    float hu = lerFloat(heightV, noBuffer(x, max(y - 1, 0)));\n    bool algumNeg = h < 0.0 || hl < 0.0 || hu < 0.0;\n    bool todosNeg = h < 0.0 && hl < 0.0 && hu < 0.0;\n    bool algumAcima = h > topo || hl > topo || hu > topo;\n    bool todosAcima = h > topo && hl > topo && hu > topo;\n    if (todosNeg || todosAcima || p.a == 0) { fragColor = vec4(0.0); return; }\n\n    // a normal\n    float k = deFixo(fixo(height)) * escala;\n    float nx = (hl - h) * k, ny = (hu - h) * k, nz = h + 1.0e-5;\n    float il = 1.0 / sqrt(ny * ny + nx * nx + nz * nz);\n    nx *= il; ny *= il; nz *= il;\n\n    // a luz (FUN_180002980 distante, FUN_180002da0 de ponto)\n    float Wc = float(W) / escala, Hc = float(H) / escala;   // a camada em px do tamanho cheio\n    float lh = deFixo(fixo(lightHeight)) * 0.01;\n    float Lx, Ly, Lz;\n    if (lightType == 1) {\n        // O ponto como FRAÇÃO da camada, na orientação da imagem: cru (`pontos="camada"`), como no CC Burn Film, e\n        // levado ao buffer só quando a camada não o ocupa inteiro.\n        vec2 uv = acPontoNoBuffer(lightPosition);\n        vec2 simples = dePe ? vec2(lightPosition.x, 1.0 - lightPosition.y) : lightPosition;\n        vec2 fr = lightPosition;\n        if (!(ivec2(W, H) == textureSize(inputImg, 0) && all(lessThan(abs(uv - simples), vec2(1.0e-6))))) {\n            vec2 cb = uv * vec2(textureSize(inputImg, 0)) - vec2(inicio);\n            if (dePe) cb.y = float(H) - cb.y;\n            fr = cb / vec2(W, H);\n        }\n        float Px = deFixo(fixo(fr.x * Wc)), Py = deFixo(fixo(fr.y * Hc));\n        float dx = Px - float(x) / escala, dy = Py - float(y) / escala, dz = (Hc + Wc) * lh * 0.5;\n        float r = 1.0 / (sqrt(dy * dy + dx * dx + dz * dz) + 1.0e-5);\n        Lx = r * dx; Ly = r * dy; Lz = dz * r;\n    } else {\n        // o ângulo em 16.16, reduzido a uma volta (sen e cos não mudam) antes de virar radiano\n        int af = fixo(lightDirection);\n        int volta = 360 * 65536;\n        int aa = abs(af);\n        aa = aa - volta * (aa / volta);\n        float th = deFixo(af < 0 ? -aa : aa) * 0.017453292519943295;\n        float u = 1.0 - abs(lh);\n        Lx = sin(th) * u; Ly = -cos(th) * u; Lz = lh;\n        float n = sqrt(Ly * Ly + Lx * Lx + Lz * Lz);\n        if (n != 0.0) { Lx /= n; Ly /= n; Lz /= n; }\n    }\n    float d = ny * Ly + nx * Lx + nz * Lz;\n    bool frente = d > 0.0;\n    float d2 = frente ? d : min(d * d * 9.0, 1.0);\n    float q2 = nz * -2.0;\n    float s = -(Ly * q2 * ny + Lx * q2 * nx + Lz * (nz * q2 + 1.0));\n    float expo = 65536.0 / float(max(fixo(roughness), 1));\n    if (expo <= 0.5) expo = 0.5;\n    float ps = s > 0.0 ? pow(s, expo) : 0.0;\n\n    // as cores dos controles em bytes, como o plugin as recebe em 8 bpc\n    vec3 cl = floor(clamp(lightColor.rgb, 0.0, 1.0) * 255.0 + 0.5);\n    vec3 ca = floor(clamp(ambientLightColor.rgb, 0.0, 1.0) * 255.0 + 0.5);\n    float I = deFixo(fixo(lightIntensity)) * 0.01 * (1.0 / 255.0);\n    float A = deFixo(fixo(ambient)) * 0.01, D = deFixo(fixo(diffuse)) * 0.01, Du = deFixo(fixo(dustAmount)) * 0.01;\n    float S = deFixo(fixo(specular)) * 0.01, M = deFixo(fixo(metal)) * 0.01;\n    vec3 cor = cl * I;\n    vec3 amb = A * (ca * (1.0 / 255.0));\n    vec3 dif = amb + (frente ? d2 * (D * cor) : vec3(0.0));\n    vec3 dust = (1.0 - d2) * (Du * 0.5 * cor);\n    vec3 esp = ps * (S * max(cor, vec3(0.0)));\n    vec3 c = vec3(p.rgb) * (1.0 / 255.0);\n    vec3 v = (((c - 1.0) * M + 1.0) * esp + c * dif + dust) * 255.0;\n    vec3 rgb = clamp(floor(max(v, vec3(0.0))), 0.0, 255.0);\n\n    // o alfa e o corte (a cor não é multiplicada pelo alfa novo: é reta)\n    float a = float(p.a);\n    float mx = max(max(h, hl), hu), mn = min(min(h, hl), hu);\n    if (algumNeg) a = a * mx / ((mx - mn) + 1.0e-5);\n    else if (algumAcima) a = (1.0 - (mx - topo) / (((mx - topo) - (mn - topo)) + 1.0e-5)) * a;\n    int A8 = int(a) & 255;\n    fragColor = A8 == 0 ? vec4(0.0) : vec4(rgb, float(A8)) / 255.0;\n}\n\n    \n'

CC_PLASTIC_DEF = {'id': 'cc-plastic', 'name': 'CC Plastic', 'category': 'Estilizar', 'desc': 'CC Plastic do After Effects: plástico 3D com luz e sombra a partir da altura da camada (Surface Bump + Light + Shading).', 'params': [{'id': 'inputImg', 'tag': 'texture', 'type': 'sampler2D', 'value': 0, 'source': 'content'}, {'id': 'kernel', 'tag': 'texture', 'type': 'sampler2D', 'value': 0, 'source': 'buffer', 'width': '512', 'height': '2'}, {'id': 'heightH', 'tag': 'texture', 'type': 'sampler2D', 'value': 0, 'source': 'buffer'}, {'id': 'heightV', 'tag': 'texture', 'type': 'sampler2D', 'value': 0, 'source': 'buffer'}, {'id': 'property', 'tag': 'selector', 'type': 'int', 'value': 4, 'label': 'Property', 'min': '0', 'max': '5', 'step': '1', 'options': 'Red|Green|Blue|Alpha|Luminance|Lightness', 'group': 'Surface Bump'}, {'id': 'softness', 'tag': 'slider', 'type': 'float', 'value': 20.0, 'label': 'Softness', 'min': '0.0', 'max': '500.0', 'step': '0.1', 'group': 'Surface Bump'}, {'id': 'height', 'tag': 'slider', 'type': 'float', 'value': 25.0, 'label': 'Height', 'min': '-100.0', 'max': '100.0', 'step': '0.1', 'group': 'Surface Bump'}, {'id': 'cutMin', 'tag': 'slider', 'type': 'float', 'value': 0.0, 'label': 'Cut Min', 'min': '0.0', 'max': '100.0', 'step': '0.1', 'group': 'Surface Bump'}, {'id': 'cutMax', 'tag': 'slider', 'type': 'float', 'value': 100.0, 'label': 'Cut Max', 'min': '0.0', 'max': '100.0', 'step': '0.1', 'group': 'Surface Bump'}, {'id': 'lightIntensity', 'tag': 'slider', 'type': 'float', 'value': 100.0, 'label': 'Light Intensity', 'min': '0.0', 'max': '1000.0', 'step': '0.1', 'group': 'Light'}, {'id': 'lightColor', 'tag': 'color', 'type': 'vec4', 'value': [1.0, 1.0, 1.0, 1], 'label': 'Light Color', 'min': '0', 'max': '1', 'step': '0.01', 'group': 'Light'}, {'id': 'lightType', 'tag': 'selector', 'type': 'int', 'value': 0, 'label': 'Light Type', 'min': '0', 'max': '1', 'step': '1', 'options': 'Distant Light|Point Light', 'group': 'Light'}, {'id': 'lightHeight', 'tag': 'slider', 'type': 'float', 'value': 65.0, 'label': 'Light Height', 'min': '-100.0', 'max': '100.0', 'step': '0.1', 'group': 'Light'}, {'id': 'lightPosition', 'tag': 'point', 'type': 'vec2', 'value': [0.25, 0.25], 'label': 'Light Position', 'min': '0', 'max': '1', 'step': '0.01', 'group': 'Light'}, {'id': 'lightDirection', 'tag': 'slider', 'type': 'float', 'value': -45.0, 'label': 'Light Direction', 'min': '-36000.0', 'max': '36000.0', 'step': '1.0', 'group': 'Light'}, {'id': 'ambientLightColor', 'tag': 'color', 'type': 'vec4', 'value': [1.0, 1.0, 1.0, 1], 'label': 'Ambient Light Color', 'min': '0', 'max': '1', 'step': '0.01', 'group': 'Light'}, {'id': 'ambient', 'tag': 'slider', 'type': 'float', 'value': 75.0, 'label': 'Ambient', 'min': '0.0', 'max': '200.0', 'step': '0.1', 'group': 'Shading'}, {'id': 'diffuse', 'tag': 'slider', 'type': 'float', 'value': 25.0, 'label': 'Diffuse', 'min': '0.0', 'max': '100.0', 'step': '0.1', 'group': 'Shading'}, {'id': 'dustAmount', 'tag': 'slider', 'type': 'float', 'value': 25.0, 'label': 'Dust', 'min': '0.0', 'max': '100.0', 'step': '0.1', 'group': 'Shading'}, {'id': 'specular', 'tag': 'slider', 'type': 'float', 'value': 100.0, 'label': 'Specular', 'min': '0.0', 'max': '100.0', 'step': '0.1', 'group': 'Shading'}, {'id': 'roughness', 'tag': 'slider', 'type': 'float', 'value': 0.025, 'label': 'Roughness', 'min': '0.001', 'max': '0.5', 'step': '0.001', 'group': 'Shading'}, {'id': 'metal', 'tag': 'slider', 'type': 'float', 'value': 100.0, 'label': 'Metal', 'min': '0.0', 'max': '100.0', 'step': '0.1', 'group': 'Shading'}], 'passes': [{'target': 'kernel', 'skipIfZero': None}, {'target': 'heightH', 'skipIfZero': None}, {'target': 'heightV', 'skipIfZero': None}, {'target': None, 'skipIfZero': None}], 'frag': CC_PLASTIC_FRAG}

CC_GLASS_FRAG = "#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform sampler2D bumpImg;\nuniform sampler2D heightBuf;\nuniform sampler2D heightH;\nuniform sampler2D heightSmooth;\nuniform int property;\nuniform float softness;\nuniform float height;\nuniform float displacement;\nuniform float lightIntensity;\nuniform vec4 lightColor;\nuniform int lightType;\nuniform float lightHeight;\nuniform vec2 lightPosition;\nuniform float lightDirection;\nuniform float ambient;\nuniform float diffuse;\nuniform float specular;\nuniform float roughness;\nuniform float metal;\nuniform vec2 acCamada;\nuniform int acEntradaDePe;\nuniform float acEscalaDePixel;\nuniform int acIteration;\nuniform int acIterationCount;\nuniform int acPass;\nuniform vec2 acResolution;\n// acPontoNoBuffer(p) do Nova: ponto da camada -> UV do buffer. Todos os usos estao em passes de tamanho cheio, onde UV da camada == UV do buffer, por isso e identidade no Genesys.\nvec2 acPontoNoBuffer(vec2 p){return p;}\n// ============================================================ o float32 do AE (PF.dll)\n// `um` vale 1, mas o compilador não sabe (vem de `acIterationCount`, que é 1 neste efeito). (a·b)·um não se funde\n// com a soma seguinte num fma: cada produto arredonda sozinho, como na SSE do AE.\nfloat um;\nint z0;\nfloat fixa(float x) { return x * um; }\nvec3 fixa3(vec3 x) { return x * um; }\nvec4 fixa4(vec4 x) { return x * um; }\nfloat mul(float a, float b) { return (a * b) * um; }\nvec3 mul3(float a, vec3 b) { return (a * b) * um; }\nvec4 mul4(vec4 a, float b) { return (a * b) * um; }\n\n/** a·b = p + e, exato (Dekker). */\nvec2 produtoExato(float a, float b) {\n    float p = mul(a, b);\n    float t = mul(4097.0, a);\n    float ah = t - fixa(t - a);\n    float al = a - ah;\n    t = mul(4097.0, b);\n    float bh = t - fixa(t - b);\n    float bl = b - bh;\n    float e = fixa(fixa(fixa(mul(ah, bh) - p) + mul(ah, bl)) + mul(al, bh)) + mul(al, bl);\n    return vec2(p, e);\n}\n\nfloat restoDaDivisao(float a, float b, float q) {\n    vec2 p = produtoExato(q, b);\n    return fixa(a - p.x) - p.y;\n}\n\n/** a / b arredondado como no IEEE (a ≥ 0, b > 0): a divisão da GPU pode errar o último bit. */\nfloat divisao(float a, float b) {\n    if (a == 0.0) return 0.0;\n    float q = a / b;\n    float e = restoDaDivisao(a, b, q);\n    for (int i = 0; i < 4; i++) {\n        float q2 = uintBitsToFloat(floatBitsToUint(q) + (e > 0.0 ? 1u : 0xFFFFFFFFu));\n        float e2 = restoDaDivisao(a, b, q2);\n        if (abs(e2) < abs(e)) { q = q2; e = e2; } else break;\n    }\n    return q;\n}\n\n/** O valor do controle em 16.16, como o AE o entrega ao plugin: ele GUARDA o slider em float32 (202,36 fica\n *  202,36000061) e arredonda esse float · 65536, meio para longe do zero — o mesmo float que o app tem. O produto é\n *  exato (potência de 2); o + 0,5 não seria (acima de 2²³ o float não tem a meia unidade): compara a fração. */\nint fixo(float v) {\n    float m = abs(v) * 65536.0;\n    float i = floor(m);\n    int r = int(i) + (m - i >= 0.5 ? 1 : 0);\n    return v < 0.0 ? -r : r;\n}\n\n// ============================================================ o double do plugin, emulado (o do CC Vector Blur)\n// uvec2(alto, baixo) com os bits de um double IEEE-754. Só números normais e zero (é o que a conta usa).\nconst uvec2 D_ZERO = uvec2(0u, 0u);\nconst uvec2 D_UM = uvec2(0x3FF00000u, 0u);\nconst uvec2 D_MEIO = uvec2(0x3FE00000u, 0u);\nconst uvec2 D_QUATRO = uvec2(0x40100000u, 0u);\nconst uvec2 D_64 = uvec2(0x40500000u, 0u);\nconst uvec2 D_CENTESIMO = uvec2(0x3F847AE1u, 0x47AE147Bu);   // 0,01\nconst uvec2 D_BORDA = uvec2(0x3FF68F5Cu, 0x28F5C28Fu);       // 1,41\n\nbool dZero(uvec2 a) { return (a.x & 0x7FFFFFFFu) == 0u && a.y == 0u; }\nuint dSinal(uvec2 a) { return a.x >> 31; }\nint dExpo(uvec2 a) { return int((a.x >> 20) & 0x7FFu) - 1023; }\nuvec2 dMant(uvec2 a) { return uvec2((a.x & 0xFFFFFu) | 0x100000u, a.y); }\nuvec2 dNeg(uvec2 a) { return dZero(a) ? a : uvec2(a.x ^ 0x80000000u, a.y); }\nuvec2 dAbs(uvec2 a) { return uvec2(a.x & 0x7FFFFFFFu, a.y); }\nuvec2 dEscala2(uvec2 a, int k) { return dZero(a) ? a : uvec2(a.x + uint(k << 20), a.y); }\n\nuvec2 soma64(uvec2 a, uvec2 b) { uint lo = a.y + b.y; return uvec2(a.x + b.x + (lo < a.y ? 1u : 0u), lo); }\nuvec2 sub64(uvec2 a, uvec2 b) { return uvec2(a.x - b.x - (a.y < b.y ? 1u : 0u), a.y - b.y); }\nbool menor64(uvec2 a, uvec2 b) { return a.x < b.x || (a.x == b.x && a.y < b.y); }\nuvec2 shl64(uvec2 a, int n) {\n    if (n == 0) return a;\n    if (n >= 64) return uvec2(0u);\n    if (n >= 32) return uvec2(a.y << (n - 32), 0u);\n    return uvec2((a.x << n) | (a.y >> (32 - n)), a.y << n);\n}\nuvec2 shr64(uvec2 a, int n) {\n    if (n == 0) return a;\n    if (n >= 64) return uvec2(0u);\n    if (n >= 32) return uvec2(0u, a.x >> (n - 32));\n    return uvec2(a.x >> n, (a.y >> n) | (a.x << (32 - n)));\n}\n\nuvec2 dMontar(uint s, int e, uvec2 m) {\n    return uvec2((s << 31) | (uint(e + 1023) << 20) | (m.x & 0xFFFFFu), m.y);\n}\n\n/** m56 em [2^55, 2^56): 53 bits + guarda + 2 de resto (o último já com o que saiu); ao par. */\nuvec2 dArredondar(uint s, int e, uvec2 m56) {\n    uint extra = m56.y & 7u;\n    uvec2 m = shr64(m56, 3);\n    if (extra > 4u || (extra == 4u && (m.y & 1u) == 1u)) m = soma64(m, uvec2(0u, 1u));\n    if (m.x >= 0x200000u) { m = shr64(m, 1); e += 1; }\n    return dMontar(s, e, m);\n}\n\n/** O produto das mantissas em dígitos de 16 bits (laços de limite fixo: o compilador desenrola). */\nuvec2 dMul(uvec2 a, uvec2 b) {\n    if (dZero(a) || dZero(b)) return uvec2((dSinal(a) ^ dSinal(b)) << 31, 0u);\n    uvec2 ma = dMant(a), mb = dMant(b);\n    uint A[4];\n    uint B[4];\n    uint P[8];\n    A[0] = ma.y & 0xFFFFu; A[1] = ma.y >> 16; A[2] = ma.x & 0xFFFFu; A[3] = ma.x >> 16;\n    B[0] = mb.y & 0xFFFFu; B[1] = mb.y >> 16; B[2] = mb.x & 0xFFFFu; B[3] = mb.x >> 16;\n    for (int i = 0; i < 8; i++) P[i] = 0u;\n    for (int i = 0; i < 4; i++) {\n        uint c = 0u;\n        for (int j = 0; j < 4; j++) {\n            uint t = A[i] * B[j] + P[i + j] + c;\n            P[i + j] = t & 0xFFFFu;\n            c = t >> 16;\n        }\n        P[i + 4] = c;\n    }\n    uvec2 alto = uvec2((P[7] << 16) | P[6], (P[5] << 16) | P[4]);\n    uvec2 baixo = uvec2((P[3] << 16) | P[2], (P[1] << 16) | P[0]);\n    int e = dExpo(a) + dExpo(b);\n    int sh = 49;\n    if ((alto.x & 0x200u) != 0u) { sh = 50; e += 1; }\n    uvec2 m = shl64(alto, 64 - sh) | shr64(baixo, sh);\n    if (shl64(baixo, 64 - sh) != uvec2(0u)) m.y |= 1u;\n    return dArredondar(dSinal(a) ^ dSinal(b), e, m);\n}\n\nuvec2 dSoma(uvec2 a, uvec2 b) {\n    if (dZero(a)) return dZero(b) ? uvec2((dSinal(a) & dSinal(b)) << 31, 0u) : b;\n    if (dZero(b)) return a;\n    if (menor64(uvec2(a.x & 0x7FFFFFFFu, a.y), uvec2(b.x & 0x7FFFFFFFu, b.y))) { uvec2 t = a; a = b; b = t; }\n    int e = dExpo(a);\n    int d = e - dExpo(b);\n    uvec2 ma = shl64(dMant(a), 3), mb = shl64(dMant(b), 3);\n    if (d >= 60) {\n        mb = uvec2(0u, 1u);\n    } else if (d > 0) {\n        uvec2 r = shr64(mb, d);\n        if (shl64(r, d) != mb) r.y |= 1u;\n        mb = r;\n    }\n    uvec2 m;\n    if (dSinal(a) == dSinal(b)) {\n        m = soma64(ma, mb);\n        if (m.x >= 0x1000000u) {\n            uint st = m.y & 1u;\n            m = shr64(m, 1);\n            m.y |= st;\n            e += 1;\n        }\n    } else {\n        m = sub64(ma, mb);\n        if (m == uvec2(0u)) return uvec2(0u);\n        while (m.x < 0x800000u) { m = shl64(m, 1); e -= 1; }\n    }\n    return dArredondar(dSinal(a), e, m);\n}\n\nuvec2 dSub(uvec2 a, uvec2 b) { return dSoma(a, dNeg(b)); }\n\nuvec2 dDiv(uvec2 a, uvec2 b) {\n    uint s = dSinal(a) ^ dSinal(b);\n    if (dZero(a)) return uvec2(s << 31, 0u);\n    uvec2 ma = dMant(a), mb = dMant(b);\n    int e = dExpo(a) - dExpo(b);\n    if (menor64(ma, mb)) { ma = shl64(ma, 1); e -= 1; }\n    uvec2 q = uvec2(0u), resto = ma;\n    for (int i = 0; i < 55 + z0; i++) {\n        q = shl64(q, 1);\n        if (!menor64(resto, mb)) { resto = sub64(resto, mb); q.y |= 1u; }\n        resto = shl64(resto, 1);\n    }\n    q = shl64(q, 1);\n    if (resto != uvec2(0u)) q.y |= 1u;\n    return dArredondar(s, e, q);\n}\n\nuvec2 dSqrt(uvec2 a) {\n    if (dZero(a)) return uvec2(0u);\n    uvec2 m = dMant(a);\n    int k = dExpo(a) - 52;\n    if ((k & 1) != 0) { m = shl64(m, 1); k -= 1; }\n    // a raiz inteira de m · 2^58, dois bits por vez: 56 bits\n    uvec2 resto = uvec2(0u), raiz = uvec2(0u);\n    for (int i = 0; i < 56 + z0; i++) {\n        uint par = i < 27 ? (shr64(m, 52 - 2 * i).y & 3u) : 0u;\n        resto = shl64(resto, 2);\n        resto.y |= par;\n        uvec2 tentativa = shl64(raiz, 2);\n        tentativa.y |= 1u;\n        raiz = shl64(raiz, 1);\n        if (!menor64(resto, tentativa)) { resto = sub64(resto, tentativa); raiz.y |= 1u; }\n    }\n    if (resto != uvec2(0u)) raiz.y |= 1u;\n    return dArredondar(0u, k / 2 + 26, raiz);\n}\n\n/** trunc (para o zero), para |a| < 2^31. */\nint dTrunc(uvec2 a) {\n    if (dZero(a)) return 0;\n    int e = dExpo(a);\n    if (e < 0) return 0;\n    if (e > 30) return dSinal(a) == 1u ? -0x7FFFFFFF : 0x7FFFFFFF;\n    int v = int(shr64(dMant(a), 52 - e).y);\n    return dSinal(a) == 1u ? -v : v;\n}\n\nuvec2 dDeInt(int i) {\n    if (i == 0) return uvec2(0u);\n    uint u = uint(abs(i));\n    int e = 31;\n    while ((u & 0x80000000u) == 0u) { u <<= 1; e--; }\n    return dMontar(i < 0 ? 1u : 0u, e, shl64(uvec2(0u, u), 21));\n}\n\nuvec2 dDeFloat(float f) {\n    uint b = floatBitsToUint(f);\n    uint E = (b >> 23) & 0xFFu;\n    if (E == 0u) return uvec2(b & 0x80000000u, 0u);\n    uvec2 m = shl64(uvec2(0u, b & 0x7FFFFFu), 29);\n    return uvec2((b & 0x80000000u) | (uint(int(E) - 127 + 1023) << 20) | m.x, m.y);\n}\n\n/** a < b */\nbool dMenor(uvec2 a, uvec2 b) {\n    bool za = dZero(a), zb = dZero(b);\n    if (za && zb) return false;\n    if (za) return dSinal(b) == 0u;\n    if (zb) return dSinal(a) == 1u;\n    if (dSinal(a) != dSinal(b)) return dSinal(a) == 1u;\n    uvec2 ma = uvec2(a.x & 0x7FFFFFFFu, a.y), mb = uvec2(b.x & 0x7FFFFFFFu, b.y);\n    return dSinal(a) == 0u ? menor64(ma, mb) : menor64(mb, ma);\n}\n\n// ============================================================ a camada\nint W, H;                 // a camada do AE (px), dentro do buffer a partir de `inicio`\nivec2 inicio;\nbool dePe;\n\n/** Um pixel da camada (RGBA 0..255, cor reta) na orientação da IMAGEM (a linha 0 é o topo); fora, transparente. */\nivec4 daCamada(int x, int y) {\n    if (x < 0 || y < 0 || x >= W || y >= H) return ivec4(0);\n    ivec2 b = inicio + ivec2(x, dePe ? H - 1 - y : y);\n    return ivec4(texelFetch(inputImg, b, 0) * 255.0 + 0.5);\n}\n\n/** O índice inteiro de uma posição 16.16 como o AE: (short)(X >> 16). */\nint indice(int X) { return int(uint(X >> 16) << 16) >> 16; }\n\n/**\n * O subpixel_sample de 8 bits do AE (PF_SubpixelSample_Straight, PF.dll; o do Displacement Map), na ordem da SSE\n * dele. Sem fração: o pixel. Os quatro iguais: o pixel. Alfas iguais: cada canal (p3·w3 + p2·w2) + (p1·w1 + p0·w0)\n * + 0,5. Senão: a cor pesada pelo alfa, vezes 1/S, + 0,5; o alfa S + 0,5. Fora da camada conta como zero.\n */\nivec4 amostraDoAe(int X, int Y) {\n    int ix = indice(X), iy = indice(Y);\n    int fx = X & 0xFFFF, fy = Y & 0xFFFF;\n    ivec4 p0 = daCamada(ix, iy);\n    if (fx == 0 && fy == 0) return p0;\n    ivec4 p1 = daCamada(ix + 1, iy);\n    ivec4 p2 = daCamada(ix, iy + 1);\n    ivec4 p3 = daCamada(ix + 1, iy + 1);\n    if (p0 == p1 && p1 == p2 && p2 == p3) return p0;\n    float wx = float(fx) * (1.0 / 65536.0);\n    float wy = float(fy) * (1.0 / 65536.0);\n    float w3 = mul(wy, wx);\n    float w1 = fixa(wx - w3);\n    float w2 = fixa(wy - w3);\n    float w0 = fixa(fixa(fixa(1.0 - w1) - w2) - w3);\n    if (p0.a == p1.a && p2.a == p3.a && p0.a == p2.a) {\n        if (p0.a == 0) return ivec4(0);\n        vec4 t = fixa4(mul4(vec4(p3), w3) + mul4(vec4(p2), w2));\n        vec4 u = fixa4(mul4(vec4(p1), w1) + mul4(vec4(p0), w0));\n        ivec4 r = ivec4(floor(fixa4(t + u) + 0.5));\n        r.a = p0.a;\n        return clamp(r, 0, 255);\n    }\n    float a0 = mul(float(p0.a), w0), a1 = mul(float(p1.a), w1), a2 = mul(float(p2.a), w2), a3 = mul(float(p3.a), w3);\n    float S = fixa(fixa(a3 + a2) + fixa(a1 + a0));\n    if (S < 0.5) return ivec4(0);\n    float rcp = divisao(1.0, S);\n    vec3 n = fixa3(fixa3(mul3(a3, vec3(p3.rgb)) + mul3(a2, vec3(p2.rgb))) + fixa3(mul3(a1, vec3(p1.rgb)) + mul3(a0, vec3(p0.rgb))));\n    ivec3 c = ivec3(floor(mul3(rcp, n) + 0.5));\n    return clamp(ivec4(c, int(floor(S + 0.5))), 0, 255);\n}\n\n// ============================================================ o area_sample de 8 bits do AE (PF.dll, 0x1800d83e0)\n// A caixa [X − RX + ½, X + RX + ½) × [Y − RY + ½, Y + RY + ½) em 16.16, presa à camada. Cada pixel pesa a parte dele\n// que cai dentro — os cantos (borda x · 2⁻³²) · borda y, as bordas (65536 − f)/65536 ou f/65536, o miolo 1 —, vezes\n// o alfa; soma em float32 linha a linha, da esquerda para a direita (a ordem muda o último bit). Com RX ou RY de meio\n// px ou menos, a caixa é uma linha (ou coluna) de subpixel_sample, sem prender à camada.\nconst float K32 = 2.3283064365386963e-10;   // 2⁻³²\nconst float K16 = 1.52587890625e-05;        // 2⁻¹⁶\nfloat S;\nvec4 A;\n\nvoid somar(float wa, ivec4 p) {\n    S = fixa(S + wa);\n    A = fixa4(A + mul4(vec4(p), wa));\n}\n\n/** Uma linha (RY pequeno: x anda, y = Y) ou uma coluna (RX pequeno). */\nvoid tira(bool linha, int X, int Y, int C0, int C1, float o) {\n    int c0 = C0 >> 16, f0 = C0 & 0xFFFF;\n    int c1 = C1 >> 16, f1 = C1 & 0xFFFF;\n    if (f0 != 0) {\n        ivec4 p = linha ? amostraDoAe(c0 << 16, Y) : amostraDoAe(X, c0 << 16);\n        somar(mul(mul(mul(float(65536 - f0), K32), o), float(p.a)), p);\n    }\n    int ini = f0 != 0 ? c0 + 1 : c0;\n    float wm = mul(o, K16);\n    for (int t = 0; t < 132; t++) {\n        int c = ini + t;\n        if (c >= c1) break;\n        ivec4 p = linha ? amostraDoAe(c << 16, Y) : amostraDoAe(X, c << 16);\n        somar(mul(wm, float(p.a)), p);\n    }\n    if (f1 != 0) {\n        ivec4 p = linha ? amostraDoAe(c1 << 16, Y) : amostraDoAe(X, c1 << 16);\n        somar(mul(mul(mul(float(f1), K32), o), float(p.a)), p);\n    }\n}\n\nivec4 areaDoAe(int X, int Y, int RX, int RY) {\n    S = 0.0;\n    A = vec4(0.0);\n    int L = X - RX + 0x8000, R = X + RX + 0x8000;\n    int T = Y - RY + 0x8000, B = Y + RY + 0x8000;\n    bool baixoY = RY <= 0x8000, baixoX = RX <= 0x8000;\n    if (baixoY && baixoX) {\n        ivec4 p = amostraDoAe(X, Y);\n        somar(mul(mul(mul(float(R - L), K32), float(B - T)), float(p.a)), p);\n    } else if (baixoY) {\n        tira(true, X, Y, L, R, float(2 * RY));\n    } else if (baixoX) {\n        tira(false, X, Y, T, B, float(2 * RX));\n    } else {\n        int Lc = clamp(L, 0, W << 16), Rc = clamp(R, 0, W << 16);\n        int Tc = clamp(T, 0, H << 16), Bc = clamp(B, 0, H << 16);\n        int fL = Lc & 0xFFFF, fR = Rc & 0xFFFF, fT = Tc & 0xFFFF, fB = Bc & 0xFFFF;\n        int x0 = Lc >> 16, y0 = Tc >> 16;\n        int ncol = (Rc >> 16) + (fR != 0 ? 1 : 0) - x0;\n        int nlin = (Bc >> 16) + (fB != 0 ? 1 : 0) - y0;\n        // a caixa do Glass tem no máximo 2 · 64,5 px de lado (o raio para em 64)\n        for (int j = 0; j < 132; j++) {\n            if (j >= nlin) break;\n            bool topo = fT != 0 && j == 0;\n            bool base = fB != 0 && j == nlin - 1 && !topo;\n            float ey = topo ? float(65536 - fT) : float(fB);\n            for (int i = 0; i < 132; i++) {\n                if (i >= ncol) break;\n                bool esq = fL != 0 && i == 0;\n                bool dir = fR != 0 && i == ncol - 1 && !esq;\n                float ex = esq ? float(65536 - fL) : float(fR);\n                ivec4 p = daCamada(x0 + i, y0 + j);\n                float a = float(p.a);\n                float wa;\n                if ((topo || base) && (esq || dir)) wa = mul(mul(mul(ex, K32), ey), a);\n                else if (topo || base) wa = mul(mul(ey, K16), a);\n                else if (esq || dir) wa = mul(mul(ex, K16), a);\n                else wa = a;\n                somar(wa, p);\n            }\n        }\n    }\n    if (S == 0.0) return ivec4(0);\n    float alfa = min(mul(S, divisao(1073741824.0, mul(float(RX), float(RY)))), 255.0);\n    if (alfa == 0.0) return ivec4(0);\n    vec3 c = min(vec3(divisao(A.r, S), divisao(A.g, S), divisao(A.b, S)), vec3(255.0));\n    return clamp(ivec4(ivec3(fixa3(c + 0.5)), int(fixa(alfa + 0.5))), 0, 255);\n}\n\n\nfloat formaDoNucleo(float r1, float inv, int i) {\n    float x = mul(r1 - float(i), inv);\n    if (!(x > 0.0)) return 0.0;\n    if (x >= 1.0) return 1.0;\n    float a = 3.0 - x * 2.0;\n    return mul(a, mul(x, x));\n}\n\n/** A soma do fim do núcleo, c[e] = k[topo] + … + k[e], somada de cima para baixo como no plugin. */\nfloat caudaDoNucleo(float r1, float inv, float esc, int topo, int e) {\n    float acc = 0.0;\n    for (int t = topo; t >= e; t--) acc = acc + mul(formaDoNucleo(r1, inv, t), esc);\n    return acc;\n}\n\n\n// ============================================================ o CC Glass (Glass.aex: 0x180006700 render, 0x1800054d0 pixel)\n/** O pixel do buffer de um pixel da camada na orientação da IMAGEM (a linha 0 é o topo). */\nivec2 bufDe(int x, int y) { return inicio + ivec2(x, dePe ? H - 1 - y : y); }\n\n// O float32 inteiro nos 4 bytes de um texel RGBA8 (o buffer do motor é de 8 bits).\nvec4 guardar(float v) {\n    uint b = floatBitsToUint(v);\n    return vec4(float(b & 255u), float((b >> 8) & 255u), float((b >> 16) & 255u), float(b >> 24)) / 255.0;\n}\nfloat lerAlt(sampler2D t, int x, int y) {\n    uvec4 c = uvec4(texelFetch(t, bufDe(x, y), 0) * 255.0 + 0.5);\n    return uintBitsToFloat(c.x | (c.y << 8) | (c.z << 16) | (c.w << 24));\n}\n\n/** O pixel do Bump Map (sem camada escolhida, o motor entrega a própria entrada) no lugar do pixel (x, y). */\nivec4 doMapa(int x, int y) {\n    ivec2 buf = textureSize(inputImg, 0);\n    ivec2 tm = textureSize(bumpImg, 0);\n    ivec2 b = bufDe(x, y);\n    ivec2 pm = tm == buf ? b : min(ivec2((vec2(b) + 0.5) * vec2(tm) / vec2(buf)), tm - 1);\n    return ivec4(texelFetch(bumpImg, pm, 0) * 255.0 + 0.5);\n}\n\n/** A Property (0x180005a50): R, G, B, A, Luminance, Lightness em 8 bits, × 1/255 em float32. */\nfloat propriedadeDe(ivec4 c) {\n    int v = property == 0 ? c.r : property == 1 ? c.g : property == 2 ? c.b : property == 3 ? c.a\n        : property == 4 ? (c.g * 204 + c.r * 117 + c.b * 64) / 385 : (c.b + c.g + c.r) / 3;\n    return mul(float(v & 255), uintBitsToFloat(0x3B808081u));\n}\n\n/** Uma passada do Softness (0x180007570 / 0x180007760): k[0]·s[i], a esquerda j = 1..M, a direita, em float32. */\nfloat suavizar(sampler2D t, int x, int y, bool horizontal, int n, float esc) {\n    float s0 = lerAlt(t, x, y);\n    // o plugin prende o Softness em 498 e DEPOIS multiplica pela escala (double)\n    float soft = min(float(fixo(softness)) * (1.0 / 65536.0), 498.0);\n    vec2 raioExato = produtoExato(soft, esc);\n    float raio = raioExato.x;\n    int M = int(trunc(raio));\n    if (raio == trunc(raio) && raioExato.y < 0.0) M -= 1;\n    if (raio > 1000.0) { raio = 1000.0; M = 1000; }\n    if (!(raioExato.x > 0.0)) return s0;\n    M += 1;\n    float r1 = raio + 1.0;\n    int topo = int(r1) + 1;   // o laço do núcleo vai até (int)R' + 1 (o último peso é 0)\n    float inv = divisao(1.0, r1);\n    float soma = 0.5;\n    for (int j = 1; j <= topo; j++) soma = soma + formaDoNucleo(r1, inv, j);\n    float esc0 = divisao(0.5, soma);\n    int i = horizontal ? x : y;\n    float tot = mul(s0, esc0);\n    for (int lado = 0; lado < 2; lado++) {\n        int e = lado == 0 ? max(i, 1) : max(n - 1 - i, 1);\n        for (int j = 1; j <= M; j++) {\n            if (j > e) break;\n            float w = j == e ? caudaDoNucleo(r1, inv, esc0, topo, e) : mul(formaDoNucleo(r1, inv, j), esc0);\n            int q = lado == 0 ? max(i - j, 0) : min(i + j, n - 1);\n            tot = tot + mul(horizontal ? lerAlt(t, q, y) : lerAlt(t, x, q), w);\n        }\n    }\n    return tot;\n}\n\nbool comSuave;\nfloat lerH(int x, int y) { return comSuave ? lerAlt(heightSmooth, x, y) : lerAlt(heightBuf, x, y); }\n\n/**\n * A posição lida num eixo (em double, como o plugin): X = d + x·(1/esc); período P = (L − 1) − 2r; o índice ímpar\n * volta de trás para frente (o espelho). `ok` = false quando P < 1 (o plugin deixa o pixel como estava).\n */\nuvec2 dobrar(float d, int pos, float r, uvec2 L1, uvec2 invEsc, out bool ok) {\n    uvec2 R = dDeFloat(r);\n    uvec2 P = dSub(L1, dEscala2(R, 1));\n    ok = !dMenor(P, D_UM);\n    if (!ok) return D_ZERO;\n    uvec2 X = dSoma(dDeFloat(d), dMul(dDeInt(pos), invEsc));\n    int u = dTrunc(dDiv(X, P));\n    uvec2 Xr = dSub(X, dMul(dDeInt(u), P));\n    if (dMenor(Xr, D_ZERO)) { Xr = dSoma(Xr, P); u -= 1; }\n    Xr = dSoma(Xr, R);\n    if ((u & 1) != 0) Xr = dSub(L1, Xr);\n    return Xr;\n}\n\nconst uvec2 D_UM_255 = uvec2(0x3F701010u, 0x10101010u);   // 0,00392156862745098\nconst uvec2 D_255 = uvec2(0x406FE000u, 0u);\nconst uvec2 D_CENT = uvec2(0x3F847AE1u, 0x47AE147Bu);     // 0,01\n\n/** raw · 2⁻¹⁶ · 0,01 em double (Ambient, Metal…: o plugin multiplica nessa ordem). */\nuvec2 pct(int raw) { return dMul(dEscala2(dDeInt(raw), -16), D_CENT); }\n\n/**\n * A saída de um canal (0x1800054d0, o fim) em DOUBLE: ((c − 1)·Metal + 1)·S + c·D, × 255, CORTADO e preso em 0..255,\n * com c = byte · (1/255). Só com o ambiente (D = Ambient, S = 0) o valor cai em cima de inteiros e meios: o float\n * erraria o lado do corte em áreas inteiras.\n */\nint canalDeSaida(int byte, uvec2 metalD, float S, uvec2 D) {\n    uvec2 c = dMul(dDeInt(byte), D_UM_255);\n    uvec2 v = dMul(c, D);\n    if (S != 0.0) v = dSoma(dMul(dSoma(dMul(dSub(c, D_UM), metalD), D_UM), dDeFloat(S)), v);\n    v = dMul(v, D_255);\n    if (!dMenor(D_ZERO, v)) return 0;\n    if (!dMenor(v, D_255)) return 255;\n    return dTrunc(v);\n}\n\nvoid main() {\n    um = float(min(acIterationCount, 1));\n    z0 = min(acIteration, 0);\n    ivec2 buf = textureSize(inputImg, 0);\n    // A camada do AE dentro do buffer: o efeito roda no tamanho DELA (o espelho, a heightBuf da luz pontual).\n    ivec2 tam = clamp(ivec2(floor(acCamada * vec2(buf) + 0.5)), ivec2(1), buf);\n    inicio = (buf - tam) / 2;\n    W = tam.x; H = tam.y;\n    dePe = acEntradaDePe == 1;\n    ivec2 aqui = ivec2(floor(acScreenNorm * acResolution));\n    ivec2 local = aqui - inicio;\n    if (local.x < 0 || local.y < 0 || local.x >= W || local.y >= H) { fragColor = vec4(0.0); return; }\n    int x = local.x, y = dePe ? H - 1 - local.y : local.y;\n    float esc = acEscalaDePixel > 0.0 ? acEscalaDePixel : 1.0;\n    const float U = 1.52587890625e-05;\n    float alt = float(fixo(height)) * U;\n\n    if (acPass == 0) { fragColor = guardar(propriedadeDe(doMapa(x, y))); return; }\n    if (acPass == 1) { fragColor = guardar(suavizar(heightBuf, x, y, true, W, esc)); return; }\n    if (acPass == 2) { fragColor = guardar(suavizar(heightH, x, y, false, H, esc)); return; }\n\n    // Height 0 desliga o Softness (o plugin zera o raio)\n    comSuave = softness > 0.0 && alt != 0.0;\n    float sinal = alt < 0.0 ? -1.0 : 1.0;\n    float a = abs(alt);\n    float p1 = (float(fixo(displacement)) * U / -50.0) * (a * 0.5);\n    float p2 = 1.0 / (a + 0.0001);\n\n    // a normal: a diferença para o vizinho da esquerda e o de cima (na 1ª coluna/linha, o próprio)\n    float hC = lerH(x, y);\n    float dx = mul(lerH(x > 0 ? x - 1 : x, y) - hC, esc);\n    float dy = mul(lerH(x, y > 0 ? y - 1 : y) - hC, esc);\n    float L = sqrt(fixa(fixa(mul(dy, dy) + mul(dx, dx)) + mul(p2, p2)));\n    float inv = 1.0 / (L + 1.0e-5);\n    float nz = inv * p2, nx = inv * dx, ny = inv * dy;\n    float ddx = p1 * nx, ddy = p1 * ny;\n    // a meia largura da caixa do area_sample: min(|d|/4, 64) + ½ px (no buffer: × a escala)\n    float rx = min(abs(ddx) * 0.25, 64.0), ry = min(abs(ddy) * 0.25, 64.0);\n    float k16 = esc * 65536.0;\n    int RX = int(rx * k16) + 32768, RY = int(ry * k16) + 32768;\n    uvec2 invEsc = esc == 1.0 ? D_UM : dDiv(D_UM, dDeFloat(esc));\n    uvec2 W1 = dSub(dMul(dDeInt(W), invEsc), D_UM), H1 = dSub(dMul(dDeInt(H), invEsc), D_UM);\n    bool okX, okY;\n    uvec2 X = dobrar(ddx, x, rx, W1, invEsc, okX);\n    uvec2 Y = dobrar(ddy, y, ry, H1, invEsc, okY);\n    if (!okX || !okY) { fragColor = vec4(doMapa(x, y)) / 255.0; return; }\n    uvec2 K = esc == 1.0 ? D_UM : dDeFloat(esc);\n    ivec4 pix = areaDoAe(dTrunc(dEscala2(dMul(X, K), 16)), dTrunc(dEscala2(dMul(Y, K), 16)), RX, RY);\n\n    // ---- a luz (0x180001fa0, 0x1800020d0, 0x180002b50; distante 0x180002980, pontual 0x180002da0)\n    vec3 N = vec3(nx * sinal, ny * sinal, nz);\n    vec3 c = vec3(pix.rgb) * (1.0 / 255.0);\n    float amb = float(fixo(ambient)) * U * 0.01;\n    float dif = float(fixo(diffuse)) * U * 0.01;\n    float esp = float(fixo(specular)) * U * 0.01;\n    float expo = 65536.0 / float(max(fixo(roughness), 1));\n    if (expo <= 0.5) expo = 0.5;\n    float metalK = float(fixo(metal)) * U * 0.01;\n    float hl = float(fixo(lightHeight)) * U * 0.01;\n    float ki = float(fixo(lightIntensity)) * U * 0.01 * (1.0 / 255.0);\n    vec3 cor = floor(lightColor.rgb * 255.0 + 0.5) * ki;\n    vec3 D = vec3(0.0);   // a soma da difusa (o Ambient entra em double, no fim)\n    vec3 S = vec3(0.0);\n    if (cor != vec3(0.0)) {\n        vec3 dcor = dif * cor, ecor = esp * max(cor, vec3(0.0));\n        float d, s;\n        float k2 = N.z * -2.0;\n        if (lightType == 0) {\n            float m = 1.0 - abs(hl);\n            float ang = (180.0 - float(fixo(lightDirection)) * U) * 0.017453292519943295;\n            vec3 Ld = vec3(sin(ang) * m, cos(ang) * m, hl);\n            float n = sqrt((Ld.y * Ld.y + Ld.x * Ld.x) + Ld.z * Ld.z);\n            if (n != 0.0) Ld = Ld * (1.0 / n);\n            d = (Ld.x * N.x + Ld.y * N.y) + Ld.z * N.z;\n            s = -(((Ld.y * k2) * N.y + (Ld.x * k2) * N.x) + Ld.z * (N.z * k2 + 1.0));\n        } else {\n            // a posição da luz em px da camada cheia; a heightBuf dela = (W + H) · Light Height / 2\n            vec2 uvp = acPontoNoBuffer(lightPosition);\n            vec2 simples = dePe ? vec2(lightPosition.x, 1.0 - lightPosition.y) : lightPosition;\n            vec2 fr;\n            if (tam == buf && all(lessThan(abs(uvp - simples), vec2(1.0e-6)))) {\n                fr = lightPosition;\n            } else {\n                vec2 cb = uvp * vec2(buf) - vec2(inicio);\n                if (dePe) cb.y = float(H) - cb.y;\n                fr = cb / vec2(W, H);\n            }\n            float ie = 1.0 / esc;\n            vec2 pl = vec2(float(fixo(fr.x * float(W))), float(fixo(fr.y * float(H)))) * U * ie;\n            float pz = (float(H) * ie + float(W) * ie) * hl * 0.5;\n            float dxl = pl.x - float(x) * ie, dyl = pl.y - float(y) * ie;\n            float ln = sqrt((dyl * dyl + dxl * dxl) + pz * pz);\n            float il = 1.0 / (ln + 1.0e-5);\n            d = ((N.y * il) * dyl + (N.x * il) * dxl) + (N.z * pz) * il;\n            s = -((((il * dyl) * k2) * N.y + ((il * dxl) * k2) * N.x) + (pz * il) * (N.z * k2 + 1.0));\n        }\n        if (d > 0.0) D = d * dcor;   // somado ao Ambient em double, abaixo\n        if (s > 0.0) S = pow(s, expo) * ecor;\n    }\n    uvec2 ambD = pct(fixo(ambient)), metalD = pct(fixo(metal));\n    ivec3 o;\n    for (int k = 0; k < 3; k++) {\n        uvec2 Dk = D[k] != 0.0 ? dSoma(dDeFloat(D[k]), ambD) : ambD;\n        o[k] = canalDeSaida(pix[k], metalD, S[k], Dk);\n    }\n    fragColor = vec4(vec3(o), float(pix.a)) / 255.0;\n}\n\n    \n"

CC_GLASS_DEF = {'id': 'cc-glass', 'name': 'CC Glass', 'category': 'Estilizar', 'desc': 'CC Glass do After Effects: refração por mapa de relevo (bump map) com luz e sombreamento. O liquid-glass é outro efeito e fica como está.', 'params': [{'id': 'inputImg', 'tag': 'texture', 'type': 'sampler2D', 'value': 0, 'source': 'content'}, {'id': 'bumpImg', 'tag': 'texture', 'type': 'sampler2D', 'value': 0, 'source': 'layer'}, {'id': 'heightBuf', 'tag': 'texture', 'type': 'sampler2D', 'value': 0, 'source': 'buffer'}, {'id': 'heightH', 'tag': 'texture', 'type': 'sampler2D', 'value': 0, 'source': 'buffer'}, {'id': 'heightSmooth', 'tag': 'texture', 'type': 'sampler2D', 'value': 0, 'source': 'buffer'}, {'id': 'property', 'tag': 'selector', 'type': 'int', 'value': 5, 'label': 'Property', 'min': '0', 'max': '5', 'step': '1', 'options': 'Red|Green|Blue|Alpha|Luminance|Lightness', 'group': 'Surface'}, {'id': 'softness', 'tag': 'slider', 'type': 'float', 'value': 20.0, 'label': 'Softness', 'min': '0.0', 'max': '500.0', 'step': '0.1', 'group': 'Surface'}, {'id': 'height', 'tag': 'slider', 'type': 'float', 'value': 25.0, 'label': 'Height', 'min': '-100.0', 'max': '100.0', 'step': '0.1', 'group': 'Surface'}, {'id': 'displacement', 'tag': 'slider', 'type': 'float', 'value': 100.0, 'label': 'Displacement', 'min': '-500.0', 'max': '500.0', 'step': '0.1', 'group': 'Surface'}, {'id': 'lightIntensity', 'tag': 'slider', 'type': 'float', 'value': 100.0, 'label': 'Light Intensity', 'min': '0.0', 'max': '1000.0', 'step': '0.1', 'group': 'Light'}, {'id': 'lightColor', 'tag': 'color', 'type': 'vec4', 'value': [1.0, 1.0, 1.0, 1], 'label': 'Light Color', 'min': '0', 'max': '1', 'step': '0.01', 'group': 'Light'}, {'id': 'lightType', 'tag': 'selector', 'type': 'int', 'value': 0, 'label': 'Light Type', 'min': '0', 'max': '1', 'step': '1', 'options': 'Distant Light|Point Light', 'group': 'Light'}, {'id': 'lightHeight', 'tag': 'slider', 'type': 'float', 'value': 65.0, 'label': 'Light Height', 'min': '-100.0', 'max': '100.0', 'step': '0.1', 'group': 'Light'}, {'id': 'lightPosition', 'tag': 'point', 'type': 'vec2', 'value': [0.5, 0.5], 'label': 'Light Position', 'min': '-1.0', 'max': '2.0', 'step': '0.01', 'group': 'Light'}, {'id': 'lightDirection', 'tag': 'slider', 'type': 'float', 'value': -45.0, 'label': 'Light Direction', 'min': '-3600.0', 'max': '3600.0', 'step': '1.0', 'group': 'Light'}, {'id': 'ambient', 'tag': 'slider', 'type': 'float', 'value': 50.0, 'label': 'Ambient', 'min': '0.0', 'max': '200.0', 'step': '0.1', 'group': 'Shading'}, {'id': 'diffuse', 'tag': 'slider', 'type': 'float', 'value': 50.0, 'label': 'Diffuse', 'min': '0.0', 'max': '100.0', 'step': '0.1', 'group': 'Shading'}, {'id': 'specular', 'tag': 'slider', 'type': 'float', 'value': 50.0, 'label': 'Specular', 'min': '0.0', 'max': '100.0', 'step': '0.1', 'group': 'Shading'}, {'id': 'roughness', 'tag': 'slider', 'type': 'float', 'value': 0.025, 'label': 'Roughness', 'min': '0.001', 'max': '0.5', 'step': '0.001', 'group': 'Shading'}, {'id': 'metal', 'tag': 'slider', 'type': 'float', 'value': 100.0, 'label': 'Metal', 'min': '0.0', 'max': '100.0', 'step': '0.1', 'group': 'Shading'}], 'passes': [{'target': 'heightBuf', 'skipIfZero': None}, {'target': 'heightH', 'skipIfZero': 'softness'}, {'target': 'heightSmooth', 'skipIfZero': 'softness'}, {'target': None, 'skipIfZero': None}], 'frag': CC_GLASS_FRAG}

CC_BURN_FILM_FRAG = '#version 300 es\nprecision highp float;\nprecision highp int;\nin vec2 acScreenNorm;\nout vec4 fragColor;\nuniform sampler2D inputImg;\nuniform sampler2D spots;\nuniform sampler2D columns;\nuniform float burn;\nuniform vec2 center;\nuniform float seed;\nuniform vec2 acCamada;\nuniform int acEntradaDePe;\nuniform float acEscalaDePixel;\nuniform int acIterationCount;\nuniform int acPass;\nuniform vec2 acResolution;\n// acPontoNoBuffer(p) do Nova: ponto da camada -> UV do buffer. Todos os usos estao em passes de tamanho cheio, onde UV da camada == UV do buffer, por isso e identidade no Genesys.\nvec2 acPontoNoBuffer(vec2 p){return p;}\n// ============================================================ o float32 do plugin\n// `um` vale 1, mas o compilador não sabe (vem de `acIterationCount`, que é 1 neste efeito). (a·b)·um não se funde\n// com a soma seguinte num fma: cada produto arredonda sozinho, como no plugin.\nfloat um;\nfloat fixa(float x) { return x * um; }\nfloat mul(float a, float b) { return (a * b) * um; }\n\n/** a·b = p + e, exato (Dekker). */\nvec2 produtoExato(float a, float b) {\n    float p = mul(a, b);\n    float t = mul(4097.0, a);\n    float ah = t - fixa(t - a);\n    float al = a - ah;\n    t = mul(4097.0, b);\n    float bh = t - fixa(t - b);\n    float bl = b - bh;\n    float e = fixa(fixa(fixa(mul(ah, bh) - p) + mul(ah, bl)) + mul(al, bh)) + mul(al, bl);\n    return vec2(p, e);\n}\n\nfloat restoDaDivisao(float a, float b, float q) {\n    vec2 p = produtoExato(q, b);\n    return fixa(a - p.x) - p.y;\n}\n\n/** a / b arredondado como no IEEE (a ≥ 0, b > 0): a divisão da GPU pode errar o último bit. */\nfloat divisao(float a, float b) {\n    if (a == 0.0) return 0.0;\n    float q = a / b;\n    float e = restoDaDivisao(a, b, q);\n    for (int i = 0; i < 4; i++) {\n        float q2 = uintBitsToFloat(floatBitsToUint(q) + (e > 0.0 ? 1u : 0xFFFFFFFFu));\n        float e2 = restoDaDivisao(a, b, q2);\n        if (abs(e2) < abs(e)) { q = q2; e = e2; } else break;\n    }\n    return q;\n}\n\n/** O valor do controle em 16.16, como o AE o entrega ao plugin: o float32 · 65536, meio para longe do zero. */\nint fixo(float v) {\n    float m = abs(v) * 65536.0;\n    float i = floor(m);\n    int r = int(i) + (m - i >= 0.5 ? 1 : 0);\n    return v < 0.0 ? -r : r;\n}\n\n// ============================================================ dois floats (~48 bits)\n// v = hi + lo, |lo| ≤ meio ulp de hi. As somas e produtos exatos (Knuth, Dekker) com o `um` entre cada conta.\nvec2 somaExata(float a, float b) {\n    float s = fixa(a + b);\n    float bb = fixa(s - a);\n    return vec2(s, fixa(fixa(a - fixa(s - bb)) + fixa(b - bb)));\n}\nvec2 somaRapida(float a, float b) {\n    float s = fixa(a + b);\n    return vec2(s, fixa(b - fixa(s - a)));\n}\nvec2 dfSoma(vec2 a, vec2 b) {\n    vec2 s = somaExata(a.x, b.x);\n    vec2 t = somaExata(a.y, b.y);\n    s = somaRapida(s.x, fixa(s.y + t.x));\n    return somaRapida(s.x, fixa(s.y + t.y));\n}\nvec2 dfNeg(vec2 a) { return -a; }\nvec2 dfMul(vec2 a, vec2 b) {\n    vec2 p = produtoExato(a.x, b.x);\n    return somaRapida(p.x, fixa(p.y + fixa(mul(a.x, b.y) + mul(a.y, b.x))));\n}\n\n/** √a em dois floats (~2⁻⁴⁴): a primeira aproximação em float, um passo de correção exato. */\nvec2 dfRaiz(vec2 a) {\n    if (!(a.x > 0.0)) return vec2(0.0);\n    float h = sqrt(a.x);\n    vec2 r = dfSoma(a, dfNeg(produtoExato(h, h)));\n    return somaRapida(h, r.x / (2.0 * h));\n}\n\n// ============================================================ o double do plugin, emulado (o do CC Radial Blur)\n// uvec2(alto, baixo) com os bits de um double IEEE-754. Só números normais e zero. Só multiplicação, soma e a divisão\n// por inteiro (dígitos de 16 bits): nada de laço de 55 passos.\nconst uvec2 D_UM = uvec2(0x3FF00000u, 0u);\nconst uvec2 D_MEIO = uvec2(0x3FE00000u, 0u);\n\nbool dZero(uvec2 a) { return (a.x & 0x7FFFFFFFu) == 0u && a.y == 0u; }\nuint dSinal(uvec2 a) { return a.x >> 31; }\nint dExpo(uvec2 a) { return int((a.x >> 20) & 0x7FFu) - 1023; }\nuvec2 dMant(uvec2 a) { return uvec2((a.x & 0xFFFFFu) | 0x100000u, a.y); }\nuvec2 dNeg(uvec2 a) { return dZero(a) ? a : uvec2(a.x ^ 0x80000000u, a.y); }\nuvec2 dAbs(uvec2 a) { return uvec2(a.x & 0x7FFFFFFFu, a.y); }\nuvec2 dEscala2(uvec2 a, int k) { return dZero(a) ? a : uvec2(a.x + uint(k << 20), a.y); }\n\nuvec2 soma64(uvec2 a, uvec2 b) { uint lo = a.y + b.y; return uvec2(a.x + b.x + (lo < a.y ? 1u : 0u), lo); }\nuvec2 sub64(uvec2 a, uvec2 b) { return uvec2(a.x - b.x - (a.y < b.y ? 1u : 0u), a.y - b.y); }\nbool menor64(uvec2 a, uvec2 b) { return a.x < b.x || (a.x == b.x && a.y < b.y); }\nuvec2 shl64(uvec2 a, int n) {\n    if (n == 0) return a;\n    if (n >= 64) return uvec2(0u);\n    if (n >= 32) return uvec2(a.y << (n - 32), 0u);\n    return uvec2((a.x << n) | (a.y >> (32 - n)), a.y << n);\n}\nuvec2 shr64(uvec2 a, int n) {\n    if (n == 0) return a;\n    if (n >= 64) return uvec2(0u);\n    if (n >= 32) return uvec2(0u, a.x >> (n - 32));\n    return uvec2(a.x >> n, (a.y >> n) | (a.x << (32 - n)));\n}\n\nuvec2 dMontar(uint s, int e, uvec2 m) {\n    return uvec2((s << 31) | (uint(e + 1023) << 20) | (m.x & 0xFFFFFu), m.y);\n}\n\n/** m56 em [2^55, 2^56): 53 bits + guarda + 2 de resto (o último já com o que saiu); ao par. */\nuvec2 dArredondar(uint s, int e, uvec2 m56) {\n    uint extra = m56.y & 7u;\n    uvec2 m = shr64(m56, 3);\n    if (extra > 4u || (extra == 4u && (m.y & 1u) == 1u)) m = soma64(m, uvec2(0u, 1u));\n    if (m.x >= 0x200000u) { m = shr64(m, 1); e += 1; }\n    return dMontar(s, e, m);\n}\n\n/** O produto das mantissas em dígitos de 16 bits (laços de limite fixo: o compilador desenrola). */\nuvec2 dMul(uvec2 a, uvec2 b) {\n    if (dZero(a) || dZero(b)) return uvec2((dSinal(a) ^ dSinal(b)) << 31, 0u);\n    uvec2 ma = dMant(a), mb = dMant(b);\n    uint A[4];\n    uint B[4];\n    uint P[8];\n    A[0] = ma.y & 0xFFFFu; A[1] = ma.y >> 16; A[2] = ma.x & 0xFFFFu; A[3] = ma.x >> 16;\n    B[0] = mb.y & 0xFFFFu; B[1] = mb.y >> 16; B[2] = mb.x & 0xFFFFu; B[3] = mb.x >> 16;\n    for (int i = 0; i < 8; i++) P[i] = 0u;\n    for (int i = 0; i < 4; i++) {\n        uint c = 0u;\n        for (int j = 0; j < 4; j++) {\n            uint t = A[i] * B[j] + P[i + j] + c;\n            P[i + j] = t & 0xFFFFu;\n            c = t >> 16;\n        }\n        P[i + 4] = c;\n    }\n    uvec2 alto = uvec2((P[7] << 16) | P[6], (P[5] << 16) | P[4]);\n    uvec2 baixo = uvec2((P[3] << 16) | P[2], (P[1] << 16) | P[0]);\n    int e = dExpo(a) + dExpo(b);\n    int sh = 49;\n    if ((alto.x & 0x200u) != 0u) { sh = 50; e += 1; }\n    uvec2 m = shl64(alto, 64 - sh) | shr64(baixo, sh);\n    if (shl64(baixo, 64 - sh) != uvec2(0u)) m.y |= 1u;\n    return dArredondar(dSinal(a) ^ dSinal(b), e, m);\n}\n\nuvec2 dSoma(uvec2 a, uvec2 b) {\n    if (dZero(a)) return dZero(b) ? uvec2((dSinal(a) & dSinal(b)) << 31, 0u) : b;\n    if (dZero(b)) return a;\n    if (menor64(uvec2(a.x & 0x7FFFFFFFu, a.y), uvec2(b.x & 0x7FFFFFFFu, b.y))) { uvec2 t = a; a = b; b = t; }\n    int e = dExpo(a);\n    int d = e - dExpo(b);\n    uvec2 ma = shl64(dMant(a), 3), mb = shl64(dMant(b), 3);\n    if (d >= 60) {\n        mb = uvec2(0u, 1u);\n    } else if (d > 0) {\n        uvec2 r = shr64(mb, d);\n        if (shl64(r, d) != mb) r.y |= 1u;\n        mb = r;\n    }\n    uvec2 m;\n    if (dSinal(a) == dSinal(b)) {\n        m = soma64(ma, mb);\n        if (m.x >= 0x1000000u) {\n            uint st = m.y & 1u;\n            m = shr64(m, 1);\n            m.y |= st;\n            e += 1;\n        }\n    } else {\n        m = sub64(ma, mb);\n        if (m == uvec2(0u)) return uvec2(0u);\n        for (int i = 0; i < 60 && m.x < 0x800000u; i++) { m = shl64(m, 1); e -= 1; }\n    }\n    return dArredondar(dSinal(a), e, m);\n}\n\nuvec2 dSub(uvec2 a, uvec2 b) { return dSoma(a, dNeg(b)); }\n\n/** trunc (para o zero), para |a| < 2^31. */\nint dTrunc(uvec2 a) {\n    if (dZero(a)) return 0;\n    int e = dExpo(a);\n    if (e < 0) return 0;\n    if (e > 30) return dSinal(a) == 1u ? -0x7FFFFFFF : 0x7FFFFFFF;\n    int v = int(shr64(dMant(a), 52 - e).y);\n    return dSinal(a) == 1u ? -v : v;\n}\n\nuvec2 dDeInt(int i) {\n    if (i == 0) return uvec2(0u);\n    uint u = uint(abs(i));\n    int e = 31;\n    for (int k = 0; k < 31 && (u & 0x80000000u) == 0u; k++) { u <<= 1; e--; }\n    return dMontar(i < 0 ? 1u : 0u, e, shl64(uvec2(0u, u), 21));\n}\n\nuvec2 dDeFloat(float f) {\n    uint b = floatBitsToUint(f);\n    uint E = (b >> 23) & 0xFFu;\n    if (E == 0u) return uvec2(b & 0x80000000u, 0u);\n    uvec2 m = shl64(uvec2(0u, b & 0x7FFFFFu), 29);\n    return uvec2((b & 0x80000000u) | (uint(int(E) - 127 + 1023) << 20) | m.x, m.y);\n}\n\n/** O double para float32, ao par. */\nfloat dParaFloat(uvec2 d) {\n    if (dZero(d)) return uintBitsToFloat(d.x & 0x80000000u);\n    uvec2 m = dMant(d);\n    int e = dExpo(d);\n    uint m24 = shr64(m, 29).y;\n    uint resto = m.y & 0x1FFFFFFFu;\n    if (resto > 0x10000000u || (resto == 0x10000000u && (m24 & 1u) == 1u)) m24++;\n    if (m24 == 0x1000000u) { m24 >>= 1; e++; }\n    return uintBitsToFloat((dSinal(d) << 31) | (uint(e + 127) << 23) | (m24 & 0x7FFFFFu));\n}\n\n/** O double em dois floats: hi = o float mais perto, lo = o resto (perde só os 5 últimos bits). */\nvec2 dfDeD(uvec2 d) {\n    float hi = dParaFloat(d);\n    return vec2(hi, dParaFloat(dSub(d, dDeFloat(hi))));\n}\n\n/** a < b */\nbool dMenor(uvec2 a, uvec2 b) {\n    bool za = dZero(a), zb = dZero(b);\n    if (za && zb) return false;\n    if (za) return dSinal(b) == 0u;\n    if (zb) return dSinal(a) == 1u;\n    if (dSinal(a) != dSinal(b)) return dSinal(a) == 1u;\n    uvec2 ma = uvec2(a.x & 0x7FFFFFFFu, a.y), mb = uvec2(b.x & 0x7FFFFFFFu, b.y);\n    return dSinal(a) == 0u ? menor64(ma, mb) : menor64(mb, ma);\n}\n\n/** round(fração · lado · 65536), meio para longe do zero — a conta é exata em double (24 + 13 + 16 bits). */\nint pontoFixo(float fracao, int lado) {\n    uvec2 v = dEscala2(dMul(dDeFloat(abs(fracao)), dDeInt(lado)), 16);\n    int r = dTrunc(dSoma(v, D_MEIO));\n    return fracao < 0.0 ? -r : r;\n}\n\n// ============================================================ a camada\nint W, H;                 // a camada do AE (px), dentro do buffer a partir de `inicio`\nivec2 inicio;\nbool dePe;\nfloat sx, sy, isx, isy;   // a escala da resolução no plugin (1 na exportação) e 1/escala, em float32\n\n/** Um pixel da camada (RGBA 0..255, cor reta) na orientação da IMAGEM (a linha 0 é o topo); fora, transparente. */\nivec4 daCamada(int x, int y) {\n    if (x < 0 || y < 0 || x >= W || y >= H) return ivec4(0);\n    ivec2 b = inicio + ivec2(x, dePe ? H - 1 - y : y);\n    return ivec4(texelFetch(inputImg, b, 0) * 255.0 + 0.5);\n}\n\n// Um uint inteiro nos 4 bytes de um texel RGBA8 (o buffer do motor é de 8 bits).\nvec4 guardar(uint b) {\n    return vec4(float(b & 255u), float((b >> 8) & 255u), float((b >> 16) & 255u), float(b >> 24)) / 255.0;\n}\nuint lerUint(sampler2D t, ivec2 p) {\n    uvec4 c = uvec4(texelFetch(t, p, 0) * 255.0 + 0.5);\n    return c.x | (c.y << 8) | (c.z << 16) | (c.w << 24);\n}\nfloat lerFloat(sampler2D t, ivec2 p) { return uintBitsToFloat(lerUint(t, p)); }\n\n// ============================================================ a linha da mancha (0x1800045c0)\n/**\n * O fx depois de k subtrações de d em float32: o plugin anda a linha subtraindo 1/sx do fx a cada pixel. Sem andar\n * passo a passo: enquanto fx ≥ d cada subtração é exata; de [0, d) para baixo, uma arredonda; e com |fx| crescendo,\n * dentro de uma mesma potência de 2 a soma de d é exata — só arredonda quando |fx| cruza para a potência de cima (um\n * passo por potência). Conferida contra o passo a passo em 20 mil sorteios (`modelo.py cadeia`).\n */\nfloat cadeia(float fx0, int k, float d) {\n    float v = fx0;\n    int n = k;\n    if (n <= 0) return v;\n    if (v >= d) {\n        int s = min(n, int(floor(v / d)));\n        v = fixa(v - mul(float(s), d));\n        n -= s;\n    }\n    if (n > 0 && v >= 0.0) {\n        v = fixa(v - d);\n        n--;\n    }\n    float a = -v;\n    for (int i = 0; i < 64 && n > 0; i++) {\n        uint e = (floatBitsToUint(a) >> 23) & 0xFFu;      // a ∈ [2^(e−127), 2^(e−126))\n        float B = uintBitsToFloat((e + 1u) << 23);\n        int s = int(ceil(fixa(B - a) / d));\n        if (n < s) {\n            a = fixa(a + mul(float(n), d));\n            n = 0;\n        } else {\n            a = fixa(a + mul(float(s), d));\n            n -= s;\n        }\n    }\n    return -a;\n}\n\n// ============================================================ as 64 spots (0x180002fc0 e o laço de 0x180003830)\nconst int NM = 64;\nfloat mXs[NM], mYs[NM], mR2[NM], mInv[NM], mAmp[NM];\nint mX0[NM], mX1[NM], mY0[NM], mY1[NM];\n\n/** A mancha i: o centro em px do buffer, R², 1/R², amp e a caixa (x0..x1, y0..y1). Fora da camada, caixa vazia. */\nvoid mancha(int i, float x, float y, float raio, float amp) {\n    mX0[i] = 0; mX1[i] = 0; mY0[i] = 0; mY1[i] = 0;\n    if (1.0 > raio) raio = 1.0;\n    float xs = mul(sx, x), ys = mul(y, sy);\n    float rx = mul(raio, sx), ry = mul(raio, sy);\n    int x0 = int(fixa(xs - rx));\n    int x1 = int(fixa(fixa(xs + rx) + 1.0));\n    if (!(x0 < W) || x1 < 0) return;\n    int y0 = int(fixa(ys - ry));\n    int y1 = int(fixa(fixa(ys + ry) + 1.0));\n    if (!(y0 < H) || y1 < 0) return;\n    float R2 = mul(raio, raio);\n    mXs[i] = xs; mYs[i] = ys; mR2[i] = R2; mInv[i] = divisao(1.0, R2); mAmp[i] = amp;\n    mX0[i] = max(x0, 0); mX1[i] = min(x1, W); mY0[i] = max(y0, 0); mY1[i] = min(y1, H);\n}\n\n/** O que a mancha m soma ao pixel (x, y) do buffer que vale `acc`. */\nfloat somaMancha(int m, int x, int y, float acc) {\n    if (x < mX0[m] || x >= mX1[m] || y < mY0[m] || y >= mY1[m]) return acc;\n    float fx = cadeia(mul(fixa(mXs[m] - float(mX0[m])), isx), x - mX0[m], isx);\n    float fy = mul(fixa(mYs[m] - float(y)), isy);\n    float d2 = fixa(mul(fx, fx) + mul(fy, fy));\n    if (!(d2 < mR2[m])) return acc;\n    float t = fixa(1.0 - mul(d2, mInv[m]));\n    return fixa(mul(mul(t, mAmp[m]), t) + acc);\n}\n\nuint lcg(uint r) { return r * 0x41C64E6Du + 0x3039u; }\nint g15(uint r) { return int((r >> 16) & 0x7FFFu); }\n\n// ============================================================ as constantes do quadro\nconst uvec2 D_0_01 = uvec2(0x3F847AE1u, 0x47AE147Bu);\nconst uvec2 D_TRES = uvec2(0x40080000u, 0u);\n\nint modo;                  // 0 a conta; 1 Burn ≤ 0 (a camada como está); 2 Burn ≥ 100 (vazia)\nfloat fundo, R0, kRaio, xc, yc;\nuvec2 WD, HD;\nuint semente;\n\nvoid constantes(vec2 fr) {\n    int bF = fixo(burn);\n    modo = bF <= 0 ? 1 : (bF >= 6553600 ? 2 : 0);\n    if (modo != 0) return;\n    // b = Burn · 0,01 e 2b, em double\n    uvec2 b2 = dEscala2(dMul(dEscala2(dDeInt(bF), -16), D_0_01), 1);\n    // a camada em px do tamanho cheio: largura · (1/sx)\n    WD = dMul(dDeInt(W), dDeFloat(isx));\n    HD = dMul(dDeInt(H), dDeFloat(isy));\n    // R₀ = (float)(√(H² + W²) · 2b) — a raiz em dois floats\n    vec2 diag = dfRaiz(dfDeD(dSoma(dMul(HD, HD), dMul(WD, WD))));\n    R0 = dfMul(diag, dfDeD(b2)).x;\n    kRaio = mul(R0, uintBitsToFloat(0x36CCCCCDu));          // 0,2/32768 em float32\n    // o fundo: suave(2b − 1) em double, só acima de Burn 50\n    fundo = 0.0;\n    if (dMenor(D_UM, b2)) {\n        uvec2 x = dSub(b2, D_UM);\n        fundo = dParaFloat(dMul(dSub(D_TRES, dEscala2(x, 1)), dMul(x, x)));\n    }\n    // o centro: (1/sx) · (16.16 do ponto)/65536, em double, para float32\n    int pcx = pontoFixo(fr.x, W), pcy = pontoFixo(fr.y, H);\n    xc = dParaFloat(dMul(dDeFloat(isx), dEscala2(dDeInt(pcx), -16)));\n    yc = dParaFloat(dMul(dDeFloat(isy), dEscala2(dDeInt(pcy), -16)));\n    semente = uint(fixo(seed) + 1);\n}\n\n/** As spots 0..alvo, em ordem: a 0 no centro; cada uma das outras lê o buffer no ponto sorteado dela. */\nvoid calcularManchas(int alvo) {\n    mancha(0, xc, yc, R0, 1.0);\n    uint st = semente;\n    for (int j = 1; j < NM; j++) {\n        if (j > alvo) break;\n        uint r1 = lcg(st), r2 = lcg(r1), r3 = lcg(r2), r4 = lcg(r3);\n        st = r4;\n        mX0[j] = 0; mX1[j] = 0; mY0[j] = 0; mY1[j] = 0;\n        // (r · W) · 1/32768 em double, para float32\n        float px = dParaFloat(dEscala2(dMul(dDeInt(g15(r1)), WD), -15));\n        float py = dParaFloat(dEscala2(dMul(dDeInt(g15(r2)), HD), -15));\n        int ix = int(mul(sx, px)), iy = int(mul(sy, py));\n        if (ix < 0 || iy < 0 || ix >= W || iy >= H) continue;\n        float val = fundo;\n        for (int m = 0; m < NM; m++) {\n            if (m >= j) break;\n            val = somaMancha(m, ix, iy, val);\n        }\n        if (!(val > 0.0 && val < 2.0)) continue;\n        float amp = mul(mul(float(g15(r3)), val), uintBitsToFloat(0x372AAAABu));   // 1/98304 em float32\n        float raio = mul(mul(fixa(2.0 - val), float(g15(r4))), kRaio);\n        mancha(j, px, py, raio, amp);\n    }\n}\n\n/** A máscara das spots cuja caixa passa pela coluna (ou linha) `pos`: 64 bits, a mancha m no bit m. */\nuvec2 mascara(int pos, bool linha) {\n    int k = (linha ? 16384 : 0) + 2 * pos;\n    ivec2 p = ivec2(k & 1023, 512 + (k >> 10));\n    return uvec2(lerUint(columns, p), lerUint(columns, p + ivec2(1, 0)));\n}\n\n// ============================================================ o efeito\nvoid main() {\n    um = float(min(acIterationCount, 1));\n    ivec2 buf = textureSize(inputImg, 0);\n    // A camada do AE dentro do buffer (a mídia encaixada; texto, forma e sólido: a composição inteira): o efeito do AE\n    // roda no tamanho DELA. Fora dela não há saída.\n    ivec2 tam = clamp(ivec2(floor(acCamada * vec2(buf) + 0.5)), ivec2(1), buf);\n    inicio = (buf - tam) / 2;\n    W = tam.x; H = tam.y;\n    dePe = acEntradaDePe == 1;\n    // A escala da resolução do plugin: 1 na exportação; na prévia reduzida, a dela (a mesma conta numa resolução menor).\n    sx = acEscalaDePixel > 0.0 ? acEscalaDePixel : 1.0;\n    sy = sx;\n    isx = sx == 1.0 ? 1.0 : 1.0 / sx;\n    isy = isx;\n\n    if (acPass == 0) {\n        // O centro como FRAÇÃO da camada em float32 (o AE entrega round(px · 65536) do ponto); cru, como no CC Light\n        // Burst, e levado ao buffer só quando a camada não o ocupa inteiro.\n        vec2 uv = acPontoNoBuffer(center);\n        vec2 simples = dePe ? vec2(center.x, 1.0 - center.y) : center;\n        vec2 fr;\n        if (tam == buf && all(lessThan(abs(uv - simples), vec2(1.0e-6)))) {\n            fr = center;\n        } else {\n            vec2 cb = vec2(mul(uv.x, float(buf.x)), mul(uv.y, float(buf.y))) - vec2(inicio);\n            if (dePe) cb.y = fixa(float(H) - cb.y);\n            fr = vec2(sign(cb.x) * divisao(abs(cb.x), float(W)), sign(cb.y) * divisao(abs(cb.y), float(H)));\n        }\n        constantes(fr);\n        ivec2 t = ivec2(gl_FragCoord.xy);\n        if (t.y == 7) {\n            fragColor = guardar(t.x == 0 ? floatBitsToUint(modo == 0 ? fundo : 0.0) : (t.x == 1 ? uint(modo) : 0u));\n            return;\n        }\n        if (modo != 0) { fragColor = vec4(0.0); return; }\n        int i = t.x;\n        calcularManchas(i);\n        uint v = 0u;\n        if (t.y == 0) v = floatBitsToUint(mXs[i]);\n        else if (t.y == 1) v = floatBitsToUint(mYs[i]);\n        else if (t.y == 2) v = floatBitsToUint(mR2[i]);\n        else if (t.y == 3) v = floatBitsToUint(mInv[i]);\n        else if (t.y == 4) v = floatBitsToUint(mAmp[i]);\n        else if (t.y == 5) v = uint(mX0[i]) | (uint(mX1[i]) << 16);\n        else v = uint(mY0[i]) | (uint(mY1[i]) << 16);\n        fragColor = guardar(v);\n        return;\n    }\n\n    int modoDoQuadro = int(lerUint(spots, ivec2(1, 7)));\n    if (acPass == 1) {\n        ivec2 t = ivec2(gl_FragCoord.xy);\n        if (modoDoQuadro != 0) { fragColor = vec4(0.0); return; }\n        if (t.y < 512) {\n            // o fx² da mancha m na coluna c: a `cadeia` uma vez por coluna\n            int m = t.y >> 3, c = ((t.y & 7) << 10) | t.x;\n            uint cx = lerUint(spots, ivec2(m, 5));\n            int x0 = int(cx & 0xFFFFu), x1 = int(cx >> 16);\n            if (c < x0 || c >= x1) { fragColor = vec4(0.0); return; }\n            float fx = cadeia(mul(fixa(lerFloat(spots, ivec2(m, 0)) - float(x0)), isx), c - x0, isx);\n            fragColor = guardar(floatBitsToUint(mul(fx, fx)));\n            return;\n        }\n        // as máscaras: k = 2·coluna + metade (0..16383), 16384 + 2·linha + metade\n        int k = ((t.y - 512) << 10) | t.x;\n        bool linha = k >= 16384;\n        k &= 16383;\n        int pos = k >> 1, metade = k & 1;\n        uint bits = 0u;\n        if (pos < (linha ? H : W)) {\n            for (int b = 0; b < 32; b++) {\n                uint cx = lerUint(spots, ivec2(32 * metade + b, linha ? 6 : 5));\n                int lo = int(cx & 0xFFFFu), hi = int(cx >> 16);\n                if (pos >= lo && pos < hi) bits |= 1u << uint(b);\n            }\n        }\n        fragColor = guardar(bits);\n        return;\n    }\n\n    // A conta é na orientação da IMAGEM (a linha 0 é o topo, como no plugin). Numa cena de pé a linha 0 do buffer é a\n    // BASE. Fora da camada o efeito não escreve.\n    ivec2 local = ivec2(floor(acScreenNorm * acResolution)) - inicio;\n    if (local.x < 0 || local.y < 0 || local.x >= W || local.y >= H) { fragColor = vec4(0.0); return; }\n    int x = local.x, y = dePe ? H - 1 - local.y : local.y;\n    ivec4 p = daCamada(x, y);\n    if (modoDoQuadro == 2 || p.a == 0) { fragColor = vec4(0.0); return; }\n    if (modoDoQuadro == 1 || x >= 8192 || y >= 8192) { fragColor = vec4(p) / 255.0; return; }\n\n    // o buffer de queima no pixel: o fundo e as spots das duas máscaras, em ordem\n    float acc = lerFloat(spots, ivec2(0, 7));\n    uvec2 mm = mascara(x, false) & mascara(y, true);\n    for (int h = 0; h < 2; h++) {\n        uint bits = h == 0 ? mm.x : mm.y;\n        for (int q = 0; q < 32; q++) {\n            if (bits == 0u) break;\n            uint menor = bits & (~bits + 1u);                          // o bit mais baixo (findLSB é do 3.10)\n            int m = 32 * h + int(floatBitsToUint(float(menor)) >> 23) - 127;\n            bits ^= menor;\n            float fxx = lerFloat(columns, ivec2(x & 1023, m * 8 + (x >> 10)));\n            float fy = mul(fixa(lerFloat(spots, ivec2(m, 1)) - float(y)), isy);\n            float d2 = fixa(fxx + mul(fy, fy));\n            if (d2 < lerFloat(spots, ivec2(m, 2))) {\n                float t = fixa(1.0 - mul(d2, lerFloat(spots, ivec2(m, 3))));\n                acc = fixa(mul(mul(t, lerFloat(spots, ivec2(m, 4))), t) + acc);\n            }\n        }\n    }\n\n    // o pixel (0x180002c60): a cor vezes suave(t), o alfa vezes suave(6t), truncados\n    float v = fixa(acc - 0.5);\n    if (!(v > 0.0)) { fragColor = vec4(p) / 255.0; return; }\n    if (v >= 1.0) { fragColor = vec4(0.0); return; }\n    float t = fixa(1.0 - v);\n    float s = t >= 1.0 ? 1.0 : mul(fixa(3.0 - mul(t, 2.0)), mul(t, t));\n    float u = mul(t, 6.0);\n    float a = u >= 1.0 ? 1.0 : mul(fixa(3.0 - mul(u, 2.0)), mul(u, u));\n    ivec3 c = ivec3(mul(float(p.r), s), mul(float(p.g), s), mul(float(p.b), s));\n    int A = int(mul(float(p.a), a));\n    fragColor = A == 0 ? vec4(0.0) : vec4(vec3(c), float(A)) / 255.0;\n}\n\n    \n'

CC_BURN_FILM_DEF = {'id': 'cc-burn-film', 'name': 'CC Burn Film', 'category': 'Estilizar', 'desc': 'CC Burn Film do After Effects: queima de filme — bordas queimadas e manchas que crescem com o parâmetro Burn.', 'params': [{'id': 'inputImg', 'tag': 'texture', 'type': 'sampler2D', 'value': 0, 'source': 'content'}, {'id': 'spots', 'tag': 'texture', 'type': 'sampler2D', 'value': 0, 'source': 'buffer', 'width': '64', 'height': '8'}, {'id': 'columns', 'tag': 'texture', 'type': 'sampler2D', 'value': 0, 'source': 'buffer', 'width': '1024', 'height': '544'}, {'id': 'burn', 'tag': 'slider', 'type': 'float', 'value': 0.0, 'label': 'Burn', 'min': '0.0', 'max': '100.0', 'step': '0.1'}, {'id': 'center', 'tag': 'point', 'type': 'vec2', 'value': [0.5, 0.5], 'label': 'Center', 'min': '0', 'max': '1', 'step': '0.01'}, {'id': 'seed', 'tag': 'slider', 'type': 'float', 'value': 0.0, 'label': 'Random Seed', 'min': '0.0', 'max': '5000.0', 'step': '1.0'}], 'passes': [{'target': 'spots', 'skipIfZero': None}, {'target': 'columns', 'skipIfZero': None}, {'target': None, 'skipIfZero': None}], 'frag': CC_BURN_FILM_FRAG}

# ------------------------------------------------------------------ defs V15
# Defs proprias (GLSL escrito a mao + 3 especiais em JS no render-core).
# As 4 defs portadas do Nova (ae-fractal-noise, cc-plastic, cc-glass,
# cc-burn-film) vem de /tmp/v15/ported_defs.py e sao injetadas na montagem.
OWN_DEFS = [
    {
        "id": "bilateral-blur",
        "name": "Bilateral Blur (AE)",
        "category": "Desfoque",
        "desc": "Bilateral Blur do After Effects: desfoque que preserva bordas — o peso cai onde a cor muda (sigma de cor), então texturas somem e as bordas ficam.",
        "params": [
            _tex("inputImg"),
            {"id": "blurbuf", "tag": "texture", "type": "sampler2D", "value": 0, "source": "buffer"},
            _p("radius", "slider", "float", 10, "Raio", "0", "100", "1"),
            _p("sigmaColor", "slider", "float", 0.1, "Sigma de cor", "0", "1", "0.01"),
            _p("mixAmount", "slider", "float", 100, "Mistura", "0", "100", "1"),
        ],
        "passes": [{"target": "blurbuf", "skipIfZero": None},
                   {"target": None, "skipIfZero": None}],
        "frag": BILATERAL_FRAG,
    },
    {
        "id": "smart-blur",
        "name": "Smart Blur (AE)",
        "category": "Desfoque",
        "desc": "Smart Blur do After Effects: desfoca as áreas planas e preserva as bordas — onde o contraste local passa do limiar, o desfoque some.",
        "params": [
            _tex("inputImg"),
            _p("radius", "slider", "float", 8, "Raio", "0", "50", "0.1"),
            _p("threshold", "slider", "float", 0.1, "Limiar de borda", "0", "1", "0.01"),
            _p("mixAmount", "slider", "float", 100, "Mistura", "0", "100", "1"),
        ],
        "frag": SMART_BLUR_FRAG,
    },
    {
        "id": "cc-ball-action",
        "name": "CC Ball Action",
        "category": "Estilizar",
        "desc": "CC Ball Action do After Effects: a camada vira uma grade de esferas 3D que giram, se torcem e se espalham. Aproximação GLSL do passe de CPU do Nova (sem area sampling e sem buffer de profundidade).",
        "params": [
            _tex("inputImg"),
            _p("scatter", "slider", "float", 0, "Scatter", "-1024", "1024", "0.1"),
            _p("rotationAxis", "selector", "int", 0, "Eixo de rotação", "0", "8", "1", None,
               "X Axis|Y Axis|Z Axis|XY Axis|XZ Axis|YZ Axis|XYZ Axis|X15Z Axis|XY15Z Axis"),
            _p("rotation", "slider", "float", 0, "Rotação", "-36000", "36000", "1"),
            _p("twistProperty", "selector", "int", 0, "Twist Property", "0", "12", "1", None,
               "X Axis|Y Axis|Center X|Center Y|Radius|Random|Red|Green|Blue|Brightness|Diamond|Rectangular|Fast Top"),
            _p("twistAngle", "slider", "float", 0, "Ângulo de torção", "-36000", "36000", "1"),
            _p("gridSpacing", "slider", "int", 5, "Grid Spacing", "0", "50", "1"),
            _p("ballSize", "slider", "float", 100, "Ball Size", "0", "2000", "0.1"),
            _p("instabilityState", "slider", "float", 0, "Instability State", "-36000", "36000", "1"),
        ],
        "frag": BALL_ACTION_FRAG,
    },
    {
        "id": "cell-pattern",
        "name": "Cell Pattern (AE)",
        "category": "Procedural",
        "desc": "Cell Pattern do After Effects: padrão de células (Voronoi) — bolhas, cristais, travesseiro e outros, com contraste, brilho, tamanho, offset e evolução.",
        "params": [
            _tex("inputImg"),
            _p("pattern", "selector", "int", 0, "Cell Pattern", "0", "5", "1", None,
               "Bubbles|Crystallize|Pillow|Mixed Crystals|Kaleidoscope|Tubular"),
            _p("invert", "switch", "bool", False, "Inverter", "0", "1", "1"),
            _p("contrast", "slider", "float", 100, "Contraste", "0", "1000", "1"),
            _p("brightness", "slider", "float", 0, "Brilho", "-100", "100", "1"),
            _p("size", "slider", "float", 40, "Tamanho", "1", "200", "1"),
            _p("offset", "point", "vec2", [0.5, 0.5], "Offset", "0", "1", "0.01"),
            _p("evolution", "slider", "float", 0, "Evolution", "-32000", "32000", "1"),
            _p("randomSeed", "slider", "float", 0, "Random Seed", "0", "100000", "1"),
        ],
        "frag": CELL_PATTERN_FRAG,
    },
    {
        "id": "write-on",
        "name": "Write-on (AE)",
        "category": "Desenho",
        "desc": "Write-on do After Effects: animação de traço por pincel — um segmento revelado por Progress (keyframeável), com tamanho, dureza, cor e estilo de pintura.",
        "params": [
            _tex("inputImg"),
            _p("startPoint", "point", "vec2", [0.2, 0.5], "Ponto inicial", "0", "1", "0.01"),
            _p("endPoint", "point", "vec2", [0.8, 0.5], "Ponto final", "0", "1", "0.01"),
            _p("progress", "slider", "float", 0, "Progresso", "0", "1", "0.01"),
            _p("brushSize", "slider", "float", 20, "Tamanho do pincel", "0", "100", "1"),
            _p("brushHardness", "slider", "float", 50, "Dureza do pincel", "0", "100", "1"),
            _p("brushColor", "color", "vec4", [1, 1, 1, 1], "Cor do pincel", "0", "1", "0.01"),
            _p("brushOpacity", "slider", "float", 100, "Opacidade do pincel", "0", "100", "1"),
            _p("paintStyle", "selector", "int", 0, "Estilo de pintura", "0", "2", "1", None,
               "On Original|On Transparent|Reveal Original"),
        ],
        "frag": WRITE_ON_FRAG,
    },
    {
        "id": "iris-wipe",
        "name": "Iris Wipe (AE)",
        "category": "Transição",
        "desc": "Iris Wipe do After Effects: transição por íris — abertura poligonal (3 a 32 lados) que cresce com Transition Completion.",
        "params": [
            _tex("inputImg"),
            _p("completion", "slider", "float", 0, "Transition Completion", "0", "1", "0.01"),
            _p("irisPoints", "spinner", "int", 6, "Iris Points", "3", "32", "1"),
            _p("center", "point", "vec2", [0.5, 0.5], "Iris Center", "0", "1", "0.01"),
            _p("feather", "slider", "float", 0, "Feather", "0", "1", "0.01"),
        ],
        "frag": IRIS_WIPE_FRAG,
    },
    {
        "id": "gradient-wipe",
        "name": "Gradient Wipe (AE)",
        "category": "Transição",
        "desc": "Gradient Wipe do After Effects: transição pelo gradiente de uma camada de mapa — o pixel some quando o gradiente passa do limiar.",
        "params": [
            _tex("inputImg"),
            {"id": "mapImg", "tag": "texture", "type": "sampler2D", "value": 0, "source": "layer"},
            _p("completion", "slider", "float", 0, "Transition Completion", "0", "1", "0.01"),
            _p("softness", "slider", "float", 0.1, "Softness", "0", "1", "0.01"),
            _p("invertGradient", "selector", "int", 0, "Invert Gradient", "0", "1", "1", None,
               "Normal|Invertido"),
            _p("placement", "selector", "int", 0, "Gradient Placement", "0", "2", "1", None,
               "Stretch|Tile|Center"),
        ],
        "frag": GRADIENT_WIPE_FRAG,
    },
    {
        "id": "keylight",
        "name": "Keylight",
        "category": "Recorte",
        "desc": "Keylight: keying profissional — Screen Colour com Gain/Balance, Clip Black/White, pré-desfoque, despill e vista do matte.",
        "params": [
            _tex("inputImg"),
            _p("screenColor", "color", "vec4", [0, 1, 0, 1], "Screen Colour", "0", "1", "0.01"),
            _p("screenGain", "slider", "float", 100, "Screen Gain", "0", "200", "1"),
            _p("screenBalance", "slider", "float", 50, "Screen Balance", "0", "100", "1"),
            _p("clipBlack", "slider", "float", 0, "Clip Black", "0", "100", "1"),
            _p("clipWhite", "slider", "float", 100, "Clip White", "0", "100", "1"),
            _p("preBlur", "slider", "float", 0, "Screen Pre-Blur", "0", "10", "0.1"),
            _p("despillBias", "slider", "float", 50, "Despill Bias", "0", "100", "1"),
            _p("view", "selector", "int", 0, "Vista", "0", "1", "1", None,
               "Final Result|Screen Matte"),
        ],
        "frag": KEYLIGHT_FRAG,
    },
    {
        "id": "vegas",
        "name": "Vegas (AE)",
        "category": "Desenho",
        "desc": "Vegas do After Effects: traços animados — segmentos (dashes) que correm por um círculo ou uma linha, com cor, largura e velocidade.",
        "params": [
            _tex("inputImg"),
            _p("shape", "selector", "int", 0, "Caminho", "0", "1", "1", None, "Circle|Line"),
            _p("center", "point", "vec2", [0.5, 0.5], "Centro", "0", "1", "0.01"),
            _p("radius", "slider", "float", 0.3, "Raio", "0", "1", "0.01"),
            _p("rotation", "slider", "float", 0, "Rotação", "0", "360", "1"),
            _p("segments", "spinner", "int", 12, "Segments", "1", "64", "1"),
            _p("dashLength", "slider", "float", 0.5, "Comprimento do traço", "0", "1", "0.01"),
            _p("width", "slider", "float", 3, "Largura", "0", "50", "0.5"),
            _p("strokeColor", "color", "vec4", [1, 1, 1, 1], "Cor", "0", "1", "0.01"),
            _p("opacity", "slider", "float", 100, "Opacidade", "0", "100", "1"),
            _p("speed", "slider", "float", 1, "Velocidade", "0", "10", "0.1"),
        ],
        "frag": VEGAS_FRAG,
    },
    {
        "id": "paint-bucket",
        "name": "Paint Bucket (AE)",
        "category": "Desenho",
        "desc": "Paint Bucket do After Effects: preenchimento por tolerância a partir de um ponto-semente (jump flooding: cada passo dobra o alcance).",
        "params": [
            {"id": "inputImg", "tag": "texture", "type": "sampler2D", "value": 0, "source": "original"},
            {"id": "fillbuf", "tag": "texture", "type": "sampler2D", "value": 0, "source": "buffer"},
            _p("seedPoint", "point", "vec2", [0.5, 0.5], "Ponto-semente", "0", "1", "0.01"),
            _p("tolerance", "slider", "float", 0.1, "Tolerance", "0", "1", "0.01"),
            _p("fillColor", "color", "vec4", [1, 0, 0, 1], "Fill Color", "0", "1", "0.01"),
            _p("steps", "spinner", "int", 10, "Passos", "1", "12", "1"),
        ],
        "passes": [{"target": "fillbuf", "skipIfZero": None},
                   {"target": None, "skipIfZero": None}],
        "iterations": "steps",
        "frag": PAINT_BUCKET_FRAG,
    },
    {
        "id": "median",
        "name": "Median (AE)",
        "category": "Desfoque",
        "desc": "Median do After Effects: redução de ruído por mediana 3x3 (por canal) — o raio afasta os taps e aproxima janelas maiores.",
        "params": [
            _tex("inputImg"),
            _p("radius", "slider", "float", 1, "Radius", "1", "5", "1"),
            _p("mixAmount", "slider", "float", 100, "Mistura", "0", "100", "1"),
        ],
        "frag": MEDIAN_FRAG,
    },
    {
        "id": "texturize",
        "name": "Texturize (AE)",
        "category": "Estilizar",
        "desc": "Texturize do After Effects: aplica uma camada como textura sobre a camada, com posicionamento (Stretch/Tile/Center) e modo de mescla.",
        "params": [
            _tex("inputImg"),
            {"id": "textureImg", "tag": "texture", "type": "sampler2D", "value": 0, "source": "layer"},
            _p("placement", "selector", "int", 0, "Texture Placement", "0", "2", "1", None,
               "Stretch|Tile|Center"),
            _p("blendMode", "selector", "int", 0, "Blending Mode", "0", "4", "1", None,
               "Normal|Multiply|Screen|Overlay|Soft Light"),
            _p("mixAmount", "slider", "float", 100, "Mistura", "0", "100", "1"),
        ],
        "frag": TEXTURIZE_FRAG,
    },
    # --- especiais (JS no render-core; sem frag) ---
    {
        "id": "cc-wide-time",
        "name": "CC Wide Time",
        "special": "widetime",
        "params": [
            _p("forwardSteps", "slider", "int", 3, "Forward Steps", "0", "32", "1"),
            _p("backwardSteps", "slider", "int", 3, "Backward Steps", "0", "32", "1"),
            _p("nativeMotionBlur", "switch", "bool", False, "Native Motion Blur", "0", "1", "1"),
        ],
        "independent": True,
    },
    {
        "id": "time-displacement",
        "name": "Time Displacement (AE)",
        "special": "timedisp",
        "params": [
            _p("maxDisplacement", "slider", "float", 1, "Max Time Displacement", "0", "3", "0.01"),
            _p("timeResolution", "slider", "int", 30, "Time Resolution", "1", "60", "1"),
        ],
        "independent": True,
    },
    {
        "id": "cc-force-motion-blur",
        "name": "CC Force Motion Blur",
        "special": "forcemotionblur",
        "params": [
            _p("shutterAngle", "slider", "float", 180, "Shutter Angle", "0", "720", "1"),
            _p("motionBlurSamples", "slider", "int", 16, "Motion Blur Samples", "2", "25", "1"),
        ],
        "independent": True,
    },
]

# Novas entradas no catalogo novaCatalog (effects-data.js). As outras 7 da
# V15 ja existem no catalogo (ae-fractal-noise, cc-plastic, cc-glass,
# cc-ball-action, cc-burn-film, cc-wide-time, cc-force-motion-blur — a V15
# NAO muda essas entradas, como a V14 nao mudou as dela). thumb:false = sem
# miniatura gerada.
# kind:"gpu"/"cpu" segue a convencao das entradas ja implementadas
# (ae-radial-blur, echo, posterize-time); multi:true so nos multi-passe.
V15_CATALOG = [
    {"id": "bilateral-blur", "name": "Desfoque bilateral", "en": "Bilateral Blur",
     "category": "Desfoque", "source": "After Effects", "kind": "gpu",
     "desc": "Bilateral Blur do After Effects: desfoque que preserva bordas.",
     "thumb": False, "multi": True},
    {"id": "smart-blur", "name": "Desfoque inteligente", "en": "Smart Blur",
     "category": "Desfoque", "source": "After Effects", "kind": "gpu",
     "desc": "Smart Blur do After Effects: desfoca o plano e preserva as bordas.",
     "thumb": False, "multi": False},
    {"id": "cell-pattern", "name": "Padrão de células", "en": "Cell Pattern",
     "category": "Procedural", "source": "After Effects", "kind": "gpu",
     "desc": "Cell Pattern do After Effects: padrão de células (Voronoi).",
     "thumb": False, "multi": False},
    {"id": "write-on", "name": "Write-on", "en": "Write-on",
     "category": "Desenho", "source": "After Effects", "kind": "gpu",
     "desc": "Write-on do After Effects: animação de traço por pincel.",
     "thumb": False, "multi": False},
    {"id": "iris-wipe", "name": "Iris Wipe", "en": "Iris Wipe",
     "category": "Transição", "source": "After Effects", "kind": "gpu",
     "desc": "Iris Wipe do After Effects: transição por íris.",
     "thumb": False, "multi": False},
    {"id": "gradient-wipe", "name": "Gradient Wipe", "en": "Gradient Wipe",
     "category": "Transição", "source": "After Effects", "kind": "gpu",
     "desc": "Gradient Wipe do After Effects: transição por gradiente.",
     "thumb": False, "multi": False},
    {"id": "keylight", "name": "Keylight", "en": "Keylight",
     "category": "Recorte", "source": "After Effects", "kind": "gpu",
     "desc": "Keylight: keying profissional com Screen Colour, Gain/Balance e despill.",
     "thumb": False, "multi": False},
    {"id": "vegas", "name": "Vegas", "en": "Vegas",
     "category": "Desenho", "source": "After Effects", "kind": "gpu",
     "desc": "Vegas do After Effects: traços animados em círculo ou linha.",
     "thumb": False, "multi": False},
    {"id": "paint-bucket", "name": "Paint Bucket", "en": "Paint Bucket",
     "category": "Desenho", "source": "After Effects", "kind": "gpu",
     "desc": "Paint Bucket do After Effects: preenchimento por tolerância.",
     "thumb": False, "multi": True},
    {"id": "median", "name": "Mediana", "en": "Median",
     "category": "Desfoque", "source": "After Effects", "kind": "gpu",
     "desc": "Median do After Effects: redução de ruído por mediana.",
     "thumb": False, "multi": False},
    {"id": "texturize", "name": "Texturize", "en": "Texturize",
     "category": "Estilizar", "source": "After Effects", "kind": "gpu",
     "desc": "Texturize do After Effects: aplica uma camada como textura.",
     "thumb": False, "multi": False},
    {"id": "time-displacement", "name": "Time Displacement", "en": "Time Displacement",
     "category": "Tempo", "source": "After Effects", "kind": "cpu",
     "desc": "Time Displacement do After Effects: o tempo de cada pixel segue a luminância.",
     "thumb": False, "independent": True, "special": "timedisp"},
]
# O cc-force-motion-blur JA existe no catalogo (kind:"", como os outros 6
# ids sem impl.) — a V15 so adiciona a gpuDefinition; nao entra aqui.

# ------------------------------------------------------- tabela AE (V15)
# 40 entradas novas na ae-data.js (101 -> 141): os 18 efeitos novos da V15
# + as 22 melhorias PRÓXIMO do item 14. Mesmas convenções da V14 (ver o
# cabeçalho da ae-data.js). As entradas sao inseridas antes do fechamento
# do objeto (depois da "CC Sphere").
AE_ADD_JS = r''',
  "ADBE Fractal Noise": {id:"ae-fractal-noise", params:{"Fractal Type":{to:"fractalType", options:{Basic:0, "Turbulent Smooth":1, "Turbulent Basic":2, "Turbulent Sharp":3, Dynamic:4, "Dynamic Progressive":5, "Dynamic Twist":6, Max:7, Smeary:8, Swirly:9, Rocky:10, Cloudy:11, Terrain:12, Subscale:13, "Small Bumps":14, Strings:15, Threads:16}}, "Noise Type":{to:"noiseType", options:{Block:0, Linear:1, "Soft Linear":2, Spline:3}}, Invert:{to:"invert"}, Contrast:{to:"contrast"}, Brightness:{to:"brightness"}, Overflow:{to:"overflow", options:{Clip:0, "Soft Clamp":1, "Wrap Back":2, "Allow HDR Results":3}}, Rotation:{to:"rotation"}, "Uniform Scaling":{to:"uniformScaling"}, Scale:{to:"scale"}, "Scale Width":{to:"scaleWidth"}, "Scale Height":{to:"scaleHeight"}, "Offset Turbulence":{to:"offset"}, "Perspective Offset":{to:"perspectiveOffset"}, Complexity:{to:"complexity"}, "Sub Influence":{to:"subInfluence", scale:1}, "Sub Scaling":{to:"subScaling"}, "Sub Rotation":{to:"subRotation"}, "Sub Offset":{to:"subOffset"}, "Center Subscale":{to:"centerSubscale"}, Evolution:{to:"evolution"}, "Cycle Evolution":{to:"cycleEvolution"}, "Cycle (in Revolutions)":{to:"cycleRevolutions"}, "Random Seed":{to:"randomSeed"}}, note:"Os 17 tipos usam a mesma matematica do FractalNoise.aex (portada do XML do Nova). Sub Influence do AE e 0-100 (%); o Genesys usa 0-100 tambem (a escala do XML e *0,01 interna)."},
  "ADBE Bilateral Blur": {id:"bilateral-blur", params:{Radius:{to:"radius"}, "Threshold":{to:"sigmaColor", scale:0.0039215686}, "Blur Dimensions":{to:null, note:"o Genesys sempre desfoca H+V"}, "Repeat Edge Pixels":{to:null, note:"o Genesys nao tem repetir borda"}}},
  "ADBE Smart Blur": {id:"smart-blur", params:{Radius:{to:"radius"}, Threshold:{to:"threshold", scale:0.0039215686}, Mode:{to:null, note:"Normal/Edge Only nao tem equivalente — o Genesys sempre mistura pelo limiar"}}},
  "CC Plastic": {id:"cc-plastic", params:{Property:{to:"property", options:{Red:0, Green:1, Blue:2, Alpha:3, Luminance:4, Lightness:5}}, Softness:{to:"softness"}, Height:{to:"height"}, "Cut Min":{to:"cutMin"}, "Cut Max":{to:"cutMax"}, "Light Intensity":{to:"lightIntensity"}, "Light Color":{to:"lightColor"}, "Light Type":{to:"lightType", options:{"Distant Light":0, "Point Light":1}}, "Light Height":{to:"lightHeight"}, "Light Position":{to:"lightPosition"}, "Light Direction":{to:"lightDirection"}, "Ambient Light Color":{to:"ambientLightColor"}, Ambient:{to:"ambient"}, Diffuse:{to:"diffuse"}, Dust:{to:"dustAmount"}, Specular:{to:"specular"}, Roughness:{to:"roughness"}, Metal:{to:"metal"}}, note:"Portado do XML do Nova (a conta do CC Plastic do AE)."},
  "CC Glass": {id:"cc-glass", params:{Property:{to:"property", options:{Red:0, Green:1, Blue:2, Alpha:3, Luminance:4, Lightness:5}}, Softness:{to:"softness"}, Height:{to:"height"}, Displacement:{to:"displacement"}, "Light Intensity":{to:"lightIntensity"}, "Light Color":{to:"lightColor"}, "Light Type":{to:"lightType", options:{"Distant Light":0, "Point Light":1}}, "Light Height":{to:"lightHeight"}, "Light Position":{to:"lightPosition"}, "Light Direction":{to:"lightDirection"}, Ambient:{to:"ambient"}, Diffuse:{to:"diffuse"}, Specular:{to:"specular"}, Roughness:{to:"roughness"}, Metal:{to:"metal"}}, note:"Portado do XML do Nova (a conta do CC Glass do AE). O Bump Map do AE e a textura 'layer' (bumpImg) — o importador resolve a camada de referencia ou avisa."},
  "CC Ball Action": {id:"cc-ball-action", params:{Scatter:{to:"scatter"}, "Rotation Axis":{to:"rotationAxis", options:{"X Axis":0, "Y Axis":1, "Z Axis":2, "XY Axis":3, "XZ Axis":4, "YZ Axis":5, "XYZ Axis":6, "X15Z Axis":7, "XY15Z Axis":8}}, Rotation:{to:"rotation"}, "Twist Property":{to:"twistProperty", options:{"X Axis":0, "Y Axis":1, "Center X":2, "Center Y":3, Radius:4, Random:5, Red:6, Green:7, Blue:8, Brightness:9, Diamond:10, Rectangular:11, "Fast Top":12}}, "Twist Angle":{to:"twistAngle"}, "Grid Spacing":{to:"gridSpacing"}, "Ball Size":{to:"ballSize"}, "Instability State":{to:"instabilityState"}}, note:"Aproximacao GLSL (o Nova roda na CPU com area sampling + buffer de profundidade). O mapa de opcoes usa INDICE do Genesys — o importador mapeia por nome, como nos outros efeitos."},
  "CC Burn Film": {id:"cc-burn-film", params:{Burn:{to:"burn"}, Center:{to:"center"}, "Random Seed":{to:"seed"}}, note:"Portado do XML do Nova (a conta do CC Burn Film do AE)."},
  "CC Wide Time": {id:"cc-wide-time", params:{"Forward Steps":{to:"forwardSteps", note:"o motor Genesys nao tem quadros futuros — Forward Steps e guardado mas nao tem efeito (ver GENESYS_V15.md)"}, "Backward Steps":{to:"backwardSteps"}, "Native Motion Blur":{to:"nativeMotionBlur", note:"sem efeito em camadas de video (os instantes dentro do quadro repetem a mesma imagem — mesma limitacao do Nova)"}}},
  "ADBE Cell Pattern": {id:"cell-pattern", params:{"Cell Pattern":{to:"pattern", options:{Bubbles:0, Crystallize:1, Pillow:2, "Mixed Crystals":3, Kaleidoscope:4, Tubular:5}}, Invert:{to:"invert"}, Contrast:{to:"contrast"}, Brightness:{to:"brightness"}, Size:{to:"size"}, Offset:{to:"offset"}, Evolution:{to:"evolution"}, "Random Seed":{to:"randomSeed"}, "Cycle Evolution":{to:null, note:"o Genesys nao tem ciclo de evolucao no Cell Pattern"}, Disperse:{to:null, note:"o Genesys nao tem dispersao no Cell Pattern"}}, note:"O AE tem mais padroes de celula (ex.: Worms, Cracks) — os 6 do Genesys cobrem os mais usados; os demais caem no padrao mais proximo ou sao ignorados com aviso."},
  "ADBE Write-on": {id:"write-on", params:{"Brush Position":{to:null, note:"o AE keyframeia a posicao do pincel ao longo do tempo; o Genesys desenha UM segmento (startPoint->endPoint) revelado por Progress — o importador converte o caminho do pincel em segmento + keyframes de Progress quando for uma linha reta, e avisa nos demais casos"}, "Brush Size":{to:"brushSize"}, "Brush Hardness":{to:"brushHardness"}, "Brush Spacing":{to:null, note:"o Genesys nao tem espacamento de pincel"}, "Brush Opacity":{to:"brushOpacity"}, Color:{to:"brushColor"}, "Paint Style":{to:"paintStyle", options:{"On Original":0, "On Transparent":1, "Reveal Original":2}}, "Stroke Length":{to:null, note:"o Genesys nao tem comprimento de traco (o traco e o segmento inteiro)"}, "Stroke Time":{to:null, note:"o Genesys nao tem tempo de traco — anime Progress por keyframes"}}},
  "ADBE Iris Wipe": {id:"iris-wipe", params:{"Transition Completion":{to:"completion"}, "Iris Points":{to:"irisPoints"}, "Iris Center":{to:"center"}, Feather:{to:"feather"}}},
  "ADBE Gradient Wipe": {id:"gradient-wipe", params:{"Transition Completion":{to:"completion"}, "Gradient Layer":{to:null, kind:"layer", note:"o importador mapeia a camada de referencia ou avisa que foi descartada"}, "Gradient Placement":{to:"placement", options:{Stretch:0, Tile:1, Center:2}}, Softness:{to:"softness"}, "Invert Gradient":{to:"invertGradient", options:{Off:0, On:1}}}},
  "Keylight": {id:"keylight", params:{"Screen Colour":{to:"screenColor"}, "Screen Gain":{to:"screenGain"}, "Screen Balance":{to:"screenBalance"}, "Clip Black":{to:"clipBlack"}, "Clip White":{to:"clipWhite"}, "Screen Pre-Blur":{to:"preBlur"}, "Despill Bias":{to:"despillBias"}, "Screen Matte":{to:"view", options:{"Final Result":0, "Screen Matte":1}}, "Clip Rollback":{to:null, note:"o Genesys nao tem rollback de clip"}, "Screen Grow/Shrink":{to:null, note:"o Genesys nao tem crescer/encolher o matte"}, "Screen Softness":{to:null, note:"o Genesys nao tem suavidade do matte"}, "Screen Despot Black":{to:null, note:"o Genesys nao tem despot"}, "Screen Despot White":{to:null, note:"o Genesys nao tem despot"}}, note:"A matematica do screen matte do Genesys e aproximada (distancia euclidiana + clip por smoothstep); os numeros nao sao bit-identicos aos do Keylight."},
  "ADBE Vegas": {id:"vegas", params:{Stroke:{to:null, note:"o AE segue um caminho de mascara; o Genesys nao tem mascaras — o caminho e circulo ou linha (shape)"}, Segments:{to:"segments"}, Length:{to:"dashLength", scale:0.01}, Rotation:{to:"rotation"}, Color:{to:"strokeColor"}, Width:{to:"width"}, Opacity:{to:"opacity", scale:0.01}, "Blending Mode":{to:null, note:"o Genesys sempre mistura normal"}, "Render":{to:null, note:"o Genesys sempre renderiza o traco inteiro"}}},
  "ADBE Paint Bucket": {id:"paint-bucket", params:{"Fill Selector":{to:null, note:"o Genesys sempre preenche por cor"}, "Fill Color":{to:"fillColor"}, Tolerance:{to:"tolerance", scale:0.0039215686}, View:{to:null, note:"o Genesys nao tem vista de preenchimento"}}},
  "ADBE Median": {id:"median", params:{Radius:{to:"radius", scale:0.5}}, note:"O Radius do AE (1-10) vira o espacamento dos taps do Genesys (1-5) — a janela 3x3 com taps afastados aproxima a mediana de janela maior."},
  "ADBE Texturize": {id:"texturize", params:{"Texture Layer":{to:null, kind:"layer", note:"o importador mapeia a camada de referencia ou avisa que foi descartada"}, "Texture Placement":{to:"placement", options:{Stretch:0, Tile:1, Center:2}}, "Blending Mode":{to:"blendMode", options:{Normal:0, Multiply:1, Screen:2, Overlay:3, "Soft Light":4}}, "Texture Contrast":{to:null, note:"o Genesys nao tem contraste da textura"}}},
  "ADBE Time Displacement": {id:"time-displacement", params:{"Time Displacement Layer":{to:null, kind:"layer", note:"o Genesys usa a propria camada como mapa (luminancia dela); camada externa nao suportada"}, "Max Time Displacement":{to:"maxDisplacement"}, "Time Resolution":{to:"timeResolution"}}, note:"So o passado: o deslocamento para o futuro nao existe no motor (o historico so guarda quadros passados)."},
  "CC Radial Blur": {id:"ae-radial-blur", params:{Type:{to:"tipo", options:{"Straight Zoom":1, Twirl:0, Zoom:1}}, Amount:{to:"amount"}, Center:{to:"center"}, Quality:{to:null, note:"o Genesys tem qualidade Low/High (seletor) — o numero 10-100 do AE nao mapeia"}}, note:"O ae-radial-blur do Genesys ja cobre o CC Radial Blur (Type/Amount/Center); nada mudou no shader nesta versao."},
  "CC Radial Fast Blur": {id:"nv-um-radial-zoom-blur", params:{Center:{to:"center"}, Amount:{to:"amount", scale:0.003}, Zoom:{to:"zoom", options:{Standard:0, Brightest:1, Darkest:2}}}, note:"Zoom (Standard/Brightest/Darkest) foi ADICIONADO ao nv-um-radial-zoom-blur nesta versao. A escala de Amount e aproximada (o plugin usa (Amount/100)^0,1, que nao e linear)."},
  "CC Force Motion Blur": {id:"cc-force-motion-blur", params:{"Shutter Angle":{to:"shutterAngle"}, "Motion Blur Samples":{to:"motionBlurSamples"}}, note:"Efeito novo (especial): media de quadros na janela do obturador. Shutter <=360 em video = sem efeito visivel (mesma limitacao do Nova)."},
  "ADBE Add Grain": {id:"film-grain", params:{Intensity:{to:"amount", scale:0.01}, Size:{to:"size"}, Softness:{to:"softness"}, "Viewing Mode":{to:null, note:"o Genesys nao tem modo de visualizacao do grao"}}, note:"A escala de Intensity assume 0-100 no AE (confirmar contra amostra .ffx)."},
  "CC Smear": {id:"nv-blurrr-smear", params:{From:{to:"fromPoint"}, To:{to:"toPoint"}, Reach:{to:"comprimento", scale:0.001}, Radius:{to:"radius"}}, note:"From/To/Radius foram ADICIONADOS ao nv-blurrr-smear (modo Pontos); o modo Direcao (angle/comprimento) continua o padrao. Reach em px vira comprimento em UV; Radius ja e em px nos dois."},
  "CC Lens": {id:"lens-distortion", params:{Center:{to:"center"}, Size:{to:"size", scale:0.002}, Convergence:{to:"convergence"}}, note:"Center, Size e Convergence foram ADICIONADOS ao lens-distortion nesta versao (convergence vira ganho extra da distorcao; size mascara a area da lente)."},
  "CC Light Burst": {id:"tc-shine", params:{Center:{to:"center"}, Intensity:{to:"intensity", scale:0.01}, "Ray Length":{to:"rayLength", scale:0.1}, Burst:{to:"burst", options:{Straight:0, Fade:1, Center:2}}, "Halo Alpha":{to:"haloAlpha"}, "Set Color":{to:"setColor"}, Color:{to:"burstColor"}}, note:"Intensity, Burst, Halo Alpha, Set Color e Color foram ADICIONADOS ao tc-shine nesta versao. As escalas de Intensity/Ray Length assumem 0-100 no AE; confirmar contra amostra .ffx."},
  "BCC Directional Blur": {id:"directional-blur", params:{"Blur Amount":{to:"reach", scale:4}, Angle:{to:"angle"}, Thin:{to:null, note:"o Genesys faz blur 1D em linha (sem espessura perpendicular) — Thin nao tem equivalente"}}},
  "BCC Prism": {id:"uni-chromatic-displacement", params:{"Prism Amount":{to:"amount"}, "Mix With Original":{to:"mixWithOriginal", scale:0.01}, "Sample Count":{to:null, note:"o Genesys desloca R/B em 1 amostra por canal, nao N amostras"}, "Start Point":{to:null, note:"o Genesys desloca numa direcao unica (angle), nao ao longo de uma linha start->end"}, "End Point":{to:null, note:"sem equivalente (ver Start Point)"}, "Start Depth":{to:null, note:"o Genesys nao tem profundidade"}, "End Depth":{to:null, note:"o Genesys nao tem profundidade"}, "Start Angle":{to:null, note:"o Genesys usa um angulo unico"}, "End Angle":{to:null, note:"o Genesys usa um angulo unico"}, "Short Color":{to:null, note:"o Genesys nao tem cores de prisma"}, "Mid Color":{to:null, note:"o Genesys nao tem cores de prisma"}, "Long Color":{to:null, note:"o Genesys nao tem cores de prisma"}, "Outside Pattern":{to:null, note:"o Genesys nao tem padrao fora da imagem"}}},
  "BCC Ripple": {id:"ripple", params:{Center:{to:"center"}, Radius:{to:"radius", scale:0.005}, Height:{to:"amplitude", scale:0.03}, "Wave Width":{to:"waveWidth"}, Speed:{to:"speed"}, Phase:{to:"phase"}, "Inside Radius":{to:"insideRadius", scale:0.005}, "Wave Form":{to:null, note:"o Genesys so tem seno"}, Twirl:{to:null, note:"o Genesys nao tem giro do caos"}, "Chaos Blend":{to:null, note:"o Genesys nao tem caos"}, "Light Level":{to:null, note:"o Genesys nao tem luz no ripple"}, Pin:{to:null, note:"o Genesys nao tem prender bordas"}}, note:"Phase, Wave Width e Inside Radius foram ADICIONADOS ao ripple nesta versao."},
  "BCC 3D Image Shatter": {id:"ae-shatter", params:{Shatter:{to:"shape", options:{Rectangles:1, Triangles:0}}, Speed:{to:"strength", scale:0.00075}, Gravity:{to:"gravity", scale:0.00125}, Seed:{to:"seed"}, "Grid Spacing":{to:null, note:"o Genesys usa rows/columns (n. de linhas/colunas), nao espacamento em px — converter pela resolucao na V16"}, Scatter:{to:null, note:"o Genesys nao tem scatter inicial"}, Explosion:{to:null, note:"o Genesys nao tem modos de explosao"}, Light:{to:null, note:"o Genesys nao tem luz no shatter"}}, note:"Shape (Triangles/Rectangles) foi ADICIONADO ao ae-shatter nesta versao. As escalas de Speed/Gravity assumem faixas 0-1000 do BCC; confirmar contra amostra .ffx."},
  "uni.Chromatic Aberration": {id:"uni-chromatic-displacement", params:{Amount:{to:"amount", scale:0.001}, Angle:{to:"angle"}, Center:{to:null, note:"o Genesys desloca numa direcao unica, sem centro radial"}, "Mix With Original":{to:"mixWithOriginal", scale:0.01}}, note:"Parametros do Universe CA a confirmar contra amostra .ffx (nomes Amount/Angle sao os mais provaveis; escala de Amount assume 0-100)."},
  "CC Cylinder": {id:"nv-nodevideo-raytracing-cylinder", params:null, note:"O cilindro do Genesys e um raytracer NV com modelo de parametros proprio (_radius/_height/_rotation/_position...); o mapa de parametros do CC Cylinder do AE depende de amostra .ffx."},
  "CC Kaleida": {id:"mirror", params:null, note:"O mirror cobre a funcao (mode caleidoscopio + slices + center + rotation); os nomes de parametro do CC Kaleida no .ffx (Segments? Rotation?) dependem de amostra."},
  "Optical Flares": {id:"ae-optical-flares", params:{Position:{to:"position"}, Center:{to:"center"}, Brightness:{to:"brightness"}, Scale:{to:"scale"}, Rotation:{to:"rotation"}, Color:{to:"color"}, "Render Mode":{to:null, note:"o Genesys nao tem modo de render do flare"}, "Glow Amount":{to:null, note:"o Genesys nao tem brilho separado do flare"}}, note:"Streak foi ADICIONADO ao ae-optical-flares nesta versao (comprimento do risco anamorfico)."},
  "ADBE Remove Grain": {id:"um-denoise-sharpen", params:{"Noise Reduction":{to:"denoise"}, Passes:{to:"passes"}}, note:"Passes foi ADICIONADO ao um-denoise-sharpen (iterations): cada passe reaplica denoise+sharpen — o sharpen se acumula (desvio documentado)."},
  "BCC+Light Leaks": {id:"light-leak", params:{Intensity:{to:"intensity"}, Color:{to:"leakColor"}, Position:{to:"sourceAt"}, "Mix With Original":{to:"mixAmount", scale:0.01}}, note:"Mix With Original foi ADICIONADO ao light-leak nesta versao. Os demais parametros do BCC (tipos de leak, texturas) nao tem equivalente."},
  "BCC Cross Glitch": {id:"glitch", params:{"Glitch Intensity":{to:"amount", scale:0.01}, "Glitch Interval":{to:"rate", scale:1.2}, "Percent Done":{to:null, note:"o Genesys nao tem progresso de glitch"}, "Trigger Mode":{to:null, note:"o Genesys nao tem gatilho de glitch"}}, note:"O BCC Cross Glitch real tem 4 geradores + texturas; o glitch do Genesys cobre a funcao (intensidade/intervalo)."},
  "uni.VHS": {id:"capcut-vhs", params:{Tracking:{to:"tracking", scale:0.1}, Noise:{to:"noise"}, "Chroma Shift":{to:"chroma"}, Scanlines:{to:"scanline"}}, note:"Tracking foi ADICIONADO ao capcut-vhs nesta versao (salto vertical ocasional). Nomes dos parametros do Universe VHS a confirmar contra amostra .ffx (escala de Tracking assume 0-100)."},
  "ADBE Mesh Warp": {id:"ae-mesh-warp", params:null, note:"O Mesh Warp do AE e uma grade deformavel (rows/columns); o Genesys so tem 4 cantos + centro. Quality (Low/High) foi ADICIONADO nesta versao (resolucao do warp em JS: 384/768 px). O mapa de parametros depende de amostra .ffx."},
  "ADBE Liquify": {id:"ae-liquify", params:null, note:"O Liquify do AE e pincel sobre malha; o Genesys tem Push/Spin/Inflate num ponto. Quality (Low/High) foi ADICIONADO nesta versao (mesmo caminho do Mesh Warp). O mapa de parametros depende de amostra .ffx."},
  "ADBE Shatter": {id:"ae-shatter", params:{Shape:{to:"shape", options:{Brick:0, Glass:0, Lines:0, "3D":0}}, Force:{to:"strength", scale:0.01}, Gravity:{to:"gravity", scale:0.01}, Rotation:{to:"spin", scale:0.01}, "Camera Position":{to:null, note:"o Genesys nao tem camera no shatter"}}, note:"Shape (Triangles/Rectangles) foi ADICIONADO ao ae-shatter nesta versao; as 10 formas do AE caem em triangulos (0) por enquanto — retangulos (1) so via BCC 3D Image Shatter."}
'''

# ------------------------------------------------------- helpers (V15)
def _def_span(s, did):
    """(inicio, fim) do objeto JSON do def id=did em gpu-data.js.

    Varredura com consciencia de string JSON (as chaves dos frags GLSL nao
    contam): dentro de "..." os caracteres sao ignorados, com \" e \\.
    """
    needle = '{"id":"%s",' % did
    i = s.find(needle)
    assert i >= 0, "def não achado: " + did
    assert s.find(needle, i + 1) < 0, "def duplicado: " + did
    d = 0
    j = i
    instr = False
    esc = False
    while True:
        c = s[j]
        if instr:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                instr = False
        else:
            if c == '"':
                instr = True
            elif c == "{":
                d += 1
            elif c == "}":
                d -= 1
                if d == 0:
                    break
        j += 1
    return i, j + 1


def _replace_def(s, did, fn):
    """Aplica fn(def_dict) no def did e re-serializa SO aquele span.

    O resto do arquivo nao e tocado (a re-serializacao do arquivo inteiro
    mudaria a formatacao de floats dos outros 1221 defs).
    """
    i, j = _def_span(s, did)
    obj = json.loads(s[i:j])
    fn(obj)
    return s[:i] + json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + s[j:]


def _add_param(obj, p, after=None):
    ids = [q["id"] for q in obj["params"]]
    assert p["id"] not in ids, "param já existe: " + p["id"]
    if after is None:
        obj["params"].append(p)
    else:
        obj["params"].insert(ids.index(after) + 1, p)


def _set_frag(obj, frag):
    assert "frag" in obj, "def sem frag"
    obj["frag"] = frag


# ------------------------------------------- frags editados (item 14)
# Cada frag e o frag ORIGINAL do arquivo pos-V14 com a edicao documentada.
# Com os valores padrao dos novos parametros, o resultado e byte-identico
# ao original (modo 0 / mix 0 / quality Low / streak 1 / etc.).

FRAG_RADIAL_ZOOM = r"""#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acResolution, acTexelSize, acTamanhoDaTela, acTamanhoDaCamada;
uniform float acTime, acAspect, acProporcaoDoNode, acEscalaDePixel, acFrameDuration, acProgress;
uniform sampler2D inputImg;
uniform vec2 center;
uniform float amount;
uniform int samples;
uniform int zoom;

void main() {
    vec2 uv = acScreenNorm;
    vec2 d = uv - center;

    int N = max(int(samples), 2);
    vec4 acc = (zoom == 2) ? vec4(1e4) : vec4(0.0);
    for (int i = 0; i < 48; i++) {
        if (i >= N) break;
        float t = float(i) / float(N - 1);
        float s = mix(1.0, 1.0 - amount, t);
        vec4 smp = texture(inputImg, center + d * s);
        if (zoom == 1) acc = max(acc, smp);
        else if (zoom == 2) acc = min(acc, smp);
        else acc += smp;
    }
    fragColor = (zoom == 0) ? acc / float(N) : acc;
}
"""

FRAG_FILM_GRAIN = r"""#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acResolution, acTexelSize, acTamanhoDaTela, acTamanhoDaCamada;
uniform float acTime, acAspect, acProporcaoDoNode, acEscalaDePixel, acFrameDuration, acProgress;
uniform sampler2D inputImg;
uniform float amount;
uniform float size;
uniform float speed;
uniform bool colored;
uniform float shadowBias;
uniform float softness;




float hash(vec2 p) {
    return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453);
}

void main() {
    vec4 color = texture(inputImg, acScreenNorm);

    
    
    float frame = floor(acTime * speed);
    vec2 cell = floor(acScreenNorm * acResolution / max(size, 0.5));
    vec2 cell2 = floor(acScreenNorm * acResolution / max(size * 2.0, 0.5));

    vec3 noise;
    if (colored) {
        noise = vec3(
            hash(cell + frame),
            hash(cell + frame + 37.0),
            hash(cell + frame + 91.0)
        );
    } else {
        noise = vec3(hash(cell + frame));
    }
    vec3 noiseSoft;
    if (colored) {
        noiseSoft = vec3(
            hash(cell2 + frame),
            hash(cell2 + frame + 37.0),
            hash(cell2 + frame + 91.0)
        );
    } else {
        noiseSoft = vec3(hash(cell2 + frame));
    }
    noise = mix(noise, noiseSoft, clamp(softness, 0.0, 1.0));
    noise = noise * 2.0 - 1.0;

    
    
    float luma = dot(color.rgb, vec3(0.299, 0.587, 0.114));
    float weight = mix(1.0, 1.0 - luma, shadowBias);

    fragColor = vec4(clamp(color.rgb + noise * amount * weight, 0.0, 1.0), color.a);
}

    """

FRAG_SMEAR = r"""#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform float acAspect;
uniform vec2 acResolution;
uniform sampler2D inputImg;
uniform float comprimento;
uniform float angle;
uniform int samples;
uniform float falloff;
uniform int mode;
uniform vec2 fromPoint;
uniform vec2 toPoint;
uniform float radius;
vec2 acTela(vec2 p){return p;}
vec4 texture2DCv(sampler2D s,vec2 p){vec4 c=texture(s,p); return c;}
float gmLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}
float gmHash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float gmNoise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(gmHash(i),gmHash(i+vec2(1,0)),f.x),mix(gmHash(i+vec2(0,1)),gmHash(i+vec2(1)),f.x),f.y);}
float gmFbm(vec2 p){float f=0.,a=.5;for(int i=0;i<5;i++){f+=a*gmNoise(p);p=p*2.03+17.1;a*=.5;}return f;}

const float PI = 3.14159265;
void main() {
    vec4 o = texture(inputImg, acScreenNorm);
    float len = comprimento;
    float a = angle * PI / 180.0;
    vec2 d = vec2(cos(a), sin(a));
    d.x /= max(acAspect, 1e-4);
    float mask = 1.0;
    if (mode == 1) {
        vec2 seg = (toPoint - fromPoint) * vec2(acAspect, 1.0);
        float segLen = length(seg);
        if (segLen <= 0.0001) { fragColor = o; return; }
        vec2 dirA = seg / segLen;
        d = dirA / vec2(acAspect, 1.0);
        len = segLen;
        vec2 rel = (acScreenNorm - fromPoint) * vec2(acAspect, 1.0);
        float along = clamp(dot(rel, dirA), 0.0, segLen);
        vec2 closest = fromPoint + (dirA * along) / vec2(acAspect, 1.0);
        float distPx = length((acScreenNorm - closest) * vec2(acAspect, 1.0)) * acResolution.y;
        float rPx = max(radius, 0.5);
        mask = 1.0 - smoothstep(rPx * 0.5, rPx, distPx);
        if (mask <= 0.0) { fragColor = o; return; }
    }
    if (len <= 0.0) { fragColor = o; return; }
    int n = clamp(int(samples), 4, 48);
    vec4 soma = vec4(0.0);
    float peso = 0.0;
    for (int i = 0; i <= 48; i++) {
        if (i > n) break;
        float t = float(i) / float(n);
        float w = pow(1.0 - t, falloff);
        vec2 uv = acScreenNorm - d * len * t;
        soma += texture(inputImg, uv) * w;
        peso += w;
    }
    fragColor = mix(o, soma / max(peso, 1e-4), mask);
}
    """

FRAG_LENS = r"""#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acResolution, acTexelSize, acTamanhoDaTela, acTamanhoDaCamada;
uniform float acTime, acAspect, acProporcaoDoNode, acEscalaDePixel, acFrameDuration, acProgress;
uniform sampler2D inputImg;
uniform float strength;
uniform float fine;
uniform float zoom;
uniform vec4 edgeColor;
uniform vec2 center;
uniform float convergence;
uniform float size;


void main() {
    vec2 offset = (acScreenNorm - center) * vec2(acAspect, 1.0) / max(zoom, 0.01);
    float radius2 = dot(offset, offset);

    float gain = strength * convergence / 100.0;
    vec2 warped = offset * (1.0 + gain * radius2 + fine * radius2 * radius2);
    warped /= vec2(acAspect, 1.0);
    vec2 sampleUv = warped + center;

    
    
    if (sampleUv.x < 0.0 || sampleUv.x > 1.0 || sampleUv.y < 0.0 || sampleUv.y > 1.0) {
        fragColor = edgeColor;
        return;
    }

    float distC = length((acScreenNorm - center) * vec2(acAspect, 1.0));
    float m = 1.0 - smoothstep(size, size * 1.5, distC);
    fragColor = mix(texture(inputImg, acScreenNorm), texture(inputImg, sampleUv), m);
}

    """

FRAG_SHINE = r"""#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform int acPass;
uniform sampler2D inputImg;
uniform sampler2D preBuf;
uniform sampler2D raysBuf;
uniform vec2 center;
uniform float rayLength;
uniform float boostLight;
uniform float threshold;
uniform float thresholdSoft;
uniform int colorize;
uniform vec4 highlightsColor;
uniform vec4 midtonesColor;
uniform vec4 shadowsColor;
uniform int transferMode;
uniform float intensity;
uniform int burst;
uniform bool haloAlpha;
uniform bool setColor;
uniform vec4 burstColor;
vec2 acTela(vec2 p){return p;}
vec4 texture2DCv(sampler2D s,vec2 p){vec4 c=texture(s,p); return c;}
float gmLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}
float gmHash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float gmNoise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(gmHash(i),gmHash(i+vec2(1,0)),f.x),mix(gmHash(i+vec2(0,1)),gmHash(i+vec2(1)),f.x),f.y);}
float gmFbm(vec2 p){float f=0.,a=.5;for(int i=0;i<5;i++){f+=a*gmNoise(p);p=p*2.03+17.1;a*=.5;}return f;}


const int AMOSTRAS = 96;

float luma(vec3 c) {
    return dot(c, vec3(0.299, 0.587, 0.114));
}

float ruido(vec2 p) {
    return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453);
}

void main() {
    
    if (acPass == 0) {
        vec4 s = texture(inputImg, acScreenNorm);
        float t = threshold / 100.0;
        float suave = max(thresholdSoft / 100.0, 0.01);
        float k = smoothstep(t, min(t + suave, 1.0), luma(s.rgb));
        fragColor = vec4(s.rgb * k * s.a, 1.0);
        return;
    }

    
    
    
    if (acPass == 1) {
        vec2 ate = center - acScreenNorm;
        float comp = clamp(rayLength / 10.0, 0.0, 1.0);
        float jitter = ruido(acScreenNorm * 1000.0);
        vec3 soma = vec3(0.0);
        float pesos = 0.0;
        for (int i = 0; i < AMOSTRAS; i++) {
            float t = (float(i) + jitter) / float(AMOSTRAS);
            float w = (1.0 - t) * (1.0 - t);
            vec2 uv = acScreenNorm + ate * (t * comp);
            pesos += w;
            if (uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0) continue;
            soma += texture(preBuf, uv).rgb * w;
        }
        fragColor = vec4(soma / max(pesos, 0.0001), 1.0);
        return;
    }

    
    vec4 original = texture(inputImg, acScreenNorm);
    vec3 raios = texture(raysBuf, acScreenNorm).rgb * (boostLight / 10.0) * 2.0 * intensity;

    if (burst == 1) {
        float dc = length(acScreenNorm - center);
        raios *= clamp(1.0 - dc, 0.0, 1.0);
    } else if (burst == 2) {
        float dc = length(acScreenNorm - center);
        raios *= exp(-dc * dc * 3.0);
    }

    if (colorize > 0) {
        float l = clamp(luma(raios), 0.0, 1.0);
        vec3 cor;
        if (colorize == 1) {
            cor = highlightsColor.rgb;
        } else {
            cor = l < 0.5
                ? mix(shadowsColor.rgb, midtonesColor.rgb, l * 2.0)
                : mix(midtonesColor.rgb, highlightsColor.rgb, (l - 0.5) * 2.0);
        }
        raios = cor * luma(raios);
    }

    if (setColor) {
        raios = burstColor.rgb * luma(raios);
    }

    vec3 o = original.rgb;
    vec3 resultado;
    if (transferMode == 1) {
        resultado = 1.0 - (1.0 - o) * (1.0 - clamp(raios, 0.0, 1.0));   
    } else if (transferMode == 2) {
        resultado = max(o, raios);                                      
    } else if (transferMode == 3) {
        resultado = raios;                                              
    } else {
        resultado = o + raios;                                          
    }

    
    float alfa = haloAlpha ? max(original.a, clamp(luma(raios), 0.0, 1.0)) : original.a;
    fragColor = vec4(clamp(resultado, 0.0, 1.0), alfa);
}

    """

FRAG_CHROMA_DISP = r"""#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acResolution;
uniform float acTime;
uniform sampler2D inputImg;
uniform float amount;
uniform float angle;
uniform float speed;
uniform float mixWithOriginal;
vec2 acTela(vec2 p){return p;}
vec4 texture2DCv(sampler2D s,vec2 p){vec4 c=texture(s,p); return c;}
float gmLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}
float gmHash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float gmNoise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(gmHash(i),gmHash(i+vec2(1,0)),f.x),mix(gmHash(i+vec2(0,1)),gmHash(i+vec2(1)),f.x),f.y);}
float gmFbm(vec2 p){float f=0.,a=.5;for(int i=0;i<5;i++){f+=a*gmNoise(p);p=p*2.03+17.1;a*=.5;}return f;}

const vec3 LUMA = vec3(0.2126, 0.7152, 0.0722);

void main() {
    vec2 uv = acScreenNorm;
    float a = radians(angle) + acTime * speed;
    vec2 dir = vec2(cos(a), sin(a)) * vec2(acResolution.y / acResolution.x, 1.0);
    vec4 orig = texture(inputImg, uv);
    float l = dot(orig.rgb, LUMA);
    vec2 d = dir * (l - 0.5) * amount * 2.0;
    float r = texture(inputImg, clamp(uv + d, 0.0, 1.0)).r;
    float g = orig.g;
    float b = texture(inputImg, clamp(uv - d, 0.0, 1.0)).b;
    vec4 shifted = vec4(r, g, b, orig.a);
    fragColor = mix(shifted, orig, clamp(mixWithOriginal, 0.0, 100.0) / 100.0);
}
    """

FRAG_RIPPLE = r"""#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acResolution, acTexelSize, acTamanhoDaTela, acTamanhoDaCamada;
uniform float acTime, acAspect, acProporcaoDoNode, acEscalaDePixel, acFrameDuration, acProgress;
uniform sampler2D inputImg;
uniform vec2 center;
uniform float amplitude;
uniform float frequency;
uniform float speed;
uniform float radius;
uniform float phase;
uniform float waveWidth;
uniform float insideRadius;


const float TAU = 6.28318530718;

void main() {
    vec2 offset = (acScreenNorm - center) * vec2(acAspect, 1.0);
    float dist = length(offset);

    float freq = waveWidth > 0.0 ? 6.2831853 * acResolution.y / max(waveWidth, 1.0) : frequency;
    float wave = sin(dist * freq - acTime * speed * TAU + radians(phase)) * amplitude * 0.004;
    float falloff = 1.0 - smoothstep(0.0, max(radius, 0.001), dist);
    float inner = insideRadius > 0.0 ? smoothstep(insideRadius, insideRadius + 0.05, dist) : 1.0;
    wave *= inner;

    
    
    vec2 direction = dist > 0.0001 ? offset / dist : vec2(0.0);
    vec2 shift = direction * wave * falloff;
    shift /= vec2(acAspect, 1.0);

    fragColor = texture(inputImg, clamp(acScreenNorm + shift, 0.0, 1.0));
}

    """

FRAG_LIGHT_LEAK = r"""#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform float acTime;
uniform float acAspect;
uniform sampler2D inputImg;
uniform vec2 sourceAt;
uniform vec4 leakColor;
uniform float intensity;
uniform float spread;
uniform float breathe;
uniform float speed;
uniform int seed;
uniform float mixAmount;
vec2 acTela(vec2 p){return p;}
vec4 texture2DCv(sampler2D s,vec2 p){vec4 c=texture(s,p); return c;}
float gmLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}
float gmHash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float gmNoise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(gmHash(i),gmHash(i+vec2(1,0)),f.x),mix(gmHash(i+vec2(0,1)),gmHash(i+vec2(1)),f.x),f.y);}
float gmFbm(vec2 p){float f=0.,a=.5;for(int i=0;i<5;i++){f+=a*gmNoise(p);p=p*2.03+17.1;a*=.5;}return f;}


float hash1(float x) {
    return fract(sin(x * 127.1 + float(seed) * 13.7) * 43758.5453);
}


float ruido1(float x) {
    float i = floor(x);
    float f = fract(x);
    float s = f * f * (3.0 - 2.0 * f);
    return mix(hash1(i), hash1(i + 1.0), s);
}

void main() {
    vec4 original = texture(inputImg, acScreenNorm);

    
    float t = acTime * speed;
    vec2 andanca = vec2(ruido1(t * 0.37 + 1.3) - 0.5, ruido1(t * 0.41 + 7.7) - 0.5);
    vec2 fonte = sourceAt + andanca * 0.08;
    fonte = vec2(fonte.x * acAspect, fonte.y);

    vec2 p = vec2(acScreenNorm.x * acAspect, acScreenNorm.y);
    float d = length(p - fonte);

    
    float gradiente = exp(-d / max(spread, 1e-4));

    
    float pulsacao = mix(1.0, 0.5 + 0.5 * ruido1(t * 0.9 + 2.7), breathe);

    float forca = gradiente * intensity * pulsacao * leakColor.a;

    vec3 luz = leakColor.rgb * forca;

    
    vec3 cor = 1.0 - (1.0 - original.rgb) * (1.0 - luz);
    cor = mix(original.rgb, cor, clamp(forca, 0.0, 1.0));
    cor = mix(cor, original.rgb, clamp(mixAmount, 0.0, 100.0) / 100.0);

    fragColor = vec4(cor, original.a);
}

    """

FRAG_VHS = r"""#version 300 es
precision highp float;
precision highp int;
in vec2 acScreenNorm;
out vec4 fragColor;
uniform vec2 acResolution;
uniform float acTime;
uniform sampler2D inputImg;
uniform float chroma;
uniform float scanline;
uniform float noise;
uniform float wobble;
uniform float tracking;
vec2 acTela(vec2 p){return p;}
vec4 texture2DCv(sampler2D s,vec2 p){vec4 c=texture(s,p); return c;}
float gmLum(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}
float gmHash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float gmNoise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(gmHash(i),gmHash(i+vec2(1,0)),f.x),mix(gmHash(i+vec2(0,1)),gmHash(i+vec2(1)),f.x),f.y);}
float gmFbm(vec2 p){float f=0.,a=.5;for(int i=0;i<5;i++){f+=a*gmNoise(p);p=p*2.03+17.1;a*=.5;}return f;}


float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }

void main() {
    float tr = tracking;
    float jump = 0.0;
    if (tr > 0.0) {
        float slot = floor(acTime * 2.0);
        float h1 = fract(sin(slot * 127.1 + 311.7) * 43758.5453);
        float h2 = fract(sin(slot * 269.5 + 183.3) * 43758.5453);
        jump = step(1.0 - tr * 0.15, h1) * (h2 - 0.5) * 0.08;
    }
    vec2 uv = acScreenNorm + vec2(0.0, jump);
    uv.x += sin(uv.y * 100.0 + acTime * 2.0) * wobble;

    vec4 col;
    col.r = texture(inputImg, uv + vec2(chroma, 0.0)).r;
    col.g = texture(inputImg, uv).g;
    col.b = texture(inputImg, uv - vec2(chroma, 0.0)).b;
    col.a = texture(inputImg, uv).a;

    float scan = sin(uv.y * acResolution.y * 1.5) * 0.5 + 0.5;
    col.rgb *= mix(1.0, scan, scanline);

    float n = (hash(uv * acResolution + acTime) - 0.5) * noise;
    col.rgb += n;

    fragColor = col;
}

    """

# --------------------------------------- render-core: especiais de tempo
# Reusam teGet/teStore (historico: ate 30 frames / 3 s / 24 MB por efeito).
# Limitacao arquitetural: so quadros PASSADOS existem no historico — nada
# de futuro. CC Wide Time Forward Steps e Time Displacement para o futuro
# nao tem como existir neste motor (ver GENESYS_V15.md).
RC_TIME_FUNCS = r"""
// ---- V15: especiais de tempo (CC Wide Time, Time Displacement, CC Force Motion Blur) ----
function teWideTime(src,q,p,t,x,layer){
    let state=teGet(x,src,t);
    let fps=window.projectFPS||30;
    teStore(state,src,t,Math.floor(t*fps+.0001));
    let n=Math.min(25,Math.max(0,Math.round(p.backwardSteps||0)));
    let frames=[];
    for(let i=n;i>=1;i--){
        let target=t-i/fps,best=null;
        for(let f of state.frames){if(f.t<=target+.015&&(!best||f.t>best.t))best=f}
        if(best&&Math.abs(best.t-target)<=Math.max(.08,1.5/fps))frames.push(best.canvas);
    }
    let total=frames.length+1;
    q.globalCompositeOperation='lighter';
    q.globalAlpha=1/total;
    for(let c of frames)q.drawImage(c,0,0);
    q.drawImage(src,0,0);
    q.globalAlpha=1;
    q.globalCompositeOperation='source-over';
}
const teDispCache=new WeakMap();
function teTimeDisp(src,q,p,t,x,layer){
    let state=teGet(x,src,t);
    let fps=window.projectFPS||30;
    teStore(state,src,t,Math.floor(t*fps+.0001));
    let w=src.width,h=src.height,maxD=Math.max(0,p.maxDisplacement||0);
    if(maxD<=0||!state.frames.length){q.drawImage(src,0,0);return}
    let scale=Math.min(1,384/Math.max(w,h));
    let dw=Math.max(1,Math.round(w*scale)),dh=Math.max(1,Math.round(h*scale));
    let small=seCanvas(dw,dh);
    small.getContext('2d').drawImage(src,0,0,dw,dh);
    let data=small.getContext('2d').getImageData(0,0,dw,dh).data;
    let res=Math.max(1,Math.round(p.timeResolution||30));
    let K=Math.max(1,Math.min(12,Math.round(maxD*res)));
    let mask=seCanvas(dw,dh),mctx=mask.getContext('2d');
    let tmp=seCanvas(dw,dh),tctx=tmp.getContext('2d');
    let mdata=mctx.createImageData(dw,dh);
    for(let b=0;b<K;b++){
        let target=t-(b+0.5)*maxD/K,best=null;
        for(let f of state.frames){if(f.t<=target+.015&&(!best||f.t>best.t))best=f}
        if(!best)best=state.frames[0];
        let lo=b/K,hi=(b+1)/K;
        for(let i=0;i<dw*dh;i++){
            let l=(data[i*4]*0.2126+data[i*4+1]*0.7152+data[i*4+2]*0.0722)/255;
            let on=((l>=lo&&l<hi)||(b===K-1&&l>=lo))?255:0;
            mdata.data[i*4]=255;mdata.data[i*4+1]=255;mdata.data[i*4+2]=255;mdata.data[i*4+3]=on;
        }
        mctx.putImageData(mdata,0,0);
        let down=teDispCache.get(best);
        if(!down){down=seCanvas(dw,dh);down.getContext('2d').drawImage(best.canvas,0,0,dw,dh);teDispCache.set(best,down)}
        tctx.globalCompositeOperation='source-over';tctx.globalAlpha=1;
        tctx.clearRect(0,0,dw,dh);tctx.drawImage(down,0,0);
        tctx.globalCompositeOperation='destination-in';tctx.drawImage(mask,0,0);
        q.drawImage(tmp,0,0,w,h);
    }
}
function teForceMotionBlur(src,q,p,t,x,layer){
    let state=teGet(x,src,t);
    let fps=window.projectFPS||30;
    teStore(state,src,t,Math.floor(t*fps+.0001));
    let samples=Math.max(2,Math.min(25,Math.round(p.motionBlurSamples||16)));
    let span=Math.max(0,p.shutterAngle||0)/360;
    let frames=[];
    for(let i=0;i<samples;i++){
        let target=t-(span/2)*(samples>1?1-i/(samples-1):0),best=null;
        for(let f of state.frames){if(f.t<=target+.015&&(!best||f.t>best.t))best=f}
        if(best&&Math.abs(best.t-target)<=Math.max(.08,1.5/fps)&&!frames.includes(best.canvas))frames.push(best.canvas);
    }
    if(!frames.length){q.drawImage(src,0,0);return}
    q.globalAlpha=1/frames.length;
    for(let c of frames)q.drawImage(c,0,0);
    q.globalAlpha=1;
}
"""

RC_WRAPPER_OLD = "const tePriorRun=seRun;seRun=function(src,x,out,time,layer){let d=gpuById.get(x.id);if(!['echo','posterize','timecode'].includes(d?.special))return tePriorRun(src,x,out,time,layer);let p=Object.fromEntries(d.params.map(z=>[z.id,gpuValue(x,z)]));out.width=src.width;out.height=src.height;teDraw(src,out.getContext('2d'),p,Math.max(0,time-(layer?.start||0)/(window.projectFPS||30)),d.special,x,layer);return true};"
RC_WRAPPER_NEW = RC_TIME_FUNCS + "const tePriorRun=seRun;seRun=function(src,x,out,time,layer){let d=gpuById.get(x.id);if(!d?.special)return tePriorRun(src,x,out,time,layer);let p=Object.fromEntries(d.params.map(z=>[z.id,gpuValue(x,z)])),tt=Math.max(0,time-(layer?.start||0)/(window.projectFPS||30));out.width=src.width;out.height=src.height;if(['echo','posterize','timecode'].includes(d.special)){teDraw(src,out.getContext('2d'),p,tt,d.special,x,layer);return true}if(d.special==='widetime'){teWideTime(src,out.getContext('2d'),p,tt,x,layer);return true}if(d.special==='timedisp'){teTimeDisp(src,out.getContext('2d'),p,tt,x,layer);return true}if(d.special==='forcemotionblur'){teForceMotionBlur(src,out.getContext('2d'),p,tt,x,layer);return true}return tePriorRun(src,x,out,time,layer)};"

RC_SHATTER_OLD = "else{let [fx,fy]=sePoint(p.center,w,h),u=seClamp(p.progress),power=p.strength,ang=Math.atan2(y-fy,x-fx);for(let tri=0;tri<2;tri++){let k=idx*2+tri,noise=seRand(k,0,p.seed),r=seRand(k,1,p.seed)*2-1,v=power*(.5+noise)*Math.min(w,h)*u;cards.push({i,j,x:x+Math.cos(ang+r*.65)*v,y:y+Math.sin(ang+r*.65)*v+p.gravity*h*u*u*.5,sx:Math.cos(r*u*2.6),sy:Math.cos(noise*u*2),r:r*u*p.spin,z:noise*u,alpha:1-u*p.fade,tri})}}"
RC_SHATTER_NEW = "else{let [fx,fy]=sePoint(p.center,w,h),u=seClamp(p.progress),power=p.strength,ang=Math.atan2(y-fy,x-fx),rect=p.shape===1;for(let tri=0;tri<(rect?1:2);tri++){let k=idx*2+tri,noise=seRand(k,0,p.seed),r=seRand(k,1,p.seed)*2-1,v=power*(.5+noise)*Math.min(w,h)*u;cards.push({i,j,x:x+Math.cos(ang+r*.65)*v,y:y+Math.sin(ang+r*.65)*v+p.gravity*h*u*u*.5,sx:Math.cos(r*u*2.6),sy:Math.cos(noise*u*2),r:r*u*p.spin,z:noise*u,alpha:1-u*p.fade,tri:rect?-1:tri})}}"

RC_FLARE_OLD = "q.save();q.translate(x,y);q.rotate(p.rotation*Math.PI/180);let g=q.createLinearGradient(-s,0,s,0);g.addColorStop(0,seColor(p.color,0));g.addColorStop(.5,seColor(p.color,alpha*.85));g.addColorStop(1,seColor(p.color,0));q.fillStyle=g;q.fillRect(-s,-Math.max(.5,s*.014),2*s,Math.max(1,s*.028));q.restore();"
RC_FLARE_NEW = "q.save();q.translate(x,y);q.rotate(p.rotation*Math.PI/180);let st=p.streak??1,g=q.createLinearGradient(-s,0,s,0);g.addColorStop(0,seColor(p.color,0));g.addColorStop(.5,seColor(p.color,alpha*.85*Math.min(st,1)));g.addColorStop(1,seColor(p.color,0));q.fillStyle=g;q.fillRect(-s*st,-Math.max(.5,s*.014),2*s*st,Math.max(1,s*.028));q.restore();"

RC_QUALITY_OLD = "else if(['mesh','liquify'].includes(d.special)){let scale=Math.min(1,384/Math.max(src.width,src.height));"
RC_QUALITY_NEW = "else if(['mesh','liquify'].includes(d.special)){let cap=p.quality===1?768:384,scale=Math.min(1,cap/Math.max(src.width,src.height));"


# ------------------------------------------------------- item 14 (defs)
def _e_radial_zoom(o):
    _add_param(o, _p("zoom", "selector", "int", 0, "Zoom", "0", "2", "1", None,
                    "Standard|Brightest|Darkest"))
    _set_frag(o, FRAG_RADIAL_ZOOM)


def _e_film_grain(o):
    _add_param(o, _p("softness", "slider", "float", 0, "Softness", "0", "1", "0.01"),
               after="size")
    _set_frag(o, FRAG_FILM_GRAIN)


def _e_smear(o):
    _add_param(o, _p("mode", "selector", "int", 0, "Modo", "0", "1", "1", None,
                    "Direção|Pontos"))
    _add_param(o, _p("fromPoint", "point", "vec2", [0.3, 0.5], "De", "0", "1", "0.01"))
    _add_param(o, _p("toPoint", "point", "vec2", [0.7, 0.5], "Para", "0", "1", "0.01"))
    _add_param(o, _p("radius", "slider", "float", 20, "Radius", "0", "200", "1"))
    _set_frag(o, FRAG_SMEAR)


def _e_lens(o):
    _add_param(o, _p("center", "point", "vec2", [0.5, 0.5], "Centro", "0", "1", "0.01"))
    _add_param(o, _p("convergence", "slider", "float", 100, "Convergence", "0", "200", "1"))
    _add_param(o, _p("size", "slider", "float", 1, "Size", "0", "1", "0.01"))
    _set_frag(o, FRAG_LENS)


def _e_shine(o):
    _add_param(o, _p("intensity", "slider", "float", 1, "Intensity", "0", "5", "0.1"))
    _add_param(o, _p("burst", "selector", "int", 0, "Burst", "0", "2", "1", None,
                    "Straight|Fade|Center"))
    _add_param(o, _p("haloAlpha", "switch", "bool", True, "Halo Alpha", "0", "1", "1"))
    _add_param(o, _p("setColor", "switch", "bool", False, "Set Color", "0", "1", "1"))
    _add_param(o, _p("burstColor", "color", "vec4", [1, 1, 1, 1], "Color", "0", "1", "0.01"))
    _set_frag(o, FRAG_SHINE)


def _e_chroma_disp(o):
    _add_param(o, _p("mixWithOriginal", "slider", "float", 0, "Mix With Original",
                    "0", "100", "1"))
    _set_frag(o, FRAG_CHROMA_DISP)


def _e_ripple(o):
    _add_param(o, _p("phase", "slider", "float", 0, "Phase", "0", "360", "1"))
    _add_param(o, _p("waveWidth", "slider", "float", 0, "Wave Width", "0", "200", "1"))
    _add_param(o, _p("insideRadius", "slider", "float", 0, "Inside Radius", "0", "1", "0.01"))
    _set_frag(o, FRAG_RIPPLE)


def _e_shatter(o):
    _add_param(o, _p("shape", "selector", "int", 0, "Shape", "0", "1", "1", None,
                    "Triangles|Rectangles"))


def _e_flares(o):
    _add_param(o, _p("streak", "slider", "float", 1, "Streak", "0", "2", "0.01"))


def _e_denoise(o):
    _add_param(o, _p("passes", "spinner", "int", 1, "Passes", "1", "4", "1"))
    o["iterations"] = "passes"


def _e_light_leak(o):
    _add_param(o, _p("mixAmount", "slider", "float", 0, "Mix With Original", "0", "100", "1"))
    _set_frag(o, FRAG_LIGHT_LEAK)


def _e_vhs(o):
    _add_param(o, _p("tracking", "slider", "float", 0, "Tracking", "0", "10", "0.1"))
    _set_frag(o, FRAG_VHS)


def _e_mesh(o):
    _add_param(o, _p("quality", "selector", "int", 0, "Qualidade", "0", "1", "1", None,
                    "Low|High"))


def _e_liquify(o):
    _add_param(o, _p("quality", "selector", "int", 0, "Qualidade", "0", "1", "1", None,
                    "Low|High"))


ITEM14_EDITS = [
    ("nv-um-radial-zoom-blur", _e_radial_zoom),
    ("film-grain", _e_film_grain),
    ("nv-blurrr-smear", _e_smear),
    ("lens-distortion", _e_lens),
    ("tc-shine", _e_shine),
    ("uni-chromatic-displacement", _e_chroma_disp),
    ("ripple", _e_ripple),
    ("ae-shatter", _e_shatter),
    ("ae-optical-flares", _e_flares),
    ("um-denoise-sharpen", _e_denoise),
    ("light-leak", _e_light_leak),
    ("capcut-vhs", _e_vhs),
    ("ae-mesh-warp", _e_mesh),
    ("ae-liquify", _e_liquify),
]


# ------------------------------------------------------------------ main
def main():
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("source")
    gpu_p = root / "ui/gpu-data.js"
    cat_p = root / "ui/effects-data.js"
    ae_p = root / "ui/ae-data.js"
    rc_p = root / "ui/genesys-render-core.js"

    g = gpu_p.read_text(encoding="utf-8")
    c = cat_p.read_text(encoding="utf-8")
    r = rc_p.read_text(encoding="utf-8")

    # ---- guardas: falhar se a V15 ja foi aplicada ----
    assert '"ae-fractal-noise"' not in g, "V15 já aplicada em gpu-data.js"
    assert '"bilateral-blur"' not in g, "V15 já aplicada em gpu-data.js"
    assert '"bilateral-blur"' not in c, "V15 já aplicada em effects-data.js"
    assert "teWideTime" not in r, "V15 já aplicada em genesys-render-core.js"
    # ---- guardas: falhar se a arvore nao e pos-V14 ----
    assert '"ae-curves"' in g, "árvore não é pós-V14 (falta ae-curves em gpu-data.js)"
    assert '"ae-curves"' in c, "árvore não é pós-V14 (falta ae-curves em effects-data.js)"
    assert "gpuCubeParse" in r, "árvore não é pós-V14 (falta gpuCubeParse no render-core)"
    assert ae_p.exists(), "árvore não é pós-V14 (falta ui/ae-data.js, criado na V14)"
    a = ae_p.read_text(encoding="utf-8")
    assert '"ADBE Fractal Noise"' not in a, "V15 já aplicada em ae-data.js"
    assert '"CC Sphere"' in a, "árvore não é pós-V14 (falta CC Sphere em ae-data.js)"
    # os 7 ids sem impl. tem que existir no catalogo (a V15 da a eles a gpuDefinition)
    for did in ("ae-fractal-noise", "cc-plastic", "cc-glass", "cc-ball-action",
                "cc-burn-film", "cc-wide-time", "cc-force-motion-blur"):
        assert ('"id":"%s"' % did) in c, "catálogo sem o id esperado: " + did
        assert ('"id":"%s"' % did) not in g, "def inesperado já existe: " + did

    # ---- gpu-data.js: 19 novas definicoes ----
    v15_defs = OWN_DEFS + [AE_FRACTAL_NOISE_DEF, CC_PLASTIC_DEF, CC_GLASS_DEF,
                           CC_BURN_FILM_DEF]
    assert len(v15_defs) == 19, len(v15_defs)
    new_defs = ",".join(json.dumps(d, ensure_ascii=False, separators=(",", ":"))
                        for d in v15_defs)
    g = rep(g, 'c.a);\\n}\\n"}];', 'c.a);\\n}\\n"},' + new_defs + '];')

    # ---- gpu-data.js: item 14 (14 defs editados, sem re-serializar o resto) ----
    for did, fn in ITEM14_EDITS:
        g = _replace_def(g, did, fn)

    # ---- effects-data.js: 12 novas entradas no catalogo ----
    new_cat = ",".join(json.dumps(d, ensure_ascii=False, separators=(",", ":"))
                       for d in V15_CATALOG)
    c = rep(c, '"multi":false}];', '"multi":false},' + new_cat + '];')

    # ---- ae-data.js: 40 entradas novas ----
    a = rep(a, '  "CC Sphere": {id:"sphere", params:{Radius:{to:"radius", scale:0.01}, "Center of Sphere":{to:"center"}}, note:"Luz/sombra/fov do Genesys nao tem equivalente direto no CC Sphere — ficam no padrao."}\n};',
            '  "CC Sphere": {id:"sphere", params:{Radius:{to:"radius", scale:0.01}, "Center of Sphere":{to:"center"}}, note:"Luz/sombra/fov do Genesys nao tem equivalente direto no CC Sphere — ficam no padrao."}' + AE_ADD_JS + '\n};')

    # ---- genesys-render-core.js: shatter shape + flares streak + warp quality + tempo ----
    r = rep(r, RC_SHATTER_OLD, RC_SHATTER_NEW)
    r = rep(r, RC_FLARE_OLD, RC_FLARE_NEW)
    r = rep(r, RC_QUALITY_OLD, RC_QUALITY_NEW)
    r = rep(r, RC_WRAPPER_OLD, RC_WRAPPER_NEW)

    gpu_p.write_text(g, encoding="utf-8")
    cat_p.write_text(c, encoding="utf-8")
    ae_p.write_text(a, encoding="utf-8")
    rc_p.write_text(r, encoding="utf-8")
    print("Genesys V15 overlay applied: 19 defs, 12 catalogo, 40 ae-data, 14 defs editados, 4 patches no render-core")


if __name__ == "__main__":
    main()
