$ProgressPreference='SilentlyContinue'
'--- no MXFP4 download should remain ---'
$m = @(Get-CimInstance Win32_Process -Filter "Name='curl.exe'" | Where-Object { $_.CommandLine -match 'MXFP4' })
"mxfp4 curl processes: $($m.Count)"
$m2 = @(Get-CimInstance Win32_Process -Filter "Name='cmd.exe'" | Where-Object { $_.CommandLine -match 'stage-mxfp4' })
"mxfp4 launcher processes: $($m2.Count)"
foreach ($p in $m + $m2) { Stop-Process -Id $p.ProcessId -Force }
'--- stopping the deploy ---'
& powershell -NoProfile -ExecutionPolicy Bypass -File D:\PolyStrata-deploy\stop.ps1 | Select-Object -Last 1
'--- acquiring the window ---'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action acquire -Owner lane-perf500k -Purpose 'PolyStrata-500k v3 IQ3_M battery' -Minutes 24 -Port 8091 | Select-Object -First 1
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\perf500k\seq-v3.ps1'; CurrentDirectory = 'D:\perf500k' }
"v3 battery launched pid=$($r.ProcessId)"
$rl = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\perf500k\renewloop-v3.ps1'; CurrentDirectory = 'D:\perf500k' }
"renew loop pid=$($rl.ProcessId)"
