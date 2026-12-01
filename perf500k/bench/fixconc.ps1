$ProgressPreference='SilentlyContinue'
# stop the sequence I launched a moment ago (and any engine it started)
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -match 'seq500k-iq3m' } | ForEach-Object { "killing seq pid=$($_.ProcessId)"; Stop-Process -Id $_.ProcessId -Force }
Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" | ForEach-Object { "engine pid=$($_.ProcessId) cmd=$($_.CommandLine.Substring(0,[Math]::Min(120,$_.CommandLine.Length)))" }
'--- state ---'
if (Test-Path D:\perf500k\runs\seq500k-iq3m.done) { 'seq500k done marker present' } else { 'no seq500k done marker' }
Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" | Select-Object ProcessId,@{n='mb';e={[math]::Round($_.WorkingSetSize/1MB,0)}} | Format-Table -AutoSize
nvidia-smi --query-gpu=memory.used --format=csv,noheader
