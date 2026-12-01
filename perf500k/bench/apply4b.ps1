$ProgressPreference='SilentlyContinue'
& C:\Python313\python.exe 'D:\perf500k\patches\patch4b_public_tap.py' 'D:\PolyStrata-500k\engine\src\poly\engine.hpp'
"patch exit: $LASTEXITCODE"
Remove-Item D:\perf500k\patched2-build.done -Force -ErrorAction SilentlyContinue
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'cmd.exe /c D:\perf500k\build-patched2.bat'; CurrentDirectory = 'D:\PolyStrata-500k' }
"build launched pid=$($r.ProcessId)"
