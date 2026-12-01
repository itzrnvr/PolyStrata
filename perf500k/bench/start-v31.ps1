$ErrorActionPreference = 'Stop'
$DeployRoot = 'D:\PolyStrata-deploy'
$Config     = 'D:\perf500k-v3\serve-v31.json'
$KeyFile    = Join-Path $DeployRoot 'api-key.txt'
$ServerPy   = Join-Path $DeployRoot 'serve\server.py'
$LogDir     = 'D:\perf500k-v3\logs'
$RunDir     = Join-Path $DeployRoot 'run'
$Lock       = 'D:\PolyStrata\gpu\gpu-lock.ps1'
$Owner      = 'main'
$Port       = 8080
$Health     = "http://127.0.0.1:$Port/health"

New-Item -ItemType Directory -Force -Path $LogDir, $RunDir | Out-Null

# 1. Stop any running deploy server cleanly
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $DeployRoot 'stop.ps1') | Out-Host
Start-Sleep -Seconds 2

# 2. Acquire GPU lock + start renew watchdog
$Python = 'D:\PolyStrata\terminal\.venv\Scripts\python.exe'
& powershell -NoProfile -ExecutionPolicy Bypass -File $Lock -Action acquire -Owner $Owner -Purpose 'v3.1 IQ3_M + DFlash2 serve' -Minutes 24 -Port $Port | Out-Host

$renewCmd = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + (Join-Path $DeployRoot 'renew.ps1') + '"'
$rr = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $renewCmd; CurrentDirectory = $DeployRoot }
if ($rr.ProcessId) { $rr.ProcessId | Set-Content (Join-Path $RunDir 'renew.pid') -Encoding ascii }

# 3. Launch server.py detached via WMI (no API key for easy Tailscale testing)
$srvOut = Join-Path $LogDir 'server-v31.out.log'
$srvErr = Join-Path $LogDir 'server-v31.err.log'
$cmd = 'cmd.exe /c ""' + $Python + '" "' + $ServerPy + '" --engine strata --config "' + $Config + '" --port ' + $Port + ' --host 0.0.0.0 --no-api-key > "' + $srvOut + '" 2> "' + $srvErr + '""'
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $DeployRoot }
Write-Host "LAUNCHER_PID: $($r.ProcessId)"

$pyPid = 0
for ($i = 0; $i -lt 40; $i++) {
    $py = Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*serve-v31.json*" } | Select-Object -First 1
    if ($py) { $pyPid = [int]$py.ProcessId; break }
    Start-Sleep -Milliseconds 500
}
if ($pyPid -gt 0) { $pyPid | Set-Content (Join-Path $RunDir 'server.pid') -Encoding ascii; Write-Host "SERVER_PID: $pyPid" }

# 4. Wait for health loaded=true
$up = $false
$deadline = (Get-Date).AddSeconds(180)
while ((Get-Date) -lt $deadline) {
    if ($pyPid -gt 0 -and -not (Get-Process -Id $pyPid -ErrorAction SilentlyContinue)) { break }
    try {
        $h = Invoke-RestMethod -Uri $Health -TimeoutSec 3 -ErrorAction Stop
        if ($h -and $h.service -eq 'strata' -and $h.loaded) { $up = $true; break }
    } catch { }
    Start-Sleep -Seconds 2
}

if (-not $up) {
    Write-Host 'SERVER_NOT_READY'
    if (Test-Path $srvErr) { Write-Host '--- server-v31.err.log ---'; Get-Content $srvErr -Tail 25 }
    $engLog = Join-Path $LogDir 'engine-v31.log'
    if (Test-Path $engLog) { Write-Host '--- engine-v31.log ---'; Get-Content $engLog -Tail 25 }
    exit 6
}

Write-Host "UP: true"
Write-Host "HEALTH: $($h | ConvertTo-Json -Compress)"
$engLog = Join-Path $LogDir 'engine-v31.log'
if (Test-Path $engLog) {
    Get-Content $engLog | Where-Object { $_ -match 'routed experts in VRAM|ZHA index:|selector codebooks:|DFlash2|doorbell' } | Select-Object -First 8
}
