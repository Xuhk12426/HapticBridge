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
    $(find "$module" -name "*.java" ! -name SensaHdOutput.java ! -name HyperSenseOutput.java) \
    "$mobile"/{AssociationProof,AssociationTransfer,SessionJournal,SessionEvents,WirelessReceiver,ControllerReports,PinPairing}.java mobile/tests/WirelessInterop.java mobile/tests/SpatialLiveProbe.java
dotnet build tests/HapticBridge.Tests -m:1 -p:EnableWindowsTargeting=true
# Provide a temporary Core-only runtime config. Leave all Windows build outputs intact.
echo '{"runtimeOptions":{"tfm":"net10.0","framework":{"name":"Microsoft.NETCore.App","version":"10.0.0"}}}' >"$work/runtime.json"
# The three signed-transaction fixtures invoke a trusted release signer.
# They are not part of portable unsigned qualification, even if Release output exists.
filter='(FullyQualifiedName~GameControlTests|FullyQualifiedName~WirelessInteropTests|FullyQualifiedName~WirelessControllerTests|FullyQualifiedName~ViiperV5InputFrameTests|FullyQualifiedName~WindowsUpdateTests|FullyQualifiedName~ApolloSettingsTests)'
filter+='&Name!~LockedFileFailureRestoresBackup&Name!~InPlaceInstallReplacesFilesAndCommits&Name!~FailedStartupRollsBackToPreviousVersion'
dotnet exec --runtimeconfig "$work/runtime.json" tests/HapticBridge.Tests/bin/Debug/net10.0-windows/HapticBridge.Tests.dll \
    --results-directory "$work/results" --filter "$filter"
