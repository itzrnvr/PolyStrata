$ProgressPreference='SilentlyContinue'
$base = Join-Path $env:LOCALAPPDATA 'Packages\AD2F1837.OMENCommandCenter_v10z8vjag6ke6\LocalCache\Local'
'=== Omen processes: path and command line ==='
Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^Omen' } | ForEach-Object { "$($_.Name) pid=$($_.ProcessId) started=$($_.CreationDate.ToString('MM-dd HH:mm:ss')) :: $($_.ExecutablePath) $($_.CommandLine)" }
'=== files in HPOMEN (newest 45) ==='
Get-ChildItem (Join-Path $base 'HPOMEN') -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 45 | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm:ss')) $([int]($_.Length/1KB)) KB $($_.Name)" }
'=== HPOMENBG log of 28 Nov: format samples ==='
$f28 = Get-ChildItem (Join-Path $base 'HPOMEN') -File -Filter 'HPOMENBG_20261128*.log' | Sort-Object Name | Select-Object -Last 1
if ($f28) { $all = Get-Content $f28.FullName; "file $($f28.Name) lines $($all.Count)"; $all | Select-Object -First 4 | ForEach-Object { $_.Substring(0, [Math]::Min(230, $_.Length)) }; '...'; $all | Select-String -Pattern ' 19:4[0-9]:' | Select-Object -First 10 | ForEach-Object { $_.Line.Substring(0, [Math]::Min(230, $_.Line.Length)) } }
'=== PL1 clip logs ==='
foreach ($n in 'Pl1Clip_20261128.log','Pl1Clip_20261129.log','Pl1Clip_20261130.log') { "--- $n"; Get-Content (Join-Path $base "HPOMEN\$n") -ErrorAction SilentlyContinue | Select-Object -First 14 | ForEach-Object { $_.Substring(0, [Math]::Min(200, $_.Length)) } }
'=== HP_UNIFIEDBG (today) ==='
Get-Content (Join-Path $base 'HPOMEN\HP_UNIFIEDBG_20261130.log') -ErrorAction SilentlyContinue | Select-Object -First 12 | ForEach-Object { $_.Substring(0, [Math]::Min(200, $_.Length)) }
'=== omen_ms.db ==='
& C:\Python313\python.exe D:\perf500k\oc\oc_omen_db.py 2>&1 | ForEach-Object { "$_" }
'=== power and thermal event logs that are enabled ==='
Get-WinEvent -ListLog '*Power*','*Thermal*','*ACPI*' -ErrorAction SilentlyContinue | Where-Object { $_.RecordCount -gt 0 } | ForEach-Object { "$($_.LogName) records=$($_.RecordCount)" }
'=== END ==='
