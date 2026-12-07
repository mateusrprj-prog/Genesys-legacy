from pathlib import Path
import sys
root=Path(sys.argv[1])
kt=root/"android/app/src/main/kotlin/app/genesys/migration/NativeWorkspace.kt"
api=root/"ui/genesys-native-api.js"
build=root/"android/app/build.gradle"
def rep(s,a,b):
    assert s.count(a)==1, (a[:100],s.count(a))
    return s.replace(a,b,1)
def line(s,prefix,new):
    rows=[r for r in s.splitlines() if r.lstrip().startswith(prefix)]
    assert len(rows)==1,(prefix,len(rows))
    return rep(s,rows[0],new)
s=kt.read_text()
s=rep(s,"import androidx.compose.foundation.gestures.detectDragGestures","import androidx.compose.foundation.gestures.detectDragGestures\nimport androidx.compose.foundation.gestures.detectTapGestures\nimport androidx.compose.ui.platform.LocalDensity")
s=rep(s,'var drawPoints by remember{mutableStateOf(emptyList<Offset>())}','''var drawPoints by remember{mutableStateOf(emptyList<Offset>())}
    var brushColor by remember{mutableStateOf("#ffffff")}
    var brushWidth by remember{mutableStateOf(5f)}
    var timelineZoom by remember{mutableStateOf(1f)}
    var effectCategory by remember{mutableStateOf("Todos")}
    var onlyAvailable by remember{mutableStateOf(true)}
    var previewFit by remember{mutableStateOf(1f)}''')
s=rep(s,'state=JSONObject();image=null;pane=""','state=JSONObject();image=null;pane="";timelineZoom=1f;previewFit=1f')
s=s.replace('pane=="transform"||pane=="opacity"||pane=="effects"','pane in listOf("transform","opacity","effects","timing")')
s=rep(s,'val w=min(maxWidth.value,maxHeight.value*aspect).coerceAtLeast(0f).dp;','val w=(min(maxWidth.value,maxHeight.value*aspect)*previewFit).coerceAtLeast(0f).dp;')
s=rep(s,'"points" to arr,"id" to selected?.takeIf','"points" to arr,"color" to brushColor,"width" to brushWidth.toDouble(),"id" to selected?.takeIf')
s=rep(s,'drawLine(Color.White,Offset(a.x*size.width,a.y*size.height),Offset(b.x*size.width,b.y*size.height),3.dp.toPx())','drawLine(Color(android.graphics.Color.parseColor(brushColor)),Offset(a.x*size.width,a.y*size.height),Offset(b.x*size.width,b.y*size.height),brushWidth*size.width/540f,cap=StrokeCap.Round)')
s=line(s,'Column(Modifier.width(44.dp),horizontalAlignment','''                Column(Modifier.width(40.dp),horizontalAlignment=Alignment.CenterHorizontally){
                    IconButton(onClick={grid=!grid}){Text("#",color=if(grid)Am.Accent else Am.OnDark,fontSize=20.sp)}
                    Bar(PanelIcons.Camera,"Alternar câmera",!busy){command("preview.camera")}
                    IconButton(onClick={previewFit=if(previewFit==1f).75f else 1f}){Text(if(previewFit==1f)"75%" else "100%",fontSize=10.sp,color=Am.OnDark)}
                    IconButton(enabled=!busy,onClick={run{frame()}}){Text("↻",fontSize=22.sp,color=Am.OnDark)}
                }''')
a=s.index('            Text(tc(time,fps)')
b=s.index('            if(pane.isNotEmpty())Column',a)
s=s[:a]+'''            EditorTimelineV6(layers,selected?.optString("id"),time,duration,fps,timelineZoom,
                !busy&&!playing,Modifier.fillMaxWidth().weight(if(pane.isEmpty())0.76f else 0.52f),
                zoom={timelineZoom=it},seek={command("timeline.seek",args("seconds" to it))},
                select={id->command("layers.select",args("id" to id)){pane="tools"}},
                visible={id,v->command("layers.visibility",args("id" to id,"visible" to v))},
                timing={id,start,length->command("layers.timing",args("id" to id,"start" to start,"duration" to length))})
'''+s[b:]
s=rep(s,'heightIn(max=310.dp).background(Am.Panel)','heightIn(max=270.dp).background(Am.Panel)')
s=rep(s,'"draw"->"Pincel livre";else->"Adicionar"','"draw"->"Pincel livre";"timing"->"Tempo e organização";else->"Adicionar"')
s=rep(s,'Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceEvenly){listOf(ChromeIcons.ShapeTab','Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),horizontalArrangement=Arrangement.spacedBy(6.dp)){listOf(ChromeIcons.ShapeTab')
s=rep(s,'ChromeIcons.ObjectTab to "Objeto/Recursos"','ChromeIcons.ObjectTab to "Objetos"')
s=rep(s,'Modifier.clip(RoundedCornerShape(5.dp)).clickable{addTab=i}.padding(horizontal=2.dp,vertical=2.dp)','Modifier.width(62.dp).clip(RoundedCornerShape(5.dp)).background(if(i==addTab)Am.Chosen else Am.Panel).clickable{addTab=i}.padding(vertical=7.dp)')
s=line(s,'"draw"->Column','''                    "draw"->Column(verticalArrangement=Arrangement.spacedBy(4.dp)){
                        Text("Cor do pincel",color=Am.Caption,fontSize=12.sp)
                        Row(horizontalArrangement=Arrangement.spacedBy(6.dp)){listOf("#ffffff","#000000","#ff5555","#ffcc00","#44dd88","#5599ff","#cc66ff").forEach{c->Box(Modifier.size(31.dp).clip(CircleShape).background(Color(android.graphics.Color.parseColor(c))).border(if(c==brushColor)3.dp else 1.dp,if(c==brushColor)Am.Accent else Am.Caption,CircleShape).clickable{brushColor=c})}}
                        Text("Espessura: "+brushWidth.roundToInt(),color=Am.OnDark,fontSize=12.sp)
                        Slider(brushWidth,{brushWidth=it},valueRange=1f..100f,enabled=!busy)
                        Row{TextButton(enabled=!busy,onClick={command("history.undo")}){Text("Desfazer")};Spacer(Modifier.weight(1f));TextButton(enabled=!busy,onClick={pane=if(selected!=null)"tools" else ""}){Text("Concluir")}}
                    }''')
s=rep(s,'Tile(HomeIcons.Pencil,"Cor / texto",Modifier.weight(1f),!busy){homeDialog="style"};Spacer(Modifier.weight(1f))','Tile(HomeIcons.Pencil,"Cor / texto",Modifier.weight(1f),!busy){homeDialog="style"};Tile(PanelIcons.TrimLeft,"Tempo",Modifier.weight(1f),!busy){pane="timing"};Spacer(Modifier.weight(1f))')
s=rep(s,'                    "transform","opacity"->','''                    "timing"->if(selected!=null){
                        val id=selected.getString("id")
                        val start=selected.optDouble("start",0.0)
                        val length=selected.optDouble("duration",1.0)
                        Text("Início: "+tc(start,fps)+"  •  Duração: "+tc(length,fps),color=Am.Caption)
                        Row(horizontalArrangement=Arrangement.spacedBy(4.dp)){
                            Tile(PanelIcons.TrimLeft,"Cortar início",Modifier.weight(1f),!busy&&time>start&&time<start+length-1.0/fps){command("layers.timing",args("id" to id,"start" to time,"duration" to start+length-time))}
                            Tile(PanelIcons.TrimRight,"Cortar fim",Modifier.weight(1f),!busy&&time>start+1.0/fps&&time<start+length){command("layers.timing",args("id" to id,"start" to start,"duration" to time-start))}
                            Tile(PanelIcons.TabMove,"Mover ao cursor",Modifier.weight(1f),!busy){command("layers.timing",args("id" to id,"start" to time,"duration" to length))}
                        }
                        Row{TextButton(enabled=!busy,onClick={command("layers.order",args("id" to id,"delta" to 1))}){Text("Subir camada")};TextButton(enabled=!busy,onClick={command("layers.order",args("id" to id,"delta" to -1))}){Text("Descer camada")}}
                    }
                    "transform","opacity"->''')
s=line(s,'"effects"->if(selected!=null)','''                    "effects"->if(selected!=null){
                        val id=selected.getString("id")
                        Text("Efeitos aplicados",color=Am.OnDark,fontSize=13.sp,fontWeight=FontWeight.SemiBold)
                        selected.optJSONArray("effects").objects().forEachIndexed{i,e->Row(verticalAlignment=Alignment.CenterVertically){
                            Text(catalog.firstOrNull{it.optString("id")==e.optString("id")}?.optString("name")?:e.optString("id"),Modifier.weight(1f),color=Am.OnDark,fontSize=12.sp)
                            Switch(e.optBoolean("enabled",true),{command("effects.toggle",args("id" to id,"index" to i,"enabled" to it))},enabled=!busy)
                            Bar(ChromeIcons.Trash,"Remover efeito",!busy){command("effects.remove",args("id" to id,"index" to i))}
                        }}
                        OutlinedTextField(query,{query=it},label={Text("Buscar efeitos")},singleLine=true,modifier=Modifier.fillMaxWidth())
                        SheetDropdown(effectCategory,listOf("Todos")+catalog.map{it.optString("category")}.filter{it.isNotBlank()}.distinct().sorted(),onPick={effectCategory=it})
                        Row(verticalAlignment=Alignment.CenterVertically){Checkbox(onlyAvailable,{onlyAvailable=it});Text("Somente disponíveis",color=Am.Caption,fontSize=12.sp)}
                        val filtered=catalog.filter{(effectCategory=="Todos"||it.optString("category")==effectCategory)&&(!onlyAvailable||it.optBoolean("available"))&&(it.optString("name").contains(query,true)||it.optString("category").contains(query,true))}
                        Text(filtered.size.toString()+" resultados • "+catalog.size+" catalogados",color=Am.Caption,fontSize=11.sp)
                        filtered.take(90).chunked(3).forEach{row->Row(horizontalArrangement=Arrangement.spacedBy(4.dp)){row.forEach{e->Tile(PanelIcons.Effects,e.optString("name"),Modifier.weight(1f),!busy&&e.optBoolean("available")){command("effects.add",args("id" to id,"effectId" to e.getString("id")))}};repeat(3-row.size){Spacer(Modifier.weight(1f))}};Spacer(Modifier.height(4.dp))}
                        if(filtered.size>90)Text("Refine a categoria ou busca para ver mais.",color=Am.Caption,fontSize=11.sp)
                    }''')
s=line(s,'"export"->{','''            "export"->ExportV6(project,busy,err,{if(!busy)dismiss()}){kind,codec,res,fpsMode,quality->
                run{client.rpc("export.run",args("kind" to kind,"codec" to codec,"res" to res,"fpsMode" to fpsMode,"quality" to quality));dismiss();message="Arquivo exportado";refresh()}
            }''')
s=line(s,'@Composable private fun ShapeTile','''@Composable private fun ShapeTile(sh:JSONObject,enabled:Boolean,click:()->Unit){
    val path=remember(sh){androidx.compose.ui.graphics.vector.PathParser().parsePathString(when(sh.optInt("id")){0->"M20 4 A16 16 0 1 0 20 36 A16 16 0 1 0 20 4 Z";3->"M33 11 A16 16 0 1 0 11 33";6->"M18 7 A14 14 0 1 0 32 21 H18 Z M22 4 A14 14 0 0 1 36 18 H22 Z";11->"M25 4 A16 16 0 1 0 25 36 A17 17 0 0 1 25 4 Z";else->sh.getString("path")}).toPath().apply{fillType=PathFillType.EvenOdd}}
    Column(Modifier.fillMaxWidth().height(55.dp).clip(RoundedCornerShape(4.dp)).background(Am.Button).clickable(enabled=enabled,onClick=click),horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.Center){
        Canvas(Modifier.size(27.dp)){
            val bounds=path.getBounds()
            val stroke=sh.optDouble("stroke",0.0).toFloat()
            val factor=(min(size.width,size.height)*.84f)/(max(bounds.width,bounds.height)+stroke).coerceAtLeast(1f)
            with(drawContext.canvas){save();translate(size.width/2f,size.height/2f);scale(factor,factor);translate(-bounds.center.x,-bounds.center.y);drawPath(path,Paint().apply{color=Am.OnDark;if(stroke>0f){style=PaintingStyle.Stroke;strokeWidth=stroke;strokeCap=StrokeCap.Round}});restore()}
        }
        Text(sh.optString("name"),color=Am.Caption,fontSize=10.sp,maxLines=1)
    }
}''')
s+='''
@Composable private fun EditorTimelineV6(
    layers:List<JSONObject>,selectedId:String?,time:Double,duration:Double,fps:Int,zoomLevel:Float,
    enabled:Boolean,modifier:Modifier,zoom:(Float)->Unit,seek:(Double)->Unit,select:(String)->Unit,
    visible:(String,Boolean)->Unit,timing:(String,Double,Double)->Unit
){
    val horizontal=rememberScrollState()
    val vertical=rememberScrollState()
    val density=LocalDensity.current
    val span=max(duration,5.0)
    val snap:(Double)->Double={ (it*fps).roundToInt().toDouble()/fps }
    Column(modifier.background(Am.TimelineBg)){
        Row(Modifier.fillMaxWidth().height(38.dp),verticalAlignment=Alignment.CenterVertically){
            TextButton(onClick={zoom((zoomLevel/1.5f).coerceAtLeast(.5f))}){Text("−",fontSize=18.sp)}
            Text((zoomLevel*100).roundToInt().toString()+"%",color=Am.Caption,fontSize=10.sp)
            TextButton(onClick={zoom((zoomLevel*1.5f).coerceAtMost(8f))}){Text("+",fontSize=18.sp)}
            Spacer(Modifier.weight(1f))
            Text(tc(time,fps),color=Am.OnDark,fontWeight=FontWeight.SemiBold,fontSize=15.sp)
            Spacer(Modifier.weight(1f))
            Text(layers.size.toString()+" cam.",color=Am.Caption,fontSize=10.sp,modifier=Modifier.padding(end=8.dp))
        }
        BoxWithConstraints(Modifier.fillMaxWidth().weight(1f)){
            val labelWidth=84.dp
            val trackWidth=max((maxWidth-labelWidth).value, (span*56*zoomLevel).toFloat().coerceAtMost(12000f)).dp
            val trackPixels=with(density){trackWidth.toPx()}.coerceAtLeast(1f)
            val x:(Double)->Float={ (it/span).toFloat() }
            Row(Modifier.fillMaxSize().verticalScroll(vertical)){
                Column(Modifier.width(labelWidth).background(Am.PanelInset)){
                    Box(Modifier.height(28.dp).fillMaxWidth(),contentAlignment=Alignment.Center){Text("Camadas",fontSize=10.sp,color=Am.Caption)}
                    if(layers.isEmpty())Box(Modifier.height(44.dp).fillMaxWidth(),contentAlignment=Alignment.Center){Text("Sem camadas",fontSize=9.sp,color=Am.Caption)}
                    layers.asReversed().forEach{l->
                        val id=l.getString("id")
                        Row(Modifier.height(42.dp).fillMaxWidth().background(if(id==selectedId)Am.Chosen else Am.PanelInset),verticalAlignment=Alignment.CenterVertically){
                            IconButton(enabled=enabled,onClick={visible(id,!l.optBoolean("visible"))},modifier=Modifier.size(32.dp)){Icon(if(l.optBoolean("visible"))TimelineIcons.Eye else TimelineIcons.EyeOff,"Visibilidade",Modifier.size(17.dp),tint=Am.OnDark)}
                            Text(l.optString("name"),color=Am.OnDark,fontSize=10.sp,maxLines=2,overflow=TextOverflow.Ellipsis,modifier=Modifier.weight(1f).clickable(enabled=enabled){select(id)})
                        }
                    }
                }
                Column(Modifier.weight(1f).horizontalScroll(horizontal)){
                    val onSeek by rememberUpdatedState(seek)
                    var scrub by remember(time){mutableStateOf(time)}
                    Box(Modifier.width(trackWidth).height(28.dp).background(Am.TopBar)
                        .pointerInput(enabled,span,fps,duration){if(enabled)detectTapGestures{p->onSeek(snap(p.x/size.width*span).coerceIn(0.0,duration))}}
                        .pointerInput(enabled,span,fps,duration){if(enabled)detectDragGestures(onDragStart={scrub=(it.x/size.width*span).coerceIn(0.0,duration)},onDragEnd={onSeek(snap(scrub).coerceIn(0.0,duration))},onDragCancel={scrub=time}){change,_->change.consume();scrub=(change.position.x/size.width*span).coerceIn(0.0,duration)}}){
                        TimeRuler(span,Modifier.fillMaxWidth().align(Alignment.BottomCenter))
                        Box(Modifier.offset(x=trackWidth*x(scrub)).width(2.dp).fillMaxHeight().background(Am.Accent))
                    }
                    if(layers.isEmpty())Box(Modifier.width(trackWidth).height(44.dp).border(0.5.dp,Am.Line),contentAlignment=Alignment.CenterStart){Text("Toque em + para adicionar uma camada",color=Am.Caption,fontSize=11.sp,modifier=Modifier.padding(8.dp))}
                    layers.asReversed().forEach{l->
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
                                .clip(RoundedCornerShape(3.dp)).background(when(l.optString("type")){"text"->Am.TextBar;"audio"->Am.AudioBar;else->Am.LayerBar})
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
}
@Composable private fun ExportV6(project:JSONObject?,busy:Boolean,error:String,close:()->Unit,export:(String,String,String,String,Int)->Unit){
    var kind by remember{mutableStateOf("Vídeo")}
    var codec by remember{mutableStateOf("H.264 (MP4)")}
    var res by remember{mutableStateOf("1080")}
    var fpsMode by remember{mutableStateOf("Cheio")}
    var quality by remember{mutableStateOf(90f)}
    val formats=linkedMapOf("Vídeo" to "video","Imagem PNG" to "png","Pacote Genesys / backup" to "pack","XML Genesys" to "xml","GIF" to "gif","Sequência PNG (ZIP)" to "seq")
    val maxFps=min(project?.optInt("fps",30)?:30,60)
    val outFps=when(fpsMode){"Baixo"->max(1,(maxFps/4f).roundToInt());"Reduzido"->max(1,(maxFps/2f).roundToInt());else->maxFps}
    Dialog(onDismissRequest={if(!busy)close()},properties=DialogProperties(usePlatformDefaultWidth=false,dismissOnBackPress=!busy,dismissOnClickOutside=false)){
        Column(Modifier.fillMaxSize().background(Am.PreviewBg).safeDrawingPadding()){
            Row(Modifier.fillMaxWidth().height(52.dp).background(Am.TopBar),verticalAlignment=Alignment.CenterVertically){Bar(ChromeIcons.Back,"Voltar",!busy,close);Text("Exportar",fontSize=19.sp,fontWeight=FontWeight.SemiBold,color=Am.OnDark)}
            Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
                Text(project?.optString("name")?:"Projeto",fontSize=18.sp,color=Am.OnDark)
                formats.keys.forEach{label->Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(6.dp)).background(if(kind==label)Am.Chosen else Am.Panel).clickable(enabled=!busy){kind=label}.padding(8.dp),verticalAlignment=Alignment.CenterVertically){RadioButton(kind==label,{kind=label},enabled=!busy);Text(label,color=Am.OnDark,fontSize=14.sp)}}
                if(kind=="Vídeo"){
                    Text("Resolução",color=Am.Caption);SheetDropdown(res,listOf("720","1080"),onPick={if(!busy)res=it})
                    Text("Codec",color=Am.Caption);SheetDropdown(codec,listOf("H.264 (MP4)","H.265 (MP4)","WebM"),onPick={if(!busy)codec=it})
                    Text("Taxa de quadros • "+outFps+" fps",color=Am.Caption)
                    SheetDropdown(fpsMode,listOf("Baixo","Reduzido","Cheio"),onPick={if(!busy)fpsMode=it})
                    Text("Qualidade • "+quality.roundToInt()+"%",color=Am.Caption)
                    Slider(quality,{quality=it},valueRange=1f..100f,enabled=!busy)
                    Text("A disponibilidade dos codecs depende do aparelho. Vídeo não preserva transparência.",color=Am.Caption,fontSize=11.sp)
                }
                if(busy){LinearProgressIndicator(Modifier.fillMaxWidth());Text("Exportando… escolha onde salvar quando solicitado.",color=Am.OnDark)}
                if(error.isNotBlank())Text(error,color=Am.Warning)
            }
            Button(onClick={export(formats.getValue(kind),when(codec){"H.265 (MP4)"->"hevc";"WebM"->"webm";else->"avc"},res,fpsMode,quality.roundToInt())},enabled=!busy,modifier=Modifier.fillMaxWidth().padding(16.dp).height(48.dp),colors=ButtonDefaults.buttonColors(containerColor=Am.Accent,contentColor=Am.OnAccent)){Text("EXPORTAR",fontWeight=FontWeight.Bold)}
        }
    }
}
'''
kt.write_text(s)
j=api.read_text()
j=rep(j,"'layers.select':a=>","""'layers.timing':a=>{let l=layer(a.id),p=proj(),start=number(a.start,0,86400),length=number(a.duration,1/p.fps-1e-9,86400);let offset=Math.round((start-l.start)*p.fps);pushUndo();if(a.duration===l.dur&&offset){for(let k of l.keys||[])k.frame=Math.max(0,k.frame+offset);for(let e of l.fxStack||[])for(let track of Object.values(e.paramKeys||{}))for(let k of track)k.f=Math.max(0,k.f+offset)}l.start=start;l.dur=length;t=Math.min(t,projDur());return refresh()},
    'layers.order':a=>{let l=layer(a.id),ls=proj().layers,d=number(a.delta,-1,1);if(![-1,1].includes(d))throw Error('Ordem inválida');let i=ls.indexOf(l),n=i+d;if(n<0||n>=ls.length)return snapshot();pushUndo();[ls[i],ls[n]]=[ls[n],ls[i]];return refresh()},
    'layers.select':a=>""")
j=rep(j,"if(option)el.value=option.value;if(GX.nativeSupports","""if(option)el.value=option.value;if(a.fpsMode!==undefined){if(!['Baixo','Reduzido','Cheio'].includes(a.fpsMode))throw Error('FPS inválido');for(let b of document.querySelectorAll('#fpsSeg button'))b.classList.toggle('on',b.textContent===a.fpsMode)}if(a.quality!==undefined)$('#qual').value=number(a.quality,1,100);if(GX.nativeSupports""")
api.write_text(j)
build.write_text(rep(rep(build.read_text(),"versionCode 27","versionCode 28"),"0.15.0-native-preview","0.16.0-native-preview"))
print("Genesys V6 editor overlay applied")
