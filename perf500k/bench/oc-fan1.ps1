$ProgressPreference='SilentlyContinue'
'=== D:\FanControl\fanoff_test.log: first 10 / last 12 lines ==='
Get-Content D:\FanControl\fanoff_test.log -TotalCount 10 -ErrorAction SilentlyContinue | ForEach-Object { $_.Substring(0, [Math]::Min(190, $_.Length)) }
'...'
Get-Content D:\FanControl\fanoff_test.log -Tail 12 -ErrorAction SilentlyContinue | ForEach-Object { $_.Substring(0, [Math]::Min(190, $_.Length)) }
'=== OmenMon folder: fanoff.cmd, fansilent.cmd, fanauto.cmd ==='
foreach ($f in 'fanoff.cmd','fansilent.cmd','fanauto.cmd') { $p = Join-Path 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release' $f; $c = (Get-Content $p -Raw -ErrorAction SilentlyContinue) -replace '\s+',' '; "$f : $c" }
'=== OmenMon.xml: fan-off or per-fan-off settings ==='
Select-String -Path C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.xml -Pattern 'Off|Disable|FanCount|Fan2|RightFan|Battery' | ForEach-Object { "L$($_.LineNumber): $($_.Line.Trim().Substring(0, [Math]::Min(150, $_.Line.Trim().Length)))" } | Select-Object -First 16
'=== OmenDash commands.log, 28 Nov 14:20 to 14:45 ==='
Select-String -Path D:\FanControl\telemetry\commands.log -Pattern ' 11-28 14:(2|3|4)' | Select-Object -First 24 | ForEach-Object { $_.Line.Substring(0, [Math]::Min(150, $_.Line.Length)) }
'=== health.log, 28 Nov 14:20 to 14:45 ==='
Select-String -Path D:\FanControl\health.log -Pattern '^11-28 14:(2|3|4)' | Select-Object -First 8 | ForEach-Object { $_.Line.Substring(0, [Math]::Min(190, $_.Line.Length)) }
'=== status.json now ==='
$s = Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue; if ($s) { ($s -replace '\s+',' ').Substring(0, [Math]::Min(500, ($s -replace '\s+',' ').Length)) } else { 'empty' }
'=== guard log: right-fan rpm now and other dated lines (last 6) ==='
Get-Content D:\FanControl\telemetry\thermal_guard.log -Tail 2 | ForEach-Object { $_.Substring(0, [Math]::Min(190, $_.Length)) }
Get-Content D:\FanControl\telemetry\thermal_guard.log | Select-String -Pattern 'KEEPALIVE|guard START' | Select-Object -Last 6 | ForEach-Object { $_.Line.Substring(0, [Math]::Min(170, $_.Line.Length)) }
'=== END ==='
