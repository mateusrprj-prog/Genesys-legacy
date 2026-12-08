#!/usr/bin/env python3
"""Genesys V16 — "Leitor .aex via PiPL + Importador .ffx" (overlay sobre V15).

Aplica sobre a arvore pos-V15 (HEAD e06f8ad9 + V14/V15 locais):
  - ui/ae-import.js (NOVO): parser PE/PiPL (.aex) + parser RIFX (.ffx) +
    conversao de valores/keyframes + registro de pedidos (localStorage).
    NAO executa a DLL; expressoes sao importadas como valores estaticos,
    com aviso (o avaliador e' V20).
  - ui/engine-host.html: carrega ae-import.js antes de genesys-native-api.js.
  - ui/genesys-native-api.js: 3 RPCs novos (ae.readAex, ae.importFfx,
    ae.listRequests) + 2 helpers. Sem store de "Predefinicoes" no motor
    (o botao Presets responde "em breve"): o preset e' aplicado na camada
    selecionada e o relatorio diz o que ficou de fora.
  - android/.../migration/NativeWorkspace.kt: seletor de arquivo (.aex/.ffx,
    OpenDocument, base64, max. 4 MB) + botoes no painel de efeitos e no menu
    + dialogo de relatorio + lista "Pedidos de efeitos".

Nao toca em ui/index.html, em ui/gpu-data.js, em ui/effects-data.js, em
ui/ae-data.js, em ui/genesys-render-core.js nem em .github/workflows/android.yml.
Uso: python3 ci/apply-v16.py source
"""
import sys
from pathlib import Path


def rep(s, a, b):
    """Substitui a por b em s; a tem que ocorrer EXATAMENTE 1 vez."""
    assert s.count(a) == 1, (a[:120], s.count(a))
    return s.replace(a, b, 1)


AE_IMPORT_JS = r"""/* Genesys V16 — leitor .aex (PiPL) + importador .ffx (RIFX).
 * NAO executa DLL nem avaliador de expressoes: o .aex e' LIDO como
 * especificacao (recurso PiPL dentro do PE) e o .ffx e' LIDO como dados
 * (chunks RIFX) e mapeado para o catalogo do Genesys via ui/ae-data.js.
 * Formatos (documentados em GENESYS_V16.md):
 *  - PiPL: recurso tipo 16000 (ou nome "PiPL") do .rsrc; cabecalho
 *    versao u32le + contagem u32le; cada propriedade comeca com a marca
 *    "8BIM" (gravada little-endian como "MIB8"), tipo OSType (4 bytes,
 *    gravado little-endian), id u32le, tamanho u32le e dados (pad ate 4).
 *    Valores de texto sao Pascal strings (1o byte = tamanho).
 *  - .ffx (subconjunto "FFX-SYN-1", o que este parser garante): RIFX
 *    big-endian (aceita RIFF little-endian), chunks fourcc + tamanho +
 *    corpo (pad ate 2). Chunks conhecidos: fnam (match name), pdnm
 *    (nome do parametro; pdnm extra com "|" = itens do popup), tdsn
 *    (nome de exibicao), valu (valor tipado: tag 4 chars + contagem
 *    u32 + valores), keys (keyframes: contagem u32 + por chave
 *    tempo num/den u32, contagem de valores u32, valores f8, tangentes
 *    outTx/outTy/inTx/inTy f4), expr (texto
 *    da expressao — importado como estatico, com aviso), e chunks de
 *    stream cujo fourcc ja e' o tipo ("f4","f8","i4","i2","u4","bool").
 *    Chunks desconhecidos sao REGISTRADOS no relatorio (para diagnostico
 *    com presets reais no Poco) e ignorados — nunca travam a importacao.
 *  - Associacao: sequencial por ordem do documento (fnam abre efeito,
 *    pdnm abre parametro, valu/keys/expr anexam ao parametro atual) —
 *    funciona com ou sem a estrutura LIST aninhada.
 * Limite pratico: arquivo ate ~4,5 MB em base64 (o Kotlin corta em 4 MB).
 * Pedidos de efeitos: localStorage "genesys_ae_requests" (max 200). */
(function(){
'use strict';
const AE_MAX_B64 = 6000000; // ~4,5 MB de arquivo
const REQ_KEY = 'genesys_ae_requests';
const REQ_MAX = 200;

function b64ToBytes(b64){
  if(typeof b64!=='string'||!b64.length) throw Error('Arquivo vazio');
  if(b64.length>AE_MAX_B64) throw Error('Arquivo muito grande (máx. ~4,5 MB)');
  let clean=b64.replace(/\s/g,'');
  if(!/^[A-Za-z0-9+/]*={0,2}$/.test(clean)) throw Error('Arquivo inválido (base64)');
  let bin=atob(clean), out=new Uint8Array(bin.length);
  for(let i=0;i<bin.length;i++) out[i]=bin.charCodeAt(i);
  return out;
}
function ascii(bytes){let s='';for(let i=0;i<bytes.length;i++)s+=String.fromCharCode(bytes[i]);return s;}
function hexOf(bytes){let s='';for(let b of bytes)s+=(b<16?'0':'')+b.toString(16);return s;}
function isPrintable(bytes){for(let b of bytes)if(b<32||b>126)return false;return true;}
function utf16(bytes, off, len, endian){
  let s='';
  for(let i=off;i+1<off+len;i+=2){
    let c=endian==='LE'?(bytes[i]|bytes[i+1]<<8):(bytes[i]<<8|bytes[i+1]);
    if(c===0)break;
    s+=String.fromCharCode(c);
  }
  return s;
}
function decodeText(bytes, off, len){
  if(len<=0) return '';
  let sub=bytes.subarray(off, Math.min(bytes.length, off+len));
  // tira NULs do fim
  let end=sub.length;
  while(end>0&&sub[end-1]===0) end--;
  sub=sub.subarray(0,end);
  if(!sub.length) return '';
  if(sub.length>=2&&sub[0]===0xFF&&sub[1]===0xFE) return utf16(sub,2,sub.length-2,'LE');
  if(sub.length>=2&&sub[0]===0xFE&&sub[1]===0xFF) return utf16(sub,2,sub.length-2,'BE');
  if(sub.length%2===0){
    let n=Math.min(sub.length,64), zBE=0, zLE=0;
    for(let i=0;i<n;i+=2){if(sub[i]===0)zBE++; if(sub[i+1]===0)zLE++;}
    if(zBE>=n/2*0.8&&zBE>0) return utf16(sub,0,sub.length,'BE');
    if(zLE>=n/2*0.8&&zLE>0) return utf16(sub,0,sub.length,'LE');
  }
  try{return new TextDecoder('utf-8').decode(sub);}catch(e){return ascii(sub);}
}

// ---------------------------------------------------------------- PE / PiPL
function parsePe(bytes){
  const u16le=o=>bytes[o]|bytes[o+1]<<8;
  const u32le=o=>(bytes[o]|bytes[o+1]<<8|bytes[o+2]<<16|bytes[o+3]<<24)>>>0;
  if(bytes.length<64||bytes[0]!==0x4D||bytes[1]!==0x5A)
    throw Error('Não é um arquivo .aex (falta o cabeçalho MZ)');
  let peOff=u32le(0x3C);
  if(peOff+6>bytes.length||bytes[peOff]!==0x50||bytes[peOff+1]!==0x45)
    throw Error('Não é um arquivo .aex (falta o cabeçalho PE)');
  let coff=peOff+4, nSec=u16le(coff+2), optSize=u16le(coff+16), opt=coff+20;
  if(opt+2>bytes.length) throw Error('Cabeçalho PE incompleto');
  let magic=u16le(opt);
  let ddBase=opt+(magic===0x20B?112:96);
  if(ddBase+24>bytes.length) throw Error('Cabeçalho PE incompleto');
  let rsrcRva=u32le(ddBase+16), rsrcSize=u32le(ddBase+20);
  if(!rsrcRva||!rsrcSize) throw Error('Arquivo .aex sem diretório de recursos');
  let secs=[];
  for(let i=0;i<nSec;i++){
    let s=coff+20+optSize+i*40;
    if(s+40>bytes.length) break;
    secs.push({name:ascii(bytes.subarray(s,s+8)).replace(/\0.*$/,''), va:u32le(s+12),
               vsz:u32le(s+8), raw:u32le(s+20), rawSize:u32le(s+16)});
  }
  function rva2off(rva){
    for(let s of secs){let span=Math.max(s.vsz,s.rawSize);
      if(rva>=s.va&&rva<s.va+span) return s.raw+(rva-s.va);}
    return -1;
  }
  let base=rva2off(rsrcRva);
  if(base<0) throw Error('Arquivo .aex sem seção de recursos (.rsrc)');
  let resources=[];
  function walk(off, path){
    if(off+16>bytes.length) return;
    let nNamed=u16le(off+12), nId=u16le(off+14);
    for(let i=0;i<nNamed+nId;i++){
      let e=off+16+i*8;
      if(e+8>bytes.length) return;
      let nameId=u32le(e), dataOff=u32le(e+4);
      let isDir=!!(dataOff&0x80000000); dataOff&=0x7FFFFFFF;
      let nm;
      if(nameId&0x80000000){
        let no=base+(nameId&0x7FFFFFFF);
        if(no+2>bytes.length) continue;
        let ln=u16le(no);
        nm=utf16(bytes, no+2, ln*2, 'LE');
      } else nm=String(nameId);
      if(isDir) walk(base+dataOff, path+'/'+nm);
      else{
        let de=base+dataOff;
        if(de+16>bytes.length) continue;
        let drva=u32le(de), dsz=u32le(de+4), doff=rva2off(drva);
        if(doff<0) continue;
        let seg=path.split('/').filter(Boolean);
        resources.push({type:seg[0]||'', id:seg[1]||'', lang:seg[2]||'',
                        path:path+'/'+nm, offset:doff, size:dsz});
      }
    }
  }
  walk(base, '');
  return {resources};
}
function decodePiplValue(data){
  if(!data.length) return null;
  // Pascal string: 1o byte = tamanho, resto texto, resto zeros de pad
  if(data[0]>0&&data[0]<data.length&&isPrintable(data.subarray(1,1+data[0]))){
    let rest=data.subarray(1+data[0]);
    if(rest.length===0||rest.every(b=>b===0)) return ascii(data.subarray(1,1+data[0]));
  }
  // String C: texto ate o 1o NUL, resto zeros (ex.: a propriedade 8664/entry point)
  let nul=data.indexOf(0);
  if(nul>0&&isPrintable(data.subarray(0,nul))&&data.subarray(nul).every(b=>b===0))
    return ascii(data.subarray(0,nul));
  if(data.length===4&&isPrintable(data)) return ascii(data); // OSType gravado
  if(data.length===4){
    let v=(data[0]|data[1]<<8|data[2]<<16|data[3]<<24)>>>0;
    return {int:v, shorts:[v&0xFFFF,(v>>>16)&0xFFFF]};
  }
  if(data.length===2) return {int:data[0]|data[1]<<8};
  if(data.length===1) return {int:data[0]};
  return {hex:hexOf(data)};
}
function parsePipl(bytes, off, size){
  const u32le=o=>(bytes[o]|bytes[o+1]<<8|bytes[o+2]<<16|bytes[o+3]<<24)>>>0;
  let end=off+size, version=null, count=null, start=off;
  if(size>=10){
    version=u32le(off); count=u32le(off+6);
    if(count>0&&count<10000) start=off+10;
  }
  let pos=start;
  // acha a primeira marca 8BIM (gravada "MIB8") a partir do cabecalho
  while(pos+4<=end&&!(bytes[pos]===0x4D&&bytes[pos+1]===0x49&&bytes[pos+2]===0x42&&bytes[pos+3]===0x38)) pos++;
  if(pos+16>end) throw Error('Recurso PiPL sem propriedades (marca 8BIM não encontrada)');
  let props=[];
  while(pos+16<=end){
    if(!(bytes[pos]===0x4D&&bytes[pos+1]===0x49&&bytes[pos+2]===0x42&&bytes[pos+3]===0x38)) break;
    let typeRaw=ascii(bytes.subarray(pos+4,pos+8));
    let type=typeRaw.split('').reverse().join(''); // OSType little-endian -> canonico
    let id=u32le(pos+8), len=u32le(pos+12);
    if(len<0||pos+16+len>end) break;
    let data=bytes.subarray(pos+16,pos+16+len);
    props.push({type, id, value:decodePiplValue(data)});
    pos+=16+len;
    if(len%4) pos+=4-(len%4);
  }
  if(!props.length) throw Error('Recurso PiPL vazio');
  return {version, count, props};
}
function piplEffect(parsed){
  const get=t=>parsed.props.find(p=>p.type===t);
  const rev=s=>typeof s==='string'?s.split('').reverse().join(''):s;
  const strOf=v=>typeof v==='string'?v:null;
  let kind=rev(strOf(get('kind')&&get('kind').value));
  let ver=get('eVER')&&get('eVER').value;
  let version=(ver&&typeof ver==='object'&&ver.shorts)
    ?{major:ver.shorts[0], minor:ver.shorts[1], raw:ver.int}:null;
  return {
    kind:kind||'', name:strOf(get('name')&&get('name').value)||'',
    category:strOf(get('catg')&&get('catg').value)||'',
    matchName:strOf(get('eMNA')&&get('eMNA').value)||'',
    entryPoint:strOf(get('8664')&&get('8664').value)||'',
    version, piplVersion:parsed.version, piplCount:parsed.count,
    props:parsed.props.map(p=>({type:p.type,
      value:typeof p.value==='string'?p.value:(p.value&&p.value.int!==undefined?p.value.int:(p.value&&p.value.hex?p.value.hex:null))}))
  };
}
function readAex(bytes, fileName){
  let pe=parsePe(bytes);
  let pipls=pe.resources.filter(r=>(r.type||'').toUpperCase()==='PIPL'||r.id==='16000');
  if(!pipls.length)
    throw Error('Nenhum recurso PiPL encontrado — este .aex não declara efeitos (ou o formato não é o esperado)');
  let effects=[];
  for(let p of pipls){
    try{
      let parsed=parsePipl(bytes, p.offset, p.size);
      let info=piplEffect(parsed);
      info.resource=p.path;
      effects.push(info);
    }catch(e){
      effects.push({kind:'', name:'', category:'', matchName:'', entryPoint:'',
                    version:null, resource:p.path, status:'unreadable',
                    note:'PiPL ilegível: '+(e.message||e)});
    }
  }
  let running=0, requested=0;
  let map=(typeof aeEffectMap!=='undefined')?aeEffectMap:{};
  for(let e of effects){
    if(e.status==='unreadable') continue;
    if(e.kind!=='eFKT'){
      e.status='not-effect';
      e.note='não é um efeito (tipo '+(e.kind||'?')+')';
    }else if(e.matchName&&map[e.matchName]){
      e.status='running'; e.genesysId=map[e.matchName].id; running++;
    }else{
      e.status='missing';
      e.note='ainda não implementado no Genesys';
      if(e.matchName&&registerRequest(e.matchName, e.name, e.category, 'aex')) requested++;
    }
  }
  return {kind:'aex', fileName:fileName||'plugin.aex', total:effects.length, running,
    effects, requestsRegistered:requested,
    title:'Plugin do After Effects',
    summary:running+' de '+effects.length+' efeito(s) já rodam no Genesys'};
}

// ---------------------------------------------------------------- RIFX / .ffx
const RIFX_STREAM={f4:4, f8:8, i4:4, i2:2, u4:4, u2:2, u1:1, i1:1, bool:1};
function f32(bytes,o,be){let v=new DataView(bytes.buffer,bytes.byteOffset+o,4);return v.getFloat32(0,be?false:true);}
function f64(bytes,o,be){let v=new DataView(bytes.buffer,bytes.byteOffset+o,8);return v.getFloat64(0,be?false:true);}
function i32(bytes,o,be){let v=new DataView(bytes.buffer,bytes.byteOffset+o,4);return v.getInt32(0,be?false:true);}
function u32(bytes,o,be){let v=new DataView(bytes.buffer,bytes.byteOffset+o,4);return v.getUint32(0,be?false:true);}
function readStreamValue(bytes, off, type, be){
  if(type==='f4') return f32(bytes,off,be);
  if(type==='f8') return f64(bytes,off,be);
  if(type==='i4') return i32(bytes,off,be);
  if(type==='i2'){let v=new DataView(bytes.buffer,bytes.byteOffset+off,2);return v.getInt16(0,be?false:true);}
  if(type==='u4') return u32(bytes,off,be);
  if(type==='u2'){let v=new DataView(bytes.buffer,bytes.byteOffset+off,2);return v.getUint16(0,be?false:true);}
  if(type==='u1'||type==='bool') return bytes[off];
  if(type==='i1'){let v=bytes[off];return v>127?v-256:v;}
  return null;
}
function parseValu(bytes, body, sz, be){
  // valu: tag(4) + contagem u32 + valores. Tags: f4/f8/i4/bool/colr/vec2/str.
  if(sz<8) return {value:null, valueType:'?'};
  let tag=ascii(bytes.subarray(body,body+4)).trim();
  let count=u32(bytes,body+4,be);
  let p=body+8;
  if(tag==='str '||tag==='str'){
    if(sz<12) return {value:null, valueType:'str'};
    let len=u32(bytes,p,be);
    return {value:decodeText(bytes,p+4,Math.min(len,sz-12)), valueType:'str'};
  }
  if(tag==='colr'){
    if(sz<24) return {value:null, valueType:'colr'};
    return {value:[f32(bytes,p,be),f32(bytes,p+4,be),f32(bytes,p+8,be),f32(bytes,p+12,be)], valueType:'colr'};
  }
  if(tag==='vec2'){
    if(sz<16) return {value:null, valueType:'vec2'};
    return {value:[f32(bytes,p,be),f32(bytes,p+4,be)], valueType:'vec2'};
  }
  let size={f4:4,f8:8,i4:4,i2:2,u4:4,u2:2,u1:1,i1:1,bool:1}[tag];
  if(!size) return {value:null, valueType:tag||'?'};
  let n=Math.min(count, Math.floor((sz-8)/size)), vals=[];
  for(let i=0;i<n;i++) vals.push(readStreamValue(bytes,p+i*size,tag,be));
  if(tag==='bool') vals=vals.map(v=>v!==0);
  return {value:n===1?vals[0]:vals, valueType:tag};
}
function parseKeys(bytes, body, sz, be){
  // keys: contagem u32 + por chave: tempo num/den u32, contagem de valores
  // u32, valores f8 (1 = escalar, 2 = vec2, 3 = vec3, 4 = cor), tangentes
  // outTx/outTy/inTx/inTy f4. Tempos em segundos (num/den).
  if(sz<4) return [];
  let count=u32(bytes,body,be), p=body+4, keys=[];
  for(let i=0;i<count;i++){
    if(p+12>body+sz) break;
    let num=u32(bytes,p,be), den=u32(bytes,p+4,be);
    let vc=u32(bytes,p+8,be);
    if(vc<1||vc>4||p+12+vc*8+16>body+sz) break;
    let vals=[];
    for(let j=0;j<vc;j++) vals.push(f64(bytes,p+12+j*8,be));
    let q=p+12+vc*8;
    let outTx=f32(bytes,q,be), outTy=f32(bytes,q+4,be);
    let inTx=f32(bytes,q+8,be), inTy=f32(bytes,q+12,be);
    keys.push({tNum:num, tDen:den||1, v:vc===1?vals[0]:vals, outTx, outTy, inTx, inTy});
    p=q+16;
  }
  return keys;
}
function parseRifx(bytes){
  if(bytes.length<12) throw Error('Arquivo .ffx inválido (muito pequeno)');
  let magic=ascii(bytes.subarray(0,4));
  let be=magic==='RIFX'?true:magic==='RIFF'?false:null;
  if(be===null) throw Error('Arquivo .ffx inválido (falta o cabeçalho RIFX/RIFF)');
  const u32f=o=>be?(bytes[o]<<24|bytes[o+1]<<16|bytes[o+2]<<8|bytes[o+3])>>>0
                 :(bytes[o]|bytes[o+1]<<8|bytes[o+2]<<16|bytes[o+3]<<24);
  let form=ascii(bytes.subarray(8,12));
  let size=u32f(4);
  let end=Math.min(bytes.length, 8+size);
  if(end<12) throw Error('Arquivo .ffx inválido (tamanho)');
  let effects=[], unknownChunks=[], warnings=[];
  let curEffect=null, curParam=null;
  function newEffect(){
    curEffect={matchName:null, displayName:null, params:[], transform:false};
    effects.push(curEffect); curParam=null; return curEffect;
  }
  function newParam(){
    curParam={name:null, displayName:null, value:null, valueType:null,
              keys:[], expression:null, popupItems:[]};
    curEffect.params.push(curParam); return curParam;
  }
  function walk(start, stop, depth){
    let pos=start;
    while(pos+8<=stop){
      let fourcc=ascii(bytes.subarray(pos,pos+4));
      let sz=u32f(pos+4);
      let body=pos+8, bodyEnd=Math.min(stop, body+sz);
      if(sz<0||body>stop) break;
      if(fourcc==='LIST'){
        walk(body+4, bodyEnd, depth+1);
      }else if(fourcc==='fnam'){
        if(!curEffect||curEffect.matchName) newEffect();
        curEffect.matchName=decodeText(bytes,body,sz);
        if(curEffect.matchName==='ADBE Transform Group') curEffect.transform=true;
      }else if(fourcc==='pdnm'){
        if(!curEffect) newEffect();
        if(!curParam||(curParam.name&&(curParam.value!==null||curParam.keys.length||curParam.expression))) newParam();
        let txt=decodeText(bytes,body,sz);
        if(!curParam.name) curParam.name=txt;
        else if(txt) curParam.popupItems.push(...txt.split('|').filter(Boolean));
      }else if(fourcc==='tdsn'){
        let txt=decodeText(bytes,body,sz);
        if(curParam&&!curParam.displayName) curParam.displayName=txt;
        else if(curEffect&&!curEffect.displayName) curEffect.displayName=txt;
      }else if(fourcc==='valu'){
        if(!curEffect) newEffect();
        if(!curParam) newParam();
        let r=parseValu(bytes,body,sz,be);
        curParam.value=r.value; curParam.valueType=r.valueType;
      }else if(fourcc==='keys'){
        if(!curEffect) newEffect();
        if(!curParam) newParam();
        curParam.keys=parseKeys(bytes,body,sz,be);
      }else if(fourcc==='expr'){
        if(!curEffect) newEffect();
        if(!curParam) newParam();
        curParam.expression=decodeText(bytes,body,sz);
      }else if(RIFX_STREAM[fourcc]){
        if(!curEffect) newEffect();
        if(!curParam) newParam();
        let size=RIFX_STREAM[fourcc], n=Math.floor(sz/size), vals=[];
        for(let i=0;i<n;i++) vals.push(readStreamValue(bytes,body+i*size,fourcc,be));
        if(fourcc==='bool') vals=vals.map(v=>v!==0);
        curParam.value=n===1?vals[0]:vals; curParam.valueType=fourcc;
      }else{
        if(unknownChunks.length<40) unknownChunks.push({fourcc, size:sz, depth});
      }
      pos=bodyEnd;
      if(sz%2) pos+=1;
    }
  }
  walk(12, end, 0);
  return {format:be?'RIFX':'RIFF', form, effects, unknownChunks, warnings};
}

// ---------------------------------------------------------------- conversao
function clampN(v,a,b){return Math.max(a,Math.min(b,v));}
function bezierFromTangents(a, b){
  // a,b: chaves {t (segundos), v (numero), outTx,outTy,inTx,inTy}.
  // Retorna {kind:'hold'} ou {kind:'bezier', points:[x1,y1,x2,y2]}.
  let D=b.t-a.t, dV=b.v-a.v;
  if(!(D>0)||dV===0) return {kind:'hold'};
  let oX=Math.abs(a.outTx||0), oY=Math.abs(a.outTy||0);
  let iX=Math.abs(b.inTx||0), iY=Math.abs(b.inTy||0);
  if(oX<1e-6&&oY<1e-6&&iX<1e-6&&iY<1e-6) return {kind:'hold'};
  let x1=clampN((a.outTx||0)/D,0,1), y1=clampN((a.outTy||0)/dV,-2,3);
  let x2=1-clampN((b.inTx||0)/D,0,1), y2=1-clampN((b.inTy||0)/dV,-2,3);
  return {kind:'bezier', points:[+x1.toFixed(4),+y1.toFixed(4),+x2.toFixed(4),+y2.toFixed(4)]};
}
function lookupParam(entry, prm){
  if(!entry.params) return null;
  if(entry.params[prm.name]) return entry.params[prm.name];
  if(prm.displayName&&entry.params[prm.displayName]) return entry.params[prm.displayName];
  let low=(prm.name||'').toLowerCase();
  for(let k of Object.keys(entry.params)) if(k.toLowerCase()===low) return entry.params[k];
  return null;
}
function convertStatic(mapEntry, paramDef, raw, ctx){
  // Retorna {value} | {values:[{id,value}]} (to = lista) | {ignored, reason}.
  if(!mapEntry) return {ignored:'unknown', reason:'parâmetro sem entrada no mapa'};
  if(mapEntry.kind==='file')
    return {ignored:'file', reason:mapEntry.note||'precisa do arquivo original'};
  if(mapEntry.kind==='layer')
    return {ignored:'layer', reason:mapEntry.note||'referência a outra camada descartada — usando a própria camada como mapa'};
  if(mapEntry.to===null)
    return {ignored:'no-equivalent', reason:mapEntry.note||'sem equivalente no Genesys'};
  if(Array.isArray(mapEntry.to)){
    if(!Array.isArray(raw))
      return {ignored:'type', reason:'esperava um array de valores'};
    let out=[];
    for(let i=0;i<mapEntry.to.length;i++){
      let pd=(ctx.paramDefs||{})[mapEntry.to[i]];
      if(!pd) continue;
      let r=convertOne(mapEntry, pd, raw[i], ctx);
      if(r.ignored) return r;
      out.push({id:mapEntry.to[i], value:r.value});
    }
    return {values:out};
  }
  return convertOne(mapEntry, paramDef, raw, ctx);
}
function convertOne(mapEntry, paramDef, raw, ctx){
  if(!paramDef) return {ignored:'no-param', reason:'parâmetro não existe no efeito Genesys'};
  if(raw===null||raw===undefined)
    return {ignored:'no-value', reason:'sem valor no preset'};
  let scale=mapEntry.scale===undefined?1:mapEntry.scale;
  let offset=mapEntry.offset||0;
  if(paramDef.tag==='switch'){
    if(typeof raw==='boolean') return {value:raw};
    if(typeof raw==='number') return {value:raw!==0};
    return {ignored:'type', reason:'esperava booleano'};
  }
  if(paramDef.tag==='selector'){
    let opts=(paramDef.options||'').split('|');
    if(typeof raw==='string'){
      if(mapEntry.options&&mapEntry.options[raw]!==undefined)
        return {value:mapEntry.options[raw]};
      let idx=opts.indexOf(raw);
      if(idx>=0) return {value:idx};
      return {ignored:'option', reason:'opção "'+raw+'" sem equivalente'};
    }
    if(typeof raw==='number'){
      // por NOME da opcao (via itens do popup do .ffx), nunca por indice
      let items=(ctx.popupItems||[]);
      if(items.length&&items[raw]!==undefined){
        let name=items[raw];
        if(mapEntry.options&&mapEntry.options[name]!==undefined)
          return {value:mapEntry.options[name]};
        let idx=opts.indexOf(name);
        if(idx>=0) return {value:idx};
        return {ignored:'option', reason:'opção "'+name+'" sem equivalente'};
      }
      return {ignored:'option', reason:'índice '+raw+' sem nomes de opção no .ffx'};
    }
    return {ignored:'type', reason:'esperava texto ou índice'};
  }
  if(paramDef.tag==='color'){
    if(!Array.isArray(raw)||raw.length<3)
      return {ignored:'type', reason:'esperava cor RGBA'};
    return {value:[clampN(raw[0],0,1),clampN(raw[1],0,1),clampN(raw[2],0,1),
                   raw.length>3?clampN(raw[3],0,1):1]};
  }
  if(paramDef.tag==='point'){
    if(!Array.isArray(raw)||raw.length<2)
      return {ignored:'type', reason:'esperava ponto [x,y]'};
    // ponto do AE em px (coordenadas da comp) -> normalizado 0..1
    return {value:[clampN(raw[0]/(ctx.compW||1),0,1), clampN(raw[1]/(ctx.compH||1),0,1)]};
  }
  if(paramDef.tag==='xyz'){
    if(!Array.isArray(raw)||raw.length<3)
      return {ignored:'type', reason:'esperava [x,y,z]'};
    return {value:raw.map(v=>Number(v))};
  }
  if(paramDef.tag==='texture')
    return {ignored:'texture', reason:'parâmetro de textura não importável'};
  if(typeof raw!=='number'||!Number.isFinite(raw))
    return {ignored:'type', reason:'esperava número'};
  let v=raw*scale+offset;
  let mn=paramDef.min===undefined?-Infinity:Number(paramDef.min);
  let mx=paramDef.max===undefined?Infinity:Number(paramDef.max);
  v=clampN(v,mn,mx);
  if(paramDef.type==='int') v=Math.round(v);
  return {value:v};
}
function convertKeys(mapEntry, paramDef, keys, fps, ctx){
  // keys do .ffx -> [{f, v, e}] do motor (easing na chave de INICIO).
  if(!keys||!keys.length) return [];
  let norm=keys.map(k=>({t:(k.tNum||0)/(k.tDen||1), v:k.v,
                         outTx:k.outTx||0, outTy:k.outTy||0,
                         inTx:k.inTx||0, inTy:k.inTy||0}));
  norm.sort((a,b)=>a.t-b.t);
  let out=[];
  for(let i=0;i<norm.length;i++){
    let k=norm[i];
    let r=convertStatic(mapEntry, paramDef, k.v, ctx);
    if(r.ignored) return {ignored:r.ignored, reason:r.reason};
    let v=r.values?r.values.map(x=>x.value):r.value;
    // easing do segmento k -> k+1 (a tangente e' por componente; usa o 1o numero)
    let e;
    if(i<norm.length-1){
      let a={t:k.t, v:Array.isArray(v)?v[0]:v, outTx:k.outTx, outTy:k.outTy};
      let b={t:norm[i+1].t, v:0, inTx:norm[i+1].inTx, inTy:norm[i+1].inTy};
      let bRaw=convertStatic(mapEntry, paramDef, norm[i+1].v, ctx);
      let bVal=bRaw.values?bRaw.values[0].value:bRaw.value;
      b.v=Array.isArray(bVal)?bVal[0]:bVal;
      let bz=bezierFromTangents(a,b);
      if(paramDef.tag==='switch'||paramDef.tag==='selector') e=undefined;
      else if(bz.kind==='hold') e='hold';
      else e='cubicBezier '+bz.points.join(' ');
    }
    let rec={f:Math.round(k.t*fps), v};
    if(e!==undefined) rec.e=e;
    if(!out.some(q=>q.f===rec.f)) out.push(rec);
    else out[out.findIndex(q=>q.f===rec.f)]=rec;
  }
  out.sort((a,b)=>a.f-b.f);
  return out;
}
function sampleCurve(points, xs){
  // curva do AE: [[x,y],...] -> valores em xs (interpolacao linear por trechos)
  if(!Array.isArray(points)||!points.length) return xs.map(()=>0);
  let pts=points.filter(p=>Array.isArray(p)&&p.length>=2).map(p=>[+p[0],+p[1]])
                .sort((a,b)=>a[0]-b[0]);
  if(!pts.length) return xs.map(()=>0);
  return xs.map(x=>{
    if(x<=pts[0][0]) return pts[0][1];
    if(x>=pts.at(-1)[0]) return pts.at(-1)[1];
    for(let i=1;i<pts.length;i++){
      if(x<=pts[i][0]){
        let [x0,y0]=pts[i-1], [x1,y1]=pts[i];
        return y0+(y1-y0)*(x-x0)/Math.max(1e-9,x1-x0);
      }
    }
    return pts.at(-1)[1];
  });
}

// ---------------------------------------------------------------- pedidos
function loadRequests(){
  try{
    let r=JSON.parse(localStorage.getItem(REQ_KEY)||'[]');
    return Array.isArray(r)?r:[];
  }catch(e){return [];}
}
function saveRequests(r){
  try{localStorage.setItem(REQ_KEY, JSON.stringify(r));}catch(e){}
}
function registerRequest(matchName, name, category, source){
  if(!matchName) return false;
  let r=loadRequests(), now=Date.now();
  let ex=r.find(x=>x.matchName===matchName);
  if(ex){
    ex.count=(ex.count||1)+1; ex.lastSeen=now;
    if(name&&!ex.name) ex.name=name;
    if(category&&!ex.category) ex.category=category;
    if(source&&!ex.source) ex.source=source;
  }else{
    r.unshift({matchName, name:name||matchName, category:category||'',
               source:source||'', count:1, firstSeen:now, lastSeen:now});
  }
  if(r.length>REQ_MAX) r.length=REQ_MAX;
  saveRequests(r);
  return true;
}
function listRequests(){return loadRequests();}

// ---------------------------------------------------------------- aplicacao
function importParsed(parsed, ctx){
  let {layer:l, fps, compW, compH, gpuById, supportedFx, canRun, gpuDefaults, AP}=ctx;
  let map=(typeof aeEffectMap!=='undefined')?aeEffectMap:{};
  let applied=[], unsupported=[], ignored=[], warnings=(parsed.warnings||[]).slice();
  let transform=null;
  for(let eff of parsed.effects){
    if(eff.transform){
      transform=applyTransform(eff, ctx, warnings);
      continue;
    }
    if(!eff.matchName){warnings.push('Efeito sem match name ignorado'); continue;}
    let entry=map[eff.matchName];
    if(!entry){
      unsupported.push({matchName:eff.matchName, displayName:eff.displayName||'',
                        reason:'sem equivalente no Genesys'});
      registerRequest(eff.matchName, eff.displayName||eff.matchName, '', 'ffx');
      continue;
    }
    let d=gpuById.get(entry.id);
    if(!d||!supportedFx.has(entry.id)||!canRun(d)){
      unsupported.push({matchName:eff.matchName, displayName:eff.displayName||'',
                        genesysId:entry.id,
                        reason:!d?'efeito sem implementação no motor':'efeito indisponível neste aparelho'});
      registerRequest(eff.matchName, eff.displayName||eff.matchName, '', 'ffx');
      continue;
    }
    let x={id:entry.id, enabled:true, params:gpuDefaults(entry.id), paramKeys:{}};
    l.fxStack=l.fxStack||[];
    l.fxStack.push(x);
    let rec={matchName:eff.matchName, displayName:eff.displayName||'',
             genesysId:entry.id, name:d.name||entry.id,
             paramsApplied:0, paramsIgnored:[], keysApplied:0};
    if(entry.params===null){
      warnings.push('“'+(eff.displayName||eff.matchName)+'”: parâmetros não mapeados (falta amostra .ffx real) — efeito aplicado com os padrões');
    }else if(entry.curves){
      applyCurves(eff, entry, x, rec, warnings);
    }else{
      let defs={};
      for(let p of (d.params||[])) defs[p.id]=p;
      for(let prm of eff.params){
        let m=lookupParam(entry, prm);
        if(!m){
          ignored.push({effect:eff.matchName, param:prm.name||'',
                        reason:'parâmetro desconhecido no mapa'});
          rec.paramsIgnored.push(prm.name||'');
          continue;
        }
        let pctx={compW, compH, popupItems:prm.popupItems||[], paramDefs:defs};
        let pd=Array.isArray(m.to)?null:defs[m.to];
        if(prm.keys&&prm.keys.length){
          let ks=convertKeys(m, pd, prm.keys, fps, pctx);
          if(ks&&ks.ignored){
            ignored.push({effect:eff.matchName, param:prm.name||'', reason:ks.reason});
            rec.paramsIgnored.push(prm.name||'');
            continue;
          }
          if(Array.isArray(m.to)){
            // chave com lista de destinos: escreve cada componente
            for(let k of ks){
              for(let j=0;j<m.to.length;j++){
                let pid=m.to[j], pdef=defs[pid];
                if(!pdef) continue;
                x.paramKeys[pid]=x.paramKeys[pid]||[];
                let rec2={f:k.f, v:Array.isArray(k.v)?k.v[j]:k.v};
                if(k.e) rec2.e=k.e;
                x.paramKeys[pid].push(rec2);
              }
            }
            for(let pid of m.to){(x.paramKeys[pid]||[]).sort((a,b)=>a.f-b.f);}
            rec.keysApplied+=ks.length;
          }else{
            x.paramKeys[m.to]=ks;
            rec.keysApplied+=ks.length;
          }
          // o valor estatico do preset (se houver) fica como base; as chaves
          // mandam na avaliacao (o motor ignora a base quando ha chaves)
          if(prm.value!==null&&prm.value!==undefined){
            let rs=convertStatic(m, pd, prm.value, pctx);
            if(!rs.ignored){
              if(rs.values){for(let q of rs.values) x.params[q.id]=q.value;}
              else x.params[m.to]=rs.value;
            }
          }
          rec.paramsApplied++;
        }else if(prm.value!==null&&prm.value!==undefined){
          let r=convertStatic(m, pd, prm.value, pctx);
          if(r.ignored){
            ignored.push({effect:eff.matchName, param:prm.name||'', reason:r.reason});
            rec.paramsIgnored.push(prm.name||'');
            continue;
          }
          if(r.values){for(let q of r.values) x.params[q.id]=q.value;}
          else x.params[m.to]=r.value;
          rec.paramsApplied++;
        }
        if(prm.expression){
          warnings.push('“'+(prm.name||'')+'” ('+(eff.displayName||eff.matchName)+'): expressão ignorada — o avaliador de expressões é V20; valor estático importado');
        }
      }
    }
    applied.push(rec);
  }
  return {kind:'ffx', applied, unsupported, ignored, warnings,
          transform, unknownChunks:parsed.unknownChunks||[],
          title:'Preset do After Effects',
          summary:applied.length+' efeito(s) aplicado(s), '+unsupported.length+' não suportado(s)'};
}
function applyCurves(eff, entry, x, rec, warnings){
  // Curves do AE: cada canal traz pontos [[x,y],...]; o Genesys usa 2 pontos
  // moveis por canal — amostra em x=0,25 e x=0,75 (extremos fixos (0,0)/(1,1)).
  // Formato do stream de curvas no .ffx real NAO verificado — aceita array de
  // pontos; qualquer outro formato vira aviso e usa os padroes.
  let byName={};
  for(let prm of eff.params) byName[prm.name||'']=prm;
  for(let ch of ['RGB','Red','Green','Blue']){
    let ids=entry.curves[ch];
    if(!ids) continue;
    let prm=byName[ch]||byName[ch+' Curve']||byName['Curva '+ch];
    if(!prm||!Array.isArray(prm.value)){
      warnings.push('Curves ('+ch+'): pontos da curva não vieram no preset — canal no padrão');
      continue;
    }
    let ys=sampleCurve(prm.value, [0.25, 0.75]);
    x.params[ids[0]]=0.25; x.params[ids[1]]=ys[0];
    x.params[ids[2]]=0.75; x.params[ids[3]]=ys[1];
    rec.paramsApplied++;
  }
}
function applyTransform(eff, ctx, warnings){
  let {layer:l, fps, compW, compH, AP}=ctx;
  let applied=[], notes=[];
  let byName={};
  for(let prm of eff.params) byName[prm.name||'']=prm;
  function keysFor(prm, conv){
    if(!prm||!prm.keys||!prm.keys.length) return null;
    let norm=prm.keys.map(k=>({t:(k.tNum||0)/(k.tDen||1), v:k.v,
                               outTx:k.outTx||0, outTy:k.outTy||0,
                               inTx:k.inTx||0, inTy:k.inTy||0})).sort((a,b)=>a.t-b.t);
    return norm.map((k,i)=>{
      let rec={f:Math.round(k.t*fps), v:conv(k.v)};
      if(i<norm.length-1){
        let b=norm[i+1];
        let bz=bezierFromTangents(
          {t:k.t, v:conv(k.v), outTx:k.outTx, outTy:k.outTy},
          {t:b.t, v:conv(b.v), inTx:b.inTx, inTy:b.inTy});
        rec.curve=bz.kind==='hold'?'hold':bz.points;
      }
      return rec;
    });
  }
  function setProp(prop, prm, conv, setStatic){
    if(!prm) return;
    let ks=keysFor(prm, conv);
    if(ks){
      for(let k of ks){
        AP.set(l, prop, k.f, k.v);
        if(k.curve!==undefined) AP.setCurve(l, prop, k.f, k.curve);
      }
      applied.push(prop+' ('+ks.length+' chaves)');
    }else if(prm.value!==null&&prm.value!==undefined){
      setStatic(conv(prm.value));
      applied.push(prop);
    }
  }
  let pos=byName['Position'];
  if(pos){
    setProp('x', pos, v=>clampN((Array.isArray(v)?v[0]:v)/(compW||1),0,1), v=>{l.x=v;});
    setProp('y', pos, v=>clampN((Array.isArray(v)?v[1]:v)/(compH||1),0,1), v=>{l.y=v;});
  }
  let sc=byName['Scale'];
  if(sc){
    let uniform=v=>Array.isArray(v)&&Math.abs(v[0]-v[1])<1e-6;
    setProp('s', sc, v=>{let a=Array.isArray(v)?v[0]:v; return a/100;},
      v=>{l.scale=v;});
    if(sc.value!==null&&sc.value!==undefined&&Array.isArray(sc.value)&&!uniform(sc.value))
      notes.push('Escala não uniforme ('+sc.value[0]+'% × '+sc.value[1]+'%) — o motor atual usa escala uniforme (s); valores sx/sy preservados nas chaves, sem efeito visual');
    if(sc.keys&&sc.keys.length&&sc.keys.some(k=>Array.isArray(k.v)&&!uniform(k.v)))
      notes.push('Escala não uniforme com chaves — aplicada como uniforme (sx/sy nas chaves, sem efeito visual)');
  }
  let rot=byName['Rotation'];
  if(rot) setProp('rz', rot, v=>Number(v), v=>{l.rot=v*Math.PI/180;});
  let op=byName['Opacity'];
  if(op) setProp('opacity', op, v=>clampN(Number(v)/100,0,1), v=>{l.alpha=v;});
  let ap=byName['Anchor Point'];
  if(ap){
    setProp('ax', ap, v=>clampN((Array.isArray(v)?v[0]:v)/(compW||1),0,1), v=>{l.ax=v;});
    setProp('ay', ap, v=>clampN((Array.isArray(v)?v[1]:v)/(compH||1),0,1), v=>{l.ay=v;});
    notes.push('Âncora importada (ax/ay) mas sem efeito visual no motor atual');
  }
  if(!applied.length) notes.push('Transform sem propriedades reconhecidas');
  return {applied, notes};
}

window.AeImport={
  b64ToBytes, parsePe, parsePipl, piplEffect, readAex,
  parseRifx, parseValu, parseKeys, decodeText,
  convertStatic, convertKeys, bezierFromTangents, sampleCurve,
  registerRequest, listRequests, importParsed, applyTransform, applyCurves,
  MAX_B64:AE_MAX_B64
};
if(typeof module!=='undefined') module.exports=window.AeImport;
})();
"""


API_AE_HELPERS = r"""// V16: importacao do After Effects — leitor .aex (PiPL) + importador .ffx (RIFX).
  // O parser/conversor vive em ui/ae-import.js (window.AeImport, carregado antes
  // deste arquivo); aqui fica so a cola com o motor (camada, undo, refresh) e
  // os RPCs. O importador escreve params/chaves direto no fxStack (a conversao
  // em AeImport ja valida por tag e faz clamp) — o fxParam() da UI continua
  // restrito a slider/spinner/switch. Sem store de "Predefinicoes" no motor
  // (o botao Presets responde "em breve"): o preset e' aplicado na camada
  // selecionada e o relatorio diz o que ficou de fora.
  function aeBytes(a){if(typeof a.data!=='string')throw Error('Arquivo inválido');return AeImport.b64ToBytes(a.data);}
  function aeFileName(a,def){let n=typeof a.fileName==='string'?a.fileName.replace(/[<>&"']/g,'').trim().slice(0,100):'';return n||def;}
"""


API_AE_RPCS = r"""    'ae.readAex':a=>{let bytes=aeBytes(a);return AeImport.readAex(bytes,aeFileName(a,'plugin.aex'));},
    'ae.importFfx':a=>{let l=layer(a.id);let bytes=aeBytes(a);let parsed=AeImport.parseRifx(bytes);let p=proj(),fps=p.fps||30,[cw,ch]=compSize(p.ratio,p.res);pushUndo();let report=AeImport.importParsed(parsed,{layer:l,fps,compW:cw,compH:ch,gpuById,supportedFx,canRun,gpuDefaults,AP});report.fileName=aeFileName(a,'preset.ffx');let state=refresh();return {report,state};},
    'ae.listRequests':()=>AeImport.listRequests(),
"""


KT_AE_STATE = r""";var aePickKind by remember{mutableStateOf("")};var aeReport by remember{mutableStateOf<JSONObject?>(null)};var aeRequests by remember{mutableStateOf<JSONArray?>(null)};var aeRequestsOpen by remember{mutableStateOf(false)}"""


KT_AE_PICKER = r"""    // V16: seletor de arquivo para .aex (plugin do AE) e .ffx (preset do AE).
    // O arquivo e' binario: le os bytes, codifica em base64 e envia num unico
    // RPC (ae.readAex / ae.importFfx). Limite pratico: 4 MB (o .aex do ZT tem
    // 158 KB; presets .ffx tipicos tem menos de 1 MB).
    val aePicker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){ uri:Uri? ->
        if(uri!=null){val kind=aePickKind;run{
            val resolver=context.contentResolver
            val name=withContext(Dispatchers.IO){resolver.query(uri,arrayOf(OpenableColumns.DISPLAY_NAME),null,null,null)?.use{if(it.moveToFirst())it.getString(0) else null}?:if(kind=="aex")"plugin.aex" else "preset.ffx"}
            val bytes=withContext(Dispatchers.IO){resolver.openInputStream(uri)?.use{it.readBytes()}?:error("Não foi possível ler o arquivo")}
            if(bytes.size>4*1024*1024)error("Arquivo muito grande (máx. 4 MB)")
            val b64=withContext(Dispatchers.Default){Base64.encodeToString(bytes,Base64.NO_WRAP)}
            val result=client.rpc(if(kind=="aex")"ae.readAex" else "ae.importFfx",args("data" to b64,"fileName" to name,"id" to (selected?.optString("id")?:""))) as JSONObject
            aeReport=if(kind=="aex")result else result.optJSONObject("report")?:result
            refresh()
        }}
    }
    fun pickAe(kind:String){if(busy||!ready)return;aePickKind=kind;aePicker.launch(arrayOf("*/*"))}
"""


KT_AE_BUTTONS = r"""                        Row(horizontalArrangement=Arrangement.spacedBy(4.dp),modifier=Modifier.fillMaxWidth().padding(top=8.dp)){Button(onClick={pickAe("ffx")},modifier=Modifier.weight(1f),enabled=!busy,colors=ButtonDefaults.buttonColors(containerColor=Am.Button,contentColor=Am.OnDark)){Text("Importar preset .ffx",fontSize=12.sp)};Button(onClick={pickAe("aex")},modifier=Modifier.weight(1f),enabled=!busy,colors=ButtonDefaults.buttonColors(containerColor=Am.Button,contentColor=Am.OnDark)){Text("Importar plugin .aex",fontSize=12.sp)}}
                        TextButton(onClick={run{aeRequests=client.rpc("ae.listRequests") as JSONArray;aeRequestsOpen=true}},enabled=!busy,modifier=Modifier.fillMaxWidth()){Text("Pedidos de efeitos do After Effects",fontSize=12.sp)}"""


KT_AE_MENU = r""";TextButton(onClick={dismiss();pickAe("aex")},enabled=ready&&!busy){Text("Importar plugin .aex")};TextButton(onClick={dismiss();run{aeRequests=client.rpc("ae.listRequests") as JSONArray;aeRequestsOpen=true}},enabled=ready&&!busy){Text("Pedidos de efeitos do AE")}"""


KT_AE_DIALOGS = r"""
    if(aeReport!=null){val rep=aeReport!!;AlertDialog(onDismissRequest={aeReport=null},title={Text(rep.optString("title","After Effects"))},text={Column(Modifier.verticalScroll(rememberScrollState())){Text(aeReportText(rep),fontSize=13.sp)}},confirmButton={TextButton(onClick={aeReport=null}){Text("OK")}})}
    if(aeRequestsOpen){AlertDialog(onDismissRequest={aeRequestsOpen=false},title={Text("Pedidos de efeitos")},text={Column(Modifier.verticalScroll(rememberScrollState())){val reqs=aeRequests?.objects()?:emptyList();if(reqs.isEmpty())Text("Nenhum efeito pedido ainda. Importe um plugin .aex ou um preset .ffx com efeitos que ainda não rodam no Genesys — o pedido fica registrado aqui.",fontSize=13.sp) else reqs.forEach{r->Text("• "+r.optString("name",r.optString("matchName"))+" ("+r.optString("matchName")+") — "+r.optInt("count",1)+" pedido(s)",fontSize=13.sp)}}},confirmButton={TextButton(onClick={aeRequestsOpen=false}){Text("Fechar")}})}"""


KT_AE_REPORTTEXT = r"""/** V16: formata o relatorio de importacao (.aex/.ffx) para o dialogo. */
private fun aeReportText(rep:JSONObject):String{
    val b=StringBuilder()
    b.append(rep.optString("summary","")+"\n")
    if(rep.has("fileName"))b.append("Arquivo: "+rep.optString("fileName")+"\n")
    if(rep.optString("kind")=="aex"){
        b.append("\nEfeitos do plugin:\n")
        rep.optJSONArray("effects")?.objects()?.forEach{e->
            val st=e.optString("status")
            b.append(if(st=="running")"✓ " else if(st=="not-effect")"– " else "• ")
            b.append(e.optString("name",e.optString("matchName")))
            if(e.optString("matchName").isNotBlank())b.append(" ("+e.optString("matchName")+")")
            if(e.optString("category").isNotBlank())b.append(" — "+e.optString("category"))
            if(st=="running")b.append(" — já roda no Genesys")
            else if(st=="not-effect")b.append(" — não é efeito")
            else b.append(" — ainda não implementado (pedido registrado)")
            b.append("\n")
        }
        if(rep.optInt("requestsRegistered",0)>0)b.append("\n"+rep.optInt("requestsRegistered")+" pedido(s) registrado(s) — veja em Pedidos de efeitos.\n")
    }else{
        rep.optJSONArray("applied")?.objects()?.forEach{a->
            b.append("\n✓ "+a.optString("displayName",a.optString("matchName"))+" → "+a.optString("name",a.optString("genesysId"))+" ("+a.optInt("paramsApplied",0)+" parâmetros, "+a.optInt("keysApplied",0)+" chaves)\n")
            a.optJSONArray("paramsIgnored")?.let{arr->(0 until arr.length()).forEach{i->b.append("   – parâmetro ignorado: "+arr.optString(i)+"\n")}}
        }
        val tr=rep.optJSONObject("transform")
        if(tr!=null){b.append("\nTransformação da camada:\n");tr.optJSONArray("applied")?.let{arr->(0 until arr.length()).forEach{i->b.append("✓ "+arr.optString(i)+"\n")}};tr.optJSONArray("notes")?.let{arr->(0 until arr.length()).forEach{i->b.append("• "+arr.optString(i)+"\n")}}}
        rep.optJSONArray("unsupported")?.objects()?.forEach{u->b.append("\n• "+u.optString("displayName",u.optString("matchName"))+" ("+u.optString("matchName")+") — "+u.optString("reason","não suportado")+" (pedido registrado)\n")}
        rep.optJSONArray("ignored")?.objects()?.forEach{ig->b.append("– "+ig.optString("param")+" ("+ig.optString("effect")+"): "+ig.optString("reason")+"\n")}
        rep.optJSONArray("warnings")?.let{arr->if(arr.length()>0){b.append("\nAvisos:\n");(0 until arr.length()).forEach{i->b.append("• "+arr.optString(i)+"\n")}}}
        rep.optJSONArray("unknownChunks")?.let{arr->if(arr.length()>0){b.append("\nChunks desconhecidos no arquivo ("+arr.length()+") — anote os tipos para a V17: ");b.append((0 until arr.length()).joinToString(", "){arr.optJSONObject(it)?.optString("fourcc")?:"?"})}}
    }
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

    h = host_p.read_text(encoding="utf-8")
    api = api_p.read_text(encoding="utf-8")
    kt = kt_p.read_text(encoding="utf-8")
    a = ae_p.read_text(encoding="utf-8")
    g = gpu_p.read_text(encoding="utf-8")

    # ---- guardas: falhar se a V16 ja foi aplicada ----
    assert "ae-import.js" not in h, "V16 já aplicada em engine-host.html"
    assert "'ae.readAex'" not in api, "V16 já aplicada em genesys-native-api.js"
    assert "aePicker" not in kt, "V16 já aplicada em NativeWorkspace.kt"
    assert not imp_p.exists(), "V16 já aplicada (ui/ae-import.js existe)"
    # ---- guardas: falhar se a arvore nao e pos-V15 ----
    assert '"ae-fractal-noise"' in g, "árvore não é pós-V15 (falta ae-fractal-noise em gpu-data.js)"
    assert '"ADBE Fractal Noise"' in a, "árvore não é pós-V15 (falta ADBE Fractal Noise em ae-data.js)"
    assert '"cc-plastic"' in a, "árvore não é pós-V15 (falta cc-plastic em ae-data.js)"
    assert "effects.setParamsLive" in api, "árvore não é pós-V14 (falta effects.setParamsLive)"
    assert "AeCurvesEditor" in kt, "árvore não é pós-V14 (falta AeCurvesEditor)"
    assert "ae-data.js" in h, "árvore não é pós-V14 (falta ae-data.js em engine-host.html)"

    # ---- ui/ae-import.js (NOVO) ----
    imp_p.write_text(AE_IMPORT_JS, encoding="utf-8")

    # ---- ui/engine-host.html: carrega ae-import.js antes de genesys-native-api.js ----
    h = rep(h, '<script src="ae-data.js"></script>\n<script src="genesys-native-api.js"></script>',
               '<script src="ae-data.js"></script>\n<script src="ae-import.js"></script>\n<script src="genesys-native-api.js"></script>')

    # ---- ui/genesys-native-api.js: helpers + 3 RPCs ae.* ----
    api = rep(api, '  const operations={', API_AE_HELPERS + '  const operations={')
    api = rep(api, "return {width:c.width,height:c.height,dataUrl:c.toDataURL('image/png')};},\n  };",
                 "return {width:c.width,height:c.height,dataUrl:c.toDataURL('image/png')};},\n" + API_AE_RPCS + "  };")

    # ---- NativeWorkspace.kt: estados + picker + botoes + menu + dialogos + formatador ----
    kt = rep(kt, 'var pickKind by remember{mutableStateOf("media")}',
                 'var pickKind by remember{mutableStateOf("media")}' + KT_AE_STATE)
    kt = rep(kt, '    fun pick(kind:String){if(busy||!ready)return;pickKind=kind;',
                 KT_AE_PICKER + '    fun pick(kind:String){if(busy||!ready)return;pickKind=kind;')
    kt = rep(kt, 'Button(onClick={fxBrowser=true},modifier=Modifier.fillMaxWidth().padding(top=8.dp),colors=ButtonDefaults.buttonColors(containerColor=Am.Accent,contentColor=Am.OnAccent)){Text("+ Navegador de efeito",fontWeight=FontWeight.Bold)}',
                 'Button(onClick={fxBrowser=true},modifier=Modifier.fillMaxWidth().padding(top=8.dp),colors=ButtonDefaults.buttonColors(containerColor=Am.Accent,contentColor=Am.OnAccent)){Text("+ Navegador de efeito",fontWeight=FontWeight.Bold)}\n' + KT_AE_BUTTONS)
    kt = rep(kt, 'TextButton(onClick={homeDialog="about"}){Text("Sobre e licenças")}',
                 'TextButton(onClick={homeDialog="about"}){Text("Sobre e licenças")}' + KT_AE_MENU)
    kt = rep(kt, '    if(message.isNotEmpty())AlertDialog(onDismissRequest={message=""},text={Text(message)},confirmButton={TextButton(onClick={message=""}){Text("OK")}})',
                 '    if(message.isNotEmpty())AlertDialog(onDismissRequest={message=""},text={Text(message)},confirmButton={TextButton(onClick={message=""}){Text("OK")}})' + KT_AE_DIALOGS)
    kt = rep(kt, 'private fun aeCurveAt(x:Double', KT_AE_REPORTTEXT + 'private fun aeCurveAt(x:Double')

    host_p.write_text(h, encoding="utf-8")
    api_p.write_text(api, encoding="utf-8")
    kt_p.write_text(kt, encoding="utf-8")
    print("Genesys V16 overlay applied: leitor .aex (PiPL) + importador .ffx (RIFX), 3 RPCs ae.*, UI de importacao + Pedidos")


if __name__ == "__main__":
    main()
