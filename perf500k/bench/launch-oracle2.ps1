$ProgressPreference='SilentlyContinue'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action renew -Owner lane-perf500k -Minutes 24 | Out-Null
Remove-Item D:\perf500k\runs\seq-oracle.done -Force -ErrorAction SilentlyContinue
Remove-Item D:\perf500k\runs\iq3m-oracle-taps.bin -Force -ErrorAction SilentlyContinue
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\perf500k\seq-oracle.ps1'; CurrentDirectory = 'D:\perf500k' }
"oracle arm relaunched pid=$($r.ProcessId)"
& C:\Python313\python.exe D:\perf500k\routerbias.py
