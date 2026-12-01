$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k\runs\seq-zhatime.done) { 'DONE' } else { 'running' }
'--- last ZHA-TIME ---'
Select-String -Path D:\perf500k\runs\iq3m-500k-zhatime.log -Pattern 'ZHA-TIME' | Select-Object -Last 1 | ForEach-Object { $_.Line }
'--- decode stats + summary ---'
$j='D:\perf500k\runs\iq3m-500k-zhatime.json'
if (Test-Path $j) { $o=Get-Content $j -Raw|ConvertFrom-Json; "wall=$($o.wall_s)s"; $o.decode_stats; $o.engine_summary }
'--- ZHA-PATH (calls per token evidence) ---'
Select-String -Path D:\perf500k\runs\iq3m-500k-zhatime.log -Pattern 'ZHA-PATH' | Select-Object -First 1 | ForEach-Object { $_.Line }
