$ProgressPreference='SilentlyContinue'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action acquire -Owner lane-perf500k -Purpose 'PolyStrata-500k oracle taps v2' -Minutes 24 -Port 8091 | Select-Object -First 1
Remove-Item D:\perf500k\runs\seq-oracle.done -Force -ErrorAction SilentlyContinue
Remove-Item D:\perf500k\runs\iq3m-oracle-taps.bin -Force -ErrorAction SilentlyContinue
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\perf500k\seq-oracle.ps1'; CurrentDirectory = 'D:\perf500k' }
"oracle arm launched pid=$($r.ProcessId)"
