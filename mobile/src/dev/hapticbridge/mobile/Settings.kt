package dev.hapticbridge.mobile

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.foundation.selection.toggleable
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import dev.kishilab.diagnostics.LiveLatency
import androidx.activity.ComponentDialog
import androidx.compose.ui.platform.ComposeView
import kotlinx.coroutines.delay
import kotlin.math.roundToInt

// Artemis owns the Activity. Only its existing HapticBridge action opens this dialog.
internal fun CompanionScreen.showArtemisMixer() {
    val modeAtOpen = RenderingMode.selected
    val dialog = ComponentDialog(ui)
    dialog.setContentView(ComposeView(dialog.context).apply {
        setContent {
            Theme {
                Surface {
                    Column(Modifier.verticalScroll(rememberScrollState()).padding(18.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Heading("Haptic mixer")
                        Mixer(artemisMode = modeAtOpen)
                        Action("Done", action = dialog::dismiss)
                    }
                }
            }
        }
    })
    dialog.show()
}

@Composable internal fun Toggle(title: String, value: Boolean, enabled: Boolean = true, change: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().toggleable(value, enabled, Role.Switch, onValueChange = change), verticalAlignment = Alignment.CenterVertically) {
        Text(title, Modifier.weight(1f).padding(end = 12.dp), style = MaterialTheme.typography.bodyMedium)
        Switch(value, null, enabled = enabled, modifier = Modifier.heightIn(min = 48.dp))
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable internal fun Level(title: String, value: Int, enabled: Boolean = true, change: (Int) -> Unit) {
    val ink = if (enabled) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outline
    Column {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(title, Modifier.weight(1f), style = MaterialTheme.typography.labelLarge)
            Text("$value%", color = ink, style = MaterialTheme.typography.labelLarge)
        }
        Slider(value.toFloat(), { change(it.roundToInt()) }, modifier = Modifier.semantics { contentDescription = title },
            valueRange = 0f..100f, enabled = enabled,
            thumb = { Box(Modifier.size(20.dp).background(ink, RoundedCornerShape(10.dp))) },
            track = {
                Box(Modifier.fillMaxWidth().height(6.dp).background(MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(3.dp))) {
                    Box(Modifier.fillMaxHeight().fillMaxWidth(value / 100f).background(ink, RoundedCornerShape(3.dp)))
                }
            })
    }
}

@Composable internal fun Choice(title: String, values: List<String>, index: Int, change: (Int) -> Unit) =
    Choice(title, values, index, true, change)

@Composable internal fun Choice(title: String, values: List<String>, index: Int, enabled: Boolean, change: (Int) -> Unit) =
    Choice(title, values, index, enabled, { true }, change)

@Composable internal fun Choice(title: String, values: List<String>, index: Int, enabled: Boolean,
                               optionEnabled: (Int) -> Boolean, change: (Int) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        EdgeButton(onClick = { open = true }, modifier = Modifier.fillMaxWidth(), enabled = enabled) {
            if (title == "Rendering mode") {
                Column(Modifier.fillMaxWidth()) {
                    Text(title)
                    Text(values[index.coerceIn(values.indices)] + "  ▾", color = MaterialTheme.colorScheme.primary)
                }
            } else {
                Text(title, Modifier.weight(1f))
                Text(values[index.coerceIn(values.indices)] + "  ▾", color = MaterialTheme.colorScheme.primary)
            }
        }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            values.forEachIndexed { i, label ->
                DropdownMenuItem(text = { Text(label) }, enabled = optionEnabled(i),
                    onClick = { if (optionEnabled(i)) { change(i); open = false } })
            }
        }
    }
}

@Composable private fun CompanionScreen.Preference(title: String, name: String, initial: Boolean = false,
                                                 enabled: Boolean = true, apply: (Boolean) -> Unit = {}) {
    var checked by remember { mutableStateOf(prefs.getBoolean(name, initial)) }
    Toggle(title, checked, enabled) {
        checked = it
        prefs.edit().putBoolean(name,it).apply()
        apply(it)
    }
}

@Composable internal fun CompanionScreen.Settings() {
    Action("Export diagnostic report") {
        val share = android.content.Intent(android.content.Intent.ACTION_SEND).setType("text/plain")
            .putExtra(android.content.Intent.EXTRA_TEXT, SessionEvents.report())
        main.startActivity(android.content.Intent.createChooser(share, "Export diagnostic report"))
    }
    Heading("Appearance")
    Choice("Theme",listOf("System","Light","Dark"),prefs.getInt("appearance",0)) { choose("appearance",it) }
    Choice("Accent",listOf("Violet","Blue","Green","Red","Orange","Graphite","Lagoon"),prefs.getInt("accent",6)) { choose("accent",it) }
    HotspotSettings()
    Heading("Touchpad and motion")
    Preference("PlayStation specific buttons","virtualOptions",true)
    Preference("Gyroscope","gyro",true,main.motion.hasGyroscope()) { main.refreshMotion() }
    Preference("Accelerometer","accel",true,main.motion.hasAccelerometer()) { main.refreshMotion() }
    var brightness by remember { mutableIntStateOf(prefs.getInt("brightness", 100)) }
    Level("Touchpad brightness",brightness) {
        brightness = it
        prefs.edit().putInt("brightness",it).apply()
        main.updateBrightness()
    }
    Heading("Timing")
    var mode by remember { mutableIntStateOf(latencyMode("latencyDisplay")) }
    Choice("Latency overlay",listOf("Off","Compact","Detailed"),mode) {
        mode = it
        choose("latencyDisplay",it)
        main.refreshMotion()
    }
    if (ui is MainActivity) {
        Heading("Updates")
        Updates()
    }
}

@Composable private fun CompanionScreen.HotspotSettings() {
    val chinese = androidx.compose.ui.platform.LocalConfiguration.current.locales[0].language == "zh"
    var hotspotPolicy by remember { mutableIntStateOf(DirectRoute.hotspotPolicy(prefs)) }
    Heading(if (chinese) "连接" else "Connection")
    Choice(if (chinese) "电脑热点" else "PC hotspot",
        if (chinese) listOf("跟随电脑", "允许", "禁止")
        else listOf("Follow PC", "Allow", "Block"), hotspotPolicy) {
        hotspotPolicy = it
        DirectRoute.setHotspotPolicy(ui, it)
    }
    Hint(if (chinese) when (hotspotPolicy) {
        DirectRoute.BLOCK_HOTSPOT -> "禁止新的电脑热点请求，保留普通网络连接。当前热点会话在重新连接时结束。"
        DirectRoute.ALLOW_HOTSPOT -> "允许已配对电脑发出的热点请求。不会强制开启电脑热点。"
        else -> "跟随当前已配对电脑的热点设置。仅当电脑提供热点时请求连接。"
    } else when (hotspotPolicy) {
        DirectRoute.BLOCK_HOTSPOT -> "Reject new PC hotspot requests. A current hotspot session is kept until reconnection; ordinary network connections remain available."
        DirectRoute.ALLOW_HOTSPOT -> "Allow hotspot requests from the connected PC when offered. This cannot turn on a disabled PC hotspot."
        else -> "Follow the connected PC's hotspot setting. Only request a connection when that PC offers one."
    })
}

@Composable internal fun CompanionScreen.Updates() {
    val state = main.studio
    Hint("HapticBridge " + main.versionName())
    Choice("Channel",listOf("Stable releases","Stable and prereleases"),state.channel.value, main::changeChannel)
    Hint(state.updateStatus.text)
    Action("Check for updates", state.updateCheck.enabled) { main.checkForUpdates(true) }
}

@Composable internal fun CompanionScreen.Mixer(expansion: MutableState<Boolean> = remember { mutableStateOf(false) },
                                               artemisMode: RenderingMode? = null) {
    val activity = ui as? MainActivity
    val mode = if (activity != null) RenderingMode.values()[modeIndex] else artemisMode ?: remember { RenderingMode.selected }
    var strength by remember { mutableIntStateOf(prefs.getInt("strength", 100)) }
    var left by remember { mutableIntStateOf(prefs.getInt("left",100)) }
    var right by remember { mutableIntStateOf(prefs.getInt("right",100)) }
    fun applyLevels() {
        prefs.edit().putInt("strength",strength).putInt("left",left).putInt("right",right).apply()
        if (activity == null) StreamingService.updateStrength(strength) else activity.setStrength(strength)
        StreamingService.updateGrips(left,right)
    }
    var advanced by expansion
    Level("Haptic strength", strength) { strength = it; applyLevels() }
    Action(if (advanced) "Advanced customization  ⌃" else "Advanced customization  ⌄") { advanced = !advanced }
    if (!advanced) return
    Heading("Grip balance")
    Level("Left grip", left) { left = it; applyLevels() }
    Level("Right grip", right) { right = it; applyLevels() }
    Action("Reset grip balance") { left = 100; right = 100; applyLevels() }
    if (mode != RenderingMode.V2) HapticResponseCurveSettings(prefs, mode)
    Heading("Digital presets")
    var slot by remember { mutableStateOf("") }
    var revision by remember { mutableIntStateOf(0) }
    key(revision) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            for (letter in listOf("A","B","C")) {
                val title = prefs.getString("digitalPreset" + letter + "Name",letter) ?: letter
                EdgeButton({ slot = letter }, Modifier.weight(1f)) { Text(title, maxLines = 2) }
            }
        }
    }
    if (slot.isNotEmpty()) {
        val key = "digitalPreset" + slot
        val saved = prefs.getInt(key,-1)
        val a = saved shr 16
        val b = saved shr 8 and 255
        val c = saved and 255
        val valid = a in 0..100 && b <= 100 && c <= 100
        var name by remember { mutableStateOf(prefs.getString(key+"Name",slot) ?: slot) }
        AlertDialog(onDismissRequest = { slot = "" }, title = { Text("Preset $slot") },
            text = {
                Column {
                    Hint("Current   $strength% · L $left% · R $right%")
                    if (valid) Hint("Saved   $a% · L $b% · R $c%")
                    OutlinedTextField(name,{ name = it.take(32) },label = { Text("Name when saving") },singleLine = true)
                }
            }, confirmButton = {
                EdgeButton({
                    prefs.edit().putInt(key,(strength shl 16) or (left shl 8) or right)
                        .putString(key+"Name",name.trim().ifEmpty { slot }).apply()
                    revision++
                    slot = ""
                }) { Text(if (valid) "Overwrite" else "Save") }
            }, dismissButton = {
                EdgeButton({ slot = "" }) { Text("Cancel") }
                if (valid) EdgeButton({ strength = a; left = b; right = c; applyLevels(); slot = "" }) { Text("Apply") }
            })
    }
    if (mode != RenderingMode.V2) return
    Heading("V2 Pro sensitivity")
    var sensitivity by remember { mutableIntStateOf(StreamingService.nativeSensitivity(ui).ordinal) }
    Choice("Sensitivity",listOf("Low","Medium","High"),sensitivity) {
        sensitivity = it
        prefs.edit().putInt("nativeSensitivity",it).apply()
    }
    Hint("Applies on next session or local playback. Independent master request " + StreamingService.DEFAULT_NATIVE_MASTER + ".")
    Preference("Use Android media volume for firmware master","linkNativeMasterToMedia")
}

@Composable internal fun CompanionScreen.Timing() {
    val timing = LiveLatency.INSTANCE
    var input by remember { mutableStateOf(timing.selected == 0 || timing.selected and LiveLatency.INPUT != 0) }
    var haptic by remember { mutableStateOf(timing.selected == 0 || timing.selected and LiveLatency.HAPTIC != 0) }
    var summary by remember { mutableStateOf(timing.summary(false)) }
    LaunchedEffect(Unit) {
        while (true) { delay(1200); summary = timing.summary(false) }
    }
    Toggle("Controller input",input) { input = it }
    Toggle("Haptic output",haptic) { haptic = it }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Action("Start",input || haptic) {
            timing.selected = (if (input) LiveLatency.INPUT else 0) or (if (haptic) LiveLatency.HAPTIC else 0)
            summary = timing.summary(false)
        }
        Action("Stop") { timing.selected = 0; summary = timing.summary(false) }
        Action("Reset") { timing.reset(); summary = timing.summary(false) }
    }
    Hint(summary)
    Action("Export latency",action = main::exportLatency)
}

@Composable internal fun CompanionScreen.AudioToggle(
    title: String, key: String, initial: Boolean, apply: (Boolean) -> Unit
) {
    var value by remember(key) { mutableStateOf(prefs.getBoolean(key, initial)) }
    Toggle(title, value) {
        value = it
        prefs.edit().putBoolean(key, it).apply()
        apply(it)
    }
}

@Composable internal fun CompanionScreen.AudioSettings() {
    var volume by remember { mutableIntStateOf(prefs.getInt("volume", 70)) }
    Level("PC display volume",volume) {
        volume = it
        prefs.edit().putInt("volume",it).apply()
        ListeningAudio.volume = it
    }
}

@Composable internal fun CompanionScreen.RenderingSettings(advanced: Boolean) {
    val modes = remember { RenderingMode.values().toList() }
    val selected = modeIndex
    var dismissed by remember { mutableStateOf(prefs.getString("dismissedRenderingWarning", "")) }
    val controller = identified ?: prefs.getString("lastController", null)
    val warning = RenderingMode.warning(modes[selected], controller)
    val warningKey = modes[selected].name + "|" + controller
    Choice("Rendering mode", modes.map { it.label + " - " + it.profile }, selected, modeEnabled) { index ->
        main.selectRenderingMode(index)
    }
    if (activeOutput.isNotEmpty()) Hint(activeOutput)
    if (!modeEnabled) Hint("Wait for local playback or setup to finish.")
    if (controller != null) {
        val firmware = if (controller == prefs.getString("lastController", null)) prefs.getString("lastFirmware", null) else null
        Hint((if (identified != null) "Connected  " else "Last connected  ") + controller +
            (if (firmware != null) " · reported firmware " + firmware else ""))
    }
    if (warning != null && dismissed != warningKey) {
        Surface(color = MaterialTheme.colorScheme.errorContainer, shape = RoundedCornerShape(10.dp)) {
            Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(warning, color = MaterialTheme.colorScheme.onErrorContainer, style = MaterialTheme.typography.bodyMedium)
                EdgeButton({
                    dismissed = warningKey
                    prefs.edit().putString("dismissedRenderingWarning", warningKey).apply()
                }) { Text("Dismiss") }
            }
        }
    }
    if (main.needsSensaApproval()) Action("Enable hardware output", main.canChangeSensa(), main::confirmSensa)
    if (modes[selected] == RenderingMode.UNIVERSAL) {
        if (advanced && (identified == "V2 Pro" || identified == null && controller == "V2 Pro")) {
            var target by remember { mutableIntStateOf(RenderingMode.preview.ordinal) }
            val targets = dev.kishilab.diagnostics.SensaPreviewTarget.values()
            val canSelect = previewEnabled
            // Keep the menu inspectable even when only the current selection is available.
            Choice("Reconstruction preview target", targets.map { it.label }, target, true,
                { index -> RenderingMode.previewChoiceEnabled(index, target, canSelect) }) { index ->
                if (index != target && previewEnabled && main.previewSelected() && main.canChangeSensa()) {
                    target = index
                    RenderingMode.preview = targets[index]
                    prefs.edit().putString("previewTarget", targets[index].name).apply()
                }
            }
            if (!canSelect) Hint(if (identified == null) "Connect compatible V2 Pro to change the preview target."
                else "Connect compatible V2 Pro and stop wireless/local playback or setup to change the preview target.")
            Hint("Preview targets apply software limits to V2 Pro PCM. Physical output on other controllers remains unverified.")
        }
    }
}
