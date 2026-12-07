from pathlib import Path
import sys
root=Path(sys.argv[1])
kt=root/"android/app/src/main/kotlin/app/genesys/migration/NativeWorkspace.kt"
def rep(s,a,b):
    assert s.count(a)==1, (a[:100],s.count(a))
    return s.replace(a,b,1)
def line(s,prefix,new):
    rows=[r for r in s.splitlines() if r.lstrip().startswith(prefix)]
    assert len(rows)==1,(prefix,len(rows))
    return rep(s,rows[0],new)
s=kt.read_text()
# S4 - trilho do preview: glifos de texto soltos -> icones com descricao
s=rep(s,'IconButton(onClick={grid=!grid}){Text("#",color=if(grid)Am.Accent else Am.OnDark,fontSize=20.sp)}','IconButton(onClick={grid=!grid}){GridIcon(if(grid)Am.Accent else Am.OnDark,Modifier.size(20.dp))}')
s=rep(s,'IconButton(onClick={previewFit=if(previewFit==1f).75f else 1f}){Text(if(previewFit==1f)"75%" else "100%",fontSize=10.sp,color=Am.OnDark)}','Column(horizontalAlignment=Alignment.CenterHorizontally){IconButton(onClick={previewFit=if(previewFit==1f).75f else 1f}){Icon(ChromeIcons.Fullscreen,"Ajustar zoom do preview",Modifier.size(20.dp),tint=Am.OnDark)};Text(if(previewFit==1f)"75%" else "100%",fontSize=9.sp,color=Am.Caption)}')
s=rep(s,'IconButton(enabled=!busy,onClick={run{frame()}}){Text("↻",fontSize=22.sp,color=Am.OnDark)}','IconButton(enabled=!busy,onClick={run{frame()}}){Icon(PanelIcons.TabRotate,"Atualizar preview",Modifier.size(22.dp),tint=Am.OnDark)}')
# S7 - cabecalho do painel: titulo = aba ativa, 15sp SemiBold
s=rep(s,'else->"Adicionar"},color=Am.OnDark,modifier=Modifier.weight(1f))}','"add"->listOf("Forma","Mídia","Áudio","Objetos","Modelo 3D","Pincel livre")[addTab];else->"Adicionar"},color=Am.OnDark,fontSize=15.sp,fontWeight=FontWeight.SemiBold,modifier=Modifier.weight(1f))}')
# S7 - rotulos das abas Adicionar em Bold quando ativas
s=rep(s,'Text(l,fontSize=9.sp,maxLines=1,color=if(i==addTab)Am.Accent else Am.Caption)','Text(l,fontSize=9.sp,fontWeight=if(i==addTab)FontWeight.Bold else FontWeight.Normal,maxLines=1,color=if(i==addTab)Am.Accent else Am.Caption)')
# S3 - linha "Texto" solta -> Tile, como o resto do painel
s=rep(s,'Row(Modifier.fillMaxWidth().clickable(enabled=!busy){addText=true}.padding(vertical=6.dp),verticalAlignment=Alignment.CenterVertically){Icon(ChromeIcons.TextTool,null,Modifier.size(20.dp),tint=Am.Accent);Spacer(Modifier.width(8.dp));Text("Texto",color=Am.Accent,fontSize=14.sp)}','Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(4.dp)){Tile(ChromeIcons.TextTool,"Texto",Modifier.weight(1f),!busy){addText=true}}')
# S1/S2/S3 - painel Adicionar: botoes Material e lista de texto -> grade de Tiles
s=rep(s,'''                            1->Button(onClick={pick("media")},enabled=!busy,modifier=Modifier.fillMaxWidth()){Text("Importar imagem ou vídeo")}
                            2->Button(onClick={pick("audio")},enabled=!busy,modifier=Modifier.fillMaxWidth()){Text("Importar áudio")}
                            3->Column{listOf("Grupo" to "group","Objeto nulo" to "null","Câmera" to "cam").forEach{(label,type)->TextButton(enabled=!busy,onClick={command("layers.addObject",args("type" to type)){pane="tools"}}){Text(label)}}}
                            4->Column{Button(enabled=!busy,onClick={command("layers.addCube"){pane="tools"}}){Text("Cubo 3D")};TextButton(enabled=!busy,onClick={pick("model")}){Text("Importar GLB / OBJ / PMX")}}
                            5->Button(enabled=!busy&&!playing,onClick={pane="draw";drawPoints=emptyList()}){Text("Desenhar no preview")}''','''                            1->Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(4.dp)){Tile(ChromeIcons.MediaTab,"Importar imagem ou vídeo",Modifier.weight(1f),!busy){pick("media")}}
                            2->Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(4.dp)){Tile(ChromeIcons.AudioTab,"Importar áudio",Modifier.weight(1f),!busy){pick("audio")}}
                            3->Column(verticalArrangement=Arrangement.spacedBy(4.dp)){
                                Row(horizontalArrangement=Arrangement.spacedBy(4.dp)){
                                    Tile(PanelIcons.Camera,"Câmera",Modifier.weight(1f),!busy){command("layers.addObject",args("type" to "cam")){pane="tools"}}
                                    Tile(ChromeIcons.NullObject,"Objeto nulo",Modifier.weight(1f),!busy){command("layers.addObject",args("type" to "null")){pane="tools"}}
                                    Tile(HomeIcons.Folder,"Grupo",Modifier.weight(1f),!busy){command("layers.addObject",args("type" to "group")){pane="tools"}}
                                }
                                Text("Objetos de controle — não aparecem no vídeo. Use para agrupar e parentear camadas.",color=Am.Caption,fontSize=11.sp,lineHeight=14.sp)
                            }
                            4->Row(horizontalArrangement=Arrangement.spacedBy(4.dp)){
                                Tile(ChromeIcons.Model3d,"Cubo 3D",Modifier.weight(1f),!busy){command("layers.addCube"){pane="tools"}}
                                Tile(HomeIcons.Upload,"Importar modelo",Modifier.weight(1f),!busy){pick("model")}
                            }
                            5->Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(4.dp)){Tile(ChromeIcons.Freehand,"Desenhar no preview",Modifier.weight(1f),!busy&&!playing){pane="draw";drawPoints=emptyList()}}''')
# S4 - GridIcon desenhado em Canvas (nao existe icone de grade nos icon sets portados)
s=rep(s,'@Composable private fun Tile(i:ImageVector,label:String,modifier:Modifier=Modifier,enabled:Boolean=true,click:()->Unit){Column(modifier.height(72.dp).clip(RoundedCornerShape(5.dp)).background(Am.Button).clickable(enabled=enabled,onClick=click).padding(4.dp),horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.Center){Icon(i,null,Modifier.size(24.dp),tint=Am.OnDark);Spacer(Modifier.height(4.dp));Text(label,fontSize=11.sp,lineHeight=12.sp,maxLines=2,textAlign=TextAlign.Center,color=Am.Caption)}}','''@Composable private fun Tile(i:ImageVector,label:String,modifier:Modifier=Modifier,enabled:Boolean=true,click:()->Unit){Column(modifier.height(72.dp).clip(RoundedCornerShape(5.dp)).background(Am.Button).clickable(enabled=enabled,onClick=click).padding(4.dp),horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.Center){Icon(i,null,Modifier.size(24.dp),tint=Am.OnDark);Spacer(Modifier.height(4.dp));Text(label,fontSize=11.sp,lineHeight=12.sp,maxLines=2,textAlign=TextAlign.Center,color=Am.Caption)}}
/** Ícone de grade 3×3 desenhado em Canvas: não existe ícone de grade nos icon sets portados do AbsentMotion. */
@Composable private fun GridIcon(tint:Color,modifier:Modifier=Modifier){Canvas(modifier){val s=size.width/3f;for(i in 1..2){drawLine(tint,Offset(s*i,0f),Offset(s*i,size.height),1.5.dp.toPx());drawLine(tint,Offset(0f,s*i),Offset(size.width,s*i),1.5.dp.toPx())}}}''')
# S6 - cor da trilha por tipo (camera rosa #C32F5B, como no AbsentMotion Timeline.kt:2481)
s=rep(s,'    val snap:(Double)->Double={ (it*fps).roundToInt().toDouble()/fps }','''    /** Cor da trilha por tipo, como no AbsentMotion (Timeline.kt:2481): câmera rosa, texto amarelo, áudio roxo, resto verde. */
    val barColor:(String)->Color={ when(it){"text"->Am.TextBar;"audio"->Am.AudioBar;"cam"->Color(0xFFC32F5B);else->Am.LayerBar} }
    val snap:(Double)->Double={ (it*fps).roundToInt().toDouble()/fps }''')
# S8 - contador da timeline: "0 cam." -> "Sem camadas" quando vazia
s=rep(s,'Text(layers.size.toString()+" cam.",color=Am.Caption,fontSize=10.sp,modifier=Modifier.padding(end=8.dp))','Text(if(layers.isEmpty())"Sem camadas" else layers.size.toString()+" cam.",color=Am.Caption,fontSize=10.sp,modifier=Modifier.padding(end=8.dp))')
# S5/S7 - cabecalho "Camadas" 11sp SemiBold; estado vazio da coluna vira espacador
s=rep(s,'Box(Modifier.height(28.dp).fillMaxWidth(),contentAlignment=Alignment.Center){Text("Camadas",fontSize=10.sp,color=Am.Caption)}','Box(Modifier.height(28.dp).fillMaxWidth(),contentAlignment=Alignment.Center){Text("Camadas",fontSize=11.sp,fontWeight=FontWeight.SemiBold,color=Am.Caption)}')
s=rep(s,'if(layers.isEmpty())Box(Modifier.height(44.dp).fillMaxWidth(),contentAlignment=Alignment.Center){Text("Sem camadas",fontSize=9.sp,color=Am.Caption)}','if(layers.isEmpty())Spacer(Modifier.height(88.dp).fillMaxWidth())')
# S6 - ponto colorido antes do nome da camada na coluna de nomes
s=rep(s,'Text(l.optString("name"),color=Am.OnDark,fontSize=10.sp,maxLines=2,overflow=TextOverflow.Ellipsis,modifier=Modifier.weight(1f).clickable(enabled=enabled){select(id)})','''Box(Modifier.size(8.dp).clip(CircleShape).background(barColor(l.optString("type"))))
                            Spacer(Modifier.width(6.dp))
                            Text(l.optString("name"),color=Am.OnDark,fontSize=10.sp,maxLines=2,overflow=TextOverflow.Ellipsis,modifier=Modifier.weight(1f).clickable(enabled=enabled){select(id)})''')
# S5 - estado vazio da timeline: bloco desenhado com icone, titulo e instrucao
s=rep(s,'if(layers.isEmpty())Box(Modifier.width(trackWidth).height(44.dp).border(0.5.dp,Am.Line),contentAlignment=Alignment.CenterStart){Text("Toque em + para adicionar uma camada",color=Am.Caption,fontSize=11.sp,modifier=Modifier.padding(8.dp))}','''if(layers.isEmpty())Box(Modifier.width(trackWidth).height(88.dp),contentAlignment=Alignment.Center){
                        Column(horizontalAlignment=Alignment.CenterHorizontally){
                            Box(Modifier.size(40.dp).clip(CircleShape).background(Am.Chosen),contentAlignment=Alignment.Center){Icon(ChromeIcons.Plus,"Adicionar camada",Modifier.size(22.dp),tint=Am.Accent)}
                            Spacer(Modifier.height(8.dp))
                            Text("Nenhuma camada ainda",color=Am.OnDark,fontSize=13.sp,fontWeight=FontWeight.SemiBold)
                            Text("Toque em + para adicionar forma, mídia ou texto",color=Am.Caption,fontSize=11.sp)
                        }
                    }''')
# S6 - barra da trilha usa barColor em vez do when inline
s=rep(s,'.background(when(l.optString("type")){"text"->Am.TextBar;"audio"->Am.AudioBar;else->Am.LayerBar})','.background(barColor(l.optString("type")))')
kt.write_text(s)
print("Genesys V7 UI overlay applied")
