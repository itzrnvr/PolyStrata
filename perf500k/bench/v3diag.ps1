$ProgressPreference='SilentlyContinue'
'--- stop the v3 battery (the arms will crash the same way) ---'
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -match 'seq-v3' } | ForEach-Object { "killing seq pid=$($_.ProcessId)"; Stop-Process -Id $_.ProcessId -Force }
Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" | ForEach-Object { "killing engine pid=$($_.ProcessId)"; Stop-Process -Id $_.ProcessId -Force }
Start-Sleep -Seconds 3
'--- ZHA reference tables on the host ---'
Get-ChildItem D:\ -Recurse -Filter '*refs*.bin' -ErrorAction SilentlyContinue | Select-Object FullName,@{n='MB';e={[math]::Round($_.Length/1MB,1)}} | Format-Table -AutoSize
'--- the deploy zha dir ---'
Get-ChildItem D:\PolyStrata-deploy\zha -ErrorAction SilentlyContinue | Select-Object Name,@{n='MB';e={[math]::Round($_.Length/1MB,1)}} | Format-Table -AutoSize
'--- packs dir (may hold per-checkpoint refs) ---'
Get-ChildItem D:\PolyStrata-data\packs -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name
