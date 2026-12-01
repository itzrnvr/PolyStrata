$ProgressPreference='SilentlyContinue'
$om = 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.exe'
function Bios($argText) {
  $job = Start-Job -ArgumentList $om, $argText -ScriptBlock { param($om, $a) & $om ("-Bios", $a) 2>&1 | ForEach-Object { "$_" } }
  $done = Wait-Job $job -Timeout 25
  if (-not $done) { Stop-Job $job -ErrorAction SilentlyContinue; Remove-Job $job -Force -ErrorAction SilentlyContinue
    Get-CimInstance Win32_Process -Filter "Name='OmenMon.exe'" | Where-Object { $_.CommandLine -match '-Bios' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    return 'no answer in 25 s (stopped)' }
  $t = @(Receive-Job $job); Remove-Job $job -Force -ErrorAction SilentlyContinue
  $t = $t | Where-Object { "$_" -match 'Fan|Maximum|Exception|Unknown|Invalid|Failed|error' } | ForEach-Object { "$_".Trim().Substring(0, [Math]::Min(75, "$_".Trim().Length)) }
  return ($t -join ' | ')
}
function Feed { $s = Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue; if ($s -match '"ts":"([^"]+)".*"rpm1":(\d+),"rpm2":(\d+)') { "ts=$($Matches[1]) rpm1=$($Matches[2]) rpm2=$($Matches[3])" } }
"$(Get-Date -Format 'HH:mm:ss') firmware view before: $(Bios 'FanLevel')   feed: $(Feed)"
"set FanLevel=33,33 through the firmware: $(Bios 'FanLevel=33,33')"
Start-Sleep -Seconds 4
"firmware view 4 s later: $(Bios 'FanLevel')"
Start-Sleep -Seconds 12
"$(Get-Date -Format 'HH:mm:ss') firmware view 16 s later: $(Bios 'FanLevel')   feed: $(Feed)"
'OmenMon processes: ' + ((Get-Process -Name OmenMon -ErrorAction SilentlyContinue | ForEach-Object Id) -join ',')
"Windows EC timeouts today: $(@(Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='ACPI'; Id=13; StartTime=(Get-Date).Date} -ErrorAction SilentlyContinue).Count)"
'=== END ==='
