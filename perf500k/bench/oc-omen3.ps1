$ProgressPreference='SilentlyContinue'
$base = Join-Path $env:LOCALAPPDATA 'Packages\AD2F1837.OMENCommandCenter_v10z8vjag6ke6\LocalCache\Local\HPOMEN'
function Slice($file, $pat) { Get-Content (Join-Path $base $file) -ErrorAction SilentlyContinue | Select-String -Pattern $pat | Select-Object -First 40 | ForEach-Object { $l = $_.Line; $l.Substring(11, [Math]::Min(170, $l.Length - 11)) } }
'=== Pl1Clip 28 Nov: 10:30 to 12:10 (time, event) ==='
Slice 'Pl1Clip_20261128.log' '^2026-11-28 (10:[3-5]|11:|12:0)'
'=== Pl1Clip 28 Nov: 18:55 to 19:55 ==='
Slice 'Pl1Clip_20261128.log' '^2026-11-28 (18:5|19:)'
'=== Pl1Clip 29 Nov: 08:55 to 09:40 ==='
Slice 'Pl1Clip_20261129.log' '^2026-11-29 (08:5|09:[0-3])'
'=== Pl1Clip 29 Nov: 14:55 to 15:17 ==='
Slice 'Pl1Clip_20261129.log' '^2026-11-29 (14:5|15:)'
'=== Battery Drain (True) count per day ==='
foreach ($f in 'Pl1Clip_20261126.log','Pl1Clip_20261127.log','Pl1Clip_20261128.log','Pl1Clip_20261129.log') { $c = (Select-String -Path (Join-Path $base $f) -Pattern 'Battery Drain \(True\)' -ErrorAction SilentlyContinue).Count; $h = (Select-String -Path (Join-Path $base $f) -Pattern '_irOverheatThreshold' -ErrorAction SilentlyContinue).Count; $p = (Select-String -Path (Join-Path $base $f) -Pattern '_irPl1Threshold' -ErrorAction SilentlyContinue).Count; "$f  battery-drain-on=$c  overheat-handled=$h  pl1-clip=$p" }
'=== HPOMENBG 28 Nov 19:30-19:52, without the database lines ==='
Get-Content (Join-Path $base 'HPOMENBG_20261128_003.log') -ErrorAction SilentlyContinue | Select-String -Pattern '^2026-11-28 19:(3|4|5)' | Where-Object { $_.Line -notmatch 'Adding to DB|IsValidConnection' } | Select-Object -First 28 | ForEach-Object { $l = $_.Line; $l.Substring(11, [Math]::Min(185, $l.Length - 11)) }
'=== HPOMENBG 29 Nov 09:08-09:20, without the database lines ==='
Get-Content (Join-Path $base 'HPOMENBG_20261129_004.log') -ErrorAction SilentlyContinue | Select-String -Pattern '^2026-11-29 09:(0[89]|1)' | Where-Object { $_.Line -notmatch 'Adding to DB|IsValidConnection' } | Select-Object -First 22 | ForEach-Object { $l = $_.Line; $l.Substring(11, [Math]::Min(185, $l.Length - 11)) }
'=== D:\FanControl (newest 40 files) ==='
Get-ChildItem D:\FanControl -Recurse -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 40 | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm:ss')) $([int]($_.Length/1KB)) KB $($_.FullName.Substring(13))" }
'=== OmenMon folder ==='
Get-ChildItem 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release' -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 12 | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm:ss')) $([int]($_.Length/1KB)) KB $($_.Name)" }
'=== END ==='
