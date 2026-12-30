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
    Heading("Controller")
    val drawing = remember { KishiControllerDrawing(main) }
    val palette = MaterialTheme.colorScheme
    AndroidView(
        factory = { drawing },
        modifier = Modifier.fillMaxWidth().height(if (LocalConfiguration.current.screenHeightDp < 480) 108.dp else 144.dp),
        update = { it.colors(palette.surfaceVariant.toArgb(),palette.surfaceContainerHighest.toArgb(),palette.onSurface.toArgb(),palette.primary.toArgb(),palette.surfaceContainerLowest.toArgb()) })
    LaunchedEffect(drawing) {
        while (true) {
            drawing.display(main.reports().physicalState())
            kotlinx.coroutines.delay(50)
        }
    }
    Heading("Controller haptics")
    Hint("Phone settings · independent of PC game haptics.")
    val expansion = remember { mutableStateOf(false) }
    Mixer(expansion, beforeAdvanced = {
        RenderingSettings()
        Heading("Controller calibration")
        Hint(if(main.studio.calibrationSaved.checked) "Saved calibration for this controller and renderer." else "No calibration for this controller and renderer. Defaults are active.")
        Action("Calibrate controller",main.studio.calibrationAvailable.enabled,main::openCalibration)
        Hint("Initialize USB and disconnect wireless play before calibration.")
        Heading("Live grip levels")
        GripMeters(false)
        Action("Local diagnostics") { show("Local diagnostics") }
        HorizontalDivider()
    }, rendererAdvanced = { RendererAdvancedSettings() })
}

/** The diagnostic tools retain their own scrollable, dismissible panel.
 * Haptics remains the underlying page so live readiness is still updated. */
@Composable internal fun CompanionScreen.LocalDiagnostics() {
    Heading("Controller test playback")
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
    Heading("Local reports")
    Action("Latency diagnostics", !main.studio.stop.enabled, action={latency()})
    Action("Save local test report", action=main::saveLocalReport)
    Action("Export haptic trace", action=main::exportHapticTrace)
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
                chosen = state.selectedCue.text == "Selected: Sweep") { Text(L("Sweep")) }
            EdgeButton(main::chooseLocalFrequency, Modifier.weight(1f), state.cues.enabled) { Text(L("Test frequency")) }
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
    val palette = MaterialTheme.colorScheme
    val wide = LocalConfiguration.current.let { it.screenWidthDp >= 570 && it.screenWidthDp > it.screenHeightDp }
    val extras = prefs.getBoolean("virtualOptions",true)
    @Composable fun padKey(label: String, mask: Int, special: Boolean, modifier: Modifier) {
        val fill = palette.surfaceContainer.toArgb()
        val outline = palette.outlineVariant.toArgb()
        val pressed = palette.primaryContainer.toArgb()
        key(pad, label, fill) {
            AndroidView(modifier = modifier.height(52.dp),factory = { context ->
                android.widget.Button(context, null, 0).apply {
                    text = label
                    isAllCaps = false
                    gravity = android.view.Gravity.CENTER
                    setTypeface(typeface, android.graphics.Typeface.BOLD)
                    textSize = 14f
                    setTextColor(accent)
                    setPadding(0,0,0,0)
                    val density = resources.displayMetrics.density
                    fun skin(color: Int, line: Int) = android.graphics.drawable.GradientDrawable().apply {
                        cornerRadius = 12 * density
                        setColor(color)
                        setStroke(density.toInt().coerceAtLeast(1),line)
                    }
                    background = android.graphics.drawable.StateListDrawable().apply {
                        addState(intArrayOf(android.R.attr.state_pressed),skin(pressed,accent))
                        addState(intArrayOf(),skin(fill,outline))
                    }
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
    }
    Box(Modifier.fillMaxSize()) {
        GripMeters(true)
        Column(Modifier.fillMaxSize().padding(horizontal = 12.dp, vertical = 6.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)) {
            FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text("●  " + status.ifBlank { "Connected" } + if (battery >= 0) "   $battery%" else "",
                    Modifier.align(Alignment.CenterVertically).padding(end = 4.dp),
                    color = palette.primary,style = MaterialTheme.typography.labelLarge)
                EdgeButton({ show("Game audio") }) { Text(L(if (ListeningAudio.enabled) "Audio on" else "Audio off")) }
                EdgeButton({ show("Haptic mixer") }) { Text(L("Haptics")) }
                EdgeButton({ show("Settings") }) { Text(L("Settings")) }
                EdgeButton(main::showDashboard) { Text(L("Home")) }
                EdgeButton({ show("Disconnect?") }) { Text(L("Disconnect")) }
            }
            Row(Modifier.fillMaxWidth().weight(1f),verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(9.dp)) {
                if (wide && extras) Column(Modifier.width(84.dp),verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    padKey("Create",0x1000,false,Modifier.fillMaxWidth())
                    padKey("PS",1,true,Modifier.fillMaxWidth())
                }
                Box(Modifier.weight(1f).fillMaxHeight().background(palette.surfaceContainer,RoundedCornerShape(16.dp))
                    .border(1.dp,palette.outlineVariant,RoundedCornerShape(16.dp))) {
                    Canvas(Modifier.matchParentSize()) {
                        val pitch = 18.dp.toPx()
                        for (x in 1 until (size.width/pitch).toInt())
                            for (y in 1 until (size.height/pitch).toInt())
                                drawCircle(palette.primary.copy(alpha=.17f),1.dp.toPx(),androidx.compose.ui.geometry.Offset(x*pitch,y*pitch))
                    }
                    Text(L("Touchpad"),Modifier.padding(12.dp),style=MaterialTheme.typography.labelMedium,color=palette.onSurfaceVariant)
                    AndroidView(factory = { pad },modifier = Modifier.matchParentSize())
                }
                if (wide) Column(Modifier.width(84.dp),verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (extras) padKey("Options",0x2000,false,Modifier.fillMaxWidth())
                    padKey("Pad click",2,true,Modifier.fillMaxWidth())
                }
            }
            if (!wide) Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(5.dp)) {
                if (extras) {
                    padKey("Create",0x1000,false,Modifier.weight(1f))
                    padKey("PS",1,true,Modifier.weight(1f))
                    padKey("Options",0x2000,false,Modifier.weight(1f))
                }
                padKey("Pad click",2,true,Modifier.weight(1f))
            }
            if (timing.isNotBlank()) Text(timing, style=MaterialTheme.typography.labelSmall,maxLines=2,
                modifier=Modifier.clickable { show("Latency") })
        }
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
            val level = (if (left) (value ushr 32).toInt() else value.toInt()) / dev.kishilab.diagnostics.PcmStrength.FULL_SCALE.toFloat()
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
                Text(L(if (left) "Left grip" else "Right grip"), Modifier.width(100.dp))
                Bar(left, Modifier.weight(1f).height(8.dp))
            }
        }
    }
}
