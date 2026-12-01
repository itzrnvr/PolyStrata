$ProgressPreference='SilentlyContinue'
$om = 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.exe'
function Cli($argList) {
  $o = 'D:\perf500k\oc\cli-out.txt'; $e = 'D:\perf500k\oc\cli-err.txt'
  $p = Start-Process -FilePath $om -ArgumentList $argList -NoNewWindow -PassThru -RedirectStandardOutput $o -RedirectStandardError $e
  if (-not $p.WaitForExit(20000)) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; Start-Sleep -Milliseconds 300; return 'TIMEOUT' }
  return ((Get-Content $o, $e -ErrorAction SilentlyContinue) -join "`n")
}
function Read1($name) { $t = Cli @('-Ec', $name); $m = [regex]::Match($t, 'Byte:\s*(0x[0-9A-Fa-f]+)'); if ($m.Success) { return [Convert]::ToInt32($m.Groups[1].Value.Substring(2), 16) } else { return 'FAIL' } }
function ReadReg($name) { for ($i = 0; $i -lt 3; $i++) { $r = Read1 $name; if ($r -ne 'FAIL') { return $r } }; return 'FAIL' }
function SetReg($name, $value) {
  $r = 'not read'
  for ($i = 1; $i -le 3; $i++) { Cli @('-Ec', "$name=$value") | Out-Null; Start-Sleep -Milliseconds 700; $r = ReadReg $name; if ($r -eq $value) { return "ok (try $i)" } }
  return "FAILED, reads back $r"
}
function Status {
  $s = Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue
  $g = { param($k) [regex]::Match($s, '"' + $k + '":("?[^,"]*"?)').Groups[1].Value }
  "ts=$(& $g 'ts') temp=$(& $g 'temp') rpm1=$(& $g 'rpm1') rpm2=$(& $g 'rpm2') off=$(& $g 'off') en=$(& $g 'en') max=$(& $g 'max') ec_sick=$(& $g 'ec_sick')"
}
$ecToday = { @(Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='ACPI'; Id=13; StartTime=(Get-Date).Date} -ErrorAction SilentlyContinue).Count }
"Windows EC timeouts so far today: $(& $ecToday)   now: $(Get-Date -Format 'HH:mm:ss')"
'status: ' + (Status)
'=== read failures now: 12 single reads of SRP2 ==='
$fail = 0; $vals = @()
for ($i = 0; $i -lt 12; $i++) { $r = Read1 'SRP2'; if ($r -eq 'FAIL') { $fail++ } else { $vals += $r }; Start-Sleep -Milliseconds 700 }
"failed: $fail of 12; values read: $($vals -join ' ')"
"registers: SFAN=$(ReadReg 'SFAN') OMCC=$(ReadReg 'OMCC') SRP1=$(ReadReg 'SRP1') SRP2=$(ReadReg 'SRP2')"
'=== A. the fan switch: off 2 s, then on ==='
"SFAN=2 -> $(SetReg 'SFAN' 2)"
Start-Sleep -Seconds 2
$a = SetReg 'SFAN' 0
if ($a -notlike 'ok*') { for ($i = 0; $i -lt 5; $i++) { Start-Sleep -Seconds 2; $a = SetReg 'SFAN' 0; if ($a -like 'ok*') { break } } }
"SFAN=0 -> $a"
Start-Sleep -Seconds 8
'status after A: ' + (Status)
'=== B. right fan to maximum for 10 s ==='
"SRP2=55 -> $(SetReg 'SRP2' 55)"
Start-Sleep -Seconds 10
'status during B: ' + (Status)
"SRP2=33 -> $(SetReg 'SRP2' 33)"
Start-Sleep -Seconds 5
'status after B: ' + (Status)
'=== C. firmware auto mode for 20 s ==='
"OMCC=0 -> $(SetReg 'OMCC' 0)"
Start-Sleep -Seconds 20
'status during C: ' + (Status)
"OMCC=6 -> $(SetReg 'OMCC' 6)"
"SRP1=33 -> $(SetReg 'SRP1' 33)"
"SRP2=33 -> $(SetReg 'SRP2' 33)"
Start-Sleep -Seconds 6
'status after restore: ' + (Status)
"registers: SFAN=$(ReadReg 'SFAN') OMCC=$(ReadReg 'OMCC') SRP1=$(ReadReg 'SRP1') SRP2=$(ReadReg 'SRP2')"
"Gaming Hub background running: $(@(Get-Process -Name OmenCommandCenterBackground -ErrorAction SilentlyContinue).Count)   OmenMon processes: $(@(Get-Process -Name OmenMon -ErrorAction SilentlyContinue).Count)"
"Windows EC timeouts so far today: $(& $ecToday)   now: $(Get-Date -Format 'HH:mm:ss')"
'=== END ==='
