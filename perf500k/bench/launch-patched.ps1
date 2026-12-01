$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k\patched-build.done) { Remove-Item D:\perf500k\patched-build.done -Force }
$cmd = 'cmd.exe /c D:\perf500k\build-patched.bat > D:\perf500k\patched-build.log 2>&1 && echo %ERRORLEVEL% > D:\perf500k\patched-build.done'
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = 'D:\PolyStrata-500k' }
"launched pid=$($r.ProcessId) return=$($r.ReturnValue)"
Start-Sleep -Seconds 45
if (Test-Path D:\perf500k\patched-build.log) { Get-Content D:\perf500k\patched-build.log -Tail 8 } else { 'no log yet' }
