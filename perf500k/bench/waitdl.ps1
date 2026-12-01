param([int]$MaxSec = 4500)
$ProgressPreference='SilentlyContinue'
$t0 = Get-Date
while (-not (Test-Path D:\perf500k-v3\dl\status.txt) -and ((Get-Date) - $t0).TotalSeconds -lt $MaxSec) { Start-Sleep -Seconds 20 }
"=== waited $([int]((Get-Date) - $t0).TotalSeconds) s at $(Get-Date -Format 'HH:mm:ss'); status: $(Get-Content D:\perf500k-v3\dl\status.txt -ErrorAction SilentlyContinue) ==="
"progress lines: $(@(Get-Content D:\perf500k-v3\dl\progress.txt -ErrorAction SilentlyContinue).Count)"
Get-Content D:\perf500k-v3\dl\progress.txt -ErrorAction SilentlyContinue | Select-Object -First 1 | ForEach-Object { $_ }
Get-Content D:\perf500k-v3\dl\progress.txt -ErrorAction SilentlyContinue | Select-Object -Last 3 | ForEach-Object { $_ }
if (Test-Path D:\perf500k-v3\dl\events.txt) { "events (retries): $(@(Get-Content D:\perf500k-v3\dl\events.txt).Count)"; Get-Content D:\perf500k-v3\dl\events.txt -Tail 3 | ForEach-Object { '  ' + $_ } }
Get-Content D:\perf500k-v3\dl\console.txt -Tail 3 -ErrorAction SilentlyContinue | ForEach-Object { 'console: ' + $_ }
Get-ChildItem D:\models\inkling-unbound -File | Where-Object { $_.Name -match 'v3' } | ForEach-Object { "file: $($_.Name)  $($_.Length) bytes  $($_.LastWriteTime.ToString('MM-dd HH:mm'))" }
"D: free: {0:N1} GB" -f ((Get-PSDrive D).Free/1GB)
"server health: $((Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/health -TimeoutSec 5 -ErrorAction SilentlyContinue).Content.Substring(0,70))"
