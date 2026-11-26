$ErrorActionPreference = 'Continue'
$lock = 'D:/PolyStrata/gpu/gpu-lock.ps1'
$ok = $false
for ($i = 0; $i -lt 90; $i++) {
  & $lock -Action acquire -Owner main -Purpose 'Task B: 250K four-arm (base/DFlash2/K8V4/both), natural cache' -Minutes 25 -Port 8091 | Out-Null
  if ($LASTEXITCODE -eq 0) { $ok = $true; break }
  Start-Sleep 20
}
if (-not $ok) { 'GPU-LOCK-BUSY after wait'; exit 2 }
$base = 'D:\PolyStrata\terminal'
$py = Join-Path $base '.venv\Scripts\python.exe'
try {
  Set-Location $base
  'EXE_TIME: ' + (Get-Item 'D:\PolyStrata-zha\engine\build-zha\strata-poly.exe').LastWriteTime.ToString('HH:mm:ss')
  'IDS250K_TOKENS: ' + ((Get-Content (Join-Path $base 'ids250k.txt') -Raw).Split(',').Count)
  & $py (Join-Path $base 'bench_taskB.py') 2>&1 | Select-Object -Last 25
} finally {
  $pidfile = Join-Path $base 'own_engine.pid'
  if (Test-Path $pidfile) {
    $mypid = [int](Get-Content $pidfile -Raw).Trim()
    $proc = Get-Process -Id $mypid -ErrorAction SilentlyContinue
    if ($proc) { Stop-Process -Id $mypid -Force -ErrorAction SilentlyContinue; $proc.WaitForExit(10000) | Out-Null }
    Remove-Item $pidfile -ErrorAction SilentlyContinue
  }
  Start-Sleep 2
  & $lock -Action release -Owner main | Out-Null
}