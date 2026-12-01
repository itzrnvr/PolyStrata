$ProgressPreference='SilentlyContinue'
Set-Location D:\PolyStrata-zha
git grep -ln 'refs-c64\|zha_refs\|refs\.bin' -- 'terminal/*' 'tools/*' 'scripts/*' 2>$null | Select-Object -First 12
'--- python files mentioning refs ---'
Get-ChildItem D:\PolyStrata-zha -Recurse -Include *.py -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch '\\\.git\\|build-' } | Select-String -Pattern 'refs' -List | Select-Object -First 12 | ForEach-Object { $_.Path }
