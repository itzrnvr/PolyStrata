$ProgressPreference='SilentlyContinue'
$om = 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.exe'
function OneRead {
  $o = 'D:\perf500k\oc\c-out.txt'; $e = 'D:\perf500k\oc\c-err.txt'
  $p = Start-Process -FilePath $om -ArgumentList @('-Ec','SRP2') -NoNewWindow -PassThru -RedirectStandardOutput $o -RedirectStandardError $e
  if (-not $p.WaitForExit(20000)) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; Start-Sleep -Milliseconds 300; return 'TIMEOUT' }
  $t = ((Get-Content $o, $e -ErrorAction SilentlyContinue) -join ' ')
  if ($t -match 'byte read failed') { return 'ECFAIL' }
  if ($t -match 'Failed to acquire') { return 'LOCK' }
  $m = [regex]::Match($t, 'Byte:\s*(0x[0-9A-Fa-f]+)'); if ($m.Success) { return $m.Groups[1].Value }
  return 'OTHER'
}
function Batch($n) { $r = @(); for ($i = 0; $i -lt $n; $i++) { $r += OneRead; Start-Sleep -Milliseconds 1200 }; $g = ($r | Group-Object | ForEach-Object { "$($_.Name)x$($_.Count)" }) -join ' '; $ok = @($r | Where-Object { $_ -like '0x*' }).Count; "$ok of $n reads answered [$g]" }
$ecToday = { @(Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='ACPI'; Id=13; StartTime=(Get-Date).Date} -ErrorAction SilentlyContinue).Count }
function Feed { $s = Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue; if ($s -match '"ts":"([^"]+)".*"rpm1":(\d+),"rpm2":(\d+)') { "ts=$($Matches[1]) rpm1=$($Matches[2]) rpm2=$($Matches[3])" } else { 'no status file' } }
"$(Get-Date -Format 'HH:mm:ss')  Windows EC timeouts today: $(& $ecToday)   feed: $(Feed)"
"--- phase 1: OmenMon window running ---"
"phase 1: $(Batch 20)"
"$(Get-Date -Format 'HH:mm:ss')  Windows EC timeouts today: $(& $ecToday)"
$gui = @(Get-Process -Name OmenMon -ErrorAction SilentlyContinue)
try {
  "--- phase 2: OmenMon window paused (fans keep their last speed) ---"
  $gui | Stop-Process -Force -ErrorAction SilentlyContinue
  Start-Sleep -Seconds 4
  "OmenMon processes now: $(@(Get-Process -Name OmenMon -ErrorAction SilentlyContinue).Count)"
  "phase 2: $(Batch 20)"
  "$(Get-Date -Format 'HH:mm:ss')  Windows EC timeouts today: $(& $ecToday)"
} finally {
  "--- phase 3: OmenMon window started again through its own scheduled task ---"
  Start-ScheduledTask -TaskName 'OmenMon' -ErrorAction SilentlyContinue
  Start-Sleep -Seconds 12
  $g2 = @(Get-CimInstance Win32_Process -Filter "Name='OmenMon.exe'")
  "OmenMon processes: $(($g2 | ForEach-Object { "pid=$($_.ProcessId) session=$($_.SessionId)" }) -join ', ')   feed: $(Feed)"
}
"phase 3: $(Batch 20)"
"$(Get-Date -Format 'HH:mm:ss')  Windows EC timeouts today: $(& $ecToday)   feed: $(Feed)"
"OmenMon processes at the end: $(@(Get-Process -Name OmenMon -ErrorAction SilentlyContinue).Count)"
"temperatures now: $(Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue)"
'=== END ==='
