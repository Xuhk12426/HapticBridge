#!/usr/bin/env bash
# Linux smoke subset. The full Windows test run remains necessary.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HB_INTEROP_JAVA="$(command -v java)" HB_INTEROP_CLASSES="$work/classes"
module=mobile/hypersense/src/dev/kishilab/diagnostics
mobile=mobile/src/dev/hapticbridge/mobile
javac --release 8 -encoding UTF-8 -d "$HB_INTEROP_CLASSES" \
    "$module"/{HyperSenseProtocol,PcmClip,PcmPlayback,LivePcmBuffer,StereoDecimator,NativeStereoStream,HapticSignalStats,LiveLatency,LocalHapticSource,CortexConfiguration,FirmwareNativePreview}.java \
    "$mobile"/{AssociationProof,AssociationTransfer,SessionJournal,SessionEvents,WirelessReceiver,ControllerReports,PinPairing}.java mobile/tests/WirelessInterop.java
dotnet build tests/HapticBridge.Tests -m:1 -p:EnableWindowsTargeting=true
# Provide a temporary Core-only runtime config. Leave all Windows build outputs intact.
echo '{"runtimeOptions":{"tfm":"net10.0","framework":{"name":"Microsoft.NETCore.App","version":"10.0.0"}}}' >"$work/runtime.json"
# Two view-model tests require PresentationCore. Two installer tests need cmd.exe and Windows file locks.
filter='(FullyQualifiedName~GameControlTests|FullyQualifiedName~WirelessInteropTests|FullyQualifiedName~WirelessControllerTests|FullyQualifiedName~ViiperV5InputFrameTests|FullyQualifiedName~WindowsUpdateTests)'
filter+='&Name!~FailedCheckNeverYieldsAnOffer&Name!~SimultaneousUpdateIsPreventedByLiveLock'
filter+='&Name!~LockedFileFailureRestoresBackup&Name!~StartupCheckDefersWhileSessionRunsAndSkipsWhenNotDue'
dotnet exec --runtimeconfig "$work/runtime.json" tests/HapticBridge.Tests/bin/Debug/net10.0-windows/HapticBridge.Tests.dll \
    --results-directory "$work/results" --filter "$filter"
