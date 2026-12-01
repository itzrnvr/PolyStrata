$ProgressPreference='SilentlyContinue'
$om = 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.exe'
function Bios($argText) {
  $job = Start-Job -ArgumentList $om, $argText -ScriptBlock { param($om, $a) & $om ("-Bios", $a) 2>&1 | ForEach-Object { "$_" } }
  $done = Wait-Job $job -Timeout 25
  if (-not $done) { Stop-Job $job -ErrorAction SilentlyContinue; Remove-Job $job -Force -ErrorAction SilentlyContinue; Get-CimInstance Win32_Process -Filter "Name='OmenMon.exe'" | Where-Object { $_.CommandLine -match '-Bios' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; return 'no answer in 25 s (stopped)' }
  $t = @(Receive-Job $job); Remove-Job $job -Force -ErrorAction SilentlyContinue
  $t = $t | Where-Object { "$_" -match 'Fan #|Exception|Unknown|Invalid|Failed|error' } | ForEach-Object { ("$_".Trim() -replace ' = 0b[01]+', '') }
  return ($t -join ' | ')
}
function OneRead {
  $o = 'D:\perf500k\oc\p-out.txt'; $e = 'D:\perf500k\oc\p-err.txt'
  $p = Start-Process -FilePath $om -ArgumentList @('-Ec','SRP2') -NoNewWindow -PassThru -RedirectStandardOutput $o -RedirectStandardError $e
  if (-not $p.WaitForExit(20000)) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; Start-Sleep -Milliseconds 300; return 'TIMEOUT' }
  $t = ((Get-Content $o, $e -ErrorAction SilentlyContinue) -join ' ')
  if ($t -match 'byte read failed') { return 'ECFAIL' }
  $m = [regex]::Match($t, 'Byte:\s*(0x[0-9A-Fa-f]+)'); if ($m.Success) { return $m.Groups[1].Value }
  return 'OTHER'
}
function Batch($n) { $r = @(); for ($i = 0; $i -lt $n; $i++) { $r += OneRead; Start-Sleep -Milliseconds 1200 }; $g = ($r | Group-Object | ForEach-Object { "$($_.Name)x$($_.Count)" }) -join ' '; "$(@($r | Where-Object { $_ -like '0x*' }).Count) of $n answered [$g]" }
function Feed { $s = Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue; if ($s -match '"ts":"([^"]+)".*"rpm1":(\d+),"rpm2":(\d+)') { "ts=$($Matches[1]) rpm1=$($Matches[2]) rpm2=$($Matches[3])" } }
$ecToday = { @(Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='ACPI'; Id=13; StartTime=(Get-Date).Date} -ErrorAction SilentlyContinue).Count }
"$(Get-Date -Format 'HH:mm:ss')  with the fan tools running: firmware fan levels: $(Bios 'FanLevel')   feed: $(Feed)"
try {
  Stop-Process -Name OmenMon -Force -ErrorAction SilentlyContinue
  Start-Sleep -Seconds 3
  "OmenMon window stopped. OmenMon processes: $(@(Get-Process -Name OmenMon -ErrorAction SilentlyContinue).Count)"
  "T2  reads with no fan window running: $(Batch 12)"
  "T1  set through the firmware: $(Bios 'FanLevel=33,33')"
  "T1  read back at once:         $(Bios 'FanLevel')"
  Start-Sleep -Seconds 25
  "$(Get-Date -Format 'HH:mm:ss')  T1  read back 25 s later:    $(Bios 'FanLevel')   feed (stale while paused): $(Feed)"
  "Windows EC timeouts today: $(& $ecToday)"
} finally {
  Start-ScheduledTask -TaskName 'OmenMon' -ErrorAction SilentlyContinue
  Start-Sleep -Seconds 12
  $g2 = @(Get-CimInstance Win32_Process -Filter "Name='OmenMon.exe'")
  "OmenMon window started again: $(($g2 | ForEach-Object { "pid=$($_.ProcessId) session=$($_.SessionId)" }) -join ', ')   feed: $(Feed)"
}
Start-Sleep -Seconds 6
"$(Get-Date -Format 'HH:mm:ss')  fan tools running again: firmware fan levels: $(Bios 'FanLevel')   feed: $(Feed)"
"OmenDash processes alive: steward=$( @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'vib_watchdog' }).Count ) killer2=$( @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'killer2\.py' }).Count ) tray=$( @(Get-Process -Name OmenDash -ErrorAction SilentlyContinue).Count ) guard=$( @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match '_thermal_guard' }).Count )"
"Windows EC timeouts today: $(& $ecToday)"
'=== END ==='
