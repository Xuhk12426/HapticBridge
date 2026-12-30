package dev.hapticbridge.mobile

import androidx.compose.foundation.layout.*
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import dev.kishilab.diagnostics.PerceptualCalibration.Grip
import dev.kishilab.diagnostics.PerceptualCalibration.Location
import dev.kishilab.diagnostics.PerceptualCalibration.Confidence

/** Local controller perception experiment, never an automatic vibration loop. */
@OptIn(ExperimentalLayoutApi::class)
@Composable internal fun CompanionScreen.CalibrationDialog() {
    val s=main.studio
    if(!s.calibrationOpen.checked)return
    val phase=s.calibrationPhase.value
    Dialog(onDismissRequest=main::cancelCalibration,
        properties=DialogProperties(usePlatformDefaultWidth=false)) {
        Surface(Modifier.padding(14.dp).widthIn(max=560.dp).fillMaxWidth(),
            shape=RoundedCornerShape(20.dp)) {
            val scroll=rememberScrollState()
            LaunchedEffect(phase){scroll.scrollTo(0)}
            Column(Modifier.padding(20.dp),verticalArrangement=Arrangement.spacedBy(10.dp)) {
                Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically) {
                    Text(L("Controller calibration"),Modifier.weight(1f),style=MaterialTheme.typography.titleLarge)
                    EdgeButton(main::cancelCalibration){Text(L("Cancel"))}
                }
                HorizontalDivider()
                Column(Modifier.weight(1f,fill=false).verticalScroll(scroll),
                    verticalArrangement=Arrangement.spacedBy(10.dp)) {
                Text(s.calibrationProfile.text,style=MaterialTheme.typography.labelMedium,
                    color=MaterialTheme.colorScheme.primary)
                if(phase in 1..3&&s.calibrationTotal.value>0){
                    val done=s.calibrationProgress.value
                    val total=s.calibrationTotal.value
                    val left=(total-done).coerceAtLeast(0)
                    val exact=s.calibrationTotal.checked
                    Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween){
                        Text("$done / $total "+L(if(exact)"trials" else "maximum trials"),
                            Modifier.weight(1f),style=MaterialTheme.typography.labelMedium)
                        Text(if(exact&&left==1)L("Final trial") else
                            (if(exact)"" else L("Up to")+" ")+"$left "+L("left"),
                            modifier=Modifier.weight(1f),textAlign=TextAlign.End,
                            color=MaterialTheme.colorScheme.primary,style=MaterialTheme.typography.labelMedium)
                    }
                    LinearProgressIndicator(progress={done.toFloat()/total.coerceAtLeast(1)},
                        modifier=Modifier.fillMaxWidth())
                    if(exact&&left in 1..4)Hint(if(left==1)"One last pulse, then review." else "Almost finished!")
                }
                Hint(s.calibrationStatus.text)
                when(phase){
                    0 -> {
                        Text(L("One short pulse or silence per trial. Hold the controller normally. Never turn up the strength to compensate during a trial."))
                        Hint("Responses calibrate the selected physical renderer, including wireless and spatial output. No automatic amplification.")
                        if(s.calibrationSaved.checked){
                            Hint("A saved calibration is available.")
                            if(s.calibrationSummary.text.isNotBlank())Text(s.calibrationSummary.text,style=MaterialTheme.typography.bodySmall)
                            Action("Reset calibration",s.calibrationAvailable.checked,main::resetCalibration)
                        }
                        if(!s.calibrationAvailable.checked){
                            Action("Initialize USB",action=main::initializeCalibrationUsb)
                        }
                        Action("Start calibration",s.calibrationAvailable.checked,main::startCalibration)
                        Action("Use defaults for now",action=main::deferCalibration)
                    }
                    1 -> Action("Play pulse",action=main::playCalibrationPulse)
                    2,6 -> {
                        LinearProgressIndicator(Modifier.fillMaxWidth())
                        Hint("Wait until playback finishes. You can cancel at any time.")
                    }
                    3 -> CalibrationFeedback(s.calibrationProgress.text,scroll)
                    4 -> {
                        Heading("Suggested relative trims")
                        Text(s.calibrationSummary.text,style=MaterialTheme.typography.bodyMedium)
                        Hint("Detection levels are your reported thresholds, not measured actuator power.")
                        Action("Preview original",action={main.previewCalibration(false)})
                        Action("Preview calibrated",action={main.previewCalibration(true)})
                        Action("Save calibration",action=main::saveCalibration)
                        Action("Use defaults for now",action=main::deferCalibration)
                    }
                    5 -> {
                        Text(s.calibrationSummary.text)
                        Action("Retry calibration",action=main::retryCalibration)
                        Action("Use defaults for now",action=main::deferCalibration)
                    }
                }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable private fun ConfidenceChoices(
    selected: Confidence?,
    choose: (Confidence) -> Unit
) {
    FlowRow(horizontalArrangement=Arrangement.spacedBy(6.dp)){
        listOf(Confidence.CERTAIN to "Certain",
            Confidence.SOMEWHAT to "Somewhat certain",
            Confidence.UNCERTAIN to "Uncertain").forEach{(c,label)->
            FilterChip(selected=selected==c,onClick={choose(c)},label={Text(L(label))})
        }
    }
}

/** Each pulse has a coarse grip page, followed by a precise zone page only
 * after a certain grip choice. Strength is separately rated; a skipped location
 * is never converted to certainty. Replay uses the same unanswered trial. */
@OptIn(ExperimentalLayoutApi::class)
@Composable private fun CompanionScreen.CalibrationFeedback(trialKey:String,scroll:ScrollState){
    var strength by remember(trialKey){mutableIntStateOf(-1)}
    var strengthConfidence by remember(trialKey){mutableStateOf<Confidence?>(null)}
    var grip by remember(trialKey){mutableStateOf<Grip?>(null)}
    var zone by remember(trialKey){mutableStateOf<Location?>(null)}
    // 0 = coarse grip, 1 = confirmed grip/detail, 2 = uncertain grip, 3 = no pulse.
    var page by remember(trialKey){mutableIntStateOf(0)}
    LaunchedEffect(trialKey,page){scroll.scrollTo(0)}
    val chosenGrip=grip
    val canContinue=chosenGrip==Grip.LEFT||chosenGrip==Grip.RIGHT||chosenGrip==Grip.BOTH
    if(page==0){
        Heading("1 / 2 · Which grip?")
        Hint("Tap the grip where you felt the pulse.")
        GripMap(grip){grip=it;zone=null}
        FlowRow(horizontalArrangement=Arrangement.spacedBy(6.dp)){
            listOf(Grip.LEFT to "Left grip",Grip.RIGHT to "Right grip",Grip.BOTH to "Both grips").forEach{(g,label)->
                FilterChip(selected=grip==g,onClick={grip=g;zone=null},label={Text(L(label))})
            }
        }
        Button(onClick={if(canContinue){zone=null;strength=-1;strengthConfidence=null;page=1}},
            enabled=canContinue,modifier=Modifier.fillMaxWidth()){Text(L("Grip certain · next"))}
        FlowRow(horizontalArrangement=Arrangement.spacedBy(8.dp)){
            Action("Unsure — skip location"){grip=Grip.UNSURE;strength=-1;strengthConfidence=null;page=2}
            Action("Not felt"){grip=Grip.NONE;strength=0;strengthConfidence=null;page=3}
            Action("Replay pulse",action=main::replayCalibrationPulse)
        }
    }else if(chosenGrip!=null){
        if(page==1){
            Heading("2 / 2 · Where on the grip?")
            Hint("Tap a zone: T = top, C = center, B = bottom. Record the point only if you are certain.")
            ZoneMap(chosenGrip,zone){zone=it}
            zone?.let{Text(L(it.label),style=MaterialTheme.typography.bodyMedium,color=MaterialTheme.colorScheme.primary)}
        }else if(page==2){
            Heading("Location uncertain")
            Hint("Your strength rating is still useful. No precise location will be recorded.")
        }else{
            Heading("No pulse felt")
        }
        if(page!=3){
            Heading("Perceived strength")
            FlowRow(horizontalArrangement=Arrangement.spacedBy(6.dp)){
                listOf("Faint","Light","Medium","Strong").forEachIndexed { index,label->
                    val value=index+1
                    FilterChip(selected=strength==value,onClick={
                        if(strength!=value)strengthConfidence=null
                        strength=value
                    },label={Text(L(label))})
                }
            }
        }
        if(strength>=0){
            Heading("How certain are you about the strength?")
            ConfidenceChoices(strengthConfidence){strengthConfidence=it}
        }
        val strengthReady=strength>=0&&strengthConfidence!=null
        val selectedZone=zone
        if(page==1){
            Button(onClick={
                val c=strengthConfidence
                if(c!=null&&selectedZone!=null)main.answerCalibration(strength,chosenGrip,selectedZone,c,
                    Confidence.CERTAIN,Confidence.CERTAIN)
            },enabled=strengthReady&&selectedZone!=null,modifier=Modifier.fillMaxWidth()){Text(L("Certain · record"))}
            Action("Uncertain — skip precise location",strengthReady){
                strengthConfidence?.let{main.answerCalibration(strength,chosenGrip,Location.UNSURE,it,
                    Confidence.CERTAIN,Confidence.UNCERTAIN)}
            }
        }else{
            Button(onClick={
                strengthConfidence?.let{main.answerCalibration(strength,chosenGrip,
                    if(page==3)Location.NONE else Location.UNSURE,it,Confidence.UNCERTAIN,Confidence.UNCERTAIN)}
            },enabled=strengthReady,modifier=Modifier.fillMaxWidth()){
                Text(L(if(page==3)"Record no pulse" else "Record without location"))
            }
        }
        FlowRow(horizontalArrangement=Arrangement.spacedBy(8.dp)){
            Action("Back to grips"){page=0;zone=null;if(grip==Grip.NONE||grip==Grip.UNSURE)grip=null}
            Action("Replay pulse",action=main::replayCalibrationPulse)
        }
    }
}

@Composable private fun GripMap(selected:Grip?,choose:(Grip)->Unit){
    val colors=MaterialTheme.colorScheme
    val callback by rememberUpdatedState(choose)
    AndroidView(
        factory={context->KishiControllerDrawing(context).apply{onGrip{callback(it)}}},
        modifier=Modifier.fillMaxWidth().aspectRatio(2.5f),
        update={
            it.colors(colors.surfaceVariant.toArgb(),colors.surfaceContainerHighest.toArgb(),
                colors.onSurface.toArgb(),colors.primary.toArgb(),colors.surfaceContainerLowest.toArgb())
            it.selectGrip(selected)
        })
}

@OptIn(ExperimentalLayoutApi::class)
@Composable private fun ZoneMap(grip:Grip,selected:Location?,choose:(Location)->Unit){
    val colors=MaterialTheme.colorScheme
    val callback by rememberUpdatedState(choose)
    var listExpanded by remember{mutableStateOf(false)}
    AndroidView(
        factory={context->KishiControllerDrawing(context).apply{onZones{callback(it)}}},
        modifier=Modifier.fillMaxWidth().aspectRatio(2.5f),
        update={
            it.colors(colors.surfaceVariant.toArgb(),colors.surfaceContainerHighest.toArgb(),
                colors.onSurface.toArgb(),colors.primary.toArgb(),colors.surfaceContainerLowest.toArgb())
            it.zoneAppearance(colors.surfaceContainerHigh.toArgb(),colors.outline.toArgb(),
                colors.outlineVariant.toArgb(),colors.primaryContainer.toArgb(),colors.onPrimaryContainer.toArgb())
            it.selectZone(grip,selected)
        })
    Action("Choose location from list"){listExpanded=!listExpanded}
    if(listExpanded){
        FlowRow(horizontalArrangement=Arrangement.spacedBy(6.dp)){
            Location.zones().filter{grip==Grip.BOTH||grip==it.grip}.forEach{location->
                FilterChip(selected=selected==location,onClick={choose(location)},label={Text(location.zoneCode()+" · "+L(location.label))})
            }
        }
    }
}
