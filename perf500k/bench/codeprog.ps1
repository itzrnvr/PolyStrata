$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k\runs\seq500k-code.done) { 'CODE ARM DONE' } else { 'code arm running' }
Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" | Select-Object ProcessId,@{n='mb';e={[math]::Round($_.WorkingSetSize/1MB,0)}},@{n='cpu_s';e={[math]::Round($_.UserModeTime/1e7,0)}} | Format-Table -AutoSize
nvidia-smi --query-gpu=memory.used,utilization.gpu,clocks.sm --format=csv,noheader
if (Test-Path D:\perf500k\runs\iq3m-500k-code.json) { $o=Get-Content D:\perf500k\runs\iq3m-500k-code.json -Raw|ConvertFrom-Json; "wall=$($o.wall_s)s"; $o.decode_stats; $o.engine_summary }
