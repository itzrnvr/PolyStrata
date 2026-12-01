$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k\runs\seq-oracle.done) { 'ARM DONE' } else { 'arm running' }
Get-ChildItem D:\perf500k\runs\iq3m-oracle-* -ErrorAction SilentlyContinue | Select-Object Name,@{n='KB';e={[math]::Round($_.Length/1KB,0)}} | Format-Table -AutoSize
$j='D:\perf500k\runs\iq3m-oracle128k.json'
if (Test-Path $j) { $o=Get-Content $j -Raw|ConvertFrom-Json; $o.decode_stats; $o.engine_summary }
