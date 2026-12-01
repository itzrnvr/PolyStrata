$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$py = 'C:\Users\babys\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe'
if (-not (Test-Path $py)) { $py = 'python' }
"python: $py"
& $py 'D:\perf500k\patches\patch1_decode_stats.py' 'D:\PolyStrata-500k\engine\src\poly\main.cpp'
"patch exit: $LASTEXITCODE"
git -C D:\PolyStrata-500k diff --stat
