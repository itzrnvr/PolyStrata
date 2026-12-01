$ProgressPreference='SilentlyContinue'
'--- release the benchmark lock ---'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action release -Owner lane-perf500k
'--- restart the deploy ---'
& powershell -NoProfile -ExecutionPolicy Bypass -File D:\PolyStrata-deploy\start.ps1
Start-Sleep -Seconds 5
'--- verify ---'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status
Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue | Select-Object LocalPort,State,OwningProcess | Format-Table -AutoSize
Get-Content D:\PolyStrata-deploy\run\server.pid -ErrorAction SilentlyContinue
Get-Content D:\PolyStrata-deploy\run\renew.pid -ErrorAction SilentlyContinue
