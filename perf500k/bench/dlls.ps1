$ProgressPreference='SilentlyContinue'
'--- deploy\engine dlls ---'
Get-ChildItem D:\PolyStrata-deploy\engine -File | Select-Object Name,@{n='KB';e={[math]::Round($_.Length/1KB,0)}} | Format-Table -AutoSize
'--- build-500k dlls ---'
Get-ChildItem D:\PolyStrata-500k\engine\build-500k -File | Select-Object Name,@{n='KB';e={[math]::Round($_.Length/1KB,0)}} | Format-Table -AutoSize
'--- build-zha (the source of the deploy exe) dlls ---'
Get-ChildItem D:\PolyStrata-zha\engine\build-zha -File -ErrorAction SilentlyContinue | Select-Object Name,@{n='KB';e={[math]::Round($_.Length/1KB,0)}} | Format-Table -AutoSize
