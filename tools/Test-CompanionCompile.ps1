# Compile standalone sources without assembling or signing an application.
[CmdletBinding()]
param([string]$Gradle = 'gradle', [string]$BuildTools)
$ErrorActionPreference = 'Stop'
$previous = $env:HB_MOBILE
$work = [IO.Directory]::CreateTempSubdirectory('hb-compile-').FullName
try {
    $env:HB_MOBILE = (Resolve-Path "$PSScriptRoot/../mobile").Path
    foreach ($name in 'build.gradle','settings.gradle','gradle.properties') {
        Copy-Item "$env:HB_MOBILE/standalone/$name" $work
    }
    $xml = Get-Content -Raw "$env:HB_MOBILE/AndroidManifest.xml"
    $xml.Replace('package="dev.hapticbridge.mobile"', '') | Set-Content "$work/AndroidManifest.xml" -Encoding utf8
    if ($BuildTools) {
        if ($BuildTools -notmatch '^[0-9]+\.[0-9]+\.[0-9]+$') { throw 'Use a numeric Android build-tools version' }
        Add-Content "$work/build.gradle" -Value "android.buildToolsVersion = '$BuildTools'"
    }
    & $Gradle -p $work compileDebugKotlin compileDebugJavaWithJavac --max-workers=2
    if ($LASTEXITCODE -ne 0) { throw "Companion compile failed ($LASTEXITCODE)" }
}
finally {
    $env:HB_MOBILE = $previous
    Remove-Item -LiteralPath $work -Recurse -Force
}
