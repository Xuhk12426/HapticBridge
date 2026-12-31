package dev.hapticbridge.mobile

import android.app.Activity
import android.graphics.Color as AndroidColor
import android.graphics.drawable.ColorDrawable
import android.view.WindowManager
import androidx.activity.ComponentDialog
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.ComposeView
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

/** HapticBridge-owned update UI. Android retains ownership of the installation confirmation. */
class UpdatePrompt(
    activity: Activity, private val title: String, body: String,
    private val primary: String?, private val onPrimary: Runnable?,
    private val secondary: String?, private val onSecondary: Runnable?,
    private val tertiary: String?, private val onTertiary: Runnable?,
    cancelable: Boolean
) {
    private val dialog = ComponentDialog(activity)
    private var message by mutableStateOf(body)
    private var progress by mutableFloatStateOf(Float.NaN)
    private var phase by mutableStateOf("")
    init {
        val theme = CompanionScreen(activity)
        dialog.setCancelable(cancelable)
        dialog.setContentView(ComposeView(dialog.context).apply {
            setContent {
                theme.Theme {
                    BoxWithConstraints(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing).padding(12.dp),
                        contentAlignment = Alignment.Center) {
                        val fontScale = LocalConfiguration.current.fontScale
                        val compact = maxHeight < 480.dp && maxWidth >= 460.dp
                        // If the window cannot even fit a title and touch-size footer,
                        // prefer a wholly scrolling dialog over inaccessible actions.
                        val allScroll = maxHeight < 150.dp || (fontScale > 1.3f && maxHeight < 230.dp)
                        Surface(Modifier.widthIn(max = 700.dp).fillMaxWidth(), shape = RoundedCornerShape(18.dp),
                            color = MaterialTheme.colorScheme.surfaceContainer) {
                            val inset = if (compact) 12.dp else 20.dp
                            Column(Modifier.then(if (allScroll) Modifier.verticalScroll(rememberScrollState()) else Modifier).padding(inset), verticalArrangement = Arrangement.spacedBy(if (compact) 6.dp else 12.dp)) {
                                Text(title, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
                                // Weighted scroll region is measured after the fixed action footer.
                                // Long notes never force Download, Install or Cancel off the display.
                                val messageModifier = if (allScroll) Modifier
                                    else Modifier.weight(1f, fill = false).heightIn(max = 420.dp).verticalScroll(rememberScrollState())
                                Column(messageModifier) {
                                    Text(message, style = MaterialTheme.typography.bodyMedium)
                                    if (!progress.isNaN()) {
                                        Spacer(Modifier.height(8.dp))
                                        if (progress < 0f) LinearProgressIndicator(Modifier.fillMaxWidth())
                                        else LinearProgressIndicator(progress = { progress.coerceIn(0f, 1f) }, modifier = Modifier.fillMaxWidth())
                                        if (phase.isNotEmpty()) Hint(phase)
                                    }
                                }
                                if (primary != null || secondary != null || tertiary != null) {
                                    HorizontalDivider()
                                    if (compact) {
                                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp),
                                            verticalAlignment = Alignment.CenterVertically) {
                                            if (primary != null) Button(onClick = { dismiss(); onPrimary?.run() },
                                                modifier = Modifier.weight(1.3f), border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary)) { Text(primary) }
                                            if (secondary != null) EdgeButton({ dismiss(); onSecondary?.run() }, Modifier.weight(1f)) { Text(secondary) }
                                            if (tertiary != null) EdgeButton({ dismiss(); onTertiary?.run() }, Modifier.weight(1f)) { Text(tertiary) }
                                        }
                                    } else {
                                        if (primary != null) Button(onClick = { dismiss(); onPrimary?.run() },
                                            modifier = Modifier.fillMaxWidth(), border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary)) { Text(primary) }
                                        if (secondary != null || tertiary != null)
                                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                                if (secondary != null) EdgeButton({ dismiss(); onSecondary?.run() }, Modifier.weight(1f)) { Text(secondary) }
                                                if (tertiary != null) EdgeButton({ dismiss(); onTertiary?.run() }, Modifier.weight(1f)) { Text(tertiary) }
                                            }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        })
    }
    fun show(): UpdatePrompt {
        dialog.show()
        dialog.window?.apply {
            setBackgroundDrawable(ColorDrawable(AndroidColor.TRANSPARENT))
            setLayout(WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT)
        }
        return this
    }
    fun dismiss() { dialog.dismiss() }
    fun progress(text: String, fraction: Float) { phase = text; progress = fraction }
}
