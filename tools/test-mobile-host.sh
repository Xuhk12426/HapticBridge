#!/usr/bin/env bash
# Host fixtures only. No Android device, signing key or writable SDK required.
set -euo pipefail
cd "$(dirname "$0")/.."
android_jar=${1:?Supply the path to the Android 29 platform android.jar}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
lab="$work/lab"
javac --release 8 -encoding UTF-8 -cp "$android_jar" -d "$work/classes" \
  mobile/host/MainActivity.java $(rg --files mobile/src mobile/hypersense/src -g '*.java' -g '!MainActivity.java')
javac --release 8 -encoding UTF-8 -cp "$work/classes" -d "$work/tests" \
  $(rg --files mobile/tests mobile/fixtures -g '*.java')
classpath="$work/classes:$work/tests"
javac --release 8 -cp "$work/classes" -d "$work/tests" mobile/universal-lab/{UniversalEffects,GamePcm,UniversalEffectsTests}.java
java -cp "$classpath" dev.kishilab.diagnostics.UniversalEffectsTests
for suite in ProtocolTests LivePcmTests SensaHdTests SensaReconstructionTests SensaPcmPreviewTests SensaMeterReferenceTests PerceptualCalibrationTests; do
  java -cp "$classpath" "dev.kishilab.diagnostics.$suite"
done
for suite in SessionTests SessionRecoveryTests WirelessFrameTests ControllerReportTests AssociationTransferTests \
  AssociationPreferencesTests AssociationProofTests GameControlTests GameStreamLaunchTests ProfilingWaitTests ListeningAudioTests MotionValuesTests UpdateTests HidProbeTranscriptTests; do
  java -cp "$classpath" "dev.hapticbridge.mobile.$suite"
done
java -cp "$classpath" dev.kishilab.diagnostics.LabPcmFixtures "$work/stereo.wav"
java -cp "$classpath" dev.kishilab.diagnostics.PcmTests "$work/stereo.wav"
javac --release 8 -encoding UTF-8 -d "$lab" \
  $(rg --files mobile/hypersense/src mobile/sensa-experimental/src -g '*.java' \
    -g '!SensaHdOutput.java' -g '!HyperSenseOutput.java') \
  mobile/sensa-experimental/test/SensaExperimentTests.java mobile/fixtures/LabPcmFixtures.java mobile/sensa-experimental/test/{RenderBench,CarrierTracking}.java
java -cp "$lab" dev.kishilab.diagnostics.SensaExperimentTests
(cd mobile/sensa-experimental && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s test -p 'test_*.py')
java -cp "$lab" dev.kishilab.diagnostics.LabPcmFixtures "$lab/fixture.wav"
for mode in baseline sdk10 opennow10 pcm; do
  java -cp "$lab" dev.kishilab.diagnostics.SensaLab "$mode" "$lab/fixture.wav" "$lab/$mode.tsv"
done
java -cp "$lab" dev.kishilab.diagnostics.SensaLab inspect-stream "$(awk 'NR==1 { print $2 }' "$lab/sdk10.tsv")"
java -cp "$lab" dev.kishilab.diagnostics.CarrierTracking
java -cp "$lab" dev.kishilab.diagnostics.RenderBench
