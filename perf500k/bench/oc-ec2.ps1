$ProgressPreference='SilentlyContinue'
'=== processes that belong to the fan controller (start time, pid, command) ==='
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'FanControl' } | Sort-Object CreationDate | ForEach-Object {
  $c = $_.CommandLine -replace '\s+', ' '
  '{0} pid={1} {2}' -f $_.CreationDate.ToString('MM-dd HH:mm:ss'), $_.ProcessId, $c.Substring(0, [Math]::Min(125, $c.Length))
}
'=== OmenMon.xml: intervals and EC settings ==='
Select-String -Path C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.xml -Pattern '<Update\w+Interval>|<FanLevel\w+>|<AutoConfig>|<Monitor\w+>|<FanProgramInterval|<FanCountdown\w+>|<TemperatureOffset' | ForEach-Object { "L$($_.LineNumber): $($_.Line.Trim())" }
'=== killer_dup.log: last 5 lines ==='
Get-Content D:\FanControl\killer_dup.log -Tail 5 -ErrorAction SilentlyContinue | ForEach-Object { $_.Substring(0, [Math]::Min(175, $_.Length)) }
'=== scheduled tasks that start parts of the fan controller ==='
Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { ($_.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments)" }) -match 'FanControl|OmenMon' } | ForEach-Object { $a = ($_.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments)" }) -join ' ; '; "$($_.State) $($_.TaskName) | $($a.Substring(0, [Math]::Min(110, $a.Length)))" } | Select-Object -First 16
'=== END ==='
