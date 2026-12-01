param([string]$Tag = 'fx1', [int]$MaxSec = 720)
$ProgressPreference='SilentlyContinue'
$t0 = Get-Date
while (-not (Test-Path "D:\perf500k-v3\runs\$Tag.result.json") -and ((Get-Date) - $t0).TotalSeconds -lt $MaxSec) { Start-Sleep -Seconds 10 }
"=== waited $([int]((Get-Date) - $t0).TotalSeconds) s; result file present: $(Test-Path "D:\perf500k-v3\runs\$Tag.result.json") at $(Get-Date -Format 'HH:mm:ss') ==="
if (Test-Path "D:\perf500k-v3\runs\$Tag.progress.txt") { Get-Content "D:\perf500k-v3\runs\$Tag.progress.txt" | ForEach-Object { $_.Substring(0, [Math]::Min(900, $_.Length)) } }
if (Test-Path "D:\perf500k-v3\runs\$Tag.console.txt") { Get-Content "D:\perf500k-v3\runs\$Tag.console.txt" -Tail 4 | ForEach-Object { 'console: ' + $_.Substring(0, [Math]::Min(300, $_.Length)) } }
"server health now: $((Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/health -TimeoutSec 5 -ErrorAction SilentlyContinue).Content)"
"engines running: $((Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" | ForEach-Object { $_.ExecutablePath }) -join '; ')"
"D: free: {0:N1} GB" -f ((Get-PSDrive D).Free/1GB)
