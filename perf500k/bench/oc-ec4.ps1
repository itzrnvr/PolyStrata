$ProgressPreference='SilentlyContinue'
'=== lines in the scripts that mention a raw driver or an API call ==='
Select-String -Path D:\FanControl\Failsafe\watch.ps1,D:\FanControl\v2\watchd.py -Pattern 'R0OmenMon|DeviceIoControl|CreateFile[ABW]?\(' -ErrorAction SilentlyContinue | Select-Object -First 8 | ForEach-Object { "$($_.Filename):$($_.LineNumber): $($_.Line.Trim().Substring(0, [Math]::Min(140, $_.Line.Trim().Length)))" }
'=== how watchd.py and watch.ps1 use OmenMon ==='
Select-String -Path D:\FanControl\Failsafe\watch.ps1,D:\FanControl\v2\watchd.py -Pattern 'OmenMon' -ErrorAction SilentlyContinue | Select-Object -First 14 | ForEach-Object { "$($_.Filename):$($_.LineNumber): $($_.Line.Trim().Substring(0, [Math]::Min(150, $_.Line.Trim().Length)))" }
'=== small scripts ==='
foreach ($f in 'killec.cmd','deploy_tray.cmd','restart_gui.cmd','omenkey.cmd','steward.cmd') { "--- $f"; Get-Content (Join-Path D:\FanControl $f) -ErrorAction SilentlyContinue | Select-Object -First 22 | ForEach-Object { $_.Substring(0, [Math]::Min(165, $_.Length)) } }
'=== last 14 commands OmenDash sent ==='
Get-Content D:\FanControl\telemetry\commands.log -Tail 14 -ErrorAction SilentlyContinue | ForEach-Object { $_.Substring(0, [Math]::Min(120, $_.Length)) }
'=== Windows EC events today, time list ==='
(Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='ACPI'; StartTime=(Get-Date).Date} -ErrorAction SilentlyContinue | Sort-Object TimeCreated | ForEach-Object { $_.TimeCreated.ToString('HH:mm') + ' id' + $_.Id }) -join '  '
'=== END ==='
