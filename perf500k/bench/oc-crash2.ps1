$ProgressPreference='SilentlyContinue'
function L($ev, $n) { $m = ($ev.Message -replace '\s+',' '); if ($m.Length -gt $n) { $m = $m.Substring(0,$n) }; "$($ev.TimeCreated.ToString('MM-dd HH:mm:ss')) [$($ev.ProviderName)] id=$($ev.Id) $m" }
'=== 27 Nov to now: boot, shutdown, unexpected shutdown, bugcheck ==='
Get-WinEvent -FilterHashtable @{LogName='System'; Id=41,1074,6005,6006,6008,1001; StartTime=(Get-Date '2026-11-27 00:00')} -ErrorAction SilentlyContinue | Sort-Object TimeCreated | ForEach-Object { L $_ 150 } | Select-Object -First 40
'=== all minidumps and live kernel reports (last 30 days) ==='
foreach ($p in 'C:\Windows\Minidump','C:\Windows\LiveKernelReports') { Get-ChildItem $p -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -gt (Get-Date).AddDays(-30) } | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm:ss')) $([int]($_.Length/1MB)) MB $($_.FullName)" } }
'=== WHEA and nvlddmkm events per day (last 10 days) ==='
Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=(Get-Date).AddDays(-10)} -ErrorAction SilentlyContinue | Where-Object { $_.ProviderName -match 'WHEA|nvlddmkm' } | Group-Object { $_.TimeCreated.ToString('MM-dd') + ' ' + $_.ProviderName -replace 'Microsoft-Windows-','' + ' id=' + $_.Id } | Sort-Object Name | ForEach-Object { "$($_.Name)  x$($_.Count)" }
'=== the two WHEA events on 29 Nov (full text) ==='
Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='Microsoft-Windows-WHEA-Logger'; StartTime=(Get-Date '2026-11-29 08:00'); EndTime=(Get-Date '2026-11-29 10:00')} -ErrorAction SilentlyContinue | Sort-Object TimeCreated | ForEach-Object { L $_ 950 }
'=== one nvlddmkm 153 event (xml) ==='
$e = Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='nvlddmkm'; StartTime=(Get-Date '2026-11-29 08:00')} -ErrorAction SilentlyContinue | Sort-Object TimeCreated | Select-Object -First 1
if ($e) { $x = $e.ToXml(); $x.Substring(0, [Math]::Min(900, $x.Length)) }
'=== which device sits behind root port 00:02.4 ==='
$nv = (Get-PnpDevice -Class Display | Where-Object { $_.InstanceId -like 'PCI\VEN_10DE*' } | Select-Object -First 1).InstanceId
"nvidia location: " + (Get-PnpDeviceProperty -InstanceId $nv -KeyName 'DEVPKEY_Device_LocationInfo' -ErrorAction SilentlyContinue).Data
$par = (Get-PnpDeviceProperty -InstanceId $nv -KeyName 'DEVPKEY_Device_Parent' -ErrorAction SilentlyContinue).Data
"parent: $par"
"parent location: " + (Get-PnpDeviceProperty -InstanceId $par -KeyName 'DEVPKEY_Device_LocationInfo' -ErrorAction SilentlyContinue).Data
"parent name: " + (Get-PnpDeviceProperty -InstanceId $par -KeyName 'DEVPKEY_Device_FriendlyName' -ErrorAction SilentlyContinue).Data
'=== WER kernel reports ==='
foreach ($d in Get-ChildItem 'C:\ProgramData\Microsoft\Windows\WER\ReportArchive','C:\ProgramData\Microsoft\Windows\WER\ReportQueue' -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^Kernel_' }) {
  "--- $($d.Name)  ($($d.LastWriteTime.ToString('MM-dd HH:mm:ss')))"
  $w = Join-Path $d.FullName 'Report.wer'
  if (Test-Path $w) { Get-Content $w -ErrorAction SilentlyContinue | Select-String -Pattern '^EventType=|^EventTime=|^FriendlyEventName=|^Sig\[\d\]\.Value=|^AppName=|^ReportIdentifier=' | Select-Object -First 12 | ForEach-Object { $_.Line } }
}
'=== dump analysis (cdb) ==='
$cdb = 'C:\Program Files (x86)\Windows Kits\10\Debuggers\x64\cdb.exe'
$out = 'D:\perf500k\oc\analyze-9f.txt'
$args2 = @('-z', 'C:\Windows\Minidump\112926-13265-01.dmp', '-c', '".sympath srv*D:\perf500k\oc\sym*https://msdl.microsoft.com/download/symbols; .reload; !analyze -v; !devobj ffffaf0f8b8a7300; q"')
$p = Start-Process -FilePath $cdb -ArgumentList $args2 -NoNewWindow -PassThru -RedirectStandardOutput $out -RedirectStandardError 'D:\perf500k\oc\analyze-9f.err'
if (-not $p.WaitForExit(150000)) { 'cdb still running after 150 s' } else { "cdb exit $($p.ExitCode)" }
Get-Content $out -ErrorAction SilentlyContinue | Select-String -Pattern 'BUGCHECK_STR|IMAGE_NAME|MODULE_NAME|PROCESS_NAME|FAILURE_BUCKET|STACK_TEXT|Implicit thread|BLOCKED_IRP|DevObj|Device object|Driver Object|\+0x|nvlddmkm|ACPI|Arg[1-4]|OS_VERSION|System Uptime|DEBUG_FLR|SYMBOL_NAME|STACK_COMMAND' | Select-Object -First 75 | ForEach-Object { $_.Line.Substring(0, [Math]::Min(175, $_.Line.Length)) }
'=== END ==='
