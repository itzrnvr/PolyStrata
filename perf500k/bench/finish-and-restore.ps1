$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k\runs\iq3m-500k-code.json) {
  $o = Get-Content D:\perf500k\runs\iq3m-500k-code.json -Raw | ConvertFrom-Json
  "=== iq3m-500k-code === wall=$($o.wall_s)s free_ram_after=$($o.after.free_ram_mib)"
  "  $($o.decode_stats)"
  "  $($o.engine_summary)"
} else { 'code arm not finished yet'; exit 0 }
'--- releasing the window ---'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action release -Owner lane-perf500k
'--- restoring the deploy ---'
& powershell -NoProfile -ExecutionPolicy Bypass -File D:\PolyStrata-deploy\start.ps1 | Select-Object -Last 6
Start-Sleep -Seconds 8
'--- health ---'
curl.exe -s --max-time 15 http://127.0.0.1:8080/health
''
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status
