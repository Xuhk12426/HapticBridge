[CmdletBinding()]
param([string]$Toolchain, [string]$DebugKey, [string]$OutputRoot, [string]$Gradle = "gradle", [switch]$HostOnly)

$ErrorActionPreference = 'Stop'
if (!$Toolchain) {
    $Toolchain = $env:HAPTICBRIDGE_ANDROID_TOOLCHAIN
    if (!$Toolchain) { $Toolchain = Join-Path $PSScriptRoot '../../kishi-android-toolchain' }
}
$tools = (Resolve-Path -LiteralPath $Toolchain).Path
$javac = Get-ChildItem (Join-Path $tools 'jdk17') -Recurse -File -Filter javac.exe | Select-Object -First 1
$jar = Get-ChildItem (Join-Path $tools 'platform29') -Recurse -File -Filter android.jar | Select-Object -First 1
$aapt = Get-ChildItem (Join-Path $tools 'buildtools35') -Recurse -File -Filter aapt2.exe | Select-Object -First 1
if (!$javac -or !$jar -or !$aapt) { throw 'JDK 17, Android platform 29, and Android build-tools 35.0.0 are required.' }

$java = Join-Path $javac.DirectoryName 'java.exe'
$buildTools = $aapt.DirectoryName
if (!$OutputRoot) { $OutputRoot = Join-Path $PSScriptRoot 'build' }
$out = New-Item -ItemType Directory -Force $OutputRoot
$work = New-Item -ItemType Directory (Join-Path $out.FullName ("work-" + [guid]::NewGuid().ToString('N')))
$buildSucceeded = $false
try {
    $classes = New-Item -ItemType Directory (Join-Path $work.FullName 'classes')
    $testClasses = New-Item -ItemType Directory (Join-Path $work.FullName 'test-classes')
    $assets = New-Item -ItemType Directory (Join-Path $work.FullName 'assets')
    $sources = Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'src'),(Join-Path $PSScriptRoot 'hypersense/src') -Recurse -File -Filter '*.java' | Where-Object Name -ne 'MainActivity.java' | Select-Object -ExpandProperty FullName
    $manifestPath = Join-Path $PSScriptRoot 'AndroidManifest.xml'
    $manifest = [xml](Get-Content -LiteralPath $manifestPath -Raw)
    $version = $manifest.DocumentElement.GetAttribute('versionName', 'http://schemas.android.com/apk/res/android')
    if ($version -notmatch '^\d+\.\d+\.\d+(-[a-z0-9]+(\.[a-z0-9]+)*)?$') { throw 'The manifest must declare a release or prerelease version name.' }

    # javac response files and a class JAR avoid the Windows process command-line limit.
    function Write-JavaSourceList([string]$Path, [string[]]$Files) {
        $lines = @($Files | ForEach-Object { '"' + $_.Replace('\', '/') + '"' })
        [IO.File]::WriteAllLines($Path, $lines, [Text.UTF8Encoding]::new($false))
    }
    $sourceList = Join-Path $work.FullName 'sources.txt'
    Write-JavaSourceList $sourceList (@($sources) + (Join-Path $PSScriptRoot 'host/MainActivity.java'))
    & $javac.FullName '-J-Dfile.encoding=UTF-8' --release 8 -encoding UTF-8 -classpath $jar.FullName -d $classes.FullName "@$sourceList"
    if ($LASTEXITCODE -ne 0) { throw 'Java compilation failed.' }
    $testSources = Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'tests') -File -Filter '*.java' | Select-Object -ExpandProperty FullName
    $testList = Join-Path $work.FullName 'tests.txt'
    Write-JavaSourceList $testList (@($testSources) + (Join-Path $PSScriptRoot 'fixtures/LabPcmFixtures.java'))
    & $javac.FullName '-J-Dfile.encoding=UTF-8' --release 8 -encoding UTF-8 -classpath $classes.FullName -d $testClasses.FullName "@$testList"
    if ($LASTEXITCODE -ne 0) { throw 'Protocol test compilation failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.kishilab.diagnostics.ProtocolTests
    if ($LASTEXITCODE -ne 0) { throw 'Protocol test failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.kishilab.diagnostics.LivePcmTests
    if ($LASTEXITCODE -ne 0) { throw 'Live PCM buffer tests failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.kishilab.diagnostics.SensaHdTests
    if ($LASTEXITCODE -ne 0) { throw 'Sensa HD protocol, renderer or playback test failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.kishilab.diagnostics.SensaReconstructionTests
    if ($LASTEXITCODE -ne 0) { throw 'Sensa reconstruction regression test failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.kishilab.diagnostics.SensaMeterReferenceTests
    if ($LASTEXITCODE -ne 0) { throw 'Sensa digital strength reference test failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.kishilab.diagnostics.HapticResponseCurveTests
    if ($LASTEXITCODE -ne 0) { throw 'Sensa response curve tests failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.kishilab.diagnostics.SensaPcmPreviewTests
    if ($LASTEXITCODE -ne 0) { throw 'V2 Pro reconstruction preview test failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.hapticbridge.mobile.WirelessFrameTests
    if ($LASTEXITCODE -ne 0) { throw 'Wireless frame tests failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.hapticbridge.mobile.ControllerReportTests
    if ($LASTEXITCODE -ne 0) { throw 'Controller report tests failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.hapticbridge.mobile.AssociationTransferTests
    if ($LASTEXITCODE -ne 0) { throw 'Association transfer tests failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.hapticbridge.mobile.AssociationPreferencesTests
    if ($LASTEXITCODE -ne 0) { throw 'Association preference tests failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.hapticbridge.mobile.AssociationProofTests
    if ($LASTEXITCODE -ne 0) { throw 'Association proof tests failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.hapticbridge.mobile.ListeningAudioTests
    if ($LASTEXITCODE -ne 0) { throw 'Listening audio drain test failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.hapticbridge.mobile.MotionValuesTests
    if ($LASTEXITCODE -ne 0) { throw 'Motion or calibration tests failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.hapticbridge.mobile.HidProbeTranscriptTests
    if ($LASTEXITCODE -ne 0) { throw 'USB input probe transcript tests failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.hapticbridge.mobile.UpdateTests
    if ($LASTEXITCODE -ne 0) { throw 'Automatic update tests failed.' }
    $fixture = Join-Path $work.FullName 'stereo-fixture.wav'
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.kishilab.diagnostics.LabPcmFixtures $fixture
    if ($LASTEXITCODE -ne 0) { throw 'WAV fixture generation failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.kishilab.diagnostics.PcmTests $fixture
    if ($LASTEXITCODE -ne 0) { throw 'PCM playback test failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.hapticbridge.mobile.SessionTests
    if ($LASTEXITCODE -ne 0) { throw 'Mobile session tests failed.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.hapticbridge.mobile.RenderingAndTapTests
    if ($LASTEXITCODE -ne 0) { throw 'Rendering and tap gesture tests failed.' }
    $universalTests = @(
        (Join-Path $PSScriptRoot 'universal-lab/UniversalEffects.java'),
        (Join-Path $PSScriptRoot 'universal-lab/GamePcm.java'),
        (Join-Path $PSScriptRoot 'universal-lab/UniversalEffectsTests.java')
    )
    & $javac.FullName --release 8 -encoding UTF-8 -classpath "$($classes.FullName);$($testClasses.FullName)" -d $testClasses.FullName @universalTests
    if ($LASTEXITCODE -ne 0) { throw 'Universal effects host tests failed to compile.' }
    & $java -cp "$($classes.FullName);$($testClasses.FullName)" dev.kishilab.diagnostics.UniversalEffectsTests
    if ($LASTEXITCODE -ne 0) { throw 'Universal effects host tests failed.' }
    if ($HostOnly) { $buildSucceeded = $true; return }
    Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'assets') -File | Copy-Item -Destination $assets.FullName
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot '../src/HapticBridge.UI/Assets/RazerDualSenseInstaller.png') -Destination (Join-Path $assets.FullName 'logo.png')
    # Gradle compiles the Java Activity and Compose together outside the source tree.
    Copy-Item "$PSScriptRoot/standalone/*" -Destination $work.FullName
    $env:JAVA_HOME = Split-Path $javac.DirectoryName -Parent
    $env:HB_MOBILE = $PSScriptRoot
    $xml = Get-Content $manifestPath -Raw
    $xml.Replace('package="dev.hapticbridge.mobile"', '').Replace('<application ', '<application android:icon="@drawable/hapticbridge" ') | Set-Content "$work/AndroidManifest.xml"
    New-Item -ItemType Directory "$work/res/drawable-nodpi" -Force | Out-Null
    Copy-Item "$assets/logo.png" "$work/res/drawable-nodpi/hapticbridge.png"
    & $Gradle -p $work.FullName assembleRelease --max-workers=2
    if ($LASTEXITCODE -ne 0) { throw 'Compose compilation failed.' }
    $aligned = (Get-ChildItem "$work/build/outputs/apk/release/*-unsigned.apk" | Select-Object -First 1).FullName
    if (!$DebugKey) { $DebugKey = Join-Path $tools 'hapticbridge-mobile-local-debug.jks' }
    $key = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($DebugKey)
    if (!(Test-Path -LiteralPath $key)) { throw 'An existing local debug signing key is required.' }
    $signer = Join-Path $buildTools 'lib/apksigner.jar'
    $apk = Join-Path $out.FullName "hapticbridge-mobile-$version.apk"
    & $java -jar $signer sign --ks $key --ks-key-alias hapticbridge --ks-pass pass:android --key-pass pass:android --out $apk $aligned
    if ($LASTEXITCODE -ne 0) { throw 'APK signing failed.' }
    & $java -jar $signer verify --min-sdk-version 29 --verbose $apk
    if ($LASTEXITCODE -ne 0) { throw 'APK signature verification failed.' }
    $digest = (Get-FileHash -LiteralPath $apk -Algorithm SHA256).Hash.ToLowerInvariant()
    "$digest  $([IO.Path]::GetFileName($apk))" | Set-Content -LiteralPath "$apk.sha256" -Encoding ascii
    Copy-Item -LiteralPath $fixture -Destination (Join-Path $out.FullName 'stereo-fixture.wav')
    "Built $apk"
    $buildSucceeded = $true

} finally {
    $buildPath = (Resolve-Path -LiteralPath $out.FullName).Path
    $workPath = (Resolve-Path -LiteralPath $work.FullName).Path
    if ($buildSucceeded -and (Split-Path $workPath -Parent) -eq $buildPath -and $work.Name -match '^work-[0-9a-f]{32}$') {
        Remove-Item -LiteralPath $workPath -Recurse -Force
    }
}
