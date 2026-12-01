$ProgressPreference='SilentlyContinue'
'--- runs dir ---'
Get-ChildItem D:\perf500k\runs | Select-Object Name,@{n='KB';e={[math]::Round($_.Length/1KB,0)}},LastWriteTime | Format-Table -AutoSize
'--- code arm log (full) ---'
Get-Content D:\perf500k\runs\iq3m-500k-code.log -ErrorAction SilentlyContinue | Select-Object -Last 30
'--- code arm stdout ---'
if (Test-Path D:\perf500k\runs\iq3m-500k-code.out) { $s=(Get-Content D:\perf500k\runs\iq3m-500k-code.out -Raw); "stdout chars: $($s.Length)" }
'--- sequence powershell alive? ---'
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -match 'seq500k-iq3m|run-arm' } | Select-Object ProcessId,CommandLine | Format-List
'--- lock ---'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status
