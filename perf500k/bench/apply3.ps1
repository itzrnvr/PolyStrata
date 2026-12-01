$ProgressPreference='SilentlyContinue'
& C:\Python313\python.exe 'D:\perf500k\patches\patch3_zha_time.py' 'D:\PolyStrata-500k\engine\src\poly\inkling2_zha.cu'
"patch exit: $LASTEXITCODE"
git -C D:\PolyStrata-500k diff --stat
