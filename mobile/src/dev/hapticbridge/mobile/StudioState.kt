package dev.hapticbridge.mobile

import androidx.compose.runtime.*

internal class StudioField {
    var text by mutableStateOf("")
    var enabled by mutableStateOf(true)
    var checked by mutableStateOf(false)
    var visible by mutableStateOf(true)
    var value by mutableIntStateOf(0)
}

internal class StudioState {
    @JvmField val source = Array(2) { StudioField() }
    @JvmField val output = Array(2) { StudioField() }
    @JvmField val wirelessStatus = StudioField()
    @JvmField val wirelessConnect = StudioField()
    @JvmField val wirelessDisconnect = StudioField()
    @JvmField val enableSensa = StudioField()
    @JvmField val controller = StudioField()
    @JvmField val permission = StudioField()
    @JvmField val connect = StudioField().apply { enabled = false }
    @JvmField val disconnect = StudioField().apply { enabled = false }
    @JvmField val rendererLabel = StudioField()
    @JvmField val diagnosticHardware = StudioField()
    @JvmField val diagnosticLatency = StudioField()
    @JvmField val localLatency = StudioField()
    @JvmField val inputSource = StudioField()
    @JvmField val localMotion = StudioField()
    @JvmField val usbCapture = StudioField()
    @JvmField val motionMeasure = StudioField()
    @JvmField val motionProbeStatus = StudioField()
    @JvmField val motionDelivery = StudioField()
    @JvmField val motionDeliveryStatus = StudioField()
    @JvmField val gameplayWav = StudioField()
    @JvmField val nativeDetails = StudioField()
    @JvmField val start = StudioField()
    @JvmField val stop = StudioField()
    @JvmField val selectedCue = StudioField()
    @JvmField val selection = StudioField()
    @JvmField val waveformDetails = StudioField()
    @JvmField val levels = StudioField()
    @JvmField val diagnostics = StudioField()
    @JvmField val input = StudioField()
    @JvmField val updateStatus = StudioField()
    @JvmField val updateCheck = StudioField()
    @JvmField val cues = StudioField()
    @JvmField val exportProbe = StudioField()
    @JvmField val probeStatus = StudioField()
    @JvmField val strength = StudioField()
    @JvmField val channel = StudioField()
    @JvmField val calibrationOpen = StudioField().apply { checked = false }
    @JvmField val calibrationPhase = StudioField()
    @JvmField val calibrationProgress = StudioField()
    @JvmField val calibrationTotal = StudioField()
    @JvmField val calibrationStatus = StudioField()
    @JvmField val calibrationProfile = StudioField()
    @JvmField val calibrationSummary = StudioField()
    @JvmField val calibrationAvailable = StudioField()
    @JvmField val calibrationSaved = StudioField()
}
