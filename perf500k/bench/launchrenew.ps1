$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\perf500k\renewloop.ps1'; CurrentDirectory = 'D:\perf500k' }
"renew loop pid=$($r.ProcessId)"
