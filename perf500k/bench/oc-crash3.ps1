$ProgressPreference='SilentlyContinue'
function L($ev, $n) { $m = ($ev.Message -replace '\s+',' '); if ($m.Length -gt $n) { $m = $m.Substring(0,$n) }; "$($ev.TimeCreated.ToString('MM-dd HH:mm:ss')) [$($_.ProviderName -replace 'Microsoft-Windows-','')] id=$($ev.Id) $m" }
'=== Kernel-Power 41 details ==='
Get-WinEvent -FilterHashtable @{LogName='System'; Id=41; StartTime=(Get-Date '2026-11-28 00:00')} -ErrorAction SilentlyContinue | Sort-Object TimeCreated | ForEach-Object {
  "--- $($_.TimeCreated.ToString('MM-dd HH:mm:ss'))"
  $x = [xml]$_.ToXml(); $i = 0
  foreach ($d in $x.Event.EventData.Data) { if ($i -lt 16 -and $d.Name -notmatch 'Lid|InputSuppression') { "$($d.Name)=$($d.'#text')" }; $i++ }
}
'=== WHEA and nvlddmkm and ACPI events per day (last 12 days) ==='
Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=(Get-Date).AddDays(-12)} -ErrorAction SilentlyContinue | Where-Object { $_.ProviderName -match 'WHEA|nvlddmkm|^ACPI$' } | ForEach-Object { '{0} {1} id={2}' -f $_.TimeCreated.ToString('MM-dd'), ($_.ProviderName -replace 'Microsoft-Windows-',''), $_.Id } | Group-Object | Sort-Object Name | ForEach-Object { "$($_.Name)  x$($_.Count)" }
'=== the first WHEA event on 29 Nov: all fields ==='
$w = Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='Microsoft-Windows-WHEA-Logger'; StartTime=(Get-Date '2026-11-29 08:00'); EndTime=(Get-Date '2026-11-29 10:00')} -ErrorAction SilentlyContinue | Sort-Object TimeCreated | Select-Object -First 1
if ($w) { ($w | Select-Object -ExpandProperty Property | ForEach-Object { "$_" }) -join ' | ' }
'=== events before the 28 Nov shutdown: 11:15 to 11:45 ==='
Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=(Get-Date '2026-11-28 11:15'); EndTime=(Get-Date '2026-11-28 11:45')} -ErrorAction SilentlyContinue | Where-Object { $_.ProviderName -match 'nvlddmkm|WHEA|ACPI|Kernel-Power|Display|Kernel-Processor-Power|Kernel-Boot|volmgr|BugCheck|^Disk$|stornvme|Ntfs|Kernel-General|Power-Troubleshooter|Hyper-V|Kernel-PnP' } | Sort-Object TimeCreated | ForEach-Object { L $_ 200 } | Select-Object -First 25
'=== events around the 29 Nov driver hang: 09:05 to 09:35 ==='
Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=(Get-Date '2026-11-29 09:05'); EndTime=(Get-Date '2026-11-29 09:35')} -ErrorAction SilentlyContinue | Where-Object { $_.ProviderName -match 'nvlddmkm|WHEA|ACPI|Kernel-Power|Display|Kernel-Processor-Power|Kernel-Boot|volmgr|BugCheck|^Disk$|stornvme|Ntfs|Kernel-General|Power-Troubleshooter|Hyper-V|Kernel-PnP' } | Sort-Object TimeCreated | ForEach-Object { L $_ 200 } | Select-Object -First 25
'=== PCI devices: location and name ==='
Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.InstanceId -like 'PCI\*' } | ForEach-Object { $loc = (Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName 'DEVPKEY_Device_LocationInfo' -ErrorAction SilentlyContinue).Data; if ($loc -match 'bus 0,') { "$loc | $($_.FriendlyName) | $($_.Class)" } } | Sort-Object
'=== dump analysis (cdb) ==='
$cdb = 'C:\Program Files (x86)\Windows Kits\10\Debuggers\x64\cdb.exe'
$out = 'D:\perf500k\oc\analyze-9f.txt'
$a = @('-z','C:\Windows\Minidump\112926-13265-01.dmp','-c','.sympath srv*D:\perf500k\oc\sym*https://msdl.microsoft.com/download/symbols','-c','.reload','-c','!analyze -v','-c','!devobj ffffaf0f8b8a7300','-c','q')
$p = Start-Process -FilePath $cdb -ArgumentList $a -NoNewWindow -PassThru -RedirectStandardOutput $out -RedirectStandardError 'D:\perf500k\oc\analyze-9f.err'
if (-not $p.WaitForExit(160000)) { 'cdb still running after 160 s' } else { "cdb exit $($p.ExitCode)" }
Get-Content $out -ErrorAction SilentlyContinue | Select-String -Pattern 'BUGCHECK_STR|IMAGE_NAME|MODULE_NAME|PROCESS_NAME|FAILURE_BUCKET|STACK_TEXT|Implicit thread|BLOCKED_IRP|DevObj|Device object|Driver Object|\+0x|nvlddmkm|ACPI|Arg[1-4]|SYMBOL_NAME|STACK_COMMAND|IRP_|IMAGE_VERSION|BUCKET_ID|DEFAULT_BUCKET|OS_VERSION|Unknown|PRIMARY_PROBLEM' | Select-Object -First 80 | ForEach-Object { $_.Line.TrimEnd().Substring(0, [Math]::Min(170, $_.Line.TrimEnd().Length)) }
'=== END ==='
