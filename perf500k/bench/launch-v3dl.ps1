$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\perf500k\dl-v3-parallel.ps1'; CurrentDirectory = 'D:\perf500k' }
"v3 download launched pid=$($r.ProcessId)"
