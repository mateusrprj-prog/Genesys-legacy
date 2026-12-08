// genesys-export.jsx — Genesys V17
// Exporta o projeto aberto no After Effects de desktop como JSON, num formato
// que o importador Genesys le (RPC ae.importAepJson). Alternativa barata ao
// parser binario de .aep quando o projeto e complexo demais para o RIFX.
//
// COMO USAR (no After Effects de desktop):
//   1. Abra o projeto .aep no After Effects.
//   2. File > Scripts > Run Script File... e escolha este genesys-export.jsx.
//   3. Escolha onde salvar o .json.
//   4. No Genesys (celular): menu Genesys > "Importar projeto .aep / .json"
//      e escolha o .json. A midia referenciada (footage) e relinkada depois,
//      escolhendo os arquivos no dialogo de relink.
//
// O QUE E EXPORTADO: comps (nome, dimensoes, fps, duracao), camadas (tipo,
// nome, in/out, transformacao com keyframes, efeitos com matchName +
// parametros + keyframes, blending mode, pai, mascaras) e footage (nome do
// arquivo + caminho original). Expressoes sao exportadas como texto e o
// importador usa o valor estatico COM AVISO (o avaliador e V20).
//
// LIMITACOES (honestas): o script nao foi testado contra um After Effects
// real — foi escrito a partir da documentacao publica do ExtendScript e o
// FORMATO do JSON foi validado no Genesys contra um JSON sintetico. Se um
// item falhar (propriedade que nao existe, efeito sem matchName etc.), o
// erro fica registrado no array "warnings" do JSON e a exportacao continua
// — nada trava o arquivo inteiro. Mascaras sao exportadas (nome, modo,
// vertices) mas o Genesys ainda nao tem mascaras: a camada entra sem
// mascara, com aviso. Camadas 3D exportam X/Y Rotation e Z; o Genesys usa
// RX/RY/Z da camada.
//
// ExtendScript e ES3: sem const/let, sem JSON nativo, sem Array.isArray,
// sem forEach — por isso o serializador JSON e proprio e os lacos sao for.
// Nao usa nada do motor de scripts da V18: roda no AE de desktop.
//
// Formato do JSON (versao 1) — ver GENESYS_V17.md §3 para o esquema completo.
// Keyframes: {t (segundos), v (numero ou [x,y,...]), outTx, outTy, inTx, inTy}
// onde outTx/inTx sao segundos e outTy/inTy sao unidades de valor (mesma
// convencao do parser .ffx da V16); a tangente sai do KeyframeEase do AE:
//   outTx = influenciaOut/100 * (tProx - t) ; outTy = velocidadeOut * outTx
//   inTx  = influenciaIn/100  * (t - tAnt)  ; inTy  = velocidadeIn  * inTx
// (o importador usa o 1o componente da tangente para o easing, como a V16).
(function () {
    var VERSION = 1;

    // ---- utilidades ES3 ----
    function isArr(x) { return Object.prototype.toString.call(x) === '[object Array]'; }
    function isNum(x) { return typeof x === 'number' && isFinite(x); }
    function esc(s) {
        s = String(s);
        var out = '', i, c;
        for (i = 0; i < s.length; i++) {
            c = s.charAt(i);
            if (c === '"') out += '\\"';
            else if (c === '\\') out += '\\\\';
            else if (c === '\n') out += '\\n';
            else if (c === '\r') out += '\\r';
            else if (c === '\t') out += '\\t';
            else if (c.charCodeAt(0) < 32) out += '\\u' + ('000' + c.charCodeAt(0).toString(16)).slice(-4);
            else out += c;
        }
        return '"' + out + '"';
    }
    function toJSON(v) {
        if (v === null || v === undefined) return 'null';
        if (typeof v === 'boolean') return v ? 'true' : 'false';
        if (isNum(v)) return String(v);
        if (typeof v === 'string') return esc(v);
        if (isArr(v)) {
            var parts = [], i;
            for (i = 0; i < v.length; i++) parts.push(toJSON(v[i]));
            return '[' + parts.join(',') + ']';
        }
        if (typeof v === 'object') {
            var k, p = [];
            for (k in v) { if (v.hasOwnProperty(k)) p.push(esc(k) + ':' + toJSON(v[k])); }
            return '{' + p.join(',') + '}';
        }
        return esc(String(v));
    }
    function num(x, dflt) { return isNum(x) ? x : dflt; }
    function vec(v) {
        // valor de propriedade do AE -> numero ou array de numeros
        if (isNum(v)) return v;
        if (isArr(v)) {
            var out = [], i;
            for (i = 0; i < v.length; i++) out.push(num(v[i], 0));
            return out;
        }
        return 0;
    }
    function firstComp(v) {
        // easing do AE: usa o 1o componente (mesma convencao da V16)
        if (isArr(v)) return num(v[0], 0);
        return num(v, 0);
    }

    // ---- keyframes de uma propriedade ----
    function collectKeys(prop, warnings, where) {
        var keys = [];
        try {
            var n = prop.numKeys, i, j, t, v, k;
            for (i = 1; i <= n; i++) {
                t = prop.keyTime(i);
                v = vec(prop.keyValue(i));
                k = { t: t, v: v, outTx: 0, outTy: 0, inTx: 0, inTy: 0 };
                try {
                    var outE = prop.keyOutTemporalEase(i), inE = prop.keyInTemporalEase(i);
                    var tNext = (i < n) ? prop.keyTime(i + 1) : t;
                    var tPrev = (i > 1) ? prop.keyTime(i - 1) : t;
                    if (outE && outE.length) {
                        var oInf = num(outE[0].influence, 0) / 100;
                        var oSpd = firstComp(outE[0].speed);
                        k.outTx = oInf * Math.max(0, tNext - t);
                        k.outTy = oSpd * k.outTx;
                    }
                    if (inE && inE.length) {
                        var iInf = num(inE[0].influence, 0) / 100;
                        var iSpd = firstComp(inE[0].speed);
                        k.inTx = iInf * Math.max(0, t - tPrev);
                        k.inTy = iSpd * k.inTx;
                    }
                } catch (e2) { /* sem easing: tangente zero = hold */ }
                keys.push(k);
            }
        } catch (e) {
            warnings.push(where + ': não foi possível ler os keyframes (' + e.toString() + ')');
        }
        return keys;
    }

    function collectProp(group, propName, warnings, where) {
        // Retorna {value, keys, expression} ou null se a propriedade nao existir.
        var p = null;
        try { p = group.property(propName); } catch (e) { return null; }
        if (p === null || p === undefined) return null;
        var r = { value: null, keys: [], expression: '' };
        try { r.value = vec(p.value); } catch (e) { warnings.push(where + ' / ' + propName + ': valor ilegível'); }
        try { if (p.numKeys > 0) r.keys = collectKeys(p, warnings, where + ' / ' + propName); } catch (e) {}
        try { if (p.expression && p.expression !== '') r.expression = String(p.expression); } catch (e) {}
        return r;
    }

    // ---- efeitos de uma camada ----
    function collectEffects(layer, warnings, where) {
        var out = [];
        var fxGroup = null;
        try { fxGroup = layer.property('Effects'); } catch (e) { return out; }
        if (fxGroup === null || fxGroup === undefined) return out;
        var n = 0, i, j;
        try { n = fxGroup.numProperties; } catch (e) { return out; }
        for (i = 1; i <= n; i++) {
            var fx = null;
            try { fx = fxGroup.property(i); } catch (e) { continue; }
            if (fx === null || fx === undefined) continue;
            var rec = { matchName: '', name: '', params: [] };
            try { rec.matchName = String(fx.matchName || ''); } catch (e) {}
            try { rec.name = String(fx.name || rec.matchName); } catch (e) {}
            if (rec.matchName === '') { warnings.push(where + ': efeito sem matchName ignorado'); continue; }
            var np = 0;
            try { np = fx.numProperties; } catch (e) { np = 0; }
            for (j = 1; j <= np; j++) {
                var prm = null;
                try { prm = fx.property(j); } catch (e) { continue; }
                if (prm === null || prm === undefined) continue;
                // pula grupos (ex.: "Options") — so propriedades com valor
                var hasValue = false;
                try { hasValue = (prm.propertyValueType !== undefined && prm.value !== undefined); } catch (e) {}
                if (!hasValue) continue;
                var pr = { name: '', value: null, keys: [], expression: '' };
                try { pr.name = String(prm.name || ''); } catch (e) {}
                if (pr.name === '') continue;
                try { pr.value = vec(prm.value); } catch (e) { warnings.push(where + ' / ' + rec.name + ' / ' + pr.name + ': valor ilegível'); continue; }
                try { if (prm.numKeys > 0) pr.keys = collectKeys(prm, warnings, where + ' / ' + rec.name + ' / ' + pr.name); } catch (e) {}
                try { if (prm.expression && prm.expression !== '') pr.expression = String(prm.expression); } catch (e) {}
                rec.params.push(pr);
            }
            out.push(rec);
        }
        return out;
    }

    // ---- mascaras de uma camada ----
    function collectMasks(layer, warnings, where) {
        var out = [];
        var mGroup = null;
        try { mGroup = layer.property('Masks'); } catch (e) { return out; }
        if (mGroup === null || mGroup === undefined) return out;
        var n = 0, i;
        try { n = mGroup.numProperties; } catch (e) { return out; }
        for (i = 1; i <= n; i++) {
            var m = null;
            try { m = mGroup.property(i); } catch (e) { continue; }
            if (m === null || m === undefined) continue;
            var rec = { name: '', mode: '', vertices: [] };
            try { rec.name = String(m.name || ''); } catch (e) {}
            try { rec.mode = String(m.property('Mask Mode').value); } catch (e) {}
            try {
                var shape = m.property('Mask Path').value;
                var verts = shape.vertices, k;
                for (k = 0; k < verts.length; k++) rec.vertices.push([num(verts[k][0], 0), num(verts[k][1], 0)]);
            } catch (e) { warnings.push(where + ': máscara "' + rec.name + '" sem vértices legíveis'); }
            out.push(rec);
        }
        return out;
    }

    // ---- tipo da camada ----
    function layerKind(layer) {
        try {
            if (layer instanceof CameraLayer) return 'camera';
            if (layer instanceof LightLayer) return 'light';
            if (layer instanceof TextLayer) return 'text';
            if (layer instanceof ShapeLayer) return 'shape';
        } catch (e) {}
        try { if (layer.adjustmentLayer) return 'adjustment'; } catch (e) {}
        try {
            if (layer instanceof AVLayer) {
                if (layer.source === null || layer.source === undefined) return 'null';
                if (layer.source instanceof CompItem) return 'precomp';
                var f = null;
                try { f = layer.source.mainSource; } catch (e2) {}
                if (f !== null && f !== undefined) {
                    try { if (String(f.constructor).indexOf('SolidSource') >= 0) return 'solid'; } catch (e2) {}
                    try { if (f.isStill !== undefined && layer.hasAudio === false && layer.hasVideo === false) return 'footage'; } catch (e2) {}
                }
                if (layer.hasAudio && !layer.hasVideo) return 'audio';
                return 'footage';
            }
        } catch (e) {}
        return 'footage';
    }

    function collectLayer(layer, comp, warnings) {
        var where = 'Camada "' + layer.name + '"';
        var L = {
            name: String(layer.name || ''),
            type: 'footage',
            source: '', sourcePath: '',
            inPoint: 0, outPoint: 0,
            transform: {},
            effects: [],
            blendingMode: 'Normal',
            parent: '',
            masks: [],
            sourceText: '', font: '', fontSize: 0,
            solidColor: null
        };
        try { L.inPoint = Math.round(num(layer.inPoint, 0) * comp.frameRate); } catch (e) {}
        try { L.outPoint = Math.round(num(layer.outPoint, 0) * comp.frameRate); } catch (e) {}
        try { L.type = layerKind(layer); } catch (e) {}
        try {
            var bm = layer.blendingMode;
            // BlendingMode.NORMAL = 5212 (tabela do guia de scripting do AE).
            // Codigos fora da tabela saem como Outro(<n>) e o importador avisa.
            if (bm === 5212) L.blendingMode = 'Normal';
            else if (bm === 5220) L.blendingMode = 'Add';
            else if (bm === 5244) L.blendingMode = 'Multiply';
            else if (bm === 5252) L.blendingMode = 'Screen';
            else if (bm === 5256) L.blendingMode = 'Overlay';
            else L.blendingMode = 'Outro(' + String(bm) + ')';
        } catch (e) {}
        try { if (layer.parent !== null && layer.parent !== undefined) L.parent = String(layer.parent.name || ''); } catch (e) {}

        // footage: nome do arquivo + caminho original (para o relink)
        try {
            if (layer.source !== null && layer.source !== undefined) {
                try { L.source = String(layer.source.name || ''); } catch (e) {}
                try {
                    var f = layer.source.file;
                    if (f !== null && f !== undefined) L.sourcePath = String(f.fsName || '');
                } catch (e) {}
                if (L.source === '' && L.sourcePath !== '') {
                    var parts = L.sourcePath.split('/');
                    L.source = parts[parts.length - 1];
                    var parts2 = L.source.split('\\');
                    L.source = parts2[parts2.length - 1];
                }
            }
        } catch (e) {}

        // texto
        if (L.type === 'text') {
            try {
                var td = layer.property('Source Text').value;
                L.sourceText = String(td.text || '');
                L.font = String(td.font || '');
                L.fontSize = num(td.fontSize, 0);
            } catch (e) { warnings.push(where + ': texto ilegível (' + e.toString() + ')'); }
        }
        // solido: cor
        if (L.type === 'solid') {
            try {
                var col = layer.source.mainSource.color;
                if (isArr(col) && col.length >= 3) L.solidColor = [num(col[0], 1), num(col[1], 1), num(col[2], 1), num(col[3], 1)];
            } catch (e) { warnings.push(where + ': cor do sólido ilegível'); }
        }

        // transformacao
        var tr = null;
        try { tr = layer.property('Transform'); } catch (e) {}
        if (tr !== null && tr !== undefined) {
            var names = ['Position', 'Scale', 'Rotation', 'Opacity', 'Anchor Point', 'X Rotation', 'Y Rotation', 'Z Rotation'];
            var keys = ['position', 'scale', 'rotation', 'opacity', 'anchorPoint', 'rotationX', 'rotationY', 'rotationZ'];
            var i, r;
            for (i = 0; i < names.length; i++) {
                r = collectProp(tr, names[i], warnings, where);
                if (r !== null) L.transform[keys[i]] = r;
            }
        }

        L.effects = collectEffects(layer, warnings, where);
        L.masks = collectMasks(layer, warnings, where);
        return L;
    }

    function collectFootage(comp, warnings) {
        // lista de footage da comp (para o relink): nome + caminho + tipo + duracao
        var out = [], seen = {}, i, layer, src, rec;
        var n = 0;
        try { n = comp.numLayers; } catch (e) { return out; }
        for (i = 1; i <= n; i++) {
            try { layer = comp.layer(i); } catch (e) { continue; }
            if (layer === null || layer === undefined) continue;
            try { src = layer.source; } catch (e) { src = null; }
            if (src === null || src === undefined) continue;
            if (src instanceof CompItem) continue; // precomp: nao e footage
            rec = { name: '', path: '', kind: 'video', durationFrames: 0 };
            try { rec.name = String(src.name || ''); } catch (e) {}
            try {
                var f = src.file;
                if (f !== null && f !== undefined) rec.path = String(f.fsName || '');
            } catch (e) {}
            if (rec.name === '' && rec.path !== '') {
                var parts = rec.path.split('/');
                rec.name = parts[parts.length - 1];
                var parts2 = rec.name.split('\\');
                rec.name = parts2[parts2.length - 1];
            }
            if (rec.name === '') continue;
            if (seen[rec.name]) continue;
            seen[rec.name] = true;
            try {
                var low = rec.name.toLowerCase();
                if (/(\.png|\.jpe?g|\.webp|\.gif|\.bmp|\.tiff?)$/.test(low)) rec.kind = 'image';
                else if (/(\.mp3|\.wav|\.aac|\.ogg|\.m4a|\.flac)$/.test(low)) rec.kind = 'audio';
                else rec.kind = 'video';
            } catch (e) {}
            try { rec.durationFrames = Math.round(num(src.duration, 0) * comp.frameRate); } catch (e) {}
            out.push(rec);
        }
        return out;
    }

    function collectComp(comp, warnings) {
        var C = {
            name: String(comp.name || ''),
            width: num(comp.width, 0),
            height: num(comp.height, 0),
            fps: num(comp.frameRate, 30),
            durationFrames: Math.round(num(comp.duration, 0) * num(comp.frameRate, 30)),
            layers: []
        };
        var n = 0, i;
        try { n = comp.numLayers; } catch (e) {}
        for (i = 1; i <= n; i++) {
            var layer = null;
            try { layer = comp.layer(i); } catch (e) { continue; }
            if (layer === null || layer === undefined) continue;
            try {
                if (layer.enabled === false) warnings.push('Camada "' + layer.name + '" está desativada no AE — importada como visível');
            } catch (e) {}
            try { C.layers.push(collectLayer(layer, comp, warnings)); }
            catch (e) { warnings.push('Camada "' + layer.name + '" não exportada (' + e.toString() + ')'); }
        }
        C.footage = collectFootage(comp, warnings);
        return C;
    }

    // ---- main ----
    function main() {
        var warnings = [];
        if (app.project === null || app.project === undefined) {
            alert('Nenhum projeto aberto no After Effects.');
            return;
        }
        var out = {
            format: 'genesys-aep-json',
            version: VERSION,
            generator: 'genesys-export.jsx 1.0 (Genesys V17)',
            project: { name: '' },
            comps: [],
            warnings: warnings
        };
        try { out.project.name = String(app.project.file ? app.project.file.name : app.project.name || ''); } catch (e) {}
        var items = app.project.items, n = 0, i;
        try { n = items.length; } catch (e) {}
        for (i = 1; i <= n; i++) {
            var it = null;
            try { it = items[i]; } catch (e) { continue; }
            if (it === null || it === undefined) continue;
            try {
                if (it instanceof CompItem) out.comps.push(collectComp(it, warnings));
            } catch (e) { warnings.push('Comp "' + it.name + '" não exportada (' + e.toString() + ')'); }
        }
        if (out.comps.length === 0) {
            alert('Nenhuma composição encontrada neste projeto.');
            return;
        }
        var file = File.saveDialog('Salvar JSON para o Genesys', 'JSON:*.json');
        if (file === null) return;
        if (!/\.json$/i.test(file.name)) file = new File(file.fsName + '.json');
        file.encoding = 'UTF-8';
        if (!file.open('w')) { alert('Não foi possível escrever o arquivo.'); return; }
        try { file.write(toJSON(out)); } finally { file.close(); }
        var totalLayers = 0, c;
        for (c = 0; c < out.comps.length; c++) totalLayers += out.comps[c].layers.length;
        $.writeln('genesys-export: ' + out.comps.length + ' comp(s), ' + totalLayers + ' camada(s), ' + warnings.length + ' aviso(s). Arquivo: ' + file.fsName);
        alert('Exportado para o Genesys:\n' + out.comps.length + ' composição(ões), ' + totalLayers + ' camada(s)' +
            (warnings.length ? ('\n' + warnings.length + ' aviso(s) — veja o campo "warnings" do JSON.') : '') +
            '\n\nNo celular: Genesys > menu > "Importar projeto .aep / .json" e escolha este arquivo.');
    }

    try { main(); } catch (e) { alert('genesys-export.jsx falhou: ' + e.toString()); }
})();
