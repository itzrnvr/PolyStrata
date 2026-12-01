$ProgressPreference='SilentlyContinue'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action renew -Owner lane-perf500k -Minutes 24
$o = Get-Content 'D:\perf500k\runs\iq3m-ladder128k-natural.json' -Raw -ErrorAction SilentlyContinue | ConvertFrom-Json
if ($o) { "natural arm: $($o.engine_summary)"; "  decode: $($o.decode_stats)" } else { 'natural arm still running' }
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\perf500k\seq500k-iq3m.ps1'; CurrentDirectory = 'D:\perf500k' }
"500K IQ3M arms launched pid=$($r.ProcessId)"
