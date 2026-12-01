$ProgressPreference='SilentlyContinue'
Remove-Item D:\perf500k\patched2-build.done -Force -ErrorAction SilentlyContinue
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'cmd.exe /c D:\perf500k\build-patched2.bat'; CurrentDirectory = 'D:\PolyStrata-500k' }
"patch2 build launched pid=$($r.ProcessId)"
