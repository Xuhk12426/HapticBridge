#Requires -Version 7.0
param(
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$HapticBridgeFingerprint,
    [Parameter(Mandatory)][guid]$ApolloUuid,
    [Parameter(Mandatory)][string]$ApolloCertificate,
    [Parameter(Mandatory)][string]$OutputFile
)
$ErrorActionPreference = 'Stop'
# The maintainer selects the Apollo identity from the intended local installation.
# Read the public certificate only. This does not start or administer Apollo.
$apolloPath = (Resolve-Path -LiteralPath $ApolloCertificate).Path
$apollo = [Security.Cryptography.X509Certificates.X509Certificate2]::new($apolloPath)
$store = [Security.Cryptography.X509Certificates.X509Store]::new('My','CurrentUser')
try {
    $store.Open([Security.Cryptography.X509Certificates.OpenFlags]::ReadOnly)
    $matches = @($store.Certificates | Where-Object {
        $_.Subject -eq 'CN=HapticBridge' -and $_.FriendlyName -eq 'HapticBridge Wireless Host' -and
        $_.HasPrivateKey -and $_.NotAfter -gt [DateTime]::Now -and
        $_.GetCertHashString([Security.Cryptography.HashAlgorithmName]::SHA256) -eq $HapticBridgeFingerprint
    })
    if ($matches.Count -ne 1) { throw 'The exact existing HapticBridge host signing identity is required.' }
    $hostCert = $matches[0]
    $apolloPin = $apollo.GetCertHashString([Security.Cryptography.HashAlgorithmName]::SHA256).ToLowerInvariant()
    $body = "HBAP1" + [char]10 + $ApolloUuid.ToString('D') + [char]10 + $apolloPin + [char]10
    $key = [Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($hostCert)
    try {
        $signature = $key.SignData([Text.Encoding]::ASCII.GetBytes($body),
            [Security.Cryptography.HashAlgorithmName]::SHA256, [Security.Cryptography.RSASignaturePadding]::Pkcs1)
    } finally { $key.Dispose() }
    $proof = $body + [Convert]::ToBase64String($hostCert.RawData) + [char]10 +
        [Convert]::ToBase64String($signature) + [char]10
    $destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputFile)
    $file = [IO.File]::Open($destination, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
    try { $file.Write([Text.Encoding]::ASCII.GetBytes($proof)) } finally { $file.Dispose() }
    "Created host association for Apollo $ApolloUuid and HapticBridge $HapticBridgeFingerprint."
} finally {
    $store.Dispose()
    $apollo.Dispose()
}
