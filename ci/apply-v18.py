#!/usr/bin/env python3
"""Genesys V18 — "Motor de scripts + API do After Effects" (overlay sobre V17).

Aplica sobre a arvore pos-V17 (HEAD e06f8ad9 + V14/V15/V16/V17 locais):
  - ui/ae-script.js (NOVO): motor de scripts .jsx + API ExtendScript do
    After Effects sobre o estado REAL do motor Genesys (app, app.project,
    comps, camadas, transform, Effects, Property com keyframes/easing,
    TextDocument, FootageItem, File/Folder/$, alert, KeyframeEase,
    CSInterface.evalScript). Expressoes sao GUARDADAS sem avaliar
    (avaliador e V20). .jsxbin NAO executa (rejeitado com mensagem clara).
    Sandbox cooperativo por sombreamento de globais + modo estrito (ver
    GENESYS_V18.md §3 — nao e fronteira de seguranca contra autor
    malicioso determinado, como o proprio ExtendScript do AE).
  - ui/engine-host.html: carrega ae-script.js depois de ae-aep.js.
  - ui/genesys-native-api.js: 6 RPCs novos (ae.runScript, ae.evalScript,
    ae.listScripts, ae.getScript, ae.installScript, ae.removeScript) +
    host da API (aeScriptHost) + importacao de midia do script
    (aeScriptImportMedia — GM.importBlob + remocao da camada temporaria,
    como o relink da V17).
  - android/.../migration/NativeWorkspace.kt: dialogo "Scripts do AE"
    (lista de instalados, instalar .jsx, executar, remover, editor
    simples de script, saida/erros com linha) + botao no painel de
    efeitos + entrada no menu.

Nao toca em ui/index.html, em ui/gpu-data.js, em ui/effects-data.js, em
ui/ae-data.js, em ui/genesys-render-core.js, em ui/ae-import.js, em
ui/ae-aep.js nem em .github/workflows/android.yml.
Uso: python3 ci/apply-v18.py source
"""
import sys
from pathlib import Path


def rep(s, a, b):
    """Substitui a por b em s; a tem que ocorrer EXATAMENTE 1 vez."""
    assert s.count(a) == 1, (a[:120], s.count(a))
    return s.replace(a, b, 1)


AE_SCRIPT_JS = r"""/* Genesys V18 — motor de scripts + API do After Effects (ExtendScript).
 *
 * MODULO NOVO: implementa o subconjunto central da API ExtendScript do After
 * Effects operando sobre o estado REAL do motor Genesys (projetos, comps,
 * camadas, fxStack, paramKeys), e um executor de scripts .jsx no motor JS da
 * WebView (o Genesys JA roda em JS — nao ha QuickJS embutido; o motor do
 * WebView E o motor de scripts, como no Nova, que roda .jsx num QuickJS com
 * a API do AE reimplementada — ver NOVA_PLUGIN_MECHANISM.md §3).
 *
 * API implementada (tabela completa em GENESYS_V18.md §2):
 *  - app: version ("18.0"), name, project, activeItem, beginUndoGroup /
 *    endUndoGroup, newProject. app.quit / app.open / app.executeCommand NAO
 *    existem no Genesys e falham com erro claro.
 *  - app.project: items (colecao 1-based, com addComp), item(index),
 *    activeItem, numItems, addComp (alias), importFile (so com File virtual
 *    entregue ao script — a midia e importada ao fim da execucao, porque o
 *    GM.importBlob e assincrono; a camada fica como placeholder ate la),
 *    save (autosave do Genesys).
 *  - CompItem: layers (colecao 1-based), layer(index|name), addNull /
 *    addText / addSolid / addShape / addCamera / addLight (luz NAO existe no
 *    motor — vira nulo com aviso), add(footageItem), duration, frameRate,
 *    width / height (somente leitura), name, bgColor, duplicate, remove.
 *  - Layer: name, index, inPoint / outPoint / startTime / duration,
 *    enabled / visible, parent (com AP.canParent), transform (position,
 *    scale, rotation, opacity, anchorPoint, rotationX / rotationY /
 *    rotationZ), Effects / effect(name), property(name), sourceText (texto),
 *    moveToBeginning / moveToEnd / moveBefore / moveAfter, duplicate,
 *    remove, selected.
 *  - Property: value (get/set), setValue, setValueAtTime, valueAtTime,
 *    numKeys, keyTime / keyValue / addKey / removeKey / nearestKeyIndex,
 *    setTemporalEaseAtKey (mapeado para os easings do motor), expression
 *    (GUARDADA sem avaliar — o avaliador e V20), name, matchName.
 *  - TextLayer.sourceText: TextDocument {text, fontSize, font, fillColor}.
 *  - CameraLayer: transform funciona (camera 3D existe desde a V9);
 *    pointOfInterest / zoom NAO tem equivalente e falham com erro claro.
 *  - FootageItem: name, width, height, duration, file, mainSource.
 * Tudo o que nao e implementado falha com erro CLARO ("nao suportado no
 * Genesys: X"), nunca silenciosamente nem com valor inventado.
 *
 * Executor: rode arquivos .jsx (texto) com o objeto `app` injetado + shims
 * minimos do ExtendScript ($ com writeln/write/error, File/Folder — leitura
 * SO dos arquivos virtuais entregues ao script pelo seletor, nunca do
 * sistema — alert, KeyframeEase, CSInterface). `.jsxbin` (bytecode
 * compilado, magic @JSXBIN@) NAO executa — rejeitado com mensagem clara.
 * Diretivas ExtendScript: `#include "arq.jsx"` inlina o arquivo virtual
 * (max. 5 niveis); `#target` / `#targetengine` sao ignoradas (o Genesys
 * nao tem sessoes de engine); shebang inicial e descartado.
 *
 * SANDBOX (honesto — ver GENESYS_V18.md §3): o script roda dentro de uma
 * funcao gerada por `new Function` cujos parametros SOMBREAM os globais
 * perigosos (window, document, GenesysNativeApi, fetch, XMLHttpRequest,
 * localStorage, Function, etc. — todos `undefined` dentro do script), em
 * modo estrito (this === undefined no topo), e o codigo-fonte roda via
 * `eval` interno para que erros de execucao tragam a LINHA do script. O
 * script so recebe `app`, `$`, `File`, `Folder`, `alert`, `CSInterface`,
 * `KeyframeEase` e `console`. Isso BLOQUEIA o acesso por nome aos internos
 * do motor, a rede e ao armazenamento — mas NAO e uma fronteira de
 * seguranca contra um autor malicioso determinado (truques com
 * `({}).constructor` chegam ao construtor Function, como em qualquer
 * execucao de JS na mesma WebView sem iframe; o proprio ExtendScript do AE
 * de desktop tambem nao tem sandbox). Instale scripts somente de fontes
 * confiaveis, como no After Effects. Erros de sintaxe tem a linha
 * localizada por compilacao progressiva (melhor esforco — ver
 * locateSyntaxError); erros de execucao trazem a linha exata do .jsx.
 *
 * Persistencia: scripts instalados ficam em localStorage
 * ('genesys_ae_scripts', max. 50, 512 KB cada), como os Pedidos da V16.
 * Undo: cada execucao de script e 1 passo de desfazer (pushUndo no
 * primeira mutacao; beginUndoGroup/endUndoGroup aninham sem empilhar).
 *
 * Dependencias: AP (animation-core.js), aeEffectMap (ae-data.js),
 * AeImport.registerRequest (ae-import.js) e os helpers do motor expostos
 * pelo host (ver createApp / aeScriptHost em genesys-native-api.js:
 * projects/activeProject/openProject/newProject/deleteProject/
 * duplicateProject/addLayer/compSize/rectShapeIndex/pushUndo/save/
 * currentTime/selectedId/setSelected/AP/gpuById/supportedFx/canRun/
 * gpuDefaults/gpuValue/fxEaseOk/registerRequest/importMedia/newId/
 * newLayerId).
 * Este arquivo NAO depende de DOM, fetch ou rede. */
(function(){
'use strict';
const SCRIPT_VERSION='18.0';
const SCRIPT_MAX_CHARS=524288; // 512 KB por script
const SCRIPTS_KEY='genesys_ae_scripts';
const SCRIPTS_MAX=50;
const FILES_MAX=10;
const FILE_MAX_B64=5400000; // ~4 MB por arquivo virtual
const INCLUDE_MAX_DEPTH=5;
const JSXBIN_MAGIC='@JSXBIN@';

function clampN(v,a,b){return Math.max(a,Math.min(b,v));}
function cleanName(s){return String(s||'').replace(/[<>&"']/g,'').trim().slice(0,100);}
function isNum(v){return typeof v==='number'&&Number.isFinite(v);}
function isInt(v){return Number.isInteger(v);}
function unsupported(what){return new Error('não suportado no Genesys: '+what);}
function hexToRgb(hex){
  let m=/^#([0-9a-f]{6})$/i.exec(String(hex||''));
  if(!m) return null;
  return [parseInt(m[1].slice(0,2),16)/255,parseInt(m[1].slice(2,4),16)/255,parseInt(m[1].slice(4,6),16)/255];
}
function rgbToHex(c){
  if(!Array.isArray(c)||c.length<3) return null;
  let h='#';
  for(let i=0;i<3;i++){let v=Math.round(clampN(Number(c[i])||0,0,1)*255);h+=(v<16?'0':'')+v.toString(16);}
  return h;
}
function b64ToBytes(b64){
  if(typeof b64!=='string') throw Error('Arquivo inválido');
  let bin=atob(b64.replace(/\s/g,''));
  let bytes=new Uint8Array(bin.length);
  for(let i=0;i<bin.length;i++) bytes[i]=bin.charCodeAt(i);
  return bytes;
}

// ---------------------------------------------------------------- store
function loadScripts(){
  try{let r=JSON.parse(localStorage.getItem(SCRIPTS_KEY)||'[]');return Array.isArray(r)?r:[];}
  catch(e){return [];}
}
function saveScripts(r){
  try{localStorage.setItem(SCRIPTS_KEY,JSON.stringify(r));}catch(e){}
}
function listScripts(){
  return loadScripts().map(s=>({name:s.name,size:s.code.length,updatedAt:s.updatedAt||0}));
}
function getScript(name){
  let s=loadScripts().find(x=>x.name===name);
  return s?{name:s.name,code:s.code,updatedAt:s.updatedAt||0}:null;
}
function isJsxBin(code){
  let s=String(code||'').replace(/^\uFEFF/,'').replace(/^\s+/,'');
  return s.indexOf(JSXBIN_MAGIC)===0;
}
function installScript(name, code){
  if(typeof name!=='string'||!name.trim()) throw Error('Nome de script inválido');
  let n=name.trim().replace(/[<>&"']/g,'').slice(0,100);
  if(!/\.jsx?$/i.test(n)) throw Error('O arquivo precisa ser .jsx (o Genesys não executa .jsxbin compilado — use o .jsx fonte)');
  if(typeof code!=='string'||!code.trim()) throw Error('Script vazio');
  if(code.length>SCRIPT_MAX_CHARS) throw Error('Script muito grande (máx. 512 KB)');
  if(isJsxBin(code))
    throw Error('o Genesys não executa .jsxbin compilado — use o .jsx fonte');
  compileScript(code); // checa a sintaxe agora (sem executar)
  let r=loadScripts(), now=Date.now();
  let ex=r.find(x=>x.name===n);
  if(ex){ex.code=code;ex.updatedAt=now;}
  else{r.unshift({name:n,code,updatedAt:now});if(r.length>SCRIPTS_MAX)r.length=SCRIPTS_MAX;}
  saveScripts(r);
  return listScripts();
}
function removeScript(name){
  let r=loadScripts().filter(x=>x.name!==name);
  saveScripts(r);
  return listScripts();
}

// ---------------------------------------------------------------- preprocess
function stripDirectives(source){
  // Shebang na 1a linha + diretivas #target / #targetengine (sessoes de
  // engine do AE — o Genesys nao tem sessoes; ignoradas, sem erro).
  let lines=String(source||'').split('\n');
  if(lines.length&&lines[0].indexOf('#!')===0) lines[0]='';
  for(let i=0;i<lines.length;i++){
    if(/^\s*#(target|targetengine)\b/.test(lines[i])) lines[i]='// '+lines[i];
  }
  return lines.join('\n');
}
function inlineIncludes(source, files, depth){
  // #include "arq.jsx" / #include <arq.jsx> — so arquivos virtuais
  // entregues ao script (casamento por nome-base, case-insensitive).
  if(depth>INCLUDE_MAX_DEPTH) throw Error('#include aninhado demais (máx. '+INCLUDE_MAX_DEPTH+' níveis)');
  let lines=String(source||'').split('\n');
  let out=[];
  for(let line of lines){
    let m=/^\s*#include\s+["<]([^">]+)[">]/.exec(line);
    if(!m){out.push(line);continue;}
    let base=String(m[1]).replace(/\\/g,'/').split('/').pop().toLowerCase();
    let f=null;
    files.forEach(v=>{if(String(v.name||'').replace(/\\/g,'/').split('/').pop().toLowerCase()===base) f=v;});
    if(!f) throw unsupported('#include de "'+m[1]+'" — o arquivo não foi entregue ao script (instale o .jsx com a pasta dele, como o AutoSway)');
    let text='';
    try{text=new TextDecoder('utf-8').decode(f.bytes);}
    catch(e){throw Error('Não foi possível ler "'+f.name+'" como texto (precisa ser .jsx em UTF-8)');}
    out.push('// #include "'+m[1]+'" (embutido)');
    out.push(inlineIncludes(stripDirectives(text), files, depth+1));
  }
  return out.join('\n');
}

// ---------------------------------------------------------------- sandbox
// Parametros do wrapper: tudo o que o script pode ver por nome. Os nomes
// depois de `__source` sao SOMBREADOS com `undefined` — o script nao ve os
// globais reais (window, document, GenesysNativeApi, fetch, ...). `eval`
// NAO e sombreado de proposito: o wrapper usa o eval real para rodar o
// codigo-fonte (e a linha do erro de execucao vem dele); o eval do script
// resolve nomes pela mesma cadeia de escopo sombreada.
const WRAP_PARAMS=['app','$','File','Folder','alert','CSInterface','KeyframeEase','console','__source',
  'window','document','self','top','parent','frames','globalThis','GenesysNativeApi',
  'fetch','XMLHttpRequest','WebSocket','Worker','localStorage','sessionStorage',
  'indexedDB','Function','navigator','location','history','crypto','setTimeout',
  'setInterval','setImmediate','queueMicrotask','requestAnimationFrame',
  'importScripts','Notification','openDatabase','webkitIndexedDB','caches'];
const WRAP_BODY='return (function(){\n"use strict";\nreturn eval("(function(){\\n" + __source + "\\n})()");\n})();';
// Modo expressao (evalScript/CEP): o codigo e uma expressao cujo valor e
// devolvido — `return (fonte)` dentro do mesmo IIFE estrito/sombreado.
// Se nao compilar como expressao, cai para o modo statement (valor null).
const WRAP_EXPR_HEAD='return (function(){\n"use strict";\nreturn (';
const WRAP_EXPR_TAIL=');\n})();';
function compileScript(source, evalMode){
  if(typeof source!=='string') throw Error('Script inválido');
  if(isJsxBin(source))
    throw Error('o Genesys não executa .jsxbin compilado — use o .jsx fonte');
  let fn;
  if(evalMode){
    try{
      fn=new Function(...WRAP_PARAMS, WRAP_EXPR_HEAD+source+WRAP_EXPR_TAIL);
      return {fn:fn, lineBase:2};
    }catch(e){/* nao e expressao — cai para o modo statement */}
  }
  try{fn=new Function(...WRAP_PARAMS, WRAP_BODY);}
  catch(e){throw e;}
  // A compilacao do wrapper nao compila o codigo-fonte (ele vai por eval):
  // checa a sintaxe do fonte agora, sem executar.
  try{new Function('(function(){\n'+source+'\n})();');}
  catch(e){
    if(e instanceof SyntaxError){
      let line=locateSyntaxError(source);
      let err=new SyntaxError(e.message+(line?' (linha '+line+')':''));
      err.aeLine=line;err.aeColumn=null;
      throw err;
    }
    throw e;
  }
  return {fn:fn, lineBase:1};
}
function extractErrorLine(e, lineBase){
  // Erros de execucao: o stack traz `<anonymous>:L:C`. No modo statement
  // L = linha do fonte + 1 (a linha 1 do eval e `(function(){`); no modo
  // expressao L = linha do fonte + 2 (o fonte comeca na linha 3 do
  // wrapper). Pega o PRIMEIRO frame `<anonymous>` com L > lineBase (o
  // local do throw); frames de codigo do Genesys (ae-script.js:NNN) sao
  // ignorados — o frame seguinte `<anonymous>` e o local da chamada no
  // script.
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
function autoClose(code){
  // Devolve os fechamentos ('}'/')'/']') para os blocos abertos no codigo,
  // ou null se o codigo termina dentro de string/comentario (nao da para
  // fechar com seguranca). Melhor esforco: regex nao e tratada (um `}` ou
  // `)` dentro de regex confunde a contagem — o localizador desiste nesses
  // casos e a linha fica nula).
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
  // Melhor esforco: o V8 nao da a linha do erro de sintaxe em `new
  // Function`/eval. Compila os prefixos (linhas 1..L) com fechamento
  // automatico e devolve a 1a linha cujo prefixo nao compila. Expressoes
  // partidas em varias linhas podem apontar a 1a linha da expressao.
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

// ---------------------------------------------------------------- shims
function guessMediaKind(fileName){
  let e=String(fileName||'').split('.').pop().toLowerCase();
  if(['png','jpg','jpeg','webp','gif','bmp','tif','tiff'].includes(e)) return 'image';
  if(['mp3','wav','aac','ogg','m4a','flac','aif','aiff'].includes(e)) return 'audio';
  return 'video';
}
const FILE_REC=new WeakMap(); // File (script) -> {name, bytes}
const FOOTAGE_REC=new WeakMap(); // FootageItem (script) -> rec interno
const LAYER_RAW=new WeakMap(); // Layer (script) -> camada crua do motor
const PROJECT_RAW=new WeakMap(); // CompItem (script) -> projeto cru do motor
// ATENCAO: nao ha cache de wrappers em nivel de modulo — o wrapper fecha
// sobre o ctx da execucao (undo, avisos, midia pendente). O cache vive no
// ctx (ver createApp): um wrapper de uma execucao anterior usaria o ctx
// descartado e os avisos/midia/undo iriam para o lugar errado.

function makeFileClass(ctx){
  function File(path){
    if(!(this instanceof File)) return new File(path);
    let p=String(path||'');
    let base=p.replace(/\\/g,'/').split('/').pop();
    this.name=base;
    this.path=p;
    let rec=null;
    ctx.files.forEach(v=>{if(String(v.name||'').replace(/\\/g,'/').split('/').pop().toLowerCase()===base.toLowerCase()) rec=v;});
    FILE_REC.set(this, rec);
    this.exists=!!rec;
    this.length=rec?rec.bytes.length:0;
    this._open=false;this._pos=0;this._text=null;
  }
  File.prototype.open=function(mode){
    let rec=FILE_REC.get(this);
    if(!rec) throw unsupported('ler "'+this.name+'" — o arquivo não foi entregue ao script (só arquivos do seletor podem ser lidos)');
    if(mode&&mode!=='r'&&mode!=='read') throw unsupported('escrita de arquivos por script (somente leitura dos arquivos entregues ao script)');
    try{this._text=new TextDecoder('utf-8').decode(rec.bytes);}
    catch(e){throw Error('Não foi possível ler "'+this.name+'" como texto (precisa ser UTF-8)');}
    this._open=true;this._pos=0;return true;
  };
  File.prototype.read=function(){
    if(!this._open) throw Error('File.open("r") antes de ler');
    let s=this._text.slice(this._pos);this._pos=this._text.length;return s;
  };
  File.prototype.readln=function(){
    if(!this._open) throw Error('File.open("r") antes de ler');
    if(this._pos>=this._text.length) return '';
    let nl=this._text.indexOf('\n',this._pos);
    if(nl<0){let s=this._text.slice(this._pos);this._pos=this._text.length;return s;}
    let s=this._text.slice(this._pos,nl);this._pos=nl+1;
    return s.replace(/\r$/,'');
  };
  File.prototype.close=function(){this._open=false;return true;};
  Object.defineProperty(File.prototype,'eof',{get:function(){return !this._open||this._pos>=this._text.length;}});
  File.prototype.toString=function(){return this.path;};
  File.openDialog=function(){throw unsupported('File.openDialog — escolha o arquivo no seletor do Genesys e entregue-o ao script');};
  File.saveDialog=function(){throw unsupported('File.saveDialog — o Genesys não deixa scripts escolherem onde salvar');};
  return File;
}
function makeFolderClass(){
  function Folder(path){
    if(!(this instanceof Folder)) return new Folder(path);
    this.name=String(path||'').replace(/\\/g,'/').split('/').pop();
    this.path=String(path||'');
    this.exists=false;
  }
  Folder.prototype.toString=function(){return this.path;};
  Folder.selectDialog=function(){throw unsupported('Folder.selectDialog — o Genesys não dá acesso a pastas do aparelho para scripts');};
  return Folder;
}
function makeDollar(ctx){
  return {
    writeln:function(s){ctx.output.push(String(s));},
    write:function(s){
      s=String(s);
      if(!ctx.output.length) ctx.output.push(s);
      else ctx.output[ctx.output.length-1]+=s;
    },
    error:function(s){ctx.output.push('[erro] '+String(s));},
    toString:function(){return '[object $]';}
  };
}
function makeConsole(ctx){
  function fmt(args){return Array.prototype.map.call(args,function(a){try{return typeof a==='string'?a:JSON.stringify(a);}catch(e){return String(a);}}).join(' ');}
  return {
    log:function(){ctx.output.push(fmt(arguments));},
    info:function(){ctx.output.push(fmt(arguments));},
    warn:function(){ctx.output.push('[aviso] '+fmt(arguments));},
    error:function(){ctx.output.push('[erro] '+fmt(arguments));}
  };
}
function KeyframeEase(speed, influence){
  this.speed=Number(speed)||0;
  this.influence=Number(influence)||0;
}
function makeCSInterface(ctx, runInner){
  function CSInterface(){
    if(!(this instanceof CSInterface)) return new CSInterface();
  }
  // Ponte estilo CEP (a mesma interface que uma extensao CEP usaria no
  // desktop): roda o codigo ExtendScript no motor e devolve o resultado
  // como string JSON para o callback. E a base do painel CEP da V19.
  CSInterface.prototype.evalScript=function(script, callback){
    let r=runInner(script, ctx);
    let out=JSON.stringify({ok:r.ok, value:r.value, error:r.error, output:r.output});
    if(typeof callback==='function'){try{callback(out);}catch(e){}}
    return out;
  };
  CSInterface.evalScript=function(script, callback){
    return new CSInterface().evalScript(script, callback);
  };
  CSInterface.prototype.getExtensionID=function(){return 'com.genesys.ae-scripts';};
  CSInterface.prototype.getHostEnvironment=function(){
    return {appName:'Genesys', appVersion:SCRIPT_VERSION, appUILocale:'pt-BR', appId:'com.genesys'};
  };
  CSInterface.prototype.closeExtension=function(){throw unsupported('CSInterface.closeExtension — o painel CEP e V19');};
  return CSInterface;
}

// ---------------------------------------------------------------- executor
function stringifyReturn(v){
  if(v===undefined||v===null) return v===undefined?null:v;
  if(typeof v==='string'||typeof v==='number'||typeof v==='boolean') return v;
  try{return JSON.parse(JSON.stringify(v));}
  catch(e){try{return String(v);}catch(e2){return null;}}
}
function executeCore(preparedSource, host, ctx, evalMode){
  // Nucleo sincrono (reusado pelo evalScript aninhado, que compartilha o
  // mesmo ctx — saida, avisos, midia pendente e undo sao do script externo).
  // evalMode=true: modo expressao (CSInterface.evalScript) — o valor da
  // expressao e devolvido; multi-statement cai para o modo statement.
  let startOut=ctx.output.length;
  let compiled, app;
  try{compiled=compileScript(preparedSource, !!evalMode);}
  catch(e){
    let line=(e&&e.aeLine!==undefined)?e.aeLine:null;
    return {ok:false, value:null, output:ctx.output.slice(startOut),
            error:{message:String((e&&e.message)||e), line, column:null}};
  }
  let fn=compiled.fn, lineBase=compiled.lineBase;
  try{app=ctx.app||(ctx.app=createApp(host, ctx));}
  catch(e){
    return {ok:false, value:null, output:ctx.output.slice(startOut),
            error:{message:String((e&&e.message)||e), line:null, column:null}};
  }
  let FileCtor=makeFileClass(ctx), FolderCtor=makeFolderClass();
  let dollar=makeDollar(ctx), consoleObj=makeConsole(ctx);
  function alertFn(msg){let s=String(msg==null?'':msg);ctx.alerts.push(s);ctx.output.push('[alerta] '+s);}
  let CSInterfaceCtor=makeCSInterface(ctx, function(code, innerCtx){
    let prepared=prepareSource(code, innerCtx);
    return executeCore(prepared, host, innerCtx, true);
  });
  let args=[app, dollar, FileCtor, FolderCtor, alertFn, CSInterfaceCtor, KeyframeEase, consoleObj, preparedSource];
  while(args.length<WRAP_PARAMS.length) args.push(undefined);
  try{
    let ret=fn.apply(null, args);
    return {ok:true, value:stringifyReturn(ret), output:ctx.output.slice(startOut), error:null};
  }catch(e){
    let pos=extractErrorLine(e, lineBase);
    return {ok:false, value:null, output:ctx.output.slice(startOut),
            error:{message:String((e&&e.message)||e), line:pos.line, column:pos.column}};
  }
}
function prepareSource(source, ctx){
  if(typeof source!=='string') throw Error('Script inválido');
  if(isJsxBin(source)) throw Error('o Genesys não executa .jsxbin compilado — use o .jsx fonte');
  let s=stripDirectives(source);
  s=inlineIncludes(s, ctx.files, 0);
  return s;
}
async function runScript(opts){
  // opts: {name, code, files?: [{name, data(base64), mime}], host, eval?: boolean}
  // eval=true: modo expressao (CSInterface.evalScript) — o valor da
  // expressao final e devolvido em `value`; multi-statement roda normal.
  if(!opts||!opts.host) throw Error('Motor indisponível');
  let host=opts.host;
  let name=typeof opts.name==='string'&&opts.name.trim()?opts.name.trim().replace(/[<>&"']/g,'').slice(0,100):'script.jsx';
  if(typeof opts.code!=='string'||!opts.code.trim()) throw Error('Script vazio');
  if(opts.code.length>SCRIPT_MAX_CHARS) throw Error('Script muito grande (máx. 512 KB)');
  let files=new Map();
  for(let f of (Array.isArray(opts.files)?opts.files:[]).slice(0,FILES_MAX)){
    if(!f||typeof f.name!=='string') continue;
    if(typeof f.data!=='string'||f.data.length>FILE_MAX_B64) throw Error('Arquivo "'+f.name+'" muito grande (máx. 4 MB)');
    files.set(String(f.name), {name:String(f.name), bytes:b64ToBytes(f.data), mime:String(f.mime||'')});
  }
  let ctx={output:[], warnings:[], alerts:[], pendingMedia:[], undoDone:false, undoDepth:0, files, app:null, scriptName:name};
  let prepared;
  try{prepared=prepareSource(opts.code, ctx);}
  catch(e){
    return {ok:false, name, output:ctx.output, warnings:ctx.warnings, alerts:ctx.alerts,
            error:{message:String((e&&e.message)||e), line:null, column:null}, value:null};
  }
  let r=executeCore(prepared, host, ctx, !!opts.eval);
  // Midia pendente (importFile / layers.add): o GM.importBlob e assincrono
  // e o script e sincrono — resolve agora, ao fim da execucao.
  for(let item of ctx.pendingMedia){
    try{
      let p=host.activeProject();
      if(!p) throw Error('nenhum projeto aberto');
      let res=await host.importMedia(item.name, item.bytes, item.kind);
      item.layer.mediaId=res.mediaId;
      item.layer.mediaKind=res.mediaKind;
      if(res.sourceDuration!==undefined) item.layer.sourceDuration=res.sourceDuration;
      delete item.layer.aePendingMedia;
    }catch(e){
      ctx.warnings.push('Mídia "'+item.name+'" não importada: '+String((e&&e.message)||e)+' — a camada ficou como placeholder');
    }
  }
  return {ok:r.ok, name, output:ctx.output, warnings:ctx.warnings, alerts:ctx.alerts,
          error:r.error, value:r.value};
}

// ---------------------------------------------------------------- API (app)
function easeAp(inEase, outEase){
  // KeyframeEase {speed, influence} do AE -> curva do motor (AP.setCurve):
  // 'hold' (influencia 0 dos dois lados), array [0,0,1,1] (linear) ou
  // [x1,y1,x2,y2] (cubicBezier). Aproximacao documentada: x vem da
  // influencia, y da proporcao das velocidades.
  function inf(e){return e&&isNum(e.influence)?clampN(e.influence,0,100):50;}
  function spd(e){return e&&isNum(e.speed)?e.speed:0;}
  let io=inf(outEase), ii=inf(inEase);
  if(io===0&&ii===0) return 'hold';
  if(io>=100&&ii>=100) return [0,0,1,1];
  let so=spd(outEase), si=spd(inEase), tot=so+si;
  let y1=tot>0?clampN(so/tot,0,1):0, y2=tot>0?clampN(si/tot,0,1):1;
  return [clampN(io/100,0,1), y1, 1-clampN(ii/100,0,1), y2];
}
function easeFx(inEase, outEase){
  // Mesma conversao, na forma de string dos paramKeys do motor.
  let ap=easeAp(inEase, outEase);
  if(ap==='hold') return 'hold';
  if(Array.isArray(ap)&&ap[0]===0&&ap[1]===0&&ap[2]===1&&ap[3]===1) return 'linear';
  return 'cubicBezier '+ap.map(v=>Number(v).toFixed(3)).join(' ');
}
function mapFont(name){
  let n=String(name||'');
  if(/mono|courier/i.test(n)) return 'monospace';
  if(/serif|georgia|times|palatino/i.test(n)) return 'serif';
  return 'system-ui';
}

function createApp(host, ctx){
  const AP=host.AP;
  const effectMap=(typeof aeEffectMap!=='undefined')?aeEffectMap:{};
  // Cache de wrappers DESTA execucao (identidade estavel dentro do script;
  // nunca reutilizado entre execucoes — ver nota nos WeakMaps do modulo).
  const layerCache=ctx.layerCache||(ctx.layerCache=new WeakMap());
  const projectCache=ctx.projectCache||(ctx.projectCache=new WeakMap());
  function touch(){if(!ctx.undoDone){ctx.undoDone=true;host.pushUndo();}}
  function warn(msg){ctx.warnings.push(msg);}
  // Leitura do AP: o motor guarda a camada com outros nomes de campo
  // (alpha, scale, rot em radianos); o AP espera opacity/s/rz. O objeto
  // mapeado serve SO para leitura (AP.value/AP.track) — AP.set/setCurve/
  // remove recebem a camada real, porque frameKey/clearEmpty podem
  // reatribuir `keys` e a copia nao devolveria isso a camada.
  function apRead(l){
    if(!l.keys) l.keys=[];
    return Object.assign({},l,{s:l.scale,rz:(l.rot||0)*180/Math.PI,opacity:l.alpha});
  }
  function projFps(p){return clampN(Math.round(p.fps||30),1,120);}
  function compWH(p){return host.compSize(p.ratio,p.res);}
  function projDur(p){
    let m=0;
    for(let l of (p.layers||[])) m=Math.max(m,(l.start||0)+(l.dur||0));
    return Math.max(m,1/projFps(p));
  }
  function frameNow(p){return Math.round(host.currentTime()*projFps(p));}
  function frameOf(time,p){return Math.round(Number(time||0)*projFps(p));}
  function uniqueName(p, base){
    let n=p.layers.filter(l=>l.name&&l.name.indexOf(base)===0).length+1;
    return base+' '+n;
  }

  function makeCollection(getItems, wrap, extra){
    let o={};
    Object.defineProperty(o,'length',{get:function(){return getItems().length;},enumerable:true});
    o.item=function(i){
      let arr=getItems();
      if(!isInt(i)||i<1||i>arr.length) throw Error('Índice fora da faixa (1..'+arr.length+'): '+i);
      return wrap(arr[i-1]);
    };
    let arr=getItems();
    for(let i=0;i<arr.length;i++){
      (function(idx){
        Object.defineProperty(o,String(idx+1),{get:function(){return wrap(getItems()[idx]);},enumerable:true});
      })(i);
    }
    if(extra) Object.assign(o,extra);
    return o;
  }

  // ------------------------------------------------------------ Property
  function exprGet(store,key){return (store&&store[key])||'';}
  function exprSet(store,key,v){
    if(typeof v!=='string') throw Error('A expressão precisa ser uma string');
    if(!store) return;
    store[key]=v;
    warn('Expressão em "'+key+'" guardada sem avaliar — o avaliador de expressões é V20; o valor estático continua valendo');
  }
  function scalarProp(l, p, cfg){
    // cfg: {name, matchName, field, staticKey, toAe, fromAe, range, toStatic?}
    const fps=projFps(p);
    function engAt(f){return AP.value(apRead(l),cfg.field,f);}
    function setEng(v, atFrame, onlyKey){
      v=clampN(v,cfg.range[0],cfg.range[1]);
      touch();
      if(!onlyKey){let sv=cfg.toStatic?cfg.toStatic(v):v;l[cfg.staticKey]=sv;}
      if(atFrame!==undefined||AP.track(l,cfg.field).length)
        AP.set(l,cfg.field,atFrame===undefined?frameNow(p):atFrame,v);
    }
    function track(){return AP.track(l,cfg.field);}
    let prop={
      get name(){return cfg.name;},
      get matchName(){return cfg.matchName;},
      get value(){return cfg.toAe(engAt(frameNow(p)));},
      set value(v){setEng(cfg.fromAe(v));},
      setValue:function(v){setEng(cfg.fromAe(v));return prop;},
      setValueAtTime:function(time,v){setEng(cfg.fromAe(v),frameOf(time,p),true);return prop;},
      valueAtTime:function(time){return cfg.toAe(AP.value(apRead(l),cfg.field,frameOf(time,p)));},
      get numKeys(){return track().length;},
      get isTimeVarying(){return track().length>0;},
      get canVaryOverTime(){return true;},
      keyTime:function(i){
        let tr=track();
        if(!isInt(i)||i<1||i>tr.length) throw Error('Quadro-chave inexistente ('+cfg.name+', índice '+i+')');
        return tr[i-1].frame/fps;
      },
      keyValue:function(i){
        let tr=track();
        if(!isInt(i)||i<1||i>tr.length) throw Error('Quadro-chave inexistente ('+cfg.name+', índice '+i+')');
        return cfg.toAe(tr[i-1][cfg.field]);
      },
      addKey:function(time){
        let f=frameOf(time,p);
        touch();
        AP.set(l,cfg.field,f,engAt(f));
        let tr=track();
        return tr.findIndex(k=>k.frame===f)+1;
      },
      removeKey:function(i){
        let tr=track();
        if(!isInt(i)||i<1||i>tr.length) throw Error('Quadro-chave inexistente ('+cfg.name+', índice '+i+')');
        touch();
        AP.remove(l,cfg.field,tr[i-1].frame);
      },
      nearestKeyIndex:function(time){
        let tr=track();
        if(!tr.length) throw Error('A propriedade "'+cfg.name+'" não tem quadros-chave');
        let f=frameOf(time,p), best=0, bd=Infinity;
        for(let i=0;i<tr.length;i++){let d=Math.abs(tr[i].frame-f);if(d<bd){bd=d;best=i;}}
        return best+1;
      },
      setTemporalEaseAtKey:function(i,inEase,outEase){
        let tr=track();
        if(!isInt(i)||i<1||i>tr.length) throw Error('Quadro-chave inexistente ('+cfg.name+', índice '+i+')');
        touch();
        AP.setCurve(l,cfg.field,tr[i-1].frame,easeAp(inEase,outEase));
      },
      get expression(){l.aeExpressions=l.aeExpressions||{};return exprGet(l.aeExpressions,cfg.name);},
      set expression(v){l.aeExpressions=l.aeExpressions||{};exprSet(l.aeExpressions,cfg.name,v);}
    };
    return prop;
  }
  function vectorProp(l, p, cfgs, opts){
    // cfgs: array de cfgs OU funcao que devolve o array (para campos
    // dinamicos — ex.: Position inclui Z so quando a camada tem Z).
    // opts: {name, matchName, pack(values)->aeArray, unpack(aeArray)->values, extraWarn?}
    const fps=projFps(p);
    function fields(){let arr=typeof cfgs==='function'?cfgs():cfgs;return arr.filter(c=>c.include?c.include():true);}
    function frames(){
      let s=new Set();
      for(let c of fields()) for(let k of AP.track(l,c.field)) s.add(k.frame);
      return [...s].sort((a,b)=>a-b);
    }
    function valuesAt(f){return fields().map(c=>c.toAe(AP.value(apRead(l),c.field,f)));}
    function setAt(f, aeVal, onlyKey){
      let vals=opts.unpack(aeVal);
      touch();
      fields().forEach((c,i)=>{
        if(i>=vals.length) return;
        let v=clampN(c.fromAe(vals[i]),c.range[0],c.range[1]);
        if(!onlyKey){let sv=c.toStatic?c.toStatic(v):v;l[c.staticKey]=sv;}
        if(onlyKey||AP.track(l,c.field).length) AP.set(l,c.field,f,v);
      });
    }
    let prop={
      get name(){return opts.name;},
      get matchName(){return opts.matchName;},
      get value(){return opts.pack(valuesAt(frameNow(p)));},
      set value(v){setAt(frameNow(p),v);},
      setValue:function(v){setAt(frameNow(p),v);return prop;},
      setValueAtTime:function(time,v){setAt(frameOf(time,p),v,true);return prop;},
      valueAtTime:function(time){return opts.pack(valuesAt(frameOf(time,p)));},
      get numKeys(){return frames().length;},
      get isTimeVarying(){return frames().length>0;},
      get canVaryOverTime(){return true;},
      keyTime:function(i){
        let fr=frames();
        if(!isInt(i)||i<1||i>fr.length) throw Error('Quadro-chave inexistente ('+opts.name+', índice '+i+')');
        return fr[i-1]/fps;
      },
      keyValue:function(i){
        let fr=frames();
        if(!isInt(i)||i<1||i>fr.length) throw Error('Quadro-chave inexistente ('+opts.name+', índice '+i+')');
        return opts.pack(valuesAt(fr[i-1]));
      },
      addKey:function(time){
        let f=frameOf(time,p);
        touch();
        for(let c of fields()) AP.set(l,c.field,f,AP.value(apRead(l),c.field,f));
        return frames().indexOf(f)+1;
      },
      removeKey:function(i){
        let fr=frames();
        if(!isInt(i)||i<1||i>fr.length) throw Error('Quadro-chave inexistente ('+opts.name+', índice '+i+')');
        touch();
        for(let c of fields()) AP.remove(l,c.field,fr[i-1]);
      },
      nearestKeyIndex:function(time){
        let fr=frames();
        if(!fr.length) throw Error('A propriedade "'+opts.name+'" não tem quadros-chave');
        let f=frameOf(time,p), best=0, bd=Infinity;
        for(let i=0;i<fr.length;i++){let d=Math.abs(fr[i]-f);if(d<bd){bd=d;best=i;}}
        return best+1;
      },
      setTemporalEaseAtKey:function(i,inEase,outEase){
        let fr=frames();
        if(!isInt(i)||i<1||i>fr.length) throw Error('Quadro-chave inexistente ('+opts.name+', índice '+i+')');
        touch();
        let e=easeAp(inEase,outEase);
        for(let c of fields()) AP.setCurve(l,c.field,fr[i-1],e);
      },
      get expression(){l.aeExpressions=l.aeExpressions||{};return exprGet(l.aeExpressions,opts.name);},
      set expression(v){l.aeExpressions=l.aeExpressions||{};exprSet(l.aeExpressions,opts.name,v);}
    };
    return prop;
  }
  function transformCfgs(l, p){
    let cw=compWH(p)[0], ch=compWH(p)[1];
    return {
      x:{name:'Position',matchName:'ADBE Position',field:'x',staticKey:'x',range:[-100,100],toAe:function(v){return v*cw;},fromAe:function(v){return Number(v)/cw;}},
      y:{name:'Position',matchName:'ADBE Position',field:'y',staticKey:'y',range:[-100,100],toAe:function(v){return v*ch;},fromAe:function(v){return Number(v)/ch;}},
      z:{name:'Position',matchName:'ADBE Position',field:'z',staticKey:'z',range:[-10,10],toAe:function(v){return v*cw/20;},fromAe:function(v){return Number(v)*20/cw;}},
      s:{name:'Scale',matchName:'ADBE Scale',field:'s',staticKey:'scale',range:[0.001,100],toAe:function(v){return v*100;},fromAe:function(v){return Number(v)/100;}},
      sx:{name:'Scale',matchName:'ADBE Scale',field:'sx',staticKey:'sx',range:[0.001,100],toAe:function(v){return v*100;},fromAe:function(v){return Number(v)/100;}},
      sy:{name:'Scale',matchName:'ADBE Scale',field:'sy',staticKey:'sy',range:[0.001,100],toAe:function(v){return v*100;},fromAe:function(v){return Number(v)/100;}},
      rz:{name:'Rotation',matchName:'ADBE Rotation',field:'rz',staticKey:'rot',range:[-36000,36000],toAe:function(v){return v;},fromAe:function(v){return Number(v);},toStatic:function(v){return v*Math.PI/180;}},
      rx:{name:'X Rotation',matchName:'ADBE Rotation X',field:'rx',staticKey:'rx',range:[-360,360],toAe:function(v){return v;},fromAe:function(v){return Number(v);}},
      ry:{name:'Y Rotation',matchName:'ADBE Rotation Y',field:'ry',staticKey:'ry',range:[-360,360],toAe:function(v){return v;},fromAe:function(v){return Number(v);}},
      opacity:{name:'Opacity',matchName:'ADBE Opacity',field:'opacity',staticKey:'alpha',range:[0,1],toAe:function(v){return v*100;},fromAe:function(v){return Number(v)/100;}},
      ax:{name:'Anchor Point',matchName:'ADBE Anchor Point',field:'ax',staticKey:'ax',range:[-100,100],toAe:function(v){return v*cw;},fromAe:function(v){return Number(v)/cw;}},
      ay:{name:'Anchor Point',matchName:'ADBE Anchor Point',field:'ay',staticKey:'ay',range:[-100,100],toAe:function(v){return v*ch;},fromAe:function(v){return Number(v)/ch;}}
    };
  }
  function makeTransformGroup(l, p){
    let cfgs=transformCfgs(l,p);
    function hasZ(){return AP.track(l,'z').length>0||(l.z||0)!==0;}
    function positionProp(){
      let prop=vectorProp(l,p,function(){return hasZ()?[cfgs.x,cfgs.y,cfgs.z]:[cfgs.x,cfgs.y];},{
        name:'Position',matchName:'ADBE Position',
        pack:function(v){return v;},
        unpack:function(v){
          if(!Array.isArray(v)||(v.length!==2&&v.length!==3)) throw Error('Position precisa ser [x, y] ou [x, y, z] em pixels');
          return v.map(Number);
        }
      });
      // [x,y,z] com Z: o campo Z entra via prop escalar (cria o track/static)
      // e as proximas leituras passam a incluir Z.
      let origSet=prop.setValue, origSetAt=prop.setValueAtTime;
      let valDesc=Object.getOwnPropertyDescriptor(prop,'value');
      Object.defineProperty(prop,'value',{get:valDesc.get,set:function(v){prop.setValue(v);}});
      prop.setValue=function(v){
        if(Array.isArray(v)&&v.length===3) scalarProp(l,p,cfgs.z).setValue(v[2]);
        return origSet.call(prop,Array.isArray(v)?[v[0],v[1]]:v);
      };
      prop.setValueAtTime=function(time,v){
        if(Array.isArray(v)&&v.length===3) scalarProp(l,p,cfgs.z).setValueAtTime(time,v[2]);
        return origSetAt.call(prop,time,Array.isArray(v)?[v[0],v[1]]:v);
      };
      return prop;
    }
    function scaleProp(){
      let useXY=AP.track(l,'sx').length>0||AP.track(l,'sy').length>0;
      let fields=useXY?[cfgs.sx,cfgs.sy]:[cfgs.s];
      let prop=vectorProp(l,p,fields,{
        name:'Scale',matchName:'ADBE Scale',
        pack:function(v){return useXY?v:[v[0],v[0]];},
        unpack:function(v){
          if(!Array.isArray(v)||v.length!==2) throw Error('Scale precisa ser [x, y] em %');
          return v.map(Number);
        }
      });
      let origSet=prop.setValue, origSetAt=prop.setValueAtTime;
      function setScale(v, atFrame){
        let arr=Array.isArray(v)?v.map(Number):null;
        if(!arr||arr.length!==2) throw Error('Scale precisa ser [x, y] em %');
        if(Math.abs(arr[0]-arr[1])<1e-6){
          if(atFrame===undefined) origSet.call(prop,v);
          else origSetAt.call(prop,atFrame/fps,v);
          return;
        }
        warn('Escala não uniforme ('+arr[0]+'% × '+arr[1]+'%) — o motor usa escala uniforme (s); sx/sy preservados nas chaves, sem efeito visual');
        touch();
        let f=atFrame===undefined?frameNow(p):atFrame;
        let sv=clampN(arr[0]/100,0.001,100);
        l.scale=sv;
        if(atFrame!==undefined||AP.track(l,'s').length) AP.set(l,'s',f,sv);
        AP.set(l,'sx',f,clampN(arr[0]/100,0.001,100));
        AP.set(l,'sy',f,clampN(arr[1]/100,0.001,100));
      }
      prop.setValue=function(v){setScale(v);return prop;};
      prop.setValueAtTime=function(time,v){setScale(v,frameOf(time,p));return prop;};
      Object.defineProperty(prop,'value',{get:function(){
        if(AP.track(l,'sx').length||AP.track(l,'sy').length)
          return [AP.value(apRead(l),'sx',frameNow(p))*100, AP.value(apRead(l),'sy',frameNow(p))*100];
        let s=AP.value(apRead(l),'s',frameNow(p))*100;return [s,s];
      },set:function(v){setScale(v);}});
      return prop;
    }
    let group={
      name:'Transform',matchName:'ADBE Transform Group',
      get position(){return positionProp();},
      get scale(){return scaleProp();},
      get rotation(){return scalarProp(l,p,cfgs.rz);},
      get rotationZ(){return scalarProp(l,p,cfgs.rz);},
      get rotationX(){return scalarProp(l,p,cfgs.rx);},
      get rotationY(){return scalarProp(l,p,cfgs.ry);},
      get opacity(){return scalarProp(l,p,cfgs.opacity);},
      get anchorPoint(){
        return vectorProp(l,p,[cfgs.ax,cfgs.ay],{
          name:'Anchor Point',matchName:'ADBE Anchor Point',
          pack:function(v){return v;},
          unpack:function(v){
            if(!Array.isArray(v)||v.length!==2) throw Error('Anchor Point precisa ser [x, y] em pixels');
            return v.map(Number);
          }
        });
      },
      get numProperties(){return 8;},
      property:function(name){
        let n=String(name||'').toLowerCase();
        if(n==='position'||n==='adbe position') return group.position;
        if(n==='scale'||n==='adbe scale') return group.scale;
        if(n==='rotation'||n==='adbe rotation') return group.rotation;
        if(n==='z rotation'||n==='adbe rotation z') return group.rotationZ;
        if(n==='x rotation'||n==='adbe rotation x') return group.rotationX;
        if(n==='y rotation'||n==='adbe rotation y') return group.rotationY;
        if(n==='opacity'||n==='adbe opacity') return group.opacity;
        if(n==='anchor point'||n==='adbe anchor point') return group.anchorPoint;
        if(/^\d+$/.test(n)){
          let idx=Number(n);
          let all=[group.position,group.scale,group.rotation,group.opacity,group.anchorPoint,group.rotationX,group.rotationY,group.rotationZ];
          if(idx>=1&&idx<=all.length) return all[idx-1];
        }
        throw Error('Propriedade de Transform desconhecida: "'+name+'"');
      }
    };
    return group;
  }

  // ------------------------------------------------------------ Efeitos
  // conv: {scale, offset, options} — conversao de unidade do AE para o
  // Genesys, vinda do mapa ae-data.js (ex.: Blurriness 0..100 do AE vira
  // radius 0..64 do Genesys com scale 0,064). Quando o parametro e
  // resolvido pelo id do Genesys, scale=1/offset=0. A leitura devolve o
  // valor em unidades do AE (inverso da conversao).
  function convertFxValue(def, v, p, conv){
    conv=conv||{scale:1,offset:0,options:null};
    let cw=compWH(p)[0], ch=compWH(p)[1];
    if(def.tag==='switch'){
      if(typeof v!=='boolean') throw Error('Valor inválido para "'+(def.label||def.id)+'" (precisa ser true/false)');
      return v;
    }
    if(def.tag==='slider'||def.tag==='spinner'){
      if(!isNum(v)) throw Error('Valor inválido para "'+(def.label||def.id)+'" (precisa ser número)');
      v=v*(conv.scale||1)+(conv.offset||0);
      let lo=def.min===undefined?-Infinity:Number(def.min), hi=def.max===undefined?Infinity:Number(def.max);
      v=clampN(v,lo,hi);
      if(def.type==='int') v=Math.round(v);
      return v;
    }
    if(def.tag==='point'){
      if(!Array.isArray(v)||v.length!==2||!v.every(isNum)) throw Error('Valor inválido para "'+(def.label||def.id)+'" (precisa ser [x, y] em pixels)');
      return [clampN(v[0]/cw,0,1), clampN(v[1]/ch,0,1)];
    }
    if(def.tag==='xyz'){
      if(!Array.isArray(v)||v.length!==3||!v.every(isNum)) throw Error('Valor inválido para "'+(def.label||def.id)+'" (precisa ser [x, y, z])');
      return v.slice();
    }
    if(def.tag==='color'){
      if(typeof v==='string'){
        let rgb=hexToRgb(v);
        if(!rgb) throw Error('Cor inválida para "'+(def.label||def.id)+'" (use [r,g,b] 0..1 ou "#RRGGBB")');
        return [rgb[0],rgb[1],rgb[2],1];
      }
      if(Array.isArray(v)&&(v.length===3||v.length===4)&&v.every(isNum))
        return [clampN(v[0],0,1),clampN(v[1],0,1),clampN(v[2],0,1),v.length===4?clampN(v[3],0,1):1];
      throw Error('Cor inválida para "'+(def.label||def.id)+'" (use [r,g,b] 0..1 ou "#RRGGBB")');
    }
    if(def.tag==='selector'){
      let opts=[];
      if(Array.isArray(def.options)) opts=def.options;
      else if(typeof def.options==='string') opts=def.options.split('|');
      else if(typeof def.values==='string') opts=def.values.split('|');
      if(typeof v==='string'){
        // Opcao pelo NOME do AE, via mapa ae-data.js (ex.: Channel "Red" -> 1)
        if(conv.options){
          for(let k of Object.keys(conv.options)){
            if(k.trim().toLowerCase()===v.trim().toLowerCase()) return conv.options[k];
          }
        }
        let idx=opts.findIndex(o=>String(o).trim().toLowerCase()===v.trim().toLowerCase());
        if(idx<0) throw Error('Opção desconhecida para "'+(def.label||def.id)+'": "'+v+'" (opções: '+opts.join(', ')+')');
        return idx;
      }
      if(isInt(v)&&v>=0&&v<opts.length) return v;
      throw Error('Valor inválido para "'+(def.label||def.id)+'" (índice 0..'+(opts.length-1)+' ou nome da opção)');
    }
    if(def.tag==='hue-disc'){
      if(!isNum(v)) throw Error('Valor inválido para "'+(def.label||def.id)+'" (precisa ser número)');
      return v;
    }
    throw unsupported('escrever o parâmetro "'+(def.label||def.id)+'" (tag '+def.tag+' — use o painel de efeitos do editor)');
  }
  function makeFxParamProp(l, p, x, res, d){
    // res: {def, scale, offset, options} — ver resolveFxParam.
    const fps=projFps(p);
    let def=res.def, pid=def.id;
    function toAe(eng){
      if((def.tag==='slider'||def.tag==='spinner')&&isNum(eng))
        return (eng-(res.offset||0))/(res.scale||1);
      return eng;
    }
    function track(){return (x.paramKeys&&x.paramKeys[pid])||[];}
    function animatable(){return ['slider','spinner','switch'].includes(def.tag);}
    function curEng(){
      if(track().length) return host.gpuValue(x,def,frameNow(p));
      return (x.params&&x.params[pid]!==undefined)?x.params[pid]:def.value;
    }
    function curVal(){return toAe(curEng());}
    function setStatic(v){
      touch();
      if(!x.params) x.params={};
      x.params[pid]=v;
      let tr=track();
      if(tr.length){
        let f=frameNow(p), k=tr.find(q=>q.f===f);
        if(k) k.v=v; else {tr.push({f,v}); tr.sort((a,b)=>a.f-b.f);}
      }
    }
    let prop={
      get name(){return def.label||def.name||def.id;},
      get matchName(){return def.id;},
      get value(){return curVal();},
      set value(v){setStatic(convertFxValue(def,v,p,res));},
      setValue:function(v){setStatic(convertFxValue(def,v,p,res));return prop;},
      setValueAtTime:function(time,v){
        if(!animatable()) throw unsupported('quadro-chave no parâmetro "'+(def.label||def.id)+'" (só slider/spinner/switch são animáveis nesta versão)');
        let vv=convertFxValue(def,v,p,res), f=frameOf(time,p);
        touch();
        x.paramKeys=x.paramKeys||{};
        let tr=x.paramKeys[pid]=x.paramKeys[pid]||[];
        let k=tr.find(q=>q.f===f);
        if(k) k.v=vv; else {tr.push({f,v:vv}); tr.sort((a,b)=>a.f-b.f);}
        return prop;
      },
      valueAtTime:function(time){
        if(track().length) return toAe(host.gpuValue(x,def,frameOf(time,p)));
        return toAe((x.params&&x.params[pid]!==undefined)?x.params[pid]:def.value);
      },
      get numKeys(){return track().length;},
      get isTimeVarying(){return track().length>0;},
      get canVaryOverTime(){return animatable();},
      keyTime:function(i){
        let tr=track();
        if(!isInt(i)||i<1||i>tr.length) throw Error('Quadro-chave inexistente ('+(def.label||def.id)+', índice '+i+')');
        return tr[i-1].f/fps;
      },
      keyValue:function(i){
        let tr=track();
        if(!isInt(i)||i<1||i>tr.length) throw Error('Quadro-chave inexistente ('+(def.label||def.id)+', índice '+i+')');
        return toAe(tr[i-1].v);
      },
      addKey:function(time){
        if(!animatable()) throw unsupported('quadro-chave no parâmetro "'+(def.label||def.id)+'" (só slider/spinner/switch são animáveis nesta versão)');
        let f=frameOf(time,p);
        touch();
        x.paramKeys=x.paramKeys||{};
        let tr=x.paramKeys[pid]=x.paramKeys[pid]||[];
        if(!tr.find(q=>q.f===f)) {tr.push({f,v:curEng()}); tr.sort((a,b)=>a.f-b.f);}
        return tr.findIndex(q=>q.f===f)+1;
      },
      removeKey:function(i){
        let tr=track();
        if(!isInt(i)||i<1||i>tr.length) throw Error('Quadro-chave inexistente ('+(def.label||def.id)+', índice '+i+')');
        touch();
        tr.splice(i-1,1);
      },
      nearestKeyIndex:function(time){
        let tr=track();
        if(!tr.length) throw Error('O parâmetro "'+(def.label||def.id)+'" não tem quadros-chave');
        let f=frameOf(time,p), best=0, bd=Infinity;
        for(let i=0;i<tr.length;i++){let dd=Math.abs(tr[i].f-f);if(dd<bd){bd=dd;best=i;}}
        return best+1;
      },
      setTemporalEaseAtKey:function(i,inEase,outEase){
        let tr=track();
        if(!isInt(i)||i<1||i>tr.length) throw Error('Quadro-chave inexistente ('+(def.label||def.id)+', índice '+i+')');
        let e=easeFx(inEase,outEase);
        if(!host.fxEaseOk(e)) throw Error('Curva inválida');
        touch();
        tr[i-1].e=e;
      },
      get expression(){x.aeExpressions=x.aeExpressions||{};return exprGet(x.aeExpressions,pid);},
      set expression(v){x.aeExpressions=x.aeExpressions||{};exprSet(x.aeExpressions,pid,v);}
    };
    return prop;
  }
  // Resolve o parametro por id do Genesys, rotulo do catalogo, indice
  // 1-based OU nome do parametro no AE (via ae-data.js — ex.: "Blurriness"
  // -> radius com scale 0,064). Devolve {def, scale, offset, options}.
  function resolveFxParam(l, x, d, name, matchName){
    let defs=d.params||[];
    function resFor(def, mapEntry){
      return {def, scale:mapEntry?(mapEntry.scale||1):1,
              offset:mapEntry?(mapEntry.offset||0):0,
              options:mapEntry?mapEntry.options||null:null};
    }
    if(typeof name==='number'){
      if(!isInt(name)||name<1||name>defs.length) throw Error('Parâmetro inexistente (índice '+name+')');
      return resFor(defs[name-1],null);
    }
    let n=String(name||'').trim().toLowerCase();
    let def=defs.find(q=>String(q.id||'').toLowerCase()===n)
      ||defs.find(q=>String(q.label||q.name||'').trim().toLowerCase()===n);
    if(def) return resFor(def,null);
    let entry=matchName?effectMap[matchName]:null;
    if(entry&&entry.params){
      for(let k of Object.keys(entry.params)){
        if(k.trim().toLowerCase()===n){
          let m=entry.params[k];
          if(!m||!m.to) throw unsupported('parâmetro "'+name+'" do efeito "'+matchName+'" (sem equivalente no Genesys)');
          if(Array.isArray(m.to)) throw unsupported('parâmetro "'+name+'" do efeito "'+matchName+'" (valor em lista — use o painel de efeitos)');
          let dd=defs.find(q=>q.id===m.to);
          if(!dd) throw Error('Parâmetro inexistente no efeito "'+(d.name||x.id)+'": "'+name+'"');
          return resFor(dd,m);
        }
      }
    }
    throw Error('Parâmetro inexistente no efeito "'+(d.name||x.id)+'": "'+name+'"');
  }
  function wrapEffect(l, p, x, d, matchName){
    let eff={
      get name(){return d.name||x.id;},
      get matchName(){return matchName;},
      get enabled(){return x.enabled!==false;},
      set enabled(v){touch();x.enabled=!!v;},
      get numProperties(){return (d.params||[]).filter(q=>q.tag!=='texture').length;},
      property:function(name){return makeFxParamProp(l,p,x,resolveFxParam(l,x,d,name,matchName),d);},
      remove:function(){
        touch();
        let i=(l.fxStack||[]).indexOf(x);
        if(i>=0) l.fxStack.splice(i,1);
      }
    };
    return eff;
  }
  function addEffect(l, p, matchName){
    if(typeof matchName!=='string'||!matchName.trim()) throw Error('matchName inválido');
    let entry=effectMap[matchName];
    if(!entry){
      if(host.registerRequest) host.registerRequest(matchName,matchName,'','jsx');
      throw unsupported('efeito "'+matchName+'" (sem equivalente no Genesys — pedido registrado em Pedidos de efeitos)');
    }
    if(entry.layer) throw unsupported('efeito "'+matchName+'" é transformação de camada, não efeito (use layer.transform)');
    let def=host.gpuById.get(entry.id);
    if(!def||!host.supportedFx.has(entry.id)||!host.canRun(def)){
      if(host.registerRequest) host.registerRequest(matchName,matchName,'','jsx');
      throw unsupported('efeito "'+matchName+'" ('+(def?'indisponível neste aparelho':'sem implementação no motor')+' — pedido registrado em Pedidos de efeitos)');
    }
    touch();
    l.fxStack=l.fxStack||[];
    let x={id:entry.id,enabled:true,params:host.gpuDefaults(entry.id),paramKeys:{}};
    l.fxStack.push(x);
    return wrapEffect(l,p,x,def,matchName);
  }
  function makeEffectsGroup(l, p){
    let group={
      name:'Effects',matchName:'ADBE Effect Parade',
      addProperty:function(matchName){return addEffect(l,p,matchName);},
      get numProperties(){return (l.fxStack||[]).length;},
      property:function(name){
        if(typeof name==='number'){
          let x=(l.fxStack||[])[name-1];
          if(!x) throw Error('Efeito inexistente (índice '+name+')');
          let def=host.gpuById.get(x.id);
          let mn=Object.keys(effectMap).find(k=>effectMap[k].id===x.id)||x.id;
          return wrapEffect(l,p,x,def||{id:x.id,name:x.id,params:[]},mn);
        }
        let n=String(name||'').trim();
        let entry=effectMap[n];
        if(entry){
          let x=(l.fxStack||[]).find(e=>e.id===entry.id);
          if(!x) throw Error('O efeito "'+n+'" não está aplicado nesta camada — use Effects.addProperty("'+n+'") primeiro');
          let def=host.gpuById.get(entry.id);
          return wrapEffect(l,p,x,def||{id:entry.id,name:entry.id,params:[]},n);
        }
        let def=host.gpuById.get(n);
        let x=(l.fxStack||[]).find(e=>e.id===n);
        if(x) return wrapEffect(l,p,x,def||{id:n,name:n,params:[]},n);
        let byName=(l.fxStack||[]).find(e=>{let dd=host.gpuById.get(e.id);return dd&&String(dd.name||'').toLowerCase()===n.toLowerCase();});
        if(byName){
          let dd=host.gpuById.get(byName.id);
          let mn=Object.keys(effectMap).find(k=>effectMap[k].id===byName.id)||byName.id;
          return wrapEffect(l,p,byName,dd||{id:byName.id,name:byName.id,params:[]},mn);
        }
        throw unsupported('efeito "'+n+'" (sem equivalente no Genesys ou nome desconhecido — use o matchName do AE, ex.: "ADBE Gaussian Blur 2")');
      }
    };
    return group;
  }

  // ------------------------------------------------------------ Texto
  function makeTextDocument(l){
    return {
      get text(){return l.text||'';},
      set text(v){touch();l.text=String(v==null?'':v).replace(/[<>]/g,'').slice(0,1000);},
      get fontSize(){return l.size||32;},
      set fontSize(v){if(!isNum(v)||v<4||v>400) throw Error('Tamanho de texto inválido (4..400)');touch();l.size=v;},
      get font(){return l.font||'system-ui';},
      set font(v){touch();l.font=mapFont(v);},
      get fillColor(){return hexToRgb(l.color||'#ffffff')||[1,1,1];},
      set fillColor(v){
        let h=Array.isArray(v)?rgbToHex(v):String(v);
        if(!/^#[0-9a-f]{6}$/i.test(h||'')) throw Error('Cor inválida (use [r,g,b] 0..1 ou "#RRGGBB")');
        touch();l.color=h;
      },
      toString:function(){return l.text||'';}
    };
  }
  function applyTextDocument(l, doc){
    if(!doc||typeof doc!=='object') throw Error('sourceText precisa ser um TextDocument {text, fontSize, font, fillColor}');
    let d=makeTextDocument(l);
    if(doc.text!==undefined) d.text=doc.text;
    if(doc.fontSize!==undefined) d.fontSize=doc.fontSize;
    if(doc.font!==undefined) d.font=doc.font;
    if(doc.fillColor!==undefined) d.fillColor=doc.fillColor;
  }
  function makeTextProperty(l, p){
    let prop={
      name:'Source Text',matchName:'ADBE Text Document',
      get value(){return makeTextDocument(l);},
      set value(doc){applyTextDocument(l,doc);},
      setValue:function(doc){applyTextDocument(l,doc);return prop;},
      setValueAtTime:function(time,doc){
        applyTextDocument(l,doc);
        warn('Texto sem quadros-chave no Genesys — sourceText aplicado como valor estático');
        return prop;
      },
      valueAtTime:function(){return makeTextDocument(l);},
      get numKeys(){return 0;},
      get isTimeVarying(){return false;},
      get canVaryOverTime(){return false;},
      keyTime:function(){throw unsupported('quadros-chave de texto');},
      keyValue:function(){throw unsupported('quadros-chave de texto');},
      addKey:function(){throw unsupported('quadros-chave de texto');},
      removeKey:function(){throw unsupported('quadros-chave de texto');},
      nearestKeyIndex:function(){throw Error('A propriedade "Source Text" não tem quadros-chave');},
      setTemporalEaseAtKey:function(){throw unsupported('quadros-chave de texto');},
      get expression(){l.aeExpressions=l.aeExpressions||{};return exprGet(l.aeExpressions,'Source Text');},
      set expression(v){l.aeExpressions=l.aeExpressions||{};exprSet(l.aeExpressions,'Source Text',v);}
    };
    return prop;
  }

  // ------------------------------------------------------------ Camada
  function shiftKeys(l, offsetFrames){
    if(!offsetFrames) return;
    for(let k of (l.keys||[])) k.frame=Math.max(0,(k.frame||0)+offsetFrames);
    for(let e of (l.fxStack||[])) for(let track of Object.values(e.paramKeys||{})) for(let k of track) k.f=Math.max(0,(k.f||0)+offsetFrames);
  }
  function wrapLayer(l, p){
    if(layerCache.has(l)) return layerCache.get(l);
    let layer={
      get name(){return l.name;},
      set name(v){touch();l.name=cleanName(v)||l.name;},
      get index(){return p.layers.indexOf(l)+1;},
      get type(){return l.type;},
      get inPoint(){return l.start||0;},
      set inPoint(v){
        if(!isNum(v)||v<0) throw Error('inPoint inválido');
        touch();
        let off=Math.round((v-(l.start||0))*projFps(p));
        shiftKeys(l,off);
        l.start=v;
      },
      get outPoint(){return (l.start||0)+(l.dur||0);},
      set outPoint(v){
        if(!isNum(v)||v<=(l.start||0)) throw Error('outPoint inválido (precisa ser maior que inPoint)');
        touch();
        l.dur=v-(l.start||0);
      },
      get startTime(){return l.start||0;},
      set startTime(v){layer.inPoint=v;},
      get duration(){return l.dur||0;},
      set duration(v){
        if(!isNum(v)||v<=0) throw Error('Duração inválida');
        touch();
        l.dur=Math.max(v,1/projFps(p));
      },
      get enabled(){return l.visible!==false;},
      set enabled(v){touch();l.visible=!!v;},
      get visible(){return l.visible!==false;},
      set visible(v){touch();l.visible=!!v;},
      get parent(){
        if(!l.apParent) return null;
        let pl=p.layers.find(x=>x.id===l.apParent);
        return pl?wrapLayer(pl,p):null;
      },
      set parent(v){
        if(v===null||v===undefined){touch();l.apParent=null;return;}
        let raw=v&&LAYER_RAW.get(v);
        if(!raw) throw Error('parent precisa ser uma Layer (ou null)');
        if(!AP.canParent(p.layers,l,raw.id)) throw Error('Não foi possível vincular ao pai (ciclo ou tipo incompatível)');
        touch();
        l.apParent=raw.id;
      },
      get transform(){return makeTransformGroup(l,p);},
      get Effects(){return makeEffectsGroup(l,p);},
      effect:function(name){return makeEffectsGroup(l,p).property(name);},
      property:function(name){
        let n=String(name||'').trim();
        let ln=n.toLowerCase();
        if(ln==='transform'||ln==='adbe transform group') return layer.transform;
        if(ln==='effects'||ln==='adbe effect parade') return layer.Effects;
        if(ln==='position'||ln==='adbe position') return layer.transform.position;
        if(ln==='scale'||ln==='adbe scale') return layer.transform.scale;
        if(ln==='rotation'||ln==='adbe rotation') return layer.transform.rotation;
        if(ln==='z rotation'||ln==='adbe rotation z') return layer.transform.rotationZ;
        if(ln==='x rotation'||ln==='adbe rotation x') return layer.transform.rotationX;
        if(ln==='y rotation'||ln==='adbe rotation y') return layer.transform.rotationY;
        if(ln==='opacity'||ln==='adbe opacity') return layer.transform.opacity;
        if(ln==='anchor point'||ln==='adbe anchor point') return layer.transform.anchorPoint;
        if(ln==='source text'||ln==='adbe text document'){
          if(l.type!=='text') throw unsupported('sourceText em camada que não é texto');
          return makeTextProperty(l,p);
        }
        if(ln==='masks'||ln==='adbe mask parade') throw unsupported('máscaras — o Genesys não tem máscaras');
        if(ln==='audio'||ln==='adbe audio group') throw unsupported('áudio por script (níveis de áudio não são editáveis por script nesta versão)');
        if(ln==='marker'||ln==='adbe marker') throw unsupported('marcadores');
        if(ln==='material options'||ln==='adbe material options') throw unsupported('opções de material 3D');
        if(ln==='point of interest'||ln==='zoom') throw unsupported('"'+n+'" da câmera — Ponto de Interesse e Zoom não têm equivalente no Genesys');
        return makeEffectsGroup(l,p).property(n);
      },
      get sourceText(){
        if(l.type!=='text') throw unsupported('sourceText em camada que não é texto');
        return makeTextProperty(l,p);
      },
      get threeDLayer(){return l.type==='cam';},
      set threeDLayer(v){if(v) throw unsupported('ativar 3D por script — o Genesys não distingue camada 2D/3D (rotação X/Y e Z existem em toda camada)');},
      get blendingMode(){return 'Normal';},
      set blendingMode(v){if(String(v)!=='Normal') throw unsupported('modo de mesclagem "'+v+'" — o Genesys sempre mistura como Normal');},
      get locked(){return false;},
      set locked(v){if(v) throw unsupported('travar camada por script');},
      get shy(){return false;},
      set shy(v){if(v) throw unsupported('ocultar camada no timeline por script');},
      get guideLayer(){return false;},
      set guideLayer(v){if(v) throw unsupported('camada-guia por script');},
      get audioEnabled(){return l.type==='audio';},
      set audioEnabled(v){if(!v&&l.type==='audio') throw unsupported('desativar áudio por script');if(v&&l.type!=='audio') throw unsupported('ativar áudio em camada que não é áudio');},
      get selected(){return host.selectedId()===l.id;},
      set selected(v){if(v) host.setSelected(l.id); else if(host.selectedId()===l.id) host.setSelected(null);},
      moveToBeginning:function(){touch();let ls=p.layers,i=ls.indexOf(l);if(i>0){ls.splice(i,1);ls.unshift(l);}return layer;},
      moveToEnd:function(){touch();let ls=p.layers,i=ls.indexOf(l);if(i>=0&&i<ls.length-1){ls.splice(i,1);ls.push(l);}return layer;},
      moveBefore:function(other){
        let raw=other&&LAYER_RAW.get(other);
        if(!raw) throw Error('moveBefore precisa de uma Layer');
        touch();
        let ls=p.layers,i=ls.indexOf(l),j=ls.indexOf(raw);
        if(i<0||j<0) throw Error('Camadas de comps diferentes');
        ls.splice(i,1);j=ls.indexOf(raw);ls.splice(j,0,l);return layer;
      },
      moveAfter:function(other){
        let raw=other&&LAYER_RAW.get(other);
        if(!raw) throw Error('moveAfter precisa de uma Layer');
        touch();
        let ls=p.layers,i=ls.indexOf(l),j=ls.indexOf(raw);
        if(i<0||j<0) throw Error('Camadas de comps diferentes');
        ls.splice(i,1);j=ls.indexOf(raw);ls.splice(j+1,0,l);return layer;
      },
      duplicate:function(){
        touch();
        let copy=JSON.parse(JSON.stringify(l));
        copy.id=host.newLayerId();
        copy.name=(l.name||'Camada')+' cópia';
        copy.keys=JSON.parse(JSON.stringify(l.keys||[]));
        copy.fxStack=JSON.parse(JSON.stringify(l.fxStack||[]));
        let i=p.layers.indexOf(l);
        p.layers.splice(i+1,0,copy);
        return wrapLayer(copy,p);
      },
      remove:function(){
        touch();
        let i=p.layers.indexOf(l);
        if(i>=0) p.layers.splice(i,1);
        if(host.selectedId()===l.id) host.setSelected(null);
      }
    };
    LAYER_RAW.set(layer,l);
    layerCache.set(l,layer);
    return layer;
  }
  function makeLayerCollection(p){
    function items(){return p.layers||[];}
    function wrap(l){return wrapLayer(l,p);}
    return makeCollection(items,wrap,{
      byName:function(name){
        let l=(p.layers||[]).find(x=>x.name===name);
        if(!l) throw Error('Camada inexistente: "'+name+'"');
        return wrapLayer(l,p);
      },
      addNull:function(){
        touch();
        return wrapLayer(host.addLayer(p,{type:'null',name:uniqueName(p,'Nulo')}),p);
      },
      addText:function(text){
        touch();
        return wrapLayer(host.addLayer(p,{type:'text',name:uniqueName(p,'Texto'),text:String(text==null?'':text).replace(/[<>]/g,'').slice(0,1000),size:32,font:'system-ui',color:'#ffffff'}),p);
      },
      addSolid:function(color,name,width,height,pixelAspect){
        touch();
        let h=Array.isArray(color)?rgbToHex(color):String(color||'');
        if(!/^#[0-9a-f]{6}$/i.test(h||'')) throw Error('Cor inválida para addSolid (use [r,g,b] 0..1 ou "#RRGGBB")');
        warn('addSolid: largura/altura do sólido sem equivalente no Genesys (a forma usa o tamanho da camada)');
        return wrapLayer(host.addLayer(p,{type:'shape',shape:host.rectShapeIndex,name:cleanName(name)||uniqueName(p,'Sólido'),color:h}),p);
      },
      addShape:function(){
        touch();
        return wrapLayer(host.addLayer(p,{type:'shape',shape:host.rectShapeIndex,name:uniqueName(p,'Forma'),color:'#ffffff'}),p);
      },
      addCamera:function(name,centerPoint){
        touch();
        if(centerPoint!==undefined) warn('addCamera: centro da câmera sem equivalente (a câmera usa o centro da comp)');
        return wrapLayer(host.addLayer(p,{type:'cam',name:cleanName(name)||uniqueName(p,'Câmera')}),p);
      },
      addLight:function(name){
        touch();
        warn('addLight: luz do AE sem equivalente no Genesys — criada como nulo de controle');
        return wrapLayer(host.addLayer(p,{type:'null',name:cleanName(name)||uniqueName(p,'Luz')}),p);
      },
      add:function(footageItem){
        let rec=footageItem&&FOOTAGE_REC.get(footageItem);
        if(!rec) throw Error('layers.add só aceita um FootageItem de app.project.importFile');
        touch();
        let kind=rec.kind;
        let l=host.addLayer(p,{type:kind==='audio'?'audio':'media',name:cleanName(rec.name)||uniqueName(p,'Mídia'),
          mediaKind:kind,mediaId:null,mediaOffset:0,
          aePendingMedia:{name:rec.name,bytes:rec.bytes,kind}});
        ctx.pendingMedia.push({layer:l,name:rec.name,bytes:rec.bytes,kind});
        return wrapLayer(l,p);
      }
    });
  }

  // ------------------------------------------------------------ Comp / Projeto
  function wrapProject(p){
    if(projectCache.has(p)) return projectCache.get(p);
    let comp={
      get name(){return p.name;},
      set name(v){touch();p.name=cleanName(v)||p.name;host.save();},
      get width(){return compWH(p)[0];},
      set width(v){throw unsupported('alterar a largura da comp por script (crie outra comp com addComp)');},
      get height(){return compWH(p)[1];},
      set height(v){throw unsupported('alterar a altura da comp por script (crie outra comp com addComp)');},
      get duration(){
        if(typeof p.aeDuration==='number'&&p.aeDuration>0) return p.aeDuration;
        return projDur(p);
      },
      set duration(v){
        if(!isNum(v)||v<=0) throw Error('Duração inválida');
        touch();p.aeDuration=v;host.save();
      },
      get frameRate(){return projFps(p);},
      set frameRate(v){
        if(!isInt(v)||v<1||v>120) throw Error('FPS inválido (1..120)');
        touch();p.fps=v;host.save();
      },
      get bgColor(){
        if(p.bg==='transparent') return [0,0,0,1];
        return hexToRgb(p.bg)||[0,0,0,1];
      },
      set bgColor(v){
        touch();
        if(v==='transparent'){p.bg='transparent';}
        else{
          let h=Array.isArray(v)?rgbToHex(v):String(v);
          if(!/^#[0-9a-f]{6}$/i.test(h||'')) throw Error('Cor inválida (use [r,g,b] 0..1 ou "#RRGGBB")');
          p.bg=h;
        }
        host.save();
      },
      get layers(){return makeLayerCollection(p);},
      layer:function(i){
        if(typeof i==='string'){
          let idx=(p.layers||[]).findIndex(x=>x.name===i);
          if(idx<0) throw Error('Camada inexistente: "'+i+'"');
          return wrapLayer(p.layers[idx],p);
        }
        return makeLayerCollection(p).item(i);
      },
      get numLayers(){return (p.layers||[]).length;},
      get activeLayer(){
        let id=host.selectedId();
        if(!id) return null;
        let l=(p.layers||[]).find(x=>x.id===id);
        return l?wrapLayer(l,p):null;
      },
      duplicate:function(){
        touch();
        let np=host.duplicateProject(p.id);
        return wrapProject(np);
      },
      remove:function(){
        if(host.activeProject()===p) throw unsupported('remover a comp aberta por script (feche o projeto no editor primeiro)');
        touch();
        host.deleteProject(p.id);
      },
      openInViewer:function(){throw unsupported('openInViewer — o editor já mostra a comp aberta');}
    };
    PROJECT_RAW.set(comp,p);
    projectCache.set(p,comp);
    return comp;
  }
  function makeFootageItem(rec){
    let item={
      get name(){return rec.name;},
      get width(){return rec.width||0;},
      get height(){return rec.height||0;},
      get duration(){return rec.duration||0;},
      get file(){return rec.fileObj||null;},
      get mainSource(){return {file:rec.fileObj||null,name:rec.name};},
      get typeName(){return 'Footage';},
      get id(){return rec.id;}
    };
    FOOTAGE_REC.set(item,rec);
    return item;
  }
  function resolveVirtualFile(fileArg){
    if(fileArg&&typeof fileArg==='object'&&FILE_REC.has(fileArg)){
      let rec=FILE_REC.get(fileArg);
      if(!rec) throw unsupported('importFile de "'+(fileArg.name||'?')+'" — só arquivos entregues ao script (File) podem ser importados; use o seletor de mídia do editor');
      return rec;
    }
    if(typeof fileArg==='string'){
      let base=fileArg.replace(/\\/g,'/').split('/').pop().toLowerCase();
      let rec=null;
      ctx.files.forEach(v=>{if(String(v.name||'').replace(/\\/g,'/').split('/').pop().toLowerCase()===base) rec=v;});
      if(!rec) throw unsupported('importFile de "'+fileArg+'" — só arquivos entregues ao script podem ser importados; use o seletor de mídia do editor');
      return rec;
    }
    throw Error('importFile precisa de um File (ex.: app.project.importFile({file: new File("video.mp4")}))');
  }
  function importFile(io){
    let fileArg=io&&io.file!==undefined?io.file:io;
    let rec=resolveVirtualFile(fileArg);
    touch();
    let kind=guessMediaKind(rec.name);
    let fileObj=(fileArg&&typeof fileArg==='object'&&FILE_REC.has(fileArg))?fileArg:null;
    let footageRec={id:host.newId('ft'),name:rec.name,kind,bytes:rec.bytes,width:0,height:0,duration:0,fileObj};
    let p=host.activeProject();
    if(p){p.aeFootage=p.aeFootage||[];p.aeFootage.push(footageRec);}
    warn('importFile: "'+rec.name+'" registrado como footage — a mídia é decodificada ao fim da execução do script (use comp.layers.add(footage) para criar a camada)');
    return makeFootageItem(footageRec);
  }
  function addComp(name, width, height, pixelAspect, duration, frameRate){
    if(typeof name!=='string'||!name.trim()) throw Error('Nome de comp inválido');
    if(!isNum(width)||width<=0||!isNum(height)||height<=0) throw Error('Dimensões inválidas para addComp');
    let fps=frameRate===undefined?30:frameRate;
    if(!isInt(fps)||fps<1||fps>120) throw Error('FPS inválido (1..120)');
    let ar=width/height;
    let ratio='16:9', bd=Infinity;
    const RATIOS_AE={'16:9':[16,9],'9:16':[9,16],'4:5':[4,5],'1:1':[1,1],'4:3':[4,3]};
    for(let k of Object.keys(RATIOS_AE)){
      let d=Math.abs(ar-RATIOS_AE[k][0]/RATIOS_AE[k][1]);
      if(d<bd){bd=d;ratio=k;}
    }
    let res='1080p';
    for(let r of ['180','270','360','480','540','720','1080','1440','2160']){
      if(Number(r)<=Math.min(width,height)) res=r+'p';
    }
    touch();
    let p=host.newProject({name:cleanName(name),ratio,res,fps,bg:'#000000'});
    if(isNum(duration)&&duration>0) p.aeDuration=duration;
    if(pixelAspect!==undefined&&Number(pixelAspect)!==1)
      warn('addComp: pixelAspect '+pixelAspect+' sem equivalente no Genesys (pixels sempre quadrados)');
    host.save();
    return wrapProject(p);
  }

  // ------------------------------------------------------------ app / project
  let projectObj={
    get items(){
      return makeCollection(function(){return host.projects();},wrapProject,{
        addComp:function(name,width,height,pixelAspect,duration,frameRate){
          return addComp(name,width,height,pixelAspect,duration,frameRate);
        }
      });
    },
    get numItems(){return host.projects().length;},
    item:function(i){return projectObj.items.item(i);},
    addComp:function(name,width,height,pixelAspect,duration,frameRate){
      return addComp(name,width,height,pixelAspect,duration,frameRate);
    },
    importFile:function(io){return importFile(io);},
    get activeItem(){
      let p=host.activeProject();
      return p?wrapProject(p):null;
    },
    save:function(){host.save();return true;},
    close:function(){throw unsupported('fechar projeto por script (feche no editor)');},
    get file(){return null;},
    get bitsPerChannel(){return 8;}
  };
  let app={
    get version(){return SCRIPT_VERSION;},
    get name(){return 'Genesys';},
    get buildName(){return 'Genesys';},
    get isoLanguage(){return 'pt-BR';},
    get project(){return projectObj;},
    get activeItem(){return projectObj.activeItem;},
    newProject:function(){
      touch();
      let p=host.newProject({name:'Novo projeto',ratio:'16:9',res:'1080p',fps:30,bg:'#000000'});
      host.save();
      return wrapProject(p);
    },
    beginUndoGroup:function(){if(ctx.undoDepth===0) touch();ctx.undoDepth++;},
    endUndoGroup:function(){
      if(ctx.undoDepth<=0) throw Error('endUndoGroup sem beginUndoGroup');
      ctx.undoDepth--;
    },
    open:function(){throw unsupported('app.open — abra o projeto no editor');},
    quit:function(){throw unsupported('app.quit — o Genesys não fecha por script');},
    executeCommand:function(){throw unsupported('app.executeCommand');}
  };
  return app;
}

window.AeScript={
  runScript, executeCore, prepareSource, compileScript,
  listScripts, getScript, installScript, removeScript,
  createApp, SCRIPT_VERSION, SCRIPTS_KEY,
  // expostos para teste (harness Node):
  _locateSyntaxError:locateSyntaxError, _extractErrorLine:extractErrorLine,
  _easeAp:easeAp, _easeFx:easeFx
};
if(typeof module!=='undefined') module.exports=window.AeScript;
})();
"""


API_V18_HELPERS = r"""// V18: motor de scripts + API do After Effects (ExtendScript).
// O executor e a API vivem em ui/ae-script.js (window.AeScript, carregado
// antes deste arquivo); aqui fica so a cola com o motor (projetos, camadas,
// undo, refresh, GM.importBlob) e os RPCs. A midia importada por script usa
// GM.importBlob (que cria uma camada temporaria): os campos de midia sao
// transferidos para a camada placeholder e a temporaria e removida — o
// mediaId e o mesmo nos dois casos (mesmo padrao do relink da V17).
// O script roda no mesmo WebView do motor: o sandbox e cooperativo (ver
// GENESYS_V18.md §3) — a API expoe so o que o AeScript permite; nada aqui
// da ao script acesso a GenesysNativeApi, fetch ou arquivos do aparelho.
  function aeScriptHost(){
    return {
      AP, gpuById, supportedFx, canRun, gpuDefaults, gpuValue, fxEaseOk,
      rectShapeIndex:SH.findIndex(s=>s[0]==='Retângulo'), compSize,
      projects:()=>S.projects,
      activeProject:()=>proj(),
      openProject(id){openProject(id);},
      newProject(s){validateSettings(s);let p={id:newId(),name:text(s.name),ratio:s.ratio,res:s.res,fps:s.fps,bg:s.bg,kind:'project',updatedAt:Date.now(),dur:0,size:'0KB',layers:[]};S.projects.push(p);try{persist()}catch(e){S.projects.pop();throw e}openProject(p.id);return p;},
      deleteProject(id){let p=findProject(id);if(proj()===p)throw Error('Feche o projeto antes de excluir');let i=S.projects.indexOf(p);S.projects.splice(i,1);try{persist()}catch(e){S.projects.splice(i,0,p);throw e}},
      duplicateProject(id){let p=clean(findProject(id));p.id=newId();p.name=p.name+' (cópia)';p.updatedAt=Date.now();S.projects.push(p);try{persist()}catch(e){S.projects.pop();throw e}return p;},
      addLayer(p,o){let l=Object.assign({id:'L'+Date.now()+Math.random().toString(36).slice(2,8),x:.5,y:.5,start:0,dur:5,visible:true,fx:[],color:'#ffffff',alpha:1,scale:1,rot:0,skew:0,keys:[],fxStack:[]},o);p.layers.push(l);return l;},
      pushUndo, save:persist,
      currentTime:()=>t,
      selectedId:()=>sel,
      setSelected(id){sel=id;},
      registerRequest:(m,n,c,s)=>AeImport.registerRequest(m,n,c,s),
      newId:(pfx)=>(pfx||'p')+(crypto.randomUUID?.()||Date.now()+'-'+Math.random()),
      newLayerId:()=>'L'+Date.now()+Math.random().toString(36).slice(2,8),
      importMedia:async (name,bytes,kind)=>{
        let blob=new Blob([bytes],{type:''});
        let tmp=await GM.importBlob(blob,kind,name);
        let p=proj();
        let i=p.layers.indexOf(tmp);if(i>=0)p.layers.splice(i,1);
        if(sel===tmp.id)sel=null;
        return {mediaId:tmp.mediaId,mediaKind:tmp.mediaKind,sourceDuration:tmp.sourceDuration};
      }
    };
  }
  async function aeRunScript(a,isEval){
    if(typeof a.code!=='string'||!a.code.trim()) throw Error('Script vazio');
    if(a.code.length>600000) throw Error('Script muito grande (máx. ~512 KB)');
    let files=[];
    for(let f of (Array.isArray(a.files)?a.files:[]).slice(0,10)){
      if(!f||typeof f.name!=='string'||typeof f.data!=='string') continue;
      if(f.data.length>5400000) throw Error('Arquivo "'+f.name+'" muito grande (máx. 4 MB)');
      files.push({name:f.name,data:f.data,mime:String(f.mime||'')});
    }
    let host=aeScriptHost();
    let result=await AeScript.runScript({name:isEval?'eval.jsx':aeFileName(a,'script.jsx'),code:a.code,files,host,eval:isEval});
    let state=refresh();
    return {result,state};
  }
"""


API_V18_RPCS = r"""    'ae.runScript':a=>aeRunScript(a,false),
    'ae.evalScript':a=>aeRunScript(a,true),
    'ae.listScripts':()=>({scripts:AeScript.listScripts()}),
    'ae.getScript':a=>{let s=AeScript.getScript(a.name);if(!s)throw Error('Script inexistente');return s;},
    'ae.installScript':a=>{if(typeof a.code!=='string')throw Error('Script inválido');return {scripts:AeScript.installScript(a.name,a.code)};},
    'ae.removeScript':a=>({scripts:AeScript.removeScript(a.name)}),
"""


KT_V18_STATE = r""";var aeScriptOpen by remember{mutableStateOf(false)};var aeScripts by remember{mutableStateOf<JSONArray?>(null)};var aeScriptOutput by remember{mutableStateOf("")};var aeScriptText by remember{mutableStateOf("")};var aeScriptName by remember{mutableStateOf("")}"""


KT_V18_PICKERS = r"""    // V18: motor de scripts do After Effects (.jsx). O arquivo vai como
    // texto num unico RPC (ae.installScript, max. 512 KB — scripts .jsx
    // tipicos tem poucos KB; o AutoSway tem ~100 KB). A execucao e
    // ae.runScript {name, code}; a lista vem de ae.listScripts (o motor
    // guarda os instalados em localStorage, como os Pedidos da V16).
    // O .jsxbin compilado NAO executa: o motor rejeita com mensagem clara.
    val aeScriptPicker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){ uri:Uri? ->
        if(uri!=null){run{
            val resolver=context.contentResolver
            val name=withContext(Dispatchers.IO){resolver.query(uri,arrayOf(OpenableColumns.DISPLAY_NAME),null,null,null)?.use{if(it.moveToFirst())it.getString(0) else null}?: "script.jsx"}
            val bytes=withContext(Dispatchers.IO){resolver.openInputStream(uri)?.use{it.readBytes()}?:error("Não foi possível ler o arquivo")}
            if(bytes.size>2*1024*1024)error("Script muito grande (máx. 2 MB)")
            val code=withContext(Dispatchers.Default){String(bytes,Charsets.UTF_8)}
            val r=client.rpc("ae.installScript",args("name" to name,"code" to code)) as JSONObject
            aeScripts=r.optJSONArray("scripts")
            aeScriptName=name;aeScriptText=code
            aeScriptOutput="Script \""+name+"\" instalado ("+code.lines().size.toString()+" linhas). Toque em Executar para rodar."
            aeScriptOpen=true
        }}
    }
    fun pickJsx(){if(busy||!ready)return;aeScriptPicker.launch(arrayOf("*/*"))}
    fun runAeScript(name:String,code:String){run{
        val r=client.rpc("ae.runScript",args("name" to name,"code" to code)) as JSONObject
        aeScriptOutput=aeScriptReportText(r.optJSONObject("result")?:r)
        refresh()
    }}
"""


KT_V18_EFFECTS_BUTTON = r"""
                        Button(onClick={run{val r=client.rpc("ae.listScripts") as JSONObject;aeScripts=r.optJSONArray("scripts");aeScriptOpen=true}},modifier=Modifier.fillMaxWidth().padding(top=8.dp),enabled=!busy,colors=ButtonDefaults.buttonColors(containerColor=Am.Button,contentColor=Am.OnDark)){Text("Scripts do AE",fontSize=12.sp)}"""


KT_V18_MENU = r"""TextButton(onClick={dismiss();run{val r=client.rpc("ae.listScripts") as JSONObject;aeScripts=r.optJSONArray("scripts");aeScriptOpen=true}},enabled=ready&&!busy){Text("Scripts do AE")}"""


KT_V18_DIALOGS = r"""
    if(aeScriptOpen){AlertDialog(onDismissRequest={aeScriptOpen=false},title={Text("Scripts do AE")},text={Column(Modifier.verticalScroll(rememberScrollState())){
        Text("Scripts ExtendScript (.jsx) rodam no motor com a API do After Effects (app.project, comps, camadas, efeitos, keyframes). O .jsxbin compilado não executa — use o .jsx fonte. As expressões são guardadas sem avaliar (o avaliador é V20).",fontSize=13.sp)
        val list=aeScripts?.objects()?:emptyList()
        if(list.isEmpty())Text("Nenhum script instalado.",fontSize=13.sp) else list.forEach{s->Row(verticalAlignment=Alignment.CenterVertically){
            Text(s.optString("name"),Modifier.weight(1f),fontSize=13.sp)
            TextButton(onClick={run{val g=client.rpc("ae.getScript",args("name" to s.optString("name"))) as JSONObject;aeScriptName=g.optString("name");aeScriptText=g.optString("code")}},enabled=!busy){Text("Editar",fontSize=12.sp)}
            TextButton(onClick={run{val g=client.rpc("ae.getScript",args("name" to s.optString("name"))) as JSONObject;runAeScript(g.optString("name"),g.optString("code"))}},enabled=!busy){Text("Executar",fontSize=12.sp)}
            TextButton(onClick={run{val r=client.rpc("ae.removeScript",args("name" to s.optString("name"))) as JSONObject;aeScripts=r.optJSONArray("scripts")}},enabled=!busy){Text("Remover",fontSize=12.sp)}
        }}
        TextButton(onClick={pickJsx()},enabled=!busy){Text("Instalar .jsx…")}
        OutlinedTextField(aeScriptName,{aeScriptName=it},singleLine=true,label={Text("Nome (.jsx)")},modifier=Modifier.fillMaxWidth().padding(top=8.dp))
        OutlinedTextField(aeScriptText,{aeScriptText=it},label={Text("Código do script")},modifier=Modifier.fillMaxWidth().padding(top=8.dp))
        Row{TextButton(onClick={if(aeScriptText.isNotBlank())runAeScript(if(aeScriptName.isBlank())"script.jsx" else aeScriptName,aeScriptText)},enabled=!busy&&aeScriptText.isNotBlank()){Text("Executar")};TextButton(onClick={run{val r=client.rpc("ae.installScript",args("name" to if(aeScriptName.isBlank())"script.jsx" else aeScriptName,"code" to aeScriptText)) as JSONObject;aeScripts=r.optJSONArray("scripts");aeScriptOutput="Script \""+aeScriptName+"\" salvo."}},enabled=!busy&&aeScriptText.isNotBlank()){Text("Salvar")}}
        if(aeScriptOutput.isNotEmpty())Text(aeScriptOutput,fontSize=12.sp,modifier=Modifier.padding(top=8.dp))
    }},confirmButton={TextButton(onClick={aeScriptOpen=false}){Text("Fechar")}})}"""


KT_V18_REPORTTEXT = r"""/** V18: formata o resultado da execucao de um script .jsx. */
private fun aeScriptReportText(rep:JSONObject):String{
    val b=StringBuilder()
    if(rep.optBoolean("ok",false))b.append("Script \""+rep.optString("name")+"\" rodou sem erro.\n")
    else{val e=rep.optJSONObject("error");b.append("Erro no script \""+rep.optString("name")+"\"");if(e!=null){if(e.optInt("line",0)>0)b.append(" (linha "+e.optInt("line")+")");b.append(": "+e.optString("message"));} ;b.append("\n")}
    rep.optJSONArray("output")?.let{arr->if(arr.length()>0){b.append("\nSaída:\n");(0 until arr.length()).forEach{i->b.append(arr.optString(i)+"\n")}}}
    rep.optJSONArray("warnings")?.let{arr->if(arr.length()>0){b.append("\nAvisos:\n");(0 until arr.length()).forEach{i->b.append("• "+arr.optString(i)+"\n")}}}
    rep.optJSONArray("alerts")?.let{arr->if(arr.length()>0){b.append("\nAlertas:\n");(0 until arr.length()).forEach{i->b.append("• "+arr.optString(i)+"\n")}}}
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
    script_p = root / "ui/ae-script.js"

    h = host_p.read_text(encoding="utf-8")
    api = api_p.read_text(encoding="utf-8")
    kt = kt_p.read_text(encoding="utf-8")
    a = ae_p.read_text(encoding="utf-8")
    g = gpu_p.read_text(encoding="utf-8")

    # ---- guardas: falhar se a V18 ja foi aplicada ----
    assert "ae-script.js" not in h, "V18 já aplicada em engine-host.html"
    assert "'ae.runScript'" not in api, "V18 já aplicada em genesys-native-api.js"
    assert "aeScriptOpen" not in kt, "V18 já aplicada em NativeWorkspace.kt"
    assert not script_p.exists(), "V18 já aplicada (ui/ae-script.js existe)"
    # ---- guardas: falhar se a arvore nao e pos-V17 ----
    assert "'ae.importAep'" in api, "árvore não é pós-V17 (falta ae.importAep)"
    assert "ae-aep.js" in h, "árvore não é pós-V17 (falta ae-aep.js em engine-host.html)"
    assert "aepPicker" in kt, "árvore não é pós-V17 (falta aepPicker)"
    assert '"ae-fractal-noise"' in g, "árvore não é pós-V15 (falta ae-fractal-noise em gpu-data.js)"
    assert '"ADBE Fractal Noise"' in a, "árvore não é pós-V16 (falta ADBE Fractal Noise em ae-data.js)"
    assert "effects.setParamsLive" in api, "árvore não é pós-V14 (falta effects.setParamsLive)"
    assert "AeCurvesEditor" in kt, "árvore não é pós-V14 (falta AeCurvesEditor)"

    # ---- ui/ae-script.js (NOVO) ----
    script_p.write_text(AE_SCRIPT_JS, encoding="utf-8")

    # ---- ui/engine-host.html: carrega ae-script.js depois de ae-aep.js ----
    h = rep(h, '<script src="ae-aep.js"></script>\n<script src="genesys-native-api.js"></script>',
               '<script src="ae-aep.js"></script>\n<script src="ae-script.js"></script>\n<script src="genesys-native-api.js"></script>')

    # ---- ui/genesys-native-api.js: host + executor + 6 RPCs ae.* ----
    api = rep(api, '  const operations={', API_V18_HELPERS + '  const operations={')
    api = rep(api, "    'ae.relinkMedia':async a=>{let l=layer(a.layerId);let blob=new Blob([AeImport.b64ToBytes(a.data)],{type:a.mime||''});let r=await aeRelink(l,blob,aeFileName(a,'midia'));let state=refresh();return {relinked:r,state};},\n  };",
                 "    'ae.relinkMedia':async a=>{let l=layer(a.layerId);let blob=new Blob([AeImport.b64ToBytes(a.data)],{type:a.mime||''});let r=await aeRelink(l,blob,aeFileName(a,'midia'));let state=refresh();return {relinked:r,state};},\n" + API_V18_RPCS + "  };")

    # ---- NativeWorkspace.kt: estados + picker + botao + menu + dialogo + formatador ----
    kt = rep(kt, 'var aeRequestsOpen by remember{mutableStateOf(false)}',
                 'var aeRequestsOpen by remember{mutableStateOf(false)}' + KT_V18_STATE)
    kt = rep(kt, '    fun pickAep(){if(busy||!ready)return;aepPicker.launch(arrayOf("*/*"))}',
                 KT_V18_PICKERS + '    fun pickAep(){if(busy||!ready)return;aepPicker.launch(arrayOf("*/*"))}')
    kt = rep(kt, '                        TextButton(onClick={run{aeRequests=client.rpc("ae.listRequests") as JSONArray;aeRequestsOpen=true}},enabled=!busy,modifier=Modifier.fillMaxWidth()){Text("Pedidos de efeitos do After Effects",fontSize=12.sp)}',
                 '                        TextButton(onClick={run{aeRequests=client.rpc("ae.listRequests") as JSONArray;aeRequestsOpen=true}},enabled=!busy,modifier=Modifier.fillMaxWidth()){Text("Pedidos de efeitos do After Effects",fontSize=12.sp)}' + KT_V18_EFFECTS_BUTTON)
    kt = rep(kt, ';TextButton(onClick={dismiss();aepRelinkOpen=true},enabled=ready&&!busy&&(aepRelink?.length()?:0)>0){Text("Relinkar mídia ("+((aepRelink?.length()?:0)).toString()+" faltando)")};',
                 ';TextButton(onClick={dismiss();aepRelinkOpen=true},enabled=ready&&!busy&&(aepRelink?.length()?:0)>0){Text("Relinkar mídia ("+((aepRelink?.length()?:0)).toString()+" faltando)")};' + KT_V18_MENU)
    kt = rep(kt, '    if(exportInfo!=null){val info=exportInfo!!;',
                 KT_V18_DIALOGS + '\n    if(exportInfo!=null){val info=exportInfo!!;')
    kt = rep(kt, 'private fun aeCurveAt(x:Double', KT_V18_REPORTTEXT + 'private fun aeCurveAt(x:Double')

    host_p.write_text(h, encoding="utf-8")
    api_p.write_text(api, encoding="utf-8")
    kt_p.write_text(kt, encoding="utf-8")
    print("Genesys V18 overlay applied: motor de scripts .jsx + API do After Effects, 6 RPCs ae.*, UI Scripts do AE")


if __name__ == "__main__":
    main()
