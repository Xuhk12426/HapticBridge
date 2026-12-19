[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$JdkBin,
    [Parameter(Mandatory)][string]$OutputRoot
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
if (Test-Path -LiteralPath $OutputRoot) { throw 'Choose a new output directory.' }
$out = (New-Item -ItemType Directory -Path $OutputRoot).FullName
$archive = Join-Path $out 'released.zip'
& git -C $repo archive --format=zip "--output=$archive" v2.6.0 mobile/hypersense/src
if ($LASTEXITCODE) { throw 'Could not export the released source.' }
Expand-Archive -LiteralPath $archive -DestinationPath (Join-Path $out 'released')
foreach ($version in @('released', 'candidate')) {
    $source = if ($version -eq 'released') { Join-Path $out 'released/mobile/hypersense/src' } else { Join-Path $repo 'mobile/hypersense/src' }
    $classes = (New-Item -ItemType Directory -Path (Join-Path $out "$version-classes")).FullName
    $files = @(Get-ChildItem -LiteralPath $source -Recurse -Filter '*.java' |
        Where-Object Name -NotIn @('HyperSenseOutput.java','SensaHdOutput.java') |
        ForEach-Object FullName)
    $files += (Join-Path $PSScriptRoot 'AuditStress.java'), (Join-Path $PSScriptRoot 'CompareUniversal.java')
    $list = Join-Path $out "$version-sources.txt"
    [IO.File]::WriteAllLines($list, @($files | ForEach-Object { '"' + $_.Replace('\', '/') + '"' }), [Text.UTF8Encoding]::new($false))
    & (Join-Path $JdkBin 'javac.exe') '-J-Dfile.encoding=UTF-8' --release 8 -encoding UTF-8 -d $classes "@$list"
    if ($LASTEXITCODE) { throw "$version compilation failed." }
    $rows = & (Join-Path $JdkBin 'java.exe') -Xmx512m -cp $classes dev.kishilab.diagnostics.CompareUniversal $version
    if ($LASTEXITCODE) { throw "$version comparison failed." }
    [IO.File]::WriteAllLines((Join-Path $out "$version.csv"), [string[]]$rows, [Text.UTF8Encoding]::new($false))
}
Write-Output "Comparison results in $out"
