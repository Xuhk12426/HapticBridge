[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Output,
    [Parameter(Mandatory)][string]$Compiler,
    [string]$Dotnet = 'dotnet',
    [string]$Feed,
    [switch]$UnsignedCandidate
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$stage = [IO.Path]::GetFullPath($Output)
if (Test-Path -LiteralPath $stage) { throw 'Use a new output folder to avoid mixing releases.' }
$pin = 'CED531310B694CF7EA64FDFBEC8A562B2F010C92'
if (!$UnsignedCandidate) {
    $certificate = Get-Item -LiteralPath "Cert:\CurrentUser\My\$pin"
    if (!$certificate.HasPrivateKey) { throw 'The established release identity is unavailable.' }
}
function Set-ReleaseSignature([string]$Path) {
    Set-AuthenticodeSignature -FilePath $Path -Certificate $certificate -HashAlgorithm SHA256 | Out-Null
    $signed = Get-AuthenticodeSignature -LiteralPath $Path
    if ($signed.SignerCertificate.Thumbprint -ne $pin -or $signed.Status -notin 'Valid','UnknownError','NotTrusted') {
        throw "Release signature check failed for $Path"
    }
    if ($signed.Status -ne 'Valid') { Write-Warning "Windows reports $($signed.Status). Independently verify signed bytes before publication." }
}
$payload = Join-Path $stage 'win'
$source = @()
if ($Feed) { $source = @('--source', $Feed) }
& $Dotnet publish "$root/src/HapticBridge.UI" -c Release -r win-x64 --self-contained false -m:1 -o $payload @source
if ($LASTEXITCODE) { throw 'Windows publish failed.' }
$exe = Join-Path $payload 'HapticBridge.exe'
if ((Get-Item $exe).VersionInfo.FileVersion -ne '3.0.0.0') { throw 'Unexpected version.' }
if (Get-ChildItem $payload -Recurse -File | Where-Object Extension -In '.pfx','.jks','.keystore','.key','.log','.pdb') {
    throw 'Unexpected private or development files.'
}
if (!$UnsignedCandidate) {
    & $Dotnet publish "$root/tools/VerifyWindowsPackage" -c Release -m:1 -o "$stage/verifier" @source
    if ($LASTEXITCODE) { throw 'Package verifier build failed.' }
    $verifier = "$stage/verifier/VerifyWindowsPackage.dll"
    $binaries = & $Dotnet $verifier --required-binaries
    if ($LASTEXITCODE -or !$binaries) { throw 'Missing package binary list.' }
    foreach ($binary in $binaries) { Set-ReleaseSignature (Join-Path $payload $binary) }
    & "$root/tools/New-UpdatePackageManifest.ps1" -PackageDirectory $payload
    & $Dotnet $verifier $payload
    if ($LASTEXITCODE) { throw 'Package verification failed.' }
} else {
    'Unsigned local qualification only. Do not distribute.' | Set-Content "$stage/UNSIGNED.txt"
}
$zip = Join-Path $stage 'HapticBridge-3.0.0-alpha.1-Windows-x64.zip'
[IO.Compression.ZipFile]::CreateFromDirectory($payload, $zip)
& $Compiler "/O$stage" "/DPayload=$payload" "$PSScriptRoot/Windows.iss"
if ($LASTEXITCODE) { throw 'Inno Setup failed.' }
$setup = Join-Path $stage 'HapticBridge-3.0.0-alpha.1-Setup-x64.exe'
if (!$UnsignedCandidate) {
    Set-ReleaseSignature $setup
    & $Dotnet $verifier --installer $setup
    if ($LASTEXITCODE) { throw 'Installer verification failed.' }
}
foreach ($file in $setup,$zip) {
    $hash = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $([IO.Path]::GetFileName($file))" | Set-Content -LiteralPath "$file.sha256" -Encoding ascii
    if ((Get-FileHash -LiteralPath $file).Hash -ne $hash) { throw 'Digest mismatch.' }
}
