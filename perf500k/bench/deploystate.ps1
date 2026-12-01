$ProgressPreference='SilentlyContinue'
$eng = @(Get-Process strata-poly -ErrorAction SilentlyContinue).Count
"engine procs: $eng"
$port = @(Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue).Count
"port 8080 listening: $port"
"lock: " + ((& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status) -split "`n")[0]
"gpu MiB: " + (nvidia-smi --query-gpu=memory.used --format=csv,noheader)
