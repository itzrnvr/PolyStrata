$ProgressPreference='SilentlyContinue'
git -C D:\PolyStrata-500k checkout -- engine/src/poly/main.cpp
& C:\Python313\python.exe 'D:\perf500k\patches\patch1_decode_stats.py' 'D:\PolyStrata-500k\engine\src\poly\main.cpp'
"patch exit: $LASTEXITCODE"
git -C D:\PolyStrata-500k diff --stat
Remove-Item D:\perf500k\patched-build.done -Force -ErrorAction SilentlyContinue
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'cmd.exe /c D:\perf500k\build-patched.bat'; CurrentDirectory = 'D:\PolyStrata-500k' }
"build launched pid=$($r.ProcessId)"
