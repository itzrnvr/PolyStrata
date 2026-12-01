$ProgressPreference='SilentlyContinue'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action renew -Owner lane-perf500k -Minutes 24 | Out-Null
if (Test-Path D:\perf500k\runs\seq500k-iq3m.done) { 'SEQUENCE DONE' } else { 'sequence running' }
Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" | Select-Object ProcessId,@{n='mb';e={[math]::Round($_.WorkingSetSize/1MB,0)}},@{n='cpu_s';e={[math]::Round($_.UserModeTime/1e7,0)}} | Format-Table -AutoSize
nvidia-smi --query-gpu=memory.used,utilization.gpu,clocks.sm,temperature.gpu --format=csv,noheader
foreach ($t in @('iq3m-500k-prose','iq3m-500k-code')) {
  $j = "D:\perf500k\runs\$t.json"
  if (Test-Path $j) { $o = Get-Content $j -Raw | ConvertFrom-Json; "=== $t === wall=$($o.wall_s)s"; "  $($o.decode_stats)"; "  $($o.engine_summary)" }
  elseif (Test-Path "D:\perf500k\runs\$t.log") { "$t running; log tail:"; Get-Content "D:\perf500k\runs\$t.log" -Tail 3 | ForEach-Object { '    ' + $_ } }
}
