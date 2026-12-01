$ProgressPreference='SilentlyContinue'
& C:\Python313\python.exe 'D:\perf500k\patches\patch2_route_trace.py' 'D:\PolyStrata-500k\engine\src\poly'
"patch exit: $LASTEXITCODE"
git -C D:\PolyStrata-500k diff --stat
