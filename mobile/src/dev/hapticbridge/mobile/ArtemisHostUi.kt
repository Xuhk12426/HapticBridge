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
                            EdgeButton({ actions.action("", "dashboard") }) { Text(L("Back")) }
                            Text(L("Streaming library"), Modifier.weight(1f).padding(start = 12.dp),
                                style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
                        }
                        HorizontalDivider()
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Action("Add host") { actions.action("", "add") }
                            Action("Stream settings") { actions.action("", "settings") }
                            Action("Streaming profiles") { actions.action("", "profiles") }
                            Action("PC games") { gameHaptics = true }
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
                            if (discoveryState == 1) CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp)
                            IconButton(onClick = {
                                actions.action("", "retry")
                            }, enabled = discoveryState != 1, modifier = Modifier.size(48.dp).semantics {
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
                                key(host.id) { Host(host) }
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

    @Composable private fun Host(host: ArtemisHostRow) {
        var menu by remember { mutableStateOf(false) }
        Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f).clickable { actions.action(host.id, "open") }.padding(vertical = 8.dp)) {
                Text(host.name, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Medium)
                Hint(host.status)
            }
            Box {
                EdgeButton({ menu = true }) { Text(L("Manage")) }
                DropdownMenu(menu, { menu = false }) {
                    val options = buildList {
                        if (host.online && host.paired) {
                            add("games" to "Open games")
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
                        DropdownMenuItem(text = { Text(L(title)) }, onClick = {
                            menu = false
                            actions.action(host.id, id)
                        })
                    }
                }
            }
        }
    }
}

@Composable
internal fun GameHapticsDialog(context: Context, close: () -> Unit) {
    Dialog(onDismissRequest = close, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Surface(Modifier.imePadding().padding(12.dp).widthIn(max = 600.dp).fillMaxWidth(),
            shape = RoundedCornerShape(24.dp), color = MaterialTheme.colorScheme.surfaceContainer) {
            Column(Modifier.padding(20.dp),verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(L("PC games and haptics"), Modifier.weight(1f), style = MaterialTheme.typography.titleLarge)
                    TextButton(onClick = close) { Text(L("Done")) }
                }
                // The upstream Artemis app grid remains the streaming launcher.
                // This optional panel is only for the active HapticBridge PC's controls.
                Column(Modifier.weight(1f,fill=false).verticalScroll(rememberScrollState())) {
                    PcGameLibraryContent(context, connect = null, stream = null, allowLaunch = false)
                }
            }
        }
    }
}

/** Contextual settings for a single approved, explicitly linked Artemis app. */
object LinkedGameHapticsUi {
    @JvmStatic fun show(activity: Activity, gameId: String) {
        val theme=CompanionScreen(activity)
        val dialog=androidx.activity.ComponentDialog(activity)
        dialog.setContentView(ComposeView(dialog.context).apply {
            setContent {
                theme.Theme {
                    Surface {
                        Column(Modifier.padding(18.dp),verticalArrangement=Arrangement.spacedBy(10.dp)) {
                            Row(verticalAlignment=Alignment.CenterVertically) {
                                Box(Modifier.weight(1f)) { Heading("Linked PC game") }
                                EdgeButton(dialog::dismiss) { Text(L("Done")) }
                            }
                            Column(Modifier.weight(1f,fill=false).verticalScroll(rememberScrollState())) {
                                PcGameLibraryContent(activity,connect=null,stream=null,
                                    allowLaunch=false,fixedGameId=gameId)
                            }
                        }
                    }
                }
            }
        })
        dialog.show()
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
                    title = { Text(L(if (error == null) "Verifying Apollo host" else "Apollo association needs attention")) },
                    text = {
                        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            Text(error ?: "Checking the paired Apollo host with Windows HapticBridge…")
                            if (error == null) LinearProgressIndicator(Modifier.fillMaxWidth())
                        }
                    },
                    confirmButton = {
                        if (retry != null) Button(onClick = { finish(retry) }) { Text(L("Retry")) }
                        else if (cancel != null) TextButton(onClick = { finish(cancel) }) { Text(L("Cancel")) }
                        else Button(onClick = { finish(resolve) }) { Text(L("Resolve connection")) }
                    },
                    dismissButton = {
                        if (error != null) {
                            TextButton(onClick = { finish(null) }) { Text(L("Close")) }
                            if (retry != null) TextButton(onClick = { finish(resolve) }) { Text(L("Resolve connection")) }
                        }
                    }
                )
            }
        }
        parent.addContentView(view, android.view.ViewGroup.LayoutParams(1, 1))
        return close
    }
}
