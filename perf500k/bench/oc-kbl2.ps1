$ProgressPreference='SilentlyContinue'
$om = 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.exe'
$job = Start-Job -ArgumentList $om -ScriptBlock { param($om) & $om "-Bios","Backlight","Color" 2>&1 | ForEach-Object { "$_" } }
$done = Wait-Job $job -Timeout 25
if ($done) { Receive-Job $job | Where-Object { "$_" -match 'Backlight|Color|RGB|Zone|Exception|Unknown|Failed' } | ForEach-Object { "$_".Trim().Substring(0, [Math]::Min(170, "$_".Trim().Length)) } } else { 'no answer in 25 s' }
Stop-Job $job -ErrorAction SilentlyContinue; Remove-Job $job -Force -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='OmenMon.exe'" | Where-Object { $_.CommandLine -match '-Bios' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
'--- colour presets in OmenMon.xml (lines 19-31) ---'
Get-Content C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.xml | Select-Object -Skip 18 -First 13 | ForEach-Object { $_.Trim() }
'--- comment near line 240-246 ---'
Get-Content C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.xml | Select-Object -Skip 238 -First 8 | ForEach-Object { $_.Trim() }
'=== END ==='
