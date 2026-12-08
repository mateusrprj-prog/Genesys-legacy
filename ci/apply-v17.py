#!/usr/bin/env python3
"""Genesys V17 — "Importador .aep + genesys-export.jsx" (overlay sobre V16).

Aplica sobre a arvore pos-V16 (HEAD e06f8ad9 + V14/V15/V16 locais):
  - ui/ae-aep.js (NOVO): parser RIFX de .aep (subconjunto "AEP-SYN-1") +
    parser do JSON do genesys-export.jsx + construtor de projeto Genesys
    (comps, camadas, transformacao com keyframes, efeitos via ae-data.js,
    parenting, adjustment, relink). Reusa os helpers da V16 (ae-import.js),
    que fica byte-identico.
  - ui/engine-host.html: carrega ae-aep.js depois de ae-import.js.
  - ui/genesys-native-api.js: 3 RPCs novos (ae.importAep, ae.importAepJson,
    ae.relinkMedia) + relink em blocos via file.begin kind "relink" +
    helpers de cola com o motor (host do AeAep).
  - android/.../migration/NativeWorkspace.kt: seletor de arquivo
    (.aep/.zip/.json, OpenDocument) + descompactacao de .zip + relink de
    midia (OpenMultipleDocuments + upload em blocos) + dialogo de relink +
    entrada no menu + formatador do relatorio .aep.
  - genesys-export.jsx (NAO vai para o app; entregue junto no patch):
    script ExtendScript que roda no After Effects de desktop e exporta o
    projeto como JSON no formato que ae.importAepJson le.

Nao toca em ui/index.html, em ui/gpu-data.js, em ui/effects-data.js, em
ui/ae-data.js, em ui/genesys-render-core.js, em ui/ae-import.js nem em
.github/workflows/android.yml.
Uso: python3 ci/apply-v17.py source
"""
import sys
from pathlib import Path


def rep(s, a, b):
    """Substitui a por b em s; a tem que ocorrer EXATAMENTE 1 vez."""
    assert s.count(a) == 1, (a[:120], s.count(a))
    return s.replace(a, b, 1)


AE_AEP_JS = r"""/* Genesys V17 — importador .aep (parser RIFX local) + importador do JSON do
 * genesys-export.jsx + relink de midia.
 *
 * MODULO NOVO (nao reescreve o ae-import.js da V16): o parser .aep tem outro
 * modelo de documento (projetos/comps/camadas, nao um preset de efeito) e
 * REUSA os helpers da V16 (decodeText/parseValu/parseKeys, conversao de
 * valores/keyframes e importParsed) em vez de duplica-los. O ae-import.js da
 * V16 fica byte-identico.
 *
 * Formatos (documentados em GENESYS_V17.md):
 *  - .aep binario, subconjunto "AEP-SYN-1": RIFX big-endian (aceita RIFF
 *    little-endian), chunks fourcc + tamanho + corpo (pad ate 2). Chunks
 *    conhecidos: head (versao u32 + nº de comps u32), LIST comp (cnam =
 *    nome, cdim = largura u32 + altura u32 + fps num/den u32 + duracao em
 *    quadros u32, lyrs = LIST de layr, flst = LIST de fitm), layr (lnam,
 *    ltyp, inpt/oupt = in/out em quadros u32, srce = arquivo de origem,
 *    scol = cor do solido 4x f32, stxt/sfnt/sfsz = texto/fonte/tamanho,
 *    trns = LIST com a Transformacao (fnam "ADBE Transform Group" + pdnm
 *    Position/Scale/Rotation/Opacity/Anchor Point/X Rotation/Y Rotation +
 *    valu/keys/expr), efct = LIST de efeitos (fnam/pdnm/valu/keys/expr,
 *    MESMA codificacao do .ffx da V16), blnd = blending mode, prnt = nome
 *    da camada pai, mask = LIST (mnam, mmde, mpts = nº de vertices u32 +
 *    vertices f32 x/y)), fitm (ffnm, ffph, ffkd, fdur). Chunks
 *    desconhecidos sao REGISTRADOS no relatorio (para diagnostico com
 *    .aep reais no Poco) e ignorados — nunca travam a importacao.
 *    O vocabulario REAL do .aep (chunks de item/camada do AE) ainda nao foi
 *    validado contra amostras reais: este parser cobre o subconjunto
 *    documentado acima. Um .aep real pode trazer outros chunks — eles
 *    aparecem no relatorio como desconhecidos.
 *  - JSON do genesys-export.jsx (formato "genesys-aep-json", versao 1):
 *    comps, camadas (tipo, nome, in/out em quadros, transform + keyframes,
 *    efeitos com matchName + params + keyframes, blending, pai, mascaras),
 *    footage (nome + caminho). Keyframes {t (segundos), v, outTx/outTy,
 *    inTx/inTy} — mesma convencao do .ffx.
 * Mapeamento comp -> projeto Genesys: ratio pela proporcao mais proxima,
 * res = maior resolucao suportada <= menor dimensao, fps arredondado
 * (1..120). Camada do AE -> camada Genesys: footage -> camada de midia
 * (placeholder ate o relink), solido -> forma (Retangulo), texto -> texto,
 * nulo -> nulo 2D/3D, camera -> Camera 3D, adjustment -> nulo "Ajuste: X"
 * com os efeitos aplicados na camada ABAIXO (com aviso), audio -> camada
 * de audio (placeholder), precomp -> grupo (nao expandida, com aviso),
 * luz -> nulo (com aviso). Efeitos via ae-data.js (mesma regra do .ffx:
 * sem entrada = nao suportado, aplica os demais e lista os que faltam).
 * Expressoes: valores estaticos importados COM AVISO (avaliador e V20).
 * Mascaras: o Genesys nao tem mascaras — a camada entra sem mascara,
 * com aviso. Blending mode: sem equivalente por camada — entra como
 * Normal, com aviso. A ordem das camadas e invertida na importacao (a
 * camada de cima do AE vira a ultima do Genesys, que pinta por cima).
 * Limite pratico: arquivo .aep/.json ate ~4,5 MB em base64 (o Kotlin
 * corta em 4 MB para o arquivo unico; a midia vai pelo relink). */
(function(){
'use strict';
const AEP_MAX_B64 = 6000000; // ~4,5 MB de arquivo
const RATIOS={'16:9':[16,9],'9:16':[9,16],'4:5':[4,5],'1:1':[1,1],'4:3':[4,3]};
const RES_LIST=['180','270','360','480','540','720','1080','1440','2160'];
const VIDEO_EXT=['mp4','mov','m4v','webm','mkv','avi','mpg','mpeg'];
const IMAGE_EXT=['png','jpg','jpeg','webp','gif','bmp','tif','tiff'];
const AUDIO_EXT=['mp3','wav','aac','ogg','m4a','flac','aif','aiff'];

function clampN(v,a,b){return Math.max(a,Math.min(b,v));}
function cleanName(s){return String(s||'').replace(/[<>&"']/g,'').trim().slice(0,100);}
function baseName(p){let s=String(p||'').replace(/\\/g,'/');return s.split('/').pop()||s;}
function extOf(name){let s=String(name||'').split('.').pop()||'';return s.toLowerCase();}
function guessMediaKind(fileName){
  let e=extOf(fileName);
  if(IMAGE_EXT.includes(e)) return 'image';
  if(AUDIO_EXT.includes(e)) return 'audio';
  return 'video';
}
function hexFromRgba(c){
  if(!Array.isArray(c)||c.length<3) return null;
  let h='#';
  for(let i=0;i<3;i++){let v=Math.round(clampN(c[i],0,1)*255);h+=(v<16?'0':'')+v.toString(16);}
  return h;
}
function fontFor(name){
  let n=String(name||'');
  if(/mono|courier/i.test(n)) return 'monospace';
  if(/serif|georgia|times|palatino/i.test(n)) return 'serif';
  return 'system-ui';
}
function ratioFor(w,h){
  let ar=w/Math.max(1,h), best='16:9', bd=Infinity;
  for(let k of Object.keys(RATIOS)){let d=Math.abs(ar-RATIOS[k][0]/RATIOS[k][1]);if(d<bd){bd=d;best=k;}}
  return best;
}
function resFor(minDim){
  let pick='180';
  for(let r of RES_LIST){if(Number(r)<=minDim) pick=r;}
  return pick;
}

// ---------------------------------------------------------------- RIFX / .aep
function u32(bytes,o,be){return be?(bytes[o]<<24|bytes[o+1]<<16|bytes[o+2]<<8|bytes[o+3])>>>0
  :(bytes[o]|bytes[o+1]<<8|bytes[o+2]<<16|bytes[o+3]<<24);}
function f32(bytes,o,be){let v=new DataView(bytes.buffer,bytes.byteOffset+o,4);return v.getFloat32(0,be?false:true);}
function ascii(bytes){let s='';for(let i=0;i<bytes.length;i++)s+=String.fromCharCode(bytes[i]);return s;}

function newComp(){return {name:'',width:0,height:0,fps:30,durationFrames:0,layers:[],footage:[]};}
function newLayer(){return {name:'',type:'footage',source:'',sourcePath:'',inPoint:0,outPoint:0,
  transform:{},effects:[],blendingMode:'Normal',parent:'',masks:[],
  sourceText:'',font:'',fontSize:0,solidColor:null};}
function newEffect(){return {matchName:'',displayName:'',params:[],transform:false};}
function newParam(){return {name:null,displayName:null,value:null,valueType:null,keys:[],expression:null,popupItems:[]};}
function newMask(){return {name:'',mode:'',vertices:[]};}
function newFootage(){return {name:'',path:'',kind:'video',durationFrames:0};}

function parseAep(bytes){
  if(!bytes||bytes.length<12) throw Error('Arquivo .aep inválido (muito pequeno)');
  let magic=ascii(bytes.subarray(0,4));
  let be=magic==='RIFX'?true:magic==='RIFF'?false:null;
  if(be===null) throw Error('Arquivo .aep inválido (falta o cabeçalho RIFX/RIFF)');
  let size=u32(bytes,4,be);
  let end=Math.min(bytes.length, 8+size);
  if(end<12) throw Error('Arquivo .aep inválido (tamanho)');
  let model={format:'aep',version:null,projectName:'',comps:[],footage:[],
             warnings:[],unknownChunks:[],unknownChunkCount:0};
  let D=AeImport; // decodeText / parseValu / parseKeys da V16
  function noteUnknown(fourcc,sz,depth){
    model.unknownChunkCount++;
    if(model.unknownChunks.length<40) model.unknownChunks.push({fourcc,size:sz,depth});
  }
  function walk(start, stop, depth, ctx){
    let pos=start;
    while(pos+8<=stop){
      let fourcc=ascii(bytes.subarray(pos,pos+4));
      let sz=u32(bytes,pos+4,be);
      let body=pos+8, bodyEnd=Math.min(stop, body+sz);
      if(sz<0||body>stop) break;
      if(fourcc==='LIST'){
        let lt=ascii(bytes.subarray(body,body+4));
        let child={...ctx, group:ctx.group, effect:null, param:null, mask:null, footage:null};
        if(lt==='comp'){child.comp=newComp();model.comps.push(child.comp);child.layer=null;}
        else if(lt==='layr'&&ctx.comp){child.layer=newLayer();ctx.comp.layers.push(child.layer);}
        else if(lt==='trns') child.group='transform';
        else if(lt==='efct') child.group='effect';
        else if(lt==='flst') child.group='footage-list';
        else if(lt==='fitm'&&ctx.comp){child.footage=newFootage();ctx.comp.footage.push(child.footage);}
        else if(lt==='mask'&&ctx.layer){child.mask=newMask();ctx.layer.masks.push(child.mask);}
        else if(lt==='lyrs'){/* marcador de lista de camadas */}
        else noteUnknown('LIST:'+lt, sz, depth);
        walk(body+4, bodyEnd, depth+1, child);
      }else if(fourcc==='head'){
        if(sz>=8){model.version=u32(bytes,body,be);}
      }else if(fourcc==='cnam'&&ctx.comp){
        ctx.comp.name=D.decodeText(bytes,body,sz);
      }else if(fourcc==='cdim'&&ctx.comp){
        if(sz>=20){ctx.comp.width=u32(bytes,body,be);ctx.comp.height=u32(bytes,body+4,be);
          let fn=u32(bytes,body+8,be), fd=u32(bytes,body+12,be)||1;
          ctx.comp.fps=fn/fd;ctx.comp.durationFrames=u32(bytes,body+16,be);}
      }else if(fourcc==='lnam'&&ctx.layer){
        ctx.layer.name=D.decodeText(bytes,body,sz);
      }else if(fourcc==='ltyp'&&ctx.layer){
        ctx.layer.type=D.decodeText(bytes,body,sz).toLowerCase();
      }else if(fourcc==='inpt'&&ctx.layer){
        ctx.layer.inPoint=u32(bytes,body,be);
      }else if(fourcc==='oupt'&&ctx.layer){
        ctx.layer.outPoint=u32(bytes,body,be);
      }else if(fourcc==='srce'&&ctx.layer){
        ctx.layer.source=D.decodeText(bytes,body,sz);
      }else if(fourcc==='scol'&&ctx.layer){
        if(sz>=16) ctx.layer.solidColor=[f32(bytes,body,be),f32(bytes,body+4,be),f32(bytes,body+8,be),f32(bytes,body+12,be)];
      }else if(fourcc==='stxt'&&ctx.layer){
        ctx.layer.sourceText=D.decodeText(bytes,body,sz);
      }else if(fourcc==='sfnt'&&ctx.layer){
        ctx.layer.font=D.decodeText(bytes,body,sz);
      }else if(fourcc==='sfsz'&&ctx.layer){
        if(sz>=4) ctx.layer.fontSize=f32(bytes,body,be);
      }else if(fourcc==='blnd'&&ctx.layer){
        ctx.layer.blendingMode=D.decodeText(bytes,body,sz);
      }else if(fourcc==='prnt'&&ctx.layer){
        ctx.layer.parent=D.decodeText(bytes,body,sz);
      }else if(fourcc==='fnam'){
        if(ctx.group==='transform'&&ctx.layer){
          ctx.effect=newEffect();ctx.effect.matchName=D.decodeText(bytes,body,sz);
          ctx.effect.transform=ctx.effect.matchName==='ADBE Transform Group';
          ctx.param=null;
        }else if(ctx.group==='effect'&&ctx.layer){
          ctx.effect=newEffect();ctx.effect.matchName=D.decodeText(bytes,body,sz);
          ctx.layer.effects.push(ctx.effect);ctx.param=null;
        }else if(ctx.group==='footage-list'&&ctx.footage){
          ctx.footage.name=D.decodeText(bytes,body,sz);
        }else noteUnknown(fourcc,sz,depth);
      }else if(fourcc==='pdnm'&&ctx.effect){
        if(!ctx.param||(ctx.param.name&&(ctx.param.value!==null||ctx.param.keys.length||ctx.param.expression))){
          ctx.param=newParam();ctx.effect.params.push(ctx.param);
        }
        let txt=D.decodeText(bytes,body,sz);
        if(!ctx.param.name) ctx.param.name=txt;
        else if(txt) ctx.param.popupItems.push(...txt.split('|').filter(Boolean));
      }else if(fourcc==='tdsn'&&ctx.effect){
        let txt=D.decodeText(bytes,body,sz);
        if(ctx.param&&!ctx.param.displayName) ctx.param.displayName=txt;
        else if(!ctx.effect.displayName) ctx.effect.displayName=txt;
      }else if(fourcc==='valu'&&ctx.effect){
        if(!ctx.param){ctx.param=newParam();ctx.effect.params.push(ctx.param);}
        let r=D.parseValu(bytes,body,sz,be);
        ctx.param.value=r.value;ctx.param.valueType=r.valueType;
      }else if(fourcc==='keys'&&ctx.effect){
        if(!ctx.param){ctx.param=newParam();ctx.effect.params.push(ctx.param);}
        ctx.param.keys=D.parseKeys(bytes,body,sz,be);
      }else if(fourcc==='expr'&&ctx.effect){
        if(!ctx.param){ctx.param=newParam();ctx.effect.params.push(ctx.param);}
        ctx.param.expression=D.decodeText(bytes,body,sz);
      }else if(fourcc==='mnam'&&ctx.mask){
        ctx.mask.name=D.decodeText(bytes,body,sz);
      }else if(fourcc==='mmde'&&ctx.mask){
        ctx.mask.mode=D.decodeText(bytes,body,sz);
      }else if(fourcc==='mpts'&&ctx.mask){
        if(sz>=4){let n=u32(bytes,body,be), p=body+4, verts=[];
          for(let i=0;i<n&&p+8<=body+sz;i++){verts.push([f32(bytes,p,be),f32(bytes,p+4,be)]);p+=8;}
          ctx.mask.vertices=verts;}
      }else if(fourcc==='ffnm'&&ctx.footage){
        ctx.footage.name=D.decodeText(bytes,body,sz);
      }else if(fourcc==='ffph'&&ctx.footage){
        ctx.footage.path=D.decodeText(bytes,body,sz);
      }else if(fourcc==='ffkd'&&ctx.footage){
        ctx.footage.kind=D.decodeText(bytes,body,sz).toLowerCase();
      }else if(fourcc==='fdur'&&ctx.footage){
        ctx.footage.durationFrames=u32(bytes,body,be);
      }else if(ctx.effect&&['f4','f8','i4','i2','u4','bool'].includes(fourcc)){
        // stream tipado dentro de um parametro (mesma convencao da V16)
        if(!ctx.param){ctx.param=newParam();ctx.effect.params.push(ctx.param);}
        let size={f4:4,f8:8,i4:4,i2:2,u4:4,bool:1}[fourcc], n=Math.floor(sz/size), vals=[];
        let dv=new DataView(bytes.buffer,bytes.byteOffset,bytes.length);
        for(let i=0;i<n;i++){let o=body+i*size;
          vals.push(fourcc==='f4'?dv.getFloat32(o,be?false:true)
            :fourcc==='f8'?dv.getFloat64(o,be?false:true)
            :fourcc==='i4'?dv.getInt32(o,be?false:true)
            :fourcc==='i2'?dv.getInt16(o,be?false:true)
            :fourcc==='u4'?dv.getUint32(o,be?false:true):bytes[o]);}
        if(fourcc==='bool') vals=vals.map(v=>v!==0);
        ctx.param.value=n===1?vals[0]:vals;ctx.param.valueType=fourcc;
      }else{
        noteUnknown(fourcc,sz,depth);
      }
      // transfere o efeito de Transformacao para a camada (nao e efeito de pilha)
      if(ctx.group==='transform'&&ctx.effect&&ctx.effect.transform&&ctx.layer){
        if(!ctx.layer.transformEffect) ctx.layer.transformEffect=ctx.effect;
      }
      pos=bodyEnd;
      if(sz%2) pos+=1;
    }
  }
  walk(12, end, 0, {comp:null,layer:null,group:null,effect:null,param:null,mask:null,footage:null});
  // normaliza a Transformacao: params do efeito -> objeto transform da camada
  for(let comp of model.comps){
    for(let layer of comp.layers){
      let te=layer.transformEffect;
      if(!te) continue;
      for(let prm of te.params){
        let slot={value:prm.value,keys:prm.keys||[],expression:prm.expression||''};
        if(prm.name==='Position') layer.transform.position=slot;
        else if(prm.name==='Scale') layer.transform.scale=slot;
        else if(prm.name==='Rotation') layer.transform.rotation=slot;
        else if(prm.name==='Opacity') layer.transform.opacity=slot;
        else if(prm.name==='Anchor Point') layer.transform.anchorPoint=slot;
        else if(prm.name==='X Rotation') layer.transform.rotationX=slot;
        else if(prm.name==='Y Rotation') layer.transform.rotationY=slot;
        else if(prm.name==='Z Rotation') layer.transform.rotationZ=slot;
      }
      delete layer.transformEffect;
    }
    if(!model.footage.length) model.footage=model.footage.concat(comp.footage);
  }
  if(!model.comps.length) throw Error('Nenhuma composição encontrada no .aep (chunks de comp não reconhecidos — veja os chunks desconhecidos no relatório)');
  return model;
}

// ---------------------------------------------------------------- JSON do genesys-export.jsx
function jsonKeysToInternal(keys){
  if(!Array.isArray(keys)) return [];
  return keys.map(k=>{
    let t=Number(k.t)||0;
    return {tNum:Math.round(t*1000), tDen:1000, v:(k.v===undefined?null:k.v),
            outTx:Number(k.outTx)||0, outTy:(k.outTy===undefined?0:k.outTy),
            inTx:Number(k.inTx)||0, inTy:(k.inTy===undefined?0:k.inTy)};
  });
}
function jsonPropToSlot(p){
  if(!p||typeof p!=='object') return null;
  return {value:(p.value===undefined?null:p.value),
          keys:jsonKeysToInternal(p.keys||[]),
          expression:typeof p.expression==='string'?p.expression:''};
}
function parseAepJson(text){
  let data;
  try{data=JSON.parse(text);}catch(e){throw Error('JSON inválido: '+(e.message||e));}
  if(!data||typeof data!=='object') throw Error('JSON inválido (não é um objeto)');
  if(data.format&&data.format!=='genesys-aep-json')
    throw Error('JSON inválido (formato "'+data.format+'" — esperado "genesys-aep-json" do genesys-export.jsx)');
  if(!Array.isArray(data.comps)||!data.comps.length)
    throw Error('JSON sem composições (rode o genesys-export.jsx num projeto com pelo menos 1 comp)');
  let model={format:'aep-json',version:data.version||null,
             projectName:(data.project&&data.project.name)||'',
             comps:[],footage:[],warnings:Array.isArray(data.warnings)?data.warnings.slice():[],
             unknownChunks:[],unknownChunkCount:0};
  if(data.version&&data.version!==1)
    model.warnings.push('JSON versão '+data.version+' (o importador conhece a versão 1) — tentando importar mesmo assim');
  for(let c of data.comps){
    let comp={name:String(c.name||''),width:Number(c.width)||0,height:Number(c.height)||0,
              fps:Number(c.fps)||30,durationFrames:Number(c.durationFrames)||0,
              layers:[],footage:[]};
    for(let l of (c.layers||[])){
      let layer=newLayer();
      layer.name=String(l.name||'');
      layer.type=String(l.type||'footage').toLowerCase();
      layer.source=String(l.source||'');
      layer.sourcePath=String(l.sourcePath||'');
      layer.inPoint=Math.round(Number(l.inPoint)||0);
      layer.outPoint=Math.round(Number(l.outPoint)||0);
      layer.blendingMode=String(l.blendingMode||'Normal');
      layer.parent=String(l.parent||'');
      layer.sourceText=String(l.sourceText||'');
      layer.font=String(l.font||'');
      layer.fontSize=Number(l.fontSize)||0;
      layer.solidColor=Array.isArray(l.solidColor)?l.solidColor.slice(0,4):null;
      let tr=l.transform||{};
      for(let [jk,sk] of [['position','position'],['scale','scale'],['rotation','rotation'],
                          ['opacity','opacity'],['anchorPoint','anchorPoint'],
                          ['rotationX','rotationX'],['rotationY','rotationY'],['rotationZ','rotationZ']]){
        let slot=jsonPropToSlot(tr[jk]);
        if(slot) layer.transform[sk]=slot;
      }
      for(let e of (l.effects||[])){
        let eff={matchName:String(e.matchName||''),displayName:String(e.name||e.matchName||''),
                 params:[],transform:false};
        if(!eff.matchName) continue;
        for(let p of (e.params||[])){
          eff.params.push({name:String(p.name||''),displayName:'',
            value:(p.value===undefined?null:p.value),valueType:null,
            keys:jsonKeysToInternal(p.keys||[]),
            expression:typeof p.expression==='string'?p.expression:'',
            popupItems:[]});
        }
        layer.effects.push(eff);
      }
      for(let m of (l.masks||[])){
        layer.masks.push({name:String(m.name||''),mode:String(m.mode||''),
          vertices:Array.isArray(m.vertices)?m.vertices.map(v=>[Number(v[0])||0,Number(v[1])||0]):[]});
      }
      comp.layers.push(layer);
    }
    for(let f of (c.footage||[])){
      comp.footage.push({name:String(f.name||''),path:String(f.path||''),
        kind:String(f.kind||'video').toLowerCase(),
        durationFrames:Number(f.durationFrames)||0});
    }
    model.comps.push(comp);
  }
  for(let comp of model.comps) model.footage=model.footage.concat(comp.footage);
  return model;
}

// ---------------------------------------------------------------- construcao do projeto
function applyPropKeys(layer, prop, slot, fps, conv, setStatic, AP){
  if(!slot||!AP) return 0;
  if(slot.keys&&slot.keys.length){
    let norm=slot.keys.map(k=>({t:(k.tNum||0)/(k.tDen||1), v:k.v,
      outTx:k.outTx||0, outTy:k.outTy||0, inTx:k.inTx||0, inTy:k.inTy||0}))
      .sort((a,b)=>a.t-b.t);
    let n=0;
    for(let i=0;i<norm.length;i++){
      let k=norm[i], f=Math.round(k.t*fps);
      let v=conv(k.v);
      if(v===null||v===undefined||(typeof v==='number'&&!Number.isFinite(v))) continue;
      AP.set(layer, prop, f, v); n++;
      if(i<norm.length-1){
        let b=norm[i+1];
        let bz=AeImport.bezierFromTangents(
          {t:k.t, v:Array.isArray(v)?v[0]:v, outTx:k.outTx, outTy:k.outTy},
          {t:b.t, v:Array.isArray(conv(b.v))?conv(b.v)[0]:conv(b.v), inTx:b.inTx, inTy:b.inTy});
        AP.setCurve(layer, prop, f, bz.kind==='hold'?'hold':bz.points);
      }
    }
    if(n) setStatic(conv(norm[0].v));
    return n;
  }
  if(slot.value!==null&&slot.value!==undefined){
    let v=conv(slot.value);
    if(v!==null&&v!==undefined&&Number.isFinite(v)){setStatic(v);return 1;}
  }
  return 0;
}

function applyLayerTransform(layer, transform, fxCtx, warnings){
  // Position/Scale/Rotation/Opacity/Anchor Point: reusa o applyTransform da V16.
  let eff={matchName:'ADBE Transform Group',displayName:'',params:[],transform:true};
  let names={position:'Position',scale:'Scale',rotation:'Rotation',opacity:'Opacity',anchorPoint:'Anchor Point'};
  for(let [sk,nm] of Object.entries(names)){
    let slot=transform[sk];
    if(!slot) continue;
    eff.params.push({name:nm,displayName:'',value:slot.value,valueType:null,
                     keys:slot.keys||[],expression:slot.expression||'',popupItems:[]});
  }
  let applied=[], notes=[];
  if(eff.params.length){
    let r=AeImport.applyTransform(eff, fxCtx, notes);
    applied=r.applied||[];notes=(r.notes||[]).concat(notes);
  }
  // X/Y Rotation + Z da Posicao: o applyTransform nao cobre — chaves proprias.
  let {compW, compH, fps, AP}=fxCtx;
  if(transform.rotationX){
    let n=applyPropKeys(layer,'rx',transform.rotationX,fps,
      v=>Number(v),v=>{layer.rx=v;},AP);
    if(n) applied.push('Rotação X'+(transform.rotationX.keys&&transform.rotationX.keys.length?' ('+transform.rotationX.keys.length+' chaves)':''));
  }
  if(transform.rotationY){
    let n=applyPropKeys(layer,'ry',transform.rotationY,fps,
      v=>Number(v),v=>{layer.ry=v;},AP);
    if(n) applied.push('Rotação Y'+(transform.rotationY.keys&&transform.rotationY.keys.length?' ('+transform.rotationY.keys.length+' chaves)':''));
  }
  if(transform.rotationZ&&!transform.rotation){
    let n=applyPropKeys(layer,'rz',transform.rotationZ,fps,
      v=>Number(v),v=>{layer.rot=v*Math.PI/180;},AP);
    if(n) applied.push('Rotação Z'+(transform.rotationZ.keys&&transform.rotationZ.keys.length?' ('+transform.rotationZ.keys.length+' chaves)':''));
  }
  if(transform.position){
    let hasZ=Array.isArray(transform.position.value)&&transform.position.value.length>=3
      ||(transform.position.keys||[]).some(k=>Array.isArray(k.v)&&k.v.length>=3);
    if(hasZ){
      let n=applyPropKeys(layer,'z',transform.position,fps,
        v=>clampN((Array.isArray(v)?v[2]:0)*20/(compW||1),-10,10),v=>{layer.z=v;},AP);
      if(n) applied.push('Posição Z'+(transform.position.keys&&transform.position.keys.length?' ('+transform.position.keys.length+' chaves)':''));
    }
  }
  return {applied, notes};
}

function buildProject(model, opts){
  let host=opts.host;
  let comp=model.comps[opts.compIndex||0];
  if(opts.compName){
    let found=model.comps.find(c=>c.name===opts.compName);
    if(found) comp=found;
  }
  if(!comp) throw Error('Composição não encontrada');
  if(!comp.width||!comp.height) throw Error('Composição "'+(comp.name||'?')+'" sem dimensões válidas');
  let fps=clampN(Math.round(comp.fps||30),1,120);
  let ratio=ratioFor(comp.width,comp.height);
  let res=resFor(Math.min(comp.width,comp.height));
  let projName=cleanName(comp.name)||cleanName(model.projectName)||'Projeto do AE';
  let p=host.newProject({name:projName,ratio,res:res+'p',fps,bg:'#000000'});
  let [cw,ch]=host.compSize(ratio,res+'p');
  host.pushUndo(); // um unico undo para a importacao inteira
  let report={kind:model.format==='aep-json'?'aep-json':'aep',fileName:opts.fileName||'projeto.aep',
    title:'Projeto do After Effects',projectId:p.id,projectName:p.name,
    ratio,res:res+'p',fps,durationSeconds:comp.durationFrames/fps,
    comp:{name:comp.name,width:comp.width,height:comp.height,fps,durationFrames:comp.durationFrames},
    otherComps:model.comps.filter(c=>c!==comp).map(c=>({name:c.name,width:c.width,height:c.height,fps:c.fps})),
    layers:[],relink:[],effectsApplied:0,effectsUnsupported:0,
    warnings:model.warnings.slice(),expressions:[],
    unknownChunks:model.unknownChunks.slice(),unknownChunkCount:model.unknownChunkCount,
    footage:comp.footage.map(f=>({...f,found:false}))};
  if(report.otherComps.length)
    report.warnings.push(report.otherComps.length+' outra(s) comp(s) no arquivo ('+report.otherComps.map(c=>c.name).join(', ')+') — importe uma por vez');
  if(!comp.layers.length) report.warnings.push('A comp "'+comp.name+'" não tem camadas');

  // Camada do AE -> camada Genesys. O AE lista da camada de CIMA para a de
  // BAIXO; o Genesys pinta na ordem do array (a ultima por cima) — por isso
  // as camadas entram em ordem INVERSA.
  let aeOrder=comp.layers.slice();
  let created=[]; // {aeLayer, genesysLayer, aeIndex}
  for(let idx=aeOrder.length-1; idx>=0; idx--){
    let al=aeOrder[idx];
    let start=clampN(al.inPoint/fps,0,86400);
    let dur=Math.max((al.outPoint-al.inPoint)/fps, 1/fps);
    let type=String(al.type||'footage').toLowerCase();
    let base={name:cleanName(al.name)||('Camada '+(idx+1)),start,dur,visible:true,keys:[],fxStack:[]};
    let l=null, status='ok', gtype='', mediaFile=null;
    if(type==='footage'||type==='av'){
      let kind=guessMediaKind(al.source);
      l=host.addLayer({...base,type:'media',mediaKind:kind,mediaId:null,mediaOffset:0,
        aepPlaceholder:true,aepSource:al.source||''});
      gtype='media';status='placeholder';mediaFile=al.source||'';
      if(!al.source) report.warnings.push('Camada "'+al.name+'": footage sem arquivo de origem — placeholder sem mídia');
    }else if(type==='audio'){
      l=host.addLayer({...base,type:'audio',mediaKind:'audio',mediaId:null,mediaOffset:0,
        aepPlaceholder:true,aepSource:al.source||''});
      gtype='audio';status='placeholder';mediaFile=al.source||'';
    }else if(type==='solid'){
      let color=hexFromRgba(al.solidColor)||'#ffffff';
      l=host.addLayer({...base,type:'shape',shape:host.rectShapeIndex,color});
      gtype='shape';
    }else if(type==='text'){
      let size=al.fontSize?clampN(al.fontSize*540/Math.max(1,cw),4,400):32;
      l=host.addLayer({...base,type:'text',text:String(al.sourceText||'').replace(/[<>]/g,'').slice(0,1000),
        size,font:fontFor(al.font),color:'#ffffff'});
      gtype='text';
    }else if(type==='null'){
      l=host.addLayer({...base,type:'null'});
      gtype='null';
    }else if(type==='camera'){
      l=host.addLayer({...base,type:'cam'});
      gtype='cam';
      report.warnings.push('Camada "'+al.name+'": câmera 3D importada — Ponto de Interesse e Zoom não têm equivalente no Genesys');
    }else if(type==='light'){
      l=host.addLayer({...base,type:'null'});
      gtype='null';status='ok';
      report.warnings.push('Camada "'+al.name+'": luz do AE sem equivalente — importada como nulo de controle');
    }else if(type==='precomp'){
      l=host.addLayer({...base,type:'group'});
      gtype='group';
      report.warnings.push('Camada "'+al.name+'": pré-comp não expandida — importe a comp aninhada separadamente');
    }else if(type==='adjustment'){
      l=host.addLayer({...base,type:'null',name:'Ajuste: '+base.name});
      gtype='null';
    }else{
      l=host.addLayer({...base,type:'null'});
      gtype='null';
      report.warnings.push('Camada "'+al.name+'": tipo "'+type+'" sem equivalente — importada como nulo');
    }
    created.push({aeLayer:al,genesysLayer:l,aeIndex:idx,status,gtype,mediaFile});
  }
  // mapa AE index -> camada Genesys (para pais e adjustment)
  let byAeIndex=new Map(created.map(c=>[c.aeIndex,c]));

  for(let c of created){
    let al=c.aeLayer, l=c.genesysLayer;
    let fxCtx=host.fxContext(l,cw,ch,fps);
    let rec={name:l.name,type:al.type,genesysType:c.gtype,genesysId:l.id,
             start:l.start,duration:l.dur,status:c.status,
             mediaFile:c.mediaFile||'',mediaStatus:c.status==='placeholder'?'missing':'',
             transform:{applied:[],notes:[]},applied:[],unsupported:[],ignored:[],warnings:[]};
    // Transformacao (nao para adjustment: a transformacao de um adjustment
    // nao afeta as camadas de baixo no AE)
    if(al.type!=='adjustment'&&Object.keys(al.transform||{}).length){
      let tr=applyLayerTransform(l,al.transform,fxCtx,rec.warnings);
      rec.transform=tr;
    }
    // Efeitos: na propria camada — ou, se for adjustment, na camada ABAIXO
    let target=c;
    if(al.type==='adjustment'){
      let below=null;
      for(let j=c.aeIndex+1;j<aeOrder.length;j++){
        let cand=byAeIndex.get(j);
        if(cand&&cand.aeLayer.type!=='adjustment'){below=cand;break;}
      }
      if(!below){
        rec.warnings.push('Camada de ajuste sem camada abaixo — '+(al.effects||[]).length+' efeito(s) descartado(s)');
      }else{
        target=below;
        rec.warnings.push('Camada de ajuste: '+(al.effects||[]).length+' efeito(s) aplicado(s) na camada abaixo ("'+below.genesysLayer.name+'")');
      }
    }
    if(al.effects&&al.effects.length&&target){
      let mini={effects:al.effects,warnings:[],unknownChunks:[]};
      let r=AeImport.importParsed(mini,host.fxContext(target.genesysLayer,cw,ch,fps));
      rec.applied=r.applied;rec.unsupported=r.unsupported;rec.ignored=r.ignored;
      rec.warnings=rec.warnings.concat(r.warnings||[]);
      if(target!==c){
        // os efeitos aplicados vao para o relatorio da camada-alvo tambem
        let tr2=created.find(x=>x===target);
        if(tr2) tr2._adjustmentApplied=(tr2._adjustmentApplied||[]).concat(r.applied);
      }
      report.effectsApplied+=r.applied.length;
      report.effectsUnsupported+=r.unsupported.length;
    }
    // Mascaras: sem suporte no Genesys
    if(al.masks&&al.masks.length){
      rec.warnings.push(al.masks.length+' máscara(s) sem suporte no Genesys — camada importada sem máscara ('+al.masks.map(m=>m.name||'máscara').join(', ')+')');
    }
    // Blending mode: sem equivalente por camada
    if(al.blendingMode&&al.blendingMode!=='Normal'){
      rec.warnings.push('Modo de mesclagem "'+al.blendingMode+'" sem equivalente — camada importada como Normal');
    }
    // Expressoes: valores estaticos importados, com aviso (avaliador e V20)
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
    }
    report.layers.push(rec);
  }
  // Pais (apParent), depois de todas as camadas existirem
  for(let c of created){
    let al=c.aeLayer;
    if(!al.parent) continue;
    let parentAe=aeOrder.findIndex(x=>x.name===al.parent);
    if(parentAe<0){report.warnings.push('Camada "'+al.name+'": pai "'+al.parent+'" não encontrado — sem vínculo');continue;}
    let parent=byAeIndex.get(parentAe);
    if(!parent){report.warnings.push('Camada "'+al.name+'": pai "'+al.parent+'" não importado');continue;}
    if(host.AP&&host.AP.canParent(p.layers,c.genesysLayer,parent.genesysLayer.id)){
      c.genesysLayer.apParent=parent.genesysLayer.id;
    }else{
      report.warnings.push('Camada "'+al.name+'": não foi possível vincular ao pai "'+al.parent+'" (ciclo ou tipo incompatível)');
    }
  }
  // Relink: placeholders de footage/audio
  for(let c of created){
    if(c.status!=='placeholder') continue;
    let kind=c.aeLayer.type==='audio'?'audio':guessMediaKind(c.mediaFile);
    report.relink.push({layerId:c.genesysLayer.id,layerName:c.genesysLayer.name,
      fileName:c.mediaFile||'',kind,status:'pending'});
    let f=report.footage.find(x=>x.name===c.mediaFile);
    if(f) f.found=false;
  }
  let nLayers=report.layers.length;
  let nRelink=report.relink.length;
  // o relatorio lista as camadas na ordem do AE (de cima para baixo)
  report.layers.reverse();
  report.relink.reverse();
  report.summary='Comp "'+comp.name+'" importada: '+nLayers+' camada(s), '+
    report.effectsApplied+' efeito(s) aplicado(s), '+report.effectsUnsupported+' não suportado(s)'+
    (nRelink?', '+nRelink+' mídia(s) para relinkar':'')+
    (report.warnings.length?', '+report.warnings.length+' aviso(s)':'');
  return report;
}

window.AeAep={
  parseAep, parseAepJson, buildProject,
  guessMediaKind, ratioFor, resFor, hexFromRgba, fontFor,
  applyPropKeys, applyLayerTransform,
  MAX_B64:AEP_MAX_B64
};
if(typeof module!=='undefined') module.exports=window.AeAep;
})();
"""


API_V17_HELPERS = r"""// V17: importador .aep / JSON do genesys-export.jsx + relink de midia.
// O parser/construtor vive em ui/ae-aep.js (window.AeAep, carregado antes
// deste arquivo); aqui fica so a cola com o motor (criacao do projeto,
// camadas, undo, refresh) e os RPCs. A midia relinkada usa GM.importBlob
// (que cria uma camada temporaria): os campos de midia sao transferidos
// para a camada placeholder e a temporaria e removida — o mediaId e o
// mesmo nos dois casos. O relink em blocos (file.begin kind "relink")
// existe para arquivos grandes demais para um unico RPC base64 (~4 MB).
  function aeAepHost(){
    return {
      AP, rectShapeIndex:SH.findIndex(s=>s[0]==='Retângulo'), compSize,
      newProject(s){validateSettings(s);let p={id:newId(),name:text(s.name),ratio:s.ratio,res:s.res,fps:s.fps,bg:s.bg,kind:'project',updatedAt:Date.now(),dur:0,size:'0KB',layers:[]};S.projects.push(p);try{persist()}catch(e){S.projects.pop();throw e}openProject(p.id);return p;},
      project:()=>proj(),
      addLayer(o){let p=proj();let l=Object.assign({id:'L'+Date.now()+Math.random().toString(36).slice(2,8),x:.5,y:.5,start:0,dur:5,visible:true,fx:[],color:'#ffffff',alpha:1,scale:1,rot:0,skew:0},o);p.layers.push(l);return l;},
      fxContext(layer,cw,ch,fps){return {layer,fps,compW:cw,compH:ch,gpuById,supportedFx,canRun,gpuDefaults,AP};},
      pushUndo, refresh
    };
  }
  async function aeRelink(l,blob,fileName){
    let kind=/\.(png|jpe?g|webp|gif|bmp)$/i.test(fileName||'')?'image':/\.(mp3|wav|aac|ogg|m4a|flac)$/i.test(fileName||'')?'audio':'video';
    let tmp=await GM.importBlob(blob,kind,fileName);
    let p=proj();
    l.mediaId=tmp.mediaId;l.mediaKind=tmp.mediaKind;l.mediaOffset=0;
    if(tmp.sourceDuration!==undefined)l.sourceDuration=tmp.sourceDuration;
    if(tmp.img)l.img=tmp.img;
    l.aepPlaceholder=false;
    let i=p.layers.indexOf(tmp);if(i>=0)p.layers.splice(i,1);
    if(sel===tmp.id)sel=l.id;
    return {layerId:l.id,mediaId:l.mediaId,mediaKind:l.mediaKind,fileName,sourceDuration:l.sourceDuration||null};
  }
  async function aeImportAep(a,isJson){
    let host=aeAepHost();
    let model=isJson?AeAep.parseAepJson(new TextDecoder('utf-8').decode(AeImport.b64ToBytes(a.data))):AeAep.parseAep(AeImport.b64ToBytes(a.data));
    let report=AeAep.buildProject(model,{host,fileName:aeFileName(a,isJson?'projeto.json':'projeto.aep'),compIndex:a.compIndex,compName:a.compName});
    for(let m of (Array.isArray(a.media)?a.media:[])){
      let item=report.relink.find(r=>r.fileName.toLowerCase()===String(m.name||'').toLowerCase());
      if(!item)continue;
      let l=host.project().layers.find(x=>x.id===item.layerId);
      if(!l)continue;
      let blob=new Blob([AeImport.b64ToBytes(m.data)],{type:m.mime||''});
      await aeRelink(l,blob,String(m.name||''));
      item.status='relinked';
    }
    let state=refresh();
    return {report,state};
  }
"""


API_V17_RPCS = r"""    'ae.importAep':a=>aeImportAep(a,false),
    'ae.importAepJson':a=>aeImportAep(a,true),
    'ae.relinkMedia':async a=>{let l=layer(a.layerId);let blob=new Blob([AeImport.b64ToBytes(a.data)],{type:a.mime||''});let r=await aeRelink(l,blob,aeFileName(a,'midia'));let state=refresh();return {relinked:r,state};},
"""


KT_V17_STATE = r""";var aepRelink by remember{mutableStateOf<JSONArray?>(null)};var aepRelinkOpen by remember{mutableStateOf(false)};var aepZipMedia by remember{mutableStateOf<List<java.io.File>>(emptyList())}"""


KT_V17_PICKERS = r"""    // V17: importador de projeto .aep / JSON do genesys-export.jsx + relink.
    // O .aep/.json vai como base64 num unico RPC (ae.importAep / ae.importAepJson,
    // max. 4 MB — o .aep em si e pequeno; a midia vai pelo relink). O .zip com
    // .aep + midia e descompactado aqui (cache do app) e cada midia e enviada
    // pelo pipeline em blocos (file.begin kind "relink", ate 50 MB por arquivo).
    fun dropRelinked(layerId:String){val arr=aepRelink?:return;val kept=JSONArray();(0 until arr.length()).forEach{i->val o=arr.optJSONObject(i);if(o!=null&&o.optString("layerId")!=layerId)kept.put(o)};aepRelink=if(kept.length()==0)null else kept}
    suspend fun uploadRelinkBytes(layerId:String,name:String,mime:String,read:suspend ()->java.io.InputStream){
        client.rpc("file.begin",args("kind" to "relink","layerId" to layerId,"name" to name,"mime" to mime))
        try{val input=withContext(Dispatchers.IO){read()}
            input.use{stream->val buffer=ByteArray(192*1024);while(true){val n=withContext(Dispatchers.IO){stream.read(buffer)};if(n<0)break;if(n>0){val encoded=withContext(Dispatchers.Default){Base64.encodeToString(buffer,0,n,Base64.NO_WRAP)};client.rpc("file.append",args("data" to encoded))}}}
            client.rpc("file.finish")
            dropRelinked(layerId)
        }catch(e:Exception){if(e !is CancellationException)runCatching{client.rpc("file.abort")};throw e}
    }
    suspend fun relinkZipMedia(){
        for(file in aepZipMedia){
            val item=aepRelink?.objects()?.firstOrNull{it.optString("fileName").equals(file.name,ignoreCase=true)}?:continue
            val mime=when(file.extension.lowercase()){"mp4"->"video/mp4";"webm"->"video/webm";"mov"->"video/quicktime";"png"->"image/png";"jpg"->"image/jpeg";"jpeg"->"image/jpeg";"webp"->"image/webp";"mp3"->"audio/mpeg";"wav"->"audio/wav";else->"application/octet-stream"}
            try{uploadRelinkBytes(item.optString("layerId"),file.name,mime){java.io.FileInputStream(file)}}catch(e:Exception){err=e.message?:"Falha no relink"}
        }
        refresh()
    }
    fun unzipAep(bytes:ByteArray):Pair<ByteArray,List<java.io.File>>{
        val dir=java.io.File(context.cacheDir,"aep-import-"+System.currentTimeMillis())
        dir.mkdirs()
        var aep:ByteArray?=null
        val media=mutableListOf<java.io.File>()
        var total=0L
        java.util.zip.ZipInputStream(bytes.inputStream()).use{zip->
            var entry=zip.nextEntry
            var count=0
            while(entry!=null){
                if(count++>500)error("ZIP com entradas demais (máx. 500)")
                val name=entry.name.substringAfterLast('/')
                if(!entry.isDirectory&&name.isNotBlank()){
                    val out=java.io.File(dir,name)
                    out.outputStream().use{os->val buf=ByteArray(8192);var n=zip.read(buf);while(n>=0){total+=n;if(total>200*1024*1024)error("ZIP muito grande (máx. 200 MB)");os.write(buf,0,n);n=zip.read(buf)}}
                    if(name.lowercase().endsWith(".aep")&&aep==null)aep=out.readBytes() else media.add(out)
                }
                entry=zip.nextEntry
            }
        }
        return (aep?:error("Nenhum .aep dentro do ZIP")) to media
    }
    val aepPicker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){ uri:Uri? ->
        if(uri!=null){run{
            val resolver=context.contentResolver
            val name=withContext(Dispatchers.IO){resolver.query(uri,arrayOf(OpenableColumns.DISPLAY_NAME),null,null,null)?.use{if(it.moveToFirst())it.getString(0) else null}?: "projeto.aep"}
            val lower=name.lowercase()
            val isJson=lower.endsWith(".json")
            val isZip=lower.endsWith(".zip")
            val bytes=withContext(Dispatchers.IO){resolver.openInputStream(uri)?.use{it.readBytes()}?:error("Não foi possível ler o arquivo")}
            if(!isZip&&bytes.size>4*1024*1024)error("Arquivo muito grande (máx. 4 MB)")
            var aepBytes=bytes;var zipMedia=emptyList<java.io.File>()
            if(isZip){val unzipped=withContext(Dispatchers.IO){unzipAep(bytes)};aepBytes=unzipped.first;zipMedia=unzipped.second;if(aepBytes.size>4*1024*1024)error("O .aep dentro do ZIP é grande demais (máx. 4 MB)")}
            val b64=withContext(Dispatchers.Default){Base64.encodeToString(aepBytes,Base64.NO_WRAP)}
            val result=client.rpc(if(isJson)"ae.importAepJson" else "ae.importAep",args("data" to b64,"fileName" to name)) as JSONObject
            val report=result.optJSONObject("report")?:result
            aeReport=report
            val pending=JSONArray();report.optJSONArray("relink")?.let{arr->(0 until arr.length()).forEach{i->val o=arr.optJSONObject(i);if(o!=null&&o.optString("status")=="pending")pending.put(o)}}
            aepRelink=if(pending.length()==0)null else pending
            aepZipMedia=zipMedia
            if(zipMedia.isNotEmpty())relinkZipMedia()
            refresh()
            if((aepRelink?.length()?:0)>0)aepRelinkOpen=true
        }}
    }
    val aepRelinkPicker=rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()){ uris:List<Uri> ->
        if(uris.isNotEmpty()){run{
            val resolver=context.contentResolver
            var missing=0
            for(uri in uris){
                val name=withContext(Dispatchers.IO){resolver.query(uri,arrayOf(OpenableColumns.DISPLAY_NAME),null,null,null)?.use{if(it.moveToFirst())it.getString(0) else null}}?:continue
                val item=aepRelink?.objects()?.firstOrNull{it.optString("fileName").equals(name,ignoreCase=true)}
                if(item==null){missing++;continue}
                val mime=resolver.getType(uri)?:when(name.substringAfterLast('.').lowercase()){"mp4"->"video/mp4";"webm"->"video/webm";"mov"->"video/quicktime";"png"->"image/png";"jpg"->"image/jpeg";"jpeg"->"image/jpeg";"webp"->"image/webp";"mp3"->"audio/mpeg";"wav"->"audio/wav";else->"application/octet-stream"}
                uploadRelinkBytes(item.optString("layerId"),name,mime){withContext(Dispatchers.IO){resolver.openInputStream(uri)}?:error("Não foi possível ler o arquivo")}
            }
            refresh()
            if(missing>0)message=missing.toString()+" arquivo(s) não casaram com nenhuma camada — o nome do arquivo precisa ser igual ao do .aep."
        }}
    }
    fun pickAep(){if(busy||!ready)return;aepPicker.launch(arrayOf("*/*"))}
"""


KT_V17_MENU = r""";TextButton(onClick={dismiss();pickAep()},enabled=ready&&!busy){Text("Importar projeto .aep / .json")};TextButton(onClick={dismiss();aepRelinkOpen=true},enabled=ready&&!busy&&(aepRelink?.length()?:0)>0){Text("Relinkar mídia ("+((aepRelink?.length()?:0)).toString()+" faltando)")};"""


KT_V17_DIALOGS = r"""
    if(aepRelinkOpen){AlertDialog(onDismissRequest={aepRelinkOpen=false},title={Text("Relinkar mídia")},text={Column(Modifier.verticalScroll(rememberScrollState())){val items=aepRelink?.objects()?:emptyList();if(items.isEmpty())Text("Toda a mídia foi relinkada. As camadas de footage já têm seus arquivos.",fontSize=13.sp) else {Text("O projeto .aep referencia arquivos que não existem no celular. Escolha os arquivos para ligar cada camada ao arquivo certo — o nome do arquivo é o que casa (como o Religador de Mídia do Nova).",fontSize=13.sp);items.forEach{r->Text("• "+r.optString("layerName")+" — "+r.optString("fileName"),fontSize=13.sp)}};TextButton(onClick={aepRelinkPicker.launch(arrayOf("*/*"))},enabled=!busy){Text("Escolher arquivos de mídia")}}},confirmButton={TextButton(onClick={aepRelinkOpen=false}){Text("Fechar")}})}"""


KT_V17_REPORTTEXT = r"""/** V17: formata o relatorio de importacao de projeto .aep / JSON do genesys-export.jsx. */
private fun aeAepReportText(rep:JSONObject):String{
    val b=StringBuilder()
    b.append(rep.optString("summary","")+"\n")
    if(rep.has("fileName"))b.append("Arquivo: "+rep.optString("fileName")+"\n")
    val c=rep.optJSONObject("comp")
    if(c!=null)b.append("Comp: "+c.optString("name")+" — "+c.optInt("width")+"×"+c.optInt("height")+" @ "+c.optInt("fps")+"fps ("+c.optInt("durationFrames")+" quadros)\n")
    b.append("Projeto: "+rep.optString("projectName")+" ("+rep.optString("ratio")+", "+rep.optString("res")+", "+rep.optInt("fps")+"fps)\n")
    rep.optJSONArray("otherComps")?.let{arr->if(arr.length()>0){b.append("\nOutras comps no arquivo (não importadas):\n");(0 until arr.length()).forEach{i->val o=arr.optJSONObject(i);b.append("• "+o.optString("name")+" — "+o.optInt("width")+"×"+o.optInt("height")+"\n")}}}
    rep.optJSONArray("layers")?.objects()?.forEach{l->
        b.append("\n"+(if(l.optString("status")=="placeholder")"◌ " else "✓ ")+l.optString("name")+" ("+l.optString("type")+" → "+l.optString("genesysType")+")")
        if(l.optString("mediaFile").isNotBlank())b.append(" — mídia: "+l.optString("mediaFile")+(if(l.optString("mediaStatus")=="missing")" (faltando)" else ""))
        b.append("\n")
        l.optJSONArray("applied")?.objects()?.forEach{a->b.append("   ✓ "+a.optString("displayName",a.optString("matchName"))+" → "+a.optString("name",a.optString("genesysId"))+" ("+a.optInt("paramsApplied",0)+" parâmetros, "+a.optInt("keysApplied",0)+" chaves)\n")}
        l.optJSONArray("unsupported")?.objects()?.forEach{u->b.append("   • "+u.optString("displayName",u.optString("matchName"))+" — "+u.optString("reason","não suportado")+" (pedido registrado)\n")}
        val tr=l.optJSONObject("transform")
        if(tr!=null){tr.optJSONArray("applied")?.let{arr->if(arr.length()>0){b.append("   Transformação: ");b.append((0 until arr.length()).joinToString(", "){arr.optString(it)});b.append("\n")}};tr.optJSONArray("notes")?.let{arr->(0 until arr.length()).forEach{i->b.append("   • "+arr.optString(i)+"\n")}}}
        l.optJSONArray("warnings")?.let{arr->(0 until arr.length()).forEach{i->b.append("   • "+arr.optString(i)+"\n")}}
    }
    rep.optJSONArray("relink")?.let{arr->if(arr.length()>0){b.append("\nMídia para relinkar:\n");(0 until arr.length()).forEach{i->val r=arr.optJSONObject(i);b.append("• "+r.optString("layerName")+" — "+r.optString("fileName")+" ("+r.optString("status")+")\n")}}}
    rep.optJSONArray("warnings")?.let{arr->if(arr.length()>0){b.append("\nAvisos:\n");(0 until arr.length()).forEach{i->b.append("• "+arr.optString(i)+"\n")}}}
    rep.optJSONArray("unknownChunks")?.let{arr->if(arr.length()>0){b.append("\nChunks desconhecidos no arquivo ("+rep.optInt("unknownChunkCount",arr.length())+"): ");b.append((0 until arr.length()).joinToString(", "){arr.optJSONObject(it)?.optString("fourcc")?:"?"})}}
    return b.toString().trim()
}

"""


def main():
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("source")
    host_p = root / "ui/engine-host.html"
    api_p = root / "ui/genesys-native-api.js"
    kt_p = root / "android/app/src/main/kotlin/app/genesys/migration/NativeWorkspace.kt"
    ae_p = root / "ui/ae-data.js"
    gpu_p = root / "ui/gpu-data.js"
    imp_p = root / "ui/ae-import.js"
    aep_p = root / "ui/ae-aep.js"

    h = host_p.read_text(encoding="utf-8")
    api = api_p.read_text(encoding="utf-8")
    kt = kt_p.read_text(encoding="utf-8")
    a = ae_p.read_text(encoding="utf-8")
    g = gpu_p.read_text(encoding="utf-8")

    # ---- guardas: falhar se a V17 ja foi aplicada ----
    assert "ae-aep.js" not in h, "V17 já aplicada em engine-host.html"
    assert "'ae.importAep'" not in api, "V17 já aplicada em genesys-native-api.js"
    assert "aepPicker" not in kt, "V17 já aplicada em NativeWorkspace.kt"
    assert not aep_p.exists(), "V17 já aplicada (ui/ae-aep.js existe)"
    # ---- guardas: falhar se a arvore nao e pos-V16 ----
    assert "'ae.readAex'" in api, "árvore não é pós-V16 (falta ae.readAex)"
    assert "ae-import.js" in h, "árvore não é pós-V16 (falta ae-import.js em engine-host.html)"
    assert "aePicker" in kt, "árvore não é pós-V16 (falta aePicker)"
    assert '"ae-fractal-noise"' in g, "árvore não é pós-V15 (falta ae-fractal-noise em gpu-data.js)"
    assert '"ADBE Fractal Noise"' in a, "árvore não é pós-V16 (falta ADBE Fractal Noise em ae-data.js)"
    assert "effects.setParamsLive" in api, "árvore não é pós-V14 (falta effects.setParamsLive)"
    assert "AeCurvesEditor" in kt, "árvore não é pós-V14 (falta AeCurvesEditor)"

    # ---- ui/ae-aep.js (NOVO) ----
    aep_p.write_text(AE_AEP_JS, encoding="utf-8")

    # ---- ui/engine-host.html: carrega ae-aep.js depois de ae-import.js ----
    h = rep(h, '<script src="ae-import.js"></script>\n<script src="genesys-native-api.js"></script>',
               '<script src="ae-import.js"></script>\n<script src="ae-aep.js"></script>\n<script src="genesys-native-api.js"></script>')

    # ---- ui/genesys-native-api.js: file.begin kind "relink" + ramo relink no importFile + helpers + 3 RPCs ae.* ----
    api = rep(api, "'file.begin':a=>{if(!['project','media','audio','model'].includes(a.kind))throw Error('Tipo inválido');incoming={kind:a.kind,name:text(a.name),mime:String(a.mime||'application/octet-stream'),project:proj()?.id,chunks:[],size:0};return true},",
                 "'file.begin':a=>{if(!['project','media','audio','model','relink'].includes(a.kind))throw Error('Tipo inválido');if(a.kind==='relink'&&typeof a.layerId!=='string')throw Error('Camada inválida');incoming={kind:a.kind,name:text(a.name),mime:String(a.mime||'application/octet-stream'),project:proj()?.id,layerId:a.layerId||'',chunks:[],size:0};return true},")
    api = rep(api, "if(f.kind==='model')await GW.importModel(blob,f.name);else await GM.importBlob(blob,f.kind==='audio'?'audio':f.mime.startsWith('video/')?'video':'image',f.name);return snapshot();}",
                 "if(f.kind==='relink'){let l=layer(f.layerId);let r=await aeRelink(l,blob,f.name);let state=refresh();return {relinked:r,state};}if(f.kind==='model')await GW.importModel(blob,f.name);else await GM.importBlob(blob,f.kind==='audio'?'audio':f.mime.startsWith('video/')?'video':'image',f.name);return snapshot();}")
    api = rep(api, '  const operations={', API_V17_HELPERS + '  const operations={')
    api = rep(api, "    'ae.listRequests':()=>AeImport.listRequests(),\n  };",
                 "    'ae.listRequests':()=>AeImport.listRequests(),\n" + API_V17_RPCS + "  };")

    # ---- NativeWorkspace.kt: estados + pickers + menu + dialogos + formatador ----
    kt = rep(kt, 'var aeRequestsOpen by remember{mutableStateOf(false)}',
                 'var aeRequestsOpen by remember{mutableStateOf(false)}' + KT_V17_STATE)
    kt = rep(kt, '    fun pick(kind:String){if(busy||!ready)return;pickKind=kind;',
                 KT_V17_PICKERS + '    fun pick(kind:String){if(busy||!ready)return;pickKind=kind;')
    kt = rep(kt, ';TextButton(onClick={dismiss();run{aeRequests=client.rpc("ae.listRequests") as JSONArray;aeRequestsOpen=true}},enabled=ready&&!busy){Text("Pedidos de efeitos do AE")}',
                 ';TextButton(onClick={dismiss();run{aeRequests=client.rpc("ae.listRequests") as JSONArray;aeRequestsOpen=true}},enabled=ready&&!busy){Text("Pedidos de efeitos do AE")}' + KT_V17_MENU)
    kt = rep(kt, '    if(aeReport!=null){val rep=aeReport!!;AlertDialog(',
                 '    if(aeReport!=null&&!aepRelinkOpen){val rep=aeReport!!;AlertDialog(')
    kt = rep(kt, '    if(exportInfo!=null){val info=exportInfo!!;',
                 KT_V17_DIALOGS + '\n    if(exportInfo!=null){val info=exportInfo!!;')
    kt = rep(kt, 'private fun aeReportText(rep:JSONObject):String{\n    val b=StringBuilder()',
                 'private fun aeReportText(rep:JSONObject):String{\n    if(rep.optString("kind")=="aep"||rep.optString("kind")=="aep-json")return aeAepReportText(rep)\n    val b=StringBuilder()')
    kt = rep(kt, 'private fun aeCurveAt(x:Double', KT_V17_REPORTTEXT + 'private fun aeCurveAt(x:Double')

    host_p.write_text(h, encoding="utf-8")
    api_p.write_text(api, encoding="utf-8")
    kt_p.write_text(kt, encoding="utf-8")
    print("Genesys V17 overlay applied: importador .aep (RIFX) + JSON do genesys-export.jsx + relink de midia, 3 RPCs ae.*, UI de importacao + relink")


if __name__ == "__main__":
    main()
