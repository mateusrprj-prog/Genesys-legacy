from pathlib import Path
import sys
root=Path(sys.argv[1])
kt=root/"android/app/src/main/kotlin/app/genesys/migration/NativeWorkspace.kt"
api=root/"ui/genesys-native-api.js"
def rep(s,a,b):
    assert s.count(a)==1, (a[:120],s.count(a))
    return s.replace(a,b,1)
def repAll(s,a,b):
    assert s.count(a)>=1, (a[:120],s.count(a))
    return s.replace(a,b)
s=kt.read_text()
assert "v13HoldName" not in s and "V13 (Fase 1)" not in s and "fxJustAdded" not in s, "V13 já aplicada em NativeWorkspace.kt"
assert "fxBrowser" in s and "FxParamPanel" in s and "fxUserAsset" in s and "fxuser/" in s, "NativeWorkspace.kt não é pós-V12 (faltam marcadores V12)"
assert "fxcat/" not in s, "NativeWorkspace.kt ainda tem referências fxcat/ da V11"
assert "livePending" in s and "bubbleX" in s and "previewMenu" in s, "NativeWorkspace.kt não é pós-V10 (faltam marcadores V10)"
a=api.read_text()
assert "'effects.params'" in a and "'export.run'" in a and "'preview.live':a=>" in a, "genesys-native-api.js não é pós-V12"
assert "canUndo" not in a and "export.progress" not in a, "V13 já aplicada em genesys-native-api.js"
# ---- V13-0 - imports: animação, interação (press), foco, háptica, teclado ----
s=rep(s,r'''import androidx.compose.foundation.gestures.detectTapGestures''',r'''import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.animation.*
import androidx.compose.animation.core.*
import androidx.compose.foundation.interaction.*
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.scale
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.input.ImeAction''')
# ---- V13-0 - estados do polimento (só UI; nada aqui muda o motor) ----
s=rep(s,r'''    var previewMenu by remember{mutableStateOf(false)}''',r'''    var previewMenu by remember{mutableStateOf(false)}
    // V13 (Fase 1): estados do polimento — feedback, animação e estados vazios. Nada aqui muda o motor.
    var fxJustAdded by remember{mutableStateOf(setOf<String>())}
    var fxWasPlaying by remember{mutableStateOf(false)}
    var previewFullscreen by remember{mutableStateOf(false)}
    var engineRetry by remember{mutableStateOf(0)}
    var fxParamError by remember{mutableStateOf("")}
    var exportPct by remember{mutableStateOf(-1)}
    var exportInfo by remember{mutableStateOf<JSONObject?>(null)}
    var editingName by remember{mutableStateOf(false)}
    var nameDraft by remember{mutableStateOf("")}
    var savedAt by remember{mutableStateOf("")}
    val v13SearchFocus=remember{FocusRequester()}
    val v13NameFocus=remember{FocusRequester()}''')
# ---- V13-X12 - refresh() regista a hora do último save (indicador "Salvo HH:MM") ----
s=rep(s,r'''    suspend fun refresh(){state=client.rpc("editor.state") as JSONObject;if(state.optJSONObject("project")!=null)frame(state.optBoolean("playing"))}''',r'''    suspend fun refresh(){state=client.rpc("editor.state") as JSONObject;if(state.optJSONObject("project")!=null)frame(state.optBoolean("playing"));savedAt=java.text.SimpleDateFormat("HH:mm",java.util.Locale.getDefault()).format(java.util.Date())}''')
# ---- V13-X1/X12 - canUndo/canRedo vindos do snapshot (o motor passa a devolvê-los) ----
s=rep(s,r'''val playing=state.optBoolean("playing");''',r'''val playing=state.optBoolean("playing");val canUndo=state.optBoolean("canUndo",true);val canRedo=state.optBoolean("canRedo",true);''')
# ---- V13-X11 - a lista de projetos pode ser tentada de novo (o LaunchedEffect volta a rodar) ----
s=rep(s,r'''    LaunchedEffect(client){repeat(60){''',r'''    LaunchedEffect(client,engineRetry){repeat(60){''')
# ---- V13-X1/X2/X7 - efeitos ao trocar de camada, tela acesa no play, pausa ao abrir o navegador, foco da busca e do nome ----
s=rep(s,r'''    LaunchedEffect(selected?.optString("id")){fxParamIndex=-1}''',r'''    LaunchedEffect(selected?.optString("id")){fxParamIndex=-1;fxJustAdded=emptySet()}
    // V13: manter a tela acesa durante o play; pausar o play ao abrir o navegador em tela cheia e restaurar ao fechar (se estava tocando); foco automático na busca da Home e no nome do projeto.
    val v13View=LocalView.current
    DisposableEffect(playing){v13View.keepScreenOn=playing;onDispose{v13View.keepScreenOn=false}}
    LaunchedEffect(fxBrowser){if(fxBrowser){fxWasPlaying=playing;if(playing)command("timeline.pause")}else if(fxWasPlaying){fxWasPlaying=false;command("timeline.play")}}
    LaunchedEffect(homeSearch){if(homeSearch)v13SearchFocus.requestFocus()}
    LaunchedEffect(editingName){if(editingName)v13NameFocus.requestFocus()}''')
# ---- V13-X1 - Bar: pressScale + tick háptico leve + HoldName + desabilitado com alpha 0.35 ----
s=rep(s,r'''@Composable private fun Bar(i:ImageVector,label:String,enabled:Boolean=true,click:()->Unit){IconButton(onClick=click,enabled=enabled,modifier=Modifier.size(44.dp)){Icon(i,label,Modifier.size(23.dp),tint=if(enabled)Am.OnDark else Am.Inactive)}}''',r'''@Composable private fun Bar(i:ImageVector,label:String,enabled:Boolean=true,click:()->Unit){
    val src=remember{MutableInteractionSource()}
    val pressed by src.collectIsPressedAsState()
    val press by animateFloatAsState(if(pressed&&enabled)0.86f else 1f,label="v13press")
    val haptics=LocalHapticFeedback.current
    IconButton(onClick={if(enabled){haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove);click()}},enabled=enabled,interactionSource=src,modifier=Modifier.size(44.dp).scale(press).alpha(if(enabled)1f else 0.35f).v13HoldName(label)){Icon(i,label,Modifier.size(23.dp),tint=if(enabled)Am.OnDark else Am.Inactive)}
}''')
# ---- V13-X1 - Tile: pressScale + desabilitado com alpha 0.4 ----
s=rep(s,r'''@Composable private fun Tile(i:ImageVector,label:String,modifier:Modifier=Modifier,enabled:Boolean=true,click:()->Unit){Column(modifier.height(72.dp).clip(RoundedCornerShape(5.dp)).background(Am.Button).clickable(enabled=enabled,onClick=click).padding(4.dp),horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.Center){Icon(i,null,Modifier.size(24.dp),tint=Am.OnDark);Spacer(Modifier.height(4.dp));Text(label,fontSize=11.sp,lineHeight=12.sp,maxLines=2,textAlign=TextAlign.Center,color=Am.Caption)}}''',r'''@Composable private fun Tile(i:ImageVector,label:String,modifier:Modifier=Modifier,enabled:Boolean=true,click:()->Unit){
    val src=remember{MutableInteractionSource()}
    val pressed by src.collectIsPressedAsState()
    val press by animateFloatAsState(if(pressed&&enabled)0.94f else 1f,label="v13press")
    Column(modifier.height(72.dp).clip(RoundedCornerShape(5.dp)).background(Am.Button).clickable(interactionSource=src,indication=null,enabled=enabled,onClick=click).scale(press).alpha(if(enabled)1f else 0.4f).padding(4.dp),horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.Center){Icon(i,null,Modifier.size(24.dp),tint=Am.OnDark);Spacer(Modifier.height(4.dp));Text(label,fontSize=11.sp,lineHeight=12.sp,maxLines=2,textAlign=TextAlign.Center,color=Am.Caption)}
}
/** Nome ao segurar (V13, X1): long-press num ícone sem rótulo mostra o nome num Toast e vibra — o equivalente simples do HoldName do original. Só se aplica a ícones sem rótulo (transporte, topo, botão +); linhas de menu já têm texto. */
@Composable private fun Modifier.v13HoldName(label:String):Modifier{
    val ctx=LocalContext.current
    val haptics=LocalHapticFeedback.current
    return pointerInput(label){detectTapGestures(onLongPress={haptics.performHapticFeedback(HapticFeedbackType.LongPress);android.widget.Toast.makeText(ctx,label,android.widget.Toast.LENGTH_SHORT).show()})}
}
/** Unidade do parâmetro (V13, X8 — heurística): o catálogo (gpu-data.js) não tem campo de unidade e nenhum rótulo traz "°" ou "%". Ângulo/rotação usa "°"; o resto fica sem unidade até o motor expor `unit` no schema (pendência, ver GENESYS_V13.md). */
private fun fxParamUnit(id:String,label:String):String{val s=(id+" "+label).lowercase();return if("angle" in s||"rotation" in s||"rotat" in s||"grau" in s||"°" in s)"°" else ""}
/** Valor de parâmetro formatado (V13, X8): inteiros sem decimais ("5" em vez de "5.00"). */
private fun fxFmtParam(v:Double,isInt:Boolean)=if(isInt)v.roundToInt().toString() else num(v)
/** Tamanho de arquivo legível (V13, X9): bytes → "340 KB" / "1,2 MB". */
private fun v13Size(bytes:Long):String=if(bytes<=0)"tamanho desconhecido" else if(bytes<1024*1024)"${(bytes/1024.0).roundToInt()} KB" else java.lang.String.format(java.util.Locale.US,"%.1f MB",bytes/(1024.0*1024.0))
/** Miniaturas de projeto (V13, X11): cache em memória (máx. 64) da decodificação feita em Dispatchers.Default. */
private val v13ThumbCache=java.util.Collections.synchronizedMap(mutableMapOf<String,Pair<String,android.graphics.Bitmap>>())
/** Popover do preview (V13, X2/X7 — correção do build): o AnimatedVisibility NÃO pode ser chamado dentro do Box do preview, que está dentro de um Row — o compilador resolve para RowScope.AnimatedVisibility e falha ("cannot be called in this context with an implicit receiver"). Extraído para um @Composable próprio, sem RowScope no escopo, ele resolve para o AnimatedVisibility comum. Fade de 200ms e layout idênticos. */
@Composable private fun PreviewMenuPopover(visible:Boolean,onDismiss:()->Unit,content:@Composable AnimatedVisibilityScope.()->Unit){
    AnimatedVisibility(visible,enter=fadeIn(animationSpec=tween(200)),exit=fadeOut(animationSpec=tween(200))){
        Box(Modifier.fillMaxSize().clickable{onDismiss()}){}
        content()
    }
}''')
# ---- V13-X6 - busca da Home: lupa 24dp com crossfade para X (nunca mais texto "Buscar") ----
s=rep(s,r'''Bar(ChromeIcons.Gear,"Configurações"){homeDialog="settings"};TextButton(onClick={homeSearch=!homeSearch;if(!homeSearch)search=""}){Text("Buscar",fontSize=12.sp)}''',r'''Bar(ChromeIcons.Gear,"Configurações"){homeDialog="settings"};Box(Modifier.size(44.dp).clickable{homeSearch=!homeSearch;if(!homeSearch)search=""},contentAlignment=Alignment.Center){Crossfade(homeSearch,label="v13searchIcon"){if(it)Icon(ChromeIcons.Close,"Fechar busca",Modifier.size(24.dp),tint=Am.HomeInk) else MagnifierIcon(Am.HomeInk,Modifier.size(24.dp))}}''')
# ---- V13-X2/X6 - campo de busca com Crossfade + autofocus ----
s=rep(s,r'''            if(homeSearch)OutlinedTextField(search,{search=it},singleLine=true,label={Text("Buscar projetos ou recursos")},modifier=Modifier.fillMaxWidth().padding(horizontal=14.dp))''',r'''            Crossfade(homeSearch,label="v13search"){if(it)OutlinedTextField(search,{search=it},singleLine=true,label={Text("Buscar projetos ou recursos")},modifier=Modifier.fillMaxWidth().padding(horizontal=14.dp).focusRequester(v13SearchFocus)) else Box(Modifier.height(0.dp))}''')
# ---- V13-X3 - botão "Importar link ou…" sem corte (reticência em vez de cortar no meio da palavra) ----
s=rep(s,r'''Text(t,fontSize=12.sp,lineHeight=14.sp,maxLines=2,color=Am.HomeInk,modifier=Modifier.weight(1f))''',r'''Text(t,fontSize=12.sp,lineHeight=14.sp,maxLines=2,overflow=TextOverflow.Ellipsis,color=Am.HomeInk,modifier=Modifier.weight(1f))''')
# ---- V13-X5/X11 - Home: skeleton enquanto !ready (nunca "Nenhum projeto ainda" antes de carregar) + vazio guiado + busca sem resultado ----
s=rep(s,r'''                if(sorted.isEmpty()){
                    Column(Modifier.weight(1f).fillMaxWidth(),horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.Center){
                        Text(if(search.isNotBlank())"Nenhum resultado" else if(homeTab==1)"Nenhum recurso ainda" else "Nenhum projeto ainda",color=Am.HomeDim,fontSize=14.sp)
                        Spacer(Modifier.height(12.dp))
                        Icon(HomeIcons.ArrowDown,null,Modifier.size(20.dp),tint=Am.HomeAccent)
                    }''',r'''                if(!ready){
                    Column(Modifier.weight(1f).fillMaxWidth().padding(horizontal=14.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){repeat(3){Box(Modifier.fillMaxWidth().height(92.dp).clip(RoundedCornerShape(14.dp)).background(Am.Card))}}
                }else if(sorted.isEmpty()){
                    Column(Modifier.weight(1f).fillMaxWidth(),horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.Center){
                        if(search.isNotBlank()){Text("Nenhum resultado para '"+search+"'",color=Am.HomeInk,fontSize=16.sp,fontWeight=FontWeight.SemiBold);Spacer(Modifier.height(6.dp));TextButton(onClick={search=""}){Text("Limpar busca",fontSize=13.sp)}}
                        else{Text(if(homeTab==1)"Nenhum recurso ainda" else "Nenhum projeto ainda",color=Am.HomeInk,fontSize=24.sp,fontWeight=FontWeight.Bold);Spacer(Modifier.height(6.dp));Text(if(homeTab==1)"Importe ou crie um recurso para reutilizar em projetos." else "Crie seu primeiro projeto e comece a editar.",color=Am.HomeDim,fontSize=14.sp);Spacer(Modifier.height(12.dp));Button(onClick={newKind=homeTab;newProject=true},enabled=ready&&!busy,colors=ButtonDefaults.buttonColors(containerColor=Am.HomeAccent,contentColor=Color(0xFF14161B))){Text(if(homeTab==1)"Criar meu primeiro recurso" else "Criar meu primeiro projeto",fontWeight=FontWeight.Bold)}}
                        Spacer(Modifier.height(12.dp))
                        Icon(HomeIcons.ArrowDown,null,Modifier.size(56.dp),tint=Am.HomeAccent)
                    }''')
# ---- V13-X6 - projetos agrupados por data + miniatura com fundo xadrez e placeholder visível, decodificada em Default com cache; esconder "0KB" ----
s=rep(s,r'''                        items(sorted,key={it.getString("id")}){p->val d=p.optDouble("dur",0.0).toInt();Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Am.Card).clickable(enabled=!busy){command("projects.open",args("id" to p.getString("id"))){pane=""}}.padding(10.dp),verticalAlignment=Alignment.CenterVertically){''',r'''                        val v13Grouped=sorted.groupBy{val u=it.optLong("updatedAt");if(u<=0L)"Sem data" else java.text.SimpleDateFormat("d 'de' MMMM 'de' yyyy",java.util.Locale("pt","BR")).format(java.util.Date(u))}
                        v13Grouped.forEach{(date,group)->
                            item{Text(date,color=Am.HomeInk,fontSize=15.sp,fontWeight=FontWeight.SemiBold,modifier=Modifier.padding(top=6.dp,bottom=2.dp))}
                            items(group,key={it.getString("id")}){p->val d=p.optDouble("dur",0.0).toInt();Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Am.Card).clickable(enabled=!busy){command("projects.open",args("id" to p.getString("id"))){pane=""}}.padding(10.dp),verticalAlignment=Alignment.CenterVertically){''')
s=rep(s,r'''                            Box(Modifier.size(92.dp,72.dp).clip(RoundedCornerShape(8.dp)).background(Am.HomePanel),contentAlignment=Alignment.Center){val thumb=remember(p.optString("thumbData")){runCatching{val b=Base64.decode(p.optString("thumbData").substringAfter(','),Base64.DEFAULT);BitmapFactory.decodeByteArray(b,0,b.size)?.asImageBitmap()}.getOrNull()};if(thumb!=null)Image(thumb,"Miniatura",Modifier.fillMaxSize(),contentScale=ContentScale.Fit) else Icon(HomeIcons.ProjectsTabOff,null,Modifier.size(22.dp),tint=Am.HomeDim);''',r'''                            Box(Modifier.size(92.dp,72.dp).clip(RoundedCornerShape(8.dp)).drawBehind{val cell=12.dp.toPx();for(y in 0..ceil(size.height/cell).toInt())for(x in 0..ceil(size.width/cell).toInt())drawRect(if((x+y)%2==0)Color(0xFFD8D5CF) else Color.White,Offset(x*cell,y*cell),Size(cell,cell))},contentAlignment=Alignment.Center){val thumbData=p.optString("thumbData");val thumb by produceState<ImageBitmap?>(null,thumbData){val cached=v13ThumbCache[p.getString("id")];value=if(cached?.first==thumbData)cached.second?.asImageBitmap() else withContext(Dispatchers.Default){runCatching{val b=Base64.decode(thumbData.substringAfter(','),Base64.DEFAULT);BitmapFactory.decodeByteArray(b,0,b.size)?.asImageBitmap()}.getOrNull()?.also{if(it!=null)v13ThumbCache[p.getString("id")]=thumbData to it.asAndroidBitmap()}}};val t=thumb;if(t!=null)Image(t,"Miniatura",Modifier.fillMaxSize(),contentScale=ContentScale.Fit) else Icon(HomeIcons.ProjectsTabOff,null,Modifier.size(28.dp),tint=Am.HomeDim);''')
s=rep(s,r'''                                Row{Fact(HomeIcons.Folder,p.optString("size","0KB"),Modifier.weight(1f));Fact(HomeIcons.FrameRate,"${p.optInt("fps")}fps",Modifier.weight(1f))}''',r'''                                Row{if(p.optString("size").isNotBlank()&&p.optString("size")!="0KB")Fact(HomeIcons.Folder,p.optString("size"),Modifier.weight(1f));Fact(HomeIcons.FrameRate,"${p.optInt("fps")}fps",Modifier.weight(1f))}''')
s=rep(s,r'''                        }}
                    }
                }''',r'''                        }}}
                    }
                }''')
# ---- V13-X12 - barra superior: nome editável inline, título do painel quando aberto, "Projeto — Camada", indicador de salvo, exportar como pílula laranja ----
s=rep(s,r'''            Row(Modifier.fillMaxWidth().height(42.dp).background(Am.TopBar),verticalAlignment=Alignment.CenterVertically){Bar(ChromeIcons.Back,"Voltar",!busy){if(pane in listOf("transform","opacity","effects","timing"))pane="tools" else if(pane.isNotEmpty())pane="" else closeProject()};Text(selected?.optString("name")?:project.optString("name"),maxLines=1,overflow=TextOverflow.Ellipsis,fontSize=15.sp,fontWeight=FontWeight.SemiBold,modifier=Modifier.weight(1f),color=Am.OnDark);Bar(ChromeIcons.Gear,"Configurações do projeto",!busy){editingProject=true};Bar(ChromeIcons.Share,"Exportar",!busy){homeDialog="export"};Bar(ChromeIcons.Plus,"Adicionar",!busy){pane="add"}}''',r'''            Row(Modifier.fillMaxWidth().height(42.dp).background(Am.TopBar),verticalAlignment=Alignment.CenterVertically){Bar(ChromeIcons.Back,"Voltar",!busy){if(pane in listOf("transform","opacity","effects","timing"))pane="tools" else if(pane.isNotEmpty())pane="" else closeProject()};if(pane.isNotEmpty())Text(when(pane){"tools"->"Ferramentas da camada";"transform"->"Mover e transformar";"effects"->"Efeitos";"opacity"->"Opacidade";"draw"->"Pincel livre";"timing"->"Tempo e organização";"add"->"Adicionar";else->project.optString("name")},maxLines=1,overflow=TextOverflow.Ellipsis,fontSize=15.sp,fontWeight=FontWeight.SemiBold,modifier=Modifier.weight(1f),color=Am.OnDark) else if(editingName)BasicTextField(nameDraft,{nameDraft=it},singleLine=true,textStyle=androidx.compose.ui.text.TextStyle(color=Am.OnDark,fontSize=15.sp,fontWeight=FontWeight.SemiBold),keyboardOptions=KeyboardOptions(imeAction=ImeAction.Done),keyboardActions=KeyboardActions(onDone={editingName=false;if(nameDraft.isNotBlank()&&nameDraft!=project.optString("name"))run{client.rpc("projects.rename",args("id" to project.getString("id"),"name" to nameDraft));refresh()}}),cursorBrush=SolidColor(Am.Accent),modifier=Modifier.weight(1f).focusRequester(v13NameFocus)) else Text(project.optString("name")+(selected?.optString("name")?.let{" — "+it} ?: ""),maxLines=1,overflow=TextOverflow.Ellipsis,fontSize=15.sp,fontWeight=FontWeight.SemiBold,modifier=Modifier.weight(1f).clickable{nameDraft=project.optString("name");editingName=true},color=Am.OnDark);if(savedAt.isNotEmpty()&&!busy)Text("Salvo "+savedAt,fontSize=11.sp,color=Am.Caption,modifier=Modifier.padding(horizontal=4.dp));Bar(ChromeIcons.Gear,"Configurações do projeto",!busy){editingProject=true};Button(onClick={homeDialog="export"},enabled=!busy,modifier=Modifier.height(28.dp),contentPadding=PaddingValues(horizontal=10.dp,vertical=0.dp),colors=ButtonDefaults.buttonColors(containerColor=Am.Accent,contentColor=Am.OnAccent),shape=RoundedCornerShape(14.dp)){Icon(ChromeIcons.Share,"Exportar",Modifier.size(16.dp));Spacer(Modifier.width(4.dp));Text("Exportar",fontSize=12.sp,fontWeight=FontWeight.Bold)};Bar(ChromeIcons.Plus,"Adicionar",!busy){pane="add"}}''')
# ---- V13-X11 - skeleton do preview até o primeiro frame (nunca mais o texto cru "Preview") ----
s=rep(s,r'''                    }else Text("Preview",color=Am.Caption)''',r'''                    }else Box(Modifier.fillMaxSize().clip(RoundedCornerShape(4.dp)).background(Am.Panel),contentAlignment=Alignment.Center){Text("Carregando preview…",color=Am.Caption,fontSize=12.sp)}''')
# ---- V13-X2/X7 - popover do preview com fade; "Tela cheia" vira tela cheia de verdade (diálogo) ----
s=rep(s,r'''                if(previewMenu){
                    Box(Modifier.fillMaxSize().clickable{previewMenu=false}){}
                    Column(Modifier.align(Alignment.TopEnd).padding(10.dp).width(180.dp).clip(RoundedCornerShape(8.dp)).background(Am.Panel).padding(10.dp),verticalArrangement=Arrangement.spacedBy(8.dp)){''',r'''                PreviewMenuPopover(previewMenu,{previewMenu=false}){
                    Column(Modifier.align(Alignment.TopEnd).padding(10.dp).width(180.dp).clip(RoundedCornerShape(8.dp)).background(Am.Panel).padding(10.dp),verticalArrangement=Arrangement.spacedBy(8.dp)){''')
s=rep(s,r'''                        Row(Modifier.fillMaxWidth().clickable{previewFit=if(previewFit==1f).75f else 1f;previewMenu=false}.padding(vertical=4.dp),verticalAlignment=Alignment.CenterVertically){Icon(ChromeIcons.Fullscreen,"Tela cheia",Modifier.size(20.dp),tint=Am.OnDark);Spacer(Modifier.width(8.dp));Text("Tela cheia",fontSize=13.sp,color=Am.OnDark);Spacer(Modifier.weight(1f));Text("${(previewFit*100).roundToInt()}%",fontSize=12.sp,color=Am.Caption)}''',r'''                        Row(Modifier.fillMaxWidth().clickable{previewFullscreen=true;previewMenu=false}.padding(vertical=4.dp),verticalAlignment=Alignment.CenterVertically){Icon(ChromeIcons.Fullscreen,"Tela cheia",Modifier.size(20.dp),tint=Am.OnDark);Spacer(Modifier.width(8.dp));Text("Tela cheia",fontSize=13.sp,color=Am.OnDark)}''')
# ---- V13-X2/X7 - navegador em tela cheia entra com slide+fade; selo "✓ aplicado" otimista ----
s=rep(s,r'''            if(fxBrowser){FxBrowser(''',r'''            if(fxBrowser){AnimatedVisibility(true,enter=slideInHorizontally(initialOffsetX={it},animationSpec=tween(300))+fadeIn(animationSpec=tween(300))){FxBrowser(''')
s=rep(s,r'''fxAppliedIds=fxAppliedIds,busy=busy,''',r'''fxAppliedIds=fxAppliedIds+fxJustAdded,busy=busy,''')
s=rep(s,r'''onAdd={effectId->command("effects.add",args("id" to (selected?.optString("id")?:""),"effectId" to effectId))})}else{''',r'''onAdd={effectId->fxJustAdded=fxJustAdded+effectId;command("effects.add",args("id" to (selected?.optString("id")?:""),"effectId" to effectId))})}}else{''')
# ---- V13-X1/X12 - transporte com canUndo/canRedo (o Bar novo apaga o botão com alpha 0.35) ----
s=rep(s,r'''Bar(ChromeIcons.Undo,"Desfazer",!busy){command("history.undo")};Bar(ChromeIcons.Redo,"Refazer",!busy){command("history.redo")}''',r'''Bar(ChromeIcons.Undo,"Desfazer",!busy&&canUndo){command("history.undo")};Bar(ChromeIcons.Redo,"Refazer",!busy&&canRedo){command("history.redo")}''')
# ---- V13-X2 - painel inferior entra com slide+fade ----
s=rep(s,r'''            if(pane.isNotEmpty())Column(Modifier.fillMaxWidth().heightIn(max=270.dp).background(Am.Panel).verticalScroll(rememberScrollState()).padding(12.dp)){''',r'''            AnimatedVisibility(pane.isNotEmpty(),enter=slideInVertically(initialOffsetY={it/2},animationSpec=tween(300))+fadeIn(animationSpec=tween(300)),exit=slideOutVertically(targetOffsetY={it/2},animationSpec=tween(250))+fadeOut(animationSpec=tween(250))){Column(Modifier.fillMaxWidth().heightIn(max=270.dp).background(Am.Panel).verticalScroll(rememberScrollState()).padding(12.dp)){''')
s=rep(s,r'''                        Button(onClick={fxBrowser=true},modifier=Modifier.fillMaxWidth().padding(top=8.dp),colors=ButtonDefaults.buttonColors(containerColor=Am.Accent,contentColor=Am.OnAccent)){Text("+ Navegador de efeito",fontWeight=FontWeight.Bold)}                    }
                }
            }
            }''',r'''                        Button(onClick={fxBrowser=true},modifier=Modifier.fillMaxWidth().padding(top=8.dp),colors=ButtonDefaults.buttonColors(containerColor=Am.Accent,contentColor=Am.OnAccent)){Text("+ Navegador de efeito",fontWeight=FontWeight.Bold)}                    }
                }
            }
            }
            }''')
# ---- V13-X12/S7 - X para fechar o painel no cabeçalho ----
s=rep(s,r'''else->"Adicionar"},color=Am.OnDark,fontSize=15.sp,fontWeight=FontWeight.SemiBold,modifier=Modifier.weight(1f))}''',r'''else->"Adicionar"},color=Am.OnDark,fontSize=15.sp,fontWeight=FontWeight.SemiBold,modifier=Modifier.weight(1f));Bar(ChromeIcons.Close,"Fechar painel",!busy){fxBrowser=false;fxParamIndex=-1;pane=""}}''')
# ---- V13-X7/X11 - diálogo de tela cheia + erro com "Tentar novamente" ----
s=rep(s,r'''        if(busy)LinearProgressIndicator(Modifier.fillMaxWidth())
        if(err.isNotEmpty())Text(err,color=Am.Warning,modifier=Modifier.padding(8.dp),fontSize=12.sp)''',r'''        if(previewFullscreen)Dialog(onDismissRequest={previewFullscreen=false},properties=DialogProperties(usePlatformDefaultWidth=false)){Box(Modifier.fillMaxSize().background(Color.Black).clickable{previewFullscreen=false},contentAlignment=Alignment.Center){val fullBm=image;if(fullBm!=null)Image(fullBm,"Preview em tela cheia",Modifier.fillMaxSize(),contentScale=ContentScale.Fit) else Text("Preview",color=Am.Caption);Box(Modifier.align(Alignment.TopEnd).padding(16.dp).size(44.dp).clip(CircleShape).background(Color.Black.copy(alpha=.5f)).clickable{previewFullscreen=false},contentAlignment=Alignment.Center){Icon(ChromeIcons.Close,"Fechar tela cheia",Modifier.size(24.dp),tint=Color.White)}}}
        if(busy)LinearProgressIndicator(Modifier.fillMaxWidth())
        if(err.isNotEmpty())Row(Modifier.padding(8.dp),verticalAlignment=Alignment.CenterVertically){Text(err,color=Am.Warning,modifier=Modifier.weight(1f),fontSize=12.sp);TextButton(onClick={err="";engineRetry++}){Text("Tentar novamente",fontSize=12.sp)}}''')
# ---- V13-X9 - sucesso da exportação com nome/tamanho/duração (Abrir/Compartilhar ficam de fora: o motor não devolve o URI do arquivo salvo) ----
s=rep(s,r'''    if(message.isNotEmpty())AlertDialog(onDismissRequest={message=""},text={Text(message)},confirmButton={TextButton(onClick={message=""}){Text("OK")}})''',r'''    if(message.isNotEmpty())AlertDialog(onDismissRequest={message=""},text={Text(message)},confirmButton={TextButton(onClick={message=""}){Text("OK")}})
    if(exportInfo!=null){val info=exportInfo!!;AlertDialog(onDismissRequest={exportInfo=null;exportPct=-1},title={Text("Arquivo exportado")},text={Column{Text(info.optString("name","Arquivo"),fontWeight=FontWeight.SemiBold);if(info.optLong("size",0)>0)Text(v13Size(info.optLong("size")),color=Am.Caption);Text("Duração "+tc(info.optDouble("duration",0.0),project?.optInt("fps",30)?:30),color=Am.Caption);Text("Formato "+info.optString("format",""),color=Am.Caption)}},confirmButton={TextButton(onClick={exportInfo=null;exportPct=-1}){Text("OK")}})}''')
# ---- V13-X4 - régua de 42dp com rótulos de tempo e ticks de 3 alturas ----
s=rep(s,r'''                    Spacer(Modifier.height(14.dp))''',r'''                    Spacer(Modifier.height(42.dp))''')
s=rep(s,r'''                        Box(Modifier.width(trackWidth).height(14.dp)''',r'''                        Box(Modifier.width(trackWidth).height(42.dp)''')
s=rep(s,r'''                            Canvas(Modifier.fillMaxSize()){val step=(56*zoomLevel).dp.toPx();var px=0f;while(px<=size.width){drawLine(Color(0x669AA0AB),Offset(px,4.dp.toPx()),Offset(px,size.height),1.dp.toPx());px+=step}}''',r'''                            Canvas(Modifier.fillMaxSize()){val step=(56*zoomLevel).dp.toPx();val paint=android.graphics.Paint().apply{color=android.graphics.Color.parseColor("#9AA0AB");textSize=11.sp.toPx();isAntiAlias=true};var px=0f;var idx=0;while(px<=size.width){val secs=(px/trackPixels*span).toInt();val major=idx%5==0;val h=if(major)18.dp.toPx() else if(idx%2==0)12.dp.toPx() else 7.dp.toPx();drawLine(Color(0x669AA0AB),Offset(px,size.height-h),Offset(px,size.height),1.dp.toPx());if(major)drawContext.canvas.nativeCanvas.drawText("%02d:%02d".format(secs/60,secs%60),px+2.dp.toPx(),12.dp.toPx(),paint);px+=step;idx++}}''')
s=rep(s,r'''                        Box(Modifier.offset(x=trackWidth*x(scrub)).width(2.dp).height(14.dp+42.dp*layers.size).background(Am.OnDark)){}''',r'''                        Box(Modifier.offset(x=trackWidth*x(scrub)).width(2.dp).height(42.dp+42.dp*layers.size).background(Am.OnDark)){}''')
# ---- V13-X4/X5 - estado vazio da timeline + clipe oculto com alpha 0.55 + lift ao arrastar + nome sem transbordar ----
s=rep(s,r'''                        // V10: playhead como overlay''',r'''                        if(layers.isEmpty())Box(Modifier.width(trackWidth).height(42.dp),contentAlignment=Alignment.Center){Text("Toque em + para adicionar sua primeira camada",color=Am.Caption,fontSize=12.sp)}
                        // V10: playhead como overlay''')
s=rep(s,r'''                            var shift by remember(id,start,length){mutableStateOf(0.0)}''',r'''                            var shift by remember(id,start,length){mutableStateOf(0.0)}
                            var lifting by remember(id){mutableStateOf(false)}''')
s=rep(s,r'''                                    .clip(RoundedCornerShape(3.dp)).background(barColor(l.optString("type")))''',r'''                                    .clip(RoundedCornerShape(3.dp)).background(barColor(l.optString("type"))).alpha(if(l.optBoolean("visible"))1f else 0.55f)''')
s=rep(s,r'''                                    .border(if(id==selectedId)2.dp else 0.dp,if(id==selectedId)Am.Accent else Color.Transparent,RoundedCornerShape(3.dp))''',r'''                                    .border(if(id==selectedId)2.dp else 0.dp,if(id==selectedId)Am.Accent else Color.Transparent,RoundedCornerShape(3.dp))
                                    .graphicsLayer(scaleX=if(lifting)1.02f else 1f,scaleY=if(lifting)1.02f else 1f,shadowElevation=if(lifting)with(LocalDensity.current){8.dp.toPx()} else 0f)''')
s=rep(s,r'''onDragStart={shift=0.0},onDragCancel={shift=0.0},onDragEnd={val moved=snap((start+shift).coerceAtLeast(0.0));shift=0.0;onTiming(id,moved,length)}''',r'''onDragStart={shift=0.0;lifting=true},onDragCancel={shift=0.0;lifting=false},onDragEnd={val moved=snap((start+shift).coerceAtLeast(0.0));shift=0.0;lifting=false;onTiming(id,moved,length)}''')
s=rep(s,r'''                                    Text(l.optString("name"),fontSize=11.sp,maxLines=1,color=Am.OnBar,modifier=Modifier.padding(horizontal=5.dp))''',r'''                                    Text(l.optString("name"),fontSize=11.sp,maxLines=1,overflow=TextOverflow.Ellipsis,color=Am.OnBar,modifier=Modifier.padding(horizontal=5.dp))''')
# ---- V13-X4 - botão + no estilo do original (disco com borda accent + sombra, ícone accent, HoldName) ----
s=rep(s,r'''            Box(Modifier.align(Alignment.BottomEnd).padding(16.dp).size(56.dp).clip(CircleShape).background(Am.Accent).clickable(enabled=enabled,onClick=onAdd),contentAlignment=Alignment.Center){Icon(ChromeIcons.Plus,"Adicionar camada",Modifier.size(26.dp),tint=Color.White)}''',r'''            Box(Modifier.align(Alignment.BottomEnd).padding(16.dp).size(73.dp).clickable(enabled=enabled,onClick=onAdd).v13HoldName("Adicionar camada"),contentAlignment=Alignment.Center){Box(Modifier.size(47.dp).shadow(4.dp,CircleShape).clip(CircleShape).background(Am.Panel).border(1.8.dp,Am.Accent,CircleShape),contentAlignment=Alignment.Center){Icon(ChromeIcons.Plus,"Adicionar camada",Modifier.size(26.dp),tint=Am.Accent)}}''')
# ---- V13-X1 - aba ativa de Transformação: rótulo em negrito + cor de destaque (as abas do Adicionar já fazem isso desde a V7) ----
s=rep(s,r'''Text(label,fontSize=10.sp,color=Am.Caption)''',r'''Text(label,fontSize=10.sp,fontWeight=if(tab==i)FontWeight.Bold else FontWeight.Normal,color=if(tab==i)Am.Accent else Am.Caption)''')
# ---- V13-X3 - Destaques maiores, nome completo, desabilitado com alpha 0.4 ----
s=rep(s,r'''    Column(Modifier.width(124.dp).clip(RoundedCornerShape(10.dp)).background(Am.Panel).clickable(enabled=enabled,onClick=click)){
        FxAssetImage(asset,1,Modifier.fillMaxWidth().height(150.dp))
        Text(e.optString("name"),color=Am.OnDark,fontSize=12.sp,lineHeight=13.sp,maxLines=2,modifier=Modifier.padding(8.dp))''',r'''    Column(Modifier.width(150.dp).clip(RoundedCornerShape(10.dp)).background(Am.Panel).clickable(enabled=enabled,onClick=click).alpha(if(enabled)1f else 0.4f)){
        FxAssetImage(asset,1,Modifier.fillMaxWidth().height(168.dp))
        Text(e.optString("name"),color=Am.OnDark,fontSize=12.sp,lineHeight=13.sp,maxLines=2,overflow=TextOverflow.Ellipsis,modifier=Modifier.padding(8.dp))''')
s=rep(s,r'''    Column(modifier.clip(RoundedCornerShape(10.dp)).background(Am.Panel).clickable(enabled=enabled,onClick=click)){
        Box(Modifier.fillMaxWidth().height(64.dp)){FxAssetImage(asset,2,Modifier.fillMaxSize());if(applied)Text("✓ aplicado",color=Color.White,fontSize=10.sp,fontWeight=FontWeight.Bold,modifier=Modifier.align(Alignment.TopEnd).padding(4.dp).background(Color.Black.copy(alpha=.55f),RoundedCornerShape(4.dp)).padding(horizontal=5.dp,vertical=1.dp))}
        Text(e.optString("name"),color=Am.OnDark,fontSize=11.sp,lineHeight=12.sp,maxLines=2,modifier=Modifier.padding(6.dp))''',r'''    Column(modifier.clip(RoundedCornerShape(10.dp)).background(Am.Panel).clickable(enabled=enabled,onClick=click).alpha(if(enabled)1f else 0.4f)){
        Box(Modifier.fillMaxWidth().height(72.dp)){FxAssetImage(asset,2,Modifier.fillMaxSize());if(applied)Text("✓ aplicado",color=Color.White,fontSize=10.sp,fontWeight=FontWeight.Bold,modifier=Modifier.align(Alignment.TopEnd).padding(4.dp).background(Color.Black.copy(alpha=.55f),RoundedCornerShape(4.dp)).padding(horizontal=5.dp,vertical=1.dp))}
        Text(e.optString("name"),color=Am.OnDark,fontSize=11.sp,lineHeight=12.sp,maxLines=2,overflow=TextOverflow.Ellipsis,modifier=Modifier.padding(6.dp))''')
# ---- V13-§7.5 - "Meus efeitos" vira "Aplicados nesta camada" em todas as telas ----
s=repAll(s,r'''"Meus efeitos"''',r'''"Aplicados nesta camada"''')
s=rep(s,r'''/** Ordem da grade de categorias (V12): [Meus efeitos] + categorias''',r'''/** Ordem da grade de categorias (V12): [Aplicados nesta camada] + categorias''')
s=rep(s,r'''/** Foto do usuário do cartão na posição p da grade (0 = Meus efeitos): ciclo''',r'''/** Foto do usuário do cartão na posição p da grade (0 = Aplicados nesta camada): ciclo''')
# ---- V13-X3/X5 - contagem unificada em 1212 suportados + busca sem resultado guiada ----
s=rep(s,r'''            Text(filtered.size.toString()+" resultados • "+catalog.size+" catalogados",color=Am.Caption,fontSize=11.sp)''',r'''            if(filtered.isEmpty())Column{Text(if(query.isNotBlank())"Nada encontrado para '"+query+"'" else "Nada por aqui",color=Am.OnDark,fontSize=13.sp,fontWeight=FontWeight.SemiBold);Text("Tente outra palavra ou limpe a busca.",color=Am.Caption,fontSize=12.sp)}
            Text(filtered.size.toString()+" resultados • "+catalog.size+" suportados",color=Am.Caption,fontSize=11.sp)''')
# ---- V13-X5/X11 - efeitos aplicados: vazio guiado + carregamento de schema com erro e retry ----
s=rep(s,r'''                        if(fxEffects.isEmpty())Text("Nenhum efeito aplicado nesta camada ainda — toque em \"+ Navegador de efeito\" para adicionar.",color=Am.Caption,fontSize=12.sp)''',r'''                        if(fxEffects.isEmpty())Text("Nenhum efeito. Toque em + para adicionar.",color=Am.Caption,fontSize=12.sp)''')
s=rep(s,r'''                        fxEffects.forEachIndexed{i,e->Row(verticalAlignment=Alignment.CenterVertically){''',r'''                        val loadFxSchema:(Int)->Unit={idx->val eid=fxEffects[idx].optString("id");fxParamError="";scope.launch{try{val r=client.rpc("effects.params",args("id" to id,"index" to idx)) as JSONArray;fxSchemas=fxSchemas+(eid to r.objects())}catch(ex:Exception){if(ex !is CancellationException)fxParamError=ex.message?:"Falha no motor"}}}
                        fxEffects.forEachIndexed{i,e->Row(verticalAlignment=Alignment.CenterVertically){''')
s=rep(s,r'''{fxParamIndex=if(fxParamIndex==i)-1 else i;if(fxParamIndex==i){val eid=e.optString("id");if(eid !in fxSchemas)scope.launch{try{val r=client.rpc("effects.params",args("id" to id,"index" to i)) as JSONArray;fxSchemas=fxSchemas+(eid to r.objects())}catch(ex:Exception){fxSchemas=fxSchemas+(eid to emptyList());err=ex.message?:"Falha no motor"}}}}''',r'''{fxParamIndex=if(fxParamIndex==i)-1 else i;if(fxParamIndex==i){val eid=e.optString("id");if(eid !in fxSchemas)loadFxSchema(i)}}''')
s=rep(s,r'''{param,frame->command("effects.removeParamKey",args("id" to id,"index" to fxParamIndex,"param" to param,"frame" to frame))})}''',r'''{param,frame->command("effects.removeParamKey",args("id" to id,"index" to fxParamIndex,"param" to param,"frame" to frame))},fxParamError,{if(fxParamIndex>=0)loadFxSchema(fxParamIndex)})}''')
# ---- V13-X11 - FxParamPanel: spinner + esqueleto enquanto carrega, erro com retry, "sem parâmetros" só quando carregou vazio ----
s=rep(s,r'''@Composable private fun FxParamPanel(name:String,effect:JSONObject,effectId:String,schema:List<JSONObject>?,playing:Boolean,time:Double,fps:Int,playClock:State<Double>,busy:Boolean,onClose:()->Unit,onReset:()->Unit,live:(String,Double)->Unit,commit:(String,Double)->Unit,onSwitch:(String,Boolean)->Unit,liveKey:(String,Int,Double?,String?)->Unit,commitKey:(String,Int,Double?,String?)->Unit,addKey:(String)->Unit,removeKey:(String,Int)->Unit){''',r'''@Composable private fun FxParamPanel(name:String,effect:JSONObject,effectId:String,schema:List<JSONObject>?,playing:Boolean,time:Double,fps:Int,playClock:State<Double>,busy:Boolean,onClose:()->Unit,onReset:()->Unit,live:(String,Double)->Unit,commit:(String,Double)->Unit,onSwitch:(String,Boolean)->Unit,liveKey:(String,Int,Double?,String?)->Unit,commitKey:(String,Int,Double?,String?)->Unit,addKey:(String)->Unit,removeKey:(String,Int)->Unit,loadError:String,onRetry:()->Unit){''')
s=rep(s,r'''    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).background(Am.Well).padding(10.dp)){''',r'''    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).background(Am.Well).padding(start=10.dp,top=10.dp,end=10.dp,bottom=18.dp)){''')
s=rep(s,r'''        if(schema==null)Text("Carregando parâmetros…",color=Am.Caption,fontSize=12.sp)''',r'''        if(schema==null&&loadError.isNotBlank())Column{Text("Falha ao carregar parâmetros.",color=Am.Warning,fontSize=12.sp);TextButton(onClick=onRetry){Text("Tentar novamente",fontSize=12.sp)}}
        else if(schema==null)Row(verticalAlignment=Alignment.CenterVertically){CircularProgressIndicator(Modifier.size(18.dp),strokeWidth=2.dp);Spacer(Modifier.width(8.dp));Text("Carregando parâmetros…",color=Am.Caption,fontSize=12.sp)}''')
# ---- V13-X8 - remover o aviso duplicado de keyframes (a linha da régua continua) ----
s=rep(s,r'''                    }else{
                        Row(Modifier.fillMaxWidth().padding(vertical=4.dp),verticalAlignment=Alignment.CenterVertically){Text(label,Modifier.weight(1f),color=Am.OnDark,fontSize=12.sp);Text(fxParamText(p,params),color=Am.Caption,fontSize=12.sp)}
                        if(hasKeys)Text("Animado por keyframes — o valor base não muda os quadros com chave",color=Am.Warning,fontSize=11.sp)
                    }''',r'''                    }else{
                        Row(Modifier.fillMaxWidth().padding(vertical=4.dp),verticalAlignment=Alignment.CenterVertically){Text(label,Modifier.weight(1f),color=Am.OnDark,fontSize=12.sp);Text(fxParamText(p,params),color=Am.Caption,fontSize=12.sp)}
                    }''')
# ---- V13-X8 - a régua recebe o padrão (def) e a unidade ----
s=rep(s,r'''                        FxParamRulerRow(label,eff,min,max,step,isInt,selectedParam==pid,hasKeys,keyHere!=null,busy,{selectedParam=pid},{v->if(keyHere!=null)liveKey(pid,curFrame,v,null) else live(pid,v)},{v->if(keyHere!=null)commitKey(pid,curFrame,v,null) else commit(pid,v)},{if(keyHere!=null){curveParam=pid;curveKey=curFrame}else addKey(pid)})''',r'''                        FxParamRulerRow(label,eff,min,max,step,isInt,selectedParam==pid,hasKeys,keyHere!=null,busy,{selectedParam=pid},{v->if(keyHere!=null)liveKey(pid,curFrame,v,null) else live(pid,v)},{v->if(keyHere!=null)commitKey(pid,curFrame,v,null) else commit(pid,v)},{if(keyHere!=null){curveParam=pid;curveKey=curFrame}else addKey(pid)},p.optDouble("def",min),fxParamUnit(pid,label))''')
# ---- V13-X8 - régua: unidade no chip/valor, inteiros sem decimais, duplo toque = padrão, tick háptico, inércia ----
s=rep(s,r'''@Composable private fun FxParamRulerRow(label:String,value:Double,min:Double,max:Double,step:Double?,isInt:Boolean,selected:Boolean,hasKeys:Boolean,hasKeyAtFrame:Boolean,busy:Boolean,onSelect:()->Unit,live:(Double)->Unit,commit:(Double)->Unit,onDiamond:()->Unit){''',r'''@Composable private fun FxParamRulerRow(label:String,value:Double,min:Double,max:Double,step:Double?,isInt:Boolean,selected:Boolean,hasKeys:Boolean,hasKeyAtFrame:Boolean,busy:Boolean,onSelect:()->Unit,live:(Double)->Unit,commit:(Double)->Unit,onDiamond:()->Unit,def:Double,unit:String){''')
s=rep(s,r'''    var dragStart by remember{mutableStateOf(0f)}
    var dragAcc by remember{mutableStateOf(0f)}''',r'''    var dragStart by remember{mutableStateOf(0f)}
    var dragAcc by remember{mutableStateOf(0f)}
    var lastDx by remember{mutableStateOf(0f)}
    val flingScope=rememberCoroutineScope()
    val haptics=LocalHapticFeedback.current''')
s=rep(s,r'''                Text(label,Modifier.align(Alignment.Center).padding(horizontal=6.dp,vertical=2.dp),color=if(selected)Am.AccentGlow else Am.OnDark,fontSize=11.sp,lineHeight=12.sp,textAlign=TextAlign.Center,maxLines=2)''',r'''                Text(if(unit.isNotBlank())label+" ("+unit+")" else label,Modifier.align(Alignment.Center).padding(horizontal=6.dp,vertical=2.dp),color=if(selected)Am.AccentGlow else Am.OnDark,fontSize=11.sp,lineHeight=12.sp,textAlign=TextAlign.Center,maxLines=2)''')
# ---- V13-X8 (CORREÇÃO do build) - régua reescrita em várias linhas: o one-liner tinha um `}` a mais e faltava o `)` que fecha detectHorizontalDragGestures, e a contagem balanceada não detectou (o erro só apareceu no :app:compileDebugKotlin, 555:704). Comportamento idêntico: inércia no fim do gesto, tick háptico e duplo toque = padrão. ----
s=rep(s,r'''            Box(Modifier.weight(1f).height(44.dp).pointerInput(label,min,max,tickStep,busy){if(!busy)detectHorizontalDragGestures(onDragStart={dragStart=draft;dragAcc=0f;onSelect()},onDragEnd={commit(norm(draft))},onDragCancel={},onHorizontalDrag={_,dx->dragAcc+=dx;val ticks=(-dragAcc/spacingPx).roundToInt();val nv=(dragStart+ticks*tickStep).coerceIn(min.toFloat(),max.toFloat());if(nv!=draft){draft=nv;live(norm(nv))}})}){''',r'''            Box(Modifier.weight(1f).height(44.dp)
                .pointerInput(label,min,max,tickStep,busy){
                    if(!busy)detectHorizontalDragGestures(
                        onDragStart={dragStart=draft;dragAcc=0f;lastDx=0f;onSelect()},
                        onDragEnd={
                            val v0=lastDx
                            flingScope.launch{
                                var v=v0
                                while(abs(v)>0.6f){
                                    val nv=(draft+(-v/spacingPx)*tickStep).coerceIn(min.toFloat(),max.toFloat())
                                    if(nv!=draft){draft=nv;live(norm(nv))}
                                    v*=0.82f
                                    delay(16)
                                }
                                commit(norm(draft))
                            }
                        },
                        onDragCancel={},
                        onHorizontalDrag={_,dx->
                            lastDx=dx
                            dragAcc+=dx
                            val ticks=(-dragAcc/spacingPx).roundToInt()
                            val nv=(dragStart+ticks*tickStep).coerceIn(min.toFloat(),max.toFloat())
                            if(nv!=draft){draft=nv;haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove);live(norm(nv))}
                        }
                    )
                }
                .pointerInput(label,def,busy){
                    if(!busy)detectTapGestures(onDoubleTap={draft=def.toFloat().coerceIn(min.toFloat(),max.toFloat());live(norm(draft));commit(norm(draft))})
                }){''')
s=rep(s,r'''            Box(Modifier.width(64.dp).height(44.dp).clip(RoundedCornerShape(6.dp)).background(Am.Field),contentAlignment=Alignment.Center){Text(num(norm(draft)),color=Am.OnDark,fontSize=12.sp,fontWeight=FontWeight.SemiBold,maxLines=1)}''',r'''            Box(Modifier.width(64.dp).height(44.dp).clip(RoundedCornerShape(6.dp)).background(Am.Field),contentAlignment=Alignment.Center){Text(fxFmtParam(norm(draft),isInt)+unit,color=Am.OnDark,fontSize=12.sp,fontWeight=FontWeight.SemiBold,maxLines=1,overflow=TextOverflow.Ellipsis)}''')
# ---- V13-X3/X10 - chip "9:16" nunca mais quebra; criação com 540p/270p/180p, FPS baixos e padrão 2160p/120fps ----
s=rep(s,r'''Text(label,fontSize=11.sp,fontWeight=FontWeight.SemiBold,color=if(selected)OnCoral else Color.White)''',r'''Text(label,fontSize=11.sp,fontWeight=FontWeight.SemiBold,maxLines=1,softWrap=false,color=if(selected)OnCoral else Color.White)''')
s=rep(s,r'''var res by remember{mutableStateOf(existing?.optString("res")?.substringBefore(' ')?:"1080p")};var fps by remember{mutableStateOf(existing?.optInt("fps")?:30)}''',r'''var res by remember{mutableStateOf(existing?.optString("res")?.substringBefore(' ')?:"2160p")};var fps by remember{mutableStateOf(existing?.optInt("fps")?:120)}''')
s=rep(s,r'''    val resOptions=listOf("2160p" to "2160p (4K)","1440p" to "1440p (QHD)","1080p" to "1080p (FHD)","720p" to "720p (HD)","480p" to "480p (SD)","360p" to "360p");val fpsOptions=listOf(24,25,30,48,50,60,90,120)''',r'''    val resOptions=listOf("2160p" to "2160p (4K)","1440p" to "1440p (QHD)","1080p" to "1080p (FHD)","720p" to "720p (HD)","540p" to "540p","360p" to "360p","270p" to "270p","180p" to "180p");val fpsOptions=listOf(12,15,18,20,24,25,30,48,50,60,90,120)''')
# ---- V13-X10 - cores locais migradas para Am (SheetBg existe; SheetField não existe — vira Am.Field; Coral é Am.Accent) ----
s=rep(s,r'''private val SheetBg=Color(0xFF181B21); private val SheetField=Color(0xFF1E2129); private val Coral=Color(0xFFFF8F6B); private val OnCoral=Color(0xFF14161B)''',r'''// V13: as cores locais do diálogo de criação foram migradas para o tema Am (ver GENESYS_V13.md).''')
s=repAll(s,r'''OnCoral''',r'''Am.OnAccent''')
s=repAll(s,r'''Coral''',r'''Am.Accent''')
s=repAll(s,r'''SheetField''',r'''Am.Field''')
s=repAll(s,r'''SheetBg''',r'''Am.SheetBg''')
# ---- V13-X9 - ExportV6: fps numérico em cada opção, progresso com %, erro em diálogo ----
s=rep(s,r'''@Composable private fun ExportV6(project:JSONObject?,busy:Boolean,error:String,close:()->Unit,export:(String,String,String,String,Int)->Unit){''',r'''@Composable private fun ExportV6(project:JSONObject?,busy:Boolean,error:String,progress:Int,close:()->Unit,export:(String,String,String,String,Int)->Unit){''')
s=rep(s,r'''    val outFps=when(fpsMode){"Baixo"->max(1,(maxFps/4f).roundToInt());"Reduzido"->max(1,(maxFps/2f).roundToInt());else->maxFps}''',r'''    val outFps=when(fpsMode){"Baixo"->max(1,(maxFps/4f).roundToInt());"Reduzido"->max(1,(maxFps/2f).roundToInt());else->maxFps}
    val fpsLow=max(1,(maxFps/4f).roundToInt());val fpsRed=max(1,(maxFps/2f).roundToInt())
    val fpsLabel=when(fpsMode){"Baixo"->"Baixo ($fpsLow fps)";"Reduzido"->"Reduzido ($fpsRed fps)";else->"Cheio ($maxFps fps)"}
    var showExportErr by remember(error){mutableStateOf(error.isNotBlank())}''')
s=rep(s,r'''                    SheetDropdown(fpsMode,listOf("Baixo","Reduzido","Cheio"),onPick={if(!busy)fpsMode=it})''',r'''                    SheetDropdown(fpsLabel,listOf("Baixo ($fpsLow fps)","Reduzido ($fpsRed fps)","Cheio ($maxFps fps)"),onPick={if(!busy)fpsMode=it.substringBefore(" (")})''')
s=rep(s,r'''                if(busy){LinearProgressIndicator(Modifier.fillMaxWidth());Text("Exportando… escolha onde salvar quando solicitado.",color=Am.OnDark)}''',r'''                if(busy){if(progress>=0)LinearProgressIndicator(progress={progress/100f},modifier=Modifier.fillMaxWidth()) else LinearProgressIndicator(Modifier.fillMaxWidth());Text(if(progress>=0)"Exportando… $progress%" else "Exportando… escolha onde salvar quando solicitado.",color=Am.OnDark)}''')
s=rep(s,r'''                if(error.isNotBlank())Text(error,color=Am.Warning)''',r'''                if(showExportErr&&error.isNotBlank())AlertDialog(onDismissRequest={showExportErr=false},title={Text("Falha na exportação")},text={Text(error)},confirmButton={TextButton(onClick={showExportErr=false}){Text("Entendi")}})''')
# ---- V13-X9 - chamada da exportação: polling do progresso real do motor + resultado para a tela de sucesso ----
s=rep(s,r'''            "export"->ExportV6(project,busy,err,{if(!busy)dismiss()}){kind,codec,res,fpsMode,quality->
                run{client.rpc("export.run",args("kind" to kind,"codec" to codec,"res" to res,"fpsMode" to fpsMode,"quality" to quality));dismiss();message="Arquivo exportado";refresh()}
            }''',r'''            "export"->ExportV6(project,busy,err,exportPct,{if(!busy)dismiss()}){kind,codec,res,fpsMode,quality->
                run{exportPct=0;val poll=scope.launch{while(true){delay(300);try{val pr=client.rpc("export.progress") as JSONObject;exportPct=pr.optInt("pct",exportPct)}catch(e:Exception){if(e is CancellationException)throw e}}};try{val r=client.rpc("export.run",args("kind" to kind,"codec" to codec,"res" to res,"fpsMode" to fpsMode,"quality" to quality)) as JSONObject;exportInfo=r;exportPct=100;poll.cancel();dismiss();refresh()}catch(e:Exception){poll.cancel();throw e}}
            }''')
kt.write_text(s)
# ---- JS: snapshot() devolve canUndo/canRedo (undoSt e redoBridge são globais do motor) ----
a=rep(a,r'''function snapshot(){let p=proj();return {project:p?clean({...p,layers:undefined,thumbData:undefined}):null,selectedId:sel,timeSeconds:t,playing, duration:p?projDur():0,''',r'''function snapshot(){let p=proj();return {project:p?clean({...p,layers:undefined,thumbData:undefined}):null,selectedId:sel,timeSeconds:t,playing,canUndo:typeof undoSt!=='undefined'&&undoSt.length>0,canRedo:typeof redoBridge!=='undefined'&&redoBridge.length>0,duration:p?projDur():0,''')
# ---- JS: validateSettings aceita 540p/270p/180p (o 480p continua válido para projetos antigos) ----
a=rep(a,r'''if(!/^(360|480|720|1080|1440|2160)p$/.test(a.res))throw Error('Resolução inválida');''',r'''if(!/^(180|270|360|480|540|720|1080|1440|2160)p$/.test(a.res))throw Error('Resolução inválida');''')
# ---- JS: 'effects.params' devolve o valor padrão (def) para o duplo toque da régua ----
a=rep(a,r'''options:p.options||null,values:p.values||null}));''',r'''options:p.options||null,values:p.values||null,def:(typeof p.value==='number'?p.value:null)}));''')
# ---- JS: exportNative devolve nome/tamanho/duração para a tela de sucesso ----
a=rep(a,r'''if(GX.nativeSupports(p,codec)){await GX.nativeVideo(p,codec);return {format:'mp4'}}''',r'''if(GX.nativeSupports(p,codec)){await GX.nativeVideo(p,codec);return {format:'mp4',name:p.name.replace(/[\\/:*?"<>|]/g,'_')+'.mp4',size:0,duration:projDur()}}''')
a=rep(a,r'''let f=await GX.exportFile(p,kind,{codec});await GX.saveOutput(f.blob,p.name.replace(/[\\/:*?"<>|]/g,'_')+'.'+f.ext);return {format:f.ext}}''',r'''let f=await GX.exportFile(p,kind,{codec});await GX.saveOutput(f.blob,p.name.replace(/[\\/:*?"<>|]/g,'_')+'.'+f.ext);return {format:f.ext,name:p.name.replace(/[\\/:*?"<>|]/g,'_')+'.'+f.ext,size:f.blob.size,duration:projDur()}}''')
# ---- JS: 'export.progress' lê a barra de progresso do próprio motor (#expProg) ----
a=rep(a,r'''    'projects.open':async a=>{findProject(a.id);openProject(a.id);await GM.restore(proj());await GW.restore(proj());return snapshot();},''',r'''    'export.progress':()=>{let el=document.querySelector('#expProg');if(!el)return {pct:0,active:false};let w=el.firstChild?el.firstChild.style.width:'';let v=parseFloat(w);return {pct:Number.isFinite(v)?Math.round(Math.max(0,Math.min(100,v))):0,active:el.style.display!=='none'}},
    'projects.open':async a=>{findProject(a.id);openProject(a.id);await GM.restore(proj());await GW.restore(proj());return snapshot();},''')
api.write_text(a)
print("Genesys V13 overlay applied")
