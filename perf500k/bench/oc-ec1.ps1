$ProgressPreference='SilentlyContinue'
'[OLDEST]'
$o = Get-WinEvent -LogName System -Oldest -MaxEvents 1; $o.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss')
'[EVENTS]'
Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='ACPI'} -ErrorAction SilentlyContinue | Sort-Object TimeCreated | ForEach-Object { '{0} {1}' -f $_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss'), $_.Id }
'[PWR]'
Get-WinEvent -FilterHashtable @{LogName='System'; Id=105; StartTime=(Get-Date).AddDays(-14)} -ErrorAction SilentlyContinue | Sort-Object TimeCreated | ForEach-Object { $_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss') }
'[CMDS]'
Select-String -Path D:\FanControl\telemetry\commands.log -Pattern '^\d+\.\d+ (\d\d-\d\d) (\d\d):\d\d:\d\d pid=\d+ \{"cmd":"levels"' | ForEach-Object { $_.Matches[0].Groups[1].Value + ' ' + $_.Matches[0].Groups[2].Value } | Group-Object | Sort-Object Name | ForEach-Object { "$($_.Name) $($_.Count)" }
'[ECSICK]'
Select-String -Path D:\FanControl\failsafe.log,D:\FanControl\v2\watchd.log,D:\FanControl\v2\killer2.log,D:\FanControl\health.log -Pattern 'EC sick|Embedded Controller|ec_sick|did not land|write failed|EC write|EC read' -ErrorAction SilentlyContinue | Select-Object -Last 500 | ForEach-Object { $l = $_.Line; '{0}|{1}' -f $_.Filename, $l.Substring(0, [Math]::Min(140, $l.Length)) }
'[SYS]'
Get-CimInstance Win32_BIOS | ForEach-Object { "BIOS $($_.SMBIOSBIOSVersion) $($_.ReleaseDate) $($_.Manufacturer)" }
Get-CimInstance Win32_ComputerSystem | ForEach-Object { "Model $($_.Manufacturer) $($_.Model) family=$($_.SystemFamily)" }
'[DRV]'
Get-CimInstance Win32_SystemDriver | Where-Object { $_.Name -match 'omen|ring0|inpout|^acpi$|pmf|hpq|ommon|winio|pdc|ecsys|amdasl|amdgpio|usb4' } | ForEach-Object { "$($_.State) $($_.StartMode) $($_.Name) | $($_.PathName)" }
'[PROC]'
Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^Omen|^HP|python' } | ForEach-Object { $c = $_.CommandLine; if ($c) { $c = $c.Substring(0, [Math]::Min(110, $c.Length)) }; "$($_.Name) pid=$($_.ProcessId) $c" } | Sort-Object | Select-Object -First 24
'[ZCODE]'
Get-ChildItem $env:USERPROFILE, $env:APPDATA, $env:LOCALAPPDATA, (Join-Path $env:LOCALAPPDATA 'Programs'), 'D:\' -Directory -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'zcode|z-code|zai' } | ForEach-Object { "$($_.FullName)  $($_.LastWriteTime.ToString('MM-dd HH:mm'))" }
'[END]'
