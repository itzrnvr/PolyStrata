$ProgressPreference='SilentlyContinue'
"=== $(Get-Date -Format 'HH:mm:ss') build ==="
$l = Get-Content D:\perf500k-v3\build-v3.log
"lines: $($l.Count)"
$steps = @($l | Where-Object { $_ -match '^\[\d+/\d+\]' })
if ($steps.Count) { "last step: $($steps[-1].Substring(0, [Math]::Min(140, $steps[-1].Length)))" }
$done = @($l | Where-Object { $_ -match '^BUILD_EXIT|^BUILD_END' })
if ($done.Count) { $done | ForEach-Object { $_ } } else { "compiler processes running: $(@(Get-Process -Name nvcc,cl,cicc,ptxas,ninja -ErrorAction SilentlyContinue).Count)" }
"files in build dir: $(@(Get-ChildItem D:\PolyStrata-v3\engine\build-v3 -Recurse -File -ErrorAction SilentlyContinue).Count)"
"exe present: $(Test-Path D:\PolyStrata-v3\engine\build-v3\strata-poly.exe)"
"CPU: $(Get-Content D:\FanControl\status.json -Raw)"
"charger power changes today: $(@(Get-WinEvent -FilterHashtable @{LogName='System'; Id=105; StartTime=(Get-Date).Date} -ErrorAction SilentlyContinue).Count)"
'=== END ==='
