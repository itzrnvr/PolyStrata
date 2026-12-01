$ProgressPreference='SilentlyContinue'
"=== $(Get-Date -Format 'HH:mm:ss') state of D:\PolyStrata-v3 ==="
"exists: $(Test-Path D:\PolyStrata-v3)   files in engine\src: $(@(Get-ChildItem D:\PolyStrata-v3\engine\src -Recurse -File -ErrorAction SilentlyContinue).Count)   (the 500k worktree has $(@(Get-ChildItem D:\PolyStrata-500k\engine\src -Recurse -File -ErrorAction SilentlyContinue).Count))"
"branch: $(git -C D:\PolyStrata-v3 branch --show-current 2>&1)   HEAD: $(git -C D:\PolyStrata-v3 log --oneline -1 2>&1)"
'--- changed files ---'
git -C D:\PolyStrata-v3 status --short 2>&1 | Select-Object -First 16 | ForEach-Object { "  $_" }
"--- markers: decode stats in main.cpp: $((Select-String -Path D:\PolyStrata-v3\engine\src\poly\main.cpp -Pattern 'STRATA_DECODE_STATS' -ErrorAction SilentlyContinue).Count); graphs default: $((Select-String -Path D:\PolyStrata-v3\engine\src\poly\engine.hpp -Pattern 'bool graphs = ' -ErrorAction SilentlyContinue | ForEach-Object { $_.Line.Trim() }))"
"build script present: $(Test-Path D:\perf500k-v3\build-v3.bat)   build log present: $(Test-Path D:\perf500k-v3\build-v3.log)   build done marker: $(Test-Path D:\perf500k-v3\build-v3.done)"
"compiler processes running: $(@(Get-Process -Name nvcc,cl,clang-cl,cicc,ptxas -ErrorAction SilentlyContinue).Count)"
if (Test-Path D:\perf500k-v3\build-v3.log) { Get-Content D:\perf500k-v3\build-v3.log -Tail 3 | ForEach-Object { '  ' + $_.Substring(0, [Math]::Min(160, $_.Length)) } }
'=== END ==='
