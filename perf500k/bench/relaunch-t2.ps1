$ProgressPreference='SilentlyContinue'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action renew -Owner lane-perf500k -Minutes 24
Remove-Item D:\perf500k\runs\seq-trace2.done -Force -ErrorAction SilentlyContinue
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\perf500k\seq-trace2.ps1'; CurrentDirectory = 'D:\perf500k' }
"relaunched pid=$($r.ProcessId)"
