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

@Composable internal fun CompanionScreen.HapticsPage() {
    val drawing = remember { LocalControllerDrawing(main) }
    val ink = MaterialTheme.colorScheme.primary
    AndroidView(
        factory = { drawing },
        modifier = Modifier.fillMaxWidth().height(if (LocalConfiguration.current.screenHeightDp < 480) 108.dp else 144.dp),
        update = { it.accent(ink.toArgb()) })
    LaunchedEffect(drawing) {
        while (true) {
            drawing.display(main.reports().physicalState())
            kotlinx.coroutines.delay(50)
        }
    }
    GripMeters(false)
    Heading("Rendering")
    val expansion = remember { mutableStateOf(false) }
    RenderingSettings(expansion.value)
    HorizontalDivider()
    Mixer(expansion)
    HorizontalDivider()
    Heading("Local playback")
    Hint(main.studio.diagnosticHardware.text)
    if (main.studio.connect.enabled) Action("Initialize USB", action = main::connectUsb)
    if (main.studio.disconnect.enabled) Action("Disconnect USB", action = main::disconnectUsb)
    Text(main.studio.selectedCue.text, style = MaterialTheme.typography.bodyMedium)
    CueGrid()
    Hint(main.studio.selection.text)
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Action("Play selected",main.studio.start.enabled,main::playLocal)
        if (main.studio.stop.enabled) Action("Stop playback", action = main::stopLocal)
    }
    Waveforms()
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

@Composable internal fun CompanionScreen.TouchPanel(status: String) {
    val accent = MaterialTheme.colorScheme.primary.toArgb()
    val pad = remember(accent) {
        TouchFeedbackView(main,accent).apply {
            contentDescription = "DualSense touchpad"
            setOnTouchListener(ControllerTouchpad(this,main.reports(),true))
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
        AudioToggle("PC audio", "standaloneAudio", prefs.getBoolean("audio", false)) { ListeningAudio.enabled = it }
        if (ListeningAudio.enabled) AudioSettings()
        Hint(status)
        Hint(timing)
        key(pad) {
            Box(Modifier.fillMaxWidth().weight(1f)) {
                AndroidView(factory = { pad }, modifier = Modifier.matchParentSize()
                    .background(MaterialTheme.colorScheme.surfaceContainer,RoundedCornerShape(14.dp)))
                GripMeters(true)
            }
        }
        key(pad, prefs.getBoolean("virtualOptions",true)) { Row(Modifier.fillMaxWidth()) {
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
            if (prefs.getBoolean("virtualOptions",true)) {
                padKey("Create",0x1000,false)
                padKey("PS",1,true)
                padKey("Options",0x2000,false)
            }
            padKey("Pad click",2,true)
        } }
    }
}

// No gesture handlers. Draw over the existing pad without changing its coordinate space.
@Composable private fun GripMeters(vertical: Boolean) {
    val view = androidx.compose.ui.platform.LocalView.current
    val signal = remember { mutableLongStateOf(0L) }
    val accent = MaterialTheme.colorScheme.primary
    val track = MaterialTheme.colorScheme.outlineVariant
    LaunchedEffect(view) {
        while (true) {
            val visible = view.isShown && view.windowVisibility == android.view.View.VISIBLE
            signal.longValue = if (visible) dev.kishilab.diagnostics.PcmPlayback.takePeaks() else 0L
            delay(if (visible) 50L else 500L)
        }
    }
    @Composable fun Bar(left: Boolean, modifier: Modifier) {
        Canvas(modifier) {
            val value = signal.longValue
            val level = (if (left) (value ushr 32).toInt() else value.toInt()) / 32768f
            drawRect(track)
            if (vertical) drawRect(accent, androidx.compose.ui.geometry.Offset(0f,size.height * (1f-level)),
                size.copy(height = size.height * level))
            else drawRect(accent, size = size.copy(width = size.width * level))
        }
    }
    if (vertical) Row(Modifier.fillMaxSize(), horizontalArrangement = Arrangement.SpaceBetween) {
        Bar(true, Modifier.width(4.dp).fillMaxHeight())
        Bar(false, Modifier.width(4.dp).fillMaxHeight())
    } else Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Hint("Haptic signal · PCM peak")
        listOf(true,false).forEach { left ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(if (left) "Left grip" else "Right grip", Modifier.width(100.dp))
                Bar(left, Modifier.weight(1f).height(8.dp))
            }
        }
    }
}
