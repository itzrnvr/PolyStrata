$ProgressPreference='SilentlyContinue'
& powershell -NoProfile -ExecutionPolicy Bypass -File D:\PolyStrata-deploy\stop.ps1
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action acquire -Owner lane-perf500k -Purpose 'PolyStrata-500k IQ3M readiness+pilot' -Minutes 24 -Port 8091
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status
