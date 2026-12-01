$ProgressPreference='SilentlyContinue'
$om = 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.exe'
function Cli($argList) {
  $o = 'D:\perf500k\oc\b-out.txt'; $e = 'D:\perf500k\oc\b-err.txt'
  $p = Start-Process -FilePath $om -ArgumentList $argList -NoNewWindow -PassThru -RedirectStandardOutput $o -RedirectStandardError $e
  if (-not $p.WaitForExit(25000)) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; return 'no answer in 25 s (stopped)' }
  $t = @((Get-Content $o, $e -ErrorAction SilentlyContinue) | Where-Object { $_ -match 'Fan #|Maximum|Exception|Unknown|Invalid|Failed' })
  return (($t | ForEach-Object { $_.Trim().Substring(0, [Math]::Min(70, $_.Trim().Length)) }) -join ' | ')
}
function Feed { $s = Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue; if ($s -match '"ts":"([^"]+)".*"rpm1":(\d+),"rpm2":(\d+)') { "ts=$($Matches[1]) rpm1=$($Matches[2]) rpm2=$($Matches[3])" } }
"$(Get-Date -Format 'HH:mm:ss') firmware view before: $(Cli @('-Bios','FanLevel'))   feed: $(Feed)"
"set through firmware FanLevel=33,33: $(Cli @('-Bios','FanLevel=33,33'))"
Start-Sleep -Seconds 4
"firmware view 4 s later: $(Cli @('-Bios','FanLevel'))"
Start-Sleep -Seconds 10
"$(Get-Date -Format 'HH:mm:ss') firmware view 14 s later: $(Cli @('-Bios','FanLevel'))   feed: $(Feed)"
Start-Sleep -Seconds 25
"$(Get-Date -Format 'HH:mm:ss') firmware view 39 s later: $(Cli @('-Bios','FanLevel'))   feed: $(Feed)"
'OmenMon processes: ' + ((Get-Process -Name OmenMon -ErrorAction SilentlyContinue | ForEach-Object Id) -join ',')
"Windows EC timeouts today: $(@(Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='ACPI'; Id=13; StartTime=(Get-Date).Date} -ErrorAction SilentlyContinue).Count)"
'=== END ==='
