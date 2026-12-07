from pathlib import Path
import sys
root=Path(sys.argv[1])
kt=root/"android/app/src/main/kotlin/app/genesys/migration/NativeWorkspace.kt"
js=root/"ui/genesys-native-api.js"
def rep(s,a,b):
    assert s.count(a)==1, (a[:100],s.count(a))
    return s.replace(a,b,1)
def line(s,prefix,new):
    rows=[r for r in s.splitlines() if r.lstrip().startswith(prefix)]
    assert len(rows)==1,(prefix,len(rows))
    return rep(s,rows[0],new)
s=kt.read_text()
# Guardas V8: recusa segunda aplicação e exige o arquivo pós-V7
assert "transformLive" not in s and "livePatch" not in s and "MagnifierIcon" not in s, "V8 já aplicada em NativeWorkspace.kt"
assert "GridIcon" in s and '"Nenhuma camada ainda"' in s, "NativeWorkspace.kt não é pós-V7 (faltam marcadores V7)"
# V8-0 - import do gesto de pinça (hoje só detectDragGestures e detectTapGestures)
s=line(s,"import androidx.compose.foundation.gestures.detectTapGestures","import androidx.compose.foundation.gestures.detectTapGestures\nimport androidx.compose.foundation.gestures.detectTransformGestures")
# V8-5 - helper liveTransform com throttle ~60ms (não usa busy, não bloqueia a UI)
s=rep(s,'    fun command(method:String,a:JSONObject=JSONObject(),after:()->Unit={})=run{client.rpc(method,a);refresh();after()}','''    fun command(method:String,a:JSONObject=JSONObject(),after:()->Unit={})=run{client.rpc(method,a);refresh();after()}
    var liveBusy by remember{mutableStateOf(false)}
    var liveAt by remember{mutableStateOf(0L)}
    fun liveTransform(id:String,values:JSONObject){ if(liveBusy) return; val now=System.currentTimeMillis(); if(now-liveAt<60) return; liveAt=now; liveBusy=true; scope.launch{ try{ client.rpc("layers.transformLive",args("id" to id,"values" to values)); frame(live=true) }catch(e:Exception){}finally{liveBusy=false} } }''')
# V8-2 - selo de zoom no canto superior esquerdo do preview: Box pai + selo com lupa
s=rep(s,'                BoxWithConstraints(Modifier.weight(1f).fillMaxHeight().padding(6.dp),contentAlignment=Alignment.Center){\n                    val bitmap=image','''                Box(Modifier.weight(1f).fillMaxHeight()){
                BoxWithConstraints(Modifier.fillMaxSize().padding(6.dp),contentAlignment=Alignment.Center){
                    val bitmap=image''')
s=rep(s,'                    }else Text("Preview",color=Am.Caption)\n                }','''                    }else Text("Preview",color=Am.Caption)
                }
                Box(Modifier.align(Alignment.TopStart).padding(10.dp).clip(RoundedCornerShape(6.dp)).background(Color.Black.copy(alpha=.4f)).padding(horizontal=8.dp,vertical=4.dp)){Row(verticalAlignment=Alignment.CenterVertically){MagnifierIcon(Color.White,Modifier.size(13.dp));Spacer(Modifier.width(4.dp));Text("${(previewFit*100).roundToInt()}%",color=Color.White,fontSize=11.sp)}}
                }''')
# V8-2 - trilho direito: contêiner Am.Panel 56dp + rótulos + bloco de zoom −/%/+
s=rep(s,'''                Column(Modifier.width(40.dp),horizontalAlignment=Alignment.CenterHorizontally){
                    IconButton(onClick={grid=!grid}){GridIcon(if(grid)Am.Accent else Am.OnDark,Modifier.size(20.dp))}
                    Bar(PanelIcons.Camera,"Alternar câmera",!busy){command("preview.camera")}
                    Column(horizontalAlignment=Alignment.CenterHorizontally){IconButton(onClick={previewFit=if(previewFit==1f).75f else 1f}){Icon(ChromeIcons.Fullscreen,"Ajustar zoom do preview",Modifier.size(20.dp),tint=Am.OnDark)};Text(if(previewFit==1f)"75%" else "100%",fontSize=9.sp,color=Am.Caption)}
                    IconButton(enabled=!busy,onClick={run{frame()}}){Icon(PanelIcons.TabRotate,"Atualizar preview",Modifier.size(22.dp),tint=Am.OnDark)}
                }''','''                Column(Modifier.width(56.dp).clip(RoundedCornerShape(8.dp)).background(Am.Panel).padding(vertical=6.dp),horizontalAlignment=Alignment.CenterHorizontally){
                    Column(horizontalAlignment=Alignment.CenterHorizontally){IconButton(onClick={grid=!grid}){GridIcon(if(grid)Am.Accent else Am.OnDark,Modifier.size(20.dp))};Text("Grade",fontSize=8.sp,color=Am.Caption)}
                    Column(horizontalAlignment=Alignment.CenterHorizontally){Bar(PanelIcons.Camera,"Alternar câmera",!busy){command("preview.camera")};Text("Câmera",fontSize=8.sp,color=Am.Caption)}
                    Column(Modifier.border(1.dp,Am.Line,RoundedCornerShape(6.dp)).padding(vertical=2.dp),horizontalAlignment=Alignment.CenterHorizontally){Box(Modifier.clickable{previewFit=(previewFit+0.25f).coerceAtMost(1f)}.padding(horizontal=10.dp,vertical=2.dp)){Text("+",fontSize=18.sp,color=Am.OnDark)};Text("${(previewFit*100).roundToInt()}%",fontSize=10.sp,color=Am.Caption);Box(Modifier.clickable{previewFit=(previewFit-0.25f).coerceAtLeast(0.5f)}.padding(horizontal=10.dp,vertical=2.dp)){Text("−",fontSize=18.sp,color=Am.OnDark)}}
                    Column(horizontalAlignment=Alignment.CenterHorizontally){IconButton(enabled=!busy,onClick={run{frame()}}){Icon(PanelIcons.TabRotate,"Atualizar preview",Modifier.size(22.dp),tint=Am.OnDark)};Text("Atualizar",fontSize=8.sp,color=Am.Caption)}
                }''')
# V8-1 - transporte com 7 botões (play 4º de 7 = centro exato); + sai daqui e vai para a timeline
s=rep(s,'            Row(Modifier.fillMaxWidth().height(44.dp).background(Am.TopBar),horizontalArrangement=Arrangement.SpaceEvenly,verticalAlignment=Alignment.CenterVertically){Bar(ChromeIcons.Undo,"Desfazer",!busy){command("history.undo")};Bar(ChromeIcons.Redo,"Refazer",!busy){command("history.redo")};Bar(ChromeIcons.SkipBack,"Frame anterior",!busy&&!playing){command("timeline.seek",args("seconds" to (time-1.0/fps).coerceAtLeast(0.0)))};Bar(if(playing)ChromeIcons.Pause else ChromeIcons.Play,"Reproduzir ou pausar",!busy){command(if(playing)"timeline.pause" else "timeline.play")};Bar(ChromeIcons.SkipForward,"Próximo frame",!busy&&!playing){command("timeline.seek",args("seconds" to (time+1.0/fps).coerceAtMost(duration)))};Bar(ChromeIcons.Plus,"Adicionar camada",!busy){pane="add"}}','            Row(Modifier.fillMaxWidth().height(44.dp).background(Am.TopBar),horizontalArrangement=Arrangement.SpaceEvenly,verticalAlignment=Alignment.CenterVertically){Bar(ChromeIcons.Undo,"Desfazer",!busy){command("history.undo")};Bar(ChromeIcons.Redo,"Refazer",!busy){command("history.redo")};Bar(ChromeIcons.SkipBack,"Frame anterior",!busy&&!playing){command("timeline.seek",args("seconds" to (time-1.0/fps).coerceAtLeast(0.0)))};Bar(if(playing)ChromeIcons.Pause else ChromeIcons.Play,"Reproduzir ou pausar",!busy){command(if(playing)"timeline.pause" else "timeline.play")};Bar(ChromeIcons.SkipForward,"Próximo frame",!busy&&!playing){command("timeline.seek",args("seconds" to (time+1.0/fps).coerceAtMost(duration)))};Bar(HomeIcons.Duplicate,"Duplicar camada",!busy&&selected!=null){command("layers.duplicate",args("id" to selected?.getString("id")))};Bar(ChromeIcons.Fullscreen,"Tela cheia",!busy){previewFit=if(previewFit==1f).75f else 1f}}')
# V8-3 - timeline: assinatura ganha onAdd (botão + laranja); chamador passa {pane="add"}
s=rep(s,'    visible:(String,Boolean)->Unit,timing:(String,Double,Double)->Unit\n){','    visible:(String,Boolean)->Unit,timing:(String,Double,Double)->Unit,onAdd:()->Unit\n){')
s=rep(s,'                timing={id,start,length->command("layers.timing",args("id" to id,"start" to start,"duration" to length))})','''                timing={id,start,length->command("layers.timing",args("id" to id,"start" to start,"duration" to length))},
                onAdd={pane="add"})''')
# V8-3 - cor das listras por tipo + scrub/onSeek sobem para o escopo da função (playhead usa)
s=rep(s,'''    val barColor:(String)->Color={ when(it){"text"->Am.TextBar;"audio"->Am.AudioBar;"cam"->Color(0xFFC32F5B);else->Am.LayerBar} }
    val snap:(Double)->Double={ (it*fps).roundToInt().toDouble()/fps }''','''    val barColor:(String)->Color={ when(it){"text"->Am.TextBar;"audio"->Am.AudioBar;"cam"->Color(0xFFC32F5B);else->Am.LayerBar} }
    /** Cor das listras do clipe por tipo (Timeline.kt:282-286): texto e resto usam as listras do Am; câmera #C83D66; áudio branco com alpha baixo. */
    val stripeColor:(String)->Color={ when(it){"text"->Am.TextBarStripe;"cam"->Color(0xFFC83D66);"audio"->Color.White.copy(alpha=.18f);else->Am.LayerBarStripe} }
    val snap:(Double)->Double={ (it*fps).roundToInt().toDouble()/fps }
    var scrub by remember(time){mutableStateOf(time)}
    val onSeek by rememberUpdatedState(seek)''')
# V8-3 - remover a linha superior (zoom − % +, timecode central, contador)
s=rep(s,'''        Row(Modifier.fillMaxWidth().height(38.dp),verticalAlignment=Alignment.CenterVertically){
            TextButton(onClick={zoom((zoomLevel/1.5f).coerceAtLeast(.5f))}){Text("−",fontSize=18.sp)}
            Text((zoomLevel*100).roundToInt().toString()+"%",color=Am.Caption,fontSize=10.sp)
            TextButton(onClick={zoom((zoomLevel*1.5f).coerceAtMost(8f))}){Text("+",fontSize=18.sp)}
            Spacer(Modifier.weight(1f))
            Text(tc(time,fps),color=Am.OnDark,fontWeight=FontWeight.SemiBold,fontSize=15.sp)
            Spacer(Modifier.weight(1f))
            Text(if(layers.isEmpty())"Sem camadas" else layers.size.toString()+" cam.",color=Am.Caption,fontSize=10.sp,modifier=Modifier.padding(end=8.dp))
        }
''','')
# V8-3 - trackWidth sem subtrair a coluna de rótulos
s=rep(s,'''            val labelWidth=84.dp
            val trackWidth=max((maxWidth-labelWidth).value, (span*56*zoomLevel).toFloat().coerceAtMost(12000f)).dp''','            val trackWidth=max(maxWidth.value, (span*56*zoomLevel).toFloat().coerceAtMost(12000f)).dp')
# V8-3 - remover a coluna de rótulos; área vira Box com coluna rolável + zoom por pinça
s=rep(s,'''            Row(Modifier.fillMaxSize().verticalScroll(vertical)){
                Column(Modifier.width(labelWidth).background(Am.PanelInset)){
                    Box(Modifier.height(28.dp).fillMaxWidth(),contentAlignment=Alignment.Center){Text("Camadas",fontSize=11.sp,fontWeight=FontWeight.SemiBold,color=Am.Caption)}
                    if(layers.isEmpty())Spacer(Modifier.height(88.dp).fillMaxWidth())
                    layers.asReversed().forEach{l->
                        val id=l.getString("id")
                        Row(Modifier.height(42.dp).fillMaxWidth().background(if(id==selectedId)Am.Chosen else Am.PanelInset),verticalAlignment=Alignment.CenterVertically){
                            IconButton(enabled=enabled,onClick={visible(id,!l.optBoolean("visible"))},modifier=Modifier.size(32.dp)){Icon(if(l.optBoolean("visible"))TimelineIcons.Eye else TimelineIcons.EyeOff,"Visibilidade",Modifier.size(17.dp),tint=Am.OnDark)}
                            Box(Modifier.size(8.dp).clip(CircleShape).background(barColor(l.optString("type"))))
                            Spacer(Modifier.width(6.dp))
                            Text(l.optString("name"),color=Am.OnDark,fontSize=10.sp,maxLines=2,overflow=TextOverflow.Ellipsis,modifier=Modifier.weight(1f).clickable(enabled=enabled){select(id)})
                        }
                    }
                }
                Column(Modifier.weight(1f).horizontalScroll(horizontal)){
                    val onSeek by rememberUpdatedState(seek)
                    var scrub by remember(time){mutableStateOf(time)}''','''            Box(Modifier.fillMaxSize()){
                Column(Modifier.fillMaxSize().verticalScroll(vertical).horizontalScroll(horizontal)
                    .pointerInput(enabled,span){if(enabled)detectTransformGestures{_,_,z,_->{if(z!=1f)zoom((zoomLevel*z).coerceIn(.5f,8f))}}}){
                    Box(Modifier.width(trackWidth)){
                        Column{''')
# V8-3 - régua com rótulos -> faixa fina de ticks sem texto, mantendo o seek
s=rep(s,'''                    Box(Modifier.width(trackWidth).height(28.dp).background(Am.TopBar)
                        .pointerInput(enabled,span,fps,duration){if(enabled)detectTapGestures{p->onSeek(snap(p.x/size.width*span).coerceIn(0.0,duration))}}
                        .pointerInput(enabled,span,fps,duration){if(enabled)detectDragGestures(onDragStart={scrub=(it.x/size.width*span).coerceIn(0.0,duration)},onDragEnd={onSeek(snap(scrub).coerceIn(0.0,duration))},onDragCancel={scrub=time}){change,_->change.consume();scrub=(change.position.x/size.width*span).coerceIn(0.0,duration)}}){
                        TimeRuler(span,Modifier.fillMaxWidth().align(Alignment.BottomCenter))
                        Box(Modifier.offset(x=trackWidth*x(scrub)).width(2.dp).fillMaxHeight().background(Am.Accent))
                    }''','''                        Box(Modifier.width(trackWidth).height(14.dp)
                            .pointerInput(enabled,span,fps,duration){if(enabled)detectTapGestures{p->onSeek(snap(p.x/size.width*span).coerceIn(0.0,duration))}}
                            .pointerInput(enabled,span,fps,duration){if(enabled)detectDragGestures(onDragStart={scrub=(it.x/size.width*span).coerceIn(0.0,duration)},onDragEnd={onSeek(snap(scrub).coerceIn(0.0,duration))},onDragCancel={scrub=time}){change,_->change.consume();scrub=(change.position.x/size.width*span).coerceIn(0.0,duration)}}){
                            Canvas(Modifier.fillMaxSize()){val step=(56*zoomLevel).dp.toPx();var px=0f;while(px<=size.width){drawLine(Color(0x669AA0AB),Offset(px,4.dp.toPx()),Offset(px,size.height),1.dp.toPx());px+=step}}
                        }''')
# V8-3 - estado vazio da V7 some: com zero camadas só ticks + playhead + botão +
s=rep(s,'''                    if(layers.isEmpty())Box(Modifier.width(trackWidth).height(88.dp),contentAlignment=Alignment.Center){
                        Column(horizontalAlignment=Alignment.CenterHorizontally){
                            Box(Modifier.size(40.dp).clip(CircleShape).background(Am.Chosen),contentAlignment=Alignment.Center){Icon(ChromeIcons.Plus,"Adicionar camada",Modifier.size(22.dp),tint=Am.Accent)}
                            Spacer(Modifier.height(8.dp))
                            Text("Nenhuma camada ainda",color=Am.OnDark,fontSize=13.sp,fontWeight=FontWeight.SemiBold)
                            Text("Toque em + para adicionar forma, mídia ou texto",color=Am.Caption,fontSize=11.sp)
                        }
                    }
''','')
# V8-3 - trilhas: clipes listrados + pílula olho+ponto por cima + sem linha de playhead por trilha; playhead vira overlay único + bolha + botão + laranja
s=rep(s,'''                    layers.asReversed().forEach{l->
                        val id=l.getString("id")
                        val start=l.optDouble("start",0.0)
                        val length=l.optDouble("duration",1.0)
                        var shift by remember(id,start,length){mutableStateOf(0.0)}
                        val onTiming by rememberUpdatedState(timing)
                        val onSelect by rememberUpdatedState(select)
                        Box(Modifier.width(trackWidth).height(42.dp).border(.5.dp,Am.Line)){
                            val left=(start+shift).coerceIn(0.0,span)
                            val width=trackWidth*(length/span).toFloat()
                            Box(Modifier.offset(x=trackWidth*x(left)).width(width.coerceAtLeast(3.dp)).height(36.dp).align(Alignment.CenterStart)
                                .clip(RoundedCornerShape(3.dp)).background(barColor(l.optString("type")))
                                .border(if(id==selectedId)2.dp else 0.dp,if(id==selectedId)Am.Accent else Color.Transparent,RoundedCornerShape(3.dp))
                                .pointerInput(id,enabled,start,length,span,trackPixels){if(enabled)detectDragGestures(onDragStart={shift=0.0},onDragCancel={shift=0.0},onDragEnd={val moved=snap((start+shift).coerceAtLeast(0.0));shift=0.0;onTiming(id,moved,length)}){change,delta->change.consume();shift=(shift+delta.x/trackPixels*span).coerceIn(-start, max(0.0,span-start))}}
                                .clickable(enabled=enabled){onSelect(id)},contentAlignment=Alignment.CenterStart){
                                Text(l.optString("name"),fontSize=11.sp,maxLines=1,color=Am.OnBar,modifier=Modifier.padding(horizontal=5.dp))
                            }
                            Canvas(Modifier.fillMaxSize()){
                                l.optJSONArray("keyframes").objects().forEach{k->
                                    val seconds=k.optInt("frame").toDouble()/fps+shift
                                    if(seconds>=left&&seconds<=left+length){
                                        val p=Offset(size.width*x(seconds),size.height/2)
                                        val r=4.dp.toPx()
                                        val diamond=Path().apply{moveTo(p.x,p.y-r);lineTo(p.x+r,p.y);lineTo(p.x,p.y+r);lineTo(p.x-r,p.y);close()}
                                        drawPath(diamond,Am.OnDark)
                                    }
                                }
                                drawLine(Am.Accent,Offset(size.width*x(time),0f),Offset(size.width*x(time),size.height),2.dp.toPx())
                            }
                        }
                    }
                }
            }
        }
    }
}''','''                        layers.asReversed().forEach{l->
                            val id=l.getString("id")
                            val start=l.optDouble("start",0.0)
                            val length=l.optDouble("duration",1.0)
                            var shift by remember(id,start,length){mutableStateOf(0.0)}
                            val onTiming by rememberUpdatedState(timing)
                            val onSelect by rememberUpdatedState(select)
                            Box(Modifier.width(trackWidth).height(42.dp).border(.5.dp,Am.Line)){
                                val left=(start+shift).coerceIn(0.0,span)
                                val width=trackWidth*(length/span).toFloat()
                                Box(Modifier.offset(x=trackWidth*x(left)).width(width.coerceAtLeast(3.dp)).height(36.dp).align(Alignment.CenterStart)
                                    .clip(RoundedCornerShape(3.dp)).background(barColor(l.optString("type")))
                                    .border(if(id==selectedId)2.dp else 0.dp,if(id==selectedId)Am.Accent else Color.Transparent,RoundedCornerShape(3.dp))
                                    .pointerInput(id,enabled,start,length,span,trackPixels){if(enabled)detectDragGestures(onDragStart={shift=0.0},onDragCancel={shift=0.0},onDragEnd={val moved=snap((start+shift).coerceAtLeast(0.0));shift=0.0;onTiming(id,moved,length)}){change,delta->change.consume();shift=(shift+delta.x/trackPixels*span).coerceIn(-start, max(0.0,span-start))}}
                                    .clickable(enabled=enabled){onSelect(id)},contentAlignment=Alignment.CenterStart){
                                    Canvas(Modifier.fillMaxSize()){val stripe=stripeColor(l.optString("type"));val step=8.dp.toPx();val w=4.dp.toPx();var sx=0f;while(sx<size.width){drawRect(stripe,Offset(sx,0f),Size(w,size.height));sx+=step}}
                                    Text(l.optString("name"),fontSize=11.sp,maxLines=1,color=Am.OnBar,modifier=Modifier.padding(horizontal=5.dp))
                                }
                                Row(Modifier.align(Alignment.CenterStart).padding(start=4.dp).clip(RoundedCornerShape(10.dp)).background(Am.PanelInset).padding(4.dp),verticalAlignment=Alignment.CenterVertically){
                                    IconButton(enabled=enabled,onClick={visible(id,!l.optBoolean("visible"))},modifier=Modifier.size(20.dp)){Icon(if(l.optBoolean("visible"))TimelineIcons.Eye else TimelineIcons.EyeOff,"Visibilidade",Modifier.size(17.dp),tint=Am.OnDark)}
                                    Box(Modifier.size(8.dp).clip(CircleShape).background(barColor(l.optString("type"))))
                                }
                                Canvas(Modifier.fillMaxSize()){
                                    l.optJSONArray("keyframes").objects().forEach{k->
                                        val seconds=k.optInt("frame").toDouble()/fps+shift
                                        if(seconds>=left&&seconds<=left+length){
                                            val p=Offset(size.width*x(seconds),size.height/2)
                                            val r=4.dp.toPx()
                                            val diamond=Path().apply{moveTo(p.x,p.y-r);lineTo(p.x+r,p.y);lineTo(p.x,p.y+r);lineTo(p.x-r,p.y);close()}
                                            drawPath(diamond,Am.OnDark)
                                        }
                                    }
                                }
                            }
                        }
                        Box(Modifier.offset(x=trackWidth*x(scrub)).width(2.dp).height(14.dp+42.dp*layers.size).background(Am.Accent)){
                            Box(Modifier.offset(x=(-31).dp).width(64.dp).clip(RoundedCornerShape(4.dp)).background(Color(0xFF222222)).padding(vertical=2.dp),contentAlignment=Alignment.Center){Text(tc(scrub,fps),color=Color.White,fontWeight=FontWeight.SemiBold,fontSize=12.sp)}
                        }
                    }
                }
                Box(Modifier.align(Alignment.BottomEnd).padding(16.dp).size(56.dp).clip(CircleShape).background(Am.Accent).clickable(enabled=enabled,onClick=onAdd),contentAlignment=Alignment.Center){Icon(ChromeIcons.Plus,"Adicionar camada",Modifier.size(26.dp),tint=Color.White)}
            }
        }
    }
}
}''')
# V8-3 - TimeRuler não é mais usado (a faixa de ticks o substitui)
s=rep(s,'''/** Régua de tempo da timeline: marcas e rótulos em segundos, alinhada às barras das camadas. */
@Composable private fun TimeRuler(duration:Double,modifier:Modifier=Modifier){Canvas(modifier.height(18.dp)){val step=listOf(1,2,5,10,30,60,120,300).firstOrNull{size.width*it/duration.toFloat()>=56.dp.toPx()}?:600;val paint=android.graphics.Paint().apply{color=0xFF9AA0AB.toInt();textSize=9.sp.toPx();isAntiAlias=true};var t=0;while(t<=duration){val x=(t/duration*size.width).toFloat();drawLine(Color(0x669AA0AB),Offset(x,size.height-6.dp.toPx()),Offset(x,size.height),1.dp.toPx());drawContext.canvas.nativeCanvas.drawText("%d:%02d".format(t/60,t%60),x+3.dp.toPx(),size.height-8.dp.toPx(),paint);t+=step}}}
''','')
# V8-4 - remover a linha larga do Texto na aba Forma
s=rep(s,'                            Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(4.dp)){Tile(ChromeIcons.TextTool,"Texto",Modifier.weight(1f),!busy){addText=true}}\n','')
# V8-4 - barra lateral persistente no painel Adicionar (Caneta, Texto, Fechar)
s=rep(s,'                    "add"->{\n                        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState())','''                    "add"->{
                      Row(Modifier.fillMaxWidth()){Column(Modifier.weight(1f)){
                        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState())''')
s=rep(s,'''                            5->Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(4.dp)){Tile(ChromeIcons.Freehand,"Desenhar no preview",Modifier.weight(1f),!busy&&!playing){pane="draw";drawPoints=emptyList()}}
                        }
                    }
                    "draw"->Column(verticalArrangement=Arrangement.spacedBy(4.dp)){''','''                            5->Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(4.dp)){Tile(ChromeIcons.Freehand,"Desenhar no preview",Modifier.weight(1f),!busy&&!playing){pane="draw";drawPoints=emptyList()}}
                        }
                        }
                        Column(Modifier.width(64.dp).padding(top=8.dp),horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.spacedBy(10.dp)){
                            Column(Modifier.clickable{pane="draw";drawPoints=emptyList()},horizontalAlignment=Alignment.CenterHorizontally){Icon(ChromeIcons.Freehand,"Caneta",Modifier.size(20.dp),tint=Am.OnDark);Text("Caneta",fontSize=9.sp,color=Am.Caption)}
                            Column(Modifier.clickable{addText=true},horizontalAlignment=Alignment.CenterHorizontally){Icon(ChromeIcons.TextTool,"Texto",Modifier.size(20.dp),tint=Am.OnDark);Text("Texto",fontSize=9.sp,color=Am.Caption)}
                            Column(Modifier.clickable{pane=""},horizontalAlignment=Alignment.CenterHorizontally){Icon(ChromeIcons.Close,"Fechar",Modifier.size(20.dp),tint=Am.OnDark);Text("Fechar",fontSize=9.sp,color=Am.Caption)}
                        }
                    }
                    }
                    "draw"->Column(verticalArrangement=Arrangement.spacedBy(4.dp)){''')
# V8-5 - Transform ganha livePatch; o chamador passa liveTransform
s=rep(s,'@Composable private fun Transform(layer:JSONObject,time:Double,fps:Int,enabled:Boolean,initialTab:Int=0,patch:(JSONObject)->Unit,keyframe:(String,Double,Boolean)->Unit){','@Composable private fun Transform(layer:JSONObject,time:Double,fps:Int,enabled:Boolean,initialTab:Int=0,patch:(JSONObject)->Unit,keyframe:(String,Double,Boolean)->Unit,livePatch:(JSONObject)->Unit){')
s=rep(s,',"frame" to (time*fps).roundToInt()))})',',"frame" to (time*fps).roundToInt()))},livePatch={p->liveTransform(selected.getString("id"),p)})')
# V8-5 - RotationDial: onChange também manda ao vivo; commit recebe o valor; cancel reverte
s=rep(s,'        if(tab==1)RotationDial(current,Modifier.weight(1f).height(150.dp),enabled,{current=it.coerceIn(limit)},{apply(current)})','        if(tab==1)RotationDial(current,Modifier.weight(1f).height(150.dp),enabled,{v->current=v.coerceIn(limit);livePatch(args(axis to current))},{v->apply(v)})')
s=rep(s,'change:(Double)->Unit,commit:()->Unit','change:(Double)->Unit,commit:(Double)->Unit')
s=rep(s,'var total=0.0;var prev=0.0;','var total=0.0;var prev=0.0;var start=0.0;')
s=rep(s,'detectDragGestures(onDragStart={total=latest;prev=a(it)},onDragEnd={onCommit()},onDragCancel={})','detectDragGestures(onDragStart={start=latest;total=latest;prev=a(it)},onDragEnd={onCommit(total)},onDragCancel={onChange(start);onCommit(start)})')
# V8-5 - Box de arraste das outras abas: ao vivo durante o gesto; cancel reverte no motor
s=rep(s,'onDragEnd={apply(current)},onDragCancel={current=base}){change,delta->change.consume();val factor=if(axis=="z")0.01 else if(axis=="s")0.006 else if(axis=="opacity")0.004 else 0.003;current=(current+(if(axis=="y"||axis=="z")-delta.y else delta.x)*factor).coerceIn(limit)}','onDragEnd={apply(current)},onDragCancel={current=base;apply(base)}){change,delta->change.consume();val factor=if(axis=="z")0.01 else if(axis=="s")0.006 else if(axis=="opacity")0.004 else 0.003;current=(current+(if(axis=="y"||axis=="z")-delta.y else delta.x)*factor).coerceIn(limit);livePatch(args(axis to current))}')
# V8-2 - MagnifierIcon desenhado em Canvas (não existe ícone de lupa nos icon sets portados)
s=rep(s,'''/** Ícone de grade 3×3 desenhado em Canvas: não existe ícone de grade nos icon sets portados do AbsentMotion. */
@Composable private fun GridIcon(tint:Color,modifier:Modifier=Modifier){Canvas(modifier){val s=size.width/3f;for(i in 1..2){drawLine(tint,Offset(s*i,0f),Offset(s*i,size.height),1.5.dp.toPx());drawLine(tint,Offset(0f,s*i),Offset(size.width,s*i),1.5.dp.toPx())}}}''','''/** Ícone de grade 3×3 desenhado em Canvas: não existe ícone de grade nos icon sets portados do AbsentMotion. */
@Composable private fun GridIcon(tint:Color,modifier:Modifier=Modifier){Canvas(modifier){val s=size.width/3f;for(i in 1..2){drawLine(tint,Offset(s*i,0f),Offset(s*i,size.height),1.5.dp.toPx());drawLine(tint,Offset(0f,s*i),Offset(size.width,s*i),1.5.dp.toPx())}}}
/** Ícone de lupa desenhado em Canvas: não existe ícone de lupa nos icon sets portados do AbsentMotion. */
@Composable private fun MagnifierIcon(tint:Color,modifier:Modifier=Modifier){Canvas(modifier){val r=size.minDimension*.36f;val c=Offset(size.width*.4f,size.height*.4f);drawCircle(tint,r,c,style=Stroke(1.6.dp.toPx()));drawLine(tint,c+Offset(r*.72f,r*.72f),Offset(size.width*.94f,size.height*.94f),2.dp.toPx(),cap=StrokeCap.Round)}}''')
kt.write_text(s)
# V8-5 - JS: layers.transformLive — mesma validação e assign do transform, sem undo/refresh; só render()
j=js.read_text()
assert "'layers.transform':" in j, "layers.transform não encontrado em genesys-native-api.js"
assert "layers.transformLive" not in j, "V8 já aplicada em genesys-native-api.js"
j=rep(j,"    'layers.transform':a=>{const l=layer(a.id), patch=a.values;if(!patch||typeof patch!=='object'||Array.isArray(patch))throw Error('Propriedades inválidas');let items=Object.entries(patch);if(!items.length)throw Error('Sem propriedades');for(let [k,v] of items){if(!Object.hasOwn(properties,k))throw Error('Propriedade não suportada: '+k);number(v,...properties[k]);}pushUndo();for(let[k,v]of items){assign(l,k,v);if(AP.fields.includes(k)&&AP.track(l,k).length)AP.set(l,k,Math.round(t*proj().fps),v);}return refresh();},","    'layers.transform':a=>{const l=layer(a.id), patch=a.values;if(!patch||typeof patch!=='object'||Array.isArray(patch))throw Error('Propriedades inválidas');let items=Object.entries(patch);if(!items.length)throw Error('Sem propriedades');for(let [k,v] of items){if(!Object.hasOwn(properties,k))throw Error('Propriedade não suportada: '+k);number(v,...properties[k]);}pushUndo();for(let[k,v]of items){assign(l,k,v);if(AP.fields.includes(k)&&AP.track(l,k).length)AP.set(l,k,Math.round(t*proj().fps),v);}return refresh();},\n    'layers.transformLive':a=>{const l=layer(a.id), patch=a.values;if(!patch||typeof patch!=='object'||Array.isArray(patch))throw Error('Propriedades inválidas');let items=Object.entries(patch);if(!items.length)throw Error('Sem propriedades');for(let [k,v] of items){if(!Object.hasOwn(properties,k))throw Error('Propriedade não suportada: '+k);number(v,...properties[k]);}for(let[k,v]of items){assign(l,k,v);if(AP.fields.includes(k)&&AP.track(l,k).length)AP.set(l,k,Math.round(t*proj().fps),v);}render();return {ok:true};},")
js.write_text(j)
print("Genesys V8 UI overlay applied")
