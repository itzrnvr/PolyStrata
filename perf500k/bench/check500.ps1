$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k\runs\seq500k.done) { 'sequence done' } else { 'sequence running' }
if (Test-Path D:\perf500k\runs\build500k.log) { '--- build log ---'; Get-Content D:\perf500k\runs\build500k.log -Tail 5 }
if (Test-Path D:\perf500k\smoke\ids500k.txt) { "prompt ids: $((Get-Content D:\perf500k\smoke\ids500k.txt -Raw).Split(',').Count)" }
'--- engine process ---'
Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" | Select-Object ProcessId,@{n='ws_mb';e={[math]::Round($_.WorkingSetSize/1MB,0)}},@{n='cpu_s';e={[math]::Round($_.UserModeTime/1e7,0)}} | Format-Table -AutoSize
nvidia-smi --query-gpu=memory.used,utilization.gpu,clocks.sm,temperature.gpu --format=csv,noheader
'--- arm log tail ---'
Get-Content D:\perf500k\runs\ladder500k-frozen.log -Tail 6 -ErrorAction SilentlyContinue
