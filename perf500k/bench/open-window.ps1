$ProgressPreference='SilentlyContinue'
$ErrorActionPreference='Continue'
# a copy of the deploy's expert profile, for the frozen zero-swap arm
New-Item -ItemType Directory -Force -Path D:\perf500k\profiles | Out-Null
Copy-Item D:\PolyStrata-deploy\expert-profile.txt D:\perf500k\profiles\expert-profile-frozen.txt -Force
'--- stopping the deploy ---'
& powershell -NoProfile -ExecutionPolicy Bypass -File D:\PolyStrata-deploy\stop.ps1
'--- acquiring the lock for the window ---'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action acquire -Owner lane-perf500k -Purpose 'PolyStrata-500k IQ2M interim decode profile' -Minutes 24 -Port 8091
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status
