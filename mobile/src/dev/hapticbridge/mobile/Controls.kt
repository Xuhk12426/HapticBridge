package dev.hapticbridge.mobile

import androidx.compose.animation.core.*
import androidx.compose.animation.animateColorAsState
import androidx.compose.foundation.*
import androidx.compose.foundation.interaction.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.*
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.unit.dp

/** Shared action surface. Disabled controls keep a visible edge even over a tinted surface. */
@Composable internal fun EdgeButton(
    onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true,
    chosen: Boolean? = null,
    content: @Composable RowScope.() -> Unit
) {
    val source = remember { MutableInteractionSource() }
    val focused by source.collectIsFocusedAsState()
    val pressed by source.collectIsPressedAsState()
    val palette = MaterialTheme.colorScheme
    val highlighted = enabled && (pressed || focused || chosen == true)
    val line = when {
        highlighted -> palette.primary
        enabled -> palette.outline
        else -> palette.onSurface.copy(alpha = .30f)
    }
    OutlinedButton(onClick, modifier.heightIn(min = 44.dp).semantics {
        if (chosen != null) selected = chosen
    }, enabled,
        interactionSource = source, shape = RoundedCornerShape(11.dp),
        border = BorderStroke(if (focused) 2.dp else 1.dp, line),
        colors = ButtonDefaults.outlinedButtonColors(
            contentColor = if (highlighted) palette.primary else palette.onSurface, disabledContentColor = palette.onSurface.copy(alpha = .54f),
            containerColor = if (highlighted) palette.primaryContainer else palette.surfaceContainer,
            disabledContainerColor = palette.onSurface.copy(alpha = .035f)),
        contentPadding = PaddingValues(horizontal = if (chosen != null) 9.dp else 14.dp, vertical = 9.dp), content = content)
}

internal enum class Mark { Play, Studio, Devices, Monitor, Phone, Sound, Input, Motion, Latency, Tools, Next, Lock, Radio, Refresh }

@Composable internal fun Glyph(mark: Mark, color: Color, modifier: Modifier = Modifier) {
    Canvas(modifier.size(22.dp)) {
        scale(size.minDimension / 24f, pivot = Offset.Zero) {
            val pen = Stroke(1.8f, cap = StrokeCap.Round, join = StrokeJoin.Round)
            fun line(vararg points: Int) {
                for (i in 0 until points.size - 2 step 2)
                    drawLine(color, Offset(points[i].toFloat(), points[i+1].toFloat()),
                        Offset(points[i+2].toFloat(),points[i+3].toFloat()),pen.width,StrokeCap.Round)
            }
            fun box(x: Float,y: Float,w: Float,h: Float) =
                drawRoundRect(color,Offset(x,y),Size(w,h),CornerRadius(2.5f),style = pen)
            when (mark) {
                Mark.Refresh -> {
                    drawArc(color, -45f, 285f, false, Offset(4f,4f),
                        androidx.compose.ui.geometry.Size(16f,16f), style = pen)
                    line(13,7,18,7,18,2)
                }
                Mark.Play -> { box(2f,4f,20f,16f); line(10,9,15,12,10,15,10,9) }
                Mark.Studio -> {
                    line(4,4,4,12); box(2f,12f,4f,4f); line(4,16,4,20)
                    line(12,4,12,7); box(10f,7f,4f,4f); line(12,11,12,20)
                    line(20,4,20,13); box(18f,13f,4f,4f); line(20,17,20,20)
                }
                Mark.Devices -> { line(11,16,2,16,2,4,17,4,17,6); line(5,20,11,20); line(8,16,8,20)
                    box(14f,9f,8f,12f); line(17,18,19,18) }
                Mark.Monitor -> { box(2f,4f,20f,13f); line(12,17,12,21); line(7,21,17,21) }
                Mark.Phone -> { box(6f,2f,12f,20f); line(11,19,13,19) }
                Mark.Next -> line(10,7,15,12,10,17)
                Mark.Sound -> { line(3,9,7,9,12,5,12,19,7,15,3,15,3,9)
                    for (r in listOf(5f,9f)) drawArc(color,-40f,80f,false,Offset(12-r,12-r),Size(2*r,2*r),style=pen) }
                Mark.Lock -> { box(5f,10f,14f,11f); drawArc(color,180f,180f,false,Offset(8f,3f),Size(8f,14f),style=pen) }
                Mark.Radio -> { for (r in listOf(7f,12f)) drawArc(color,225f,90f,false,Offset(12-r,17-r),Size(r*2,r*2),style=pen)
                    drawCircle(color,1.8f,Offset(12f,17f)) }
                Mark.Input -> { box(3f,3f,7f,7f); box(14f,14f,7f,7f)
                    drawCircle(color,3.5f,Offset(17.5f,6.5f),style=pen); drawCircle(color,3.5f,Offset(6.5f,17.5f),style=pen) }
                Mark.Motion -> line(2,12,6,12,10,4,14,20,18,12,22,12)
                Mark.Latency -> { drawCircle(color,9f,style=pen); line(12,7,12,12,16,14) }
                Mark.Tools -> { box(3f,3f,18f,18f); line(7,8,11,12,7,16); line(13,16,17,16) }
            }
        }
    }
}

@Composable internal fun Dock(active: Int, compact: Boolean, select: (Int) -> Unit) {
    val palette = MaterialTheme.colorScheme
    Row(Modifier.fillMaxWidth().selectableGroup().padding(vertical = if (compact) 6.dp else 0.dp)) {
        listOf("Play","Haptics").forEachIndexed { i, title ->
            val selected = active == i
            val ink = if (selected) palette.primary else palette.onSurfaceVariant
            val source = remember { MutableInteractionSource() }
            val focused by source.collectIsFocusedAsState()
            val pressed by source.collectIsPressedAsState()
            Column(Modifier.weight(1f).selectable(selected,source,null,role = Role.Tab) { select(i) },
                horizontalAlignment = Alignment.CenterHorizontally) {
                val shape = RoundedCornerShape(18.dp)
                val tint by animateColorAsState(
                    if (pressed || focused) palette.outlineVariant
                    else if (selected) palette.primaryContainer else Color.Transparent,
                    animationSpec = tween(150), label = "Tab selection")
                Box(Modifier.height(48.dp).widthIn(min = 64.dp)
                    .background(tint,shape).padding(horizontal = 10.dp),contentAlignment = Alignment.Center) {
                    if (compact) Text(L(title),color = ink,style = MaterialTheme.typography.labelLarge)
                    else Row(verticalAlignment = Alignment.CenterVertically) {
                        Glyph(listOf(Mark.Play, Mark.Studio)[i],ink)
                        Text(L(title), Modifier.padding(start = 6.dp), color = ink, style = MaterialTheme.typography.labelLarge)
                    }
                }

            }
        }
    }
}

// Remove outgoing content immediately (including its focus/actions); only the new panel fades in.
// Compose respects the system animator duration scale, including zero/reduced motion.
@Composable internal fun EnterPanel(key: Any, modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    androidx.compose.runtime.key(key) {
        val opacity = remember { Animatable(.82f) }
        LaunchedEffect(Unit) { opacity.animateTo(1f, tween(150, easing = FastOutSlowInEasing)) }
        Box(modifier.graphicsLayer { alpha = opacity.value }) { content() }
    }
}
