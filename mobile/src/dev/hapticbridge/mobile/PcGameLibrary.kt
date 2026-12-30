package dev.hapticbridge.mobile

import android.content.Context
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.blur
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import kotlin.math.roundToInt

/** Connection-scoped gallery. Placeholder artwork is not cached game data. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
internal fun PcGameLibraryContent(
    context: Context, connect: (() -> Unit)?, stream: ((String) -> Boolean)?,
    allowLaunch: Boolean = true, remapStream: ((String) -> Boolean)? = null,
    fixedGameId: String? = null, connectionVisible: Boolean = true
) {
    var epoch by remember { mutableStateOf(RemoteGameHaptics.epoch()) }
    var connected by remember { mutableStateOf(RemoteGameHaptics.connected()) }
    var profiling by remember { mutableStateOf(RemoteGameHaptics.profiling()) }
    var maintenance by remember { mutableStateOf(RemoteGameHaptics.maintenance()) }
    var ready by remember { mutableStateOf(RemoteGameHaptics.ready()) }
    var catalog by remember { mutableStateOf(RemoteGameHaptics.catalog()) }
    var received by remember { mutableStateOf(RemoteGameHaptics.catalogReceived()) }
    var truncated by remember { mutableStateOf(RemoteGameHaptics.truncated()) }
    var selectedId by remember { mutableStateOf<String?>(fixedGameId) }
    var recentId by remember { mutableStateOf<String?>(null) }
    var query by remember { mutableStateOf("") }
    var maxVisible by remember { mutableIntStateOf(12) }
    var revealGallery by remember { mutableStateOf(false) }
    val galleryTop = remember { BringIntoViewRequester() }
    var optedIn by remember { mutableStateOf(RemoteGameHaptics.optIn(context)) }
    var result by remember { mutableStateOf("") }
    val strengths = remember { mutableStateMapOf<String, Float>() }
    val modes = remember { mutableStateMapOf<String, Boolean>() }
    val focus = LocalFocusManager.current
    LaunchedEffect(Unit) {
        while (true) {
            val now = RemoteGameHaptics.connected()
            val nextEpoch = RemoteGameHaptics.epoch()
            ready = RemoteGameHaptics.ready()
            profiling = RemoteGameHaptics.profiling()
            maintenance = RemoteGameHaptics.maintenance()
            if (!now || nextEpoch != epoch) {
                selectedId = null; recentId = null; query = ""; maxVisible = 12
                strengths.clear(); modes.clear(); result = ""; revealGallery=false
            }
            epoch = nextEpoch
            connected = now
            catalog = RemoteGameHaptics.catalog()
            received = RemoteGameHaptics.catalogReceived()
            truncated = RemoteGameHaptics.truncated()
            if (received && selectedId != null && catalog.none { it.id == selectedId }) {
                selectedId = null
                result = "This game is no longer shared. Check Windows approvals."
            }
            if (recentId != null && catalog.none { it.id == recentId }) recentId = null
            (strengths.keys + modes.keys).filter { id -> catalog.none { it.id == id } }.forEach {
                strengths.remove(it); modes.remove(it)
            }
            delay(350)
        }
    }
    fun select(entry: RemoteGameHaptics.Entry) {
        focus.clearFocus()
        selectedId=entry.id; recentId=entry.id; result=""; revealGallery=false
    }
    fun returnToGallery() {
        selectedId=null; result=""; revealGallery=true
    }
    val selected = catalog.firstOrNull { it.id == (fixedGameId ?: selectedId) }
    BackHandler(enabled = selected != null && fixedGameId == null) { returnToGallery() }
    if (profiling || maintenance) {
        Heading("PC games")
        Surface(shape=RoundedCornerShape(16.dp),color=MaterialTheme.colorScheme.surfaceContainer) {
            Column(Modifier.fillMaxWidth().padding(18.dp),verticalArrangement=Arrangement.spacedBy(10.dp)) {
                Text(L(if (profiling) "Adaptive profiling in progress" else "Game adapter setup in progress"),style=MaterialTheme.typography.titleMedium,
                    modifier=Modifier.semantics { liveRegion=LiveRegionMode.Polite })
                LinearProgressIndicator(Modifier.fillMaxWidth())
                Hint(if (profiling) WirelessReceiver.PROFILING_WAIT else RemoteGameHaptics.ADAPTER_WAIT)
            }
        }
        return
    }
    if (!connected || !connectionVisible || !RemoteGameHaptics.connected()) {
        LockedGameGallery(connect)
        return
    }
    if (!ready || !RemoteGameHaptics.ready() || RemoteGameHaptics.epoch()!=epoch) {
        Heading("PC games")
        FeatureStatus("PC connection", "Connected", true)
        FeatureStatus("Game controls", "Not enabled", false)
        Toggle("Request PC game controls", optedIn) {
            optedIn=it; RemoteGameHaptics.setOptIn(context,it)
        }
        Hint("Reconnect after enabling, then approve games on Windows. Controller-only play needs no approval.")
        return
    }
    if (!received || !RemoteGameHaptics.catalogReceived()) {
        Heading("PC games")
        LoadingGameGallery()
        return
    }
    if (selected != null) {
        val game=selected
        val hostStrength = game.currentStrength.takeIf { it in 0..100 }
        val hostMode = game.currentMode.takeIf { it in 0..3 }
        val draftStrength = strengths[game.id] ?: hostStrength?.let { it/100f }
        val draftSpatial = modes[game.id] ?: when(hostMode) {0 -> false; 1 -> true; else -> null}
        val edited = (strengths.containsKey(game.id) && draftStrength?.let { (it*100).roundToInt() }!=hostStrength) ||
            (modes.containsKey(game.id) && (if(draftSpatial==true) 1 else 0)!=hostMode)
        val canApply = ready && draftStrength!=null && draftSpatial!=null && edited
        val detailTop = remember(game.id) { BringIntoViewRequester() }
        LaunchedEffect(game.id) {
            // A card near the bottom of a long library must not open its
            // detail with the old, deeply scrolled viewport.
            withFrameNanos { }
            detailTop.bringIntoView()
        }
        EnterPanel(game.id) {
        Surface(shape=RoundedCornerShape(18.dp),color=MaterialTheme.colorScheme.surfaceContainer) {
            Column(Modifier.fillMaxWidth().padding(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp)) {
                Column(Modifier.fillMaxWidth().bringIntoViewRequester(detailTop)) {
                    if(fixedGameId==null) TextButton(onClick={returnToGallery()}) {Text(L("‹ All PC games"))}
                    Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(12.dp)) {
                        GameCover(game.title,Modifier.size(76.dp))
                        Column(Modifier.weight(1f)) {
                            Text(game.title,style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.SemiBold)
                            Hint(game.status.ifBlank { "Approved on PC" })
                        }
                    }
                }
                if (allowLaunch) {
                    FeatureStatus("PC launch",if(game.launchEnabled) "Allowed" else "Unavailable",game.launchEnabled)
                    val playButton: @Composable (Modifier) -> Unit = { modifier ->
                        Button(enabled=game.launchEnabled&&ready,modifier=modifier,onClick={
                            result=if(RemoteGameHaptics.launch(game.id)) "Launch requested. Check the PC." else "Could not queue this launch."
                        }) { Text(L("Play on PC")) }
                    }
                    val streamButton: @Composable (Modifier) -> Unit = { modifier ->
                        if(stream!=null) OutlinedButton(enabled=game.launchEnabled&&ready,modifier=modifier,onClick={
                            result=if(stream(game.id)) "Opening Remote play…" else "Connect to the approved PC and retry."
                        }) {Text(L("Remote play"))}
                    }
                    BoxWithConstraints {
                        if(stream!=null && maxWidth>=300.dp && LocalConfiguration.current.fontScale<=1.25f) {
                            Row(horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                                playButton(Modifier.weight(1f)); streamButton(Modifier.weight(1f))
                            }
                        } else Column(verticalArrangement=Arrangement.spacedBy(8.dp)) {
                            playButton(Modifier.fillMaxWidth()); streamButton(Modifier.fillMaxWidth())
                        }
                    }
                    if(remapStream!=null) TextButton(enabled=game.launchEnabled&&ready,onClick={
                        result=if(remapStream(game.id)) "Choose the linked streaming app." else "Connect to the approved PC and retry."
                    }) {Text(L("Link streaming app"))}
                    if(remapStream!=null) Hint("First time: link the game’s Apollo entry. Later, Remote play opens it directly.")
                }
                HorizontalDivider()
                Heading("PC game haptics")
                Hint("Windows audio processing, not phone controller output.")
                FeatureStatus("Saved PC mode",hostMode?.let(::pcModeName) ?: "Unknown",hostMode!=null)
                Hint("The Windows host reports saved settings here, not the active processing path.")
                if(hostStrength!=null) FeatureStatus("Saved spatial strength","${hostStrength}%",true)
                else Hint("PC has not reported strength.")
                if(hostMode==2||hostMode==3) Hint("Applying here switches the PC to wireless spatial or turns spatial off.")
                for((enabled,label) in listOf(false to "Native / standard (spatial off)",true to "Wireless spatial (experimental)")) {
                    Row(Modifier.fillMaxWidth().heightIn(min=48.dp).selectable(selected=draftSpatial==enabled,
                        role=Role.RadioButton,onClick={modes[game.id]=enabled}),verticalAlignment=Alignment.CenterVertically) {
                        RadioButton(draftSpatial==enabled,null)
                        Text(L(label),Modifier.weight(1f))
                    }
                }
                val value=draftStrength ?: .35f
                Text(if(draftStrength==null) L("Spatial strength — not selected") else L("Spatial strength · {0}%").replace("{0}",(value*100).roundToInt().toString()))
                Slider(value,{strengths[game.id]=it},valueRange=0f..1f,enabled=draftSpatial==true,
                    modifier=Modifier.semantics{contentDescription="PC spatial strength"})
                if(draftStrength==null) TextButton(onClick={strengths[game.id]=.35f}) { Text(L("Select 35%")) }
                if(draftSpatial==false) Hint("Not used while spatial haptics are off.")
                if(edited) OutlinedButton(onClick={strengths.remove(game.id);modes.remove(game.id);result=""},modifier=Modifier.fillMaxWidth()) {
                    Text(L("Discard changes"))
                }
                Button(enabled=canApply,modifier=Modifier.fillMaxWidth(),onClick={
                    val level=draftStrength ?: return@Button
                    val spatial=draftSpatial ?: return@Button
                    result=if(RemoteGameHaptics.apply(game.id,(level*100).roundToInt(),spatial))
                        "Settings requested. Check PC-reported values." else "Could not queue this update."
                }) {Text(L("Apply on PC"))}
                Hint("Game-engine adaptive profiling and profile management are on Windows. Stereo fallback needs no game profile.")
                if(result.isNotEmpty()) Text(L(result),Modifier.semantics{liveRegion=LiveRegionMode.Polite},color=MaterialTheme.colorScheme.primary)
            }
        }
        }
        return
    }
    if(fixedGameId!=null){
        Heading("Game no longer approved")
        Hint("Reconnect or approve the game on Windows. No settings request has been sent.")
        return
    }
    Box(Modifier.bringIntoViewRequester(galleryTop)) { Heading("PC games") }
    LaunchedEffect(revealGallery) {
        if (revealGallery) {
            withFrameNanos { }
            galleryTop.bringIntoView()
            revealGallery=false
        }
    }
    if(result.isNotEmpty()) Text(L(result),Modifier.semantics{liveRegion=LiveRegionMode.Polite})
    if(truncated) Hint("Only part of the approved library fits this connection. Manage approvals on Windows.")
    if(catalog.isEmpty()) {
        Surface(shape=RoundedCornerShape(14.dp),color=MaterialTheme.colorScheme.surfaceContainer) {
            Column(Modifier.fillMaxWidth().padding(16.dp),verticalArrangement=Arrangement.spacedBy(8.dp)) {
                Text(L("No approved games"),style=MaterialTheme.typography.titleMedium)
                Hint("Open Game library on Windows and approve this phone for the games you want to use.")
            }
        }
        return
    }
    val recent=catalog.firstOrNull{it.id==recentId}
    if(recent!=null) {
        Hint("Recently selected")
        Surface(onClick={select(recent)},shape=RoundedCornerShape(14.dp),color=MaterialTheme.colorScheme.surfaceContainer) {
            Row(Modifier.fillMaxWidth().padding(12.dp),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(12.dp)) {
                GameCover(recent.title,Modifier.size(44.dp))
                Column(Modifier.weight(1f)) {
                    Text(recent.title,maxLines=2,overflow=TextOverflow.Ellipsis)
                    Hint(recent.status)
                }
                Glyph(Mark.Next,MaterialTheme.colorScheme.primary)
            }
        }
    }
    OutlinedTextField(query,{query=it;maxVisible=12},Modifier.fillMaxWidth(),label={Text(L("Search PC games"))},singleLine=true)
    val shown=catalog.filter{it.title.contains(query.trim(),ignoreCase=true)}
    if(shown.isEmpty()) Hint("No matching games.")
    val columns=if(LocalConfiguration.current.screenWidthDp<330 || LocalConfiguration.current.fontScale>1.4f) 1 else 2
    for(row in shown.take(maxVisible).chunked(columns)) Row(horizontalArrangement=Arrangement.spacedBy(10.dp)) {
        for(game in row) key(game.id) {
            Surface(onClick={select(game)},modifier=Modifier.weight(1f),
                shape=RoundedCornerShape(15.dp),color=MaterialTheme.colorScheme.surfaceContainer) {
                Column {
                    GameCover(game.title,Modifier.fillMaxWidth().height(86.dp))
                    Column(Modifier.padding(12.dp),verticalArrangement=Arrangement.spacedBy(4.dp)) {
                        Text(game.title,style=MaterialTheme.typography.titleSmall,maxLines=2,overflow=TextOverflow.Ellipsis)
                        Text(L(game.status),style=MaterialTheme.typography.bodySmall,maxLines=2,overflow=TextOverflow.Ellipsis,
                            color=MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            }
        }
        repeat(columns-row.size){Spacer(Modifier.weight(1f))}
    }
    if(shown.size>maxVisible) OutlinedButton(onClick={maxVisible+=12},modifier=Modifier.fillMaxWidth()) { Text(L("Show more")) }
}

@Composable
internal fun FeatureStatus(feature: String, status: String, confirmed: Boolean) {
    Row(Modifier.fillMaxWidth().padding(vertical=2.dp), verticalAlignment=Alignment.CenterVertically,
        horizontalArrangement=Arrangement.spacedBy(8.dp)) {
        Text(if(confirmed) "✓" else "–",style=MaterialTheme.typography.titleMedium,
            modifier=Modifier.clearAndSetSemantics{})
        Text(L(feature),Modifier.weight(1f),style=MaterialTheme.typography.bodyMedium)
        Text(L(status),Modifier.weight(1f),style=MaterialTheme.typography.labelMedium,
            textAlign=TextAlign.End,color=MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

private fun pcModeName(mode:Int)=when(mode){
    0->"Native / standard"
    1->"Wireless spatial"
    2->"Local spatial"
    3->"Legacy spatial V1"
    else->"Unknown"
}

@Composable
private fun GameCover(title:String,modifier:Modifier) {
    val palette=listOf(Color(0xff215a69),Color(0xff514680),Color(0xff924b46),Color(0xff245c52),Color(0xff3c527e))
    val color=palette[title.fold(0){n,c->(n*31+c.code)%palette.size}]
    Box(modifier.clip(RoundedCornerShape(10.dp)).background(Brush.linearGradient(listOf(color,color.copy(alpha=.74f))),
        RoundedCornerShape(10.dp)),contentAlignment=Alignment.Center) {
        Canvas(Modifier.matchParentSize()) {
            val center=Offset(size.width*.82f,size.height*.50f)
            repeat(4){ring ->
                drawCircle(Color.White.copy(alpha=.19f),radius=size.height*(.32f+ring*.18f),
                    center=center,style=Stroke(width=1.25.dp.toPx()))
            }
        }
        Text(title.firstOrNull()?.uppercase() ?: "?",style=MaterialTheme.typography.headlineMedium,color=Color.White,
            fontWeight=FontWeight.SemiBold,modifier=Modifier.clearAndSetSemantics{})
    }
}

/** The negotiated protocol is ready, but an authenticated catalog has not arrived yet. */
@Composable
private fun LoadingGameGallery() {
    Surface(shape = RoundedCornerShape(15.dp), color = MaterialTheme.colorScheme.surfaceContainer) {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 2.dp)
                Column {
                    Text(L("Loading approved games…"), style = MaterialTheme.typography.titleMedium,
                        modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
                    Hint("Waiting for the PC game library.")
                }
            }
            // Static art, not previous-session data or continuous shimmer.
            repeat(2) {
                Row(Modifier.clearAndSetSemantics {}, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    repeat(2) {
                        Box(Modifier.weight(1f).height(64.dp)
                            .background(MaterialTheme.colorScheme.outlineVariant.copy(alpha = .45f), RoundedCornerShape(10.dp)))
                    }
                }
            }
        }
    }
}

/** No cached titles, profile data, or interactive controls in the locked backdrop. */
@Composable
private fun LockedGameGallery(connect:(()->Unit)?) {
    Heading("PC games")
    Box(Modifier.fillMaxWidth().height(248.dp)) {
        Column(Modifier.fillMaxSize().alpha(.48f).blur(10.dp).clearAndSetSemantics{},verticalArrangement=Arrangement.spacedBy(10.dp)) {
            repeat(2){ y ->
                Row(Modifier.weight(1f),horizontalArrangement=Arrangement.spacedBy(10.dp)) {
                    repeat(2){ x ->
                        val tint=listOf(Color(0xff285b59),Color(0xff4c456e),Color(0xff655248),Color(0xff344d72))[y*2+x]
                        // Soft placeholder also on pre-Android 12, where platform blur is unavailable.
                        Box(Modifier.weight(1f).fillMaxHeight().background(
                            Brush.radialGradient(listOf(tint,tint.copy(alpha=.25f))),
                            RoundedCornerShape(15.dp)))
                    }
                }
            }
        }
        Surface(Modifier.align(Alignment.Center).padding(18.dp),shape=RoundedCornerShape(18.dp),
            color=MaterialTheme.colorScheme.surfaceContainer.copy(alpha=.96f)) {
            Column(Modifier.padding(18.dp),horizontalAlignment=Alignment.CenterHorizontally,
                verticalArrangement=Arrangement.spacedBy(8.dp)) {
                Glyph(Mark.Lock,MaterialTheme.colorScheme.primary)
                Text(L(if(connect!=null) "Connect to your PC" else "PC connection required"),
                    style=MaterialTheme.typography.titleMedium,fontWeight=FontWeight.SemiBold)
                Text(L("Unlock approved games and PC settings."),style=MaterialTheme.typography.bodySmall)
                if(connect!=null) Button(onClick=connect,modifier=Modifier.fillMaxWidth()) {Text(L("Connect"))}
            }
        }
    }
}
