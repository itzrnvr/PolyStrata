$ProgressPreference='SilentlyContinue'
'=== first WHEA event on 29 Nov: full message ==='
$w = Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='Microsoft-Windows-WHEA-Logger'; StartTime=(Get-Date '2026-11-29 08:00'); EndTime=(Get-Date '2026-11-29 10:00')} -ErrorAction SilentlyContinue | Sort-Object TimeCreated | Select-Object -First 1
if ($w) { ($w.Message -replace '\s+',' ') }
'=== PCI endpoints (not on bus 0): location | name | parent port ==='
Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.InstanceId -like 'PCI\*' } | ForEach-Object { $loc = (Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName 'DEVPKEY_Device_LocationInfo' -ErrorAction SilentlyContinue).Data; if ($loc -and $loc -notmatch 'bus 0,') { $par = (Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName 'DEVPKEY_Device_Parent' -ErrorAction SilentlyContinue).Data; $ploc = (Get-PnpDeviceProperty -InstanceId $par -KeyName 'DEVPKEY_Device_LocationInfo' -ErrorAction SilentlyContinue).Data; "$loc | $($_.FriendlyName) | parent $ploc" } } | Sort-Object
'=== which drives are on which disk ==='
Get-Disk | ForEach-Object { $id = $_.ObjectId; "disk $($_.Number) $($_.FriendlyName) $([int]($_.Size/1GB)) GB bus=$($_.BusType) | partitions: " + ((Get-Partition -DiskNumber $_.Number -ErrorAction SilentlyContinue | Where-Object DriveLetter | ForEach-Object { "$($_.DriveLetter):" }) -join ' ') }
'=== battery now ==='
Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue | ForEach-Object { "charge=$($_.EstimatedChargeRemaining)% status=$($_.BatteryStatus) (1 other,2 AC,3 charged,4 low,5 critical,6 charging) design=$([int]($_.DesignVoltage))mV" }
try { $bs = Get-CimInstance -Namespace root\wmi -ClassName BatteryStatus -ErrorAction Stop | Select-Object -First 1; "PowerOnline=$($bs.PowerOnline) Charging=$($bs.Charging) Discharging=$($bs.Discharging)" } catch { 'BatteryStatus WMI: not available' }
'=== Kernel-Power Thermal-Operational records ==='
Get-WinEvent -LogName 'Microsoft-Windows-Kernel-Power/Thermal-Operational' -ErrorAction SilentlyContinue | ForEach-Object { "$($_.TimeCreated.ToString('MM-dd HH:mm:ss')) id=$($_.Id) " + (($_.Message -replace '\s+',' ').Substring(0, [Math]::Min(200, ($_.Message -replace '\s+',' ').Length))) }
'=== battery report (read-only, written to D:\perf500k\oc) ==='
& powercfg /batteryreport /output D:\perf500k\oc\battery.html /duration 3 2>&1 | Select-Object -First 3
"battery.html: " + (Test-Path D:\perf500k\oc\battery.html)
'=== engine source size ==='
$m = Get-ChildItem D:\PolyStrata-500k\engine\src -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum; "engine/src: $($m.Count) files, $([int]($m.Sum/1MB)) MB"
'=== dump analysis (cdb with a command file) ==='
$cdb = 'C:\Program Files (x86)\Windows Kits\10\Debuggers\x64\cdb.exe'
$out = 'D:\perf500k\oc\analyze-9f.txt'
$p = Start-Process -FilePath $cdb -ArgumentList @('-z','C:\Windows\Minidump\112926-13265-01.dmp','-cf','D:\perf500k\oc\oc-cdb-cmds.txt') -NoNewWindow -PassThru -RedirectStandardOutput $out -RedirectStandardError 'D:\perf500k\oc\analyze-9f.err'
if (-not $p.WaitForExit(150000)) { 'cdb still running after 150 s' } else { "cdb finished" }
"analyze lines: " + @(Get-Content $out -ErrorAction SilentlyContinue).Count
Get-Content $out -ErrorAction SilentlyContinue | Where-Object { $_ -match 'BUGCHECK_STR|IMAGE_NAME|MODULE_NAME|PROCESS_NAME|FAILURE_BUCKET|STACK_TEXT|Implicit thread|BLOCKED_IRP|DevObj|Device object|Driver Object|\+0x|nvlddmkm|ACPI|Arg[1-4]|SYMBOL_NAME|STACK_COMMAND|IRP_|IMAGE_VERSION|OS_VERSION|Uptime|Unable|error|not found|\*\*\*' } | Select-Object -First 85 | ForEach-Object { $_.TrimEnd().Substring(0, [Math]::Min(165, $_.TrimEnd().Length)) }
'=== END ==='
