$ProgressPreference='SilentlyContinue'
Stop-Process -Id 12652 -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 5
Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" | Select-Object ProcessId,@{n='mb';e={[math]::Round($_.WorkingSetSize/1MB,0)}} | Format-Table -AutoSize
nvidia-smi --query-gpu=memory.used --format=csv,noheader
if (Test-Path D:\perf500k\runs\iq3m-ladder128k-natural.json) { 'natural arm already wrote its result' }
