$ProgressPreference='SilentlyContinue'
$tag = 'smoke2k'
$res = "D:\perf500k\runs\$tag.json"
if (Test-Path $res) { "=== $tag.json ==="; Get-Content $res -Raw } else { "$tag still running" }
"--- stderr log tail ---"
Get-Content "D:\perf500k\runs\$tag.log" -Tail 25 -ErrorAction SilentlyContinue
"--- processes ---"
Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" | Select-Object ProcessId,@{n='mb';e={[math]::Round($_.WorkingSetSize/1MB,0)}} | Format-Table -AutoSize
