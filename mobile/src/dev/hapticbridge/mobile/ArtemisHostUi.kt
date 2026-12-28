package dev.hapticbridge.mobile

import android.app.Activity
import androidx.compose.foundation.selection.selectable
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import android.content.Context
import android.graphics.BitmapFactory
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.ComposeView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay

data class ArtemisHostRow(val id: String, val name: String, val status: String,
    val online: Boolean, val paired: Boolean, val running: Boolean)

/** Presents the upstream host manager using the companion's Compose theme. */
class ArtemisHostUi(private val activity: Activity, private val actions: Actions) {
    fun interface Actions { fun action(id: String, action: String) }
    private val theme = CompanionScreen(activity)
    private var hosts by mutableStateOf(emptyList<ArtemisHostRow>())
    private val preferences = activity.getSharedPreferences("appearance_and_features", Context.MODE_PRIVATE)
    val view = ComposeView(activity).apply {
        setContent {
            theme.Theme {
                var gameHaptics by remember { mutableStateOf(false) }
                Surface(Modifier.fillMaxSize()) {
                    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 6.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            EdgeButton({ actions.action("", "dashboard") }) { Text("Back") }
                            Text("Stream to phone", Modifier.weight(1f).padding(start = 12.dp),
                                style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
                        }
                        HorizontalDivider()
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Action("Add host") { actions.action("", "add") }
                            Action("Stream settings") { actions.action("", "settings") }
                            Action("Streaming profiles") { actions.action("", "profiles") }
                        }
                        var audio by remember { mutableStateOf(preferences.getBoolean("artemisAudio", true)) }
                        Toggle("Play PC audio", audio) {
                            audio = it
                            preferences.edit().putBoolean("artemisAudio", it).apply()
                            ArtemisAudio.enabled = it
                        }
                        HorizontalDivider()
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Box(Modifier.weight(1f)) { Heading("Hosts") }
                            var refreshing by remember { mutableStateOf(false) }
                            if (discoveryState == 1) CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp)
                            IconButton(onClick = {
                                if (!refreshing) {
                                    refreshing = true
                                    actions.action("", "retry")
                                }
                            }, enabled = !refreshing, modifier = Modifier.size(48.dp).semantics {
                                contentDescription = "Refresh hosts"
                            }) { Glyph(Mark.Refresh, MaterialTheme.colorScheme.primary) }
                        }
                        Column(Modifier.fillMaxWidth()) {
                            Hint(when (discoveryState) {
                                1 -> "Searching the local network for Apollo hosts…"
                                2 -> "Local discovery failed. Check Wi-Fi and refresh."
                                else -> "Host discovery is paused."
                            })
                            hosts.forEach { host ->
                                key(host.id) { Host(host, { gameHaptics = true }) }
                                HorizontalDivider()
                            }
                        }
                        if (gameHaptics) GameHapticsDialog(activity, { gameHaptics = false })
                    }
                }
            }
        }
    }
    private var discoveryState by mutableStateOf(0)
    fun discovery(state: Int) { discoveryState = state }
    fun update(rows: List<ArtemisHostRow>) { hosts = rows }

    @Composable private fun Host(host: ArtemisHostRow, onHaptics: () -> Unit) {
        var menu by remember { mutableStateOf(false) }
        Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f).clickable { actions.action(host.id, "open") }.padding(vertical = 8.dp)) {
                Text(host.name, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Medium)
                Hint(host.status)
            }
            Box {
                EdgeButton({ menu = true }) { Text("Manage") }
                DropdownMenu(menu, { menu = false }) {
                    val options = buildList {
                        if (host.online && host.paired) {
                            add("games" to "Open games")
                            add("haptics" to "PC game library")
                            add("hidden" to "Show hidden games")
                            if (host.running) { add("resume" to "Resume"); add("quit" to "Quit game") }
                            add("unpair" to "Unpair")
                        } else if (host.online) {
                            add("pair" to "Pair")
                            add("otp" to "Pair with passphrase")
                        } else add("wake" to "Wake on LAN")
                        add("management" to "Host management")
                        add("network" to "Test network")
                        add("details" to "Details")
                        add("delete" to "Remove host")
                    }
                    options.forEach { (id, title) ->
                        DropdownMenuItem(text = { Text(title) }, onClick = {
                            menu = false
                            if (id == "haptics") onHaptics() else actions.action(host.id, id)
                        })
                    }
                }
            }
        }
    }
}

@Composable
internal fun GameHapticsDialog(context: Context, close: () -> Unit) {
    var selectedId by remember { mutableStateOf<String?>(null) }
    var catalog by remember { mutableStateOf(RemoteGameHaptics.catalog()) }
    var ready by remember { mutableStateOf(RemoteGameHaptics.ready()) }
    var truncated by remember { mutableStateOf(RemoteGameHaptics.truncated()) }
    var query by remember { mutableStateOf("") }
    val strengths = remember { mutableStateMapOf<String, Float>() }
    val modes = remember { mutableStateMapOf<String, Boolean>() }
    var result by remember { mutableStateOf("") }
    var optedIn by remember { mutableStateOf(RemoteGameHaptics.optIn(context)) }
    LaunchedEffect(Unit) {
        while (true) {
            catalog = RemoteGameHaptics.catalog()
            ready = RemoteGameHaptics.ready()
            truncated = RemoteGameHaptics.truncated()
            if (selectedId != null && catalog.none { it.id == selectedId }) {
                selectedId = null
                result = "The game is no longer available in the shared library. Check Windows approvals."
            }
            (strengths.keys + modes.keys).filter { key -> catalog.none { it.id==key } }.forEach { strengths.remove(it); modes.remove(it) }
            delay(500)
        }
    }
    val selected = catalog.firstOrNull { it.id == selectedId }
    val hostStrength = selected?.currentStrength?.takeIf { it in 0..100 }
    val hostMode = selected?.currentMode?.takeIf { it in 0..3 }
    val draftStrength = selected?.let { strengths[it.id] } ?: hostStrength?.let { it/100f }
    val draftSpatial = selected?.let { modes[it.id] } ?: when(hostMode) { 0 -> false; 1 -> true; else -> null }
    val edited = selected?.let { strengths.containsKey(it.id)||modes.containsKey(it.id) } == true
    val canApply = ready && selected != null && draftStrength != null && draftSpatial != null && edited
    fun modeName(mode: Int?) = when(mode) {
        0 -> "Spatial off"
        1 -> "Wireless spatial"
        2 -> "Local spatial"
        3 -> "Legacy V1"
        else -> "Unknown"
    }
    val filtered = catalog.filter { it.title.contains(query.trim(), ignoreCase = true) }
    fun back() {
        if (selectedId == null) close() else {
            selectedId = null
            result = ""
        }
    }
    Dialog(onDismissRequest = ::back, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        val focus = LocalFocusManager.current
        val listScroll = rememberScrollState()
        val detailsScroll = rememberScrollState()
        Surface(Modifier.imePadding().padding(12.dp).widthIn(max = 600.dp).fillMaxWidth(),
            shape = RoundedCornerShape(24.dp), color = MaterialTheme.colorScheme.surfaceContainer) {
            Column(Modifier.verticalScroll(if (selected == null) listScroll else detailsScroll).padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(selected?.title ?: "PC game library", Modifier.weight(1f),
                        style = MaterialTheme.typography.titleLarge)
                    TextButton(onClick = ::back) { Text(if (selected == null) "Done" else "Back") }
                }
                if (result.isNotEmpty()) Text(result, Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                    color = MaterialTheme.colorScheme.primary)
                if (selected == null) {
                    Text(if (ready) "Connected · ${catalog.size} approved" else "Waiting for game controls from Windows.")
                    if (truncated) Hint("Only part of the library fits this connection. Manage approvals on Windows.")
                    if (catalog.isEmpty()) {
                        Hint("Enable controls below and reconnect. On Windows, open Game library and approve this phone for each game.")
                    } else {
                        OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth(),
                            label = { Text("Find a game") }, singleLine = true)
                        if (filtered.isEmpty()) Text("No matching games.")
                    }
                    filtered.forEach { game ->
                        key(game.id) {
                            Surface(onClick = {
                                focus.clearFocus()
                                selectedId = game.id
                                result = ""
                            }, shape = RoundedCornerShape(14.dp), color = MaterialTheme.colorScheme.surface) {
                                Row(Modifier.fillMaxWidth().heightIn(min = 64.dp).padding(14.dp),
                                    verticalAlignment = Alignment.CenterVertically) {
                                    Column(Modifier.weight(1f)) {
                                        Text(game.title, style = MaterialTheme.typography.titleMedium)
                                        Hint(game.status)
                                    }
                                    Glyph(Mark.Next, MaterialTheme.colorScheme.primary)
                                }
                            }
                        }
                    }
                } else {
                    Text(selected.status, color = MaterialTheme.colorScheme.primary)
                    if (selected.launchEnabled) Button(enabled = ready, modifier = Modifier.fillMaxWidth(), onClick = {
                        result = if (RemoteGameHaptics.launch(selected.id)) "Launch requested for ${selected.title}"
                            else "Could not queue the launch request"
                    }) { Text("Play on PC") }
                    HorizontalDivider()
                    val strength = draftStrength ?: .35f
                    Text("Haptic settings", style = MaterialTheme.typography.titleSmall)
                    Text(if(hostStrength!=null&&hostMode!=null)
                        "PC reports ${hostStrength}% · ${modeName(hostMode)}"
                        else "This PC has not reported its settings. Select both values before applying.",
                        style=MaterialTheme.typography.bodySmall)
                    if(hostMode==2||hostMode==3)
                        Text("The PC uses ${modeName(hostMode)}. A phone request can switch it to wireless spatial or turn spatial off. Choose explicitly.",
                            style=MaterialTheme.typography.bodySmall)
                    Text(if(draftStrength==null) "Choose strength" else "Requested strength ${kotlin.math.round(strength * 100).toInt()}%")
                    Slider(strength, { strengths[selected.id] = it }, valueRange = 0f..1f,
                        modifier = Modifier.semantics { contentDescription = "Requested haptic strength" })
                    if(draftStrength==null)
                        TextButton(onClick={strengths[selected.id]=.35f}) {Text("Select 35%")}
                    for((enabled,label) in listOf(true to "Wireless spatial haptics",false to "Spatial off")) {
                        Row(Modifier.fillMaxWidth().heightIn(min = 48.dp).selectable(
                            selected = draftSpatial == enabled, role = Role.RadioButton,
                            onClick = { modes[selected.id] = enabled }), verticalAlignment = Alignment.CenterVertically) {
                            RadioButton(draftSpatial == enabled, null)
                            Text(label,Modifier.weight(1f))
                        }
                    }
                    if(edited)TextButton(onClick={strengths.remove(selected.id);modes.remove(selected.id);result=""}) {
                        Text("Reset draft to PC")
                    }
                    Button(enabled = canApply, modifier = Modifier.fillMaxWidth(), onClick = {
                        val value = draftStrength ?: return@Button
                        val spatial = draftSpatial ?: return@Button
                        result = if (RemoteGameHaptics.apply(selected.id, kotlin.math.round(value * 100).toInt(), spatial))
                            "Settings requested. Check the PC-reported values." else "Could not queue this update"
                    }) { Text("Apply on PC") }
                    LaunchedEffect(result) { if (result.isNotEmpty()) detailsScroll.scrollTo(0) }
                }
                HorizontalDivider()
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Request game controls on next connection", Modifier.weight(1f))
                    Switch(optedIn, {
                        optedIn = it
                        RemoteGameHaptics.setOptIn(context, it)
                    }, modifier = Modifier.semantics { contentDescription = "Request game controls on reconnect" })
                }
                Text("Windows must approve this paired phone and each game. Launch and settings requests are not confirmations.", style = MaterialTheme.typography.bodySmall)
                Hint("Set up and optimize profiles on Windows. Controller play works without setup.")
            }
        }
    }
}

internal object AssociationDialog {
    @JvmStatic fun show(parent: Activity, error: String?, resolve: Runnable?, retry: Runnable?, cancel: Runnable?): Runnable {
        val view = ComposeView(parent)
        val theme = CompanionScreen(parent)
        val close = Runnable { (view.parent as? android.view.ViewGroup)?.removeView(view) }
        fun finish(action: Runnable?) {
            if (view.parent == null) return
            close.run()
            action?.run()
        }
        view.setContent {
            theme.Theme {
                AlertDialog(
                    onDismissRequest = { if (error != null) finish(null) },
                    title = { Text(if (error == null) "Verifying Apollo host" else "Apollo association needs attention") },
                    text = {
                        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            Text(error ?: "Checking the paired Apollo host with Windows HapticBridge…")
                            if (error == null) LinearProgressIndicator(Modifier.fillMaxWidth())
                        }
                    },
                    confirmButton = {
                        if (retry != null) Button(onClick = { finish(retry) }) { Text("Retry") }
                        else if (cancel != null) TextButton(onClick = { finish(cancel) }) { Text("Cancel") }
                        else Button(onClick = { finish(resolve) }) { Text("Resolve connection") }
                    },
                    dismissButton = {
                        if (error != null) {
                            TextButton(onClick = { finish(null) }) { Text("Close") }
                            if (retry != null) TextButton(onClick = { finish(resolve) }) { Text("Resolve connection") }
                        }
                    }
                )
            }
        }
        parent.addContentView(view, android.view.ViewGroup.LayoutParams(1, 1))
        return close
    }
}
