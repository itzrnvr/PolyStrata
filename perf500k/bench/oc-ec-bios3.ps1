$ProgressPreference='SilentlyContinue'
$om = 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.exe'
function Bios($argText) {
  $job = Start-Job -ArgumentList $om, $argText -ScriptBlock { param($om, $a) & $om ("-Bios", $a) 2>&1 | ForEach-Object { "$_" } }
  $done = Wait-Job $job -Timeout 25
  if (-not $done) { Stop-Job $job -ErrorAction SilentlyContinue; Remove-Job $job -Force -ErrorAction SilentlyContinue; Get-CimInstance Win32_Process -Filter "Name='OmenMon.exe'" | Where-Object { $_.CommandLine -match '-Bios' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; return 'no answer in 25 s (stopped)' }
  $t = @(Receive-Job $job); Remove-Job $job -Force -ErrorAction SilentlyContinue
  $t = $t | Where-Object { "$_" -match 'Temp|Fan|Throttl|Exception|Unknown|Invalid|Failed|error|Adapter|System' } | ForEach-Object { "$_".Trim().Substring(0, [Math]::Min(110, "$_".Trim().Length)) }
  return ($t -join ' | ')
}
"$(Get-Date -Format 'HH:mm:ss')  firmware temperatures: $(Bios 'Temp')"
"firmware throttling: $(Bios 'Throttling')"
"firmware fan levels: $(Bios 'FanLevel')"
"--- status file ---"
Get-Content D:\FanControl\status.json -Raw
"--- OmenDash gpu_temp.json (what the dashboard shows for the GPU) ---"
Get-Content D:\FanControl\gpu_temp.json -Raw -ErrorAction SilentlyContinue
"--- the GPU itself (nvidia-smi, read only) ---"
& nvidia-smi '--query-gpu=temperature.gpu,power.draw,pstate,utilization.gpu' '--format=csv,noheader' 2>&1
"--- thermal_guard: last 3 BEAT lines ---"
Get-Content D:\FanControl\telemetry\thermal_guard.log -Tail 3 | ForEach-Object { $_.Substring(0, [Math]::Min(120, $_.Length)) }
"--- OmenMon.xml: temperature sources ---"
Select-String -Path C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.xml -Pattern 'Temp|Sensor' | Select-Object -First 14 | ForEach-Object { "L$($_.LineNumber): $($_.Line.Trim().Substring(0, [Math]::Min(130, $_.Line.Trim().Length)))" }
'OmenMon processes: ' + ((Get-Process -Name OmenMon -ErrorAction SilentlyContinue | ForEach-Object Id) -join ',')
'=== END ==='
