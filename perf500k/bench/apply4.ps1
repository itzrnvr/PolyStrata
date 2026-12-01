$ProgressPreference='SilentlyContinue'
& C:\Python313\python.exe 'D:\perf500k\patches\patch4_oracle_tap.py' 'D:\PolyStrata-500k\engine\src\poly'
"patch exit: $LASTEXITCODE"
git -C D:\PolyStrata-500k diff --stat
