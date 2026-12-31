package dev.hapticbridge.mobile

import android.content.SharedPreferences
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import dev.kishilab.diagnostics.HapticResponseCurve
import kotlin.math.abs
import kotlin.math.roundToInt

/** User-controlled amplitude transfer curve, not frequency remapping. */
@Composable
internal fun HapticResponseCurveSettings(prefs: SharedPreferences, mode: RenderingMode) {
    if (mode == RenderingMode.V2) return
    val universal = mode == RenderingMode.UNIVERSAL
    val chinese = LocalConfiguration.current.locales[0].language == "zh"
    var curve by remember(universal) { mutableStateOf(HapticCurvePreferences.read(prefs, universal)) }
    fun save() = HapticCurvePreferences.save(prefs, universal, curve)
    Heading(if (chinese) "触觉强度响应曲线" else "Haptic response curve")
    Hint(if (chinese) {
        "横轴：输入强度；纵轴：目标输出强度。拖动中间点调节。最大增益 2×，保持左右相对强度；重新连接或播放时生效。"
    } else {
        "Input strength → output target. Drag the middle points; gain is limited to 2× and shared by both grips to preserve direction. Applies next session or playback."
    })
    val lineColor = MaterialTheme.colorScheme.primary
    val gridColor = MaterialTheme.colorScheme.outlineVariant
    val pointColor = MaterialTheme.colorScheme.surface
    val label = if (chinese) "输入和输出强度曲线；可使用下方滑块调整" else "Input and output strength graph; use sliders below for accessible adjustment"
    Text(if (chinese) "目标输出强度 (%)" else "Output target (%)", style = MaterialTheme.typography.labelSmall)
    Canvas(Modifier.fillMaxWidth().height(180.dp).semantics { contentDescription = label }
        .pointerInput(universal) {
            var active = -1
            val margin = 12.dp.toPx()
            fun plotWidth() = (size.width - 2 * margin).coerceAtLeast(1f)
            fun plotHeight() = (size.height - 2 * margin).coerceAtLeast(1f)
            detectDragGestures(
                onDragStart = { pos ->
                    active = (1 until HapticResponseCurve.size() - 1).minByOrNull {
                        abs(pos.x - (margin + plotWidth() * HapticResponseCurve.inputAt(it) / 100f))
                    } ?: -1
                    if (active >= 0 && abs(pos.x - (margin + plotWidth() * HapticResponseCurve.inputAt(active) / 100f)) > 28.dp.toPx()) active = -1
                },
                onDragEnd = { if (active >= 0) save(); active = -1 },
                onDragCancel = { if (active >= 0) { curve = HapticCurvePreferences.read(prefs, universal) }; active = -1 }
            ) { change, _ ->
                if (active >= 0) {
                    change.consume()
                    val y = (100f * (1f - (change.position.y - margin) / plotHeight())).roundToInt()
                    curve = curve.withPoint(active, y)
                }
            }
        }) {
        val margin = 12.dp.toPx()
        val w = (size.width - 2 * margin).coerceAtLeast(1f)
        val h = (size.height - 2 * margin).coerceAtLeast(1f)
        fun point(x: Int, y: Int) = Offset(margin + w * x / 100f, margin + h * (100 - y) / 100f)
        for (v in 0..100 step 25) {
            drawLine(gridColor, point(0,v), point(100,v), 1.dp.toPx())
            drawLine(gridColor, point(v,0), point(v,100), 1.dp.toPx())
        }
        drawLine(gridColor, point(0,0), point(100,100), 2.dp.toPx())
        for (i in 1 until HapticResponseCurve.size()) {
            drawLine(lineColor, point(HapticResponseCurve.inputAt(i-1),curve.outputAt(i-1)),
                point(HapticResponseCurve.inputAt(i),curve.outputAt(i)), 2.5.dp.toPx())
        }
        for (i in 0 until HapticResponseCurve.size()) {
            val p = point(HapticResponseCurve.inputAt(i),curve.outputAt(i))
            val radius = if (i == 0 || i == HapticResponseCurve.size()-1) 4.dp.toPx() else 7.dp.toPx()
            drawCircle(lineColor, radius, p)
            drawCircle(pointColor, radius / 2, p)
        }
    }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text("0%", style = MaterialTheme.typography.labelSmall)
        Text(if (chinese) "输入强度 (%)" else "Input strength (%)", style = MaterialTheme.typography.labelSmall)
        Text("100%", style = MaterialTheme.typography.labelSmall)
    }
    // Exact value labels and sliders expose the same editable points to TalkBack/keyboard.
    for (i in 1 until HapticResponseCurve.size()-1) {
        val x = HapticResponseCurve.inputAt(i)
        val lo = curve.outputAt(i-1)
        val hi = minOf(curve.outputAt(i+1), 2*x)
        Text(if (chinese) "$x% 输入 → ${curve.outputAt(i)}% 输出" else "$x% input → ${curve.outputAt(i)}% output", style = MaterialTheme.typography.labelMedium)
        Slider(value = curve.outputAt(i).toFloat(), onValueChange = { curve = curve.withPoint(i,it.roundToInt()) },
            onValueChangeFinished = { save() }, enabled = hi > lo,
            valueRange = lo.toFloat()..maxOf(lo+1,hi).toFloat(),
            modifier = Modifier.fillMaxWidth().semantics { contentDescription = if (chinese) "$x% 输入强度的目标输出" else "Output target for $x% input" })
    }
    Action(if (chinese) "重置响应曲线" else "Reset response curve", !curve.isIdentity) {
        curve = HapticResponseCurve.IDENTITY
        save()
    }
}