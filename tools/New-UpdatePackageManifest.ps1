[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$PackageDirectory,
    [string]$Thumbprint = 'CED531310B694CF7EA64FDFBEC8A562B2F010C92'
)

$ErrorActionPreference = 'Stop'
if ($Thumbprint -ne 'CED531310B694CF7EA64FDFBEC8A562B2F010C92') {
    throw 'The package must use the established HapticBridge release identity.'
}
$root = (Resolve-Path -LiteralPath $PackageDirectory).Path
$certificate = Get-Item -LiteralPath "Cert:\CurrentUser\My\$Thumbprint"
if (!$certificate.HasPrivateKey) { throw 'The release signing key is unavailable.' }
$manifestName = 'HapticBridge.package.json'
$signatureName = 'HapticBridge.package.sig'
$files = @(Get-ChildItem -LiteralPath $root -Recurse -Force)
if ($files | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }) {
    throw 'Package files must not be reparse points.'
}
$entries = @($files | Where-Object { !$_.PSIsContainer } | ForEach-Object {
    $relative = [IO.Path]::GetRelativePath($root, $_.FullName).Replace('\', '/')
    if ($relative -notin $manifestName, $signatureName) {
        [ordered]@{ path = $relative; sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant() }
    }
} | Sort-Object { $_.path })
if (!$entries.Count) { throw 'The package directory is empty.' }
$json = [ordered]@{ schema = 1; files = $entries } | ConvertTo-Json -Depth 5 -Compress
$bytes = [Text.UTF8Encoding]::new($false).GetBytes($json)
$key = [Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($certificate)
if (!$key) { throw 'The release signing key is not RSA.' }
try {
    $signature = $key.SignData($bytes, [Security.Cryptography.HashAlgorithmName]::SHA256,
        [Security.Cryptography.RSASignaturePadding]::Pkcs1)
} finally { $key.Dispose() }
[IO.File]::WriteAllBytes((Join-Path $root $manifestName), $bytes)
[IO.File]::WriteAllBytes((Join-Path $root $signatureName), $signature)
