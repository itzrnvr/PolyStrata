$ProgressPreference='SilentlyContinue'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action release -Owner lane-perf500k
& powershell -NoProfile -ExecutionPolicy Bypass -File D:\PolyStrata-deploy\start.ps1 | Select-Object -Last 3
Start-Sleep -Seconds 8
curl.exe -s --max-time 15 http://127.0.0.1:8080/health
''
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status | Select-Object -First 1
