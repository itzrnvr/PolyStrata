$ProgressPreference='SilentlyContinue'
& powershell -NoProfile -ExecutionPolicy Bypass -File D:\PolyStrata-deploy\stop.ps1 | Select-Object -Last 1
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action acquire -Owner lane-perf500k -Purpose 'PolyStrata-500k decode-rank A/B' -Minutes 24 -Port 8091 | Select-Object -First 1
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\perf500k\seq-rank.ps1'; CurrentDirectory = 'D:\perf500k' }
"rank arm launched pid=$($r.ProcessId)"
