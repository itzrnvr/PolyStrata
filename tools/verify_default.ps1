$ErrorActionPreference = 'Continue'
$lock = 'D:/PolyStrata/gpu/gpu-lock.ps1'
$ok = $false
for ($i = 0; $i -lt 60; $i++) {
  & $lock -Action acquire -Owner main -Purpose 'verify tail-skip default printed (reverted to 4)' -Minutes 10 -Port 8091 | Out-Null
  if ($LASTEXITCODE -eq 0) { $ok = $true; break }
  Start-Sleep 15
}
if (-not $ok) { 'GPU-LOCK-BUSY'; exit 2 }
$base = 'D:\PolyStrata\terminal'
$exe = 'D:\PolyStrata-zha\engine\build-zha\strata-poly.exe'
try {
  'EXE: ' + $exe
  'EXE_TIME: ' + (Get-Item $exe).LastWriteTime.ToString('HH:mm:ss')
  $env:STRATA_PROFILE_SAVE = Join-Path $base 'verify-default-profile-save.txt'
  & $exe --model 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ2_M.gguf' --max-context 8192 --kv q8_0 --expert-profile (Join-Path $base 'bench-profile.txt') --conversation-cache-mib 0 --tokens '371,157021,161319,220' --max-new 4 2>&1 | Select-String 'tail skip|cache set' | ForEach-Object { $_.Line.Trim().Substring(0,[Math]::Min(110,$_.Line.Trim().Length)) }
  Remove-Item Env:\STRATA_PROFILE_SAVE -ErrorAction SilentlyContinue
} finally {
  Start-Sleep 2
  & $lock -Action release -Owner main | Out-Null
}