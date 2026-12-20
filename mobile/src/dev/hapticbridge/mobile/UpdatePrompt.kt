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
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.ComposeView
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
                    Surface(Modifier.fillMaxWidth().padding(16.dp), shape = RoundedCornerShape(18.dp),
                        color = MaterialTheme.colorScheme.surfaceContainer) {
                        Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            Text(title, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
                            Column(Modifier.heightIn(max = 320.dp).verticalScroll(rememberScrollState())) {
                                Text(message, style = MaterialTheme.typography.bodyMedium)
                            }
                            if (!progress.isNaN()) {
                                if (progress < 0f) LinearProgressIndicator(Modifier.fillMaxWidth())
                                else LinearProgressIndicator(progress = { progress.coerceIn(0f, 1f) }, modifier = Modifier.fillMaxWidth())
                                if (phase.isNotEmpty()) Hint(phase)
                            }
                            HorizontalDivider()
                            if (primary != null) Button(onClick = { dismiss(); onPrimary?.run() },
                                modifier = Modifier.fillMaxWidth(), border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary)) { Text(primary) }
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                if (secondary != null) EdgeButton({ dismiss(); onSecondary?.run() }, Modifier.weight(1f)) { Text(secondary) }
                                if (tertiary != null) EdgeButton({ dismiss(); onTertiary?.run() }, Modifier.weight(1f)) { Text(tertiary) }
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
            setLayout(WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.WRAP_CONTENT)
        }
        return this
    }
    fun dismiss() { dialog.dismiss() }
    fun progress(text: String, fraction: Float) { phase = text; progress = fraction }
}
