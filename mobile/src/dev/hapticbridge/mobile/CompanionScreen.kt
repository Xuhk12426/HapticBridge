package dev.hapticbridge.mobile

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.animation.core.*
import kotlinx.coroutines.launch
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.compositeOver
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import dev.kishilab.diagnostics.LiveLatency
import android.app.Activity
import android.content.Context
import android.content.res.Configuration
import android.graphics.BitmapFactory
import android.view.*
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.ComposeView
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import kotlinx.coroutines.delay

internal data class Session(
    val ready: Boolean, val host: String, val network: String, val physical: String,
    val features: String, val requirement: String, val otg: OtgReadiness,
    val permission: PlaybackSession.Permission, val running: Boolean, val standalone: Boolean
)

internal class CompanionScreen(val ui: Activity) {
    @JvmField val prefs = ui.getSharedPreferences("appearance_and_features", Context.MODE_PRIVATE)
    init { if (prefs.contains("matchLocalIntensity")) prefs.edit().remove("matchLocalIntensity").apply() }

    val main get() = ui as MainActivity
    private var page = 0
    private var session by mutableStateOf<Session?>(null)
    private var stages by mutableStateOf(emptyList<String>())
    private var controller = false
    private val logo by lazy {
        val options = BitmapFactory.Options().apply { inSampleSize = 8 }
        ui.assets.open("logo.png").use { BitmapFactory.decodeStream(it, null, options)!!.asImageBitmap() }
    }
    private var panel by mutableStateOf("")
    private var appearance by mutableIntStateOf(prefs.getInt("appearance", 0))
    private var accent by mutableIntStateOf(prefs.getInt("accent", 6).coerceIn(0, 6))
    private val dark get() = (controller && prefs.getBoolean("black", false)) || appearance == 2 ||
        (appearance == 0 && ui.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES)
    private val color get() = if (dark) listOf(0xffcbb8ff,0xff9dc7ff,0xffa3d6bb,0xffffb4b5,0xffffc18c,0xffc9cbd2,0xff62e2be)[accent]
        else listOf(0xff543684,0xff194d85,0xff225b40,0xff862d37,0xff793d14,0xff424655,0xff00685a)[accent]

    fun choose(key: String, value: Int) {
        prefs.edit().putInt(key, value).apply()
        if (key == "appearance") appearance = value
        if (key == "accent") accent = value
        if (ui is MainActivity) ui.refreshBars()
    }

    fun systemBarColor() = when {
        controller && prefs.getBoolean("black",false) -> android.graphics.Color.BLACK
        dark -> 0xff11151b.toInt()
        else -> 0xfff4f6fa.toInt()
    }
    fun systemBarFlags() = if (dark) 0 else View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR or View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
    fun dialogContext(): Context = ContextThemeWrapper(ui, if (dark) android.R.style.Theme_Material_Dialog_Alert else android.R.style.Theme_Material_Light_Dialog_Alert)
    fun showDialog(builder: android.app.AlertDialog.Builder) = builder.show().also(::styleDialog)
    fun styleDialog(dialog: android.app.AlertDialog) {
        for (i in -3..-1) dialog.getButton(i)?.setTextColor(color.toInt())
    }

    fun latencyMode(key: String) = prefs.getInt(key, if (key == "latencyDisplay" && prefs.getBoolean("latencyOverlay",false)) 1 else 0)
    fun chooseLatencyMode(key: String, apply: Runnable) {
        showDialog(android.app.AlertDialog.Builder(dialogContext()).setTitle("Latency overlay")
            .setSingleChoiceItems(arrayOf("Off","Compact","Detailed"), latencyMode(key)) { dialog, index ->
                choose(key,index)
                dialog.dismiss()
                apply.run()
            }.setNegativeButton("Cancel", null))
    }

    fun preparationStatus(windows: Boolean, attached: Boolean, input: Boolean, virtual: Boolean, haptics: Boolean,
                          failure: String?, calibrating: Boolean, calibration: String, ready: Boolean) {
        stages = listOf(if (windows) "PC connected" else "Waiting for Windows",
            if (input) "Input ready" else if (attached) "Waiting for input" else "Waiting for USB",
            if (virtual) "DualSense acquired" else "Waiting for virtual DualSense",
            if (haptics) "Haptics initialized" else failure ?: "Preparing USB haptics",
            if (calibrating) "Measuring motion…" else calibration, if (ready) "Ready" else "")
    }
    fun render(ready: Boolean, host: String, network: String, physical: String,
               features: String, requirement: String, otg: OtgReadiness, permission: PlaybackSession.Permission) {
        session = Session(ready,host,network,physical,features,requirement,otg,permission,
            StreamingService.running, StreamingService.authenticated && main.reports().standalone)
    }

    @Composable
    fun Theme(content: @Composable () -> Unit) {
        val night = dark
        val base = Color(systemBarColor())
        val palette = if (night) darkColorScheme(primary = Color(color), onPrimary = Color(0xff09221c),
            surface = base, background = base, surfaceContainer = Color(0xff1c222b),
            onSurface = Color(0xffeff3f8), onSurfaceVariant = Color(0xffaab9c5), outline = Color(0xff82929f), outlineVariant = Color(0xff38404b))
        else lightColorScheme(primary = Color(color), surface = base, background = base,
            surfaceContainer = Color.White, onSurface = Color(0xff161c24),
            onSurfaceVariant = Color(0xff4c5966), outline = Color(0xff748190), outlineVariant = Color(0xffcbd4de))
        MaterialTheme(colorScheme = palette.copy(
            primaryContainer = palette.primary.copy(alpha = .17f).compositeOver(base),
            surfaceContainerHigh = palette.surfaceContainer,
            secondaryContainer = palette.outlineVariant,
            surfaceVariant = palette.outlineVariant
        ), content = content)
    }

    private fun root(playing: Boolean = false, content: @Composable () -> Unit): View {
        controller = playing
        panel = ""
        return ComposeView(ui).apply {
            setContent {
                Theme {
                    Surface(Modifier.fillMaxSize()) { content() }
                    if (panel.isNotEmpty()) Dialog(onDismissRequest = { panel = "" },
                        properties = DialogProperties(usePlatformDefaultWidth = false)) {
                        Surface(Modifier.padding(14.dp).widthIn(max = 520.dp).fillMaxWidth(),
                            shape = RoundedCornerShape(18.dp)) {
                            Column {
                                Row(Modifier.fillMaxWidth().padding(start = 20.dp,end = 10.dp,top = 6.dp,bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                                    Text(panel, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                                    EdgeButton(onClick = { panel = "" }) { Text("Done") }
                                }
                                HorizontalDivider()
                                EnterPanel(panel) {
                                    Column(Modifier.verticalScroll(rememberScrollState()).padding(20.dp),
                                        verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                        when(panel) {
                                            "Haptic mixer" -> Mixer()
                                            "Latency" -> Timing()
                                            "Game audio" -> AudioSettings()
                                            "Streaming setup" -> {
                                                Hint("Start Apollo in Remote play on Windows. Connect to that PC, then open Artemis and enter its PIN in Apollo.")
                                                Hint("Integrated streaming is experimental. Physical haptic output remains unverified.")
                                                if (main.hasIntegratedLibrary()) Action("Open library") { panel = ""; main.openIntegratedLibrary() }
                                            }
                                            "Disconnect?" -> Action("Disconnect") { panel = ""; main.disconnectCompanion() }
                                            else -> Settings()
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    fun back(): Boolean {
        if (panel.isEmpty()) return false
        panel = ""
        return true
    }
    fun show(name: String) { panel = name }
    fun haptics() {
        if (ui is MainActivity) show("Haptic mixer")
        else showArtemisMixer()
    }
    fun latency() = show("Latency")
    fun connected() = root(true) { TouchPanel(session?.features.orEmpty()) }
    fun studio() = root { Studio() }
    fun loading() = root {
        Column(Modifier.verticalScroll(rememberScrollState()).padding(24.dp), verticalArrangement = Arrangement.spacedBy(15.dp)) {
            Heading("Preparing controller")
            stages.forEach { Hint(it) }
            Action("Cancel", action = main::showDashboard)
        }
    }

    fun dashboard() = root {
        val pager = rememberPagerState(initialPage = page, pageCount = { 3 })
        // Let Play draw first. Stage the other two page layouts between frames so the
        // first swipe doesn't have to compose a new page halfway through the gesture.
        var retainedPages by remember { mutableIntStateOf(0) }
        LaunchedEffect(pager) {
            withFrameNanos { }
            repeat(2) {
                withFrameNanos { }
                retainedPages++
            }
        }
        val scope = rememberCoroutineScope()
        val select: (Int) -> Unit = { target ->
            scope.launch { pager.animateScrollToPage(target, animationSpec = tween(235, easing = FastOutSlowInEasing)) }
        }
        LaunchedEffect(pager) { snapshotFlow { pager.settledPage }.collect { page = it } }
        val wide = LocalConfiguration.current.let { it.screenWidthDp >= 650 && it.fontScale <= 1.2f }
        Column {
            Row(Modifier.fillMaxWidth().padding(start = 20.dp,end = 14.dp,top = 6.dp,bottom = 6.dp),
                verticalAlignment = Alignment.CenterVertically) {
                Image(logo,"HapticBridge logo", Modifier.size(32.dp))
                Text("HapticBridge", Modifier.weight(1f).padding(start = 10.dp),
                    style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                if (wide) Box(Modifier.width(300.dp)) { Dock(pager.targetPage,true,select) }
                EdgeButton({ show("Settings") }) { Text("Settings") }
            }
            HorizontalDivider()
            HorizontalPager(state = pager, modifier = Modifier.weight(1f).fillMaxWidth(),
                verticalAlignment = Alignment.Top, beyondViewportPageCount = retainedPages) { index ->
                Column(Modifier.widthIn(max = 860.dp)
                    .fillMaxSize().verticalScroll(rememberScrollState())
                    .padding(horizontal = 20.dp, vertical = 14.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    when (index) {
                        0 -> session?.let { Play(it,wide) { select(2) } }
                        1 -> {
                            Heading("Playback")
                            Link("Haptic mixer","Strength, grip balance and presets", mark = Mark.Studio, action = ::haptics)
                            Link("Game audio","Standalone listening volume", mark = Mark.Sound) { show("Game audio") }
                            Link("Local playback","Grip tests, effects and WAV files", mark = Mark.Play) { main.openLab(1) }
                            Heading("Diagnostics")
                            Link("Input monitor","Buttons, sticks and touch contacts", mark = Mark.Input) { main.openLab(0) }
                            Link("Motion","Sensors and stationary calibration", mark = Mark.Motion) { main.openLab(2) }
                            Link("Wireless latency","Measure input and haptic output", mark = Mark.Latency) { main.openLab(3) }
                            Link("Advanced tools","USB, pairing, exports and updates", mark = Mark.Tools) { main.openLab(4) }
                        }
                        else -> Devices(pager.currentPage == 2)
                    }
                }
            }
            if (!wide) {
                HorizontalDivider()
                Surface(color = MaterialTheme.colorScheme.surfaceContainer) { Dock(pager.targetPage,false,select) }
            }
        }
    }

    @Composable private fun Play(s: Session, wide: Boolean, review: () -> Unit) {
        val palette = MaterialTheme.colorScheme
        val connection: @Composable () -> Unit = {
            Surface(shape = RoundedCornerShape(18.dp), color = palette.surfaceContainer,
                border = BorderStroke(1.dp,palette.outlineVariant)) {
                Column(Modifier.fillMaxWidth().padding(17.dp),verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        Box(Modifier.background(palette.primaryContainer,RoundedCornerShape(12.dp)).padding(10.dp)) {
                            Glyph(Mark.Radio,palette.primary)
                        }
                        Column {
                            Text(s.host,style = MaterialTheme.typography.titleMedium,fontWeight = FontWeight.SemiBold)
                            Hint(s.network)
                        }
                    }
                    if (!s.running) Hint("Open Wireless on your PC and join the same network.")
                    Button(onClick = { if (s.running) show("Disconnect?") else main.chooseHost() },
                        modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp), shape = RoundedCornerShape(11.dp),
                        border = BorderStroke(1.dp,palette.primary)) {
                        Text(if (s.running) "Disconnect" else "Connect")
                    }
                }
            }
            Heading("Controller")
            Hint(s.physical)
            Hint(s.features)
            if (s.permission == PlaybackSession.Permission.NONE) {
                if (s.otg == OtgReadiness.DISABLED) Hint(s.otg.label)
                s.otg.action?.let { Action(it, action = main::openUsbSetup) }
            }
            if (s.permission == PlaybackSession.Permission.REQUIRED || s.permission == PlaybackSession.Permission.DENIED)
                Action("Grant USB", action = main::grantController)
            if (main.canReviewSensaHardware() && !main.sensaSelected()) Action("Review Sensa HD", action = review)
        }
        val display: @Composable () -> Unit = {
            Heading("Display")
            Link("PC display", if (s.ready) "Open the touchpad" else s.requirement,
                s.standalone, Mark.Monitor, main::returnToController)
            Link("Stream to phone", "Artemis library · Experimental", mark = Mark.Phone) {
                if (main.hasIntegratedLibrary()) main.openIntegratedLibrary() else show("Streaming setup")
            }
        }
        if (wide) Row(horizontalArrangement = Arrangement.spacedBy(32.dp)) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) { connection() }
            Column(Modifier.weight(1f)) { display() }
        } else { connection(); HorizontalDivider(Modifier.padding(top = 8.dp)); display() }
    }

    @Composable private fun Devices(active: Boolean) {
        var device by remember { mutableStateOf("") }
        var candidate by remember { mutableStateOf(false) }
        var approved by remember { mutableStateOf(false) }
        var editable by remember { mutableStateOf(false) }
        LaunchedEffect(active) {
            if (!active) return@LaunchedEffect
            while (true) {
                device = main.deviceDetails()
                candidate = main.canReviewSensa()
                approved = main.sensaSelected() || main.previewSelected()
                editable = main.canChangeSensa()
                delay(1000)
            }
        }
        Heading("USB controller")
        Hint(device)
        if (candidate) Action("Review rendering options", editable, main::confirmSensa)
        if (approved) Action("Return to default rendering", editable, main::disableSensa)
        Hint("V2 Pro defaults to Profile E. Profile G previews reconstruction through V2 PCM. Experimental Sensa HD routes require approval for each attachment.")
        Link("Check controller","USB access and live input", mark = Mark.Input) { main.openLab(0) }
        Link("USB setup","Phone host settings", mark = Mark.Phone, action = main::openUsbSetup)
        Heading("Network")
        Link("Paired PCs","Saved hosts and reconnection", mark = Mark.Monitor, action = main::connectionSettings)
        Link("Streaming setup","Apollo and Artemis", mark = Mark.Play) { show("Streaming setup") }
    }
}

@Composable internal fun Heading(text: String) = Text(text, Modifier.padding(top = 8.dp).semantics { heading() },
    style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)

@Composable internal fun Hint(text: String) {
    if (text.isNotBlank()) Text(text, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable internal fun Action(text: String, enabled: Boolean = true, action: () -> Unit) {
    EdgeButton(onClick = action, enabled = enabled) { Text(text) }
}

@Composable internal fun Link(title: String, detail: String, enabled: Boolean = true, mark: Mark? = null, action: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(enabled = enabled, role = Role.Button, onClick = action).padding(vertical = 9.dp),
        verticalAlignment = Alignment.CenterVertically) {
        if (mark != null) Glyph(mark, if (enabled) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
            Modifier.padding(end = 14.dp))
        Column(Modifier.weight(1f)) {
            Text(title, fontWeight = FontWeight.Medium, color = if (enabled) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant)
            Hint(detail)
        }
        Glyph(if (enabled) Mark.Next else Mark.Lock, MaterialTheme.colorScheme.onSurfaceVariant)
    }
    HorizontalDivider()
}

@Composable internal fun Tabs(titles: List<String>, active: Int, select: (Int) -> Unit) {
    Row(Modifier.fillMaxWidth()) {
        titles.forEachIndexed { index, title ->
            val selected = active == index
            val interactions = remember { MutableInteractionSource() }
            val focused by interactions.collectIsFocusedAsState()
            val pressed by interactions.collectIsPressedAsState()
            val background = when { focused || pressed -> MaterialTheme.colorScheme.surfaceVariant; selected -> MaterialTheme.colorScheme.primaryContainer; else -> Color.Transparent }
            Column(Modifier.weight(1f).background(background)
                .selectable(selected, interactionSource = interactions, indication = null, role = Role.Tab) { select(index) },
                horizontalAlignment = Alignment.CenterHorizontally) {
                Text(title, Modifier.padding(vertical = 14.dp), style = MaterialTheme.typography.labelLarge,
                    color = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant)
                HorizontalDivider(thickness = if (selected) 2.dp else 1.dp,
                    color = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant)
            }
        }
    }
}
