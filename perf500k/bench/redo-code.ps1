$ProgressPreference='SilentlyContinue'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action acquire -Owner lane-perf500k -Purpose 'PolyStrata-500k IQ3M 500K code arm' -Minutes 24 -Port 8091
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status
$seq = @'
$ProgressPreference='SilentlyContinue'
& D:\perf500k\run-arm.ps1 -Exe 'D:\PolyStrata-500k\engine\build-500k\strata-poly.exe' -Model 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf' -Tokens 'D:\perf500k\fixtures\prompt500k-code.txt' -MaxNew 8192 -Tag 'iq3m-500k-code' -TimeoutMin 40 -Profile ''
'ALL DONE' | Set-Content 'D:\perf500k\runs\seq500k-code.done'
'@
Set-Content -Path D:\perf500k\seq-code.ps1 -Value $seq -Encoding UTF8
Remove-Item D:\perf500k\runs\seq500k-code.done -Force -ErrorAction SilentlyContinue
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\perf500k\seq-code.ps1'; CurrentDirectory = 'D:\perf500k' }
"code arm launched pid=$($r.ProcessId)"
