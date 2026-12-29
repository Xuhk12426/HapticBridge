# Run from a clean, reviewed checkout on Windows x64. No machine-wide installs.
[CmdletBinding()]
param(
  [Parameter(Position=0,Mandatory=$true)]
  [ValidateSet('setup','run','status','pause','resume','stop','inspect','scheduled-inspect')]
  [string]$Action,
  [string]$ReviewedCommit
)
$ErrorActionPreference = 'Stop'
$root = 'D:\HapticBridge-Training'
$repo = Split-Path $PSScriptRoot -Parent
$py = "$root\python\tools\python.exe"
$worker = "$PSScriptRoot\local.py"
$marker = "$root\managed.hb"
$campaign = 'HapticBridge-Neural-Campaign'
$inspection = 'HapticBridge-Neural-Inspection'
$owner = "HapticBridge supervised training at $root"
function Check-Exit {
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE)" }
}
function Check-Storage {
    $sum = [long]0
    $todo = New-Object System.Collections.Stack
    $todo.Push($root)
    while ($todo.Count) {
        foreach ($file in Get-ChildItem -Force -LiteralPath $todo.Pop()) {
            if ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Managed storage contains a link: $file" }
            if ($file.PSIsContainer) { $todo.Push($file.FullName) }
            else { $sum += $file.Length }
            $sum += 8192
        }
    }
    if ($sum -gt 150000000000 -or ([IO.DriveInfo]::new('D')).AvailableFreeSpace -lt 50000000000) {
        throw 'Need 25 GB setup headroom inside 175 GB and a further 25 GB free.'
    }
}
function Install-Archive([string]$Name,[string]$Uri,[string]$Hash) {
    if (Test-Path "$root\$Name\.installed-$Hash") { return }
    Check-Storage
    $zip = "$root\$Name.zip"
    $algo = if ($Hash.Length -eq 128) {'SHA512'} else {'SHA256'}
    for ($i=0; $i -lt 3; $i++) {
        if ((Test-Path $zip) -and (Get-FileHash $zip -Algorithm $algo).Hash -eq $Hash) { break }
        & curl.exe --fail --silent --show-error --location --retry 2 --continue-at - --output $zip $Uri
        if ((Test-Path $zip) -and (Get-FileHash $zip -Algorithm $algo).Hash -eq $Hash) { break }
        if ($LASTEXITCODE -eq 0 -or $LASTEXITCODE -eq 33) { Remove-Item -LiteralPath $zip }
    }
    if ((Get-FileHash $zip -Algorithm $algo).Hash -ne $Hash) { throw "$Name download incomplete or changed" }
    # Extract into a new folder. Never delete a pre-existing directory.
    $work = "$root\$Name.$([guid]::NewGuid())"
    [IO.Compression.ZipFile]::ExtractToDirectory($zip,$work)
    New-Item -ItemType File "$work\.installed-$Hash" | Out-Null
    if (Test-Path "$root\$Name") { throw "Unexpected existing installation of $Name" }
    Move-Item -LiteralPath $work -Destination "$root\$Name"
    Remove-Item -LiteralPath $zip
}
function Register-Worker($Name,$Mode,$Trigger,$Duration) {
    $previous = Get-ScheduledTask -TaskPath '\' -TaskName $Name -ErrorAction SilentlyContinue
    if ($previous -and ($previous.Description -ne $owner -or $previous.State -eq 'Running')) {
        throw "Refusing to replace existing or active task $Name"
    }
    $argsText = '-NoProfile -NonInteractive -File "' + $PSCommandPath + '" ' + $Mode
    $exe = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
    $jobAction = New-ScheduledTaskAction -Execute $exe -Argument $argsText -WorkingDirectory $repo
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew `
        -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries -ExecutionTimeLimit $Duration `
        -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5)
    Register-ScheduledTask -TaskName $Name -Action $jobAction -Trigger $Trigger -Principal $principal `
        -Settings $settings -Description $owner -Force | Out-Null
    $check = Get-ScheduledTask -TaskName $Name -TaskPath '\'
    if ($check.Actions[0].Arguments -ne $argsText -or !$check.Settings.Enabled) { throw "$Name not configured" }
}
if ($Action -eq 'setup') {
    if ($ReviewedCommit -notmatch '^[0-9a-fA-F]{40}$' -or (git -C $repo rev-parse HEAD) -ne $ReviewedCommit) {
        throw 'Need the exact independently reviewed HEAD'
    }
    if (git -C $repo status --porcelain --untracked-files=all) { throw 'Use a clean reviewed checkout' }
    Check-Exit
    if (!(Test-Path $root)) {
        New-Item -ItemType Directory $root | Out-Null
        Set-Content -LiteralPath $marker -Value 'HB-managed-workspace-v1' -Encoding ASCII
    }
}
if (((Get-Item -LiteralPath $root).Attributes -band [IO.FileAttributes]::ReparsePoint) -or
    (Get-Content -LiteralPath $marker) -ne 'HB-managed-workspace-v1') { throw 'Unexpected training folder' }
$env:TEMP = $env:TMP = "$root\tmp"
$env:PYTHONNOUSERSITE = '1'
$env:PYTHONPATH = ''
$env:PYTHONHOME = ''
$env:PYTHONUTF8 = '1'
$env:PIP_CACHE_DIR = "$root\pip-cache"
$env:TORCH_HOME = "$root\torch"
$env:CUDA_CACHE_PATH = "$root\cuda-cache"
$env:DOTNET_CLI_HOME = "$root\dotnet-home"
$env:DOTNET_ROOT = "$root\dotnet"
$env:NUGET_PACKAGES = "$root\nuget"
$env:NUGET_HTTP_CACHE_PATH = "$root\nuget-http"
$env:NUGET_SCRATCH = "$root\tmp"
$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
$env:OMP_NUM_THREADS = $env:OPENBLAS_NUM_THREADS = $env:MKL_NUM_THREADS = '1'
function Use-Jdk {
    $java = @(Get-ChildItem -LiteralPath "$root\jdk" -Directory)
    if ($java.Count -ne 1) { throw 'Expected one pinned JDK' }
    $env:JAVA_HOME = $java[0].FullName
    $env:PATH = "$env:JAVA_HOME\bin;" + $env:PATH
}
$env:PATH = "$root\vgmstream;$root\dotnet;" + $env:PATH
if ($Action -eq 'run') { Use-Jdk }
if ($Action -eq 'setup') {
    if ((Get-ScheduledTask -TaskName $campaign -ErrorAction SilentlyContinue).State -eq 'Running') { throw 'Campaign already running' }
    New-Item -ItemType Directory -Force $env:TEMP | Out-Null
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    Install-Archive python 'https://api.nuget.org/v3-flatcontainer/python/3.12.10/python.3.12.10.nupkg' '0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8'
    Install-Archive vgmstream 'https://github.com/vgmstream/vgmstream/releases/download/r2168/vgmstream-win64.zip' '692d45070852a35c1fa42726aa3c9de528e44eec925d37d99b1074256b99a229'
    Install-Archive jdk 'https://github.com/adoptium/temurin17-binaries/releases/download/jdk-17.0.21.1%2B2/OpenJDK17U-jdk_x64_windows_hotspot_17.0.21.1_2.zip' 'eafba0944f777abdc74d5aad16049c9b5a1275b6ce99e2939ba9f7f3e6f08c87'
    Use-Jdk
    & javac -version; Check-Exit
    Install-Archive dotnet 'https://builds.dotnet.microsoft.com/dotnet/Sdk/10.0.405/dotnet-sdk-10.0.405-win-x64.zip' '0f6f74b00a3a610520f722ae54ef00fdd5039df797eae23f42ed705a0d7d156759ca4aedbf888f5039d60d75e9a547e330e03e3f73a567a06c519fb09237c282'
    Check-Storage
    & $py -m ensurepip; Check-Exit
    & $py -m pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: --retries 3 -r "$PSScriptRoot\local-requirements.txt"; Check-Exit
    & $py -m pip check; Check-Exit
    & $py -m pip freeze | Set-Content -Encoding ASCII "$root\installed.txt"; Check-Exit
    & $py -c 'import win32job, torch, soundfile, onnxruntime, scipy, psutil'; Check-Exit
    & dotnet build -c Release "$repo\tests\NeuralLab" --disable-build-servers -m:1; Check-Exit
    & $py $worker prepare --commit $ReviewedCommit; Check-Exit
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $interval = New-ScheduledTaskTrigger -Once -At (Get-Date).AddHours(3) -RepetitionInterval (New-TimeSpan -Hours 3)
    Register-Worker $inspection 'scheduled-inspect' $interval (New-TimeSpan -Minutes 20)
    $verified = (Get-ScheduledTask -TaskName $inspection).Triggers[0].Repetition.Interval
    if ([Xml.XmlConvert]::ToTimeSpan($verified).TotalHours -ne 3) { throw 'Inspection trigger mismatch' }
    $before = Get-Date
    Start-ScheduledTask -TaskName $inspection
    for ($i=0; $i -lt 60; $i++) {
        $report = Get-Item "$root\inspections\latest.json" -ErrorAction SilentlyContinue
        if ($report -and $report.LastWriteTime -ge $before) { break }
        Start-Sleep -Seconds 1
    }
    if (!$report -or $report.LastWriteTime -lt $before) { throw 'Scheduled inspection did not run' }
    Register-Worker $campaign 'run' (New-ScheduledTaskTrigger -AtLogOn -User $user) ([TimeSpan]::Zero)
    $before = Get-Date
    Start-ScheduledTask -TaskName $campaign
    for ($i=0; $i -lt 60; $i++) {
        $report = Get-Item "$root\monitor.json" -ErrorAction SilentlyContinue
        if ($report -and $report.LastWriteTime -ge $before) { break }
        Start-Sleep -Seconds 1
    }
    if (!$report -or $report.LastWriteTime -lt $before) { throw 'Supervisor did not start. Check supervisor-error.json.' }
    & $py $worker status; Check-Exit
} elseif ($Action -eq 'scheduled-inspect') {
    & $py $worker inspect --ai; Check-Exit
} else {
    & $py $worker $Action; Check-Exit
    if ($Action -eq 'resume') { Start-ScheduledTask -TaskName $campaign }
}
