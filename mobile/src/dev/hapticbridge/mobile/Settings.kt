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
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import dev.kishilab.diagnostics.LiveLatency
import androidx.activity.ComponentDialog
import androidx.compose.ui.platform.ComposeView
import kotlinx.coroutines.delay
import kotlin.math.roundToInt

// Artemis owns the Activity. Only its existing HapticBridge action opens this dialog.
internal fun CompanionScreen.showArtemisMixer() {
    val dialog = ComponentDialog(ui)
    dialog.setContentView(ComposeView(dialog.context).apply {
        setContent {
            Theme {
                Surface {
                    Column(Modifier.padding(18.dp),verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Row(verticalAlignment=Alignment.CenterVertically) {
                            Box(Modifier.weight(1f)) { Heading("Haptic mixer") }
                            EdgeButton(dialog::dismiss) { Text(L("Done")) }
                        }
                        Column(Modifier.weight(1f,fill=false).verticalScroll(rememberScrollState())) { Mixer() }
                    }
                }
            }
        }
    })
    dialog.show()
}

@Composable internal fun Toggle(title: String, value: Boolean, enabled: Boolean = true, change: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().toggleable(value, enabled, Role.Switch, onValueChange = change), verticalAlignment = Alignment.CenterVertically) {
        Text(L(title), Modifier.weight(1f).padding(end = 12.dp), style = MaterialTheme.typography.bodyMedium)
        Switch(value, null, enabled = enabled, modifier = Modifier.heightIn(min = 48.dp))
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable internal fun Level(title: String, value: Int, enabled: Boolean = true, change: (Int) -> Unit) {
    val ink = if (enabled) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outline
    Column {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(L(title), Modifier.weight(1f), style = MaterialTheme.typography.labelLarge)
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

@Composable internal fun Choice(title: String, values: List<String>, index: Int, enabled: Boolean, change: (Int) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        EdgeButton(onClick = { open = true }, modifier = Modifier.fillMaxWidth(), enabled = enabled) {
            if (title in listOf("Controller renderer", "Font", "Language")) {
                Column(Modifier.fillMaxWidth()) {
                    Text(L(title))
                    Text(L(values[index.coerceIn(values.indices)]) + "  ▾", color = MaterialTheme.colorScheme.primary)
                }
            } else {
                Text(L(title), Modifier.weight(1f))
                Text(L(values[index.coerceIn(values.indices)]) + "  ▾", Modifier.weight(1f),
                    textAlign = TextAlign.End,color = MaterialTheme.colorScheme.primary)
            }
        }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            values.forEachIndexed { i, label ->
                DropdownMenuItem(text = { Text(L(label)) }, onClick = { change(i); open = false })
            }
        }
    }
}

/** Keep search results independent from the saved value. A filter never changes the preference. */
@Composable internal fun SearchAppearanceChoice(title:String, searchLabel:String, values:List<String>,
    index:Int, aliases:List<String> = values, change:(Int)->Unit) {
    var open by remember { mutableStateOf(false) }
    var query by remember { mutableStateOf("") }
    EdgeButton(onClick={ query="";open=true },modifier=Modifier.fillMaxWidth()) {
        Column(Modifier.fillMaxWidth()) {
            Text(L(title))
            Text(L(values[index.coerceIn(values.indices)])+"  ▾",color=MaterialTheme.colorScheme.primary)
        }
    }
    if(open) {
        val strings=LocalUiStrings.current
        val matches=values.indices.filter { i ->
            values[i].contains(query.trim(),ignoreCase=true) ||
            (strings[values[i]] ?: values[i]).contains(query.trim(),ignoreCase=true) ||
            aliases.getOrElse(i){""}.contains(query.trim(),ignoreCase=true)
        }
        AlertDialog(onDismissRequest={open=false}, title={Text(L(if(title=="Font")"Select font" else "Select language"))},
            text={
                Column(verticalArrangement=Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(query,{query=it},modifier=Modifier.fillMaxWidth(),
                        label={Text(L(searchLabel))},singleLine=true)
                    Column(Modifier.heightIn(max=260.dp).verticalScroll(rememberScrollState())) {
                        if(matches.isEmpty()) Hint("No matches")
                        matches.forEach { i ->
                            DropdownMenuItem(text={Text((if(i==index)"✓  " else "")+L(values[i]))},
                                onClick={change(i);open=false})
                        }
                    }
                }
            },confirmButton={TextButton(onClick={open=false}){Text(L("Cancel"))}})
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
    Heading("PC connection")
    Link("Saved PCs", "Pair, reconnect or manage saved hosts", mark = Mark.Monitor, action = main::connectionSettings)
    var requestGames by remember { mutableStateOf(RemoteGameHaptics.optIn(main)) }
    Toggle("Request PC game controls", requestGames) {
        requestGames=it; RemoteGameHaptics.setOptIn(main,it)
    }
    Hint("Takes effect after reconnecting. PC approval required; phone settings work offline.")
    Link("Game audio","PC audio playback and volume",mark=Mark.Sound) { show("Game audio") }
    Heading("Appearance")
    Choice("Theme",listOf("System","Light","Dark"),prefs.getInt("appearance",0)) { choose("appearance",it) }
    Choice("Accent",listOf("Violet","Blue","Green","Red","Orange","Graphite","Lagoon"),prefs.getInt("accent",6)) { choose("accent",it) }
    SearchAppearanceChoice("Font","Search fonts",FontNames,fontChoice) { choose(FONT_PREFERENCE,it) }
    SearchAppearanceChoice("Language","Search languages",LanguageNames,languageChoice, listOf("system automatic default 跟随系统","English 英语 英文 en","Chinese Mandarin Simplified Chinese 中文 汉语 zh zh-Hans")) { choose(LANGUAGE_PREFERENCE,it) }
    Hint("Some advanced diagnostics and third-party screens use English.")
    Text("Aa · HapticBridge 0123 · 触觉反馈",style=MaterialTheme.typography.titleMedium)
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
    Link("Latency diagnostics","Measure controller input and haptic output",mark=Mark.Latency) { latency() }
    if (ui is MainActivity) {
        Heading("Updates")
        Updates()
    }
    Heading("Support")
    Action("Export diagnostic report") {
        val share = android.content.Intent(android.content.Intent.ACTION_SEND).setType("text/plain")
            .putExtra(android.content.Intent.EXTRA_TEXT, SessionEvents.report())
        main.startActivity(android.content.Intent.createChooser(share, "Export diagnostic report"))
    }
}

@Composable internal fun CompanionScreen.Updates() {
    val state = main.studio
    Hint("HapticBridge " + main.versionName())
    Choice("Channel",listOf("Stable releases","Stable and prereleases"),state.channel.value, main::changeChannel)
    Hint(state.updateStatus.text)
    Action("Check for updates", state.updateCheck.enabled) { main.checkForUpdates(true) }
}

@Composable internal fun CompanionScreen.Mixer(
    expansion: MutableState<Boolean> = remember { mutableStateOf(false) },
    beforeAdvanced: @Composable () -> Unit = {},
    rendererAdvanced: @Composable () -> Unit = {}
) {
    val activity = ui as? MainActivity
    var strength by remember { mutableIntStateOf(prefs.getInt("strength", 100)) }
    var left by remember { mutableIntStateOf(prefs.getInt("left",100)) }
    var right by remember { mutableIntStateOf(prefs.getInt("right",100)) }
    fun applyLevels() {
        prefs.edit().putInt("strength",strength).putInt("left",left).putInt("right",right).apply()
        if (activity == null) StreamingService.updateStrength(strength) else activity.setStrength(strength)
        StreamingService.updateGrips(left,right)
    }
    var advanced by expansion
    Level("Controller strength", strength) { strength = it; applyLevels() }
    beforeAdvanced()
    Action(if (advanced) "Advanced customization  ⌃" else "Advanced customization  ⌄") { advanced = !advanced }
    if (!advanced) return
    rendererAdvanced()
    Heading("Grip balance")
    Level("Left grip", left) { left = it; applyLevels() }
    Level("Right grip", right) { right = it; applyLevels() }
    Action("Reset grip balance") { left = 100; right = 100; applyLevels() }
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
                    OutlinedTextField(name,{ name = it.take(32) },label = { Text(L("Name when saving")) },singleLine = true)
                }
            }, confirmButton = {
                EdgeButton({
                    prefs.edit().putInt(key,(strength shl 16) or (left shl 8) or right)
                        .putString(key+"Name",name.trim().ifEmpty { slot }).apply()
                    revision++
                    slot = ""
                }) { Text(L(if (valid) "Overwrite" else "Save")) }
            }, dismissButton = {
                EdgeButton({ slot = "" }) { Text(L("Cancel")) }
                if (valid) EdgeButton({ strength = a; left = b; right = c; applyLevels(); slot = "" }) { Text(L("Apply")) }
            })
    }
    if (RenderingMode.selected != RenderingMode.V2) return
    Heading("V2 Pro sensitivity")
    var sensitivity by remember { mutableIntStateOf(StreamingService.nativeSensitivity(ui).ordinal) }
    Choice("Sensitivity",listOf("Low","Medium","High"),sensitivity) {
        sensitivity = it
        prefs.edit().putInt("nativeSensitivity",it).apply()
    }
    Hint("Applies on the next session or controller test.")
    Preference("Link controller output to phone media volume","linkNativeMasterToMedia")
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
    Level("PC audio on phone",volume) {
        volume = it
        prefs.edit().putInt("volume",it).apply()
        ListeningAudio.volume = it
    }
}

@Composable internal fun CompanionScreen.RenderingSettings() {
    val modes = remember { RenderingMode.values().toList() }
    val selected = modeIndex
    var dismissed by remember { mutableStateOf(prefs.getString("dismissedRenderingWarning", "")) }
    val controller = identified ?: prefs.getString("lastController", null)
    val warning = RenderingMode.warning(modes[selected], controller)
    val warningKey = modes[selected].name + "|" + controller
    Choice("Controller renderer", modes.map { it.profile + " · " + it.label }, selected, modeEnabled) { index ->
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
                Text(L(warning), color = MaterialTheme.colorScheme.onErrorContainer, style = MaterialTheme.typography.bodyMedium)
                EdgeButton({
                    dismissed = warningKey
                    prefs.edit().putString("dismissedRenderingWarning", warningKey).apply()
                }) { Text(L("Dismiss")) }
            }
        }
    }
    if (main.needsSensaApproval()) Action("Enable hardware output", main.canChangeSensa(), main::confirmSensa)
}

@Composable internal fun CompanionScreen.RendererAdvancedSettings() {
    val controller = identified ?: prefs.getString("lastController", null)
    if (RenderingMode.values()[modeIndex] == RenderingMode.UNIVERSAL) {
        if (identified == "V2 Pro" || identified == null && controller == "V2 Pro") {
            var target by remember { mutableIntStateOf(RenderingMode.preview.ordinal) }
            val targets = dev.kishilab.diagnostics.SensaPreviewTarget.values()
            Choice("Reconstruction preview target", targets.map { it.label }, target) {
                if (main.canChangeSensa()) {
                    target = it
                    RenderingMode.preview = targets[it]
                    prefs.edit().putString("previewTarget", targets[it].name).apply()
                }
            }
            Hint("Preview targets apply software limits to V2 Pro PCM. Physical output on other controllers remains unverified.")
        }
    }
}
