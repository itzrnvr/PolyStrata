$ProgressPreference='SilentlyContinue'
Remove-Item D:\perf500k\patched-build.done -Force -ErrorAction SilentlyContinue
Remove-Item D:\perf500k\patched-build.log -Force -ErrorAction SilentlyContinue
$cmd = 'cmd.exe /c D:\perf500k\build-patched.bat'
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = 'D:\PolyStrata-500k' }
"launched pid=$($r.ProcessId) return=$($r.ReturnValue)"
