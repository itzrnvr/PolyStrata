$ProgressPreference='SilentlyContinue'
$om = 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.exe'
function OneRead($regs) {
  $o = 'D:\perf500k\oc\r1.txt'; $e = 'D:\perf500k\oc\r1.err'
  $p = Start-Process -FilePath $om -ArgumentList (@('-Ec') + $regs) -NoNewWindow -PassThru -RedirectStandardOutput $o -RedirectStandardError $e
  if (-not $p.WaitForExit(20000)) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; "no answer in 20 s (stopped)" } else { "exit code: $($p.ExitCode)" }
  Get-Content $o, $e -ErrorAction SilentlyContinue | Where-Object { $_ -and $_ -notmatch '^\s+at |^System\.Management|^\s*$' } | ForEach-Object { '   ' + $_.Substring(0, [Math]::Min(150, $_.Length)) }
}
'--- read 1: SFAN OMCC SRP1 SRP2 ---'
OneRead @('SFAN','OMCC','SRP1','SRP2')
Start-Sleep -Seconds 4
'--- read 2: SFAN alone ---'
OneRead @('SFAN')
'--- OmenDash status ---'
Get-Content D:\FanControl\status.json -Raw
"--- who I am in this session: $env:USERNAME, session $((Get-Process -Id $PID).SessionId), elevated $(([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) ---"
"--- OmenMon tray: session $((Get-Process -Id 9320 -ErrorAction SilentlyContinue).SessionId) ---"
"Windows EC timeouts today: $(@(Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='ACPI'; Id=13; StartTime=(Get-Date).Date} -ErrorAction SilentlyContinue).Count)"
'=== END ==='
