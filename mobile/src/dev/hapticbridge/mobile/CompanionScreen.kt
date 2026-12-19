package dev.hapticbridge.mobile

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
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
    private var page by mutableIntStateOf(0)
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
        else -> 0xfff7f9fb.toInt()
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
            onSurface = Color(0xffeff3f8), onSurfaceVariant = Color(0xffaab9c5), outlineVariant = Color(0xff35404a))
        else lightColorScheme(primary = Color(color), surface = base, background = base,
            surfaceContainer = Color.White, onSurface = Color(0xff161c24),
            onSurfaceVariant = Color(0xff4c5966), outlineVariant = Color(0xffd7dfe5))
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
                                Row(Modifier.fillMaxWidth().padding(start = 20.dp,end = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                                    Text(panel, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                                    TextButton(onClick = { panel = "" }) { Text("Done") }
                                }
                                HorizontalDivider()
                                key(panel) {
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
        Column {
            val inline = LocalConfiguration.current.let { it.screenWidthDp >= 650 && it.fontScale <= 1.2f }
            val titles = listOf("Play","Studio","Devices")
            Row(Modifier.fillMaxWidth().padding(start = 20.dp,end = 8.dp,top = 5.dp), verticalAlignment = Alignment.CenterVertically) {
                Image(logo,"HapticBridge logo", Modifier.size(32.dp))
                Text("HapticBridge", Modifier.weight(1f).padding(start = 10.dp), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                if (inline) Box(Modifier.width(310.dp)) { Tabs(titles,page) { page = it } }
                TextButton(onClick = { show("Settings") }) { Text("Settings") }
            }
            if (!inline) Tabs(titles, page) { page = it }
            key(page) {
                Column(Modifier.align(Alignment.CenterHorizontally).widthIn(max = 860.dp).fillMaxWidth()
                    .verticalScroll(rememberScrollState()).padding(horizontal = 20.dp, vertical = 12.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    when (page) {
                        0 -> session?.let { Play(it) }
                        1 -> {
                            Heading("Playback")
                            Link("Haptic mixer","Strength, grip balance and presets", action = ::haptics)
                            Link("Game audio","Standalone listening volume") { show("Game audio") }
                            Link("Local playback","Grip tests, effects and WAV files") { main.openLab(1) }
                            Heading("Diagnostics")
                            Link("Input monitor","Buttons, sticks and touch contacts") { main.openLab(0) }
                            Link("Motion","Sensors and stationary calibration") { main.openLab(2) }
                            Link("Wireless latency","Measure controller input and haptic output") { main.openLab(3) }
                            Link("Advanced tools","USB, association, exports and updates") { main.openLab(4) }
                        }
                        else -> Devices()
                    }
                }
            }
        }
    }

    @Composable private fun Play(s: Session) {
        val wide = LocalConfiguration.current.screenWidthDp >= 620
        val connection: @Composable () -> Unit = {
            Heading(s.host)
            Hint(s.network)
            Button(onClick = { if (s.running) show("Disconnect?") else main.chooseHost() },
                modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(10.dp)) {
                Text(if (s.running) "Disconnect" else "Connect")
            }
            if (!s.running) Hint("Open Wireless in HapticBridge on your PC and join the same network.")
            HorizontalDivider(Modifier.padding(vertical = 6.dp))
            Heading(s.physical)
            Hint(s.features)
            if (s.permission == PlaybackSession.Permission.NONE) {
                if (s.otg == OtgReadiness.DISABLED) Hint(s.otg.label)
                s.otg.action?.let { Action(it, action = main::openUsbSetup) }
            }
            if (s.permission == PlaybackSession.Permission.REQUIRED || s.permission == PlaybackSession.Permission.DENIED)
                Action("Grant USB", action = main::grantController)
            if (main.canReviewSensaHardware() && !main.sensaSelected()) Action("Review Sensa HD") { page = 2 }
        }
        val display: @Composable () -> Unit = {
            Heading("Display")
            Link("PC display", if (s.ready) "Open the touchpad" else s.requirement, s.standalone, main::returnToController)
            Link("Stream to phone", "Artemis library · Experimental") {
                if (main.hasIntegratedLibrary()) main.openIntegratedLibrary() else show("Streaming setup")
            }
        }
        if (wide) Row(horizontalArrangement = Arrangement.spacedBy(32.dp)) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) { connection() }
            Column(Modifier.weight(1f)) { display() }
        } else { connection(); HorizontalDivider(); display() }
    }

    @Composable private fun Devices() {
        var device by remember { mutableStateOf("") }
        var candidate by remember { mutableStateOf(false) }
        var approved by remember { mutableStateOf(false) }
        var editable by remember { mutableStateOf(false) }
        LaunchedEffect(Unit) {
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
        Link("Check controller","USB access and live input") { main.openLab(0) }
        Link("USB setup","Phone host settings", action = main::openUsbSetup)
        Heading("Network")
        Link("Paired PCs","Saved hosts and reconnection", action = main::connectionSettings)
        Link("Streaming setup","Apollo and Artemis") { show("Streaming setup") }
    }
}

@Composable internal fun Heading(text: String) = Text(text, Modifier.padding(top = 8.dp).semantics { heading() },
    style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)

@Composable internal fun Hint(text: String) {
    if (text.isNotBlank()) Text(text, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable internal fun Action(text: String, enabled: Boolean = true, action: () -> Unit) {
    OutlinedButton(onClick = action, enabled = enabled, shape = RoundedCornerShape(9.dp)) { Text(text) }
}

@Composable internal fun Link(title: String, detail: String, enabled: Boolean = true, action: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(enabled = enabled, onClick = action).padding(vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(title, fontWeight = FontWeight.Medium, color = if (enabled) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant)
            Hint(detail)
        }
        if (enabled) Text("›", style = MaterialTheme.typography.titleLarge, color = MaterialTheme.colorScheme.primary)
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
            val background = if (focused || pressed) MaterialTheme.colorScheme.surfaceVariant else Color.Transparent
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
