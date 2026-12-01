$ProgressPreference='SilentlyContinue'
'=== .dsh in the user profile ==='
$d = Join-Path $env:USERPROFILE '.dsh'
if (Test-Path $d) { Get-ChildItem $d -Force | ForEach-Object { "$(if ($_.PSIsContainer) {'<DIR>'} else {[string][int]($_.Length/1KB) + ' KB'}) $($_.Name)  $($_.LastWriteTime.ToString('MM-dd HH:mm'))" } } else { 'no .dsh in the profile' }
'=== dsh session project folders ==='
$s = Join-Path $d 'sessions'
if (Test-Path $s) { Get-ChildItem $s -Directory | ForEach-Object { $n = @(Get-ChildItem $_.FullName -Recurse -File -Filter '*.zstd' -ErrorAction SilentlyContinue).Count; $last = (Get-ChildItem $_.FullName -Recurse -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1).LastWriteTime; "$($_.Name) | sessions=$n | last=$last" } } else { 'no sessions folder' }
'=== other harness data folders in the profile ==='
Get-ChildItem $env:USERPROFILE -Directory -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^\.(dsh|deepseek|hermes|opencode|claude|codex|factory|amp|crush|kilo|qwen|gemini|cursor|aider|goose|openhands|ltm|agent)' } | ForEach-Object { "$($_.Name)  $($_.LastWriteTime.ToString('MM-dd HH:mm'))" }
'=== D:\FanControl: docs and notes (md, txt, json at top level, newest 25) ==='
Get-ChildItem D:\FanControl -File -ErrorAction SilentlyContinue | Where-Object { $_.Extension -match '^\.(md|txt|json|yaml|yml|ps1|py|cmd)$' -and $_.Length -gt 300 } | Sort-Object LastWriteTime -Descending | Select-Object -First 25 | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm')) $([int]($_.Length/1KB)) KB $($_.Name)" }
'=== END ==='
