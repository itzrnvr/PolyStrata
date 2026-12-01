$ProgressPreference='SilentlyContinue'
$base = Join-Path $env:LOCALAPPDATA 'Packages\AD2F1837.OMENCommandCenter_v10z8vjag6ke6\LocalCache\Local\HPOMEN'
function MinuteSummary($file, $pat) {
  Get-Content (Join-Path $base $file) -ErrorAction SilentlyContinue | Select-String -Pattern $pat | ForEach-Object {
    $l = $_.Line; $t = $l.Substring(11, 5)
    if ($l -match 'CpuTemp \(([\d.]+)\)') { [pscustomobject]@{ t = $t; k = 'cpu'; v = [double]$Matches[1] } }
    elseif ($l -match 'IrTemp \(([\d.]+)\).*_(ir\w+Threshold) \((\d+)\)') { [pscustomobject]@{ t = $t; k = 'IR ' + $Matches[2] + '@' + $Matches[3]; v = [double]$Matches[1] } }
    elseif ($l -match 'Battery Drain \(True\)') { [pscustomobject]@{ t = $t; k = 'battery-drain-on'; v = 0 } }
  } | Group-Object t | ForEach-Object { $c = ($_.Group | Where-Object { $_.k -eq 'cpu' }); $ir = ($_.Group | Where-Object { $_.k -ne 'cpu' -and $_.k -ne 'battery-drain-on' }); $bd = ($_.Group | Where-Object { $_.k -eq 'battery-drain-on' }); $s = $_.Name + ':'; if ($c) { $s += " cpu-throttle-events=$($c.Count) maxCpuTemp=$(($c | Measure-Object v -Maximum).Maximum)" }; foreach ($x in $ir) { $s += " [$($x.k) IrTemp=$($x.v)]" }; if ($bd) { $s += " [battery-drain x$($bd.Count)]" }; $s }
}
'=== OMEN Pl1Clip, 28 Nov, per minute 11:05-11:35 ==='
MinuteSummary 'Pl1Clip_20261128.log' '^2026-11-28 11:(0[5-9]|[123][0-9])'
'=== OMEN Pl1Clip, 28 Nov, per minute 19:25-19:55 ==='
MinuteSummary 'Pl1Clip_20261128.log' '^2026-11-28 19:(2[5-9]|[345][0-9])'
'=== OMEN Pl1Clip, 29 Nov, per minute 09:00-09:20 ==='
MinuteSummary 'Pl1Clip_20261129.log' '^2026-11-29 09:(0|1)'
'=== OMEN background log 28 Nov 19:40:10-19:40:59 (no database lines) ==='
Get-Content (Join-Path $base 'HPOMENBG_20261128_003.log') -ErrorAction SilentlyContinue | Select-String -Pattern '^2026-11-28 19:40:[1-5]' | Where-Object { $_.Line -notmatch 'Adding to DB|IsValidConnection' } | Select-Object -First 26 | ForEach-Object { $l = $_.Line; $l.Substring(11, [Math]::Min(190, $l.Length - 11)) }
'=== project gpu monitor.log, 28 Nov 10:50-11:20 ==='
Select-String -Path D:\PolyStrata\gpu\monitor.log -Pattern '^2026-11-28T11:' | ForEach-Object { $_.Line.Substring(0, [Math]::Min(215, $_.Line.Length)) }
'=== D:\FanControl top-level files ==='
Get-ChildItem D:\FanControl -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 30 | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm')) $([int]($_.Length/1KB)) KB $($_.Name)" }
'=== D:\FanControl\Dash tree (dirs + config-like files) ==='
Get-ChildItem D:\FanControl\Dash -ErrorAction SilentlyContinue | Select-Object -First 25 | ForEach-Object { "$(if ($_.PSIsContainer) {'<DIR>'} else {[string][int]($_.Length/1KB) + ' KB'}) $($_.Name)" }
'=== hazard.json ==='
$h = Get-Content D:\FanControl\hazard.json -Raw -ErrorAction SilentlyContinue; if ($h) { ($h -replace '\s+',' ').Substring(0, [Math]::Min(1100, ($h -replace '\s+',' ').Length)) }
'=== telemetry files: first 2 lines and last line ==='
foreach ($f in 'telemetry\thermal_guard.log','telemetry\health_2min.log','telemetry\events_v2.jsonl','telemetry\commands.log','telemetry\warm_trace.csv','steward_episodes.csv','health.log') {
  $p = Join-Path D:\FanControl $f; $fi = Get-Item $p -ErrorAction SilentlyContinue; if (-not $fi) { "$f : missing"; continue }
  $first = Get-Content $p -TotalCount 2 -ErrorAction SilentlyContinue | ForEach-Object { $_.Substring(0, [Math]::Min(330, $_.Length)) }
  $last = Get-Content $p -Tail 1 -ErrorAction SilentlyContinue | ForEach-Object { $_.Substring(0, [Math]::Min(330, $_.Length)) }
  "--- $f  ($([int]($fi.Length/1MB)) MB, changed $($fi.LastWriteTime.ToString('MM-dd HH:mm')))"; $first; '   ...'; $last
}
'=== END ==='
