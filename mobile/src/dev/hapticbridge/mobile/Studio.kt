package dev.hapticbridge.mobile

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import dev.kishilab.diagnostics.LiveLatency
import android.os.BatteryManager
import android.os.SystemClock
import android.view.MotionEvent
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.text.input.PasswordVisualTransformation
import dev.kishilab.diagnostics.GameplayCue
import kotlinx.coroutines.delay

@Composable internal fun CompanionScreen.Studio() {
    val s = main.studio
    var section by remember { mutableIntStateOf(main.diagnosticCategory) }
    Column {
        Row(Modifier.fillMaxWidth().padding(horizontal = 14.dp,vertical = 6.dp),horizontalArrangement = Arrangement.spacedBy(14.dp),verticalAlignment = Alignment.CenterVertically) {
            EdgeButton(onClick = main::leaveDiagnostics) { Text("Back") }
            Text("Studio", Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
            EdgeButton(onClick = main::stopLocal, enabled = s.stop.enabled) { Text("Stop") }
        }
        Tabs(listOf("Input","Cues","Motion","Latency","Tools"), section) {
            section = it
            main.diagnosticCategory = it
            main.render()
        }
        EnterPanel(section,Modifier.weight(1f).align(Alignment.CenterHorizontally)) {
            Column(Modifier.widthIn(max = 720.dp).fillMaxWidth()
                .verticalScroll(rememberScrollState()).padding(18.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                when (section) {
                    0 -> {
                        Heading(s.inputSource.text)
                        val color = MaterialTheme.colorScheme.primary.toArgb()
                        AndroidView(factory = { main.localDrawing }, modifier = Modifier.fillMaxWidth().height(214.dp)
                            .background(Color(0xff151e2a),RoundedCornerShape(10.dp)), update = { it.accent(color) })
                        Hint("Touch the pad above to test two contacts.")
                        Hint(s.controller.text)
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            Action("Grant USB",s.permission.enabled,main::grantController)
                            Action("Connect",s.connect.enabled,main::connectUsb)
                            Action("Disconnect",s.disconnect.enabled,main::disconnectUsb)
                        }
                        if (s.enableSensa.visible) Action(s.enableSensa.text,s.enableSensa.enabled,main::confirmSensa)
                    }
                    1 -> {
                        Heading(s.rendererLabel.text)
                        Hint(s.diagnosticHardware.text)
                        Level("Strength",s.strength.value,s.strength.enabled) {
                            prefs.edit().putInt("strength",it).apply()
                            main.setStrength(it)
                            main.render()
                        }
                        Heading("Grip tests and effects")
                        CueGrid()
                        Text(s.selectedCue.text)
                        Hint(s.selection.text)
                        PlaybackActions()
                        Waveforms()
                    }
                    2 -> {
                        Heading("Motion sensors")
                        Hint(s.localMotion.text)
                        Hint("Leave the phone on a stable surface during calibration.")
                        Action(s.motionMeasure.text,s.motionMeasure.enabled,main::measureMotion)
                        Hint(s.motionProbeStatus.text)
                        Action("Record motion on controller return",s.motionDelivery.enabled,main::measureOnReturn)
                        Hint(s.motionDeliveryStatus.text)
                    }
                    3 -> {
                        Heading("Wireless latency")
                        Hint(s.diagnosticLatency.text)
                        Action("Measurement controls", s.localLatency.enabled,::latency)
                        Action("Export latency",action = main::exportLatency)
                    }
                    else -> Tools()
                }
            }
        }
    }
}

@Composable private fun CompanionScreen.CueGrid() {
    val state = main.studio
    val config = LocalConfiguration.current
    val columns = if ((config.screenWidthDp - 36) / config.fontScale < 296) 2 else 3
    val cues = remember { GameplayCue.values().asList() }
    val gap = Arrangement.spacedBy(8.dp)
    Column(verticalArrangement = gap) {
        for (row in cues.chunked(columns)) {
            Row(horizontalArrangement = gap) {
                for (cue in row) {
                    EdgeButton({ main.selectCue(cue) }, Modifier.weight(1f), state.cues.enabled,
                        chosen = state.selectedCue.text == "Selected: " + cue.label) { Text(cue.label) }
                }
            }
        }
        Row(horizontalArrangement = gap) {
            EdgeButton(main::sweepCue, Modifier.weight(1f), state.cues.enabled,
                chosen = state.selectedCue.text == "Selected: Sweep") { Text("Sweep") }
            EdgeButton(main::chooseLocalFrequency, Modifier.weight(1f), state.cues.enabled) { Text("Test frequency") }
        }
    }
}

@Composable private fun CompanionScreen.PlaybackActions() {
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Action("Play selected", main.studio.start.enabled,main::playLocal)
        Action("Replay",main.studio.start.enabled,main::playLocal)
    }
}

@Composable private fun CompanionScreen.Waveforms() {
    val s = main.studio
    Heading("WAV playback")
    Hint(s.waveformDetails.text)
    Action("Import WAV",s.cues.enabled) { main.openWav() }
    if (s.gameplayWav.visible) Toggle(s.gameplayWav.text,s.gameplayWav.checked,s.gameplayWav.enabled) {
        s.gameplayWav.checked = it
        main.render()
    }
}

@Composable private fun CompanionScreen.Tools() {
    val s = main.studio
    var code by remember { mutableStateOf("") }
    Heading("Wireless haptics and input")
    Hint(s.wirelessStatus.text)
    OutlinedTextField(code,{ code = it }, singleLine = true, visualTransformation = PasswordVisualTransformation(),
        label = { Text("Windows pairing code") }, modifier = Modifier.fillMaxWidth())
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Action("Connect",s.wirelessConnect.enabled && code.isNotBlank()) { main.connectCode(code); code = "" }
        Action("Disconnect",s.wirelessDisconnect.enabled,main::stopWireless)
        Action("Import pairing file") { main.importPairing(false) }
        if (main.hasIntegratedLibrary()) Action("Import Apollo association") { main.importPairing(true) }
    }
    HorizontalDivider()
    Heading("Renderer")
    Hint(s.nativeDetails.text)
    Waveforms()
    PlaybackActions()
    Heading("Transport")
    for ((title,meters) in listOf("Source PCM" to s.source,"USB PCM" to s.output)) {
        Hint(title)
        meters.forEachIndexed { i,meter ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(if (i == 0) "L  " else "R  ")
                LinearProgressIndicator(progress = { meter.value / 32768f },modifier = Modifier.fillMaxWidth())
            }
        }
    }
    Hint(s.levels.text)
    Hint(s.diagnostics.text)
    Hint(s.input.text)
    Heading("USB input capture")
    var route by remember { mutableIntStateOf(0) }
    var takeover by remember { mutableStateOf(false) }
    Choice("Interface",listOf("0 · 0x81","1 · 0x82","2 · 0x83"),route) { route = it }
    Toggle("Allow temporary Android driver detachment if busy",takeover) { takeover = it }
    Hint(s.probeStatus.text)
    Action("Capture USB input",s.usbCapture.enabled) { main.captureUsb(route,takeover) }
    Heading("Export")
    Action("USB capture",s.exportProbe.enabled,main::exportUsb)
    Action("Wireless diagnostics",action = main::exportHapticTrace)
    Action("Local test report",action = main::saveLocalReport)
    Heading("Updates")
    Updates()
}

@Composable internal fun CompanionScreen.TouchPanel(status: String) {
    val accent = MaterialTheme.colorScheme.primary.toArgb()
    val pad = remember(accent,prefs.getBoolean("tapClick",false)) {
        TouchFeedbackView(main,accent).apply {
            contentDescription = "DualSense touchpad"
            setOnTouchListener(ControllerTouchpad(this,main.reports(),prefs.getBoolean("tapClick",false)))
        }
    }
    var battery by remember { mutableIntStateOf(-1) }
    var timing by remember { mutableStateOf("") }
    LaunchedEffect(Unit) {
        while (true) {
            battery = ui.getSystemService(BatteryManager::class.java).getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
            delay(30000)
        }
    }
    LaunchedEffect(Unit) {
        while (true) {
            val mode = latencyMode("latencyDisplay")
            timing = if (mode == 0) "" else LiveLatency.INSTANCE.headlines(mode == 2)
            delay(750)
        }
    }
    Column(Modifier.fillMaxSize().padding(horizontal = 12.dp)) {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            EdgeButton({ show("Settings") }) { Text("Settings") }
            EdgeButton(main::showDashboard) { Text("Home") }
            EdgeButton({ show("Disconnect?") }) { Text("Disconnect") }
            if (battery in 0..100) Hint("$battery%")
        }
        Hint(status)
        Hint(timing)
        key(pad) {
            AndroidView(factory = { pad },modifier = Modifier.fillMaxWidth().weight(1f)
                .background(MaterialTheme.colorScheme.surfaceContainer,RoundedCornerShape(14.dp)))
        }
        key(pad, prefs.getBoolean("virtualOptions",false)) { Row(Modifier.fillMaxWidth()) {
            @Composable fun RowScope.padKey(label: String, mask: Int, special: Boolean) {
                AndroidView(modifier = Modifier.weight(1f).height(58.dp),factory = { context ->
                    android.widget.Button(context).apply {
                        text = label
                        isAllCaps = false
                        setOnClickListener {
                            main.reports().panelButton(mask,special,true,if (LiveLatency.INSTANCE.enabled(1)) System.nanoTime() else 0,-1)
                            if (special && mask == 2) pad.flashClick()
                            postDelayed({ main.reports().panelButton(mask,special,false) },60)
                        }
                        setOnTouchListener { view,event ->
                            val action = event.actionMasked
                            if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                                val callback = if (LiveLatency.INSTANCE.enabled(1)) System.nanoTime() else 0L
                                val age = if (callback == 0L) -1L else (SystemClock.uptimeMillis() - event.eventTime) * 1_000_000L
                                val down = action == MotionEvent.ACTION_DOWN
                                view.isPressed = down
                                if (special && mask == 2) pad.setClickHeld(down)
                                main.reports().panelButton(mask,special,down,callback,age)
                            }
                            true
                        }
                    }
                })
            }
            padKey("Create",0x1000,false)
            padKey("PS",1,true)
            if (prefs.getBoolean("virtualOptions",false)) padKey("Options",0x2000,false)
            padKey("Pad click",2,true)
        } }
    }
}
