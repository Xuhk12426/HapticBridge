package dev.hapticbridge.mobile

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import dev.kishilab.diagnostics.PerceptualCalibration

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
            Column(Modifier.verticalScroll(rememberScrollState()).padding(20.dp),
                verticalArrangement=Arrangement.spacedBy(10.dp)) {
                Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically) {
                    Text(L("Controller calibration"),Modifier.weight(1f),style=MaterialTheme.typography.titleLarge)
                    EdgeButton(main::cancelCalibration){Text(L("Cancel"))}
                }
                Text(s.calibrationProfile.text,style=MaterialTheme.typography.labelMedium,
                    color=MaterialTheme.colorScheme.primary)
                if(s.calibrationProgress.text.isNotBlank())
                    Text(s.calibrationProgress.text,style=MaterialTheme.typography.labelMedium)
                Hint(s.calibrationStatus.text)
                when(phase){
                    0 -> {
                        Text(L("One short pulse or silence per trial. Hold the controller normally. Never turn up the strength to compensate during a trial."))
                        Hint("Responses calibrate the selected physical renderer, including wireless and spatial output. No automatic amplification.")
                        if(s.calibrationSaved.checked){
                            Hint("A saved calibration is available.")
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
                    3 -> {
                        var strength by remember(s.calibrationProgress.text){mutableIntStateOf(-1)}
                        var direction by remember(s.calibrationProgress.text){mutableStateOf<PerceptualCalibration.Grip?>(null)}
                        var confidence by remember(s.calibrationProgress.text){mutableStateOf<PerceptualCalibration.Confidence?>(null)}
                        Heading("Perceived strength")
                        val labels=listOf("Not felt","Faint","Light","Medium","Strong")
                        FlowRow(horizontalArrangement=Arrangement.spacedBy(6.dp)){
                            labels.forEachIndexed { index,label ->
                                FilterChip(selected=strength==index,onClick={
                                    strength=index
                                    direction=if(index==0)PerceptualCalibration.Grip.NONE else null
                                },label={Text(L(label))})
                            }
                        }
                        if(strength>0){
                            Heading("Where did you feel it?")
                            FlowRow(horizontalArrangement=Arrangement.spacedBy(6.dp)){
                                listOf(PerceptualCalibration.Grip.LEFT to "Left grip",
                                    PerceptualCalibration.Grip.RIGHT to "Right grip",
                                    PerceptualCalibration.Grip.BOTH to "Both grips",
                                    PerceptualCalibration.Grip.UNSURE to "Unsure").forEach{(grip,label)->
                                    FilterChip(selected=direction==grip,onClick={direction=grip},label={Text(L(label))})
                                }
                            }
                        }
                        Heading("How certain are you?")
                        FlowRow(horizontalArrangement=Arrangement.spacedBy(6.dp)){
                            listOf(PerceptualCalibration.Confidence.CERTAIN to "Certain",
                                PerceptualCalibration.Confidence.SOMEWHAT to "Somewhat certain",
                                PerceptualCalibration.Confidence.UNCERTAIN to "Uncertain").forEach{(c,label)->
                                FilterChip(selected=confidence==c,onClick={confidence=c},label={Text(L(label))})
                            }
                        }
                        val g=direction;val c=confidence
                        Action("Record feedback",strength>=0&&g!=null&&c!=null){
                            if(strength>=0&&g!=null&&c!=null)main.answerCalibration(strength,g,c)
                        }
                    }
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
