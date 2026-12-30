[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string]$JavaCompiler,
    [string]$Dotnet = 'dotnet',
    [string]$PackageSource,
    [ValidateSet('Debug','Release')][string]$Configuration = 'Debug'
)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$classes = New-Item -ItemType Directory (Join-Path ([IO.Path]::GetTempPath()) ("hb-interop-" + [guid]::NewGuid().ToString('N')))
$verified = $false
$oldJava = $env:HB_INTEROP_JAVA
$oldClasses = $env:HB_INTEROP_CLASSES
try {
    $env:HB_INTEROP_JAVA = Join-Path (Split-Path (Resolve-Path -LiteralPath $JavaCompiler).Path) 'java.exe'
    $env:HB_INTEROP_CLASSES = $classes.FullName
    $module = Join-Path $root 'mobile/hypersense/src/dev/kishilab/diagnostics'
    $portable = @('HyperSenseProtocol', 'PcmClip', 'PcmStrength', 'PcmPlayback', 'LivePcmBuffer', 'StereoDecimator', 'NativeStereoStream', 'HapticSignalStats', 'LiveLatency', 'LocalHapticSource', 'CortexConfiguration', 'FirmwareNativePreview') |
        ForEach-Object { Join-Path $module "$_.java" }
    & $JavaCompiler --release 8 -d $classes.FullName @portable (Join-Path $root 'mobile/src/dev/hapticbridge/mobile/AssociationProof.java') (Join-Path $root 'mobile/src/dev/hapticbridge/mobile/AssociationTransfer.java') (Join-Path $root 'mobile/src/dev/hapticbridge/mobile/SessionJournal.java') (Join-Path $root 'mobile/src/dev/hapticbridge/mobile/SessionEvents.java') (Join-Path $root 'mobile/src/dev/hapticbridge/mobile/WirelessReceiver.java') (Join-Path $root 'mobile/src/dev/hapticbridge/mobile/ControllerReports.java') (Join-Path $root 'mobile/src/dev/hapticbridge/mobile/PinPairing.java') (Join-Path $root 'mobile/tests/WirelessInterop.java')
    if ($LASTEXITCODE -ne 0) { throw 'Java interoperability fixture compilation failed.' }
    $project = Join-Path $root 'tests/HapticBridge.Tests/HapticBridge.Tests.csproj'
    $restore = @()
    if ($PackageSource) { $restore = @("-p:RestoreSources=$PackageSource", '-p:NuGetAudit=false') }
    & $Dotnet test $project -c $Configuration -m:1 @restore
    if ($LASTEXITCODE -ne 0) { throw 'Windows tests failed.' }
    $verified = $true
} finally {
    $env:HB_INTEROP_JAVA = $oldJava
    $env:HB_INTEROP_CLASSES = $oldClasses
    $target = (Resolve-Path -LiteralPath $classes.FullName).Path
    $temp = (Resolve-Path -LiteralPath ([IO.Path]::GetTempPath())).Path
    if ($verified -and (Split-Path $target -Parent).TrimEnd('\') -eq $temp.TrimEnd('\') -and
        $classes.Name -match '^hb-interop-[0-9a-f]{32}$') {
        Remove-Item -LiteralPath $target -Force -Recurse
    }
}
