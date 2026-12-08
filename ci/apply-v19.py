#!/usr/bin/env python3
"""Genesys V19 — "Painel de extensoes CEP (Motion Bro como alvo)" (overlay sobre V18).

Aplica sobre a arvore pos-V18 (HEAD e06f8ad9 + V14/V15/V16/V17/V18 locais):
  - ui/ae-extensions.js (NOVO): instalador de extensoes CEP (.zxp/.zip com
    CSXS/manifest.xml), parser de manifesto (XML proprio, sem DOM),
    painel HTML embutido (scripts/CSS locais inline, externos bloqueados),
    bootstrap CSInterface para o painel (mesma interface do desktop:
    evalScript/getExtensionID/getSystemPath/closeExtension/
    requestOpenExtension/getHostEnvironment + extras Genesys
    getInstalledPacks/applyPackPreset/getPackFile), evalScript do painel
    com o .jsx de ScriptPath prefixado (funcoes da extensao disponiveis)
    e pacotes de presets (.ffx/.aep + previews, como dados da extensao).
    O .jsxbin NAO executa (limitacao da V18) — ScriptPath .jsxbin e
    ignorado com aviso claro.
  - ui/engine-host.html: carrega ae-extensions.js depois de ae-script.js.
  - ui/genesys-native-api.js: 11 RPCs novos (ae.stageExtensionFile,
    ae.installExtension, ae.abortExtensionUpload, ae.listExtensions,
    ae.removeExtension, ae.openExtensionPanel, ae.evalPanelScript,
    ae.installExtensionPack, ae.listExtensionPacks,
    ae.getExtensionPackFile, ae.applyPackPreset).
  - android/.../migration/NativeWorkspace.kt: dialogo "Extensoes do AE"
    (instalar .zxp/.zip, lista, abrir painel, remover, instalar pacote),
    painel flutuante do Compose com WebView PROPRIO (separado do motor)
    + ponte CepPanelBridge (evalScript/listPacks/applyPackPreset/
    getPackFile/close/requestOpen), tamanho inicial do manifesto e
    redimensionavel pelo canto (como o Nova faz com o Motion Bro).

Nao toca em ui/index.html, em ui/gpu-data.js, em ui/effects-data.js, em
ui/ae-data.js, em ui/genesys-render-core.js, em ui/ae-import.js, em
ui/ae-aep.js, em ui/ae-script.js nem em .github/workflows/android.yml.
Uso: python3 ci/apply-v19.py source
"""
import sys
from pathlib import Path


def rep(s, a, b):
    """Substitui a por b em s; a tem que ocorrer EXATAMENTE 1 vez."""
    assert s.count(a) == 1, (a[:120], s.count(a))
    return s.replace(a, b, 1)


AE_EXTENSIONS_JS_A = r"""/* Genesys V19 — instalador e painel de extensoes CEP (.zxp/.zip).
 *
 * MODULO NOVO. Uma extensao CEP e um painel HTML/JS + (opcional) um .jsx de
 * ScriptPath + pacotes de presets (.ffx/.aep + previews), distribuida como
 * .zxp (que e um ZIP) ou .zip com CSXS/manifest.xml — como no Nova Editor,
 * que instala .zxp e abre o painel (ex.: Motion Bro) flutuante e
 * redimensionavel (ver NOVA_PLUGIN_MECHANISM.md §3.3). Extensoes sao
 * carregadas como DADOS, nunca como app: nada aqui instala APK nem executa
 * codigo nativo.
 *
 * Arquitetura (ver GENESYS_V19.md §3 — sandbox):
 *  - O .zxp e descompactado em KOTLIN (ZipInputStream, como o unzipAep da
 *    V17 — o motor JS nao descompacta ZIP); cada arquivo sobe por
 *    stageFile e a instalacao finaliza em installFromStaging, que valida
 *    o manifesto.
 *  - O painel roda num WebView PROPRIO (Kotlin, separado do WebView do
 *    motor), sem GenesysNativeApi e sem rede: a unica saida e a ponte
 *    GenesysPanelBridge (evalScript/listPacks/applyPackPreset/getPackFile/
 *    closeExtension/requestOpenExtension), sempre com o id da extensao
 *    aberta. O HTML do painel e embutido (inlinePanel): <script> e <link>
 *    LOCAIS viram inline; externos (http/https) sao bloqueados e viram
 *    comentario; imagens locais pequenas viram data URI.
 *  - CSInterface do painel: o bootstrap injetado ANTES dos scripts do
 *    painel define window.CSInterface com a mesma interface do desktop
 *    (evalScript -> ae.evalPanelScript no motor da V18, em modo expressao;
 *    getExtensionID; getSystemPath — SO os caminhos virtuais da extensao;
 *    closeExtension/requestOpenExtension; getHostEnvironment;
 *    getScaleFactor) + extras Genesys (getInstalledPacks,
 *    applyPackPreset, getPackFile).
 *  - ScriptPath: o .jsx declarado no manifesto e PREFIXADO a cada
 *    evalScript do painel (as funcoes dele ficam disponiveis, como no
 *    desktop, onde o CEP carrega o .jsx na engine). O .jsx precisa ser
 *    so definicoes: efeitos colaterais no projeto se repetiriam a cada
 *    evalScript, e `return` no topo dele abortaria o codigo do painel.
 *    .jsxbin NAO executa (limitacao da V18): ScriptPath .jsxbin e
 *    ignorado com aviso (startupNote) — o painel abre mesmo assim.
 *  - Pacotes (Motion Bro): um ZIP com presets .ffx/.aep (+ previews)
 *    instalado como dados da extensao (installPackFromStaging); os
 *    presets sao aplicados pelos importadores da V16/V17
 *    (applyPackPreset — .ffx na camada selecionada, .aep como projeto).
 *
 * Persistencia: extensoes (com arquivos em base64) e pacotes ficam em
 * localStorage ('genesys_ae_extensions', max. 20 extensoes, ~5 MB de
 * arquivos por extensao, ~10 MB de presets por pacote), como os Scripts
 * da V18 e os Pedidos da V16. O staging (upload em andamento) vive so em
 * memoria e se perde se o app fechar no meio do envio — inofensivo.
 *
 * Dependencias: AeScript (ae-script.js, V18) para o evalPanelScript.
 * Este arquivo NAO depende de DOM, fetch ou rede. */
(function(){
'use strict';
const EXT_VERSION='19.0';
const EXTENSIONS_KEY='genesys_ae_extensions';
const EXTENSIONS_MAX=20;
const EXT_FILES_MAX_B64=7000000; // ~5 MB em base64 por extensao
const PACKS_MAX=10;
const PACK_FILES_MAX_B64=14000000; // ~10 MB em base64 por pacote
const STAGE_MAX_FILES=500;
const STAGE_FILE_MAX_B64=5400000; // ~4 MB por arquivo
const UPLOAD_ID_RE=/^[A-Za-z0-9-]{1,100}$/;
const PANEL_HTML_MAX_CHARS=2000000; // ~2 MB de HTML apos inline
const IMG_INLINE_MAX_B64=270000; // ~200 KB por imagem
const JSXBIN_MAGIC='@JSXBIN@';

function b64ToBytes(b64){
  if(typeof b64!=='string') throw Error('Arquivo inválido');
  let bin=atob(b64.replace(/\s/g,''));
  let bytes=new Uint8Array(bin.length);
  for(let i=0;i<bin.length;i++) bytes[i]=bin.charCodeAt(i);
  return bytes;
}
function isJsxBinText(text){
  let s=String(text||'').replace(/^\uFEFF/,'').replace(/^\s+/,'');
  return s.indexOf(JSXBIN_MAGIC)===0;
}
function normalizePath(p){
  let s=String(p||'').replace(/\\/g,'/').trim().replace(/^\.\//,'');
  let parts=[];
  for(let seg of s.split('/')){
    if(seg===''||seg==='.')continue;
    if(seg==='..')throw Error('caminho inválido no pacote: "'+p+'" (não pode subir de pasta)');
    parts.push(seg);
  }
  return parts.join('/');
}

// ---------------------------------------------------------------- XML minimo
// Parser proprio (o manifesto e XML simples; sem DOMParser para o modulo
// continuar testavel em Node e nao depender do DOM do WebView).
function decodeEntities(t){
  return String(t).replace(/&(#x[0-9a-fA-F]+|#\d+|amp|lt|gt|quot|apos);/g,function(m,e){
    if(e==='amp')return '&'; if(e==='lt')return '<'; if(e==='gt')return '>';
    if(e==='quot')return '"'; if(e==='apos')return "'";
    if(e[0]==='#'){
      let c=e[1]==='x'?parseInt(e.slice(2),16):parseInt(e.slice(1),10);
      return Number.isFinite(c)?String.fromCharCode(c):m;
    }
    return m;
  });
}
function parseXml(text){
  let s=String(text||''), i=0, n=s.length;
  function err(m){throw Error('manifesto XML inválido: '+m);}
  function skipMisc(){
    for(;;){
      while(i<n&&/\s/.test(s[i]))i++;
      if(s.startsWith('<?',i)){let j=s.indexOf('?>',i+2);if(j<0)err('diretiva sem fim');i=j+2;continue;}
      if(s.startsWith('<!--',i)){let j=s.indexOf('-->',i+4);if(j<0)err('comentário sem fim');i=j+3;continue;}
      if(s.startsWith('<!',i)){let j=s.indexOf('>',i+2);if(j<0)err('declaração sem fim');i=j+1;continue;}
      break;
    }
  }
  function parseElement(){
    if(s[i]!=='<')err('esperava "<"');
    if(s[i+1]==='/')err('tag de fechamento inesperada');
    i++;
    let m=/^[A-Za-z_][\w.:-]*/.exec(s.slice(i));
    if(!m)err('nome de tag inválido');
    let tag=m[0]; i+=tag.length;
    let attrs={};
    for(;;){
      while(i<n&&/\s/.test(s[i]))i++;
      if(i>=n)err('tag sem fim: <'+tag+'>');
      if(s.startsWith('/>',i)){i+=2;return {tag,attrs,children:[],text:''};}
      if(s[i]==='>'){i++;break;}
      let am=/^([A-Za-z_][\w.:-]*)\s*=\s*("[^"]*"|'[^']*')/.exec(s.slice(i));
      if(!am)err('atributo inválido em <'+tag+'>');
      attrs[am[1]]=decodeEntities(am[2].slice(1,-1)); i+=am[0].length;
    }
    let children=[], text='';
    for(;;){
      if(i>=n)err('tag sem fechamento: <'+tag+'>');
      if(s.startsWith('</',i)){
        let cm=/^<\/([A-Za-z_][\w.:-]*)\s*>/.exec(s.slice(i));
        if(!cm)err('fechamento inválido');
        if(cm[1]!==tag)err('fechamento de <'+cm[1]+'> dentro de <'+tag+'>');
        i+=cm[0].length;
        return {tag,attrs,children,text};
      }
      if(s.startsWith('<!--',i)){let j=s.indexOf('-->',i+4);if(j<0)err('comentário sem fim');i=j+3;continue;}
      if(s.startsWith('<![CDATA[',i)){let j=s.indexOf(']]>',i+9);if(j<0)err('CDATA sem fim');text+=s.slice(i+9,j);i=j+3;continue;}
      if(s.startsWith('<?',i)){let j=s.indexOf('?>',i+2);if(j<0)err('diretiva sem fim');i=j+2;continue;}
      if(s[i]==='<'){children.push(parseElement());continue;}
      let j=s.indexOf('<',i); if(j<0)j=n;
      text+=decodeEntities(s.slice(i,j)); i=j;
    }
  }
  skipMisc();
  let root=parseElement();
  skipMisc();
  if(i<n)err('conteúdo após a tag raiz');
  return root;
}
function findAll(node,tag){
  let out=[];
  (function walk(x){for(let c of x.children){if(c.tag===tag)out.push(c);walk(c);}})(node);
  return out;
}
function findOne(node,tag){let a=findAll(node,tag);return a[0]||null;}
function childText(node,tag){
  let c=node.children.find(x=>x.tag===tag);
  return c?c.text.trim():'';
}

// ---------------------------------------------------------------- manifesto
// Formato CEP (CSXS/manifest.xml). Devolve {bundleId, bundleName,
// bundleVersion, panels:[{id, version, title, mainPath, scriptPath,
// width, height}]}. Erros claros para: manifesto ausente (no instalador),
// raiz errada, sem ExtensionBundleId, sem DispatchInfoList, sem paineis,
// painel sem MainPath.
function parseManifest(xmlText){
  if(typeof xmlText!=='string'||!xmlText.trim())throw Error('manifesto vazio');
  let root=parseXml(xmlText);
  if(root.tag!=='ExtensionManifest')
    throw Error('manifesto inválido: a raiz precisa ser <ExtensionManifest>');
  let bundleId=root.attrs.ExtensionBundleId||'';
  let bundleVersion=root.attrs.ExtensionBundleVersion||'';
  let bundleName=root.attrs.ExtensionBundleName||'';
  if(!bundleId)throw Error('manifesto inválido: falta ExtensionBundleId');
  let dispatch=findOne(root,'DispatchInfoList');
  if(!dispatch)
    throw Error('manifesto inválido: falta <DispatchInfoList> (nenhum painel declarado)');
  let panels=[];
  for(let ext of dispatch.children.filter(c=>c.tag==='Extension')){
    let id=ext.attrs.Id||'';
    if(!id)throw Error('manifesto inválido: painel sem Id');
    let di=findOne(ext,'DispatchInfo');
    if(!di)throw Error('manifesto inválido: painel "'+id+'" sem <DispatchInfo>');
    let res=findOne(di,'Resources');
    let mainPath=res?childText(res,'MainPath'):'';
    if(!mainPath)
      throw Error('painel "'+id+'" sem MainPath — o manifesto não diz qual HTML abrir');
    let scriptPath=res?childText(res,'ScriptPath'):'';
    let ui=findOne(di,'UI');
    let geo=ui?findOne(ui,'Geometry'):null;
    let size=geo?findOne(geo,'Size'):null;
    let w=size?parseInt(childText(size,'Width'),10):NaN;
    let h=size?parseInt(childText(size,'Height'),10):NaN;
    let menu=ui?childText(ui,'Menu'):'';
    panels.push({
      id, version:ext.attrs.Version||bundleVersion||'',
      title:menu||id, mainPath:normalizePath(mainPath),
      scriptPath:scriptPath?normalizePath(scriptPath):'',
      width:Number.isFinite(w)?w:640, height:Number.isFinite(h)?h:480
    });
  }
  if(!panels.length)
    throw Error('manifesto inválido: nenhum painel em <DispatchInfoList>');
  return {bundleId,bundleName,bundleVersion,panels};
}

// ---------------------------------------------------------------- store
function loadExtensions(){
  try{let r=JSON.parse(localStorage.getItem(EXTENSIONS_KEY)||'[]');return Array.isArray(r)?r:[];}
  catch(e){return [];}
}
function saveExtensions(r){
  try{localStorage.setItem(EXTENSIONS_KEY,JSON.stringify(r));}
  catch(e){throw Error('Não foi possível guardar a extensão (armazenamento cheio?)');}
}
function publicList(){
  return loadExtensions().map(e=>({
    id:e.id,name:e.name,version:e.version,
    panels:(e.panels||[]).map(p=>({id:p.id,title:p.title,width:p.width,height:p.height})),
    packs:(e.packs||[]).length,installedAt:e.installedAt||0
  }));
}
function listExtensions(){return publicList();}
function getExtension(id){
  let e=loadExtensions().find(x=>x.id===id);
  if(!e)throw Error('Extensão "'+id+'" não instalada');
  return e;
}
function removeExtension(id){
  let all=loadExtensions().filter(x=>x.id!==id);
  saveExtensions(all);
  return {extensions:publicList()};
}

// ---------------------------------------------------------------- staging
// Upload em andamento (so memoria): o Kotlin envia um arquivo por RPC
// (ae.stageExtensionFile) e finaliza com installFromStaging ou
// installPackFromStaging. O uploadId e um UUID gerado pelo Kotlin.
let staging={};
function checkUploadId(id){
  if(typeof id!=='string'||!UPLOAD_ID_RE.test(id))throw Error('Upload inválido');
}
function stageFile(uploadId,path,data){
  checkUploadId(uploadId);
  let p=normalizePath(path);
  if(typeof data!=='string'||!data)throw Error('Arquivo "'+p+'" vazio');
  if(data.length>STAGE_FILE_MAX_B64)
    throw Error('Arquivo "'+p+'" muito grande (máx. ~4 MB)');
  let st=staging[uploadId]||(staging[uploadId]={files:[],totalB64:0});
  if(st.files.length>=STAGE_MAX_FILES)
    throw Error('Pacote com arquivos demais (máx. '+STAGE_MAX_FILES+')');
  if(st.files.some(f=>f.path===p))
    throw Error('Arquivo duplicado no pacote: "'+p+'"');
  st.files.push({path:p,data});
  st.totalB64+=data.length;
  return {files:st.files.length};
}
function abortStaging(uploadId){checkUploadId(uploadId);delete staging[uploadId];return {ok:true};}
function takeStaging(uploadId){
  checkUploadId(uploadId);
  let st=staging[uploadId];
  if(!st||!st.files.length)
    throw Error('Upload vazio ou inexistente — envie os arquivos antes de instalar');
  delete staging[uploadId];
  return st;
}
"""


AE_EXTENSIONS_JS_B = r"""
// ---------------------------------------------------------------- instalar
function installFromStaging(uploadId,fileName){
  let st=takeStaging(uploadId);
  // O manifesto fica em CSXS/manifest.xml na raiz do .zxp — ou um nivel
  // abaixo, quando tudo vem dentro de uma pasta (o prefixo e descartado
  // de todos os caminhos).
  let man=st.files.find(f=>/(^|\/)CSXS\/manifest\.xml$/i.test(f.path));
  if(!man)
    throw Error('Extensão inválida: falta CSXS/manifest.xml — instale o .zxp/.zip direto, sem extrair');
  let xmlText='';
  try{xmlText=new TextDecoder('utf-8').decode(b64ToBytes(man.data));}
  catch(e){throw Error('Não foi possível ler CSXS/manifest.xml como texto');}
  let manifest=parseManifest(xmlText);
  let prefix=man.path.slice(0,man.path.length-'CSXS/manifest.xml'.length);
  let files={}, total=0;
  for(let f of st.files){
    if(!f.path.startsWith(prefix))continue; // fora da raiz da extensao: ignorado
    let rel=f.path.slice(prefix.length);
    if(!rel)continue;
    files[rel]=f.data; total+=f.data.length;
  }
  if(total>EXT_FILES_MAX_B64)
    throw Error('Extensão muito grande (máx. ~5 MB de arquivos)');
  for(let p of manifest.panels){
    if(!files[p.mainPath])
      throw Error('painel "'+p.id+'": arquivo MainPath "'+p.mainPath+'" não está no pacote');
  }
  let id=manifest.bundleId;
  let rec={
    id, name:manifest.bundleName||id, version:manifest.bundleVersion||'',
    fileName:String(fileName||''), installedAt:Date.now(),
    panels:manifest.panels, files, packs:[]
  };
  let all=loadExtensions();
  let ex=all.find(x=>x.id===id);
  if(ex){rec.packs=ex.packs||[];all[all.indexOf(ex)]=rec;}
  else{all.unshift(rec);if(all.length>EXTENSIONS_MAX)all.length=EXTENSIONS_MAX;}
  saveExtensions(all);
  return {extensions:publicList()};
}

// ---------------------------------------------------------------- painel
function mimeForImage(path){
  if(/\.png$/i.test(path))return 'image/png';
  if(/\.jpe?g$/i.test(path))return 'image/jpeg';
  if(/\.webp$/i.test(path))return 'image/webp';
  if(/\.gif$/i.test(path))return 'image/gif';
  return null;
}
// Embute o painel: scripts/CSS locais viram inline, externos sao
// bloqueados (sem rede no painel), imagens locais pequenas viram data URI.
// O bootstrap do CSInterface entra ANTES de qualquer script do painel.
function inlinePanel(extId,panelId){
  let e=getExtension(extId);
  let panel=e.panels.find(p=>p.id===panelId)||e.panels[0];
  if(!panel)throw Error('Painel inexistente');
  let htmlText='';
  try{htmlText=new TextDecoder('utf-8').decode(b64ToBytes(e.files[panel.mainPath]));}
  catch(err){throw Error('Não foi possível ler o painel "'+panel.mainPath+'" como texto');}
  if(htmlText.length>PANEL_HTML_MAX_CHARS)
    throw Error('Painel muito grande (máx. ~2 MB de HTML)');
  let baseDir=panel.mainPath.split('/').slice(0,-1).join('/');
  function resolve(rel){
    let r=String(rel||'').replace(/\\/g,'/').trim();
    if(/^(https?:|data:|blob:|\/\/)/i.test(r))return null; // externo: bloqueado
    if(r.startsWith('#'))return null;
    let joined=baseDir?baseDir+'/'+r:r;
    let parts=[];
    for(let seg of joined.split('/')){
      if(seg===''||seg==='.')continue;
      if(seg==='..'){parts.pop();continue;}
      parts.push(seg);
    }
    return parts.join('/');
  }
  function fileText(path){
    let d=e.files[path];
    if(!d)return null;
    try{return new TextDecoder('utf-8').decode(b64ToBytes(d));}
    catch(err){return null;}
  }
  let notes=[];
  htmlText=htmlText.replace(/<script\b[^>]*\bsrc\s*=\s*("[^"]*"|'[^']*')[^>]*>[\s\S]*?<\/script\s*>/gi,function(m,q){
    let rel=q.slice(1,-1);
    let p=resolve(rel);
    if(p===null){notes.push('script externo bloqueado: '+rel);return '<!-- script externo bloqueado (sem rede no painel): '+rel.replace(/--/g,'')+' -->';}
    let code=fileText(p);
    if(code===null){notes.push('script não encontrado: '+rel);return '<!-- script não encontrado no pacote: '+rel.replace(/--/g,'')+' -->';}
    return '<script>\n/* embutido de '+p+' */\n'+code+'\n</script>';
  });
  htmlText=htmlText.replace(/<link\b[^>]*\bhref\s*=\s*("[^"]*"|'[^']*')[^>]*>/gi,function(m,q){
    if(!/\brel\s*=\s*("stylesheet"|'stylesheet')/i.test(m))return m;
    let rel=q.slice(1,-1);
    let p=resolve(rel);
    if(p===null){notes.push('css externo bloqueado: '+rel);return '<!-- css externo bloqueado: '+rel.replace(/--/g,'')+' -->';}
    let css=fileText(p);
    if(css===null){notes.push('css não encontrado: '+rel);return '<!-- css não encontrado: '+rel.replace(/--/g,'')+' -->';}
    return '<style>\n/* embutido de '+p+' */\n'+css+'\n</style>';
  });
  htmlText=htmlText.replace(/<img\b[^>]*>/gi,function(m){
    let sm=/\bsrc\s*=\s*("[^"]*"|'[^']*')/i.exec(m);
    if(!sm)return m;
    let rel=sm[1].slice(1,-1);
    let p=resolve(rel);
    if(p===null)return m;
    let d=e.files[p];
    if(!d||d.length>IMG_INLINE_MAX_B64)return m.replace(sm[0],'');
    let mime=mimeForImage(p);
    if(!mime)return m;
    return m.replace(sm[0],'src="data:'+mime+';base64,'+d+'"');
  });
  let bootTag='<script>\n'+panelBootstrap(extId,panel.id)+'\n</script>';
  let hm=/<head\b[^>]*>/i.exec(htmlText);
  if(hm)htmlText=htmlText.slice(0,hm.index+hm[0].length)+'\n'+bootTag+htmlText.slice(hm.index+hm[0].length);
  else{
    let htm=/<html\b[^>]*>/i.exec(htmlText);
    if(htm)htmlText=htmlText.slice(0,htm.index+htm[0].length)+'\n'+bootTag+htmlText.slice(htm.index+htm[0].length);
    else htmlText=bootTag+'\n'+htmlText;
  }
  let startupNote=null;
  if(panel.scriptPath){
    let d=e.files[panel.scriptPath];
    if(!d)startupNote='ScriptPath "'+panel.scriptPath+'" não está no pacote — as funções .jsx dele não estarão disponíveis no evalScript.';
    else if(isJsxBinText(new TextDecoder('utf-8').decode(b64ToBytes(d))))startupNote='ScriptPath "'+panel.scriptPath+'" é .jsxbin — o Genesys não executa .jsxbin (V18); as funções dele não estarão disponíveis.';
  }
  return {id:e.id,name:e.name,panelId:panel.id,title:panel.title,
          width:panel.width,height:panel.height,html:htmlText,
          startupNote,notes};
}

// Bootstrap injetado no painel ANTES dos scripts dele. Define
// window.CSInterface (a mesma interface do desktop) falando com o Kotlin
// pela ponte GenesysPanelBridge — que existe no WebView do painel; sem
// ela (ex.: teste Node), os metodos devolvem erro claro ao callback.
// Os callbacks sao despachados por window.__genesysCepCallback(id, json),
// chamado pelo Kotlin quando o motor responde.
function panelBootstrap(extId,panelId){
  return [
  '(function(){',
  'var EXT_ID='+JSON.stringify(extId)+';',
  'var __cepSeq=0; var __cepCb={};',
  'window.__genesysCepCallback=function(id,json){var cb=__cepCb[id];delete __cepCb[id];if(typeof cb==="function"){try{cb(json);}catch(e){}}};',
  'function __cepErr(callback,msg){if(typeof callback==="function"){try{callback(JSON.stringify({ok:false,error:{message:msg},value:null,output:[]}));}catch(e){}}}',
  'function __cepCall(method,args,callback){',
  '  var id="c"+(++__cepSeq);',
  '  if(typeof callback==="function")__cepCb[id]=callback;',
  '  var bridge=window.GenesysPanelBridge;',
  '  if(!bridge){__cepErr(__cepCb[id],"ponte do painel indisponível");delete __cepCb[id];return;}',
  '  try{bridge[method].apply(bridge,args.concat([id]));}',
  '  catch(e){__cepErr(__cepCb[id],String(e&&e.message||e));delete __cepCb[id];}',
  '}',
  'function CSInterface(){if(!(this instanceof CSInterface))return new CSInterface();}',
  'CSInterface.prototype.evalScript=function(script,callback){__cepCall("evalScript",[String(script)],callback);};',
  'CSInterface.evalScript=function(script,callback){return new CSInterface().evalScript(script,callback);};',
  'CSInterface.prototype.getExtensionID=function(){return EXT_ID;};',
  'CSInterface.prototype.getHostEnvironment=function(){return {appName:"Genesys",appVersion:"19.0",appUILocale:"pt-BR",appId:"com.genesys"};};',
  'CSInterface.prototype.getSystemPath=function(path){',
  '  if(path==="extension")return "genesys-extension://"+EXT_ID+"/";',
  '  if(path==="userData")return "genesys-extension://"+EXT_ID+"/data/";',
  '  throw new Error("não suportado no Genesys: CSInterface.getSystemPath("+path+") — só extension e userData (caminhos virtuais)");',
  '};',
  'CSInterface.prototype.closeExtension=function(){if(window.GenesysPanelBridge){try{window.GenesysPanelBridge.closeExtension();}catch(e){}}};',
  'CSInterface.prototype.requestOpenExtension=function(id){if(window.GenesysPanelBridge){try{window.GenesysPanelBridge.requestOpenExtension(String(id));}catch(e){}}};',
  'CSInterface.prototype.getScaleFactor=function(){return 1;};',
  'CSInterface.prototype.getInstalledPacks=function(callback){__cepCall("listPacks",[],callback);};',
  'CSInterface.prototype.applyPackPreset=function(pack,file,callback){__cepCall("applyPackPreset",[String(pack),String(file)],callback);};',
  'CSInterface.prototype.getPackFile=function(pack,file,callback){__cepCall("getPackFile",[String(pack),String(file)],callback);};',
  'window.CSInterface=CSInterface;',
  '})();'
  ].join('\n');
}

// ---------------------------------------------------------------- evalScript do painel
function startupSource(ext){
  let p=(ext.panels||[]).find(x=>x.scriptPath);
  if(!p||!p.scriptPath)return '';
  let d=ext.files[p.scriptPath];
  if(!d)return '';
  let text='';
  try{text=new TextDecoder('utf-8').decode(b64ToBytes(d));}
  catch(e){return '';}
  if(isJsxBinText(text))return '';
  return text;
}
// true se o codigo compila como expressao (checado por sintaxe, sem
// executar). Usado para preservar o valor do evalScript quando ha
// ScriptPath: `return (codigo)` apos o startup.
function isExpression(code){
  try{new Function('"use strict"; return ('+String(code)+'\n);');return true;}
  catch(e){return false;}
}
async function evalPanelScript(extId,code,host){
  if(typeof code!=='string'||!code.trim())throw Error('Script vazio');
  let AS=(host&&host.AeScript)||(typeof AeScript!=='undefined'?AeScript:null);
  if(!AS)throw Error('Motor de scripts indisponível');
  let ext=getExtension(extId);
  let start=startupSource(ext);
  if(!start)return AS.runScript({name:'eval.jsx',code,host,eval:true});
  if(isExpression(code)){
    // Startup como statements + o codigo como expressao com return: o
    // valor da expressao volta em `value`, como no evalScript da V18.
    return AS.runScript({name:'eval.jsx',code:start+'\nreturn ('+code+'\n);',host,eval:false});
  }
  return AS.runScript({name:'eval.jsx',code:start+'\n'+code,host,eval:true});
}

// ---------------------------------------------------------------- pacotes
function kindFor(path){
  if(/\.ffx$/i.test(path))return 'ffx';
  if(/\.aep$/i.test(path))return 'aep';
  if(/\.(png|jpe?g|webp|gif)$/i.test(path))return 'image';
  return 'other';
}
function installPackFromStaging(uploadId,extId,name){
  let st=takeStaging(uploadId);
  let ext=getExtension(extId);
  let packName=String(name||'').replace(/[<>&"']/g,'').trim().slice(0,100)||'Pacote';
  let files=[], total=0, presets=0;
  for(let f of st.files){
    let kind=kindFor(f.path);
    files.push({path:f.path,kind,data:f.data});
    total+=f.data.length;
    if(kind==='ffx'||kind==='aep')presets++;
  }
  if(!presets)
    throw Error('Pacote sem presets: nenhum .ffx nem .aep dentro do ZIP');
  if(total>PACK_FILES_MAX_B64)
    throw Error('Pacote muito grande (máx. ~10 MB de presets)');
  let packs=ext.packs||[];
  if(packs.length>=PACKS_MAX)
    throw Error('Extensão com pacotes demais (máx. '+PACKS_MAX+')');
  let rec={name:packName,installedAt:Date.now(),files};
  let ex=packs.find(p=>p.name===packName);
  if(ex)packs[packs.indexOf(ex)]=rec;
  else packs.unshift(rec);
  ext.packs=packs;
  let all=loadExtensions();
  all[all.findIndex(x=>x.id===extId)]=ext;
  saveExtensions(all);
  return {packs:listPacks(extId)};
}
function listPacks(extId){
  let ext=getExtension(extId);
  return (ext.packs||[]).map(p=>({
    name:p.name,installedAt:p.installedAt||0,
    files:p.files.map(f=>({path:f.path,kind:f.kind}))
  }));
}
function getPackFile(extId,packName,filePath){
  let ext=getExtension(extId);
  let pack=(ext.packs||[]).find(p=>p.name===packName);
  if(!pack)throw Error('Pacote "'+packName+'" não instalado na extensão');
  let f=pack.files.find(x=>x.path===filePath);
  if(!f)throw Error('Arquivo "'+filePath+'" não está no pacote "'+packName+'"');
  return {path:f.path,kind:f.kind,data:f.data};
}

window.AeExtensions={
  parseManifest, parseXml, installFromStaging, stageFile, abortStaging,
  listExtensions, getExtension, removeExtension, inlinePanel,
  panelBootstrap, evalPanelScript, installPackFromStaging, listPacks,
  getPackFile, EXTENSIONS_KEY, EXT_VERSION,
  // expostos para teste (harness Node):
  _normalizePath:normalizePath, _isExpression:isExpression,
  _startupSource:startupSource, _kindFor:kindFor
};
if(typeof module!=='undefined') module.exports=window.AeExtensions;
})();
"""


AE_EXTENSIONS_JS = AE_EXTENSIONS_JS_A + AE_EXTENSIONS_JS_B

API_V19_HELPERS = r"""// V19: painel de extensoes CEP (.zxp/.zip) + pacotes de presets.
// O instalador/parser/painel vive em ui/ae-extensions.js (window.AeExtensions,
// carregado antes deste arquivo); aqui fica so a cola com o motor e os RPCs.
// O painel roda num WebView SEPARADO do motor (Kotlin): sem acesso ao
// GenesysNativeApi, sem fetch livre — so a ponte GenesysPanelBridge
// (evalScript/listPacks/applyPackPreset/getPackFile/close/requestOpen),
// sempre com o id da extensao aberta (ver GENESYS_V19.md §3 — sandbox).
  async function aeEvalPanelScript(a){
    if(typeof a.code!=='string'||!a.code.trim()) throw Error('Script vazio');
    if(a.code.length>600000) throw Error('Script muito grande (máx. ~512 KB)');
    let host=aeScriptHost();
    let result=await AeExtensions.evalPanelScript(a.extId,a.code,host);
    let state=refresh();
    return {result,state};
  }
  async function aeApplyPackPreset(a){
    let f=AeExtensions.getPackFile(a.extId,a.pack,a.file);
    if(f.kind==='ffx'){
      if(!sel) throw Error('Selecione uma camada antes de aplicar o preset');
      let l=layer(sel);
      let bytes=AeImport.b64ToBytes(f.data);
      let parsed=AeImport.parseRifx(bytes);
      let p=proj(),fps=p.fps||30,[cw,ch]=compSize(p.ratio,p.res);
      pushUndo();
      let report=AeImport.importParsed(parsed,{layer:l,fps,compW:cw,compH:ch,gpuById,supportedFx,canRun,gpuDefaults,AP});
      report.fileName=f.path;
      let state=refresh();
      return {report,state};
    }
    if(f.kind==='aep'){
      return aeImportAep({data:f.data,fileName:f.path},false);
    }
    throw Error('Preset "'+f.path+'" não é .ffx nem .aep');
  }
"""


API_V19_RPCS = r"""    'ae.stageExtensionFile':a=>AeExtensions.stageFile(a.uploadId,a.path,a.data),
    'ae.installExtension':a=>AeExtensions.installFromStaging(a.uploadId,a.name),
    'ae.abortExtensionUpload':a=>AeExtensions.abortStaging(a.uploadId),
    'ae.listExtensions':()=>({extensions:AeExtensions.listExtensions()}),
    'ae.removeExtension':a=>AeExtensions.removeExtension(a.id),
    'ae.openExtensionPanel':a=>AeExtensions.inlinePanel(a.extId,a.panelId),
    'ae.evalPanelScript':a=>aeEvalPanelScript(a),
    'ae.installExtensionPack':a=>AeExtensions.installPackFromStaging(a.uploadId,a.extId,a.name),
    'ae.listExtensionPacks':a=>({packs:AeExtensions.listPacks(a.extId)}),
    'ae.getExtensionPackFile':a=>AeExtensions.getPackFile(a.extId,a.pack,a.file),
    'ae.applyPackPreset':a=>aeApplyPackPreset(a),
"""


KT_V19_IMPORTS = r"""import android.webkit.WebViewClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.JavascriptInterface
import android.os.Handler
import android.os.Looper
import androidx.compose.ui.viewinterop.AndroidView
import java.io.ByteArrayInputStream"""


KT_V19_BRIDGE = r"""/** V19: ponte entre o WebView do painel CEP e o motor do editor.
 * O painel roda num WebView SEPARADO do motor, sem GenesysNativeApi e sem
 * rede: a unica saida e esta ponte, sempre com o id da extensao aberta.
 * - evalScript: roda o codigo no motor da V18 (ae.evalPanelScript, com o
 *   .jsx de ScriptPath da extensao prefixado) e devolve o resultado como
 *   string JSON no callback do painel (mesmo formato do CSInterface da V18).
 * - listPacks / applyPackPreset / getPackFile: pacotes de presets da
 *   propria extensao (presets via importadores V16/V17).
 * - closeExtension / requestOpenExtension: fechar / abrir outro painel.
 * Os metodos @JavascriptInterface rodam numa thread de ponte: os RPCs vao
 * pela scope (Main) e as respostas voltam por evaluateJavascript no
 * painel via Handler. Nada aqui expoe RPCs genericos do motor ao painel. */
private class CepPanelBridge(
    private val extId:String,
    private val panelWeb:WebView,
    private val client:GenesysEngineClient,
    private val scope:CoroutineScope,
    private val onClose:()->Unit,
    private val onOpenExtension:(String)->Unit,
    private val onApplied:suspend ()->Unit
){
    private val mainHandler=Handler(Looper.getMainLooper())
    private fun deliver(callbackId:String,json:String){
        mainHandler.post{runCatching{panelWeb.evaluateJavascript("window.__genesysCepCallback && window.__genesysCepCallback("+JSONObject.quote(callbackId)+","+JSONObject.quote(json)+")",null)}}
    }
    private fun errJson(msg:String):String=JSONObject().put("ok",false).put("error",JSONObject().put("message",msg)).put("value",JSONObject.NULL).put("output",JSONArray()).toString()
    @JavascriptInterface fun evalScript(code:String,callbackId:String){
        scope.launch{
            try{
                val r=client.rpc("ae.evalPanelScript",args("extId" to extId,"code" to code)) as JSONObject
                val result=r.optJSONObject("result")?:r
                val out=JSONObject()
                out.put("ok",result.optBoolean("ok",false))
                out.put("value",result.opt("value")?:JSONObject.NULL)
                if(result.has("error"))out.put("error",result.optJSONObject("error"))
                if(result.has("output"))out.put("output",result.optJSONArray("output"))
                deliver(callbackId,out.toString())
            }catch(e:Exception){deliver(callbackId,errJson(e.message?:"Falha no evalScript"))}
        }
    }
    @JavascriptInterface fun listPacks(callbackId:String){
        scope.launch{
            try{
                val r=client.rpc("ae.listExtensionPacks",args("extId" to extId)) as JSONObject
                deliver(callbackId,JSONObject().put("packs",r.optJSONArray("packs")?:JSONArray()).toString())
            }catch(e:Exception){deliver(callbackId,JSONObject().put("packs",JSONArray()).put("error",e.message?:"Falha ao listar pacotes").toString())}
        }
    }
    @JavascriptInterface fun applyPackPreset(pack:String,file:String,callbackId:String){
        scope.launch{
            try{
                val r=client.rpc("ae.applyPackPreset",args("extId" to extId,"pack" to pack,"file" to file)) as JSONObject
                deliver(callbackId,JSONObject().put("report",r.optJSONObject("report")?:JSONObject()).toString())
                onApplied()
            }catch(e:Exception){deliver(callbackId,errJson(e.message?:"Falha ao aplicar preset"))}
        }
    }
    @JavascriptInterface fun getPackFile(pack:String,file:String,callbackId:String){
        scope.launch{
            try{
                val r=client.rpc("ae.getExtensionPackFile",args("extId" to extId,"pack" to pack,"file" to file)) as JSONObject
                deliver(callbackId,JSONObject().put("path",r.optString("path")).put("kind",r.optString("kind")).put("data",r.optString("data")).toString())
            }catch(e:Exception){deliver(callbackId,errJson(e.message?:"Falha ao ler arquivo do pacote"))}
        }
    }
    @JavascriptInterface fun closeExtension(){mainHandler.post{onClose()}}
    @JavascriptInterface fun requestOpenExtension(id:String){mainHandler.post{onOpenExtension(id)}}
}

"""


KT_V19_STATE = r""";var aeExtensionsOpen by remember{mutableStateOf(false)};var aeExtensions by remember{mutableStateOf<JSONArray?>(null)};var aeExtOutput by remember{mutableStateOf("")};var aePackExtId by remember{mutableStateOf("")};var cepPanelOpen by remember{mutableStateOf(false)};var cepPanelExtId by remember{mutableStateOf("")};var cepPanelId by remember{mutableStateOf("")};var cepPanelTitle by remember{mutableStateOf("")};var cepPanelHtml by remember{mutableStateOf("")};var cepPanelW by remember{mutableStateOf(0f)};var cepPanelH by remember{mutableStateOf(0f)}"""


KT_V19_PICKERS = r"""    // V19: painel de extensoes CEP (.zxp/.zip) + pacotes de presets.
    // O .zxp e um ZIP: descompactado AQUI em Kotlin (ZipInputStream, mesmo
    // padrao do unzipAep da V17 — o motor JS nao descompacta ZIP), com os
    // caminhos preservados; cada arquivo sobe por ae.stageExtensionFile e a
    // instalacao finaliza em ae.installExtension (que valida o manifesto
    // CSXS/manifest.xml no motor). Extensoes sao DADOS, nunca apps: nada
    // aqui instala APK nem executa codigo nativo. O painel abre num WebView
    // PROPRIO (separado do motor) com a ponte CepPanelBridge.
    fun unzipExtension(bytes:ByteArray):List<Pair<String,ByteArray>>{
        val out=mutableListOf<Pair<String,ByteArray>>()
        var total=0L
        java.util.zip.ZipInputStream(bytes.inputStream()).use{zip->
            var entry=zip.nextEntry
            var count=0
            while(entry!=null){
                if(count++>500)error("ZIP com entradas demais (máx. 500)")
                val raw=entry.name.replace('\\','/')
                if(!entry.isDirectory&&raw.isNotBlank()){
                    val parts=raw.split('/').filter{it.isNotEmpty()&&it!="."}
                    if(parts.any{it==".."})error("ZIP inválido: caminho com \"..\" ("+raw+")")
                    val path=parts.joinToString("/")
                    val data=zip.readBytes()
                    if(data.size>4*1024*1024)error("Arquivo \""+path+"\" muito grande (máx. 4 MB)")
                    total+=data.size
                    if(total>20*1024*1024)error("Extensão muito grande (máx. 20 MB)")
                    out.add(path to data)
                }
                entry=zip.nextEntry
            }
        }
        if(out.isEmpty())error("ZIP vazio")
        return out
    }
    suspend fun uploadExtensionFiles(uploadId:String,files:List<Pair<String,ByteArray>>){
        for((path,data) in files){
            val b64=withContext(Dispatchers.Default){Base64.encodeToString(data,Base64.NO_WRAP)}
            client.rpc("ae.stageExtensionFile",args("uploadId" to uploadId,"path" to path,"data" to b64))
        }
    }
    val aeExtensionPicker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){ uri:Uri? ->
        if(uri!=null){run{
            val resolver=context.contentResolver
            val name=withContext(Dispatchers.IO){resolver.query(uri,arrayOf(OpenableColumns.DISPLAY_NAME),null,null,null)?.use{if(it.moveToFirst())it.getString(0) else null}?: "extensao.zxp"}
            val bytes=withContext(Dispatchers.IO){resolver.openInputStream(uri)?.use{it.readBytes()}?:error("Não foi possível ler o arquivo")}
            if(bytes.size>20*1024*1024)error("Extensão muito grande (máx. 20 MB)")
            val files=withContext(Dispatchers.Default){unzipExtension(bytes)}
            val uploadId=java.util.UUID.randomUUID().toString()
            try{
                uploadExtensionFiles(uploadId,files)
                val r=client.rpc("ae.installExtension",args("uploadId" to uploadId,"name" to name)) as JSONObject
                aeExtensions=r.optJSONArray("extensions")
                aeExtOutput="Extensão \""+name+"\" instalada."
            }catch(e:Exception){runCatching{client.rpc("ae.abortExtensionUpload",args("uploadId" to uploadId))};throw e}
        }}
    }
    fun pickExtension(){if(busy||!ready)return;aeExtensionPicker.launch(arrayOf("*/*"))}
    val aePackPicker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){ uri:Uri? ->
        if(uri!=null){run{
            val extId=aePackExtId
            if(extId.isBlank())error("Escolha a extensão antes de instalar o pacote")
            val resolver=context.contentResolver
            val name=withContext(Dispatchers.IO){resolver.query(uri,arrayOf(OpenableColumns.DISPLAY_NAME),null,null,null)?.use{if(it.moveToFirst())it.getString(0) else null}?: "pacote.zip"}
            val packName=name.substringBeforeLast('.')
            val bytes=withContext(Dispatchers.IO){resolver.openInputStream(uri)?.use{it.readBytes()}?:error("Não foi possível ler o arquivo")}
            if(bytes.size>20*1024*1024)error("Pacote muito grande (máx. 20 MB)")
            val files=withContext(Dispatchers.Default){unzipExtension(bytes)}
            val uploadId=java.util.UUID.randomUUID().toString()
            try{
                uploadExtensionFiles(uploadId,files)
                client.rpc("ae.installExtensionPack",args("uploadId" to uploadId,"extId" to extId,"name" to packName))
                val r=client.rpc("ae.listExtensions") as JSONObject
                aeExtensions=r.optJSONArray("extensions")
                aeExtOutput="Pacote \""+packName+"\" instalado."
            }catch(e:Exception){runCatching{client.rpc("ae.abortExtensionUpload",args("uploadId" to uploadId))};throw e}
        }}
    }
    fun pickPack(extId:String){if(busy||!ready)return;aePackExtId=extId;aePackPicker.launch(arrayOf("*/*"))}
    suspend fun openCepPanelNow(extId:String,panelId:String){
        val r=client.rpc("ae.openExtensionPanel",args("extId" to extId,"panelId" to panelId)) as JSONObject
        cepPanelExtId=extId;cepPanelId=r.optString("panelId")
        cepPanelTitle=r.optString("title",r.optString("name","Painel"))
        cepPanelHtml=r.optString("html")
        cepPanelW=r.optDouble("width",640.0).toFloat().coerceIn(280f,1000f)
        cepPanelH=r.optDouble("height",480.0).toFloat().coerceIn(200f,800f)
        if(r.optString("startupNote","").isNotBlank())aeExtOutput=r.optString("startupNote")
        cepPanelOpen=true
    }
    fun openCepPanel(extId:String,panelId:String){run{openCepPanelNow(extId,panelId)}}
    fun openExtensionById(id:String){run{
        val list=(client.rpc("ae.listExtensions") as JSONObject).optJSONArray("extensions")
        aeExtensions=list
        val ext=list?.objects()?.firstOrNull{it.optString("id")==id}
        val panel=ext?.optJSONArray("panels")?.optJSONObject(0)
        if(panel==null)error("Extensão \""+id+"\" não instalada ou sem painéis")
        openCepPanelNow(id,panel.optString("id"))
    }}
    fun closeCepPanel(){cepPanelOpen=false;cepPanelHtml=""}
"""


KT_V19_EFFECTS_BUTTON = r"""
                        Button(onClick={run{val r=client.rpc("ae.listExtensions") as JSONObject;aeExtensions=r.optJSONArray("extensions");aeExtensionsOpen=true}},modifier=Modifier.fillMaxWidth().padding(top=8.dp),enabled=!busy,colors=ButtonDefaults.buttonColors(containerColor=Am.Button,contentColor=Am.OnDark)){Text("Extensões do AE",fontSize=12.sp)}"""


KT_V19_MENU = r""";TextButton(onClick={dismiss();run{val r=client.rpc("ae.listExtensions") as JSONObject;aeExtensions=r.optJSONArray("extensions");aeExtensionsOpen=true}},enabled=ready&&!busy){Text("Extensões do AE")}"""


KT_V19_DIALOGS = r"""
    if(aeExtensionsOpen){AlertDialog(onDismissRequest={aeExtensionsOpen=false},title={Text("Extensões do AE")},text={Column(Modifier.verticalScroll(rememberScrollState())){
        Text("Extensões CEP (.zxp/.zip) abrem num painel próprio e falam com o editor por CSInterface.evalScript (motor da V18). Scripts .jsxbin não executam — use o .jsx fonte. Pacotes de presets (.ffx/.aep) entram como dados da extensão.",fontSize=13.sp)
        val list=aeExtensions?.objects()?:emptyList()
        if(list.isEmpty())Text("Nenhuma extensão instalada.",fontSize=13.sp) else list.forEach{e->Column{
            Text(e.optString("name",e.optString("id"))+" — v"+e.optString("version","?"),fontSize=13.sp,fontWeight=FontWeight.SemiBold)
            val panels=e.optJSONArray("panels")?.objects()?:emptyList()
            panels.forEach{p->Row(verticalAlignment=Alignment.CenterVertically){
                Text(p.optString("title",p.optString("id")),Modifier.weight(1f),fontSize=13.sp)
                TextButton(onClick={openCepPanel(e.optString("id"),p.optString("id"))},enabled=!busy){Text("Abrir",fontSize=12.sp)}
            }}
            Row{
                TextButton(onClick={pickPack(e.optString("id"))},enabled=!busy){Text("Instalar pacote…",fontSize=12.sp)}
                TextButton(onClick={run{val r=client.rpc("ae.removeExtension",args("id" to e.optString("id"))) as JSONObject;aeExtensions=r.optJSONArray("extensions")}},enabled=!busy){Text("Remover",fontSize=12.sp)}
            }
            val packs=e.optInt("packs",0)
            if(packs>0)Text(packs.toString()+" pacote(s) de presets instalado(s).",fontSize=12.sp)
        }}
        TextButton(onClick={pickExtension()},enabled=!busy){Text("Instalar extensão (.zxp/.zip)…")}
        if(aeExtOutput.isNotEmpty())Text(aeExtOutput,fontSize=12.sp,modifier=Modifier.padding(top=8.dp))
    }},confirmButton={TextButton(onClick={aeExtensionsOpen=false}){Text("Fechar")}})}
    if(cepPanelOpen){Dialog(onDismissRequest={closeCepPanel()},properties=DialogProperties(usePlatformDefaultWidth=false,dismissOnBackPress=true,dismissOnClickOutside=false)){
        BackHandler{closeCepPanel()}
        val cepDensity=LocalDensity.current
        Box(Modifier.size(cepPanelW.dp,cepPanelH.dp).clip(RoundedCornerShape(12.dp)).background(Am.Panel)){
            Column(Modifier.fillMaxSize()){
                Row(Modifier.fillMaxWidth().height(40.dp).padding(horizontal=8.dp),verticalAlignment=Alignment.CenterVertically){
                    Text(cepPanelTitle,Modifier.weight(1f),fontSize=14.sp,fontWeight=FontWeight.SemiBold,color=Am.OnDark,maxLines=1,overflow=TextOverflow.Ellipsis)
                    TextButton(onClick={closeCepPanel()}){Text("Fechar",fontSize=12.sp)}
                }
                Box(Modifier.weight(1f).fillMaxWidth()){
                    AndroidView(factory={ ctx ->
                        val pv=WebView(ctx)
                        pv.setBackgroundColor(android.graphics.Color.BLACK)
                        val s=pv.settings
                        s.javaScriptEnabled=true;s.domStorageEnabled=true
                        s.allowFileAccess=false;s.allowContentAccess=false
                        s.allowFileAccessFromFileURLs=false;s.allowUniversalAccessFromFileURLs=false
                        s.mixedContentMode=WebSettings.MIXED_CONTENT_NEVER_ALLOW
                        s.mediaPlaybackRequiresUserGesture=false
                        pv.webViewClient=object:WebViewClient(){
                            override fun shouldOverrideUrlLoading(w:WebView,r:WebResourceRequest):Boolean{return true}
                            override fun shouldInterceptRequest(w:WebView,r:WebResourceRequest):WebResourceResponse?{return WebResourceResponse("text/plain","UTF-8",ByteArrayInputStream(ByteArray(0)))}
                        }
                        val bridge=CepPanelBridge(cepPanelExtId,pv,client,scope,onClose={closeCepPanel()},onOpenExtension={id->openExtensionById(id)},onApplied={refresh()})
                        pv.addJavascriptInterface(bridge,"GenesysPanelBridge")
                        pv.loadDataWithBaseURL("https://genesys-extension/"+cepPanelExtId+"/",cepPanelHtml,"text/html","UTF-8",null)
                        pv
                    },modifier=Modifier.fillMaxSize(),onRelease={it.destroy()})
                }
            }
            Box(Modifier.align(Alignment.BottomEnd).size(28.dp).pointerInput(cepPanelExtId){detectDragGestures{change,drag->change.consume();val dx=with(cepDensity){drag.x.toDp().value};val dy=with(cepDensity){drag.y.toDp().value};cepPanelW=(cepPanelW+dx).coerceIn(280f,1000f);cepPanelH=(cepPanelH+dy).coerceIn(200f,800f)}}.drawBehind{val c=Color(0xFF8A8F9C);drawLine(c,Offset(size.width-16f,size.height-4f),Offset(size.width-4f,size.height-16f),strokeWidth=2f);drawLine(c,Offset(size.width-10f,size.height-4f),Offset(size.width-4f,size.height-10f),strokeWidth=2f)})
        }
    }}
"""


def main():
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("source")
    host_p = root / "ui/engine-host.html"
    api_p = root / "ui/genesys-native-api.js"
    kt_p = root / "android/app/src/main/kotlin/app/genesys/migration/NativeWorkspace.kt"
    ae_p = root / "ui/ae-data.js"
    gpu_p = root / "ui/gpu-data.js"
    script_p = root / "ui/ae-script.js"
    ext_p = root / "ui/ae-extensions.js"

    h = host_p.read_text(encoding="utf-8")
    api = api_p.read_text(encoding="utf-8")
    kt = kt_p.read_text(encoding="utf-8")
    a = ae_p.read_text(encoding="utf-8")
    g = gpu_p.read_text(encoding="utf-8")

    # ---- guardas: falhar se a V19 ja foi aplicada ----
    assert "ae-extensions.js" not in h, "V19 já aplicada em engine-host.html"
    assert "'ae.installExtension'" not in api, "V19 já aplicada em genesys-native-api.js"
    assert "CepPanelBridge" not in kt, "V19 já aplicada em NativeWorkspace.kt"
    assert not ext_p.exists(), "V19 já aplicada (ui/ae-extensions.js existe)"
    # ---- guardas: falhar se a arvore nao e pos-V18 ----
    assert "'ae.evalScript'" in api, "árvore não é pós-V18 (falta ae.evalScript)"
    assert "ae-script.js" in h, "árvore não é pós-V18 (falta ae-script.js em engine-host.html)"
    assert "aeScriptOpen" in kt, "árvore não é pós-V18 (falta aeScriptOpen)"
    assert script_p.exists(), "árvore não é pós-V18 (falta ui/ae-script.js)"
    assert "'ae.importAep'" in api, "árvore não é pós-V17 (falta ae.importAep)"
    assert '"ae-fractal-noise"' in g, "árvore não é pós-V15 (falta ae-fractal-noise em gpu-data.js)"
    assert '"ADBE Fractal Noise"' in a, "árvore não é pós-V16 (falta ADBE Fractal Noise em ae-data.js)"
    assert "effects.setParamsLive" in api, "árvore não é pós-V14 (falta effects.setParamsLive)"
    assert "AeCurvesEditor" in kt, "árvore não é pós-V14 (falta AeCurvesEditor)"

    # ---- ui/ae-extensions.js (NOVO) ----
    ext_p.write_text(AE_EXTENSIONS_JS, encoding="utf-8")

    # ---- ui/engine-host.html: carrega ae-extensions.js depois de ae-script.js ----
    h = rep(h, '<script src="ae-script.js"></script>\n<script src="genesys-native-api.js"></script>',
               '<script src="ae-script.js"></script>\n<script src="ae-extensions.js"></script>\n<script src="genesys-native-api.js"></script>')

    # ---- ui/genesys-native-api.js: cola + 11 RPCs ae.* ----
    api = rep(api, '  const operations={', API_V19_HELPERS + '  const operations={')
    api = rep(api, "    'ae.removeScript':a=>({scripts:AeScript.removeScript(a.name)}),\n  };",
                 "    'ae.removeScript':a=>({scripts:AeScript.removeScript(a.name)}),\n" + API_V19_RPCS + "  };")

    # ---- NativeWorkspace.kt: imports + ponte + estados + pickers + botao + menu + dialogos ----
    kt = rep(kt, 'import android.webkit.WebView\n',
                 'import android.webkit.WebView\n' + KT_V19_IMPORTS + '\n')
    kt = rep(kt, '@Composable private fun Workspace(web:WebView) {',
                 KT_V19_BRIDGE + '@Composable private fun Workspace(web:WebView) {')
    kt = rep(kt, 'var aeScriptName by remember{mutableStateOf("")}',
                 'var aeScriptName by remember{mutableStateOf("")}' + KT_V19_STATE)
    kt = rep(kt, '    fun pickJsx(){if(busy||!ready)return;aeScriptPicker.launch(arrayOf("*/*"))}',
                 KT_V19_PICKERS + '    fun pickJsx(){if(busy||!ready)return;aeScriptPicker.launch(arrayOf("*/*"))}')
    kt = rep(kt, ',colors=ButtonDefaults.buttonColors(containerColor=Am.Button,contentColor=Am.OnDark)){Text("Scripts do AE",fontSize=12.sp)}',
                 ',colors=ButtonDefaults.buttonColors(containerColor=Am.Button,contentColor=Am.OnDark)){Text("Scripts do AE",fontSize=12.sp)}' + KT_V19_EFFECTS_BUTTON)
    kt = rep(kt, ';TextButton(onClick={dismiss();run{val r=client.rpc("ae.listScripts") as JSONObject;aeScripts=r.optJSONArray("scripts");aeScriptOpen=true}},enabled=ready&&!busy){Text("Scripts do AE")}',
                 ';TextButton(onClick={dismiss();run{val r=client.rpc("ae.listScripts") as JSONObject;aeScripts=r.optJSONArray("scripts");aeScriptOpen=true}},enabled=ready&&!busy){Text("Scripts do AE")}' + KT_V19_MENU)
    kt = rep(kt, '    if(exportInfo!=null){val info=exportInfo!!;',
                 KT_V19_DIALOGS + '\n    if(exportInfo!=null){val info=exportInfo!!;')

    host_p.write_text(h, encoding="utf-8")
    api_p.write_text(api, encoding="utf-8")
    kt_p.write_text(kt, encoding="utf-8")
    print("Genesys V19 overlay applied: painel de extensoes CEP (.zxp/.zip) + pacotes de presets, 11 RPCs ae.*, UI Extensoes do AE")


if __name__ == "__main__":
    main()
