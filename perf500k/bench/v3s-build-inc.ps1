$ProgressPreference='SilentlyContinue'
if (Test-Path D:\perf500k-v3\build-inc.done) { Remove-Item D:\perf500k-v3\build-inc.done -Force }
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'cmd.exe /c D:\perf500k-v3\v3s-build-inc.bat > D:\perf500k-v3\build-inc-launch.log 2>&1'; CurrentDirectory = 'D:\PolyStrata-v3' }
"incremental build started at $(Get-Date -Format 'HH:mm:ss') return=$($r.ReturnValue)"
$t0 = Get-Date
while (-not (Test-Path D:\perf500k-v3\build-inc.done) -and ((Get-Date) - $t0).TotalSeconds -lt 900) { Start-Sleep -Seconds 5 }
"build done marker after $([int]((Get-Date) - $t0).TotalSeconds) s: $(Get-Content D:\perf500k-v3\build-inc.done -ErrorAction SilentlyContinue)"
Get-Content D:\perf500k-v3\build-inc.log | Where-Object { $_ -match 'BUILD_EXIT|error|FAILED|Linking' } | Select-Object -First 8 | ForEach-Object { $_.Substring(0, [Math]::Min(200, $_.Length)) }
"exe: $((Get-Item D:\PolyStrata-v3\engine\build-v3\strata-poly.exe).LastWriteTime.ToString('HH:mm:ss'))"
"CPU: $(Get-Content D:\FanControl\status.json -Raw)"
