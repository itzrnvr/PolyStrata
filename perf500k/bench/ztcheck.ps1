$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k\runs\seq-zhatime.done) { 'DONE' } else { 'running' }
'--- ZHA-TIME lines ---'
Select-String -Path D:\perf500k\runs\iq3m-500k-zhatime.log -Pattern 'ZHA-TIME' -ErrorAction SilentlyContinue | Select-Object -Last 4 | ForEach-Object { $_.Line }
'--- decode stats ---'
$j='D:\perf500k\runs\iq3m-500k-zhatime.json'
if (Test-Path $j) { $o=Get-Content $j -Raw|ConvertFrom-Json; $o.decode_stats }
Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" | Select-Object ProcessId,@{n='cpu_s';e={[math]::Round($_.UserModeTime/1e7,0)}} | Format-Table -AutoSize
