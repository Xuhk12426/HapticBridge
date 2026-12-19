[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$JdkBin,
    [Parameter(Mandatory)][string]$OutputRoot
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
if (Test-Path -LiteralPath $OutputRoot) { throw 'Use a fresh output directory.' }
$output = (New-Item -ItemType Directory -Path $OutputRoot).FullName
& python -B (Join-Path $PSScriptRoot 'generate_fixtures.py') "$output/fixtures"
if ($LASTEXITCODE) { throw 'Fixture generation failed.' }
foreach ($version in @('alpha7', 'alpha8', 'corrected')) {
    $classes = (New-Item -ItemType Directory -Path "$output/$version-classes").FullName
    if ($version -eq 'corrected') {
        $source = Join-Path $repo 'mobile/hypersense/src'
    } else {
        $revision = if ($version -eq 'alpha7') { '9cf1959' } else { 'dcb54d5' }
        $archive = "$output/$version.zip"
        & git -C $repo archive --format=zip "--output=$archive" $revision mobile/hypersense/src
        if ($LASTEXITCODE) { throw 'Baseline archive failed.' }
        Expand-Archive -LiteralPath $archive -DestinationPath "$output/$version"
        $source = "$output/$version/mobile/hypersense/src"
    }
    $files = @(Get-ChildItem -LiteralPath $source -Recurse -Filter '*.java' |
        Where-Object Name -NotIn @('HyperSenseOutput.java', 'SensaHdOutput.java') | ForEach-Object FullName)
    $files += (Join-Path $PSScriptRoot 'AuditStress.java')
    $list = "$output/$version-sources.txt"
    [IO.File]::WriteAllLines($list, @($files | ForEach-Object { '"' + $_.Replace('\', '/') + '"' }), [Text.UTF8Encoding]::new($false))
    & "$JdkBin/javac.exe" '-J-Dfile.encoding=UTF-8' --release 8 -encoding UTF-8 -d $classes "@$list"
    if ($LASTEXITCODE) { throw "$version compilation failed." }
    & "$JdkBin/java.exe" -cp $classes dev.kishilab.diagnostics.AuditStress "$output/fixtures/4khz" $output $version
    if ($LASTEXITCODE) { throw "$version stress test failed." }
}
& python -B (Join-Path $PSScriptRoot 'analyze_wire.py') $output
if ($LASTEXITCODE) { throw 'Independent wire analysis failed.' }
