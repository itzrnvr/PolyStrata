$ProgressPreference='SilentlyContinue'
$om = 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.exe'
function One($arg) {
  $o = 'D:\perf500k\oc\x-out.txt'; $e = 'D:\perf500k\oc\x-err.txt'
  $p = Start-Process -FilePath $om -ArgumentList @('-Ec', $arg) -NoNewWindow -PassThru -RedirectStandardOutput $o -RedirectStandardError $e
  if (-not $p.WaitForExit(20000)) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; Start-Sleep -Milliseconds 300; return 'TIMEOUT' }
  $t = ((Get-Content $o, $e -ErrorAction SilentlyContinue) -join ' ')
  if ($t -match 'byte read failed') { return 'FAIL' }
  $m = [regex]::Match($t, '(?:Word|Byte):\s*(0x[0-9A-Fa-f]+)')
  if ($m.Success) { return [Convert]::ToInt32($m.Groups[1].Value.Substring(2), 16) }
  return 'OTHER'
}
function Mode($arg, $n) {
  $r = @(); for ($i = 0; $i -lt $n; $i++) { $r += One $arg; Start-Sleep -Milliseconds 500 }
  $ok = @($r | Where-Object { $_ -is [int] })
  $top = ($ok | Group-Object | Sort-Object Count -Descending | Select-Object -First 3 | ForEach-Object { "$($_.Name) x$($_.Count)" }) -join ', '
  "$arg : answered $($ok.Count) of $n | most common: $(if ($top) { $top } else { 'none' })"
}
"$(Get-Date -Format 'HH:mm:ss')  OmenDash feed: $(Get-Content D:\FanControl\status.json -Raw)"
'--- left fan speed register (control): should be about 3320 ---'
Mode 'RPM1(2)' 12
'--- right fan speed register ---'
Mode 'RPM3(2)' 12
'--- the single bytes behind them, and their neighbours ---'
foreach ($r in '0xB0','0xB1','0xB2','0xB3','0xB4','0xB5','0xB6','0xB7') { Mode $r 5 }
"Windows EC timeouts today: $(@(Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='ACPI'; Id=13; StartTime=(Get-Date).Date} -ErrorAction SilentlyContinue).Count)   OmenMon processes: $(@(Get-Process -Name OmenMon -ErrorAction SilentlyContinue).Count)"
'=== END ==='
