from pathlib import Path
import sys
root=Path(sys.argv[1])
kt=root/"android/app/src/main/kotlin/app/genesys/migration/NativeWorkspace.kt"
eh=root/"ui/engine-host.html"
api=root/"ui/genesys-native-api.js"
def rep(s,a,b):
    assert s.count(a)==1, (a[:100],s.count(a))
    return s.replace(a,b,1)
s=kt.read_text()
# Guardas V10: recusa segunda aplicação e exige o arquivo pós-V9 corrigido
assert "playClock" in s and "RotAxisRow" in s and "previewMenu" in s, "NativeWorkspace.kt não é pós-V9 (faltam marcadores V9)"
assert "proj3" in eh.read_text(), "engine-host.html não é pós-V9 (falta proj3)"
assert "livePending" not in s and "bubbleX" not in s, "V10 já aplicada em NativeWorkspace.kt"
# V10-1a - frame() ganha tamanho: o caminho ao vivo pede bitmap pequeno, o resto continua 480
s=rep(s,'    suspend fun frame(live:Boolean=false){val r=client.rpc(if(live) "preview.live" else "preview.frame",if(live) JSONObject() else args("maxSide" to 480)) as JSONObject; image=withContext(Dispatchers.Default){val bytes=Base64.decode(r.getString("dataUrl").substringAfter(\',\'),Base64.DEFAULT);BitmapFactory.decodeByteArray(bytes,0,bytes.size)?.asImageBitmap()}}','    suspend fun frame(live:Boolean=false,maxSide:Int=480){val r=client.rpc(if(live) "preview.live" else "preview.frame",args("maxSide" to maxSide)) as JSONObject; image=withContext(Dispatchers.Default){val bytes=Base64.decode(r.getString("dataUrl").substringAfter(\',\'),Base64.DEFAULT);BitmapFactory.decodeByteArray(bytes,0,bytes.size)?.asImageBitmap()}}')
# V10-1b - liveTransform: valor em todo evento do dedo, sem o throttle de 60ms que descartava a maioria dos eventos; padrão "pendente mais recente" (o último valor nunca é descartado, só os intermediários já superados); bitmap ao vivo pequeno (240px) com throttle próprio de ~50ms
s=rep(s,'''    var liveBusy by remember{mutableStateOf(false)}
    var liveAt by remember{mutableStateOf(0L)}
    fun liveTransform(id:String,values:JSONObject){ if(liveBusy) return; val now=System.currentTimeMillis(); if(now-liveAt<60) return; liveAt=now; liveBusy=true; scope.launch{ try{ client.rpc("layers.transformLive",args("id" to id,"values" to values)); frame(live=true) }catch(e:Exception){}finally{liveBusy=false} } }''','''    var liveBusy by remember{mutableStateOf(false)}
    var liveAt by remember{mutableStateOf(0L)}
    var livePending by remember{mutableStateOf<Pair<String,JSONObject>?>(null)}
    // V10: valor e bitmap separados. O valor vai em todo evento do dedo (sem o throttle de 60ms que descartava a maioria dos eventos); se um RPC estiver em voo, só o valor mais recente fica pendente e é enviado quando o voo termina — o último valor nunca é descartado, só os intermediários já superados. O bitmap ao vivo é pequeno (240px) e com throttle próprio de ~50ms; o frame em tamanho normal (480) volta no commit do gesto (refresh). O loop do playClock da V9 não muda.
    fun liveTransform(id:String,values:JSONObject){ livePending=id to values; if(liveBusy) return; liveBusy=true; scope.launch{ var p=livePending; while(p!=null){ val cur=p; livePending=null; try{ client.rpc("layers.transformLive",args("id" to cur.first,"values" to cur.second)); val now=System.currentTimeMillis(); if(now-liveAt>=50){liveAt=now;frame(live=true,maxSide=240)} }catch(e:Exception){}; p=livePending }; liveBusy=false; val q=livePending; if(q!=null){livePending=null;liveTransform(q.first,q.second)} } }''')
# V10-3a - botão "anterior": no fim da timeline vai para o início, senão frame anterior como antes
s=rep(s,'Bar(ChromeIcons.SkipBack,"Frame anterior",!busy&&!playing){command("timeline.seek",args("seconds" to (time-1.0/fps).coerceAtLeast(0.0)))}','Bar(ChromeIcons.SkipBack,"Frame anterior",!busy&&!playing){command("timeline.seek",args("seconds" to if(time>=duration-1.0/fps)0.0 else (time-1.0/fps).coerceAtLeast(0.0)))}')
# V10-3b - botão play: parado no fim, volta ao início e toca numa única ação sequencial (seek(0) + play + refresh); no meio, play normal; tocando, pausa como antes
s=rep(s,'Bar(if(playing)ChromeIcons.Pause else ChromeIcons.Play,"Reproduzir ou pausar",!busy){command(if(playing)"timeline.pause" else "timeline.play")}','Bar(if(playing)ChromeIcons.Pause else ChromeIcons.Play,"Reproduzir ou pausar",!busy){if(playing)command("timeline.pause") else if(time>=duration-1.0/fps)run{client.rpc("timeline.seek",args("seconds" to 0.0));client.rpc("timeline.play");refresh()} else command("timeline.play")}')
# V10-2 - playhead como overlay dentro do Box(trackWidth), desenhado DEPOIS da Column (por cima dos clipes e da régua): linha branca de altura total + bolha travada no topo
s=rep(s,'''                        Box(Modifier.offset(x=trackWidth*x(scrub)).width(2.dp).height(14.dp+42.dp*layers.size).background(Am.Accent)){
                            Box(Modifier.offset(x=(-31).dp).width(64.dp).clip(RoundedCornerShape(4.dp)).background(Color(0xFF222222)).padding(vertical=2.dp),contentAlignment=Alignment.Center){Text(tc(scrub,fps),color=Color.White,fontWeight=FontWeight.SemiBold,fontSize=12.sp)}
                        }
                    }''','''                    }
                        // V10: playhead como overlay, irmão da Column (não filho dela), desenhado depois — por cima dos clipes e da faixa de ticks, como o drawPlayhead do original. Linha branca (Am.OnDark) de altura total; bolha separada no topo, com o x travado para ficar sempre visível (mesmo maxOf/min do original). Sem pointerInput: o tap/drag de seek na faixa de ticks continua funcionando por baixo.
                        // A altura usa 14.dp+42.dp*layers.size (a altura exata do conteúdo) em vez de fillMaxHeight: a Column rolável mede os filhos com altura ilimitada e fillMaxHeight receberia restrição infinita.
                        val bubbleX=(trackWidth*x(scrub)-32.dp).coerceIn(0.dp,trackWidth-64.dp)
                        Box(Modifier.offset(x=trackWidth*x(scrub)).width(2.dp).height(14.dp+42.dp*layers.size).background(Am.OnDark)){}
                        Box(Modifier.offset(x=bubbleX).width(64.dp).clip(RoundedCornerShape(4.dp)).background(Color(0xFF222222)).padding(vertical=2.dp),contentAlignment=Alignment.Center){Text(tc(scrub,fps),color=Color.White,fontWeight=FontWeight.SemiBold,fontSize=12.sp)}''')
kt.write_text(s)
# ---- JS: preview.live ganha maxSide opcional (padrão 480, comportamento atual preservado) ----
a=api.read_text()
assert "'preview.live':()=>{" in a, "preview.live não encontrado em genesys-native-api.js"
assert "'preview.live':a=>" not in a, "V10 já aplicada em genesys-native-api.js"
a=rep(a,"'preview.live':()=>{requireProject();let c=document.createElement('canvas'),k=Math.min(1,480/Math.max(cv.width,cv.height));","'preview.live':a=>{requireProject();let m=Math.min(1024,Math.max(32,Number(a.maxSide)||480)),c=document.createElement('canvas'),k=Math.min(1,m/Math.max(cv.width,cv.height));")
api.write_text(a)
print("Genesys V10 overlay applied")
