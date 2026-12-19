# Luna • 2.6.0-alpha.8 • Windows x64 and Mobile 71

This historical handoff describes the original Alpha 8 candidate. For the audit correction branch, use the [correction report](verification/alpha8-corrections/REPORT.md), the signed Windows file manifest steps below, and `tools/create_corresponding_source.py`. All staging remains local until an explicit publication decision.

Branch `dev/universal-effects`. Exact implementation commit `53d285260f2ab843ce81bd94d94620fe81f7b3d1`. The intended release HEAD is its direct child adding only this handoff, AGENTS.md and tools/check_alpha8.py. Resolve its full hash with the checks below. A commit cannot contain its own literal Git hash. The separate downloadable handoff includes it. No release or tag was created in cloud.

## Retrieve without changing existing work

Locate the existing repository with git remote -v and git worktree list and inspect sibling toolchain directories and prior release configuration. Do not print secrets. Clone into a fresh directory. If offline use the verified full bundle path as the clone URL after checking its SHA-256 against the supplied checksum. PowerShell 7.4+ from a Windows SDK developer shell, Git, gh, .NET 10 SDK, Python 3.11+ with Pillow, JDK 17, Android SDK 29/34 and build tools 35.0.0, prior Gradle/NDK/CMake environment matching pinned Artemis, adb and the existing signing stores are needed.

```powershell
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$true
git clone --branch dev/universal-effects https://github.com/Xuhk12426/HapticBridge.git HB-alpha8
Set-Location HB-alpha8
$head=git rev-parse HEAD
$head
if ((git rev-parse HEAD^) -ne '53d285260f2ab843ce81bd94d94620fe81f7b3d1' -or (git status --porcelain)) { throw 'Unexpected source revision' }
git diff --exit-code HEAD^ HEAD -- . ':!AGENTS.md' ':!docs/LOCAL_RELEASE_HANDOFF.md' ':!tools/check_alpha8.py'
$stage=Join-Path (Split-Path $PWD) "stage-$head"
New-Item -ItemType Directory $stage
$assets=Join-Path $stage assets
New-Item -ItemType Directory $assets
```

Stop on any failure. Use a new stage on retry. Never replace a missing key, bypass signer checks or publish a partial set.

## Verification

Read [release notes and benchmarks](RELEASE_2.6.0-alpha.8.md) for the algorithm, commands and cloud results. Mobile Java host suite, E waveform parity and signed rails, F/G route and recovery simulations, both benchmark sets and offline ARM64 HAR passed. The Windows staging helper was syntax checked only. No signed packages produced. G is custom USB. All Sensa paths require explicit attachment approval and are physically unverified.

|Device|Paths|
|---|---|
|0717 V2 Pro|E firmware-native signed stereo, existing physical evidence|
|071a Ultra|F/G one band, 10 ms|
|0724 V3 Pro HID 2.0.0.0|F baseline 30 ms or extended 10 ms, G SDK 10 ms, up to 3 bands and 2 events|
|0727 XL|Negotiated 10 ms three bands, F no events, G up to two, restore mode|
|0729 XL|Stream only 30 ms, F one or two bands, G two, no events|

Locally run the commands below and verify native WPF launch/exit, VIIPER, WASAPI, paired wireless, gain and grip trims, local cues and imported WAV, Artemis/Apollo association and ownership, reconnect, update/rollback per WINDOWS_UPDATE.md. Run emulator clean install and adb install -r from the previous officially signed integrated build, confirm settings and pairing retention. Test the prerelease feed and installer on a disposable installation. No Sensa hardware required. Keep standalone development artifacts separate.

```powershell
dotnet test tests/HapticBridge.Tests -c Release
./tools/Test-WirelessInterop.ps1 -JavaCompiler (Get-Command javac.exe).Source
dotnet publish src/HapticBridge.UI -c Release -r win-x64 --self-contained false -o "$stage/win"
$pin='CED531310B694CF7EA64FDFBEC8A562B2F010C92'
if (!(Test-Path "Cert:/CurrentUser/My/$pin")) {throw 'Locate established CN=HapticBridge signing store'}
Get-ChildItem "$stage/win/HapticBridge*.dll","$stage/win/HapticBridge.exe" | ForEach-Object { signtool sign /sha1 $pin /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 $_.FullName }
./tools/New-UpdatePackageManifest.ps1 -PackageDirectory "$stage/win"
dotnet run --project tools/VerifyWindowsPackage -c Release -- "$stage/win"
Compress-Archive "$stage/win/*" "$assets/HapticBridge-2.6.0-alpha.8-Windows-x64.zip"
```

Standalone dev.hapticbridge.mobile is a separate QA package. Use ./mobile/Build-Apk.ps1 -Toolchain $env:HAPTICBRIDGE_ANDROID_TOOLCHAIN -DebugKey $existingDebugKey only with an existing local debug key. Never put it into the integrated update feed. The script uses a debug signer and can create a key if missing.

## Integrated distribution

Resolve variables from the existing local release workspace. $artemis is the clean recursively initialized Artemis checkout at c5cf27f4dc822db0e863c4691e7a70c74bea977a. $openssl is the pinned Moonlight zip checked by prepare.py. Preserve the approved IPP-free OpenCV, OpenSSL replacement and 2.5.2 native library hashes. $native and $nativeManifest point to the approved ABI directories and JSON with abis map, $bt to build-tools/35.0.0, $keystore to the original Android keystore. Use existing private HAPTICBRIDGE_ANDROID_KEYSTORE_PASSWORD locally. Alias androiddebugkey, SHA-256 ffd1026ddaba1920d758e7aecb82f3e5061a8209df2b3d3825ab2cee11f4836c. Package dev.hapticbridge.artemislab.noirdebug, non-debuggable, API 29–target 34. If build inputs differ, reconcile with the previous corresponding source before proceeding.

```powershell
$lab='tools/ArtemisLab'
python "$lab/prepare.py" $artemis "$stage/game" --openssl-moonlight-archive $openssl
Push-Location "$stage/game"
try { ./gradlew.bat :app:assembleNonRoot_gameDebug } finally { Pop-Location }
$apk=Get-ChildItem "$stage/game/app/build/outputs/apk" -Recurse -Filter app-nonRoot_game-arm64-v8a-debug.apk
if (@($apk).Count -ne 1) {throw 'Check nonRoot_game split output'}
python "$lab/package_android_candidate.py" --version 2.6.0-alpha.8 --version-code 71 --build-dir $apk.DirectoryName --native-baseline-dir $native --native-manifest $nativeManifest --assets-dir $assets --keystore $keystore --keytool (Get-Command keytool.exe).Source --java (Get-Command java.exe).Source --build-tools $bt --signer-preflight "$lab/android_signer_preflight.py" --branding-check "$lab/check_branding.py"
git archive HEAD -o "$stage/HapticBridge.zip"
```

Assemble HapticBridge-2.6.0-alpha.8-Corresponding-Source.zip from this archive plus the clean prepared Android source, matching native dependency sources including any substituted binaries' sources, build instructions and license texts, following the prior release source layout. Include updated THIRD-PARTY-NOTICES.md separately. Exclude keys, caches, binaries, private configuration and local.properties. Audit and rebuild from the archive before staging both in assets. No restricted HAR SDK. Run python tools/check_alpha8.py $assets from the verified clean checkout. It checks staged files against android-verified.json, verifies the five updater Windows binaries, and writes manifest.json and SHA256SUMS.txt. Review all nine files. Both updaters need GitHub sha256 digests, exact Windows name above and HapticBridge-Mobile-2.6.0-alpha.8-{arm64-v8a,armeabi-v7a,x86,x86_64}.apk. Enable prereleases for testing.

## Only on explicit publication instruction

Confirm the branch on GitHub still equals $head (push this exact branch without force if importing a bundle and absent). Stop on tag/release collision. Use gh authenticated to Xuhk12426/HapticBridge. Review the draft before making it public.

```powershell
$repo='Xuhk12426/HapticBridge'
$tag='v2.6.0-alpha.8'
if ((gh api "repos/$repo/commits/dev/universal-effects" --jq .sha) -ne $head) {throw 'Remote mismatch'}
if (git ls-remote --tags "https://github.com/$repo.git" "refs/tags/$tag") {throw 'Tag exists'}
python tools/check_alpha8.py $assets
$files=(Get-ChildItem $assets -File).FullName
gh release create $tag @files --repo $repo --draft --prerelease --latest=false --target $head --title "HapticBridge $tag" --notes-file docs/RELEASE_2.6.0-alpha.8.md
function Confirm-Assets {
  $items=gh release view $tag --repo $repo --json assets | ConvertFrom-Json
  if ($items.assets.Count -ne 9) {throw 'Incomplete release'}
  foreach ($f in $files) {
    $row=@($items.assets | Where-Object name -eq (Split-Path $f -Leaf))
    if ($row.Count -ne 1 -or $row[0].digest -ne "sha256:$((Get-FileHash $f).Hash)") {throw "Digest mismatch $f"}
  }
}
Confirm-Assets
```

After all checks and draft review run `gh release edit $tag --repo $repo --draft=false --prerelease --latest=false`, repeat Confirm-Assets, verify tag commit, re-download into a fresh directory and compare all SHA-256 values. Check both updater feeds select the matching architecture and verify signatures before install. Never merge stable or retag an existing release.
