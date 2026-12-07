from pathlib import Path
import sys
root=Path(sys.argv[1])
kt=root/"android/app/src/main/kotlin/app/genesys/migration/NativeWorkspace.kt"
eh=root/"ui/engine-host.html"
br=root/"ui/genesys-bridge.js"
def rep(s,a,b):
    assert s.count(a)==1, (a[:100],s.count(a))
    return s.replace(a,b,1)
def line(s,prefix,new):
    rows=[r for r in s.splitlines() if r.lstrip().startswith(prefix)]
    assert len(rows)==1,(prefix,len(rows))
    return rep(s,rows[0],new)
s=kt.read_text()
# Guardas V9: recusa segunda aplicação e exige o arquivo pós-V8 corrigido
assert "transformLive" in s and "livePatch" in s and "MagnifierIcon" in s, "NativeWorkspace.kt não é pós-V8 (faltam marcadores V8)"
assert "playClock" not in s and "RotAxisRow" not in s and "previewMenu" not in s, "V9 já aplicada em NativeWorkspace.kt"
# V9-1a - estado do relógio de play e do painel do preview
s=rep(s,'    var previewFit by remember{mutableStateOf(1f)}','''    var previewFit by remember{mutableStateOf(1f)}
    var previewMenu by remember{mutableStateOf(false)}
    val playClock=remember{mutableStateOf(0.0)}
    var playBusy by remember{mutableStateOf(false)}''')
# V9-1b - play liso: relógio local a 60fps para o playhead + bitmap a ~10fps sem editor.state
s=rep(s,'    LaunchedEffect(playing){while(playing){delay(240);if(!busy){busy=true;try{refresh()}catch(e:Exception){if(e is CancellationException)throw e;err=e.message?:"Falha no preview"}finally{busy=false}}}}','''    LaunchedEffect(playing){if(!playing)return@LaunchedEffect;var t0=time;var ms0=System.currentTimeMillis();var ticks=0;while(true){delay(16);val tt=t0+(System.currentTimeMillis()-ms0)/1000.0;if(tt>=duration){try{refresh()}catch(e:Exception){};if(!state.optBoolean("playing"))break;t0=state.optDouble("timeSeconds",0.0);ms0=System.currentTimeMillis();ticks=0;continue};playClock.value=tt;ticks++;if(ticks%6==0&&!playBusy){playBusy=true;scope.launch{try{frame(live=true)}catch(e:Exception){}finally{playBusy=false}}};if(ticks%120==0){try{refresh()}catch(e:Exception){if(e is CancellationException)throw e}}}}''')
# V9-3a - voltar fecha o painel do preview antes do painel/camadas
s=rep(s,'    BackHandler(!newProject&&!editingProject&&(project!=null||pane.isNotEmpty())){if(busy)return@BackHandler;','    BackHandler(!newProject&&!editingProject&&(project!=null||pane.isNotEmpty())){if(previewMenu){previewMenu=false;return@BackHandler};if(busy)return@BackHandler;')
# V9-3d - botão de tela cheia do transporte vira o gatilho do painel (antes da V9-3b, que cria outro "Tela cheia")
s=rep(s,'Bar(ChromeIcons.Fullscreen,"Tela cheia",!busy){previewFit=if(previewFit==1f).75f else 1f}','Bar(ChromeIcons.Fullscreen,"Tela cheia",!busy){previewMenu=!previewMenu}')
# V9-3c - remover o trilho flutuante do preview
s=rep(s,'''                Column(Modifier.width(56.dp).clip(RoundedCornerShape(8.dp)).background(Am.Panel).padding(vertical=6.dp),horizontalAlignment=Alignment.CenterHorizontally){
                    Column(horizontalAlignment=Alignment.CenterHorizontally){IconButton(onClick={grid=!grid}){GridIcon(if(grid)Am.Accent else Am.OnDark,Modifier.size(20.dp))};Text("Grade",fontSize=8.sp,color=Am.Caption)}
                    Column(horizontalAlignment=Alignment.CenterHorizontally){Bar(PanelIcons.Camera,"Alternar câmera",!busy){command("preview.camera")};Text("Câmera",fontSize=8.sp,color=Am.Caption)}
                    Column(Modifier.border(1.dp,Am.Line,RoundedCornerShape(6.dp)).padding(vertical=2.dp),horizontalAlignment=Alignment.CenterHorizontally){Box(Modifier.clickable{previewFit=(previewFit+0.25f).coerceAtMost(1f)}.padding(horizontal=10.dp,vertical=2.dp)){Text("+",fontSize=18.sp,color=Am.OnDark)};Text("${(previewFit*100).roundToInt()}%",fontSize=10.sp,color=Am.Caption);Box(Modifier.clickable{previewFit=(previewFit-0.25f).coerceAtLeast(0.5f)}.padding(horizontal=10.dp,vertical=2.dp)){Text("−",fontSize=18.sp,color=Am.OnDark)}}
                    Column(horizontalAlignment=Alignment.CenterHorizontally){IconButton(enabled=!busy,onClick={run{frame()}}){Icon(PanelIcons.TabRotate,"Atualizar preview",Modifier.size(22.dp),tint=Am.OnDark)};Text("Atualizar",fontSize=8.sp,color=Am.Caption)}
                }''','')
# V9-3b - selo de lupa abre o painel; painel popover dentro do Box do preview (scrim fecha ao tocar fora)
s=rep(s,'''                Box(Modifier.align(Alignment.TopStart).padding(10.dp).clip(RoundedCornerShape(6.dp)).background(Color.Black.copy(alpha=.4f)).padding(horizontal=8.dp,vertical=4.dp)){Row(verticalAlignment=Alignment.CenterVertically){MagnifierIcon(Color.White,Modifier.size(13.dp));Spacer(Modifier.width(4.dp));Text("${(previewFit*100).roundToInt()}%",color=Color.White,fontSize=11.sp)}}
                }''','''                Box(Modifier.align(Alignment.TopStart).padding(10.dp).clip(RoundedCornerShape(6.dp)).background(Color.Black.copy(alpha=.4f)).padding(horizontal=8.dp,vertical=4.dp).clickable{previewMenu=true}){Row(verticalAlignment=Alignment.CenterVertically){MagnifierIcon(Color.White,Modifier.size(13.dp));Spacer(Modifier.width(4.dp));Text("${(previewFit*100).roundToInt()}%",color=Color.White,fontSize=11.sp)}}
                if(previewMenu){
                    Box(Modifier.fillMaxSize().clickable{previewMenu=false}){}
                    Column(Modifier.align(Alignment.TopEnd).padding(10.dp).width(180.dp).clip(RoundedCornerShape(8.dp)).background(Am.Panel).padding(10.dp),verticalArrangement=Arrangement.spacedBy(8.dp)){
                        Row(Modifier.fillMaxWidth().clickable{grid=!grid}.padding(vertical=4.dp),verticalAlignment=Alignment.CenterVertically){GridIcon(if(grid)Am.Accent else Am.OnDark,Modifier.size(20.dp));Spacer(Modifier.width(8.dp));Text("Grade",fontSize=13.sp,color=Am.OnDark)}
                        Row(Modifier.fillMaxWidth().clickable{command("preview.camera")}.padding(vertical=4.dp),verticalAlignment=Alignment.CenterVertically){Icon(PanelIcons.Camera,"Alternar câmera",Modifier.size(20.dp),tint=Am.OnDark);Spacer(Modifier.width(8.dp));Text("Câmera",fontSize=13.sp,color=Am.OnDark)}
                        Row(Modifier.fillMaxWidth().border(1.dp,Am.Line,RoundedCornerShape(6.dp)).padding(4.dp),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.SpaceEvenly){Box(Modifier.clickable{previewFit=(previewFit+0.25f).coerceAtMost(1f)}.padding(horizontal=10.dp,vertical=2.dp)){Text("+",fontSize=18.sp,color=Am.OnDark)};Text("${(previewFit*100).roundToInt()}%",fontSize=12.sp,color=Am.Caption);Box(Modifier.clickable{previewFit=(previewFit-0.25f).coerceAtLeast(0.5f)}.padding(horizontal=10.dp,vertical=2.dp)){Text("−",fontSize=18.sp,color=Am.OnDark)}}
                        Row(Modifier.fillMaxWidth().clickable{run{frame()}}.padding(vertical=4.dp),verticalAlignment=Alignment.CenterVertically){Icon(PanelIcons.TabRotate,"Atualizar preview",Modifier.size(20.dp),tint=Am.OnDark);Spacer(Modifier.width(8.dp));Text("Atualizar",fontSize=13.sp,color=Am.OnDark)}
                        Row(Modifier.fillMaxWidth().clickable{previewFit=if(previewFit==1f).75f else 1f;previewMenu=false}.padding(vertical=4.dp),verticalAlignment=Alignment.CenterVertically){Icon(ChromeIcons.Fullscreen,"Tela cheia",Modifier.size(20.dp),tint=Am.OnDark);Spacer(Modifier.width(8.dp));Text("Tela cheia",fontSize=13.sp,color=Am.OnDark);Spacer(Modifier.weight(1f));Text("${(previewFit*100).roundToInt()}%",fontSize=12.sp,color=Am.Caption)}
                    }
                }
                }''')
# V9-1c - timeline recebe o relógio de play
s=rep(s,'                onAdd={pane="add"})','                onAdd={pane="add"},playTime=playClock,isPlaying=playing)')
# V9-2a - assinatura da timeline: relógio de play + flag de playing
s=rep(s,'    visible:(String,Boolean)->Unit,timing:(String,Double,Double)->Unit,onAdd:()->Unit','    visible:(String,Boolean)->Unit,timing:(String,Double,Double)->Unit,onAdd:()->Unit,playTime:State<Double>?=null,isPlaying:Boolean=false')
# V9-2b - playhead segue o relógio local durante o play
s=rep(s,'    var scrub by remember(time){mutableStateOf(time)}','''    val shownTime=if(isPlaying)(playTime?.value?:time) else time
    var scrub by remember(shownTime){mutableStateOf(shownTime)}''')
# V9-2c - abertura da timeline: gutter fixo à esquerda + área das trilhas
s=rep(s,'''    Column(modifier.background(Am.TimelineBg)){
        BoxWithConstraints(Modifier.fillMaxWidth().weight(1f)){
            val trackWidth=max(maxWidth.value, (span*56*zoomLevel).toFloat().coerceAtMost(12000f)).dp
            val trackPixels=with(density){trackWidth.toPx()}.coerceAtLeast(1f)
            val x:(Double)->Float={ (it/span).toFloat() }
            Box(Modifier.fillMaxSize()){''','''    Column(modifier.background(Am.TimelineBg)){
        Box(Modifier.fillMaxWidth().weight(1f)){
            Row(Modifier.fillMaxSize()){
                Column(Modifier.width(72.dp).fillMaxHeight().verticalScroll(vertical)){
                    Spacer(Modifier.height(14.dp))
                    layers.asReversed().forEach{l->
                        Box(Modifier.fillMaxWidth().height(42.dp),contentAlignment=Alignment.Center){
                            Row(Modifier.clip(RoundedCornerShape(10.dp)).background(Am.PanelInset).padding(4.dp),verticalAlignment=Alignment.CenterVertically){
                                IconButton(enabled=enabled,onClick={visible(l.getString("id"),!l.optBoolean("visible"))},modifier=Modifier.size(20.dp)){Icon(if(l.optBoolean("visible"))TimelineIcons.Eye else TimelineIcons.EyeOff,"Visibilidade",Modifier.size(17.dp),tint=Am.OnDark)}
                                Box(Modifier.size(8.dp).clip(CircleShape).background(barColor(l.optString("type"))))
                            }
                        }
                    }
                }
                BoxWithConstraints(Modifier.weight(1f).fillMaxHeight()){
                    val trackWidth=max(maxWidth.value, (span*56*zoomLevel).toFloat().coerceAtMost(12000f)).dp
                    val trackPixels=with(density){trackWidth.toPx()}.coerceAtLeast(1f)
                    val x:(Double)->Float={ (it/span).toFloat() }
                    Box(Modifier.fillMaxSize()){''')
# V9-2d - remover a pílula de dentro do clipe (agora vive no gutter)
s=rep(s,'''                                Row(Modifier.align(Alignment.CenterStart).padding(start=4.dp).clip(RoundedCornerShape(10.dp)).background(Am.PanelInset).padding(4.dp),verticalAlignment=Alignment.CenterVertically){
                                    IconButton(enabled=enabled,onClick={visible(id,!l.optBoolean("visible"))},modifier=Modifier.size(20.dp)){Icon(if(l.optBoolean("visible"))TimelineIcons.Eye else TimelineIcons.EyeOff,"Visibilidade",Modifier.size(17.dp),tint=Am.OnDark)}
                                    Box(Modifier.size(8.dp).clip(CircleShape).background(barColor(l.optString("type"))))
                                }
''','')
# V9-2e - fecho da timeline: botão + continua filho direto do Box da área (não da Column rolável)
s=rep(s,'''            }
            Box(Modifier.align(Alignment.BottomEnd).padding(16.dp).size(56.dp).clip(CircleShape).background(Am.Accent).clickable(enabled=enabled,onClick=onAdd),contentAlignment=Alignment.Center){Icon(ChromeIcons.Plus,"Adicionar camada",Modifier.size(26.dp),tint=Color.White)}
        }
    }
}
}''','''            }
                    }
                }
            }
            Box(Modifier.align(Alignment.BottomEnd).padding(16.dp).size(56.dp).clip(CircleShape).background(Am.Accent).clickable(enabled=enabled,onClick=onAdd),contentAlignment=Alignment.Center){Icon(ChromeIcons.Plus,"Adicionar camada",Modifier.size(26.dp),tint=Color.White)}
        }
    }
}''')
# V9-4a - aba Rotação: três controles X/Y/Z no lugar do dial circular
s=rep(s,'        if(tab==1)RotationDial(current,Modifier.weight(1f).height(150.dp),enabled,{v->current=v.coerceIn(limit);livePatch(args(axis to current))},{v->apply(v)})','        if(tab==1)Column(Modifier.weight(1f),verticalArrangement=Arrangement.spacedBy(6.dp)){listOf("rx" to "X","ry" to "Y","rz" to "Z").forEach{(k,label)->RotAxisRow(label,k,props.optDouble(k,0.0),enabled,{axis=k},{v->livePatch(args(k to v))},{v->patch(args(k to v))})}}')
# V9-4b - RotationDial sai; entra RotAxisRow (um eixo por linha, arraste horizontal, ao vivo)
s=rep(s,'''@Composable private fun RotationDial(angle:Double,modifier:Modifier,enabled:Boolean,change:(Double)->Unit,commit:(Double)->Unit){val latest by rememberUpdatedState(angle);val onChange by rememberUpdatedState(change);val onCommit by rememberUpdatedState(commit);Box(modifier.pointerInput(enabled){if(enabled){var total=0.0;var prev=0.0;var start=0.0;val a:(Offset)->Double = { p -> Math.toDegrees(atan2(-(p.y-size.height/2f).toDouble(),(p.x-size.width/2f).toDouble())) };detectDragGestures(onDragStart={start=latest;total=latest;prev=a(it)},onDragEnd={onCommit(total)},onDragCancel={onChange(start);onCommit(start)}){c,_->val n=a(c.position);var d=n-prev;if(d>180)d-=360;if(d< -180)d+=360;prev=n;total+=d;c.consume();onChange(total)}}},contentAlignment=Alignment.Center){Canvas(Modifier.fillMaxSize()){val centre=Offset(size.width/2,size.height/2);val radius=min(size.width,size.height)*.40f;drawCircle(Am.Well,radius,centre,style=Stroke(3.dp.toPx()));drawArc(Am.Accent,0f,-(angle%360).toFloat(),false,centre-Offset(radius,radius),Size(radius*2,radius*2),style=Stroke(3.dp.toPx()));val r=Math.toRadians(angle);val knob=centre+Offset((radius*cos(r)).toFloat(),(-radius*sin(r)).toFloat());drawCircle(Color.Black.copy(alpha=.25f),12.dp.toPx(),knob+Offset(0f,1.dp.toPx()));drawCircle(Am.OnDark,12.dp.toPx(),knob)};Box(Modifier.background(Am.Field,RoundedCornerShape(5.dp)).padding(10.dp)){Text("${num(angle)}°",color=Am.Accent,fontSize=25.sp)}}}''','''/** Linha de ajuste de um eixo de rotação (V9, no lugar do dial circular): arraste horizontal, ao vivo. */
@Composable private fun RotAxisRow(label:String,axisKey:String,base:Double,enabled:Boolean,onPick:()->Unit,live:(Double)->Unit,commit:(Double)->Unit){
    val lim=when(axisKey){"rx","ry"->-360.0..360.0;else->-36000.0..36000.0}
    var cur by remember(axisKey,base){mutableStateOf(base)}
    Row(Modifier.fillMaxWidth().height(48.dp).clip(RoundedCornerShape(5.dp)).background(Am.Well).clickable{onPick()}.padding(horizontal=10.dp),verticalAlignment=Alignment.CenterVertically){
        Text(label,fontSize=16.sp,fontWeight=FontWeight.Bold,color=Am.Accent,modifier=Modifier.width(24.dp))
        Box(Modifier.weight(1f).fillMaxHeight().pointerInput(axisKey,base,enabled){if(enabled)detectDragGestures(onDragEnd={commit(cur)},onDragCancel={cur=base;commit(base)}){change,delta->change.consume();cur=(cur+delta.x*0.5).coerceIn(lim);live(cur)}},contentAlignment=Alignment.Center){Text(num(cur)+"°",color=Am.OnDark,fontSize=18.sp)}
    }
}''')
kt.write_text(s)
# ---- JS: projeção 3D no drawLayer (SÓ em engine-host.html — é o que o app carrega.
# ui/index.html NÃO pode ser tocado: scripts/prepare_assets.py exige que ele seja
# byte-idêntico a original/Ultra-Motion.html e o build falha com 'HTML original
# changed' se ele mudar. A V9 original editava os dois; a correção remove o index.html.) ----
def patch_html(path):
    h=path.read_text()
    assert "proj3" not in h, "V9 já aplicada em "+path.name
    assert "function drawLayer(c,l,tt,W,H,isSel){" in h, "drawLayer não encontrado em "+path.name
    # V9-J1 - helper de projeção 3D antes do drawLayer
    h=rep(h,'const U=W=>W*.135/40;\nfunction drawLayer(c,l,tt,W,H,isSel){','''const U=W=>W*.135/40;
/* V9: projecao 3D da camada - RX/RY/Z com perspectiva (antes so RZ 2D + escala).
   Ordem: RX, depois RY, depois RZ (matriz Rz.Ry.Rx). Checado contra o frame
   01_35s do original (RX 62.2 / RY 64.8 / RZ 9.0 = elipse larga e baixa):
   esta ordem produz 228x131 (larga e baixa, como o original); a ordem
   inversa (Rx.Ry.Rz, convencao three.js/G3) produziria 99x241 (alta e
   estreita) e foi descartada. Canvas (x direita, y baixo, z em direcao
   ao observador). f=W (focal ~ largura do canvas);
   Zpx=l.z*W*0.05 (z>0 perto/maior, z<0 longe/menor). */
function proj3(l,W){
  const s=l.scale||1,sk=l.skew||0,rx=(l.rx||0)*Math.PI/180,ry=(l.ry||0)*Math.PI/180,rz=l.rot||0;
  const cx=Math.cos(rx),sx=Math.sin(rx),cy=Math.cos(ry),sy=Math.sin(ry),cz=Math.cos(rz),sz=Math.sin(rz);
  const f=W,zp=(l.z||0)*W*0.05;
  return function(px,py){
    let x=s*px+sk*s*py,y=s*py,z=0;
    let y1=y*cx-z*sx,z1=y*sx+z*cx;
    let x2=x*cy+z1*sy,z2=-x*sy+z1*cy;
    let x3=x2*cz-y1*sz,y3=x2*sz+y1*cz;
    let d=f-(z2+zp);if(d<0.05*f)d=0.05*f;let k=f/d;if(k>8)k=8;
    return [x3*k,y3*k];
  };
}
function drawLayer(c,l,tt,W,H,isSel){''')
    # V9-J2 - drawLayer usa a afim projetada no lugar de translate/rotate/scale
    h=rep(h,'''  const u=U(W);c.save();c.globalAlpha=l.alpha;const cxp=l.x*W,cyp=l.y*H;
  c.translate(cxp,cyp);c.rotate(l.rot||0);if(l.skew)c.transform(1,0,l.skew,1,0,0);c.scale(l.scale,l.scale);''','''  const u=U(W);c.save();c.globalAlpha=l.alpha;const cxp=l.x*W,cyp=l.y*H;
  const P=proj3(l,W),p1=P(1,0),p2=P(0,1);c.setTransform(p1[0],p1[1],p2[0],p2[1],cxp,cyp);''')
    # V9-J3 - _bb ganha os cantos projetados (alças e hit-test acompanham o 3D)
    h=rep(h,"  if(bb)l._bb={x:cxp,y:cyp,rot:l.rot||0,s:l.scale,b:bb};","  if(bb){const q=[[bb[0],bb[1]],[bb[0]+bb[2],bb[1]],[bb[0]+bb[2],bb[1]+bb[3]],[bb[0],bb[1]+bb[3]]].map(p=>{const r=P(p[0],p[1]);return [cxp+r[0],cyp+r[1]]});l._bb={x:cxp,y:cyp,rot:l.rot||0,s:l.scale,b:bb,pts:q}}")
    # V9-J4 - alças de seleção seguem os cantos projetados
    h=rep(h,"function drawHandles(c,l,W){const pts=handlePts(l).map(p=>toCv(l,...p));c.save();c.strokeStyle='#ffffffaa';c.lineWidth=Math.max(1.5,W/700);c.beginPath();[0,2,4,6].forEach((i,k)=>k?c.lineTo(...pts[i]):c.moveTo(...pts[i]));c.closePath();c.stroke();","function drawHandles(c,l,W){const B=l._bb;let pts;if(B.pts){const q=B.pts,mid=(a,b)=>[(a[0]+b[0])/2,(a[1]+b[1])/2];pts=[q[0],mid(q[0],q[1]),q[1],mid(q[1],q[2]),q[2],mid(q[2],q[3]),q[3],mid(q[3],q[0])]}else pts=handlePts(l).map(p=>toCv(l,...p));c.save();c.strokeStyle='#ffffffaa';c.lineWidth=Math.max(1.5,W/700);c.beginPath();[0,2,4,6].forEach((i,k)=>k?c.lineTo(...pts[i]):c.moveTo(...pts[i]));c.closePath();c.stroke();")
    # V9-J5 - hit-test por ponto-em-quadrilátero quando há cantos projetados
    h=rep(h,'''function hit(nx,ny){const W=cv.width,H=cv.height,p=proj();
  for(let i=p.layers.length-1;i>=0;i--){const l=p.layers[i];if(!l._bb)continue;const b=l._bb,dx=nx*W-b.x,dy=ny*H-b.y,co=Math.cos(-b.rot),si=Math.sin(-b.rot);
    const x=(dx*co-dy*si)/b.s,y=(dx*si+dy*co)/b.s;if(x>=b.b[0]&&x<=b.b[0]+b.b[2]&&y>=b.b[1]&&y<=b.b[1]+b.b[3])return l}return null}''','''function hit(nx,ny){const W=cv.width,H=cv.height,p=proj();
  for(let i=p.layers.length-1;i>=0;i--){const l=p.layers[i];if(!l._bb)continue;const b=l._bb;
    if(b.pts){const px=nx*W,py=ny*H;let s0=0,ok=true;for(let k=0;k<4;k++){const a=b.pts[k],d=b.pts[(k+1)%4],cr=(d[0]-a[0])*(py-a[1])-(d[1]-a[1])*(px-a[0]);if(k===0)s0=cr;else if(cr*s0<0){ok=false;break}}if(ok)return l;continue}
    const dx=nx*W-b.x,dy=ny*H-b.y,co=Math.cos(-b.rot),si=Math.sin(-b.rot);
    const x=(dx*co-dy*si)/b.s,y=(dx*si+dy*co)/b.s;if(x>=b.b[0]&&x<=b.b[0]+b.b[2]&&y>=b.b[1]&&y<=b.b[1]+b.b[3])return l}return null}''')
    path.write_text(h)
# CORREÇÃO (07/12/2026): só engine-host.html é corrigido. index.html NÃO é tocado:
# scripts/prepare_assets.py compara ui/index.html com original/Ultra-Motion.html e
# o build falha com 'HTML original changed' se ele mudar; e o app carrega
# engine-host.html (MainActivity HOME), não o index.html.
patch_html(eh)
# ---- JS: caminho de efeitos GPU reescala os cantos projetados junto com o _bb ----
b=br.read_text()
assert "pts:a._bb.pts" not in b, "V9 já aplicada em genesys-bridge.js"
b=rep(b,"if(a._bb){let rx=W/src.width,ry=H/src.height;l._bb={...a._bb,x:a._bb.x*rx,y:a._bb.y*ry,b:a._bb.b.map((v,i)=>v*(i%2?ry:rx))};if(isSel)drawHandles(c,l,W)}","if(a._bb){let rx=W/src.width,ry=H/src.height;l._bb={...a._bb,x:a._bb.x*rx,y:a._bb.y*ry,b:a._bb.b.map((v,i)=>v*(i%2?ry:rx)),pts:a._bb.pts?a._bb.pts.map(p=>[p[0]*rx,p[1]*ry]):undefined};if(isSel)drawHandles(c,l,W)}")
br.write_text(b)
print("Genesys V9 overlay applied")
