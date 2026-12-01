$ProgressPreference='SilentlyContinue'
$ev = 'D:\FanControl\telemetry\events_v2.jsonl'
$pat = '"iso":"2026-11-28T(1[01]:)|"iso":"2026-11-28T19:[2-5]|"iso":"2026-11-29T(0[89]:)|"iso":"2026-11-29T1(4:5|5:[0-2])'
Select-String -Path $ev -Pattern $pat | ForEach-Object { $_.Line } | Set-Content D:\perf500k\oc\ev_windows.jsonl -Encoding ascii
"ev_windows lines: " + @(Get-Content D:\perf500k\oc\ev_windows.jsonl).Count
Copy-Item D:\PolyStrata\gpu\monitor.log D:\perf500k\oc\gpu-monitor.log -Force
Copy-Item D:\PolyStrata\gpu\gpu-events.log D:\perf500k\oc\gpu-events.log -Force
$ogh = Join-Path $env:LOCALAPPDATA 'Packages\AD2F1837.OMENCommandCenter_v10z8vjag6ke6\LocalCache\Local\HPOMEN'
if (Test-Path D:\perf500k\oc\omendash.tar) { Remove-Item D:\perf500k\oc\omendash.tar -Force }
& tar.exe -cf D:\perf500k\oc\omendash.tar -C D:\FanControl telemetry\thermal_guard.log telemetry\health_2min.log telemetry\commands.log hazard.json hazard_state.json steward_state.json steward_episodes.csv health.log killer2.log killer_supervisor.log killer_dup.log failsafe.log actnow.log crash.log keepalive_OmenDash.log v2\watchd.log -C D:\FanControl\Dash MainWindow.xaml.cs CmdQ.cs keepalive.ps1 run-omen-dash-keepalive-hidden.vbs SysInfo.cs TrayIcon.cs MainWindow.xaml GraphControl.cs -C C:\Users\babys\Downloads\OmenMon-0.61.1-Release OmenMon.xml -C $ogh Pl1Clip_20261126.log Pl1Clip_20261127.log Pl1Clip_20261128.log Pl1Clip_20261129.log HPOMENBG_20261128_003.log HPOMENBG_20261129_004.log -C D:\perf500k\oc ev_windows.jsonl battery.html analyze-9f.txt gpu-monitor.log gpu-events.log 2>&1 | Select-Object -First 5
"tar: $([int]((Get-Item D:\perf500k\oc\omendash.tar).Length/1MB)) MB"
'=== project gpu monitor.log, 28 Nov 11:30 to 13:20 ==='
Select-String -Path D:\PolyStrata\gpu\monitor.log -Pattern '^2026-11-28T1(1:[3-5]|2:|3:[01])' | ForEach-Object { $_.Line.Substring(0, [Math]::Min(200, $_.Line.Length)) } | Select-Object -First 8
'=== project gpu monitor.log, 29 Nov 09:00 to 09:40 ==='
Select-String -Path D:\PolyStrata\gpu\monitor.log -Pattern '^2026-11-29T09:[0-3]' | ForEach-Object { $_.Line.Substring(0, [Math]::Min(200, $_.Line.Length)) } | Select-Object -First 8
'=== gpu-events.log around the two events ==='
Select-String -Path D:\PolyStrata\gpu\gpu-events.log -Pattern '2026-11-2(8T11:|9T09:)' | ForEach-Object { $_.Line.Substring(0, [Math]::Min(220, $_.Line.Length)) } | Select-Object -First 24
'=== END ==='
