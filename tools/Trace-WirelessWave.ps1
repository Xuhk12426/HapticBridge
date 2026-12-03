[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string]$Capture,
    [Parameter(Mandatory)] [string]$OutputCsv,
    [Parameter(Mandatory)] [string]$JavaCompiler,
    [string]$Dotnet = 'dotnet',
    [string]$WireTool,
    [ValidateSet(8500, 12000)] [int]$Peak = 8500,
    [ValidateRange(0, 100)] [int]$Strength = 100,
    [switch]$Jitter,
    [int]$DropFrame = -1,
    [ValidateSet('Legacy','Comparison','CortexRate','CortexConfig','CortexNoPeak','CortexNoRms','CortexNoLimits','Transparent','Transparent4k')] [string]$Profile = 'Legacy'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$classes = New-Item -ItemType Directory (Join-Path ([IO.Path]::GetTempPath()) ("hb-wave-" + [guid]::NewGuid().ToString('N')))
try {
    $wire = Join-Path $classes.FullName 'wire.pcm'
    if ($Profile -notlike 'Transparent*' -and !$WireTool) {
        $project = Join-Path $root 'tools/HapticPcmCheck/HapticPcmCheck.csproj'
        & $Dotnet build $project --no-restore -m:1
        if ($LASTEXITCODE -ne 0) { throw 'Windows PCM tool build failed. Restore the project first.' }
        $WireTool = Join-Path $root 'tools/HapticPcmCheck/bin/Debug/net10.0-windows/HapticPcmCheck.dll'
    }
    if ($Profile -notlike 'Transparent*') {
        & $Dotnet $WireTool wire $Capture $wire
        if ($LASTEXITCODE -ne 0) { throw 'Windows PCM conversion failed.' }
    }
    $module = Join-Path $root 'mobile/hypersense/src/dev/kishilab/diagnostics'
    $portable = @('HyperSenseProtocol', 'PcmClip', 'PcmPlayback', 'LivePcmBuffer', 'StereoDecimator', 'HapticSignalStats', 'LiveLatency', 'LocalHapticSource', 'CortexConfiguration') |
        ForEach-Object { Join-Path $module "$_.java" }
    & $JavaCompiler --release 8 -d $classes.FullName @portable (Join-Path $root 'mobile/src/dev/hapticbridge/mobile/WirelessReceiver.java') (Join-Path $root 'mobile/src/dev/hapticbridge/mobile/ControllerReports.java') (Join-Path $root 'mobile/tests/WirelessWaveTrace.java') (Join-Path $root 'mobile/tests/TransparentWaveReference.java')
    if ($LASTEXITCODE -ne 0) { throw 'Trace compilation failed.' }
    $java = Join-Path (Split-Path (Resolve-Path -LiteralPath $JavaCompiler).Path) 'java.exe'
    & $java -cp $classes.FullName dev.kishilab.diagnostics.WirelessWaveTrace $Capture $wire $OutputCsv $Peak $Strength $Jitter.IsPresent.ToString() $Profile $DropFrame
    if ($LASTEXITCODE -ne 0) { throw 'Waveform trace failed.' }
} finally {
    $target = (Resolve-Path -LiteralPath $classes.FullName).Path
    $temp = (Resolve-Path -LiteralPath ([IO.Path]::GetTempPath())).Path
    if ((Split-Path $target -Parent).TrimEnd('\') -eq $temp.TrimEnd('\') -and $classes.Name -match '^hb-wave-[0-9a-f]{32}$') {
        Remove-Item -LiteralPath $target -Force -Recurse
    }
}
