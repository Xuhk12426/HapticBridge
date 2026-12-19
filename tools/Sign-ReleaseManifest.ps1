[CmdletBinding()]
param([Parameter(Mandatory)][string]$AssetsDirectory)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $AssetsDirectory).Path
$pin = 'CED531310B694CF7EA64FDFBEC8A562B2F010C92'
$certificate = Get-Item -LiteralPath "Cert:/CurrentUser/My/$pin"
if (!$certificate.HasPrivateKey) { throw 'The established release signing key is unavailable.' }
$manifest = Join-Path $root 'manifest.json'
$signatureFile = Join-Path $root 'manifest.sig'
$bytes = [IO.File]::ReadAllBytes($manifest)
$key = [Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($certificate)
if (!$key) { throw 'The release signing key is not RSA.' }
try {
    $signature = $key.SignData($bytes, [Security.Cryptography.HashAlgorithmName]::SHA256,
        [Security.Cryptography.RSASignaturePadding]::Pkcs1)
    if (!$key.VerifyData($bytes, $signature, [Security.Cryptography.HashAlgorithmName]::SHA256,
        [Security.Cryptography.RSASignaturePadding]::Pkcs1)) { throw 'Release manifest signature failed verification.' }
} finally { $key.Dispose() }
[IO.File]::WriteAllBytes($signatureFile, $signature)
$sums = Join-Path $root 'SHA256SUMS.txt'
$lines = @([IO.File]::ReadAllLines($sums) | Where-Object { $_ -notmatch '  manifest\.sig$' })
$hash = (Get-FileHash -LiteralPath $signatureFile -Algorithm SHA256).Hash.ToLowerInvariant()
[IO.File]::WriteAllText($sums, (($lines + "$hash  manifest.sig") -join "`n") + "`n", [Text.Encoding]::ASCII)
