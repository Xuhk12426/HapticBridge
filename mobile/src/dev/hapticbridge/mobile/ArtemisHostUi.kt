package dev.hapticbridge.mobile

import android.app.Activity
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
                            add("haptics" to "Game haptics")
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
private fun GameHapticsDialog(context: Context, close: () -> Unit) {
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
            strengths.keys.toList().filter { key -> catalog.none { it.id==key } }.forEach { strengths.remove(it); modes.remove(it) }
            delay(500)
        }
    }
    val selected = catalog.firstOrNull { it.id == selectedId }
    val filtered = catalog.filter { it.title.contains(query.trim(), ignoreCase = true) }
    AlertDialog(onDismissRequest = close,
        title = { Text("Game haptics") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(if (ready) "Connected · approved games" else "Waiting for the Windows game-control connection.",
                    style = MaterialTheme.typography.bodyMedium)
                if(truncated) Text("Only part of the approved library fits this connection. Manage approved games on Windows.",style=MaterialTheme.typography.bodySmall)
                if (catalog.isEmpty()) {
                    Text("Windows has not shared an approved game library yet.", style = MaterialTheme.typography.bodySmall)
                } else {
                    OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth(), label = { Text("Find a game") },
                        singleLine = true)
                    if (filtered.isEmpty()) Text("No matching games.")
                }
                filtered.forEach { game ->
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        RadioButton(selected = selectedId == game.id, onClick = {
                            selectedId = game.id
                            result = ""
                        }, modifier = Modifier.semantics { contentDescription = "Select ${game.title}" })
                        Column(Modifier.weight(1f).clickable {
                            selectedId = game.id
                            result = ""
                        }) {
                            Text(game.title, style = MaterialTheme.typography.titleSmall)
                            Text(game.status, style = MaterialTheme.typography.bodySmall)
                        }
                        if (game.launchEnabled) TextButton(enabled = ready, onClick = {
                            result = if (RemoteGameHaptics.launch(game.id)) "Launch requested for ${game.title}" else "Could not queue the launch request"
                        }) { Text("Play") }
                    }
                    HorizontalDivider()
                }
                if (selected != null) {
                    val strength = strengths[selected.id] ?: .35f
                    val spatial = modes[selected.id] ?: true
                    Text("Requested settings · ${selected.title}", style = MaterialTheme.typography.titleSmall)
                    Text("These are local drafts, not the current PC settings.", style = MaterialTheme.typography.bodySmall)
                    Text("Strength ${(strength * 100).toInt()}%")
                    Slider(strength, { strengths[selected.id] = it }, valueRange = 0f..1f,
                        modifier = Modifier.semantics { contentDescription = "Requested haptic strength" })
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Universal spatial haptics", Modifier.weight(1f))
                        Switch(spatial, { modes[selected.id] = it }, modifier = Modifier.semantics {
                            contentDescription = "Request universal spatial haptics"
                        })
                    }
                } else if (catalog.isNotEmpty()) Text("Select a game to request haptic settings.")
                HorizontalDivider()
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Request game controls on next connection", Modifier.weight(1f))
                    Switch(optedIn, {
                        optedIn = it
                        RemoteGameHaptics.setOptIn(context, it)
                    }, modifier = Modifier.semantics { contentDescription = "Request game controls on reconnect" })
                }
                Text("Windows must approve this paired phone and each game. Launch and settings requests are not confirmations.", style = MaterialTheme.typography.bodySmall)
                if (result.isNotEmpty()) Text(result, color = MaterialTheme.colorScheme.primary)
            }
        },
        confirmButton = {
            TextButton(enabled = ready && selected != null, onClick = {
                val game = selected ?: return@TextButton
                result = if (RemoteGameHaptics.apply(game.id, ((strengths[game.id] ?: .35f) * 100).toInt(),
                        modes[game.id] ?: true)) "Settings requested for ${game.title}" else "Could not queue this update"
            }) { Text("Apply") }
        },
        dismissButton = { TextButton(onClick = close) { Text("Done") } })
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
