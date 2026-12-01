$ProgressPreference='SilentlyContinue'
'=== appx packages (HP / OMEN) ==='
Get-AppxPackage | Where-Object { $_.Name -match 'HP|OMEN|Omen' } | ForEach-Object { "$($_.Name) | $($_.Version) | $($_.PackageFamilyName)" }
'=== services (HP / OMEN) ==='
Get-Service | Where-Object { $_.DisplayName -match 'OMEN|Omen|^HP' -or $_.Name -match 'OMEN|Omen|^HP' } | ForEach-Object { "$($_.Status) $($_.StartType) $($_.Name) | $($_.DisplayName)" }
'=== running processes (OMEN / HP) ==='
Get-Process | Where-Object { $_.Name -match 'omen|^HP' } | ForEach-Object { "$($_.Name) pid=$($_.Id)" }
'=== top-level folders named OMEN / HP / Dash ==='
foreach ($r in @('C:\ProgramData', $env:LOCALAPPDATA, $env:APPDATA, 'C:\Program Files', ${env:ProgramFiles(x86)})) { Get-ChildItem $r -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'OMEN|Omen|^HP|Dash' } | ForEach-Object { "$($_.FullName)  (changed $($_.LastWriteTime.ToString('MM-dd HH:mm')))" } }
'=== files changed since 27 Nov inside HP / OMEN data folders (newest first, 10 per folder) ==='
$dirs = @()
foreach ($r in @('C:\ProgramData', $env:LOCALAPPDATA, $env:APPDATA, (Join-Path $env:LOCALAPPDATA 'Packages'))) { $dirs += Get-ChildItem $r -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'OMEN|Omen|HP' } | ForEach-Object { $_.FullName } }
foreach ($d in $dirs) {
  $f = Get-ChildItem $d -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -gt (Get-Date '2026-11-27') -and $_.Length -gt 200 } | Sort-Object LastWriteTime -Descending | Select-Object -First 10
  if ($f) { "--- $d"; $f | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm:ss')) $([int]($_.Length/1KB)) KB $($_.FullName.Substring($d.Length))" } }
}
'=== project gpu monitor.log, 28 Nov 19:00 to 21:00 ==='
Select-String -Path D:\PolyStrata\gpu\monitor.log -Pattern '^2026-11-28T(19|20):' | ForEach-Object { $_.Line.Substring(0, [Math]::Min(240, $_.Line.Length)) }
'=== nvidia-smi now (read-only) ==='
& nvidia-smi '--query-gpu=pstate,clocks.gr,clocks.max.gr,clocks.mem,power.draw,power.limit,enforced.power.limit,temperature.gpu,fan.speed,utilization.gpu' '--format=csv'
& nvidia-smi -q -d PERFORMANCE | Select-String -Pattern 'Performance State|Clocks Event Reasons|Clocks Throttle Reasons|Slowdown|Power Cap|Idle|Sync|Brake|Display Clock' | ForEach-Object { $_.Line.Trim() }
'=== END ==='
