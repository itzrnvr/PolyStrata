$ProgressPreference='SilentlyContinue'
function L($ev, $n) { $m = ($ev.Message -replace '\s+',' '); if ($m.Length -gt $n) { $m = $m.Substring(0,$n) }; "$($ev.TimeCreated.ToString('MM-dd HH:mm:ss')) [$($ev.ProviderName)] id=$($ev.Id) $m" }
$s = Get-Date '2026-11-29 06:00'
'=== timeline: start, shutdown, unexpected shutdown, sleep, power source (since 29 Nov 06:00) ==='
Get-WinEvent -FilterHashtable @{LogName='System'; Id=41,1074,1076,6005,6006,6008,1001,105,506,42,107; StartTime=$s} -ErrorAction SilentlyContinue | Sort-Object TimeCreated | ForEach-Object { L $_ 210 } | Select-Object -First 60
foreach ($w in @(@('2026-11-29 08:55','2026-11-29 09:25'), @('2026-11-29 15:10','2026-11-29 15:30'), @('2026-11-29 19:45','2026-11-29 20:15'))) {
  "=== critical + error, $($w[0]) to $($w[1]) ==="
  Get-WinEvent -FilterHashtable @{LogName='System'; Level=1,2; StartTime=$w[0]; EndTime=$w[1]} -ErrorAction SilentlyContinue | Sort-Object TimeCreated | ForEach-Object { L $_ 230 } | Select-Object -First 30
}
'=== display / nvidia / whea / bugcheck / disk events since 29 Nov 06:00 ==='
Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=$s} -ErrorAction SilentlyContinue | Where-Object { $_.ProviderName -match 'nvlddmkm|^Display$|WHEA|BugCheck|volmgr|WER-SystemErrorReporting|^Disk$|stornvme|Kernel-Processor-Power' -and $_.Level -le 3 } | Sort-Object TimeCreated | ForEach-Object { L $_ 210 } | Select-Object -First 45
'=== dump files written since 29 Nov 06:00 ==='
foreach ($p in 'C:\Windows\Minidump','C:\Windows\LiveKernelReports') { Get-ChildItem $p -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -gt $s } | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm:ss')) $([int]($_.Length/1MB)) MB $($_.FullName)" } }
if (Test-Path C:\Windows\MEMORY.DMP) { $f = Get-Item C:\Windows\MEMORY.DMP; "MEMORY.DMP $($f.LastWriteTime.ToString('MM-dd HH:mm:ss')) $([int]($f.Length/1MB)) MB" } else { 'MEMORY.DMP: none' }
$cc = Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CrashControl' -ErrorAction SilentlyContinue
"CrashDumpEnabled=$($cc.CrashDumpEnabled) (0 none,1 complete,2 kernel,3 small,7 automatic) AutoReboot=$($cc.AutoReboot)"
'=== WER report folders since 29 Nov 06:00 ==='
Get-ChildItem 'C:\ProgramData\Microsoft\Windows\WER\ReportArchive','C:\ProgramData\Microsoft\Windows\WER\ReportQueue' -Directory -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -gt $s } | Sort-Object LastWriteTime | ForEach-Object { "$($_.LastWriteTime.ToString('MM-dd HH:mm:ss')) $($_.Name)" } | Select-Object -First 25
'=== reliability records since 29 Nov 06:00 ==='
Get-CimInstance Win32_ReliabilityRecords -ErrorAction SilentlyContinue | Where-Object { $_.TimeGenerated -gt $s -and $_.SourceName -notmatch 'MsiInstaller' } | Sort-Object TimeGenerated | ForEach-Object { $m = ($_.Message -replace '\s+',' '); if ($m.Length -gt 160) { $m = $m.Substring(0,160) }; "$($_.TimeGenerated.ToString('MM-dd HH:mm:ss')) [$($_.SourceName)] $m" } | Select-Object -First 30
'=== END ==='
