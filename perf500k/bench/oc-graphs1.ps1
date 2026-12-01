$ProgressPreference='SilentlyContinue'
'=== D:\PolyStrata-deploy: files ==='
Get-ChildItem D:\PolyStrata-deploy -File | Where-Object { $_.Extension -match '^\.(ps1|json|md|txt|cmd)$' } | ForEach-Object { "$(if ($_.PSIsContainer) {'<DIR>'} else {[string][int]($_.Length/1KB) + ' KB'}) $($_.LastWriteTime.ToString('MM-dd HH:mm')) $($_.Name)" } | Select-Object -First 30
'=== config folder ==='
Get-ChildItem D:\PolyStrata-deploy\config -File -ErrorAction SilentlyContinue | ForEach-Object { "$([int]($_.Length/1KB)) KB $($_.LastWriteTime.ToString('MM-dd HH:mm')) $($_.Name)" }
'=== start.ps1 ==='
Get-Content D:\PolyStrata-deploy\start.ps1 -ErrorAction SilentlyContinue | ForEach-Object { $_.Substring(0, [Math]::Min(190, $_.Length)) } | Select-Object -First 70
'=== the engine process command line now ==='
(Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" | Select-Object -First 1).CommandLine
'=== git: worktrees and status ==='
git -C D:\PolyStrata-zha worktree list 2>&1 | ForEach-Object { "$_" }
"--- D:\PolyStrata-500k status (branch, changed files) ---"
git -C D:\PolyStrata-500k branch --show-current 2>&1 | ForEach-Object { "branch: $_" }
git -C D:\PolyStrata-500k status --short 2>&1 | Select-Object -First 14 | ForEach-Object { "$_" }
"--- D:\PolyStrata-zha status ---"
git -C D:\PolyStrata-zha branch --show-current 2>&1 | ForEach-Object { "branch: $_" }
git -C D:\PolyStrata-zha status --short 2>&1 | Select-Object -First 8 | ForEach-Object { "$_" }
'=== engine repo AGENTS.md (first 30 lines) ==='
Get-Content D:\PolyStrata-500k\AGENTS.md -ErrorAction SilentlyContinue | Select-Object -First 30 | ForEach-Object { $_.Substring(0, [Math]::Min(170, $_.Length)) }
'=== zcode data folders ==='
foreach ($p in (Join-Path $env:USERPROFILE '.zcode'), (Join-Path $env:USERPROFILE '.zcode\sessions')) { if (Test-Path $p) { "$p : $(@(Get-ChildItem $p -ErrorAction SilentlyContinue).Count) entries" } else { "$p : not present" } }
'=== END ==='
