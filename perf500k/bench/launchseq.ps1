$ProgressPreference='SilentlyContinue'
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\perf500k\seq500k.ps1'; CurrentDirectory = 'D:\perf500k' }
"launched seq500k pid=$($r.ProcessId)"
