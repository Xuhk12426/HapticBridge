package dev.hapticbridge.mobile

import android.app.Activity
import android.content.Context
import android.graphics.BitmapFactory
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.ComposeView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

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
                Surface(Modifier.fillMaxSize()) {
                    Column(Modifier.fillMaxSize().padding(horizontal = 20.dp, vertical = 12.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            EdgeButton({ actions.action("", "dashboard") }) { Text("Back") }
                            Text("Stream to phone", Modifier.weight(1f).padding(start = 12.dp),
                                style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
                        }
                        HorizontalDivider()
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Action("Add host") { actions.action("", "add") }
                            Action("Stream settings") { actions.action("", "settings") }
                            Action("Profiles") { actions.action("", "profiles") }
                        }
                        var audio by remember { mutableStateOf(preferences.getBoolean("artemisAudio", true)) }
                        Toggle("Artemis audio", audio) {
                            audio = it
                            preferences.edit().putBoolean("artemisAudio", it).apply()
                            ArtemisAudio.enabled = it
                        }
                        HorizontalDivider()
                        Heading("Hosts")
                        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState())) {
                            Hint(when (discoveryState) {
                                1 -> "Searching the local network for Apollo hosts…"
                                2 -> "Local discovery failed. Check Wi-Fi and refresh."
                                else -> "Host discovery is paused."
                            })
                            EdgeButton({ actions.action("", "retry") }) { Text("Refresh") }
                            hosts.forEach { host ->
                                key(host.id) { Host(host) }
                                HorizontalDivider()
                            }
                        }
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
                EdgeButton({ menu = true }) { Text("Manage") }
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
                        DropdownMenuItem(text = { Text(title) }, onClick = {
                            menu = false
                            actions.action(host.id, id)
                        })
                    }
                }
            }
        }
    }
}
