$ProgressPreference='SilentlyContinue'
'--- v3-smoke2k log (tail) ---'
Get-Content D:\perf500k\runs\v3-smoke2k.log -Tail 14 -ErrorAction SilentlyContinue
'--- v3-smoke2k stdout size ---'
if (Test-Path D:\perf500k\runs\v3-smoke2k.out) { "stdout bytes: $((Get-Item D:\perf500k\runs\v3-smoke2k.out).Length)" }
'--- v3-128k-frozen log (tail) ---'
Get-Content D:\perf500k\runs\v3-128k-frozen.log -Tail 8 -ErrorAction SilentlyContinue
'--- engine exit codes ---'
Get-Content D:\perf500k\runs\v3-smoke2k.json -Raw | ConvertFrom-Json | Select-Object tag,exit,wall_s | Format-List
'--- is the engine still running now? ---'
Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" | Select-Object ProcessId,@{n='mb';e={[math]::Round($_.WorkingSetSize/1MB,0)}} | Format-Table -AutoSize
