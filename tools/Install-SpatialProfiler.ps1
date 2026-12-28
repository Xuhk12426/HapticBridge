[CmdletBinding()]
param([switch]$Vulkan,[switch]$Remove)
$ErrorActionPreference = 'Stop'
$homePath = Join-Path $env:LOCALAPPDATA 'HapticBridge\SpatialPrototype'
$dest = Join-Path $homePath 'profiler'
$stage = "$dest.install"
$old = "$dest.previous"
function Assert-PlainPackage([string]$dir) {
    if (Test-Path -LiteralPath $dir) {
        if ((Get-Item -LiteralPath $dir -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {throw 'Linked directory'}
        if (Get-ChildItem -LiteralPath $dir -Recurse -Force | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint } | Select-Object -First 1) {
            throw 'Linked contents in profiler package. Inspect before proceeding.'
        }
    }
}
function Clear-Package([string]$dir) {
    if (Test-Path -LiteralPath $dir) {
        Assert-PlainPackage $dir
        Remove-Item -LiteralPath $dir -Recurse
    }
}
# Reject linked ancestors before creating the dedicated package root.
$parent = [IO.DirectoryInfo]::new($homePath)
while ($parent) {
    if ($parent.Exists -and ($parent.Attributes -band [IO.FileAttributes]::ReparsePoint)) {throw 'Linked package parent'}
    $parent = $parent.Parent
}
[IO.Directory]::CreateDirectory($homePath) | Out-Null
$leasePath = Join-Path $homePath '.profiler.lock'
if ((Test-Path -LiteralPath $leasePath) -and ((Get-Item -LiteralPath $leasePath -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'Linked profiler lock'
}
try { $lease=[IO.FileStream]::new($leasePath,[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None) }
catch { throw 'The profiler package is in use or being changed. Wait for it to finish.' }
try {
# Do not terminate any process or remove a package in use. A process with
# inaccessible executable identity is treated conservatively.
foreach ($process in Get-Process -Name 'llama-server' -ErrorAction SilentlyContinue) {
    if (!$process.Path -or $process.Path.StartsWith($dest, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Finish or cancel local profiling before modifying the shared package.'
    }
}
foreach ($dir in @($dest,$stage,$old)) { Assert-PlainPackage $dir }
if (!(Test-Path $dest) -and (Test-Path $old)) {Move-Item $old $dest}
Clear-Package $stage
Clear-Package $old
if ($Remove) {Clear-Package $dest; return}
if ([IO.DriveInfo]::new([IO.Path]::GetPathRoot($dest)).AvailableFreeSpace -lt 10GB) {throw 'Allow 10 GiB free for download and update.'}
$variant='cpu'
$hash='6ddc1b22f4d41c191097cb1474e6ccc64d76f006c2b178cb04c61e64cddc103f'
$manifestPin='A5A00740C3B11A6563C4BEA913D6A6E6DDD840A41D59D6394C8CA7C6CE3709B8'
if ($Vulkan) {$variant='vulkan'; $hash='77549767d85ad0fa04d8c5823394baad7b24ee032e2f444b065c65d51e125a07';$manifestPin='3019F6449103D4D879008897EC7969F8E728B26166FAB5479ED05733EA7E9BE6'}
New-Item -ItemType Directory -Path $stage -Force | Out-Null
try {
    function Get-PinnedFile($url,$file,$expected) {
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $file
        if ((Get-FileHash $file).Hash -ne $expected) {throw "Hash mismatch for $file"}
    }
    Write-Output "Downloading and verifying the pinned $variant runtime..."
    Get-PinnedFile "https://github.com/ggml-org/llama.cpp/releases/download/b13368/llama-b13368-bin-win-$variant-x64.zip" "$stage\engine.zip" $hash
    Expand-Archive "$stage\engine.zip" "$stage\runtime"
    $server = Get-ChildItem "$stage\runtime" -Recurse -Filter llama-server.exe | Select-Object -First 1
    if (!$server) {throw 'Missing server'}
    $manifest=@{}
    Get-ChildItem $server.DirectoryName -File | Where-Object {$_.Name -eq 'llama-server.exe' -or $_.Extension -eq '.dll'} | ForEach-Object {
        Copy-Item $_.FullName $stage
        $manifest[$_.Name]=(Get-FileHash $_.FullName).Hash
    }
    [string[]]$names=@($manifest.Keys)
    [Array]::Sort($names,[StringComparer]::Ordinal)
    $canonical=[Text.StringBuilder]::new()
    foreach($name in $names){[void]$canonical.Append($name).Append([char]0).Append($manifest[$name].ToUpperInvariant()).Append([char]10)}
    $sha=[Security.Cryptography.SHA256]::Create()
    try{$actual=[BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($canonical.ToString()))).Replace('-','')}
    finally{$sha.Dispose()}
    if($actual -ne $manifestPin){throw 'Extracted runtime manifest differs from pinned archive.'}
    $manifest | ConvertTo-Json | Set-Content "$stage\engine.json" -Encoding Ascii
    $notices=Join-Path $stage 'licenses'
    New-Item -ItemType Directory -Path $notices -Force | Out-Null
    foreach($notice in @('llama.cpp-LICENSE.txt','Qwen-Apache-2.0-LICENSE.txt','NOTICE.md')){
        $source=Join-Path (Join-Path $PSScriptRoot 'profiler-licenses') $notice
        if(!(Test-Path -LiteralPath $source -PathType Leaf)){throw 'Missing profiler license notice.'}
        Copy-Item -LiteralPath $source -Destination $notices
    }
    Get-ChildItem $server.DirectoryName -File | Where-Object {$_.Name -like 'LICENSE*' -or $_.Name -like 'NOTICE*'} |
        ForEach-Object {Copy-Item -LiteralPath $_.FullName -Destination $notices}
    Clear-Package "$stage\runtime"
    Remove-Item "$stage\engine.zip"
    $model='Qwen3.5-4B-Q4_K_M.gguf'
    $modelHash = '00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4'
    $existingModel = Join-Path $dest $model
    if ((Test-Path -LiteralPath $existingModel -PathType Leaf) -and (Get-FileHash -LiteralPath $existingModel).Hash -eq $modelHash) {
        # CPU/Vulkan engine changes do not need a second model download. Stage
        # a temporary verified copy so interruption cannot remove the active model.
        Write-Output "Reusing verified model weights..."
        Copy-Item -LiteralPath $existingModel -Destination "$stage\$model"
        if ((Get-FileHash -LiteralPath "$stage\$model").Hash -ne $modelHash) { throw 'Staged model copy failed integrity verification.' }
    } else {
        Write-Output "Downloading and verifying optional model weights (about 2.7 GB)..."
        Get-PinnedFile "https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/e87f176479d0855a907a41277aca2f8ee7a09523/$model" "$stage\$model" $modelHash
    }
    Write-Output "Activating verified package..."
    if (Test-Path $dest) {Move-Item $dest $old}
    Move-Item $stage $dest
    Clear-Package $old
    Write-Output "Optional profiler package installed."
} finally {
    if (!(Test-Path $dest) -and (Test-Path $old)) {Move-Item $old $dest}
    Clear-Package $stage
}

} finally { $lease.Dispose() }
