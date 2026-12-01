$ProgressPreference='SilentlyContinue'
& powershell -NoProfile -ExecutionPolicy Bypass -File D:\PolyStrata-deploy\stop.ps1 | Select-Object -Last 2
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action acquire -Owner lane-perf500k -Purpose 'PolyStrata-500k decode-only route trace' -Minutes 24 -Port 8091
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\perf500k\seq-trace.ps1'; CurrentDirectory = 'D:\perf500k' }
"trace arms launched pid=$($r.ProcessId)"
