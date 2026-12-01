$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = 'D:\PolyStrata-500k'
$py = 'C:\Users\babys\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe'
if (-not (Test-Path $py)) { $py = 'python' }
$patch = 'D:\perf500k\patches\patch1_decode_stats.py'
$target = Join-Path $root 'engine\src\poly\main.cpp'
"target exists: $(Test-Path $target)"
& $py $patch $target
if ($LASTEXITCODE -ne 0) { "PATCH_FAILED"; exit 1 }
'--- diff ---'
Set-Location $root
git diff --stat
git diff -- engine/src/poly/main.cpp | Select-Object -First 120
