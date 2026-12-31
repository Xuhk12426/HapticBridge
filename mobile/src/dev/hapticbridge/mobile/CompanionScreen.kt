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
import androidx.compose.ui.graphics.toArgb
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
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import kotlinx.coroutines.delay

internal data class Session(
    val ready: Boolean, val host: String, val network: String, val physical: String,
    val features: String, val requirement: String, val otg: OtgReadiness,
    val permission: PlaybackSession.Permission, val running: Boolean, val haptics: Boolean, val failed: Boolean,
    val pcAuthenticated: Boolean
)

internal class CompanionScreen(val ui: Activity) {
    @JvmField val prefs = ui.getSharedPreferences("appearance_and_features", Context.MODE_PRIVATE)
    init { if (prefs.contains("matchLocalIntensity")) prefs.edit().remove("matchLocalIntensity").apply() }

    val main get() = ui as MainActivity
    private var explanation by mutableStateOf<Runnable?>(null)
    fun explainRoute(ready: Runnable) { explanation = ready }
    private var page by mutableIntStateOf(0)
    private var session by mutableStateOf<Session?>(null)
    private data class Stage(val title:String, val detail:String, val done:Boolean, val error:Boolean=false, val busy:Boolean=false)
    private var stages by mutableStateOf(emptyList<Stage>())
    private var controller = false
    internal var modeIndex by mutableIntStateOf(RenderingMode.selected.ordinal)
        private set
    internal var modeEnabled by mutableStateOf(true)
        private set
    internal var activeOutput by mutableStateOf("")
        private set
    internal var identified by mutableStateOf<String?>(null)
        private set
    private val logo by lazy {
        val options = BitmapFactory.Options().apply { inSampleSize = 8 }
        ui.assets.open("logo.png").use { BitmapFactory.decodeStream(it, null, options)!!.asImageBitmap() }
    }
    private var panel by mutableStateOf("")
    private var pairingBackPanel = "Paired PCs"
    private var appearance by mutableIntStateOf(prefs.getInt("appearance", 0))
    internal var fontChoice by mutableIntStateOf(prefs.getInt(FONT_PREFERENCE,0).coerceIn(FontNames.indices))
        private set
    internal var languageChoice by mutableIntStateOf(prefs.getInt(LANGUAGE_PREFERENCE,0).coerceIn(LanguageNames.indices))
        private set
    private var accent by mutableIntStateOf(prefs.getInt("accent", 6).coerceIn(0, 6))
    private val dark get() = appearance == 2 ||
        (appearance == 0 && ui.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES)
    private val color get() = if (dark) listOf(0xffcbb8ff,0xff9dc7ff,0xffa3d6bb,0xffffb4b5,0xffffc18c,0xffc9cbd2,0xff62e2be)[accent]
        else listOf(0xff543684,0xff194d85,0xff225b40,0xff862d37,0xff793d14,0xff424655,0xff00685a)[accent]

    fun choose(key: String, value: Int) {
        prefs.edit().putInt(key, value).apply()
        if (key == "appearance") appearance = value
        if (key == "accent") accent = value
        if (key == FONT_PREFERENCE) fontChoice = value.coerceIn(FontNames.indices)
        if (key == LANGUAGE_PREFERENCE) languageChoice = value.coerceIn(LanguageNames.indices)
        if (ui is MainActivity) ui.refreshBars()
    }

    fun systemBarColor() = when {
        dark -> 0xff11151b.toInt()
        else -> 0xfff4f6fa.toInt()
    }
    fun systemBarFlags() = if (dark) 0 else View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR or View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
    fun latencyMode(key: String) = prefs.getInt(key, if (key == "latencyDisplay" && prefs.getBoolean("latencyOverlay",false)) 1 else 0)
    fun chooseLatencyMode(key: String, apply: Runnable) {
        fun option(index: Int) = Runnable { choose(key,index); apply.run() }
        UpdatePrompt(ui,"Latency overlay","Choose the detail shown during gameplay.",
            "Off",option(0),"Compact",option(1),"Detailed",option(2),true).show()
    }

    private var firmwareAction: java.util.function.Consumer<String>? = null
    private var requirePro = false
    private var routeName = ""

    fun approveFirmware(title: String, pro: Boolean, approve: java.util.function.Consumer<String>) {
        firmwareAction = approve
        requirePro = pro
        routeName = title
        show("Enable output")
    }

    @Composable private fun Firmware() {
        var revision by remember { mutableStateOf("") }
        Heading(routeName)
        Hint("Check installed firmware in Razer Nexus, then close Nexus. USB interface validation and acknowledgement are required. Physical output remains unverified. Approval applies to this attachment only.")
        if (requirePro) Hint("The Pro route requires 2.0.0.0.")
        OutlinedTextField(revision, { revision = it.take(19) }, singleLine = true, label = { Text(L("Firmware version")) })
        val valid = Regex("[0-9]{1,4}(\\.[0-9]{1,4}){1,3}").matches(revision) &&
            (!requirePro || revision == "2.0.0.0")
        Action("Enable output", valid) {
            val approve = firmwareAction
            closePanel()
            approve?.accept(revision)
        }
    }

    fun preparationStatus(windows: Boolean, attached: Boolean, input: Boolean, virtual: Boolean, haptics: Boolean,
                          failure: String?, calibrating: Boolean, calibration: String, ready: Boolean) {
        val calibrated = calibration.startsWith("Calibration accepted")
        stages = listOf(
            Stage("Windows",if (windows) "Connected" else "Waiting",windows),
            Stage("Controller",if (input) "Input ready" else if (attached) "Waiting for input" else "Waiting for USB",input),
            Stage("Virtual DualSense",if (virtual) "Acquired" else "Waiting",virtual),
            Stage("USB haptics",when { haptics -> "Initialized"; failure != null -> "Failed"; attached -> "Initializing"; else -> "Waiting" },
                haptics,!haptics && failure != null,attached && !haptics && failure == null),
            Stage("Motion · optional",when { calibrating -> "Measuring"; calibrated -> "Complete"; else -> "Skipped" },
                calibrated && !calibrating,false,calibrating))
    }
    fun render(ready: Boolean, host: String, network: String, physical: String,
               features: String, requirement: String, otg: OtgReadiness, permission: PlaybackSession.Permission) {
        identified = main.identifiedController()
        modeEnabled = main.canChangeRenderingMode()
        modeIndex = RenderingMode.selected.ordinal
        activeOutput = main.outputSummary()
        session = Session(ready,host,network,physical,features,requirement,otg,permission,
            StreamingService.running,
            main.usbReady(), StreamingService.hapticsError() != null, RemoteGameHaptics.connected())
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
        val locale=LocalConfiguration.current.locales[0]
        val strings=remember(ui) { loadChinese(ui) }
        val typography=remember(fontChoice) { appTypography(fontChoice) }
        CompositionLocalProvider(LocalUiStrings provides if(useChinese(languageChoice,locale)) strings else emptyMap()) {
        MaterialTheme(typography=typography,colorScheme = palette.copy(
            primaryContainer = palette.primary.copy(alpha = .17f).compositeOver(base),
            surfaceContainerHigh = palette.surfaceContainer,
            secondaryContainer = palette.outlineVariant,
            surfaceVariant = palette.outlineVariant
        ), content = content)
        }
    }

    private fun root(playing: Boolean = false, content: @Composable () -> Unit): View {
        controller = playing
        closePanel()
        return ComposeView(ui).apply {
            setContent {
                Theme {
                    Surface(Modifier.fillMaxSize()) { content() }
                    explanation?.let { ready ->
                        Surface(Modifier.fillMaxWidth().padding(16.dp), shape = RoundedCornerShape(18.dp),
                            color = MaterialTheme.colorScheme.surfaceContainerHigh, shadowElevation = 6.dp) {
                            Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                Text(L("Direct Wi-Fi to your PC"), style = MaterialTheme.typography.titleMedium)
                                Text(L("Approve the upcoming request for a more stable connection, or decline to keep your current network."))
                                LinearProgressIndicator(Modifier.fillMaxWidth())
                            }
                        }
                        LaunchedEffect(ready) {
                            withFrameNanos { }
                            ready.run()
                            while (DirectRoute.status()?.startsWith("Waiting") == true) delay(150)
                            if (explanation === ready) explanation = null
                        }
                    }
                    if (panel.isNotEmpty()) Dialog(onDismissRequest = { closePanel() },
                        properties = DialogProperties(usePlatformDefaultWidth = false)) {
                        Surface(Modifier.padding(14.dp).widthIn(max = 520.dp).fillMaxWidth(),
                            shape = RoundedCornerShape(18.dp)) {
                            Column {
                                Row(Modifier.fillMaxWidth().padding(start = 20.dp,end = 10.dp,top = 6.dp,bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                                    Text(L(panel), Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                                    EdgeButton(onClick = { closePanel() }) { Text(L(if (cancelPin != null) "Cancel" else "Done")) }
                                }
                                HorizontalDivider()
                                EnterPanel(panel) {
                                    Column(Modifier.verticalScroll(rememberScrollState()).padding(20.dp),
                                        verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                        when(panel) {
                                            "Paired PCs", "Forget PC?", "Enter pairing code", "Pair with PC" -> Connections()
                                            "Enable output" -> Firmware()
                                            "Test pulse" -> {
                                                listOf(65,120,170,240,300).forEach { hz ->
                                                    Action("$hz Hz") { show("Local diagnostics"); main.testPulse(hz) }
                                                }
                                                Action("Back") { show("Local diagnostics") }
                                            }
                                            "Connect to a PC" -> {
                                                if (searching) {
                                                    Text(L("Searching the local network…"), Modifier.semantics { liveRegion = LiveRegionMode.Polite })
                                                    LinearProgressIndicator(Modifier.fillMaxWidth())
                                                } else {
                                                    pcScanError?.let { Hint(it) }
                                                    if (pcChoices.isEmpty()) Hint("Open Wireless on Windows, join the same network, then scan and approve the PIN.")
                                                }
                                                pcChoices.forEach { (label, connect) ->
                                                    Action(label) { panel = ""; connect.run() }
                                                }
                                                HorizontalDivider()
                                                Action("Enter pairing code", !StreamingService.running) { main.manualPair() }
                                                Action("Manage") { main.connectionSettings() }
                                                Action("Scan network", !searching) { main.scanHosts() }
                                            }
                                            "Haptic mixer" -> Mixer()
                                            "Latency" -> Timing()
                                            "Local diagnostics" -> LocalDiagnostics()
                                            "Game audio" -> {
                                                AudioToggle("PC audio","standaloneAudio",prefs.getBoolean("audio", false)) { ListeningAudio.enabled = it }
                                                Hint("Spatial haptics are configured in the Windows game library. Game effects or stereo fallback can run even when phone listening audio is off.")
                                                AudioSettings()
                                            }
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
                    CalibrationDialog()
                }
            }
        }
    }

    fun back(): Boolean {
        if (panel.isNotEmpty()) {
            closePanel()
            return true
        }
        // Android Back returns from the secondary dashboard tab, rather
        // than accidentally exiting the app when no modal is open.
        if (!controller && page != 0) {
            showPlayPage()
            return true
        }
        return false
    }
    private var pcChoices by mutableStateOf(listOf<Pair<String,Runnable>>())
    private var searching by mutableStateOf(false)
    private var pcScanError by mutableStateOf<String?>(null)
    private var hosts by mutableStateOf(emptyList<SavedHosts.Host>())
    private var selection by mutableStateOf<SavedHosts.Host?>(null)
    private var cancelPin: Runnable? = null
    private var retryPin: Runnable? = null
    private var approvePin by mutableStateOf<Runnable?>(null)
    private var pinText by mutableStateOf("")
    private var pinError by mutableStateOf(false)

    private fun closePanel() {
        val stopTest = panel == "Local diagnostics" && ui is MainActivity && main.studio.stop.enabled
        firmwareAction = null
        cancelPin?.run()
        cancelPin = null
        approvePin = null
        retryPin = null
        pinText = ""
        panel = ""
        if (stopTest) main.stopLocal()
    }

    fun beginPin(name: String, cancel: Runnable, retry: Runnable) {
        cancelPin = cancel
        retryPin = retry
        pinError = false
        pinText = "Contacting $name…"
        show("Pair with PC")
    }

    fun showPin(pin: String) { pinText = "Enter this PIN in HapticBridge on Windows\n$pin" }
    fun pinFailed(reason: String) { pinError = true; pinText = reason }
    fun pinMatched(approve: Runnable) {
        pinText = "Check that Windows says PIN matched before confirming."
        approvePin = approve
    }

    fun manage(entries: List<SavedHosts.Host>) {
        hosts = entries
        show("Paired PCs")
    }

    @Composable private fun Connections() {
        when (panel) {
            "Paired PCs" -> {
                var auto by remember { mutableStateOf(StreamingService.autoReconnect) }
                var launch by remember { mutableStateOf(prefs.getBoolean("autoconnect", false)) }
                Toggle("Automatic reconnect", auto) {
                    auto = it
                    StreamingService.autoReconnect = it
                    prefs.edit().putBoolean("reconnect", it).apply()
                }
                Toggle("Connect to last PC on launch", launch) {
                    launch = it
                    prefs.edit().putBoolean("autoconnect", it).apply()
                }
                Action("Enter pairing code", !StreamingService.running || StreamingService.stoppingSession()) { main.manualPair() }
                Heading("Saved PCs")
                if (hosts.isEmpty()) Hint("Your paired PCs will appear here.")
                hosts.forEach { host ->
                    Text(host.address + " · " + host.id.take(8))
                    Action("Connect", !StreamingService.running || StreamingService.stoppingSession()) { closePanel(); main.connectSaved(host.id,host.address,true) }
                    TextButton(onClick = { selection = host; show("Forget PC?") }) { Text(L("Forget PC")) }
                    HorizontalDivider()
                }
            }
            "Forget PC?" -> selection?.let { host ->
                Hint("Forget " + host.address + "? You will need to pair this PC again.")
                Action("Forget saved pairing") {
                    main.forgetPc(host.id)
                    hosts = hosts.filterNot { it.id == host.id }
                    show("Paired PCs")
                }
                Action("Cancel") { show("Paired PCs") }
            }
            "Enter pairing code" -> {
                var code by remember { mutableStateOf("") }
                var invalid by remember { mutableStateOf(false) }
                OutlinedTextField(code, { code = it; invalid = false }, singleLine = true,
                    label = { Text(L("IPv4 address or pairing code")) }, modifier = Modifier.fillMaxWidth(),
                    visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation(), isError = invalid)
                if (invalid) Hint("Enter a valid PC address or full HB3 pairing code.")
                Action("Connect", code.isNotBlank()) {
                    val value = code.trim()
                    val address = value.split('/').let { if (it.size == 4) it[1] else value }
                    val parts = address.split('.')
                    invalid = parts.size != 4 || parts.any { it.length !in 1..3 || it.toIntOrNull() !in 0..255 } ||
                        (address != value && !Regex("HB3/[0-9.]+/[a-fA-F0-9]{64}/[a-fA-F0-9]{64}").matches(value))
                    if (!invalid) { closePanel(); main.submitAddress(value) }
                }
                Action("Import file") { closePanel(); main.importPairing() }
                Action("Back") { if (pairingBackPanel == "Connect to a PC") main.chooseHost() else show(pairingBackPanel) }
            }
            "Pair with PC" -> {
                Text(pinText, style = MaterialTheme.typography.titleMedium)
                if (pinError) Action("Retry") { val retry = retryPin; closePanel(); retry?.run() }
                else if (approvePin == null) LinearProgressIndicator(Modifier.fillMaxWidth())
                approvePin?.let { approve -> Action("Confirm match") { closePanel(); approve.run() } }
            }
        }
    }

    fun choosePc(labels: List<String>, actions: List<Runnable>, scanning: Boolean, error: String?) {
        pcChoices = labels.zip(actions)
        searching = scanning
        pcScanError = error
        show("Connect to a PC")
    }
    fun isChoosingPc() = panel == "Connect to a PC"
    fun show(name: String) {
        if (name == "Enter pairing code")
            pairingBackPanel = if (isChoosingPc()) "Connect to a PC" else "Paired PCs"
        panel = name
    }
    fun selectDashboardPage(target: Int) {
        require(target in 0..1)
        page = target
    }
    fun showPlayPage() { selectDashboardPage(0) }
    fun hapticsVisible() = !controller && page == 1
    fun haptics() {
        if (ui is MainActivity) show("Haptic mixer")
        else showArtemisMixer()
    }
    fun latency() = show("Latency")
    fun connected() = root(true) { TouchPanel(session?.features.orEmpty()) }
    fun loading() = root {
        val palette = MaterialTheme.colorScheme
        val wide = LocalConfiguration.current.let { it.screenWidthDp > 550 && it.screenWidthDp > it.screenHeightDp }
        val finished = stages.take(4).count { it.done }
        @Composable fun Hero() {
            Column(horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.spacedBy(10.dp)) {
                AndroidView(factory={KishiControllerDrawing(main)},
                    update={it.colors(palette.surfaceVariant.toArgb(),palette.surfaceContainerHighest.toArgb(),palette.onSurface.toArgb(),palette.primary.toArgb(),palette.surfaceContainerLowest.toArgb())},
                    modifier=Modifier.fillMaxWidth().height(if(wide) 90.dp else 126.dp))
                Text(L("Starting your session"),style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold)
                val completion by animateFloatAsState(finished / 4f, tween(180), label = "Session readiness")
                if (stages.isEmpty()) LinearProgressIndicator(Modifier.fillMaxWidth(.84f))
                else LinearProgressIndicator(progress={completion},modifier=Modifier.fillMaxWidth(.84f))
            }
        }
        @Composable fun Steps() {
            Surface(shape=RoundedCornerShape(18.dp),color=palette.surfaceContainer) {
                Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(12.dp)) {
                    stages.forEach { stage ->
                        val tint = when { stage.error -> palette.error; stage.done -> palette.primary; else -> palette.onSurfaceVariant }
                        Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically) {
                            if(stage.busy) CircularProgressIndicator(Modifier.size(16.dp),strokeWidth=2.dp)
                            else Text(when { stage.done -> "✓"; stage.error -> "!"; stage.detail=="Skipped" -> "–"; else -> "○" },
                                Modifier.width(16.dp),color=tint,fontWeight=FontWeight.Bold)
                            Text(L(stage.title),Modifier.weight(1f).padding(start=8.dp),style=MaterialTheme.typography.bodyMedium)
                            Text(L(stage.detail),color=tint,style=MaterialTheme.typography.labelLarge)
                        }
                    }
                }
            }
        }
        Column(Modifier.fillMaxSize().padding(16.dp),horizontalAlignment=Alignment.CenterHorizontally) {
            Column(Modifier.weight(1f).widthIn(max=820.dp).verticalScroll(rememberScrollState()),
                verticalArrangement=Arrangement.spacedBy(18.dp,Alignment.CenterVertically)) {
                if(wide) Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(20.dp)) {
                    Box(Modifier.weight(.9f)) { Hero() }
                    Box(Modifier.weight(1.1f)) { Steps() }
                } else { Hero(); Steps() }
            }
            EdgeButton(main::showDashboard,Modifier.padding(top=8.dp).widthIn(min=150.dp)) { Text(L("Cancel")) }
        }
    }

    fun dashboard() = root {
        val wide = LocalConfiguration.current.let { it.screenWidthDp >= 650 && it.fontScale <= 1.2f }
        val scroll = remember { listOf(ScrollState(0), ScrollState(0)) }
        val select: (Int) -> Unit = { target -> if (page != target) { selectDashboardPage(target); main.render() } }
        Column {
            Row(Modifier.fillMaxWidth().padding(start = 20.dp,end = 14.dp,top = if (wide) 0.dp else 6.dp,bottom = if (wide) 0.dp else 6.dp),
                verticalAlignment = Alignment.CenterVertically) {
                Image(logo,"HapticBridge logo", Modifier.size(32.dp))
                Text("HapticBridge", Modifier.weight(1f).padding(start = 10.dp),
                    style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                if (wide) Box(Modifier.width(320.dp)) { Dock(page,false,select) }
                EdgeButton({ show("Settings") }) { Text(L("Settings")) }
            }
            HorizontalDivider()
            Column(Modifier.weight(1f).widthIn(max = 860.dp).fillMaxWidth()
                .verticalScroll(scroll[page]).padding(horizontal = 20.dp, vertical = 14.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)) {
                EnterPanel(page) {
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        when (page) {
                            0 -> session?.let { Play(it,wide) }
                            1 -> HapticsPage()
                        }
                    }
                }
            }
            if (!wide) {
                HorizontalDivider()
                Surface(color = MaterialTheme.colorScheme.surfaceContainer) { Dock(page,true,select) }
            }
        }
    }

    @Composable private fun Play(s: Session, wide: Boolean) {
        var profiling by remember { mutableStateOf(RemoteGameHaptics.profiling()) }
        var maintenance by remember { mutableStateOf(RemoteGameHaptics.maintenance()) }
        LaunchedEffect(Unit) {
            while (true) {
                profiling = RemoteGameHaptics.profiling()
                maintenance = RemoteGameHaptics.maintenance()
                delay(350)
            }
        }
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
                            Text(L(s.host),style = MaterialTheme.typography.titleMedium,fontWeight = FontWeight.SemiBold)
                            Hint(s.network)
                        }
                    }
                    FeatureStatus("PC game connection",when {
                        s.pcAuthenticated -> "Connected"
                        s.running -> "Not authenticated"
                        else -> "Disconnected"
                    },s.pcAuthenticated)
                    if (s.network.startsWith("Starting connection") || s.network.startsWith("Searching the local network")) {
                        LinearProgressIndicator(Modifier.fillMaxWidth())
                    }
                    if (!s.running) Hint("Open Wireless on your PC and join the same network.")
                    if (StreamingService.stoppingSession()) Action("Reconnect to a saved PC") { show("Paired PCs") }
                    QuickActionPair(
                        first = if (s.running) "Disconnect" else "Connect",
                        firstAction = { if (s.running) show("Disconnect?") else main.chooseHost() },
                        second = "Paired PCs", secondAction = main::connectionSettings
                    )
                }
            }
        }
        val controller: @Composable () -> Unit = {
            Heading("Controller")
            Hint(s.physical)
            Hint(s.features)
            FeatureStatus("Controller haptics",when {
                s.haptics -> "Initialized"
                s.failed -> "Unavailable"
                else -> "Not initialized"
            },s.haptics)
            if (s.permission == PlaybackSession.Permission.NONE) {
                if (s.otg == OtgReadiness.DISABLED) Hint(s.otg.label)
                Hint("Check USB host or OTG settings if available. Reconnect the controller, allow USB access and wait for haptics to initialize.")
                Action("USB setup", action = main::openUsbSetup)
            }
            if (s.permission == PlaybackSession.Permission.REQUIRED || s.permission == PlaybackSession.Permission.DENIED)
                Action("Grant USB access", action = main::grantController)
            if (s.permission == PlaybackSession.Permission.REQUESTING)
                Hint("Approve the Android request. If no response arrives, retry when the button returns.")
            if (s.permission == PlaybackSession.Permission.GRANTED && s.failed && !s.haptics)
                Action("Retry initialization", action = main::retryInitialization)

        }
        val modes: @Composable () -> Unit = {
            Heading("Play mode")
            // These are normal entry points, not settings nested beneath a
            // scrolling game catalog. Keep them compact on portrait too.
            QuickActionPair(
                first = "Controller only", firstEnabled = s.ready || !s.running,
                firstAction = { if (s.ready) main.returnToController() else main.chooseHost() },
                second = "Streaming library", secondEnabled = !profiling && !maintenance,
                secondAction = { if (main.hasIntegratedLibrary()) main.openIntegratedLibrary() else show("Streaming setup") }
            )
            if (profiling || maintenance) Hint(if (profiling) WirelessReceiver.PROFILING_WAIT else RemoteGameHaptics.ADAPTER_WAIT)
            if (s.running && !s.ready && !profiling && !maintenance) Hint(s.requirement)
            if (s.failed && !s.haptics) Surface(color = palette.errorContainer, shape = RoundedCornerShape(12.dp)) {
                Text(L("Haptic feedback unavailable\nYou can still stream without haptics."), Modifier.padding(12.dp))
            }
        }
        val gallery: @Composable () -> Unit = {
            PcGameLibraryContent(main, connect = if(!s.running) main::chooseHost else null,
                stream = if(main.hasIntegratedLibrary()) main::openGameStream else null,
                remapStream = if(main.hasIntegratedLibrary()) main::changeGameStream else null,
                connectionVisible = s.pcAuthenticated)
        }
        if (wide) Row(horizontalArrangement = Arrangement.spacedBy(24.dp)) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                connection(); modes(); controller()
            }
            Column(Modifier.weight(1.2f)) { gallery() }
        } else {
            connection()
            modes()
            // Hardware recovery must not be hidden after a long game list.
            val needsRecovery = s.failed || s.otg == OtgReadiness.DISABLED || s.permission == PlaybackSession.Permission.REQUIRED ||
                s.permission == PlaybackSession.Permission.DENIED || s.permission == PlaybackSession.Permission.REQUESTING
            if (needsRecovery) controller()
            gallery()
            if (!needsRecovery) controller()
        }
    }


}

/** Two frequently used actions remain above the library and wrap for large text. */
@Composable internal fun QuickActionPair(
    first: String, firstAction: () -> Unit, second: String, secondAction: () -> Unit,
    firstEnabled: Boolean = true, secondEnabled: Boolean = true
) {
    BoxWithConstraints {
        if (maxWidth >= 300.dp && LocalConfiguration.current.fontScale <= 1.2f) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                EdgeButton(firstAction,Modifier.weight(1f),firstEnabled) { Text(L(first)) }
                EdgeButton(secondAction,Modifier.weight(1f),secondEnabled) { Text(L(second)) }
            }
        } else Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            EdgeButton(firstAction,Modifier.fillMaxWidth(),firstEnabled) { Text(L(first)) }
            EdgeButton(secondAction,Modifier.fillMaxWidth(),secondEnabled) { Text(L(second)) }
        }
    }
}

@Composable internal fun Heading(text: String) = Text(L(text), Modifier.padding(top = 8.dp).semantics { heading() },
    style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)

@Composable internal fun Hint(text: String) {
    if (text.isNotBlank()) Text(L(text), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable internal fun Action(text: String, enabled: Boolean = true, action: () -> Unit) {
    EdgeButton(onClick = action, enabled = enabled) { Text(L(text)) }
}

@Composable internal fun Link(title: String, detail: String, enabled: Boolean = true, mark: Mark? = null, action: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(enabled = enabled, role = Role.Button, onClick = action).padding(vertical = 9.dp),
        verticalAlignment = Alignment.CenterVertically) {
        if (mark != null) Glyph(mark, if (enabled) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
            Modifier.padding(end = 14.dp))
        Column(Modifier.weight(1f)) {
            Text(L(title), fontWeight = FontWeight.Medium, color = if (enabled) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant)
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
                Text(L(title), Modifier.padding(vertical = 14.dp), style = MaterialTheme.typography.labelLarge,
                    color = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant)
                HorizontalDivider(thickness = if (selected) 2.dp else 1.dp,
                    color = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant)
            }
        }
    }
}
