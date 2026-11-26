$ErrorActionPreference = 'Continue'
$lock = 'D:/PolyStrata/gpu/gpu-lock.ps1'
$ok = $false
for ($i = 0; $i -lt 90; $i++) {
  & $lock -Action acquire -Owner main -Purpose 'tail-skip default 6 guard on second set (BACKENDS.md)' -Minutes 25 -Port 8091 | Out-Null
  if ($LASTEXITCODE -eq 0) { $ok = $true; break }
  Start-Sleep 20
}
if (-not $ok) { 'GPU-LOCK-BUSY after wait'; exit 2 }
$base = 'D:\PolyStrata\terminal'
$py = Join-Path $base '.venv\Scripts\python.exe'
$exe = 'D:\PolyStrata-zha\engine\build-zha\strata-poly.exe'
try {
  Set-Location $base
  'EXE_TIME: ' + (Get-Item $exe).LastWriteTime.ToString('HH:mm:ss')
  '--- DEFAULT CHECK (no --tail-skip) ---'
  $env:STRATA_PROFILE_SAVE = Join-Path $base 'default-check-profile-save.txt'
  & $exe --model 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ2_M.gguf' --max-context 8192 --kv q8_0 --expert-profile (Join-Path $base 'bench-profile.txt') --conversation-cache-mib 0 --tokens '371,157021,161319,220' --max-new 4 2>&1 | Select-String 'tail skip|cache set' | ForEach-Object { $_.Line.Trim().Substring(0,[Math]::Min(110,$_.Line.Trim().Length)) }
  Remove-Item Env:\STRATA_PROFILE_SAVE -ErrorAction SilentlyContinue
  '--- GUARD (second set) ---'
  & $py (Join-Path $base 'bench_guard.py') 2>&1 | Select-Object -Last 30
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